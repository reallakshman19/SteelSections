pub mod buckling;
pub mod geom_stiffness;
pub mod ldlt;
pub mod pdelta;
pub mod tangent;

use faer::linalg::solvers::Solve;
use faer::sparse::linalg::solvers::{Llt, SymbolicLlt};
use faer::sparse::{Pair, SparseColMatRef, SymbolicSparseColMat};
use faer::{Mat, Side};
use ss_ir::*;
use std::collections::{BTreeMap, HashMap};
use thiserror::Error;

#[derive(Error, Debug)]
pub enum LinearSolveError {
    #[error("Validation or admission failed with blocking diagnostics")]
    BlockedByDiagnostics(Vec<Diagnostic>),
    #[error("No free degrees of freedom available to solve")]
    NoFreeDofs,
    #[error("Sparse matrix construction failed: {0}")]
    SparseError(String),
    #[error("Stiffness matrix is not positive definite (mechanism or instability)")]
    Unstable { diagnostics: Vec<Diagnostic> },
}

pub struct CompiledTopology {
    pub key: TopologyKey,
    pub n_joints: usize,
    pub n_free: usize,
    pub joint_index_by_id: HashMap<JointId, usize>,
    pub joint_id_by_index: Vec<JointId>,
    pub global_to_free: Vec<Option<usize>>,
    pub free_to_global: Vec<usize>,
    pub is_fixed_zero: Vec<bool>,
    pub is_prescribed: Vec<bool>,
    pub suppressed_gauges: Vec<bool>,
    pub symbolic_mat: SymbolicSparseColMat<usize>,
    pub symbolic_llt: Option<SymbolicLlt<usize>>,
    pub segment_offsets: Vec<[[u32; 12]; 12]>,
    pub spring_slots: Vec<(usize, u32)>,
    pub diagnostics: Vec<Diagnostic>,
}

#[derive(Debug, Clone)]
pub struct SolvedCase {
    pub case_id: CaseId,
    pub is_explicit_zero: bool,
    pub joint_displacements: BTreeMap<JointId, [f64; 6]>,
    pub fixed_reactions: BTreeMap<JointId, [f64; 6]>,
    pub prescribed_reactions: BTreeMap<JointId, [f64; 6]>,
    pub spring_reactions: BTreeMap<JointId, [f64; 6]>,
    pub segment_end_forces_local: BTreeMap<SegmentId, [f64; 12]>,
    pub segment_local_displacements: BTreeMap<SegmentId, [f64; 12]>,
    pub max_release_residual_knm: f64,
    pub force_balance_err_kn: [f64; 3],
    pub moment_balance_err_knm: [f64; 3],
}

#[derive(Debug, Clone)]
pub struct LinearSolveOutput {
    pub topology_key: TopologyKey,
    pub stiffness_key: StiffnessKey,
    pub primary_cases: BTreeMap<CaseId, SolvedCase>,
    pub combinations: BTreeMap<CaseId, SolvedCase>,
    pub diagnostics: Vec<Diagnostic>,
}

struct PreparedSegment {
    id: SegmentId,
    ni: usize,
    nj: usize,
    len: f64,
    rot: [[f64; 3]; 3],
    k_raw: [[f64; 12]; 12],
    k_cond: [[f64; 12]; 12],
    k_glob: [[f64; 12]; 12],
    releases: [bool; 12],
    is_truss: bool,
    mat: MaterialSpec,
    sec: SectionSpec,
}

