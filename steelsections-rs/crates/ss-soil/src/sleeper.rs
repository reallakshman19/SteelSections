use crate::SubgradeModulusKnM3;
use serde::{Deserialize, Serialize};
use ss_solver::ldlt::{NumericSimplicialLdlt, SymbolicSimplicialLdlt};
use std::collections::HashSet;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum SleeperKind {
    GroundWinklerRc,
    PedestalRc,
    PedestalSteel,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum SleeperLoadProvenance {
    DirectAction {
        label: String,
    },
    OneWayFrameTransfer {
        source_frame_case_id: String,
        source_joint_id: u32,
        source_binding_blake3: [u8; 32],
        signed_fy_on_sleeper_kn: f64, // Positive = downward on sleeper, negative = uplift
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WinklerSleeperSpec {
    pub kind: SleeperKind,
    pub length_m: f64,
    pub bearing_width_b_m: f64,
    pub concrete_e_kpa: f64,
    pub effective_ei_knm2: f64,
    pub unit_weight_kn_m3: f64,
    pub cross_section_area_m2: f64,
    pub subgrade_modulus: SubgradeModulusKnM3,
    pub seat_positions_m: Vec<f64>,
    pub end_restraints: [bool; 2], // Optional vertical pins at x=0, x=L (for pedestal sleepers)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SleeperPointLoad {
    pub x_m: f64,
    pub p_down_kn: f64, // Positive = downward on sleeper
    pub provenance: SleeperLoadProvenance,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SleeperSolveReceipt {
    pub converged: bool,
    pub iterations: usize,
    pub n_elements: usize,
    pub node_x_m: Vec<f64>,
    pub settlement_m: Vec<f64>, // Positive = downward settlement, negative = uplift
    pub bearing_pressure_kpa: Vec<f64>, // >= 0.0 (compression-only)
    pub contact_area_ratio: f64,
    pub max_bearing_pressure_kpa: f64,
    pub max_settlement_m: f64,
    pub max_uplift_m: f64,
    pub max_moment_knm: f64,
    pub max_shear_kn: f64,
    pub total_applied_down_kn: f64,
    pub total_soil_reaction_kn: f64,
    pub end_pin_reactions_up_kn: [f64; 2],
    pub force_balance_err_kn: f64,
}

/// Generates a sorted 1D sleeper mesh guaranteed to contain `0.0`, `length_m`, and every pinned coordinate.
pub fn build_sleeper_mesh_nodes(length_m: f64, pinned_x: &[f64], max_elem_len_m: f64) -> Vec<f64> {
    let mut pts = vec![0.0, length_m];
    for &x in pinned_x {
        pts.push(x.clamp(0.0, length_m));
    }
    pts.sort_by(|a, b| a.total_cmp(b));
    pts.dedup_by(|a, b| (*a - *b).abs() < 1e-6);

    let h_max = max_elem_len_m.max(0.02);
    let mut nodes = Vec::new();
    for seg in pts.windows(2) {
        let (x0, x1) = (seg[0], seg[1]);
        let span = x1 - x0;
        let n_sub = (span / h_max).ceil().max(1.0) as usize;
        for k in 0..n_sub {
            nodes.push(x0 + span * (k as f64) / (n_sub as f64));
        }
    }
    nodes.push(length_m);
    nodes
}

/// Computes exact lumped tributary length for each 1D mesh node: `L_trib[i] = 0.5*(L_left + L_right)`.
pub fn lumped_tributary_lengths(nodes: &[f64]) -> Vec<f64> {
    let n = nodes.len();
    let mut trib = vec![0.0; n];
    for i in 0..n.saturating_sub(1) {
        let half = 0.5 * (nodes[i + 1] - nodes[i]);
        trib[i] += half;
        trib[i + 1] += half;
    }
    trib
}

/// 4x4 1D Euler-Bernoulli beam stiffness matrix for DOFs `[w1, theta1, w2, theta2]` (w downward positive).
#[inline]
pub fn beam_1d_stiffness(ei: f64, len: f64) -> [[f64; 4]; 4] {
    let l2 = len * len;
    let c = ei / (len * l2);
    [
        [12.0 * c, 6.0 * len * c, -12.0 * c, 6.0 * len * c],
        [6.0 * len * c, 4.0 * l2 * c, -6.0 * len * c, 2.0 * l2 * c],
        [-12.0 * c, -6.0 * len * c, 12.0 * c, -6.0 * len * c],
        [6.0 * len * c, 2.0 * l2 * c, -6.0 * len * c, 4.0 * l2 * c],
    ]
}

pub(crate) fn valid_winkler_spec(spec: &WinklerSleeperSpec) -> bool {
    [
        spec.length_m,
        spec.bearing_width_b_m,
        spec.effective_ei_knm2,
    ]
    .iter()
    .all(|value| value.is_finite() && *value > 0.0)
        && spec.length_m > 1e-6
        && [
            spec.unit_weight_kn_m3,
            spec.cross_section_area_m2,
            spec.subgrade_modulus.0,
        ]
        .iter()
        .all(|value| value.is_finite() && *value >= 0.0)
        && spec
            .seat_positions_m
            .iter()
            .all(|x| (0.0..=spec.length_m).contains(x))
}

/// Solves a standalone or one-way reaction-transferred ground Winkler sleeper with compression-only contact.
pub fn solve_standalone_winkler_sleeper(
    spec: &WinklerSleeperSpec,
    loads: &[SleeperPointLoad],
    include_self_weight: bool,
    max_elem_len_m: f64,
) -> SleeperSolveReceipt {
    if !valid_winkler_spec(spec)
        || !max_elem_len_m.is_finite()
        || loads
            .iter()
            .any(|load| !(0.0..=spec.length_m).contains(&load.x_m) || !load.p_down_kn.is_finite())
    {
        return SleeperSolveReceipt {
            converged: false,
            iterations: 0,
            n_elements: 0,
            node_x_m: Vec::new(),
            settlement_m: Vec::new(),
            bearing_pressure_kpa: Vec::new(),
            contact_area_ratio: 0.0,
            max_bearing_pressure_kpa: 0.0,
            max_settlement_m: 0.0,
            max_uplift_m: 0.0,
            max_moment_knm: 0.0,
            max_shear_kn: 0.0,
            total_applied_down_kn: 0.0,
            total_soil_reaction_kn: 0.0,
            end_pin_reactions_up_kn: [0.0; 2],
            force_balance_err_kn: f64::INFINITY,
        };
    }
    let mut pinned = spec.seat_positions_m.clone();
    for ld in loads {
        pinned.push(ld.x_m);
    }
    let nodes = build_sleeper_mesh_nodes(spec.length_m, &pinned, max_elem_len_m);
    let n_nodes = nodes.len();
    let n_elems = n_nodes - 1;
    let trib = lumped_tributary_lengths(&nodes);
    let n_dofs = n_nodes * 2; // [w0, th0, w1, th1, ...]

    // Eliminate vertical pin DOFs while retaining rotations in the sparse system.
    let mut pinned_dofs = vec![false; n_dofs];
    pinned_dofs[0] = spec.end_restraints[0];
    pinned_dofs[n_dofs - 2] = spec.end_restraints[1];
    // Assemble fixed beam stiffness triplets (lower triangle) + symbolic LDLT
    let mut base_triplets = Vec::with_capacity(n_elems * 10);
    let mut edges = Vec::with_capacity(n_elems * 10 + n_nodes);
    for e in 0..n_elems {
        let len = nodes[e + 1] - nodes[e];
        let ke = beam_1d_stiffness(spec.effective_ei_knm2, len);
        let d = [e * 2, e * 2 + 1, (e + 1) * 2, (e + 1) * 2 + 1];
        for i in 0..4 {
            for j in 0..=i {
                if !pinned_dofs[d[i]] && !pinned_dofs[d[j]] {
                    base_triplets.push((d[i], d[j], ke[i][j]));
                    edges.push((d[i], d[j]));
                } else if i == j && pinned_dofs[d[i]] {
                    base_triplets.push((d[i], d[i], ke[i][i]));
                    edges.push((d[i], d[i]));
                }
            }
        }
    }
    for i in 0..n_nodes {
        edges.push((i * 2, i * 2));
    }
    let sym = SymbolicSimplicialLdlt::analyze(n_dofs, &edges);

    // Assemble consistent RHS vector (downward positive)
    let mut rhs = vec![0.0_f64; n_dofs];
    let mut total_applied = 0.0_f64;
    if include_self_weight {
        let w_sw = spec.unit_weight_kn_m3 * spec.cross_section_area_m2;
        for e in 0..n_elems {
            let len = nodes[e + 1] - nodes[e];
            let f_half = 0.5 * w_sw * len;
            let m_end = w_sw * len * len / 12.0;
            rhs[e * 2] += f_half;
            rhs[e * 2 + 1] += m_end;
            rhs[(e + 1) * 2] += f_half;
            rhs[(e + 1) * 2 + 1] -= m_end;
            total_applied += w_sw * len;
        }
    }
    for ld in loads {
        // Locate exact pinned node
        if let Some((idx, _)) = nodes
            .iter()
            .enumerate()
            .min_by(|(_, a), (_, b)| (**a - ld.x_m).abs().total_cmp(&(**b - ld.x_m).abs()))
        {
            rhs[idx * 2] += ld.p_down_kn;
            total_applied += ld.p_down_kn;
        }
    }

    let mut rhs_free = rhs.clone();
    for (dof, pinned) in pinned_dofs.iter().enumerate() {
        if *pinned {
            rhs_free[dof] = 0.0;
        }
    }

    // Compression-only Winkler spring active-set loop (cached symbolic LDLT)
    let ks_b = spec.subgrade_modulus.0 * spec.bearing_width_b_m;
    let mut active = vec![true; n_nodes];
    let mut visited: HashSet<Vec<bool>> = HashSet::new();
    let mut u = vec![0.0_f64; n_dofs];
    let mut converged = false;
    let mut iters = 0usize;

    for it in 1..=35 {
        iters = it;
        let mut triplets = base_triplets.clone();
        for i in 0..n_nodes {
            if active[i] && !pinned_dofs[i * 2] {
                triplets.push((i * 2, i * 2, ks_b * trib[i]));
            }
        }
        let ldlt = NumericSimplicialLdlt::factorize(sym.clone(), &triplets, 1e-11);
        if ldlt.zero_pivot_detected || ldlt.d_diag.iter().any(|&d| !d.is_finite() || d <= 0.0) {
            break; // Complete liftoff / loss of equilibrium
        }
        ldlt.solve(&rhs_free, &mut u);

        let next_active: Vec<bool> = (0..n_nodes).map(|i| u[i * 2] >= -1e-12).collect();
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

    // Post-process bearing pressure, contact ratio, internal shear & bending moment
    let mut settlement_m = Vec::with_capacity(n_nodes);
    let mut bearing_pressure_kpa = Vec::with_capacity(n_nodes);
    let mut contact_len = 0.0_f64;
    let mut total_soil_rx = 0.0_f64;
    let (mut max_q, mut max_settle, mut max_uplift) = (0.0_f64, 0.0_f64, 0.0_f64);

    for i in 0..n_nodes {
        let w = u[i * 2];
        settlement_m.push(w);
        if active[i] && w > 0.0 {
            let q = spec.subgrade_modulus.0 * w;
            bearing_pressure_kpa.push(q);
            max_q = max_q.max(q);
            max_settle = max_settle.max(w);
            contact_len += trib[i];
            total_soil_rx += q * spec.bearing_width_b_m * trib[i];
        } else {
            bearing_pressure_kpa.push(0.0);
            if w < 0.0 {
                max_uplift = max_uplift.max(-w);
            }
        }
    }

    let (mut max_m, mut max_v) = (0.0_f64, 0.0_f64);
    let mut end_pin_reactions = [0.0; 2];
    let distributed_load = if include_self_weight {
        spec.unit_weight_kn_m3 * spec.cross_section_area_m2
    } else {
        0.0
    };
    for e in 0..n_elems {
        let len = nodes[e + 1] - nodes[e];
        let ke = beam_1d_stiffness(spec.effective_ei_knm2, len);
        let ue = [u[e * 2], u[e * 2 + 1], u[(e + 1) * 2], u[(e + 1) * 2 + 1]];
        let mut fe = [0.0; 4];
        for r in 0..4 {
            for c in 0..4 {
                fe[r] += ke[r][c] * ue[c];
            }
        }
        if e == 0 && spec.end_restraints[0] {
            end_pin_reactions[0] = rhs[0] - fe[0];
        }
        if e + 1 == n_elems && spec.end_restraints[1] {
            end_pin_reactions[1] = rhs[n_dofs - 2] - fe[2];
        }
        let half_force = distributed_load * len / 2.0;
        let end_moment = distributed_load * len * len / 12.0;
        fe[0] -= half_force;
        fe[1] -= end_moment;
        fe[2] -= half_force;
        fe[3] += end_moment;
        max_v = max_v.max(fe[0].abs()).max(fe[2].abs());
        max_m = max_m.max(fe[1].abs()).max(fe[3].abs());
        if distributed_load != 0.0 {
            let zero_shear_x = -fe[0] / distributed_load;
            if zero_shear_x > 0.0 && zero_shear_x < len {
                let moment = -fe[1]
                    + fe[0] * zero_shear_x
                    + distributed_load * zero_shear_x * zero_shear_x / 2.0;
                max_m = max_m.max(moment.abs());
            }
        }
    }

    SleeperSolveReceipt {
        converged,
        iterations: iters,
        n_elements: n_elems,
        node_x_m: nodes,
        settlement_m,
        bearing_pressure_kpa,
        contact_area_ratio: (contact_len / spec.length_m.max(1e-9)).clamp(0.0, 1.0),
        max_bearing_pressure_kpa: max_q,
        max_settlement_m: max_settle,
        max_uplift_m: max_uplift,
        max_moment_knm: max_m,
        max_shear_kn: max_v,
        total_applied_down_kn: total_applied,
        total_soil_reaction_kn: total_soil_rx,
        end_pin_reactions_up_kn: end_pin_reactions,
        force_balance_err_kn: (total_applied
            - total_soil_rx
            - end_pin_reactions.iter().sum::<f64>())
        .abs(),
    }
}
