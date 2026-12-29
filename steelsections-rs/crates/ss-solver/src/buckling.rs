use crate::geom_stiffness::local_geometric_stiffness;
use crate::ldlt::{NumericSimplicialLdlt, SymUpperCsc, SymbolicSimplicialLdlt};
use crate::tangent::{certify_ldlt_diagonal, TangentCertificate};
use crate::{condense_releases, local_stiffness, local_triad, rotate_stiffness_to_global};
use faer::Mat;
use serde::{Deserialize, Serialize};
use ss_ir::*;
use std::collections::{BTreeMap, HashMap};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EigenPair {
    pub lambda_cr: f64,
    pub mode_shape: Vec<f64>,
    pub normalized_residual: f64,
    pub rayleigh_mismatch: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum BucklingStatus {
    Converged(Vec<EigenPair>),
    NoCompressionModes,
    Inconclusive { reason: String, best_residual: f64 },
    ElasticStiffnessNotSpd,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CoarseFineBucklingReceipt {
    pub coarse_n_dofs: usize,
    pub fine_n_dofs: usize,
    pub fine_subdivisions_per_segment: usize,
    pub coarse: BucklingStatus,
    pub fine: BucklingStatus,
    pub coarse_to_fine_ratio: Option<f64>,
}

/// Runs elastic buckling separately from P-Delta on both the coarse authored mesh and a
/// subdivided fine mesh (default 4 sub-elements per frame segment), preserving signed axial forces.
pub fn solve_elastic_buckling_coarse_fine(
    model: &StructuralModel,
    axial_forces_by_segment: &BTreeMap<SegmentId, f64>,
    n_modes: usize,
    fine_subdivisions: usize,
    residual_tol: f64,
    allow_truss_kg: bool,
) -> CoarseFineBucklingReceipt {
    let sub = fine_subdivisions.max(2);
    let invalid_reason = if model.formulation != BeamFormulation::EulerBernoulli {
        Some("Elastic buckling requires an Euler-Bernoulli frame")
    } else if model.supports.iter().any(|support| {
        support
            .springs
            .iter()
            .flatten()
            .any(|(_, kind)| *kind != SpringKind::Bilateral)
    }) {
        Some("Elastic buckling does not support directional springs")
    } else if validate_and_hash_keys(model).0.is_none()
        || model.segments.iter().any(|segment| {
            axial_forces_by_segment
                .get(&segment.id)
                .is_none_or(|force| !force.is_finite())
        })
        || n_modes == 0
        || !residual_tol.is_finite()
        || residual_tol <= 0.0
    {
        Some("Invalid buckling model, axial-force state or eigensolver options")
    } else {
        None
    };
    if let Some(reason) = invalid_reason {
        let status = BucklingStatus::Inconclusive {
            reason: reason.into(),
            best_residual: f64::INFINITY,
        };
        return CoarseFineBucklingReceipt {
            coarse_n_dofs: 0,
            fine_n_dofs: 0,
            fine_subdivisions_per_segment: sub,
            coarse: status.clone(),
            fine: status,
            coarse_to_fine_ratio: None,
        };
    }
    let (coarse_n, coarse) = solve_buckling_single_mesh(
        model,
        axial_forces_by_segment,
        1,
        n_modes,
        residual_tol,
        allow_truss_kg,
    );
    let (fine_n, fine) = solve_buckling_single_mesh(
        model,
        axial_forces_by_segment,
        sub,
        n_modes,
        residual_tol,
        allow_truss_kg,
    );

    let ratio = match (&coarse, &fine) {
        (BucklingStatus::Converged(c), BucklingStatus::Converged(f))
            if !c.is_empty() && !f.is_empty() && f[0].lambda_cr > 1e-12 =>
        {
            Some(c[0].lambda_cr / f[0].lambda_cr)
        }
        _ => None,
    };

    CoarseFineBucklingReceipt {
        coarse_n_dofs: coarse_n,
        fine_n_dofs: fine_n,
        fine_subdivisions_per_segment: sub,
        coarse,
        fine,
        coarse_to_fine_ratio: ratio,
    }
}

fn solve_buckling_single_mesh(
    model: &StructuralModel,
    axial_forces: &BTreeMap<SegmentId, f64>,
    subdiv: usize,
    n_modes: usize,
    residual_tol: f64,
    allow_truss_kg: bool,
) -> (usize, BucklingStatus) {
    // Build subdivided joint & segment lists while preserving releases at physical ends only
    let mut coords: Vec<[f64; 3]> = model.joints.iter().map(|j| j.coords_m).collect();
    let mut j_ids: Vec<JointId> = model.joints.iter().map(|j| j.id).collect();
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

    struct SubSeg {
        ni: usize,
        nj: usize,
        mat_id: MaterialId,
        sec_id: SectionId,
        beta_rad: f64,
        is_truss: bool,
        releases: [bool; 12],
        axial_p: f64,
    }

    let mut sub_segs = Vec::with_capacity(model.segments.len() * subdiv);
    let mut next_synth_jid = 900_000_000u32;

    for seg in &model.segments {
        let ni0 = j_idx_map[&seg.node_i];
        let nj0 = j_idx_map[&seg.node_j];
        let p_ax = axial_forces.get(&seg.id).copied().unwrap_or(0.0);
        let k_sub = if seg.is_truss { 1 } else { subdiv };
        if k_sub == 1 {
            sub_segs.push(SubSeg {
                ni: ni0,
                nj: nj0,
                mat_id: seg.material_id,
                sec_id: seg.section_id,
                beta_rad: seg.beta_rad,
                is_truss: seg.is_truss,
                releases: seg.releases,
                axial_p: p_ax,
            });
        } else {
            let (ci, cj) = (coords[ni0], coords[nj0]);
            let mut prev = ni0;
            for step in 1..=k_sub {
                let next = if step == k_sub {
                    nj0
                } else {
                    let t = step as f64 / k_sub as f64;
                    let c_mid = [
                        ci[0] + t * (cj[0] - ci[0]),
                        ci[1] + t * (cj[1] - ci[1]),
                        ci[2] + t * (cj[2] - ci[2]),
                    ];
                    let id = coords.len();
                    coords.push(c_mid);
                    j_ids.push(next_synth_jid);
                    next_synth_jid += 1;
                    id
                };
                let mut rel = [false; 12];
                if step == 1 {
                    rel[..6].copy_from_slice(&seg.releases[..6]);
                }
                if step == k_sub {
                    rel[6..].copy_from_slice(&seg.releases[6..]);
                }
                sub_segs.push(SubSeg {
                    ni: prev,
                    nj: next,
                    mat_id: seg.material_id,
                    sec_id: seg.section_id,
                    beta_rad: seg.beta_rad,
                    is_truss: false,
                    releases: rel,
                    axial_p: p_ax,
                });
                prev = next;
            }
        }
    }

    let n_joints = coords.len();
    let n_dofs = n_joints * 6;
    let mut is_fixed = vec![false; n_dofs];
    let mut bilat_k = vec![0.0_f64; n_dofs];
    let mut dof_conn = vec![false; n_dofs];

    for s in &sub_segs {
        for d in 0..3 {
            dof_conn[s.ni * 6 + d] = true;
            dof_conn[s.nj * 6 + d] = true;
        }
        if !s.is_truss {
            if !(s.releases[3] && s.releases[4] && s.releases[5]) {
                for d in 3..6 {
                    dof_conn[s.ni * 6 + d] = true;
                }
            }
            if !(s.releases[9] && s.releases[10] && s.releases[11]) {
                for d in 3..6 {
                    dof_conn[s.nj * 6 + d] = true;
                }
            }
        }
    }
    for sup in &model.supports {
        let Some(&idx) = j_idx_map.get(&sup.joint_id) else {
            continue;
        };
        for d in 0..6 {
            let g = idx * 6 + d;
            if sup.fixed[d] || sup.prescribed_disp[d].is_some() {
                is_fixed[g] = true;
            } else if let Some((kv, SpringKind::Bilateral)) = sup.springs[d] {
                bilat_k[g] += kv;
                dof_conn[g] = true;
            }
        }
    }
    for g in 0..n_dofs {
        if !is_fixed[g] && !dof_conn[g] && (g % 6) >= 3 {
            is_fixed[g] = true;
        }
    }

    let mut g2f = vec![None; n_dofs];
    let mut f2jd = Vec::new();
    for g in 0..n_dofs {
        if !is_fixed[g] {
            g2f[g] = Some(f2jd.len());
            f2jd.push((j_ids[g / 6], (g % 6) as u8));
        }
    }
    let n_free = f2jd.len();
    if n_free == 0 {
        return (0, BucklingStatus::ElasticStiffnessNotSpd);
    }

    let mut ke_triplets = Vec::new();
    let mut neg_kg_triplets = Vec::new();
    let mut edges = Vec::new();

    for s in &sub_segs {
        let mat = mat_map[&s.mat_id];
        let sec = sec_map[&s.sec_id];
        let (len, rot) = local_triad(coords[s.ni], coords[s.nj], s.beta_rad);
        let mut ke_loc =
            local_stiffness(len, mat, sec, BeamFormulation::EulerBernoulli, s.is_truss);
        let mut kg_loc = local_geometric_stiffness(len, s.axial_p, s.is_truss, allow_truss_kg);

        if !s.is_truss && s.releases.iter().any(|&r| r) {
            // Symmetric elastic projection C^T k_g C for released members
            let (ke_c, kg_c) = project_released_pair(&ke_loc, &kg_loc, &s.releases);
            ke_loc = ke_c;
            kg_loc = kg_c;
        }
        let ke_g = rotate_stiffness_to_global(&ke_loc, &rot);
        let kg_g = rotate_stiffness_to_global(&kg_loc, &rot);
        let d_map = [
            s.ni * 6,
            s.ni * 6 + 1,
            s.ni * 6 + 2,
            s.ni * 6 + 3,
            s.ni * 6 + 4,
            s.ni * 6 + 5,
            s.nj * 6,
            s.nj * 6 + 1,
            s.nj * 6 + 2,
            s.nj * 6 + 3,
            s.nj * 6 + 4,
            s.nj * 6 + 5,
        ];
        for a in 0..12 {
            let Some(fi) = g2f[d_map[a]] else { continue };
            for b in 0..12 {
                let Some(fj) = g2f[d_map[b]] else { continue };
                if fi >= fj {
                    if ke_g[a][b] != 0.0 {
                        ke_triplets.push((fi, fj, ke_g[a][b]));
                        edges.push((fi, fj));
                    }
                    if kg_g[a][b] != 0.0 {
                        neg_kg_triplets.push((fi, fj, -kg_g[a][b]));
                    }
                }
            }
        }
    }
    for g in 0..n_dofs {
        if bilat_k[g] > 0.0 {
            if let Some(fi) = g2f[g] {
                ke_triplets.push((fi, fi, bilat_k[g]));
                edges.push((fi, fi));
            }
        }
    }

    let sym = SymbolicSimplicialLdlt::analyze(n_free, &edges);
    let ldlt_ke = NumericSimplicialLdlt::factorize(sym, &ke_triplets, 1e-11);
    let cert = certify_ldlt_diagonal(&ldlt_ke.d_diag, &ldlt_ke.sym.perm_inv, &f2jd, 1e-11);
    if !matches!(cert, TangentCertificate::PositiveDefinite { .. }) {
        return (n_free, BucklingStatus::ElasticStiffnessNotSpd);
    }

    let max_sub = n_free.min((4 * n_modes + 24).max(40));
    let status = solve_buckling_lanczos(
        n_free,
        n_modes,
        max_sub,
        residual_tol,
        &|rhs, x| ldlt_ke.solve(rhs, x),
        &|x, y| SymUpperCsc::mul_lower_triplets(n_free, &ke_triplets, x, y),
        &|x, y| SymUpperCsc::mul_lower_triplets(n_free, &neg_kg_triplets, x, y),
    );
    (n_free, status)
}

/// Computes symmetric elastic condensation for `(ke, kg)` when local DOFs are released:
/// `ke_cond` via standard elimination; `kg_cond = C^T * kg * C` where `u_R = -K_RR^{-1} K_RK u_K`.
fn project_released_pair(
    ke: &[[f64; 12]; 12],
    kg: &[[f64; 12]; 12],
    releases: &[bool; 12],
) -> ([[f64; 12]; 12], [[f64; 12]; 12]) {
    let mut ke_c = *ke;
    condense_releases(&mut ke_c, &mut [], releases);

    // Build 12x12 projection matrix C mapping retained u_K -> full u_loc (0 on released columns)
    let rel: Vec<usize> = (0..12).filter(|&i| releases[i]).collect();
    let m = rel.len();
    let mut c_mat = [[0.0; 12]; 12];
    for i in 0..12 {
        if !releases[i] {
            c_mat[i][i] = 1.0;
        }
    }

    // Solve K_RR * X = -K_RK for each retained column k
    let mut k_rr_base = vec![vec![0.0; m]; m];
    for (ri, &r) in rel.iter().enumerate() {
        for (cj, &c) in rel.iter().enumerate() {
            k_rr_base[ri][cj] = ke[r][c];
        }
    }
    for k in 0..12 {
        if releases[k] {
            continue;
        }
        let mut a = k_rr_base.clone();
        let mut b: Vec<f64> = rel.iter().map(|&r| -ke[r][k]).collect();
        for p in 0..m {
            let mut piv = p;
            for i in (p + 1)..m {
                if a[i][p].abs() > a[piv][p].abs() {
                    piv = i;
                }
            }
            a.swap(p, piv);
            b.swap(p, piv);
            if a[p][p].abs() < 1e-18 {
                continue;
            }
            for i in (p + 1)..m {
                let f = a[i][p] / a[p][p];
                for j in p..m {
                    a[i][j] -= f * a[p][j];
                }
                b[i] -= f * b[p];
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
        for (ri, &r) in rel.iter().enumerate() {
            c_mat[r][k] = x[ri];
        }
    }

    // kg_c = C^T * kg * C
    let mut tmp = [[0.0; 12]; 12];
    for i in 0..12 {
        for j in 0..12 {
            let mut s = 0.0;
            for l in 0..12 {
                s += kg[i][l] * c_mat[l][j];
            }
            tmp[i][j] = s;
        }
    }
    let mut kg_c = [[0.0; 12]; 12];
    for i in 0..12 {
        for j in 0..12 {
            let mut s = 0.0;
            for l in 0..12 {
                s += c_mat[l][i] * tmp[l][j];
            }
            kg_c[i][j] = s;
        }
    }
    (ke_c, kg_c)
}

pub fn solve_buckling_lanczos(
    n_free: usize,
    n_modes: usize,
    max_subspace: usize,
    residual_tol: f64,
    solve_ke: &dyn Fn(&[f64], &mut [f64]),
    mul_ke: &dyn Fn(&[f64], &mut [f64]),
    mul_neg_kg: &dyn Fn(&[f64], &mut [f64]),
) -> BucklingStatus {
    let m_max = max_subspace.min(n_free).max(1);
    let mut q_basis: Vec<Vec<f64>> = Vec::with_capacity(m_max + 1);
    let mut p_basis: Vec<Vec<f64>> = Vec::with_capacity(m_max + 1);
    let mut alpha = Vec::with_capacity(m_max);
    let mut beta = Vec::with_capacity(m_max);

    let mut r = vec![0.0; n_free];
    let mut seed: u64 = 0x9E37_79B9_7F4A_7C15;
    for v in &mut r {
        seed = seed
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        *v = ((seed >> 11) as f64) * (1.0 / ((1u64 << 53) as f64)) - 0.5;
    }

    let mut p = vec![0.0; n_free];
    mul_ke(&r, &mut p);
    let norm0 = dot(&r, &p);
    if !norm0.is_finite() || norm0 <= 0.0 {
        return BucklingStatus::ElasticStiffnessNotSpd;
    }
    let inv0 = 1.0 / norm0.sqrt();
    scale(&mut r, inv0);
    scale(&mut p, inv0);
    q_basis.push(r);
    p_basis.push(p);

    let mut u = vec![0.0; n_free];
    let mut z = vec![0.0; n_free];

    for j in 0..m_max {
        mul_neg_kg(&q_basis[j], &mut u);
        let a_j = dot(&q_basis[j], &u);
        alpha.push(a_j);
        solve_ke(&u, &mut z);

        let mut r_next = z.clone();
        axpy(&mut r_next, -a_j, &q_basis[j]);
        if j > 0 {
            axpy(&mut r_next, -beta[j - 1], &q_basis[j - 1]);
        }
        for _pass in 0..2 {
            for i in 0..=j {
                let h = dot(&p_basis[i], &r_next);
                axpy(&mut r_next, -h, &q_basis[i]);
            }
        }

        let mut p_next = vec![0.0; n_free];
        mul_ke(&r_next, &mut p_next);
        let b2 = dot(&r_next, &p_next);
        if !b2.is_finite() || b2 < 0.0 {
            return BucklingStatus::ElasticStiffnessNotSpd;
        }
        let b_j = b2.sqrt();
        if b_j < 1e-13 {
            break;
        }
        beta.push(b_j);
        scale(&mut r_next, 1.0 / b_j);
        scale(&mut p_next, 1.0 / b_j);
        q_basis.push(r_next);
        p_basis.push(p_next);
    }

    let m = alpha.len();
    let mut t_mat = Mat::<f64>::zeros(m, m);
    for i in 0..m {
        t_mat[(i, i)] = alpha[i];
        if i + 1 < m && i < beta.len() {
            t_mat[(i, i + 1)] = beta[i];
            t_mat[(i + 1, i)] = beta[i];
        }
    }
    let eig = match t_mat.self_adjoint_eigen(faer::Side::Lower) {
        Ok(e) => e,
        Err(_) => {
            return BucklingStatus::Inconclusive {
                reason: "Dense tridiagonal eigensolver failed".into(),
                best_residual: f64::INFINITY,
            }
        }
    };

    let mut pairs = Vec::new();
    let mut best_res = f64::INFINITY;
    let mut saw_positive_mu = false;
    let s_vals = eig.S().column_vector();
    let u_vecs = eig.U();
    let mut ke_phi = vec![0.0; n_free];
    let mut neg_kg_phi = vec![0.0; n_free];

    for col in 0..m {
        let mu = s_vals[col];
        if mu <= 1e-14 {
            continue;
        }
        saw_positive_mu = true;
        let lambda_cr = 1.0 / mu;

        let mut phi = vec![0.0; n_free];
        for i in 0..m {
            axpy(&mut phi, u_vecs[(i, col)], &q_basis[i]);
        }
        mul_ke(&phi, &mut ke_phi);
        mul_neg_kg(&phi, &mut neg_kg_phi);

        let (mut res2, mut ke2, mut kg2) = (0.0, 0.0, 0.0);
        for k in 0..n_free {
            let diff = ke_phi[k] - lambda_cr * neg_kg_phi[k];
            res2 += diff * diff;
            ke2 += ke_phi[k] * ke_phi[k];
            kg2 += neg_kg_phi[k] * neg_kg_phi[k];
        }
        let denom = ke2.sqrt() + lambda_cr.abs() * kg2.sqrt();
        let norm_res = if denom > 0.0 {
            res2.sqrt() / denom
        } else {
            f64::INFINITY
        };
        best_res = best_res.min(norm_res);

        let rq_num = dot(&phi, &ke_phi);
        let rq_den = dot(&phi, &neg_kg_phi);
        let rq_mismatch = if rq_den > 0.0 {
            ((lambda_cr - rq_num / rq_den) / lambda_cr).abs()
        } else {
            f64::INFINITY
        };

        if norm_res <= residual_tol && rq_mismatch <= residual_tol * 10.0 {
            let max_abs = phi.iter().fold(0.0_f64, |acc, &x| acc.max(x.abs()));
            if max_abs > 0.0 {
                scale(&mut phi, 1.0 / max_abs);
            }
            pairs.push(EigenPair {
                lambda_cr,
                mode_shape: phi,
                normalized_residual: norm_res,
                rayleigh_mismatch: rq_mismatch,
            });
        }
    }

    if !saw_positive_mu {
        return BucklingStatus::NoCompressionModes;
    }
    pairs.sort_by(|a, b| a.lambda_cr.total_cmp(&b.lambda_cr));
    pairs.truncate(n_modes);

    if pairs.is_empty() {
        BucklingStatus::Inconclusive {
            reason: "No positive buckling eigenpair met residual tolerance".into(),
            best_residual: best_res,
        }
    } else {
        BucklingStatus::Converged(pairs)
    }
}

#[inline]
fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b.iter()).map(|(x, y)| x * y).sum()
}
#[inline]
fn scale(a: &mut [f64], s: f64) {
    for x in a.iter_mut() {
        *x *= s;
    }
}
#[inline]
fn axpy(y: &mut [f64], a: f64, x: &[f64]) {
    for (yi, &xi) in y.iter_mut().zip(x.iter()) {
        *yi += a * xi;
    }
}