pub fn compile_topology(
    model: &StructuralModel,
    topo_key: TopologyKey,
) -> Result<CompiledTopology, LinearSolveError> {
    let n_joints = model.joints.len();
    let n_dofs = n_joints * 6;
    let mut joint_index_by_id = HashMap::with_capacity(n_joints);
    let mut joint_id_by_index = Vec::with_capacity(n_joints);
    for (idx, j) in model.joints.iter().enumerate() {
        joint_index_by_id.insert(j.id, idx);
        joint_id_by_index.push(j.id);
    }

    let mut dof_connected = vec![false; n_dofs];
    for seg in &model.segments {
        let ni = joint_index_by_id[&seg.node_i];
        let nj = joint_index_by_id[&seg.node_j];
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

    let mut is_fixed_zero = vec![false; n_dofs];
    let mut is_prescribed = vec![false; n_dofs];
    let mut spring_dofs = Vec::new();
    for sup in &model.supports {
        let Some(&idx) = joint_index_by_id.get(&sup.joint_id) else {
            continue;
        };
        for d in 0..6 {
            let g = idx * 6 + d;
            if sup.prescribed_disp[d].is_some() {
                is_prescribed[g] = true;
            } else if sup.fixed[d] {
                is_fixed_zero[g] = true;
            } else if sup.springs[d].is_some() {
                dof_connected[g] = true;
                spring_dofs.push(g);
            }
        }
    }

    let mut suppressed_gauges = vec![false; n_dofs];
    let mut diagnostics = Vec::new();
    for g in 0..n_dofs {
        if !is_fixed_zero[g] && !is_prescribed[g] && !dof_connected[g] {
            let joint_id = joint_id_by_index[g / 6];
            let dof = (g % 6) as u8;
            if dof >= 3 {
                suppressed_gauges[g] = true;
                diagnostics.push(Diagnostic {
                    severity: Severity::Info,
                    code: DiagnosticCode::DisconnectedGaugeSuppressed { joint_id, dof },
                });
            } else {
                diagnostics.push(Diagnostic {
                    severity: Severity::Error,
                    code: DiagnosticCode::UnrestrainedMechanism { joint_id, dof },
                });
            }
        }
    }
    if diagnostics.iter().any(|d| d.severity == Severity::Error) {
        return Err(LinearSolveError::BlockedByDiagnostics(diagnostics));
    }

    let mut global_to_free = vec![None; n_dofs];
    let mut free_to_global = Vec::new();
    for g in 0..n_dofs {
        if !is_fixed_zero[g] && !is_prescribed[g] && !suppressed_gauges[g] {
            global_to_free[g] = Some(free_to_global.len());
            free_to_global.push(g);
        }
    }
    let n_free = free_to_global.len();
    if n_free == 0 && (n_joints == 0 || model.analysis_mode == AnalysisMode::ElasticBuckling) {
        return Err(LinearSolveError::NoFreeDofs);
    }

    let mut pairs: Vec<Pair<usize, usize>> = Vec::new();
    for seg in &model.segments {
        let d_map = segment_dofs(
            joint_index_by_id[&seg.node_i],
            joint_index_by_id[&seg.node_j],
        );
        for a in 0..12 {
            let Some(fi) = global_to_free[d_map[a]] else {
                continue;
            };
            for b in 0..12 {
                let Some(fj) = global_to_free[d_map[b]] else {
                    continue;
                };
                if fi >= fj {
                    pairs.push(Pair::new(fi, fj));
                }
            }
        }
    }
    for &g in &spring_dofs {
        if let Some(fi) = global_to_free[g] {
            pairs.push(Pair::new(fi, fi));
        }
    }

    let (symbolic_mat, _order) = SymbolicSparseColMat::try_new_from_indices(n_free, n_free, &pairs)
        .map_err(|e| LinearSolveError::SparseError(format!("{e:?}")))?;

    let find_offset = |row: usize, col: usize| -> u32 {
        let col_start = symbolic_mat.col_ptr()[col];
        let rows = symbolic_mat.row_idx_of_col_raw(col);
        let pos = rows
            .binary_search(&row)
            .expect("symbolic CSC missing entry");
        (col_start + pos) as u32
    };

    let mut segment_offsets = Vec::with_capacity(model.segments.len());
    for seg in &model.segments {
        let d_map = segment_dofs(
            joint_index_by_id[&seg.node_i],
            joint_index_by_id[&seg.node_j],
        );
        let mut offs = [[u32::MAX; 12]; 12];
        for a in 0..12 {
            let Some(fi) = global_to_free[d_map[a]] else {
                continue;
            };
            for b in 0..12 {
                let Some(fj) = global_to_free[d_map[b]] else {
                    continue;
                };
                if fi >= fj {
                    offs[a][b] = find_offset(fi, fj);
                }
            }
        }
        segment_offsets.push(offs);
    }

    spring_dofs.sort_unstable();
    spring_dofs.dedup();
    let mut spring_slots = Vec::new();
    for &g in &spring_dofs {
        if let Some(fi) = global_to_free[g] {
            spring_slots.push((g, find_offset(fi, fi)));
        }
    }

    let symbolic_llt = if n_free == 0 {
        // A fully constrained static model needs reaction recovery but no factorization.
        None
    } else {
        Some(
            SymbolicLlt::try_new(symbolic_mat.as_ref(), Side::Lower)
                .map_err(|e| LinearSolveError::SparseError(format!("{e:?}")))?,
        )
    };

    Ok(CompiledTopology {
        key: topo_key,
        n_joints,
        n_free,
        joint_index_by_id,
        joint_id_by_index,
        global_to_free,
        free_to_global,
        is_fixed_zero,
        is_prescribed,
        suppressed_gauges,
        symbolic_mat,
        symbolic_llt,
        segment_offsets,
        spring_slots,
        diagnostics,
    })
}

pub fn solve_linear_static(
    model: &StructuralModel,
    cached_topo: Option<&CompiledTopology>,
) -> Result<LinearSolveOutput, LinearSolveError> {
    let (keys_opt, mut diagnostics) = validate_and_hash_keys(model);
    if model.supports.iter().any(|support| {
        support
            .springs
            .iter()
            .flatten()
            .any(|(_, kind)| *kind != SpringKind::Bilateral)
    }) {
        diagnostics.push(Diagnostic {
            severity: Severity::Error,
            code: DiagnosticCode::UnsupportedFeatureCombination {
                feature_a: "LinearStatic".into(),
                feature_b: "DirectionalSpring".into(),
            },
        });
        return Err(LinearSolveError::BlockedByDiagnostics(diagnostics));
    }
    let Some((topo_key, stiff_key)) = keys_opt else {
        return Err(LinearSolveError::BlockedByDiagnostics(diagnostics));
    };

    let owned_topo;
    let topo = match cached_topo {
        Some(t) if t.key == topo_key => t,
        _ => {
            owned_topo = compile_topology(model, topo_key)?;
            &owned_topo
        }
    };
    if topo.n_free == 0 && model.analysis_mode != AnalysisMode::LinearStatic {
        return Err(LinearSolveError::NoFreeDofs);
    }
    diagnostics.extend(topo.diagnostics.iter().cloned());

    let mat_by_id: HashMap<MaterialId, &MaterialSpec> =
        model.materials.iter().map(|m| (m.id, m)).collect();
    let sec_by_id: HashMap<SectionId, &SectionSpec> =
        model.sections.iter().map(|s| (s.id, s)).collect();
    let port_by_id: HashMap<PortId, &AttachmentPort> =
        model.ports.iter().map(|p| (p.id, p)).collect();

    let mut prep_segs = Vec::with_capacity(model.segments.len());
    for seg in &model.segments {
        let ni = topo.joint_index_by_id[&seg.node_i];
        let nj = topo.joint_index_by_id[&seg.node_j];
        let mat = mat_by_id[&seg.material_id].clone();
        let sec = sec_by_id[&seg.section_id].clone();
        let (len, rot) = local_triad(
            model.joints[ni].coords_m,
            model.joints[nj].coords_m,
            seg.beta_rad,
        );
        let k_raw = local_stiffness(len, &mat, &sec, model.formulation, seg.is_truss);
        let mut k_cond = k_raw;
        if !seg.is_truss
            && seg.releases.iter().any(|&r| r)
            && !condense_releases_impl(&mut k_cond, &mut [], &seg.releases, topo.n_free == 0)
        {
            diagnostics.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::InvalidGeometry {
                    entity: format!("Segment {}", seg.id),
                    detail: "Internal member release stiffness is singular or nonpositive".into(),
                },
            });
            return Err(LinearSolveError::BlockedByDiagnostics(diagnostics));
        }
        let k_glob = rotate_stiffness_to_global(&k_cond, &rot);
        prep_segs.push(PreparedSegment {
            id: seg.id,
            ni,
            nj,
            len,
            rot,
            k_raw,
            k_cond,
            k_glob,
            releases: seg.releases,
            is_truss: seg.is_truss,
            mat,
            sec,
        });
    }

    let n_dofs = topo.n_joints * 6;
    let mut csc_values = vec![0.0_f64; topo.symbolic_mat.compute_nnz()];
    for (s_idx, ps) in prep_segs.iter().enumerate() {
        let offs = &topo.segment_offsets[s_idx];
        for a in 0..12 {
            for b in 0..12 {
                let o = offs[a][b];
                if o != u32::MAX {
                    csc_values[o as usize] += ps.k_glob[a][b];
                }
            }
        }
    }
    let mut spring_k_by_dof = vec![0.0_f64; n_dofs];
    for sup in &model.supports {
        let Some(&idx) = topo.joint_index_by_id.get(&sup.joint_id) else {
            continue;
        };
        for d in 0..6 {
            if let Some((k_val, SpringKind::Bilateral)) = sup.springs[d] {
                spring_k_by_dof[idx * 6 + d] += k_val;
            }
        }
    }
    for &(g_dof, csc_off) in &topo.spring_slots {
        csc_values[csc_off as usize] += spring_k_by_dof[g_dof];
    }

    let llt = topo
        .symbolic_llt
        .as_ref()
        .map(|symbolic| {
            let k_ref = SparseColMatRef::new(topo.symbolic_mat.as_ref(), &csc_values);
            Llt::try_new_with_symbolic(symbolic.clone(), k_ref, Side::Lower).map_err(|_| {
                diagnostics.push(Diagnostic {
                    severity: Severity::Error,
                    code: DiagnosticCode::UnrestrainedMechanism {
                        joint_id: topo.joint_id_by_index[0],
                        dof: 0,
                    },
                });
                LinearSolveError::Unstable {
                    diagnostics: diagnostics.clone(),
                }
            })
        })
        .transpose()?;

    let mut prescribed_values = vec![0.0; n_dofs];
    for support in &model.supports {
        let offset = topo.joint_index_by_id[&support.joint_id] * 6;
        for (dof, value) in support.prescribed_disp.iter().enumerate() {
            if let Some(value) = value {
                prescribed_values[offset + dof] = *value;
            }
        }
    }
    let mut f_prescribed_full = vec![0.0_f64; n_dofs];
    if topo.is_prescribed.iter().any(|&prescribed| prescribed) {
        for ps in &prep_segs {
            let d_map = segment_dofs(ps.ni, ps.nj);
            for r in 0..12 {
                let mut s = 0.0;
                for c in 0..12 {
                    s += ps.k_glob[r][c] * prescribed_values[d_map[c]];
                }
                f_prescribed_full[d_map[r]] += s;
            }
        }
    }

    let case_ids: Vec<CaseId> = model.primary_loads.keys().cloned().collect();
    let mut case_f_full: BTreeMap<CaseId, Vec<f64>> = BTreeMap::new();
    let mut case_fef_raw: BTreeMap<CaseId, Vec<[f64; 12]>> = BTreeMap::new();
    let mut case_fef_cond: BTreeMap<CaseId, Vec<[f64; 12]>> = BTreeMap::new();

    for (cid, lc) in &model.primary_loads {
        let mut f_full = vec![0.0_f64; n_dofs];
        let mut fefs_raw = vec![[0.0; 12]; prep_segs.len()];
        let mut fefs_cond = vec![[0.0; 12]; prep_segs.len()];

        if lc.state != CaseState::ExplicitZero {
            for (&jid, &w) in &lc.joint_wrenches {
                if let Some(&idx) = topo.joint_index_by_id.get(&jid) {
                    for d in 0..6 {
                        f_full[idx * 6 + d] += w[d];
                    }
                }
            }
            for (&pid, &w) in &lc.port_wrenches {
                if let Some(port) = port_by_id.get(&pid) {
                    if let Some(&h_idx) = topo.joint_index_by_id.get(&port.host_joint) {
                        let tw = transport_wrench_once(
                            port.datum_coords_m,
                            model.joints[h_idx].coords_m,
                            w,
                        );
                        for d in 0..6 {
                            f_full[h_idx * 6 + d] += tw[d];
                        }
                    }
                }
            }
            for (s_idx, ps) in prep_segs.iter().enumerate() {
                let mut actions = lc.segment_actions.get(&ps.id).cloned().unwrap_or_default();
                if let Some(sw_y) = lc.selfweight_factor_y {
                    let wy = sw_y * ps.mat.unit_weight_kn_m3 * ps.sec.ax_m2;
                    actions.push(SegmentAction::TrapezoidalForce {
                        basis: LoadBasis::Global,
                        w_start_kn_m: [0.0, wy, 0.0],
                        w_end_kn_m: [0.0, wy, 0.0],
                        x_start_m: 0.0,
                        x_end_m: ps.len,
                    });
                }
                if actions.is_empty() {
                    continue;
                }
                let mut f_raw = [0.0; 12];
                for act in &actions {
                    let f = segment_action_fef(act, ps, model.formulation);
                    for k in 0..12 {
                        f_raw[k] += f[k];
                    }
                }
                let mut f_cond = f_raw;
                if !ps.is_truss && ps.releases.iter().any(|&r| r) {
                    let mut k_tmp = ps.k_raw;
                    condense_releases(&mut k_tmp, std::slice::from_mut(&mut f_cond), &ps.releases);
                }
                let fef_glob = local_vec_to_global(&f_cond, &ps.rot);
                let d_map = segment_dofs(ps.ni, ps.nj);
                for k in 0..12 {
                    f_full[d_map[k]] -= fef_glob[k];
                }
                fefs_raw[s_idx] = f_raw;
                fefs_cond[s_idx] = f_cond;
            }
            for g in 0..n_dofs {
                if topo.suppressed_gauges[g] && f_full[g].abs() > 1e-12 {
                    diagnostics.push(Diagnostic {
                        severity: Severity::Error,
                        code: DiagnosticCode::LoadedDisconnectedGaugeRejected {
                            joint_id: topo.joint_id_by_index[g / 6],
                            dof: (g % 6) as u8,
                            case_id: cid.clone(),
                        },
                    });
                }
            }
        }
        case_f_full.insert(cid.clone(), f_full);
        case_fef_raw.insert(cid.clone(), fefs_raw);
        case_fef_cond.insert(cid.clone(), fefs_cond);
    }

    if diagnostics.iter().any(|d| d.severity == Severity::Error) {
        return Err(LinearSolveError::BlockedByDiagnostics(diagnostics));
    }

    let n_cases = case_ids.len();
    let mut rhs_mat = Mat::<f64>::zeros(topo.n_free, n_cases.max(1));
    for (col, cid) in case_ids.iter().enumerate() {
        let f_full = &case_f_full[cid];
        let is_zero = model.primary_loads[cid].state == CaseState::ExplicitZero;
        for (row, &g) in topo.free_to_global.iter().enumerate() {
            let p_term = if is_zero { 0.0 } else { f_prescribed_full[g] };
            rhs_mat[(row, col)] = f_full[g] - p_term;
        }
    }
    let u_free_mat = llt
        .filter(|_| n_cases > 0)
        .map(|factor| factor.solve(&rhs_mat));

    let mut primary_cases = BTreeMap::new();
    for (col, cid) in case_ids.iter().enumerate() {
        let is_zero = model.primary_loads[cid].state == CaseState::ExplicitZero;
        let mut u_full = vec![0.0_f64; n_dofs];
        if !is_zero {
            if let Some(ref u_mat) = u_free_mat {
                for (row, &g) in topo.free_to_global.iter().enumerate() {
                    u_full[g] = u_mat[(row, col)];
                }
            }
            for g in 0..n_dofs {
                if topo.is_prescribed[g] {
                    u_full[g] = prescribed_values[g];
                }
            }
        }
        let solved = recover_case(
            cid,
            is_zero,
            model,
            topo,
            &prep_segs,
            &u_full,
            &case_f_full[cid],
            &case_fef_raw[cid],
            &case_fef_cond[cid],
            &spring_k_by_dof,
        );
        primary_cases.insert(cid.clone(), solved);
    }

    let mut combinations = BTreeMap::new();
    for (comb_id, comb) in &model.load_combinations {
        combinations.insert(
            comb_id.clone(),
            superpose_combination(comb_id, comb, &primary_cases, topo, &prep_segs),
        );
    }

    Ok(LinearSolveOutput {
        topology_key: topo_key,
        stiffness_key: stiff_key,
        primary_cases,
        combinations,
        diagnostics,
    })
}

