use serde::{Deserialize, Serialize};
use ss_ir::JointId;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PivotWitness {
    pub joint_id: JointId,
    pub dof: u8,
    pub pivot_value: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum TangentCertificate {
    NoFreeDegreesOfFreedom,
    PositiveDefinite {
        min_pivot: f64,
        max_pivot: f64,
        min_pivot_location: PivotWitness,
    },
    Mechanism {
        zero_pivots: Vec<PivotWitness>,
        max_pivot: f64,
    },
    NegativeTangent {
        negative_pivots: Vec<PivotWitness>,
        inertia_pos_zero_neg: (usize, usize, usize),
    },
    Indeterminate {
        reason: String,
    },
}

/// Classifies the diagonal `D` extracted from simplicial LDLT factorization of K_T.
/// `perm_inv` maps factorized column index `k` -> original free DOF index -> (JointId, dof).
pub fn certify_ldlt_diagonal(
    d_diag: &[f64],
    perm_inv: &[usize],
    free_to_joint_dof: &[(JointId, u8)],
    zero_rel_tol: f64,
) -> TangentCertificate {
    let mut max_abs = 0.0_f64;
    for &v in d_diag {
        if !v.is_finite() {
            return TangentCertificate::Indeterminate {
                reason: "Non-finite diagonal pivot in LDLT factorization".into(),
            };
        }
        max_abs = max_abs.max(v.abs());
    }
    if max_abs == 0.0 {
        return TangentCertificate::Indeterminate {
            reason: "All diagonal pivots are identically zero".into(),
        };
    }

    let eps = zero_rel_tol * max_abs;
    let mut n_pos = 0usize;
    let mut zero_pivots = Vec::new();
    let mut neg_pivots = Vec::new();
    let mut min_pos = f64::INFINITY;
    let mut min_loc = PivotWitness {
        joint_id: 0,
        dof: 0,
        pivot_value: f64::INFINITY,
    };

    for (k, &d) in d_diag.iter().enumerate() {
        let free_dof = perm_inv[k];
        let (joint_id, dof) = free_to_joint_dof[free_dof];
        if d < -eps {
            neg_pivots.push(PivotWitness {
                joint_id,
                dof,
                pivot_value: d,
            });
        } else if d.abs() <= eps {
            zero_pivots.push(PivotWitness {
                joint_id,
                dof,
                pivot_value: d,
            });
        } else {
            n_pos += 1;
            if d < min_pos {
                min_pos = d;
                min_loc = PivotWitness {
                    joint_id,
                    dof,
                    pivot_value: d,
                };
            }
        }
    }

    if !neg_pivots.is_empty() {
        return TangentCertificate::NegativeTangent {
            inertia_pos_zero_neg: (n_pos, zero_pivots.len(), neg_pivots.len()),
            negative_pivots: neg_pivots,
        };
    }
    if !zero_pivots.is_empty() {
        return TangentCertificate::Mechanism {
            zero_pivots,
            max_pivot: max_abs,
        };
    }

    TangentCertificate::PositiveDefinite {
        min_pivot: min_pos,
        max_pivot: max_abs,
        min_pivot_location: min_loc,
    }
}
