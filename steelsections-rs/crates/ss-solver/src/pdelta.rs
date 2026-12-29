use crate::geom_stiffness::local_geometric_stiffness;
use crate::ldlt::{NumericSimplicialLdlt, SymbolicSimplicialLdlt};
use crate::tangent::{certify_ldlt_diagonal, TangentCertificate};
use crate::{
    condense_releases, global_vec_to_local, local_stiffness, local_triad, local_vec_to_global,
    recover_condensed_end_dofs, rotate_stiffness_to_global, segment_action_fef_pub,
};
use serde::{Deserialize, Serialize};
use ss_ir::*;
use std::collections::{BTreeMap, HashMap, HashSet};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PDeltaOptions {
    pub max_iters: usize,
    pub force_rel_tol: f64,
    pub moment_rel_tol: f64,
    pub force_abs_floor_kn: f64,
    pub moment_abs_floor_knm: f64,
    pub zero_pivot_rel_tol: f64,
    pub allow_truss_kg: bool,
}

impl Default for PDeltaOptions {
    fn default() -> Self {
        Self {
            max_iters: 30,
            force_rel_tol: 1e-6,
            moment_rel_tol: 1e-6,
            force_abs_floor_kn: 1e-8,
            moment_abs_floor_knm: 1e-8,
            zero_pivot_rel_tol: 1e-11,
            allow_truss_kg: false,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum PDeltaStatus {
    Converged,
    NegativeTangentRejected,
    MechanismDetected,
    ActiveSetOscillation,
    MaxIterationsExceeded,
    IndeterminateTangent,
    BlockedByAdmission,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PDeltaCaseResult {
    pub case_id: CaseId,
    pub status: PDeltaStatus,
    pub iterations: usize,
    pub force_residual_inf_kn: f64,
    pub moment_residual_inf_knm: f64,
    pub force_tol_used_kn: f64,
    pub moment_tol_used_knm: f64,
    pub active_directional_springs: Vec<bool>,
    pub final_tangent_cert: TangentCertificate,
    pub joint_displacements: BTreeMap<JointId, [f64; 6]>,
    pub fixed_reactions: BTreeMap<JointId, [f64; 6]>,
    pub spring_reactions: BTreeMap<JointId, [f64; 6]>,
    pub segment_end_forces_local: BTreeMap<SegmentId, [f64; 12]>,
    pub segment_local_displacements: BTreeMap<SegmentId, [f64; 12]>,
    pub max_release_residual_knm: f64,
    pub segment_axial_forces_kn: BTreeMap<SegmentId, f64>,
    /// External equilibrium verified independently on DISPLACED geometry (x_0 + u).
    pub displaced_force_balance_err_kn: [f64; 3],
    pub displaced_moment_balance_err_knm: [f64; 3],
    pub diagnostics: Vec<Diagnostic>,
}

struct DirSpringSlot {
    global_dof: usize,
    free_dof: usize,
    k_val: f64,
    kind: SpringKind,
}

/// Solves one named combination (or primary case) independently under small-rotation P-Delta
/// with optional directional springs and mandatory final-state LDLT positive-tangent certification.
pub fn solve_pdelta_combination(
    model: &StructuralModel,
    case_id: &str,
    primary_factors: &[(CaseId, f64)],
    opts: &PDeltaOptions,
) -> PDeltaCaseResult {
    if opts.max_iters == 0
        || [
            opts.force_rel_tol,
            opts.moment_rel_tol,
            opts.force_abs_floor_kn,
            opts.moment_abs_floor_knm,
            opts.zero_pivot_rel_tol,
        ]
        .iter()
        .any(|v| !v.is_finite() || *v <= 0.0)
        || opts.zero_pivot_rel_tol >= 1.0
    {
        return blocked_result(
            case_id,
            vec![Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::InvalidGeometry {
                    entity: "P-Delta options".into(),
                    detail: "Invalid convergence tolerance, pivot threshold or iteration limit"
                        .into(),
                },
            }],
        );
    }
    let mut admission_model;
    let model = if model.analysis_mode == AnalysisMode::PDeltaSmallRotation {
        model
    } else {
        admission_model = model.clone();
        admission_model.analysis_mode = AnalysisMode::PDeltaSmallRotation;
        &admission_model
    };
    let (keys, diagnostics) = validate_and_hash_keys(model);
    if keys.is_none() {
        return blocked_result(case_id, diagnostics);
    }
    if primary_factors
        .iter()
        .any(|(primary, factor)| !model.primary_loads.contains_key(primary) || !factor.is_finite())
    {
        return blocked_result(
            case_id,
            vec![Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::InvalidGeometry {
                    entity: format!("Combination {case_id}"),
                    detail: "Unknown primary load case or non-finite factor".into(),
                },
            }],
        );
    }

    let n_joints = model.joints.len();
    let n_dofs = n_joints * 6;
    let joint_idx: HashMap<JointId, usize> = model
        .joints
        .iter()
        .enumerate()
        .map(|(i, j)| (j.id, i))
        .collect();
    let mat_map: HashMap<MaterialId, &MaterialSpec> =
        model.materials.iter().map(|m| (m.id, m)).collect();
    let sec_map: HashMap<SectionId, &SectionSpec> =
        model.sections.iter().map(|s| (s.id, s)).collect();
    let port_map: HashMap<PortId, &AttachmentPort> =
        model.ports.iter().map(|p| (p.id, p)).collect();

    // 2. Partition DOFs & register bilateral + directional spring slots
    let mut is_fixed = vec![false; n_dofs];
    let mut bilat_k = vec![0.0_f64; n_dofs];
    let mut dir_slots_raw: Vec<(usize, f64, SpringKind)> = Vec::new();
    let mut dof_connected = vec![false; n_dofs];

    for seg in &model.segments {
        let (ni, nj) = (joint_idx[&seg.node_i], joint_idx[&seg.node_j]);
        for d in 0..3 {
            dof_connected[ni * 6 + d] = true;
            dof_connected[nj * 6 + d] = true;
        }
        if !seg.is_truss {
            if !(seg.releases[3] && seg.releases[4] && seg.releases[5]) {
                for d in 3..6 {
                    dof_connected[ni * 6 + d] = true;
                }
            }
            if !(seg.releases[9] && seg.releases[10] && seg.releases[11]) {
                for d in 3..6 {
                    dof_connected[nj * 6 + d] = true;
                }
            }
        }
    }
    for sup in &model.supports {
        let Some(&idx) = joint_idx.get(&sup.joint_id) else {
            continue;
        };
        for d in 0..6 {
            let g = idx * 6 + d;
            if sup.fixed[d] {
                is_fixed[g] = true;
            } else if let Some((kv, kind)) = sup.springs[d] {
                dof_connected[g] = true;
                match kind {
                    SpringKind::Bilateral => bilat_k[g] += kv,
                    SpringKind::CompressionOnly { .. } | SpringKind::TensionOnly { .. } => {
                        dir_slots_raw.push((g, kv, kind));
                    }
                }
            }
        }
    }
    let suppressed_gauges: Vec<_> = (0..n_dofs)
        .map(|g| !is_fixed[g] && !dof_connected[g] && (g % 6) >= 3)
        .collect();

    let mut g2f = vec![None; n_dofs];
    let mut f2g = Vec::new();
    let mut f2jd = Vec::new();
    for g in 0..n_dofs {
        if !is_fixed[g] && !suppressed_gauges[g] {
            g2f[g] = Some(f2g.len());
            f2g.push(g);
            f2jd.push((model.joints[g / 6].id, (g % 6) as u8));
        }
    }
    let n_free = f2g.len();
    let dir_slots: Vec<DirSpringSlot> = dir_slots_raw
        .into_iter()
        .filter_map(|(g, k_val, kind)| {
            g2f[g].map(|fi| DirSpringSlot {
                global_dof: g,
                free_dof: fi,
                k_val,
                kind,
            })
        })
        .collect();

    // 3. Precompute segment elastic matrices, rotations, and combined raw FEFs
    struct SegData {
        id: SegmentId,
        ni: usize,
        nj: usize,
        len: f64,
        rot: [[f64; 3]; 3],
        k_e_raw: [[f64; 12]; 12],
        ea_l: f64,
        releases: [bool; 12],
        is_truss: bool,
        fef_raw: [f64; 12],
    }

    let mut segs = Vec::with_capacity(model.segments.len());
    let mut f_ext_nodal = vec![0.0_f64; n_dofs];
    let mut edges: Vec<(usize, usize)> = Vec::new();

    for (cid, fac) in primary_factors {
        let Some(lc) = model.primary_loads.get(cid) else {
            continue;
        };
        if lc.state == CaseState::ExplicitZero || *fac == 0.0 {
            continue;
        }
        for (&jid, &w) in &lc.joint_wrenches {
            if let Some(&idx) = joint_idx.get(&jid) {
                for d in 0..6 {
                    f_ext_nodal[idx * 6 + d] += fac * w[d];
                }
            }
        }
        for (&pid, &w) in &lc.port_wrenches {
            if let Some(port) = port_map.get(&pid) {
                if let Some(&h_idx) = joint_idx.get(&port.host_joint) {
                    let tw =
                        transport_wrench_once(port.datum_coords_m, model.joints[h_idx].coords_m, w);
                    for d in 0..6 {
                        f_ext_nodal[h_idx * 6 + d] += fac * tw[d];
                    }
                }
            }
        }
    }

    for seg in &model.segments {
        let (ni, nj) = (joint_idx[&seg.node_i], joint_idx[&seg.node_j]);
        let mat = mat_map[&seg.material_id];
        let sec = sec_map[&seg.section_id];
        let (len, rot) = local_triad(
            model.joints[ni].coords_m,
            model.joints[nj].coords_m,
            seg.beta_rad,
        );
        let k_e_raw = local_stiffness(len, mat, sec, BeamFormulation::EulerBernoulli, seg.is_truss);

        let mut fef_raw = [0.0; 12];
        for (cid, fac) in primary_factors {
            let Some(lc) = model.primary_loads.get(cid) else {
                continue;
            };
            if lc.state == CaseState::ExplicitZero || *fac == 0.0 {
                continue;
            }
            if let Some(acts) = lc.segment_actions.get(&seg.id) {
                for act in acts {
                    let f = segment_action_fef_pub(
                        act,
                        len,
                        &rot,
                        mat,
                        sec,
                        seg.is_truss,
                        BeamFormulation::EulerBernoulli,
                    );
                    for k in 0..12 {
                        fef_raw[k] += fac * f[k];
                    }
                }
            }
            if let Some(sw_y) = lc.selfweight_factor_y {
                let wy = sw_y * mat.unit_weight_kn_m3 * sec.ax_m2;
                let act = SegmentAction::TrapezoidalForce {
                    basis: LoadBasis::Global,
                    w_start_kn_m: [0.0, wy, 0.0],
                    w_end_kn_m: [0.0, wy, 0.0],
                    x_start_m: 0.0,
                    x_end_m: len,
                };
                let f = segment_action_fef_pub(
                    &act,
                    len,
                    &rot,
                    mat,
                    sec,
                    seg.is_truss,
                    BeamFormulation::EulerBernoulli,
                );
                for k in 0..12 {
                    fef_raw[k] += fac * f[k];
                }
            }
        }

        let d_map = seg_dofs(ni, nj);
        for a in 0..12 {
            let Some(fi) = g2f[d_map[a]] else { continue };
            for b in 0..12 {
                let Some(fj) = g2f[d_map[b]] else { continue };
                if fi >= fj {
                    edges.push((fi, fj));
                }
            }
        }
        segs.push(SegData {
            id: seg.id,
            ni,
            nj,
            len,
            rot,
            k_e_raw,
            ea_l: mat.e_kpa * sec.ax_m2 / len,
            releases: seg.releases,
            is_truss: seg.is_truss,
            fef_raw,
        });
    }
    for d in 0..n_dofs {
        if bilat_k[d] > 0.0 {
            if let Some(fi) = g2f[d] {
                edges.push((fi, fi));
            }
        }
    }
    for s in &dir_slots {
        edges.push((s.free_dof, s.free_dof));
    }

    // Symbolic simplicial LDLT computed ONCE for this combination
    let sym = SymbolicSimplicialLdlt::analyze(n_free, &edges);

    // Helper: assemble tangent triplets & condensed FEFs for given (axial_p, active_springs)
    struct AssembledPDeltaState {
        triplets: Vec<(usize, usize, f64)>,
        kt_globs: Vec<[[f64; 12]; 12]>,
        f_rhs_full: Vec<f64>,
    }
    let local_tangent = |segment: &SegData, axial_force| {
        let geometric = local_geometric_stiffness(
            segment.len,
            axial_force,
            segment.is_truss,
            opts.allow_truss_kg,
        );
        let mut tangent = segment.k_e_raw;
        for r in 0..12 {
            for c in 0..12 {
                tangent[r][c] += geometric[r][c];
            }
        }
        tangent
    };
    let assemble_state = |axial_p: &[f64], active_sp: &[bool]| -> AssembledPDeltaState {
        let mut triplets = Vec::with_capacity(segs.len() * 78 + n_free);
        let mut kt_globs = Vec::with_capacity(segs.len());
        let mut f_rhs_full = f_ext_nodal.clone();

        for (idx, s) in segs.iter().enumerate() {
            let mut kt = local_tangent(s, axial_p[idx]);
            let mut fef_c = s.fef_raw;
            if !s.is_truss && s.releases.iter().any(|&r| r) {
                condense_releases(&mut kt, std::slice::from_mut(&mut fef_c), &s.releases);
            }
            let kt_g = rotate_stiffness_to_global(&kt, &s.rot);
            let fef_g = local_vec_to_global(&fef_c, &s.rot);
            let d_map = seg_dofs(s.ni, s.nj);
            for k in 0..12 {
                f_rhs_full[d_map[k]] -= fef_g[k];
            }
            for a in 0..12 {
                let Some(fi) = g2f[d_map[a]] else { continue };
                for b in 0..12 {
                    let Some(fj) = g2f[d_map[b]] else { continue };
                    if fi >= fj && kt_g[a][b] != 0.0 {
                        triplets.push((fi, fj, kt_g[a][b]));
                    }
                }
            }
            kt_globs.push(kt_g);
        }
        for g in 0..n_dofs {
            if bilat_k[g] > 0.0 {
                if let Some(fi) = g2f[g] {
                    triplets.push((fi, fi, bilat_k[g]));
                }
            }
        }
        for (i, slot) in dir_slots.iter().enumerate() {
            if active_sp[i] {
                triplets.push((slot.free_dof, slot.free_dof, slot.k_val));
            }
        }
        AssembledPDeltaState {
            triplets,
            kt_globs,
            f_rhs_full,
        }
    };

    // 4. Initial linear elastic solve (clean independent active set = all directional springs active)
    let mut active_sp = vec![true; dir_slots.len()];
    let mut axial_p = vec![0.0_f64; segs.len()];
    let state0 = assemble_state(&axial_p, &active_sp);
    let (trip0, f_rhs0) = (state0.triplets, state0.f_rhs_full);
    if let Some(g) = (0..n_dofs).find(|&g| suppressed_gauges[g] && f_rhs0[g].abs() > 1e-12) {
        return blocked_result(
            case_id,
            vec![Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::LoadedDisconnectedGaugeRejected {
                    joint_id: model.joints[g / 6].id,
                    dof: (g % 6) as u8,
                    case_id: case_id.to_string(),
                },
            }],
        );
    }
    let ldlt0 = NumericSimplicialLdlt::factorize(sym.clone(), &trip0, opts.zero_pivot_rel_tol);
    let certify_tangent = |ldlt: &NumericSimplicialLdlt| {
        if n_free == 0 {
            TangentCertificate::NoFreeDegreesOfFreedom
        } else {
            certify_ldlt_diagonal(
                &ldlt.d_diag,
                &ldlt.sym.perm_inv,
                &f2jd,
                opts.zero_pivot_rel_tol,
            )
        }
    };
    let tangent_is_admissible = |cert: &TangentCertificate| {
        matches!(
            cert,
            TangentCertificate::PositiveDefinite { .. }
                | TangentCertificate::NoFreeDegreesOfFreedom
        )
    };
    let cert0 = certify_tangent(&ldlt0);
    if !tangent_is_admissible(&cert0) {
        return failed_tangent_result(case_id, 0, cert0, active_sp);
    }

    let mut rhs_free = vec![0.0_f64; n_free];
    for (row, &g) in f2g.iter().enumerate() {
        rhs_free[row] = f_rhs0[g];
    }
    let mut u_free = vec![0.0_f64; n_free];
    ldlt0.solve(&rhs_free, &mut u_free);

    let mut u_full = vec![0.0_f64; n_dofs];
    for (row, &g) in f2g.iter().enumerate() {
        u_full[g] = u_free[row];
    }

    // Reference external force/moment norms for separate translational & rotational tolerances
    let (mut f_ext_inf, mut m_ext_inf) = (0.0_f64, 0.0_f64);
    for &g in &f2g {
        if (g % 6) < 3 {
            f_ext_inf = f_ext_inf.max(f_rhs0[g].abs());
        } else {
            m_ext_inf = m_ext_inf.max(f_rhs0[g].abs());
        }
    }
    let force_tol = (opts.force_rel_tol * f_ext_inf).max(opts.force_abs_floor_kn);
    let moment_tol = (opts.moment_rel_tol * m_ext_inf).max(opts.moment_abs_floor_knm);

    let mut visited_sets: HashSet<Vec<bool>> = HashSet::new();
    let mut last_cert = cert0;
    let (mut last_rf, mut last_rm) = (f64::INFINITY, f64::INFINITY);

    // 5. Equilibrium Newton-Raphson + active-set iteration loop
    for iter in 1..=opts.max_iters {
        // Update signed axial force N_m (>0 tension, <0 compression) from current u_full
        for (idx, s) in segs.iter().enumerate() {
            let d_map = seg_dofs(s.ni, s.nj);
            let mut ug = [0.0; 12];
            for k in 0..12 {
                ug[k] = u_full[d_map[k]];
            }
            let ul = global_vec_to_local(&ug, &s.rot);
            // Axial tension N = EA/L * (ux2 - ux1) + average axial FEF adjustment
            let n_bar = s.ea_l * (ul[6] - ul[0]) + 0.5 * (s.fef_raw[6] - s.fef_raw[0]);
            axial_p[idx] = n_bar;
        }

        // Test directional spring contact states
        let mut next_active = active_sp.clone();
        for (i, slot) in dir_slots.iter().enumerate() {
            let u_s = u_full[slot.global_dof];
            next_active[i] = match slot.kind {
                SpringKind::CompressionOnly { compression_sign } => {
                    (u_s * compression_sign) >= -1e-12
                }
                SpringKind::TensionOnly { tension_sign } => (u_s * tension_sign) >= -1e-12,
                SpringKind::Bilateral => true,
            };
        }

        // Assemble combined tangent at (axial_p, next_active) and certify LDLT positivity
        let AssembledPDeltaState {
            triplets: trip,
            kt_globs,
            f_rhs_full,
        } = assemble_state(&axial_p, &next_active);
        let ldlt = NumericSimplicialLdlt::factorize(sym.clone(), &trip, opts.zero_pivot_rel_tol);
        let cert = certify_tangent(&ldlt);
        last_cert = cert.clone();
        if !tangent_is_admissible(&cert) {
            return failed_tangent_result(case_id, iter, cert, next_active);
        }

        // Compute consistent internal forces F_int = sum(K_T * u_e) + K_spring * u
        let mut f_int = vec![0.0_f64; n_dofs];
        for (idx, s) in segs.iter().enumerate() {
            let d_map = seg_dofs(s.ni, s.nj);
            let mut ug = [0.0; 12];
            for k in 0..12 {
                ug[k] = u_full[d_map[k]];
            }
            for r in 0..12 {
                let mut sum = 0.0;
                for c in 0..12 {
                    sum += kt_globs[idx][r][c] * ug[c];
                }
                f_int[d_map[r]] += sum;
            }
        }
        for g in 0..n_dofs {
            if bilat_k[g] > 0.0 {
                f_int[g] += bilat_k[g] * u_full[g];
            }
        }
        for (i, slot) in dir_slots.iter().enumerate() {
            if next_active[i] {
                f_int[slot.global_dof] += slot.k_val * u_full[slot.global_dof];
            }
        }

        // Separate unconstrained translational force & rotational moment residuals
        let mut res_free = vec![0.0_f64; n_free];
        let (mut rf_inf, mut rm_inf) = (0.0_f64, 0.0_f64);
        for (row, &g) in f2g.iter().enumerate() {
            let r = f_rhs_full[g] - f_int[g];
            res_free[row] = r;
            let magnitude = if r.is_finite() {
                r.abs()
            } else {
                f64::INFINITY
            };
            if (g % 6) < 3 {
                rf_inf = rf_inf.max(magnitude);
            } else {
                rm_inf = rm_inf.max(magnitude);
            }
        }
        last_rf = rf_inf;
        last_rm = rm_inf;

        // Acceptance gate: BOTH residuals converged + stable active set + certified positive final tangent
        if rf_inf.is_finite()
            && rm_inf.is_finite()
            && rf_inf <= force_tol
            && rm_inf <= moment_tol
            && next_active == active_sp
        {
            // Recover consistent reactions, member end forces, and displaced-geometry equilibrium
            let mut joint_displacements = BTreeMap::new();
            for (idx, j) in model.joints.iter().enumerate() {
                let mut u6 = [0.0; 6];
                u6.copy_from_slice(&u_full[idx * 6..idx * 6 + 6]);
                joint_displacements.insert(j.id, u6);
            }

            let mut segment_end_forces_local = BTreeMap::new();
            let mut segment_local_displacements = BTreeMap::new();
            let mut max_rel_res = 0.0_f64;
            let mut segment_axial_forces_kn = BTreeMap::new();
            for (idx, s) in segs.iter().enumerate() {
                let d_map = seg_dofs(s.ni, s.nj);
                let mut ug = [0.0; 12];
                for k in 0..12 {
                    ug[k] = u_full[d_map[k]];
                }
                let ul = global_vec_to_local(&ug, &s.rot);
                let kt_raw = local_tangent(s, axial_p[idx]);
                let (u_mem_loc, rel_res) = if !s.is_truss && s.releases.iter().any(|&r| r) {
                    recover_condensed_end_dofs(&kt_raw, &s.fef_raw, &ul, &s.releases)
                } else {
                    (ul, 0.0)
                };
                let mut f_loc = s.fef_raw;
                for r in 0..12 {
                    for c in 0..12 {
                        f_loc[r] += kt_raw[r][c] * u_mem_loc[c];
                    }
                }
                segment_end_forces_local.insert(s.id, f_loc);
                segment_axial_forces_kn.insert(s.id, axial_p[idx]);
                max_rel_res = max_rel_res.max(rel_res);
                segment_local_displacements.insert(s.id, u_mem_loc);
            }

            let mut fixed_reactions = BTreeMap::new();
            let mut spring_reactions = BTreeMap::new();
            for (idx, j) in model.joints.iter().enumerate() {
                let (mut rf, mut rs) = ([0.0; 6], [0.0; 6]);
                let (mut hf, mut hs) = (false, false);
                for d in 0..6 {
                    let g = idx * 6 + d;
                    if is_fixed[g] {
                        rf[d] = f_int[g] - f_rhs_full[g];
                        hf = true;
                    } else if bilat_k[g] > 0.0 {
                        rs[d] = -bilat_k[g] * u_full[g];
                        hs = true;
                    }
                }
                if hf {
                    fixed_reactions.insert(j.id, rf);
                }
                if hs {
                    spring_reactions.insert(j.id, rs);
                }
            }
            for (i, slot) in dir_slots.iter().enumerate() {
                if next_active[i] {
                    let jid = model.joints[slot.global_dof / 6].id;
                    let entry = spring_reactions.entry(jid).or_insert([0.0; 6]);
                    entry[slot.global_dof % 6] -= slot.k_val * u_full[slot.global_dof];
                }
            }

            // Independent external balance on DISPLACED geometry x_disp = x_0 + u
            let (mut sum_f, mut sum_m) = ([0.0; 3], [0.0; 3]);
            for (idx, j) in model.joints.iter().enumerate() {
                let x_disp = [
                    j.coords_m[0] + u_full[idx * 6],
                    j.coords_m[1] + u_full[idx * 6 + 1],
                    j.coords_m[2] + u_full[idx * 6 + 2],
                ];
                let rf = fixed_reactions.get(&j.id).copied().unwrap_or([0.0; 6]);
                let rs = spring_reactions.get(&j.id).copied().unwrap_or([0.0; 6]);
                let net_f = [
                    f_rhs_full[idx * 6] + rf[0] + rs[0],
                    f_rhs_full[idx * 6 + 1] + rf[1] + rs[1],
                    f_rhs_full[idx * 6 + 2] + rf[2] + rs[2],
                ];
                let net_m = [
                    f_rhs_full[idx * 6 + 3] + rf[3] + rs[3],
                    f_rhs_full[idx * 6 + 4] + rf[4] + rs[4],
                    f_rhs_full[idx * 6 + 5] + rf[5] + rs[5],
                ];
                let rxf = [
                    x_disp[1] * net_f[2] - x_disp[2] * net_f[1],
                    x_disp[2] * net_f[0] - x_disp[0] * net_f[2],
                    x_disp[0] * net_f[1] - x_disp[1] * net_f[0],
                ];
                for k in 0..3 {
                    sum_f[k] += net_f[k];
                    sum_m[k] += net_m[k] + rxf[k];
                }
            }

            return PDeltaCaseResult {
                case_id: case_id.to_string(),
                status: PDeltaStatus::Converged,
                iterations: iter,
                force_residual_inf_kn: rf_inf,
                moment_residual_inf_knm: rm_inf,
                force_tol_used_kn: force_tol,
                moment_tol_used_knm: moment_tol,
                active_directional_springs: next_active,
                final_tangent_cert: cert,
                joint_displacements,
                fixed_reactions,
                spring_reactions,
                segment_end_forces_local,
                segment_local_displacements,
                max_release_residual_knm: max_rel_res,
                segment_axial_forces_kn,
                displaced_force_balance_err_kn: sum_f,
                displaced_moment_balance_err_knm: sum_m,
                diagnostics: Vec::new(),
            };
        }

        if next_active != active_sp {
            if visited_sets.contains(&next_active) {
                return PDeltaCaseResult {
                    case_id: case_id.to_string(),
                    status: PDeltaStatus::ActiveSetOscillation,
                    iterations: iter,
                    force_residual_inf_kn: rf_inf,
                    moment_residual_inf_knm: rm_inf,
                    force_tol_used_kn: force_tol,
                    moment_tol_used_knm: moment_tol,
                    active_directional_springs: next_active,
                    final_tangent_cert: cert,
                    joint_displacements: BTreeMap::new(),
                    fixed_reactions: BTreeMap::new(),
                    spring_reactions: BTreeMap::new(),
                    segment_end_forces_local: BTreeMap::new(),
                    segment_local_displacements: BTreeMap::new(),
                    max_release_residual_knm: 0.0,
                    segment_axial_forces_kn: BTreeMap::new(),
                    displaced_force_balance_err_kn: [0.0; 3],
                    displaced_moment_balance_err_knm: [0.0; 3],
                    diagnostics: Vec::new(),
                };
            }
            visited_sets.insert(active_sp);
            active_sp = next_active;
        }

        // Newton step: K_T * du = r
        let mut du_free = vec![0.0_f64; n_free];
        ldlt.solve(&res_free, &mut du_free);
        for (row, &g) in f2g.iter().enumerate() {
            u_full[g] += du_free[row];
        }
    }

    PDeltaCaseResult {
        case_id: case_id.to_string(),
        status: PDeltaStatus::MaxIterationsExceeded,
        iterations: opts.max_iters,
        force_residual_inf_kn: last_rf,
        moment_residual_inf_knm: last_rm,
        force_tol_used_kn: force_tol,
        moment_tol_used_knm: moment_tol,
        active_directional_springs: active_sp,
        final_tangent_cert: last_cert,
        joint_displacements: BTreeMap::new(),
        fixed_reactions: BTreeMap::new(),
        spring_reactions: BTreeMap::new(),
        segment_end_forces_local: BTreeMap::new(),
        segment_local_displacements: BTreeMap::new(),
        max_release_residual_knm: 0.0,
        segment_axial_forces_kn: BTreeMap::new(),
        displaced_force_balance_err_kn: [0.0; 3],
        displaced_moment_balance_err_knm: [0.0; 3],
        diagnostics: Vec::new(),
    }
}

fn seg_dofs(ni: usize, nj: usize) -> [usize; 12] {
    let (a, b) = (ni * 6, nj * 6);
    [
        a,
        a + 1,
        a + 2,
        a + 3,
        a + 4,
        a + 5,
        b,
        b + 1,
        b + 2,
        b + 3,
        b + 4,
        b + 5,
    ]
}

fn blocked_result(case_id: &str, diagnostics: Vec<Diagnostic>) -> PDeltaCaseResult {
    PDeltaCaseResult {
        case_id: case_id.to_string(),
        status: PDeltaStatus::BlockedByAdmission,
        iterations: 0,
        force_residual_inf_kn: f64::INFINITY,
        moment_residual_inf_knm: f64::INFINITY,
        force_tol_used_kn: 0.0,
        moment_tol_used_knm: 0.0,
        active_directional_springs: Vec::new(),
        final_tangent_cert: TangentCertificate::Indeterminate {
            reason: "Blocked by admission gate".into(),
        },
        joint_displacements: BTreeMap::new(),
        fixed_reactions: BTreeMap::new(),
        spring_reactions: BTreeMap::new(),
        segment_end_forces_local: BTreeMap::new(),
        segment_local_displacements: BTreeMap::new(),
        max_release_residual_knm: 0.0,
        segment_axial_forces_kn: BTreeMap::new(),
        displaced_force_balance_err_kn: [0.0; 3],
        displaced_moment_balance_err_knm: [0.0; 3],
        diagnostics,
    }
}

fn failed_tangent_result(
    case_id: &str,
    iter: usize,
    cert: TangentCertificate,
    active_sp: Vec<bool>,
) -> PDeltaCaseResult {
    let status = match &cert {
        TangentCertificate::NegativeTangent { .. } => PDeltaStatus::NegativeTangentRejected,
        TangentCertificate::Mechanism { .. } => PDeltaStatus::MechanismDetected,
        _ => PDeltaStatus::IndeterminateTangent,
    };
    PDeltaCaseResult {
        case_id: case_id.to_string(),
        status,
        iterations: iter,
        force_residual_inf_kn: f64::INFINITY,
        moment_residual_inf_knm: f64::INFINITY,
        force_tol_used_kn: 0.0,
        moment_tol_used_knm: 0.0,
        active_directional_springs: active_sp,
        final_tangent_cert: cert,
        joint_displacements: BTreeMap::new(),
        fixed_reactions: BTreeMap::new(),
        spring_reactions: BTreeMap::new(),
        segment_end_forces_local: BTreeMap::new(),
        segment_local_displacements: BTreeMap::new(),
        max_release_residual_knm: 0.0,
        segment_axial_forces_kn: BTreeMap::new(),
        displaced_force_balance_err_kn: [0.0; 3],
        displaced_moment_balance_err_knm: [0.0; 3],
        diagnostics: Vec::new(),
    }
}