#[allow(clippy::too_many_arguments)]
fn recover_case(
    case_id: &str,
    is_explicit_zero: bool,
    model: &StructuralModel,
    topo: &CompiledTopology,
    prep_segs: &[PreparedSegment],
    u_full: &[f64],
    f_full: &[f64],
    fefs_raw: &[[f64; 12]],
    fefs_cond: &[[f64; 12]],
    spring_k_by_dof: &[f64],
) -> SolvedCase {
    let mut joint_displacements = BTreeMap::new();
    for (idx, &jid) in topo.joint_id_by_index.iter().enumerate() {
        let mut u6 = [0.0; 6];
        u6.copy_from_slice(&u_full[idx * 6..idx * 6 + 6]);
        joint_displacements.insert(jid, u6);
    }

    let mut f_int = vec![0.0_f64; topo.n_joints * 6];
    let mut segment_end_forces_local = BTreeMap::new();
    let mut segment_local_displacements = BTreeMap::new();
    let mut max_rel_res = 0.0_f64;

    for (s_idx, ps) in prep_segs.iter().enumerate() {
        let d_map = segment_dofs(ps.ni, ps.nj);
        let mut u_elem_g = [0.0; 12];
        for k in 0..12 {
            u_elem_g[k] = u_full[d_map[k]];
        }
        let u_joint_loc = global_vec_to_local(&u_elem_g, &ps.rot);

        let (u_mem_loc, rel_res) = if !ps.is_truss && ps.releases.iter().any(|&r| r) {
            recover_condensed_end_dofs(&ps.k_raw, &fefs_raw[s_idx], &u_joint_loc, &ps.releases)
        } else {
            (u_joint_loc, 0.0)
        };
        max_rel_res = max_rel_res.max(rel_res);

        let mut f_loc = fefs_cond[s_idx];
        for r in 0..12 {
            for c in 0..12 {
                f_loc[r] += ps.k_cond[r][c] * u_joint_loc[c];
            }
        }
        segment_end_forces_local.insert(ps.id, f_loc);
        segment_local_displacements.insert(ps.id, u_mem_loc);

        for r in 0..12 {
            let mut s = 0.0;
            for c in 0..12 {
                s += ps.k_glob[r][c] * u_elem_g[c];
            }
            f_int[d_map[r]] += s;
        }
    }

    let mut fixed_reactions = BTreeMap::new();
    let mut prescribed_reactions = BTreeMap::new();
    let mut spring_reactions = BTreeMap::new();
    let mut sum_f = [0.0; 3];
    let mut sum_m = [0.0; 3];

    for (idx, &jid) in topo.joint_id_by_index.iter().enumerate() {
        let coords = model.joints[idx].coords_m;
        let (mut r_fix, mut r_pre, mut r_spr) = ([0.0; 6], [0.0; 6], [0.0; 6]);
        let (mut has_fix, mut has_pre, mut has_spr) = (false, false, false);
        for d in 0..6 {
            let g = idx * 6 + d;
            if topo.is_prescribed[g] {
                r_pre[d] = f_int[g] - f_full[g];
                has_pre = true;
            } else if topo.is_fixed_zero[g] {
                r_fix[d] = f_int[g] - f_full[g];
                has_fix = true;
            } else if spring_k_by_dof[g] > 0.0 {
                r_spr[d] = -spring_k_by_dof[g] * u_full[g];
                has_spr = true;
            }
        }
        if has_fix {
            fixed_reactions.insert(jid, r_fix);
        }
        if has_pre {
            prescribed_reactions.insert(jid, r_pre);
        }
        if has_spr {
            spring_reactions.insert(jid, r_spr);
        }

        let net_f = [
            f_full[idx * 6] + r_fix[0] + r_pre[0] + r_spr[0],
            f_full[idx * 6 + 1] + r_fix[1] + r_pre[1] + r_spr[1],
            f_full[idx * 6 + 2] + r_fix[2] + r_pre[2] + r_spr[2],
        ];
        let net_m = [
            f_full[idx * 6 + 3] + r_fix[3] + r_pre[3] + r_spr[3],
            f_full[idx * 6 + 4] + r_fix[4] + r_pre[4] + r_spr[4],
            f_full[idx * 6 + 5] + r_fix[5] + r_pre[5] + r_spr[5],
        ];
        let rxf = cross(coords, net_f);
        for k in 0..3 {
            sum_f[k] += net_f[k];
            sum_m[k] += net_m[k] + rxf[k];
        }
    }

    SolvedCase {
        case_id: case_id.to_string(),
        is_explicit_zero,
        joint_displacements,
        fixed_reactions,
        prescribed_reactions,
        spring_reactions,
        segment_end_forces_local,
        segment_local_displacements,
        max_release_residual_knm: max_rel_res,
        force_balance_err_kn: sum_f,
        moment_balance_err_knm: sum_m,
    }
}

