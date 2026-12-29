use crate::sleeper::{
    beam_1d_stiffness, build_sleeper_mesh_nodes, lumped_tributary_lengths, recover_mesh,
    SleeperSolveReceipt, WinklerSleeperSpec,
};
use crate::{check_soil_admission, SoilCapability};
use serde::{Deserialize, Serialize};
use ss_ir::*;
use ss_solver::ldlt::{NumericSimplicialLdlt, SymbolicSimplicialLdlt};
use ss_solver::tangent::{certify_ldlt_diagonal, TangentCertificate};
use ss_solver::{
    condense_releases, local_stiffness, local_triad, local_vec_to_global, segment_action_fef_pub,
};
use std::collections::{BTreeMap, HashMap, HashSet};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BilateralSeatLink {
    pub seat_id: String,
    pub frame_joint_id: JointId,
    pub sleeper_index: usize,
    pub sleeper_x_m: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CoupledSleeperMeshResult {
    pub mesh_label: String,
    pub n_sleeper_elements: usize,
    pub converged: bool,
    pub contact_iters: usize,
    /// Positive = frame pushes downward onto sleeper; negative = uplift pull on sleeper.
    pub signed_seat_forces_on_sleeper_kn: Vec<(String, f64)>,
    pub contact_area_ratio: f64,
    pub max_bearing_pressure_kpa: f64,
    pub max_settlement_m: f64,
    pub max_uplift_m: f64,
    pub max_sleeper_moment_knm: f64,
    pub max_sleeper_shear_kn: f64,
    pub frame_to_sleeper_balance_err_kn: f64,
    pub sleeper_to_soil_balance_err_kn: f64,
    pub frame_joint_displacements: BTreeMap<JointId, [f64; 6]>,
    pub frame_free_residual: f64,
    pub frame_force_residual_xyz_kn: [f64; 3],
    pub frame_moment_residual_xyz_knm: [f64; 3],
    pub sleeper_meshes: Vec<SleeperSolveReceipt>,
    pub diagnostics: Vec<Diagnostic>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CoupledSleeperCaseReceipt {
    pub case_id: String,
    pub coarse: CoupledSleeperMeshResult,
    pub fine: CoupledSleeperMeshResult,
    pub max_pressure_mesh_delta_pct: f64,
    pub max_settlement_mesh_delta_pct: f64,
    pub max_seat_force_mesh_delta_pct: f64,
    pub holds: Vec<Diagnostic>,
}

/// Runs the opt-in first-order simultaneous coupled sleeper study on BOTH coarse and fine sleeper meshes.
/// Links every declared `BilateralSeatLink` by merging the frame joint's vertical `DY` DOF directly with
/// the sleeper node's vertical DOF (zero artificial penalty springs), keeping all other restraints intact.
#[allow(clippy::too_many_arguments)]
pub fn solve_coupled_sleeper_study(
    frame_model: &StructuralModel,
    sleepers: &[WinklerSleeperSpec],
    seat_links: &[BilateralSeatLink],
    case_id: &str,
    primary_factors: &[(CaseId, f64)],
    include_sleeper_self_weight: bool,
    coarse_max_elem_m: f64,
    source_binding_stale: bool,
) -> CoupledSleeperCaseReceipt {
    let is_p_delta = frame_model.analysis_mode == AnalysisMode::PDeltaSmallRotation;
    let mut admission_diags = check_soil_admission(
        SoilCapability::SimultaneousCoupledSleeperFirstOrder,
        is_p_delta,
        source_binding_stale,
    );
    let (_, frame_diagnostics) = validate_and_hash_keys(frame_model);
    admission_diags.extend(frame_diagnostics);
    let mut seat_joints = HashSet::new();
    let mut seat_ids = HashSet::new();
    let invalid_seats = seat_links.iter().enumerate().any(|(index, link)| {
        !seat_ids.insert(&link.seat_id)
            || !seat_joints.insert(link.frame_joint_id)
            || !frame_model
                .joints
                .iter()
                .any(|joint| joint.id == link.frame_joint_id)
            || sleepers.get(link.sleeper_index).is_none_or(|sleeper| {
                !link.sleeper_x_m.is_finite()
                    || !(0.0..=sleeper.length_m).contains(&link.sleeper_x_m)
            })
            || seat_links[..index].iter().any(|other| {
                other.sleeper_index == link.sleeper_index
                    && (other.sleeper_x_m - link.sleeper_x_m).abs() < 1e-6
            })
    });
    if invalid_seats {
        admission_diags.push(Diagnostic {
            severity: Severity::Error,
            code: DiagnosticCode::InvalidGeometry {
                entity: "Coupled sleeper seats".into(),
                detail: "Each seat needs a unique ID, frame joint and valid sleeper position"
                    .into(),
            },
        });
    }
    if frame_model.analysis_mode != AnalysisMode::LinearStatic
        || frame_model
            .supports
            .iter()
            .any(|support| support.prescribed_disp.iter().any(Option::is_some))
        || sleepers
            .iter()
            .any(|sleeper| sleeper.end_restraints.iter().any(|&pinned| pinned))
    {
        admission_diags.push(Diagnostic {
            severity: Severity::Error,
            code: DiagnosticCode::UnsupportedFeatureCombination {
                feature_a: "SimultaneousCoupledSleeper".into(),
                feature_b: "Nonlinear or buckling frame analysis, prescribed frame motion or sleeper end pins".into(),
            },
        });
    }
    if sleepers.is_empty()
        || sleepers
            .iter()
            .any(|sleeper| !crate::sleeper::valid_winkler_spec(sleeper))
        || !coarse_max_elem_m.is_finite()
        || primary_factors.iter().any(|(case, factor)| {
            !frame_model.primary_loads.contains_key(case) || !factor.is_finite()
        })
    {
        admission_diags.push(Diagnostic {
            severity: Severity::Error,
            code: DiagnosticCode::InvalidGeometry {
                entity: "Coupled sleeper study".into(),
                detail: "Invalid sleeper, mesh size or primary factor".into(),
            },
        });
    }
    if admission_diags
        .iter()
        .any(|d| matches!(d.severity, Severity::Error | Severity::Hold))
    {
        let empty = |label: &str| CoupledSleeperMeshResult {
            mesh_label: label.into(),
            n_sleeper_elements: 0,
            converged: false,
            contact_iters: 0,
            signed_seat_forces_on_sleeper_kn: Vec::new(),
            contact_area_ratio: 0.0,
            max_bearing_pressure_kpa: 0.0,
            max_settlement_m: 0.0,
            max_uplift_m: 0.0,
            max_sleeper_moment_knm: 0.0,
            max_sleeper_shear_kn: 0.0,
            frame_to_sleeper_balance_err_kn: 0.0,
            sleeper_to_soil_balance_err_kn: 0.0,
            frame_joint_displacements: BTreeMap::new(),
            frame_free_residual: 0.0,
            frame_force_residual_xyz_kn: [0.0; 3],
            frame_moment_residual_xyz_knm: [0.0; 3],
            sleeper_meshes: Vec::new(),
            diagnostics: admission_diags.clone(),
        };
        return CoupledSleeperCaseReceipt {
            case_id: case_id.to_string(),
            coarse: empty("coarse"),
            fine: empty("fine"),
            max_pressure_mesh_delta_pct: 0.0,
            max_settlement_mesh_delta_pct: 0.0,
            max_seat_force_mesh_delta_pct: 0.0,
            holds: admission_diags,
        };
    }

    let h_coarse = coarse_max_elem_m.max(0.04);
    let h_fine = 0.5 * h_coarse;

    let coarse = solve_single_coupled_mesh(
        "coarse",
        frame_model,
        sleepers,
        seat_links,
        primary_factors,
        include_sleeper_self_weight,
        h_coarse,
    );
    let fine = solve_single_coupled_mesh(
        "fine",
        frame_model,
        sleepers,
        seat_links,
        primary_factors,
        include_sleeper_self_weight,
        h_fine,
    );

    let rel_pct = |a: f64, b: f64| -> f64 {
        let denom = b.abs().max(1e-9);
        if a.abs() < 1e-9 && b.abs() < 1e-9 {
            0.0
        } else {
            100.0 * (a - b).abs() / denom
        }
    };
    let mut max_sf_delta = 0.0_f64;
    for ((_, fc), (_, ff)) in coarse
        .signed_seat_forces_on_sleeper_kn
        .iter()
        .zip(&fine.signed_seat_forces_on_sleeper_kn)
    {
        max_sf_delta = max_sf_delta.max(rel_pct(*fc, *ff));
    }

    CoupledSleeperCaseReceipt {
        case_id: case_id.to_string(),
        max_pressure_mesh_delta_pct: rel_pct(
            coarse.max_bearing_pressure_kpa,
            fine.max_bearing_pressure_kpa,
        ),
        max_settlement_mesh_delta_pct: rel_pct(coarse.max_settlement_m, fine.max_settlement_m),
        max_seat_force_mesh_delta_pct: max_sf_delta,
        coarse,
        fine,
        holds: admission_diags,
    }
}

#[allow(clippy::too_many_arguments)]
fn solve_single_coupled_mesh(
    mesh_label: &str,
    model: &StructuralModel,
    sleepers: &[WinklerSleeperSpec],
    seat_links: &[BilateralSeatLink],
    primary_factors: &[(CaseId, f64)],
    include_sleeper_sw: bool,
    max_elem_m: f64,
) -> CoupledSleeperMeshResult {
    let n_joints = model.joints.len();
    let n_frame_dofs = n_joints * 6;
    let j_idx_map: HashMap<JointId, usize> = model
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

    // 1. Identify frame joints whose DY DOF is released from rigid ground & coupled to a sleeper
    let mut seat_by_joint: HashMap<JointId, &BilateralSeatLink> = HashMap::new();
    for link in seat_links {
        seat_by_joint.insert(link.frame_joint_id, link);
    }

    let mut frame_fixed = vec![false; n_frame_dofs];
    let mut frame_gauge = vec![false; n_frame_dofs];
    let mut frame_bilat_k = vec![0.0_f64; n_frame_dofs];
    let mut dof_conn = vec![false; n_frame_dofs];

    for seg in &model.segments {
        let (ni, nj) = (j_idx_map[&seg.node_i], j_idx_map[&seg.node_j]);
        for d in 0..3 {
            dof_conn[ni * 6 + d] = true;
            dof_conn[nj * 6 + d] = true;
        }
        if !seg.is_truss {
            if !(seg.releases[3] && seg.releases[4] && seg.releases[5]) {
                for d in 3..6 {
                    dof_conn[ni * 6 + d] = true;
                }
            }
            if !(seg.releases[9] && seg.releases[10] && seg.releases[11]) {
                for d in 3..6 {
                    dof_conn[nj * 6 + d] = true;
                }
            }
        }
    }
    for sup in &model.supports {
        let Some(&idx) = j_idx_map.get(&sup.joint_id) else {
            continue;
        };
        let is_seat = seat_by_joint.contains_key(&sup.joint_id);
        for d in 0..6 {
            let g = idx * 6 + d;
            // Release DY (d == 1) on reviewed seat joints so it couples bilaterally to the sleeper!
            if is_seat && d == 1 {
                dof_conn[g] = true;
                continue;
            }
            if sup.fixed[d] {
                frame_fixed[g] = true;
            } else if let Some((kv, SpringKind::Bilateral)) = sup.springs[d] {
                frame_bilat_k[g] += kv;
                dof_conn[g] = true;
            }
        }
    }
    for g in 0..n_frame_dofs {
        if !frame_fixed[g] && !dof_conn[g] && (g % 6) >= 3 {
            frame_fixed[g] = true;
            frame_gauge[g] = true;
        }
    }

    // 2. Assign free DOF indices for frame first
    let mut frame_g2f = vec![None; n_frame_dofs];
    let mut f2jd: Vec<(JointId, u8)> = Vec::new();
    for g in 0..n_frame_dofs {
        if !frame_fixed[g] {
            frame_g2f[g] = Some(f2jd.len());
            f2jd.push((model.joints[g / 6].id, (g % 6) as u8));
        }
    }

    // 3. Build sleeper meshes & merge reviewed seat DY DOFs directly into the frame's free DOF index
    // Sign convention: frame global Y is UP (+uy), so sleeper vertical DOF `uy_s` is ALSO UP (+uy_s).
    // Compression-only ground spring is active when `uy_s <= 0` (downward settlement = -uy_s >= 0).
    struct SleeperMesh {
        spec_idx: usize,
        nodes_x: Vec<f64>,
        trib: Vec<f64>,
        w_free_dofs: Vec<usize>, // Global free DOF for vertical uy_s (UP positive)
        th_free_dofs: Vec<usize>, // Global free DOF for slope d(uy_s)/dx
    }

    let mut sl_meshes = Vec::with_capacity(sleepers.len());
    let mut total_sl_elems = 0usize;

    for (s_idx, sp) in sleepers.iter().enumerate() {
        let mut pinned = sp.seat_positions_m.clone();
        for link in seat_links.iter().filter(|l| l.sleeper_index == s_idx) {
            pinned.push(link.sleeper_x_m);
        }
        let nodes_x = build_sleeper_mesh_nodes(sp.length_m, &pinned, max_elem_m);
        let trib = lumped_tributary_lengths(&nodes_x);
        total_sl_elems += nodes_x.len().saturating_sub(1);

        // Map each seat link on this sleeper to its exact pinned mesh node
        let mut seat_at_node: HashMap<usize, &BilateralSeatLink> = HashMap::new();
        for link in seat_links.iter().filter(|l| l.sleeper_index == s_idx) {
            let (n_idx, _) = nodes_x
                .iter()
                .enumerate()
                .min_by(|(_, a), (_, b)| {
                    (**a - link.sleeper_x_m)
                        .abs()
                        .total_cmp(&(**b - link.sleeper_x_m).abs())
                })
                .unwrap();
            seat_at_node.insert(n_idx, link);
        }

        let mut w_free = Vec::with_capacity(nodes_x.len());
        let mut th_free = Vec::with_capacity(nodes_x.len());
        for n_i in 0..nodes_x.len() {
            let w_dof = if let Some(link) = seat_at_node.get(&n_i) {
                let f_jidx = j_idx_map[&link.frame_joint_id];
                frame_g2f[f_jidx * 6 + 1].expect("seat DY DOF must be free")
            } else {
                let id = f2jd.len();
                f2jd.push((800_000 + (s_idx as u32) * 1000 + n_i as u32, 1));
                id
            };
            w_free.push(w_dof);

            let th_dof = f2jd.len();
            f2jd.push((800_000 + (s_idx as u32) * 1000 + n_i as u32, 5));
            th_free.push(th_dof);
        }
        sl_meshes.push(SleeperMesh {
            spec_idx: s_idx,
            nodes_x,
            trib,
            w_free_dofs: w_free,
            th_free_dofs: th_free,
        });
    }

    let n_total_free = f2jd.len();

    // 4. Assemble frame stiffness + RHS (storing frame K_globs for exact seat force recovery)
    let mut base_triplets: Vec<(usize, usize, f64)> = Vec::new();
    let mut edges: Vec<(usize, usize)> = Vec::new();
    let mut frame_k_globs: Vec<(usize, usize, [[f64; 12]; 12])> = Vec::new();
    let mut f_frame_full = vec![0.0_f64; n_frame_dofs];
    let mut total_frame_ext_up_kn = 0.0_f64;

    for (cid, fac) in primary_factors {
        let Some(lc) = model.primary_loads.get(cid) else {
            continue;
        };
        if lc.state == CaseState::ExplicitZero || *fac == 0.0 {
            continue;
        }
        for (&jid, &w) in &lc.joint_wrenches {
            if let Some(&idx) = j_idx_map.get(&jid) {
                for d in 0..6 {
                    f_frame_full[idx * 6 + d] += fac * w[d];
                }
                total_frame_ext_up_kn += fac * w[1];
            }
        }
        for (&pid, &w) in &lc.port_wrenches {
            if let Some(port) = port_map.get(&pid) {
                if let Some(&h_idx) = j_idx_map.get(&port.host_joint) {
                    let tw =
                        transport_wrench_once(port.datum_coords_m, model.joints[h_idx].coords_m, w);
                    for d in 0..6 {
                        f_frame_full[h_idx * 6 + d] += fac * tw[d];
                    }
                    total_frame_ext_up_kn += fac * tw[1];
                }
            }
        }
    }

    for seg in &model.segments {
        let (ni, nj) = (j_idx_map[&seg.node_i], j_idx_map[&seg.node_j]);
        let mat = mat_map[&seg.material_id];
        let sec = sec_map[&seg.section_id];
        let (len, rot) = local_triad(
            model.joints[ni].coords_m,
            model.joints[nj].coords_m,
            seg.beta_rad,
        );
        let mut k_loc = local_stiffness(len, mat, sec, model.formulation, seg.is_truss);

        let mut f_raw = [0.0; 12];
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
                        model.formulation,
                    );
                    for k in 0..12 {
                        f_raw[k] += fac * f[k];
                    }
                    match *act {
                        SegmentAction::PointForce {
                            basis, force_kn, ..
                        } => {
                            let g = match basis {
                                LoadBasis::Global => force_kn[1],
                                LoadBasis::Local => {
                                    rot[0][1] * force_kn[0]
                                        + rot[1][1] * force_kn[1]
                                        + rot[2][1] * force_kn[2]
                                }
                            };
                            total_frame_ext_up_kn += fac * g;
                        }
                        SegmentAction::TrapezoidalForce {
                            basis,
                            w_start_kn_m,
                            w_end_kn_m,
                            x_start_m,
                            x_end_m,
                        } => {
                            let span =
                                (x_end_m.clamp(0.0, len) - x_start_m.clamp(0.0, len)).max(0.0);
                            let wy0 = match basis {
                                LoadBasis::Global => w_start_kn_m[1],
                                LoadBasis::Local => {
                                    rot[0][1] * w_start_kn_m[0]
                                        + rot[1][1] * w_start_kn_m[1]
                                        + rot[2][1] * w_start_kn_m[2]
                                }
                            };
                            let wy1 = match basis {
                                LoadBasis::Global => w_end_kn_m[1],
                                LoadBasis::Local => {
                                    rot[0][1] * w_end_kn_m[0]
                                        + rot[1][1] * w_end_kn_m[1]
                                        + rot[2][1] * w_end_kn_m[2]
                                }
                            };
                            total_frame_ext_up_kn += fac * 0.5 * (wy0 + wy1) * span;
                        }
                        _ => {}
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
                    model.formulation,
                );
                for k in 0..12 {
                    f_raw[k] += fac * f[k];
                }
                total_frame_ext_up_kn += fac * wy * len;
            }
        }

        if !seg.is_truss && seg.releases.iter().any(|&r| r) {
            condense_releases(&mut k_loc, std::slice::from_mut(&mut f_raw), &seg.releases);
        }
        let fef_glob = local_vec_to_global(&f_raw, &rot);
        let d_map = [
            ni * 6,
            ni * 6 + 1,
            ni * 6 + 2,
            ni * 6 + 3,
            ni * 6 + 4,
            ni * 6 + 5,
            nj * 6,
            nj * 6 + 1,
            nj * 6 + 2,
            nj * 6 + 3,
            nj * 6 + 4,
            nj * 6 + 5,
        ];
        for k in 0..12 {
            f_frame_full[d_map[k]] -= fef_glob[k];
        }

        let k_glob = rotate_12x12(&k_loc, &rot);
        for a in 0..12 {
            let Some(fi) = frame_g2f[d_map[a]] else {
                continue;
            };
            for b in 0..12 {
                let Some(fj) = frame_g2f[d_map[b]] else {
                    continue;
                };
                if fi >= fj && k_glob[a][b] != 0.0 {
                    base_triplets.push((fi, fj, k_glob[a][b]));
                    edges.push((fi, fj));
                }
            }
        }
        frame_k_globs.push((ni, nj, k_glob));
    }
    for g in 0..n_frame_dofs {
        if frame_bilat_k[g] > 0.0 {
            if let Some(fi) = frame_g2f[g] {
                base_triplets.push((fi, fi, frame_bilat_k[g]));
                edges.push((fi, fi));
            }
        }
    }

    // 5. Assemble sleeper beam stiffnesses + sleeper self-weight RHS (global Y up -> downward SW is negative)
    let mut rhs_total = vec![0.0_f64; n_total_free];
    for g in 0..n_frame_dofs {
        if let Some(fi) = frame_g2f[g] {
            rhs_total[fi] += f_frame_full[g];
        }
    }

    let mut soil_slots: Vec<(usize, f64, usize, usize)> = Vec::new(); // (free_dof, k_soil, sl_idx, node_idx)

    for (sm_i, sm) in sl_meshes.iter().enumerate() {
        let sp = &sleepers[sm.spec_idx];
        let ks_b = sp.subgrade_modulus.0 * sp.bearing_width_b_m;
        let n_el = sm.nodes_x.len() - 1;
        for e in 0..n_el {
            let len = sm.nodes_x[e + 1] - sm.nodes_x[e];
            let ke = beam_1d_stiffness(sp.effective_ei_knm2, len);
            let d = [
                sm.w_free_dofs[e],
                sm.th_free_dofs[e],
                sm.w_free_dofs[e + 1],
                sm.th_free_dofs[e + 1],
            ];
            for i in 0..4 {
                for j in 0..=i {
                    let (r, c) = if d[i] >= d[j] {
                        (d[i], d[j])
                    } else {
                        (d[j], d[i])
                    };
                    base_triplets.push((r, c, ke[i][j]));
                    edges.push((r, c));
                }
            }
            if include_sleeper_sw {
                let w_sw = sp.unit_weight_kn_m3 * sp.cross_section_area_m2;
                let f_half = 0.5 * w_sw * len;
                let m_end = w_sw * len * len / 12.0;
                rhs_total[d[0]] -= f_half; // Downward = -Y
                rhs_total[d[1]] -= m_end;
                rhs_total[d[2]] -= f_half;
                rhs_total[d[3]] += m_end;
            }
        }
        for n_i in 0..sm.nodes_x.len() {
            let w_dof = sm.w_free_dofs[n_i];
            soil_slots.push((w_dof, ks_b * sm.trib[n_i], sm_i, n_i));
            edges.push((w_dof, w_dof));
        }
    }

    // 6. Cached symbolic simplicial LDLT + simultaneous compression-only ground active-set loop
    let sym = SymbolicSimplicialLdlt::analyze(n_total_free, &edges);
    let mut active = vec![true; soil_slots.len()];
    let mut visited: HashSet<Vec<bool>> = HashSet::new();
    let mut u_free = vec![0.0_f64; n_total_free];
    let mut converged = false;
    let mut iters = 0usize;
    let mut diags = Vec::new();

    for it in 1..=35 {
        iters = it;
        let mut trip = base_triplets.clone();
        for (idx, &(dof, kv, _, _)) in soil_slots.iter().enumerate() {
            if active[idx] {
                trip.push((dof, dof, kv));
            }
        }
        let ldlt = NumericSimplicialLdlt::factorize(sym.clone(), &trip, 1e-11);
        let cert = certify_ldlt_diagonal(&ldlt.d_diag, &ldlt.sym.perm_inv, &f2jd, 1e-11);
        if !matches!(cert, TangentCertificate::PositiveDefinite { .. }) {
            diags.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::UnrestrainedMechanism {
                    joint_id: 0,
                    dof: 1,
                },
            });
            break;
        }
        ldlt.solve(&rhs_total, &mut u_free);

        // A zero-pressure touchdown cannot stabilize an otherwise open tangent.
        let next_active: Vec<bool> = soil_slots
            .iter()
            .map(|&(dof, _, _, _)| u_free[dof] < -1e-12)
            .collect();
        if next_active == active {
            converged = true;
            break;
        }
        if visited.contains(&next_active) {
            break;
        }
        visited.insert(active);
        active = next_active;
    }

    // 7. Recover frame displacements & exact signed seat forces from frame vertical equilibrium
    let mut u_frame = vec![0.0_f64; n_frame_dofs];
    for g in 0..n_frame_dofs {
        if let Some(fi) = frame_g2f[g] {
            u_frame[g] = u_free[fi];
        }
    }
    let mut frame_joint_displacements = BTreeMap::new();
    for (idx, j) in model.joints.iter().enumerate() {
        let mut u6 = [0.0; 6];
        u6.copy_from_slice(&u_frame[idx * 6..idx * 6 + 6]);
        frame_joint_displacements.insert(j.id, u6);
    }

    let mut f_frame_int = vec![0.0_f64; n_frame_dofs];
    for (ni, nj, kg) in &frame_k_globs {
        let d_map = [
            ni * 6,
            ni * 6 + 1,
            ni * 6 + 2,
            ni * 6 + 3,
            ni * 6 + 4,
            ni * 6 + 5,
            nj * 6,
            nj * 6 + 1,
            nj * 6 + 2,
            nj * 6 + 3,
            nj * 6 + 4,
            nj * 6 + 5,
        ];
        for r in 0..12 {
            let mut s = 0.0;
            for c in 0..12 {
                s += kg[r][c] * u_frame[d_map[c]];
            }
            f_frame_int[d_map[r]] += s;
        }
    }

    let mut signed_seat_forces_on_sleeper_kn = Vec::new();
    let mut sum_seat_down_kn = 0.0_f64;
    for link in seat_links {
        let j_idx = j_idx_map[&link.frame_joint_id];
        let g_dy = j_idx * 6 + 1;
        // Upward reaction exerted by sleeper on frame = (K_frame * u - F_frame_ext)_y
        // Therefore downward force exerted by frame ON sleeper = +(K_frame * u - F_frame_ext)_y
        let f_on_sleeper_down = f_frame_int[g_dy] - f_frame_full[g_dy];
        signed_seat_forces_on_sleeper_kn.push((link.seat_id.clone(), f_on_sleeper_down));
        sum_seat_down_kn += f_on_sleeper_down;
    }

    // 8. Recover each strip from its mesh, seat forces and applied weight.
    let sleeper_meshes: Vec<_> = sl_meshes
        .into_iter()
        .map(|mesh| {
            let spec = &sleepers[mesh.spec_idx];
            let u_down: Vec<_> = mesh
                .w_free_dofs
                .iter()
                .zip(&mesh.th_free_dofs)
                .flat_map(|(&w_dof, &th_dof)| [-u_free[w_dof], -u_free[th_dof]])
                .collect();
            let points: Vec<_> = seat_links
                .iter()
                .zip(&signed_seat_forces_on_sleeper_kn)
                .filter(|(link, _)| link.sleeper_index == mesh.spec_idx)
                .map(|(link, (_, force))| (link.sleeper_x_m, *force))
                .collect();
            let weight = if include_sleeper_sw {
                spec.unit_weight_kn_m3 * spec.cross_section_area_m2
            } else {
                0.0
            };
            recover_mesh(
                spec,
                mesh.nodes_x,
                &u_down,
                &points,
                weight,
                [0.0; 2],
                converged,
                iters,
            )
        })
        .collect();
    let max = |select: fn(&SleeperSolveReceipt) -> f64| {
        sleeper_meshes.iter().map(select).fold(0.0, f64::max)
    };
    let total_len: f64 = sleepers.iter().map(|spec| spec.length_m).sum();
    let contact_len: f64 = sleeper_meshes
        .iter()
        .zip(sleepers)
        .map(|(mesh, spec)| mesh.contact_area_ratio * spec.length_m)
        .sum();

    let mut sum_non_seat_rx_up_kn = 0.0_f64;
    let mut frame_free_residual = 0.0_f64;
    let mut frame_force_residual_xyz_kn = [0.0; 3];
    let mut frame_moment_residual_xyz_knm = [0.0; 3];
    let mut frame_length_scale = 1.0_f64;
    for (idx, joint) in model.joints.iter().enumerate() {
        let g = idx * 6;
        let seat = seat_by_joint.contains_key(&joint.id);
        let mut w = [0.0; 6];
        for (d, component) in w.iter_mut().enumerate() {
            let i = g + d;
            let ground = frame_fixed[i] && !frame_gauge[i];
            let support = ground || (seat && d == 1);
            let spring_force = -frame_bilat_k[i] * u_frame[i];
            let unbalanced = f_frame_int[i] - f_frame_full[i];
            let reaction = if support { unbalanced } else { spring_force };
            if !support {
                frame_free_residual = frame_free_residual.max((unbalanced - reaction).abs());
            }
            if d == 1 && !seat {
                sum_non_seat_rx_up_kn += reaction;
            }
            *component = f_frame_full[i] + reaction;
        }
        let [x, y, z] = joint.coords_m;
        frame_length_scale = frame_length_scale.max(x.abs()).max(y.abs()).max(z.abs());
        let arm = [
            y * w[2] - z * w[1],
            z * w[0] - x * w[2],
            x * w[1] - y * w[0],
        ];
        for d in 0..3 {
            frame_force_residual_xyz_kn[d] += w[d];
            frame_moment_residual_xyz_knm[d] += w[d + 3] + arm[d];
        }
    }
    let frame_to_sleeper_err =
        (total_frame_ext_up_kn + sum_non_seat_rx_up_kn + sum_seat_down_kn).abs();
    let force_scale = f_frame_full.iter().map(|f| f.abs()).sum::<f64>().max(1.0);
    let max_abs = |values: [f64; 3]| values.into_iter().map(f64::abs).fold(0.0, f64::max);
    if converged
        && (frame_free_residual > 1e-6 * force_scale
            || max_abs(frame_force_residual_xyz_kn) > 1e-6 * force_scale
            || max_abs(frame_moment_residual_xyz_knm) > 1e-6 * force_scale * frame_length_scale)
    {
        converged = false;
        diags.push(Diagnostic {
            severity: Severity::Hold,
            code: DiagnosticCode::IncompleteCoverageHold {
                scope: "Coupled sleeper frame equilibrium".into(),
                reason: "Frame free-coordinate, force or moment equilibrium did not close".into(),
            },
        });
    }

    let sleeper_to_soil_err = sleeper_meshes
        .iter()
        .map(|mesh| mesh.total_applied_down_kn - mesh.total_soil_reaction_kn)
        .sum::<f64>()
        .abs();

    CoupledSleeperMeshResult {
        mesh_label: mesh_label.to_string(),
        n_sleeper_elements: total_sl_elems,
        converged,
        contact_iters: iters,
        signed_seat_forces_on_sleeper_kn,
        contact_area_ratio: (contact_len / total_len.max(1e-9)).clamp(0.0, 1.0),
        max_bearing_pressure_kpa: max(|mesh| mesh.max_bearing_pressure_kpa),
        max_settlement_m: max(|mesh| mesh.max_settlement_m),
        max_uplift_m: max(|mesh| mesh.max_uplift_m),
        max_sleeper_moment_knm: max(|mesh| mesh.max_moment_knm),
        max_sleeper_shear_kn: max(|mesh| mesh.max_shear_kn),
        frame_to_sleeper_balance_err_kn: frame_to_sleeper_err,
        sleeper_to_soil_balance_err_kn: sleeper_to_soil_err,
        frame_joint_displacements,
        frame_free_residual,
        frame_force_residual_xyz_kn,
        frame_moment_residual_xyz_knm,
        sleeper_meshes,
        diagnostics: diags,
    }
}

fn rotate_12x12(k_loc: &[[f64; 12]; 12], rot: &[[f64; 3]; 3]) -> [[f64; 12]; 12] {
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
