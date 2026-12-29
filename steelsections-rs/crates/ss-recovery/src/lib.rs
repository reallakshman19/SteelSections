use ss_ir::*;
use ss_solver::{local_triad, LinearSolveOutput, SolvedCase};
use std::collections::HashMap;

#[derive(Debug, Clone, Default)]
pub struct LocalMacaulayTerms {
    pub point_forces: Vec<(f64, [f64; 3])>,
    pub point_couples: Vec<(f64, [f64; 3])>,
    pub dist_steps: Vec<(f64, [f64; 3])>,
    pub dist_ramps: Vec<(f64, [f64; 3])>,
    pub torque_steps: Vec<(f64, f64)>,
}

impl LocalMacaulayTerms {
    pub fn extend_scaled(&mut self, other: &Self, factor: f64) {
        if factor == 0.0 {
            return;
        }
        let s3 = |v: [f64; 3]| [v[0] * factor, v[1] * factor, v[2] * factor];
        for &(a, v) in &other.point_forces {
            self.point_forces.push((a, s3(v)));
        }
        for &(a, v) in &other.point_couples {
            self.point_couples.push((a, s3(v)));
        }
        for &(a, v) in &other.dist_steps {
            self.dist_steps.push((a, s3(v)));
        }
        for &(a, v) in &other.dist_ramps {
            self.dist_ramps.push((a, s3(v)));
        }
        for &(a, t) in &other.torque_steps {
            self.torque_steps.push((a, t * factor));
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CutSide {
    Left = 0,
    Right = 1,
}

#[derive(Debug, Default, Clone)]
pub struct StationQueryResult {
    pub segment_ids: Vec<u32>,
    pub case_indices: Vec<u32>,
    pub station_x_m: Vec<f64>,
    pub span_ratio: Vec<f64>,
    pub side_flag: Vec<u8>,
    pub n_kn: Vec<f64>,
    pub vy_kn: Vec<f64>,
    pub vz_kn: Vec<f64>,
    pub tx_knm: Vec<f64>,
    pub my_knm: Vec<f64>,
    pub mz_knm: Vec<f64>,
    pub ux_m: Vec<f64>,
    pub uy_m: Vec<f64>,
    pub uz_m: Vec<f64>,
    pub rx_rad: Vec<f64>,
    pub ry_rad: Vec<f64>,
    pub rz_rad: Vec<f64>,
}

impl StationQueryResult {
    pub fn with_capacity(cap: usize) -> Self {
        Self {
            segment_ids: Vec::with_capacity(cap),
            case_indices: Vec::with_capacity(cap),
            station_x_m: Vec::with_capacity(cap),
            span_ratio: Vec::with_capacity(cap),
            side_flag: Vec::with_capacity(cap),
            n_kn: Vec::with_capacity(cap),
            vy_kn: Vec::with_capacity(cap),
            vz_kn: Vec::with_capacity(cap),
            tx_knm: Vec::with_capacity(cap),
            my_knm: Vec::with_capacity(cap),
            mz_knm: Vec::with_capacity(cap),
            ux_m: Vec::with_capacity(cap),
            uy_m: Vec::with_capacity(cap),
            uz_m: Vec::with_capacity(cap),
            rx_rad: Vec::with_capacity(cap),
            ry_rad: Vec::with_capacity(cap),
            rz_rad: Vec::with_capacity(cap),
        }
    }
    pub fn len(&self) -> usize {
        self.station_x_m.len()
    }
    pub fn is_empty(&self) -> bool {
        self.station_x_m.is_empty()
    }
}

pub fn decompose_primary_segment_terms(
    actions: &[SegmentAction],
    selfweight_factor_y: Option<f64>,
    mat: &MaterialSpec,
    sec: &SectionSpec,
    len: f64,
    rot: &[[f64; 3]; 3],
) -> LocalMacaulayTerms {
    let mut terms = LocalMacaulayTerms::default();
    let to_loc = |basis: LoadBasis, v: [f64; 3]| -> [f64; 3] {
        match basis {
            LoadBasis::Local => v,
            LoadBasis::Global => [
                rot[0][0] * v[0] + rot[0][1] * v[1] + rot[0][2] * v[2],
                rot[1][0] * v[0] + rot[1][1] * v[1] + rot[1][2] * v[2],
                rot[2][0] * v[0] + rot[2][1] * v[1] + rot[2][2] * v[2],
            ],
        }
    };

    if let Some(sw_y) = selfweight_factor_y {
        let wy = sw_y * mat.unit_weight_kn_m3 * sec.ax_m2;
        let w_loc = to_loc(LoadBasis::Global, [0.0, wy, 0.0]);
        terms.dist_steps.push((0.0, w_loc));
        terms
            .dist_steps
            .push((len, [-w_loc[0], -w_loc[1], -w_loc[2]]));
    }

    for act in actions {
        match *act {
            SegmentAction::PointForce {
                basis,
                force_kn,
                x_m,
            } => {
                terms
                    .point_forces
                    .push((x_m.clamp(0.0, len), to_loc(basis, force_kn)));
            }
            SegmentAction::PointCouple {
                basis,
                couple_knm,
                x_m,
            } => {
                terms
                    .point_couples
                    .push((x_m.clamp(0.0, len), to_loc(basis, couple_knm)));
            }
            SegmentAction::TrapezoidalForce {
                basis,
                w_start_kn_m,
                w_end_kn_m,
                x_start_m,
                x_end_m,
            } => {
                let a = x_start_m.clamp(0.0, len);
                let b = x_end_m.clamp(a, len);
                let span = b - a;
                if span <= 1e-12 {
                    continue;
                }
                let w0 = to_loc(basis, w_start_kn_m);
                let w1 = to_loc(basis, w_end_kn_m);
                let slope = [
                    (w1[0] - w0[0]) / span,
                    (w1[1] - w0[1]) / span,
                    (w1[2] - w0[2]) / span,
                ];
                terms.dist_steps.push((a, w0));
                terms.dist_ramps.push((a, slope));
                terms.dist_steps.push((b, [-w1[0], -w1[1], -w1[2]]));
                terms
                    .dist_ramps
                    .push((b, [-slope[0], -slope[1], -slope[2]]));
            }
            SegmentAction::UniformTorque {
                t_knm_m,
                x_start_m,
                x_end_m,
            } => {
                let a = x_start_m.clamp(0.0, len);
                let b = x_end_m.clamp(a, len);
                if b - a > 1e-12 {
                    terms.torque_steps.push((a, t_knm_m));
                    terms.torque_steps.push((b, -t_knm_m));
                }
            }
        }
    }
    terms
}

pub struct SessionRecoveryCache {
    pub seg_lengths: HashMap<SegmentId, f64>,
    pub seg_rots: HashMap<SegmentId, [[f64; 3]; 3]>,
    pub primary_terms: HashMap<(CaseId, SegmentId), LocalMacaulayTerms>,
}

impl SessionRecoveryCache {
    pub fn build(model: &StructuralModel) -> Self {
        let j_map: HashMap<JointId, [f64; 3]> =
            model.joints.iter().map(|j| (j.id, j.coords_m)).collect();
        let m_map: HashMap<MaterialId, &MaterialSpec> =
            model.materials.iter().map(|m| (m.id, m)).collect();
        let s_map: HashMap<SectionId, &SectionSpec> =
            model.sections.iter().map(|s| (s.id, s)).collect();

        let mut seg_lengths = HashMap::with_capacity(model.segments.len());
        let mut seg_rots = HashMap::with_capacity(model.segments.len());
        for seg in &model.segments {
            let (len, rot) = local_triad(j_map[&seg.node_i], j_map[&seg.node_j], seg.beta_rad);
            seg_lengths.insert(seg.id, len);
            seg_rots.insert(seg.id, rot);
        }

        let mut primary_terms = HashMap::new();
        for (cid, lc) in &model.primary_loads {
            if lc.state == CaseState::ExplicitZero {
                continue;
            }
            for seg in &model.segments {
                let acts = lc
                    .segment_actions
                    .get(&seg.id)
                    .map(Vec::as_slice)
                    .unwrap_or(&[]);
                if acts.is_empty() && lc.selfweight_factor_y.is_none() {
                    continue;
                }
                let terms = decompose_primary_segment_terms(
                    acts,
                    lc.selfweight_factor_y,
                    m_map[&seg.material_id],
                    s_map[&seg.section_id],
                    seg_lengths[&seg.id],
                    &seg_rots[&seg.id],
                );
                primary_terms.insert((cid.clone(), seg.id), terms);
            }
        }
        Self {
            seg_lengths,
            seg_rots,
            primary_terms,
        }
    }
}

pub fn query_stations_bulk(
    model: &StructuralModel,
    output: &LinearSolveOutput,
    cache: &SessionRecoveryCache,
    segment_ids: &[SegmentId],
    case_ids: &[String],
    n_uniform: usize,
) -> StationQueryResult {
    let seg_map: HashMap<SegmentId, &AnalyticalSegment> =
        model.segments.iter().map(|s| (s.id, s)).collect();
    let mat_map: HashMap<MaterialId, &MaterialSpec> =
        model.materials.iter().map(|m| (m.id, m)).collect();
    let sec_map: HashMap<SectionId, &SectionSpec> =
        model.sections.iter().map(|s| (s.id, s)).collect();

    let mut out =
        StationQueryResult::with_capacity(segment_ids.len() * case_ids.len() * (n_uniform + 4));

    for (c_idx, cid) in case_ids.iter().enumerate() {
        let solved: &SolvedCase = match output.primary_cases.get(cid) {
            Some(c) => c,
            None => match output.combinations.get(cid) {
                Some(c) => c,
                None => continue,
            },
        };
        let comb_opt = model.load_combinations.get(cid);

        for &sid in segment_ids {
            let Some(&seg) = seg_map.get(&sid) else {
                continue;
            };
            let Some(&f12) = solved.segment_end_forces_local.get(&sid) else {
                continue;
            };
            let Some(&u12) = solved.segment_local_displacements.get(&sid) else {
                continue;
            };
            let len = cache.seg_lengths[&sid];
            let mat = mat_map[&seg.material_id];
            let sec = sec_map[&seg.section_id];

            let mut terms = LocalMacaulayTerms::default();
            if !solved.is_explicit_zero {
                if let Some(comb) = comb_opt {
                    for (p_cid, factor) in &comb.factors {
                        if let Some(pt) = cache.primary_terms.get(&(p_cid.clone(), sid)) {
                            terms.extend_scaled(pt, *factor);
                        }
                    }
                } else if let Some(pt) = cache.primary_terms.get(&(cid.clone(), sid)) {
                    terms = pt.clone();
                }
            }

            let (iy, iz, ay, az) = if sec.axis_swapped {
                (sec.iz_m4, sec.iy_m4, sec.az_m2, sec.ay_m2)
            } else {
                (sec.iy_m4, sec.iz_m4, sec.ay_m2, sec.az_m2)
            };

            let stations = build_jump_aware_stations(len, n_uniform, &terms);
            let ea = mat.e_kpa * sec.ax_m2;
            let gj = (mat.g_kpa * sec.ix_m4).max(1e-12);
            let eiy = (mat.e_kpa * iy).max(1e-12);
            let eiz = (mat.e_kpa * iz).max(1e-12);
            let gay = if model.formulation == BeamFormulation::Timoshenko {
                ay.map(|a| mat.g_kpa * a)
            } else {
                None
            };
            let gaz = if model.formulation == BeamFormulation::Timoshenko {
                az.map(|a| mat.g_kpa * a)
            } else {
                None
            };

            eval_segment_into_soa(
                sid,
                c_idx as u32,
                seg,
                len,
                ea,
                gj,
                eiy,
                eiz,
                gay,
                gaz,
                [f12[0], f12[1], f12[2], f12[3], f12[4], f12[5]],
                [u12[0], u12[1], u12[2], u12[3], u12[4], u12[5]],
                &terms,
                &stations,
                &mut out,
            );
        }
    }
    out
}

fn build_jump_aware_stations(
    len: f64,
    n_uniform: usize,
    terms: &LocalMacaulayTerms,
) -> Vec<(f64, CutSide)> {
    const EPS: f64 = 1e-9;
    let mut grid = Vec::with_capacity(n_uniform + 8);
    for i in 0..n_uniform {
        let t = if n_uniform <= 1 {
            0.0
        } else {
            i as f64 / (n_uniform - 1) as f64
        };
        grid.push(t * len);
    }
    let mut jumps = Vec::new();
    for &(a, _) in &terms.point_forces {
        jumps.push(a.clamp(0.0, len));
    }
    for &(a, _) in &terms.point_couples {
        jumps.push(a.clamp(0.0, len));
    }
    for &(a, _) in &terms.dist_steps {
        grid.push(a.clamp(0.0, len));
    }

    jumps.sort_by(|a, b| a.total_cmp(b));
    jumps.dedup_by(|a, b| (*a - *b).abs() < EPS);
    grid.sort_by(|a, b| a.total_cmp(b));
    grid.dedup_by(|a, b| (*a - *b).abs() < EPS);

    let mut out = Vec::with_capacity(grid.len() + jumps.len() * 2);
    for &x in &grid {
        if !jumps.iter().any(|&j| (x - j).abs() < EPS) {
            out.push((x, CutSide::Right));
        }
    }
    for &j in &jumps {
        if j > EPS {
            out.push((j, CutSide::Left));
        }
        if j < len - EPS {
            out.push((j, CutSide::Right));
        }
    }
    out.sort_by(|a, b| {
        a.0.total_cmp(&b.0)
            .then_with(|| (a.1 as u8).cmp(&(b.1 as u8)))
    });
    out
}

#[allow(clippy::too_many_arguments)]
fn eval_segment_into_soa(
    sid: SegmentId,
    case_idx: u32,
    seg: &AnalyticalSegment,
    len: f64,
    ea: f64,
    gj: f64,
    eiy: f64,
    eiz: f64,
    gay: Option<f64>,
    gaz: Option<f64>,
    f1: [f64; 6],
    u1: [f64; 6],
    terms: &LocalMacaulayTerms,
    stations: &[(f64, CutSide)],
    out: &mut StationQueryResult,
) {
    const EPS: f64 = 1e-11;
    let [fx1, fy1, fz1, mx1, my1, mz1] = f1;
    let [ux0, uy0, uz0, rx0, ry0, rz0] = u1;
    let span_delta = seg.span_fraction_end - seg.span_fraction_start;

    for &(x, side) in stations {
        let include = |a: f64| match side {
            CutSide::Left => a < x - EPS,
            CutSide::Right => a <= x + EPS,
        };

        let (mut n, mut vy, mut vz, mut tx) = (-fx1, fy1, fz1, -mx1);
        let (mut mz, mut my) = (-mz1 + fy1 * x, -my1 - fz1 * x);
        let (mut int_n, mut int_tx) = (-fx1 * x, -mx1 * x);
        let (mut int_vy, mut int_vz) = (fy1 * x, fz1 * x);
        let (mut int_mz, mut dbl_mz) = (
            -mz1 * x + 0.5 * fy1 * x * x,
            -0.5 * mz1 * x * x + (1.0 / 6.0) * fy1 * x.powi(3),
        );
        let (mut int_my, mut dbl_my) = (
            -my1 * x - 0.5 * fz1 * x * x,
            -0.5 * my1 * x * x - (1.0 / 6.0) * fz1 * x.powi(3),
        );

        for &(a, [px, py, pz]) in &terms.point_forces {
            if include(a) {
                let d = (x - a).max(0.0);
                let (d2, d3) = (d * d, d * d * d);
                n -= px;
                int_n -= px * d;
                vy += py;
                int_vy += py * d;
                mz += py * d;
                int_mz += 0.5 * py * d2;
                dbl_mz += (1.0 / 6.0) * py * d3;
                vz += pz;
                int_vz += pz * d;
                my -= pz * d;
                int_my -= 0.5 * pz * d2;
                dbl_my -= (1.0 / 6.0) * pz * d3;
            }
        }
        for &(a, [cx, cy, cz]) in &terms.point_couples {
            if include(a) {
                let d = (x - a).max(0.0);
                let d2 = d * d;
                tx -= cx;
                int_tx -= cx * d;
                mz -= cz;
                int_mz -= cz * d;
                dbl_mz -= 0.5 * cz * d2;
                my -= cy;
                int_my -= cy * d;
                dbl_my -= 0.5 * cy * d2;
            }
        }
        for &(a, [wx, wy, wz]) in &terms.dist_steps {
            if x > a {
                let d = x - a;
                let (d2, d3, d4) = (d * d, d * d * d, d.powi(4));
                n -= wx * d;
                int_n -= 0.5 * wx * d2;
                vy += wy * d;
                int_vy += 0.5 * wy * d2;
                mz += 0.5 * wy * d2;
                int_mz += (1.0 / 6.0) * wy * d3;
                dbl_mz += (1.0 / 24.0) * wy * d4;
                vz += wz * d;
                int_vz += 0.5 * wz * d2;
                my -= 0.5 * wz * d2;
                int_my -= (1.0 / 6.0) * wz * d3;
                dbl_my -= (1.0 / 24.0) * wz * d4;
            }
        }
        for &(a, [mx_r, my_r, mz_r]) in &terms.dist_ramps {
            if x > a {
                let d = x - a;
                let (d2, d3, d4, d5) = (d * d, d.powi(3), d.powi(4), d.powi(5));
                n -= 0.5 * mx_r * d2;
                int_n -= (1.0 / 6.0) * mx_r * d3;
                vy += 0.5 * my_r * d2;
                int_vy += (1.0 / 6.0) * my_r * d3;
                mz += (1.0 / 6.0) * my_r * d3;
                int_mz += (1.0 / 24.0) * my_r * d4;
                dbl_mz += (1.0 / 120.0) * my_r * d5;
                vz += 0.5 * mz_r * d2;
                int_vz += (1.0 / 6.0) * mz_r * d3;
                my -= (1.0 / 6.0) * mz_r * d3;
                int_my -= (1.0 / 24.0) * mz_r * d4;
                dbl_my -= (1.0 / 120.0) * mz_r * d5;
            }
        }
        for &(a, t_step) in &terms.torque_steps {
            if x > a {
                let d = x - a;
                tx -= t_step * d;
                int_tx -= 0.5 * t_step * d * d;
            }
        }

        let sh_uy = gay.filter(|&g| g > 0.0).map_or(0.0, |g| -int_vy / g);
        let sh_uz = gaz.filter(|&g| g > 0.0).map_or(0.0, |g| -int_vz / g);

        out.segment_ids.push(sid);
        out.case_indices.push(case_idx);
        out.station_x_m.push(x);
        out.span_ratio
            .push(seg.span_fraction_start + (x / len) * span_delta);
        out.side_flag.push(side as u8);
        out.n_kn.push(n);
        out.vy_kn.push(vy);
        out.vz_kn.push(vz);
        out.tx_knm.push(tx);
        out.my_knm.push(my);
        out.mz_knm.push(mz);
        out.ux_m.push(ux0 + int_n / ea);
        out.uy_m.push(uy0 + rz0 * x + dbl_mz / eiz + sh_uy);
        out.uz_m.push(uz0 - ry0 * x - dbl_my / eiy + sh_uz);
        out.rx_rad.push(rx0 + int_tx / gj);
        out.ry_rad.push(ry0 + int_my / eiy);
        out.rz_rad.push(rz0 + int_mz / eiz);
    }
}