fn superpose_combination(
    comb_id: &str,
    comb: &LoadCombination,
    primary: &BTreeMap<CaseId, SolvedCase>,
    topo: &CompiledTopology,
    prep_segs: &[PreparedSegment],
) -> SolvedCase {
    let mut joint_displacements: BTreeMap<JointId, [f64; 6]> = topo
        .joint_id_by_index
        .iter()
        .map(|&id| (id, [0.0; 6]))
        .collect();
    let mut fixed_reactions: BTreeMap<JointId, [f64; 6]> = BTreeMap::new();
    let mut prescribed_reactions: BTreeMap<JointId, [f64; 6]> = BTreeMap::new();
    let mut spring_reactions: BTreeMap<JointId, [f64; 6]> = BTreeMap::new();
    let mut segment_end_forces_local: BTreeMap<SegmentId, [f64; 12]> =
        prep_segs.iter().map(|s| (s.id, [0.0; 12])).collect();
    let mut segment_local_displacements: BTreeMap<SegmentId, [f64; 12]> =
        prep_segs.iter().map(|s| (s.id, [0.0; 12])).collect();
    let (mut max_rel_res, mut sum_f, mut sum_m) = (0.0_f64, [0.0; 3], [0.0; 3]);

    for (cid, factor) in &comb.factors {
        let Some(p) = primary.get(cid) else { continue };
        for (&jid, u) in &p.joint_displacements {
            let dst = joint_displacements.get_mut(&jid).unwrap();
            for d in 0..6 {
                dst[d] += factor * u[d];
            }
        }
        for (src, dst_map) in [
            (&p.fixed_reactions, &mut fixed_reactions),
            (&p.prescribed_reactions, &mut prescribed_reactions),
            (&p.spring_reactions, &mut spring_reactions),
        ] {
            for (&jid, r) in src {
                let dst = dst_map.entry(jid).or_insert([0.0; 6]);
                for d in 0..6 {
                    dst[d] += factor * r[d];
                }
            }
        }
        for (&sid, f) in &p.segment_end_forces_local {
            let dst = segment_end_forces_local.get_mut(&sid).unwrap();
            for k in 0..12 {
                dst[k] += factor * f[k];
            }
        }
        for (&sid, u) in &p.segment_local_displacements {
            let dst = segment_local_displacements.get_mut(&sid).unwrap();
            for k in 0..12 {
                dst[k] += factor * u[k];
            }
        }
        max_rel_res = max_rel_res.max(factor.abs() * p.max_release_residual_knm);
        for k in 0..3 {
            sum_f[k] += factor * p.force_balance_err_kn[k];
            sum_m[k] += factor * p.moment_balance_err_knm[k];
        }
    }

    SolvedCase {
        case_id: comb_id.to_string(),
        is_explicit_zero: false,
        joint_displacements,
        fixed_reactions,
        prescribed_reactions,
        spring_reactions,
        segment_end_forces_local,
        segment_local_displacements,
        max_release_residual_knm: max_rel_res,
        force_balance_err_kn: sum_f,
        moment_balance_err_knm: sum_m,
    }
}

pub fn local_triad(ci: [f64; 3], cj: [f64; 3], beta_rad: f64) -> (f64, [[f64; 3]; 3]) {
    let dx = cj[0] - ci[0];
    let dy = cj[1] - ci[1];
    let dz = cj[2] - ci[2];
    let len = (dx * dx + dy * dy + dz * dz).sqrt();
    let ex = [dx / len, dy / len, dz / len];
    let horiz = (dx * dx + dz * dz).sqrt();

    let (ey0, ez0) = if horiz > 1e-6 * len {
        let ez = [-ex[2] / (horiz / len), 0.0, ex[0] / (horiz / len)];
        let ey = cross(ez, ex);
        (ey, ez)
    } else {
        let norm = ex[0].hypot(ex[1]);
        let ey = [-ex[1] / norm, ex[0] / norm, 0.0];
        (ey, cross(ex, ey))
    };
    let (sb, cb) = beta_rad.sin_cos();
    let ey = [
        cb * ey0[0] + sb * ez0[0],
        cb * ey0[1] + sb * ez0[1],
        cb * ey0[2] + sb * ez0[2],
    ];
    let ez = [
        -sb * ey0[0] + cb * ez0[0],
        -sb * ey0[1] + cb * ez0[1],
        -sb * ey0[2] + cb * ez0[2],
    ];
    (len, [ex, ey, ez])
}

pub fn local_stiffness(
    len: f64,
    mat: &MaterialSpec,
    sec: &SectionSpec,
    formulation: BeamFormulation,
    is_truss: bool,
) -> [[f64; 12]; 12] {
    let mut k = [[0.0; 12]; 12];
    let ea_l = mat.e_kpa * sec.ax_m2 / len;
    k[0][0] = ea_l;
    k[0][6] = -ea_l;
    k[6][0] = -ea_l;
    k[6][6] = ea_l;
    if is_truss {
        return k;
    }

    let gj_l = mat.g_kpa * sec.ix_m4 / len;
    k[3][3] = gj_l;
    k[3][9] = -gj_l;
    k[9][3] = -gj_l;
    k[9][9] = gj_l;

    let (iy, iz, ay, az) = if sec.axis_swapped {
        (sec.iz_m4, sec.iy_m4, sec.az_m2, sec.ay_m2)
    } else {
        (sec.iy_m4, sec.iz_m4, sec.ay_m2, sec.az_m2)
    };
    let phi_y = match (formulation, ay) {
        (BeamFormulation::Timoshenko, Some(a)) if a > 0.0 => {
            12.0 * mat.e_kpa * iz / (mat.g_kpa * a * len * len)
        }
        _ => 0.0,
    };
    let phi_z = match (formulation, az) {
        (BeamFormulation::Timoshenko, Some(a)) if a > 0.0 => {
            12.0 * mat.e_kpa * iy / (mat.g_kpa * a * len * len)
        }
        _ => 0.0,
    };

    let l2 = len * len;
    let cy = mat.e_kpa * iz / ((1.0 + phi_y) * len.powi(3));
    let by = [
        [12.0 * cy, 6.0 * len * cy, -12.0 * cy, 6.0 * len * cy],
        [
            6.0 * len * cy,
            (4.0 + phi_y) * l2 * cy,
            -6.0 * len * cy,
            (2.0 - phi_y) * l2 * cy,
        ],
        [-12.0 * cy, -6.0 * len * cy, 12.0 * cy, -6.0 * len * cy],
        [
            6.0 * len * cy,
            (2.0 - phi_y) * l2 * cy,
            -6.0 * len * cy,
            (4.0 + phi_y) * l2 * cy,
        ],
    ];
    let idx_y = [1, 5, 7, 11];
    for r in 0..4 {
        for c in 0..4 {
            k[idx_y[r]][idx_y[c]] = by[r][c];
        }
    }

    let cz = mat.e_kpa * iy / ((1.0 + phi_z) * len.powi(3));
    let bz = [
        [12.0 * cz, -6.0 * len * cz, -12.0 * cz, -6.0 * len * cz],
        [
            -6.0 * len * cz,
            (4.0 + phi_z) * l2 * cz,
            6.0 * len * cz,
            (2.0 - phi_z) * l2 * cz,
        ],
        [-12.0 * cz, 6.0 * len * cz, 12.0 * cz, 6.0 * len * cz],
        [
            -6.0 * len * cz,
            (2.0 - phi_z) * l2 * cz,
            6.0 * len * cz,
            (4.0 + phi_z) * l2 * cz,
        ],
    ];
    let idx_z = [2, 4, 8, 10];
    for r in 0..4 {
        for c in 0..4 {
            k[idx_z[r]][idx_z[c]] = bz[r][c];
        }
    }
    k
}

pub fn condense_releases(k: &mut [[f64; 12]; 12], fefs: &mut [[f64; 12]], releases: &[bool; 12]) {
    condense_releases_impl(k, fefs, releases, false);
}

fn condense_releases_impl(
    k: &mut [[f64; 12]; 12],
    fefs: &mut [[f64; 12]],
    releases: &[bool; 12],
    check_internal_stability: bool,
) -> bool {
    let diagonal: [f64; 12] = std::array::from_fn(|index| k[index][index].abs());
    for r in 0..12 {
        if !releases[r] {
            continue;
        }
        let piv = k[r][r];
        if check_internal_stability && (!piv.is_finite() || piv <= 1e-12 * diagonal[r]) {
            return false;
        }
        if piv.abs() < 1e-18 {
            continue;
        }
        for i in 0..12 {
            if i == r {
                continue;
            }
            let f = k[i][r] / piv;
            if f == 0.0 {
                continue;
            }
            for j in 0..12 {
                if j != r {
                    k[i][j] -= f * k[r][j];
                }
            }
            for fef in fefs.iter_mut() {
                fef[i] -= f * fef[r];
            }
        }
        for i in 0..12 {
            k[r][i] = 0.0;
            k[i][r] = 0.0;
        }
        for fef in fefs.iter_mut() {
            fef[r] = 0.0;
        }
    }
    true
}

pub(crate) fn recover_condensed_end_dofs(
    k_raw: &[[f64; 12]; 12],
    fef_raw: &[f64; 12],
    u_joint_loc: &[f64; 12],
    releases: &[bool; 12],
) -> ([f64; 12], f64) {
    let rel: Vec<usize> = (0..12).filter(|&i| releases[i]).collect();
    let m = rel.len();
    let mut a = vec![vec![0.0; m]; m];
    let mut b = vec![0.0; m];
    for (ri, &r) in rel.iter().enumerate() {
        let mut s = fef_raw[r];
        for c in 0..12 {
            if !releases[c] {
                s += k_raw[r][c] * u_joint_loc[c];
            }
        }
        b[ri] = -s;
        for (cj, &c) in rel.iter().enumerate() {
            a[ri][cj] = k_raw[r][c];
        }
    }
    for k in 0..m {
        let mut piv_row = k;
        for i in (k + 1)..m {
            if a[i][k].abs() > a[piv_row][k].abs() {
                piv_row = i;
            }
        }
        a.swap(k, piv_row);
        b.swap(k, piv_row);
        let piv = a[k][k];
        if piv.abs() < 1e-18 {
            continue;
        }
        for i in (k + 1)..m {
            let f = a[i][k] / piv;
            for j in k..m {
                a[i][j] -= f * a[k][j];
            }
            b[i] -= f * b[k];
        }
    }
    let mut x = vec![0.0; m];
    for i in (0..m).rev() {
        let mut s = b[i];
        for j in (i + 1)..m {
            s -= a[i][j] * x[j];
        }
        x[i] = if a[i][i].abs() > 1e-18 {
            s / a[i][i]
        } else {
            0.0
        };
    }
    let mut u_mem = *u_joint_loc;
    for (ri, &r) in rel.iter().enumerate() {
        u_mem[r] = x[ri];
    }
    let mut max_res = 0.0_f64;
    for &r in &rel {
        let mut fr = fef_raw[r];
        for c in 0..12 {
            fr += k_raw[r][c] * u_mem[c];
        }
        max_res = max_res.max(fr.abs());
    }
    (u_mem, max_res)
}

fn segment_action_fef(
    act: &SegmentAction,
    ps: &PreparedSegment,
    formulation: BeamFormulation,
) -> [f64; 12] {
    let to_loc = |basis: LoadBasis, v: [f64; 3]| -> [f64; 3] {
        match basis {
            LoadBasis::Local => v,
            LoadBasis::Global => [
                ps.rot[0][0] * v[0] + ps.rot[0][1] * v[1] + ps.rot[0][2] * v[2],
                ps.rot[1][0] * v[0] + ps.rot[1][1] * v[1] + ps.rot[1][2] * v[2],
                ps.rot[2][0] * v[0] + ps.rot[2][1] * v[1] + ps.rot[2][2] * v[2],
            ],
        }
    };
    let (iy, iz, ay, az) = if ps.sec.axis_swapped {
        (ps.sec.iz_m4, ps.sec.iy_m4, ps.sec.az_m2, ps.sec.ay_m2)
    } else {
        (ps.sec.iy_m4, ps.sec.iz_m4, ps.sec.ay_m2, ps.sec.az_m2)
    };
    let phi_y = match (formulation, ay) {
        (BeamFormulation::Timoshenko, Some(a)) if a > 0.0 => {
            12.0 * ps.mat.e_kpa * iz / (ps.mat.g_kpa * a * ps.len * ps.len)
        }
        _ => 0.0,
    };
    let phi_z = match (formulation, az) {
        (BeamFormulation::Timoshenko, Some(a)) if a > 0.0 => {
            12.0 * ps.mat.e_kpa * iy / (ps.mat.g_kpa * a * ps.len * ps.len)
        }
        _ => 0.0,
    };

    let point_force_fef = |p: [f64; 3], a_pos: f64| -> [f64; 12] {
        let mut fef = [0.0; 12];
        let l = ps.len;
        let a = a_pos.clamp(0.0, l);
        let b = l - a;
        fef[0] = -p[0] * b / l;
        fef[6] = -p[0] * a / l;
        if ps.is_truss {
            fef[1] = -p[1] * b / l;
            fef[7] = -p[1] * a / l;
            fef[2] = -p[2] * b / l;
            fef[8] = -p[2] * a / l;
            return fef;
        }
        let l2 = l * l;
        let dy = 1.0 + phi_y;
        fef[1] = -p[1] * b / (l * dy) * (b * (3.0 * a + b) / l2 + phi_y);
        fef[7] = -p[1] * a / (l * dy) * (a * (a + 3.0 * b) / l2 + phi_y);
        fef[5] = -p[1] * a * b / (l2 * dy) * (b + 0.5 * phi_y * l);
        fef[11] = p[1] * a * b / (l2 * dy) * (a + 0.5 * phi_y * l);

        let dz = 1.0 + phi_z;
        fef[2] = -p[2] * b / (l * dz) * (b * (3.0 * a + b) / l2 + phi_z);
        fef[8] = -p[2] * a / (l * dz) * (a * (a + 3.0 * b) / l2 + phi_z);
        fef[4] = p[2] * a * b / (l2 * dz) * (b + 0.5 * phi_z * l);
        fef[10] = -p[2] * a * b / (l2 * dz) * (a + 0.5 * phi_z * l);
        fef
    };

    match *act {
        SegmentAction::PointForce {
            basis,
            force_kn,
            x_m,
        } => point_force_fef(to_loc(basis, force_kn), x_m),
        SegmentAction::PointCouple {
            basis,
            couple_knm,
            x_m,
        } => {
            let mut fef = [0.0; 12];
            if ps.is_truss {
                return fef;
            }
            let [cx, cy, cz] = to_loc(basis, couple_knm);
            let l = ps.len;
            let a = x_m.clamp(0.0, l);
            let b = l - a;
            let (l2, l3) = (l * l, l * l * l);
            fef[3] = -cx * b / l;
            fef[9] = -cx * a / l;
            let dy = 1.0 + phi_y;
            fef[1] = 6.0 * cz * a * b / (l3 * dy);
            fef[7] = -fef[1];
            fef[5] = -cz * b / (l2 * dy) * (b - 2.0 * a + phi_y * l);
            fef[11] = -cz * a / (l2 * dy) * (a - 2.0 * b + phi_y * l);
            let dz = 1.0 + phi_z;
            fef[2] = -6.0 * cy * a * b / (l3 * dz);
            fef[8] = -fef[2];
            fef[4] = -cy * b / (l2 * dz) * (b - 2.0 * a + phi_z * l);
            fef[10] = -cy * a / (l2 * dz) * (a - 2.0 * b + phi_z * l);
            fef
        }
        SegmentAction::TrapezoidalForce {
            basis,
            w_start_kn_m,
            w_end_kn_m,
            x_start_m,
            x_end_m,
        } => {
            const GP: [f64; 4] = [
                -0.8611363115940526,
                -0.33998104358485626,
                0.33998104358485626,
                0.8611363115940526,
            ];
            const GW: [f64; 4] = [
                0.34785484513745385,
                0.6521451548625461,
                0.6521451548625461,
                0.34785484513745385,
            ];
            let a = x_start_m.clamp(0.0, ps.len);
            let b = x_end_m.clamp(a, ps.len);
            let span = b - a;
            if span <= 1e-12 {
                return [0.0; 12];
            }
            let w0 = to_loc(basis, w_start_kn_m);
            let w1 = to_loc(basis, w_end_kn_m);
            let mut fef = [0.0; 12];
            for i in 0..4 {
                let s = 0.5 * (GP[i] + 1.0);
                let x = a + s * span;
                let wt = 0.5 * span * GW[i];
                let p = [
                    (w0[0] + s * (w1[0] - w0[0])) * wt,
                    (w0[1] + s * (w1[1] - w0[1])) * wt,
                    (w0[2] + s * (w1[2] - w0[2])) * wt,
                ];
                let df = point_force_fef(p, x);
                for k in 0..12 {
                    fef[k] += df[k];
                }
            }
            fef
        }
        SegmentAction::UniformTorque {
            t_knm_m,
            x_start_m,
            x_end_m,
        } => {
            let mut fef = [0.0; 12];
            if ps.is_truss {
                return fef;
            }
            let a = x_start_m.clamp(0.0, ps.len);
            let b = x_end_m.clamp(a, ps.len);
            let total = t_knm_m * (b - a);
            let xm = 0.5 * (a + b);
            fef[3] = -total * (ps.len - xm) / ps.len;
            fef[9] = -total * xm / ps.len;
            fef
        }
    }
}

#[inline]
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}

#[inline]
fn segment_dofs(ni: usize, nj: usize) -> [usize; 12] {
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

pub(crate) fn rotate_stiffness_to_global(
    k_loc: &[[f64; 12]; 12],
    rot: &[[f64; 3]; 3],
) -> [[f64; 12]; 12] {
    let mut t = [[0.0; 12]; 12];
    for blk in 0..4 {
        let o = blk * 3;
        for r in 0..3 {
            for c in 0..3 {
                t[o + r][o + c] = rot[r][c];
            }
        }
    }
    let mut tmp = [[0.0; 12]; 12];
    for i in 0..12 {
        for j in 0..12 {
            let mut s = 0.0;
            for m in 0..12 {
                s += k_loc[i][m] * t[m][j];
            }
            tmp[i][j] = s;
        }
    }
    let mut kg = [[0.0; 12]; 12];
    for i in 0..12 {
        for j in 0..12 {
            let mut s = 0.0;
            for m in 0..12 {
                s += t[m][i] * tmp[m][j];
            }
            kg[i][j] = s;
        }
    }
    kg
}

pub fn local_vec_to_global(v_loc: &[f64; 12], rot: &[[f64; 3]; 3]) -> [f64; 12] {
    let mut vg = [0.0; 12];
    for blk in 0..4 {
        let o = blk * 3;
        for c in 0..3 {
            vg[o + c] = rot[0][c] * v_loc[o] + rot[1][c] * v_loc[o + 1] + rot[2][c] * v_loc[o + 2];
        }
    }
    vg
}

pub(crate) fn global_vec_to_local(v_glob: &[f64; 12], rot: &[[f64; 3]; 3]) -> [f64; 12] {
    let mut vl = [0.0; 12];
    for blk in 0..4 {
        let o = blk * 3;
        for r in 0..3 {
            vl[o + r] =
                rot[r][0] * v_glob[o] + rot[r][1] * v_glob[o + 1] + rot[r][2] * v_glob[o + 2];
        }
    }
    vl
}

pub fn segment_action_fef_pub(
    act: &SegmentAction,
    len: f64,
    rot: &[[f64; 3]; 3],
    mat: &MaterialSpec,
    sec: &SectionSpec,
    is_truss: bool,
    formulation: BeamFormulation,
) -> [f64; 12] {
    let dummy = PreparedSegment {
        id: 0,
        ni: 0,
        nj: 0,
        len,
        rot: *rot,
        k_raw: [[0.0; 12]; 12],
        k_cond: [[0.0; 12]; 12],
        k_glob: [[0.0; 12]; 12],
        releases: [false; 12],
        is_truss,
        mat: mat.clone(),
        sec: sec.clone(),
    };
    segment_action_fef(act, &dummy, formulation)
}
