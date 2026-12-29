use crate::invariant::CheckStatus;
use serde::{Deserialize, Serialize};
use ss_ir::{JointId, PhysicalMemberId};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ServiceabilityReceipt {
    pub physical_member_id: PhysicalMemberId,
    pub is_cantilever: bool,
    pub span_m: f64,
    pub dff_ratio: f64,
    pub allowable_deflection_mm: f64,
    pub max_deflection_mm: f64,
    pub utilization: f64,
    pub governing_case_id: String,
    pub governing_station_ratio: f64,
    pub evaluation_basis: String, // "continuous_chord" | "continuous_cantilever"
    pub status: CheckStatus,
}

pub type SlsCaseInput<'a> = (
    &'a str,
    &'a BTreeMap<JointId, [f64; 6]>,
    &'a [(f64, [f64; 3])],
);

/// Evaluates continuous physical-span deflection against STAAD `DJ1`/`DJ2` + `CAN` + `DFF` rules.
/// - Cantilever (`is_cantilever = true`): relative translation of any station/tip vs base `dj1` joint.
/// - Beam/Span (`is_cantilever = false`): peak relative deflection perpendicular to the displaced chord `dj1 -> dj2`.
#[allow(clippy::too_many_arguments)]
pub fn evaluate_span_serviceability(
    physical_member_id: PhysicalMemberId,
    is_cantilever: bool,
    span_m: f64,
    dff_ratio: f64,
    dj1_joint: JointId,
    dj2_joint: JointId,
    joint_coords: &BTreeMap<JointId, [f64; 3]>,
    sls_cases: &[SlsCaseInput<'_>], // (case_id, joint_disps, [(ratio, global_disp_m)])
) -> ServiceabilityReceipt {
    let allowable_m = span_m / dff_ratio.max(1.0);
    let mut max_disp_m = 0.0_f64;
    let mut gov_case = String::new();
    let mut gov_ratio = 0.0_f64;

    let p1 = joint_coords.get(&dj1_joint).copied().unwrap_or([0.0; 3]);
    let p2 = joint_coords
        .get(&dj2_joint)
        .copied()
        .unwrap_or([span_m, 0.0, 0.0]);
    let chord_len = ((p2[0] - p1[0]).powi(2) + (p2[1] - p1[1]).powi(2) + (p2[2] - p1[2]).powi(2))
        .sqrt()
        .max(1e-9);
    let ex = [
        (p2[0] - p1[0]) / chord_len,
        (p2[1] - p1[1]) / chord_len,
        (p2[2] - p1[2]) / chord_len,
    ];

    for &(cid, j_disps, station_global_disps) in sls_cases {
        let u1 = j_disps
            .get(&dj1_joint)
            .map(|u| [u[0], u[1], u[2]])
            .unwrap_or([0.0; 3]);
        let u2 = j_disps
            .get(&dj2_joint)
            .map(|u| [u[0], u[1], u[2]])
            .unwrap_or([0.0; 3]);

        // Always evaluate endpoints + all continuous interior stations
        let check_point = |ratio: f64,
                           u_pt: [f64; 3],
                           best_d: &mut f64,
                           best_c: &mut String,
                           best_r: &mut f64| {
            let rel = if is_cantilever {
                [u_pt[0] - u1[0], u_pt[1] - u1[1], u_pt[2] - u1[2]]
            } else {
                // Subtract linearly interpolated displaced chord u_chord(r) = (1-r)*u1 + r*u2
                let uc = [
                    (1.0 - ratio) * u1[0] + ratio * u2[0],
                    (1.0 - ratio) * u1[1] + ratio * u2[1],
                    (1.0 - ratio) * u1[2] + ratio * u2[2],
                ];
                [u_pt[0] - uc[0], u_pt[1] - uc[1], u_pt[2] - uc[2]]
            };
            // Perpendicular component to member axis (excludes axial shortening)
            let axial = rel[0] * ex[0] + rel[1] * ex[1] + rel[2] * ex[2];
            let perp = [
                rel[0] - axial * ex[0],
                rel[1] - axial * ex[1],
                rel[2] - axial * ex[2],
            ];
            let mag = (perp[0] * perp[0] + perp[1] * perp[1] + perp[2] * perp[2]).sqrt();
            if mag > *best_d {
                *best_d = mag;
                best_c.clear();
                best_c.push_str(cid);
                *best_r = ratio;
            }
        };

        check_point(1.0, u2, &mut max_disp_m, &mut gov_case, &mut gov_ratio);
        for &(r, u_pt) in station_global_disps {
            check_point(r, u_pt, &mut max_disp_m, &mut gov_case, &mut gov_ratio);
        }
    }

    let util = if allowable_m > 1e-12 {
        max_disp_m / allowable_m
    } else {
        0.0
    };
    ServiceabilityReceipt {
        physical_member_id,
        is_cantilever,
        span_m,
        dff_ratio,
        allowable_deflection_mm: allowable_m * 1000.0,
        max_deflection_mm: max_disp_m * 1000.0,
        utilization: util,
        governing_case_id: gov_case,
        governing_station_ratio: gov_ratio,
        evaluation_basis: if is_cantilever {
            "continuous_cantilever"
        } else {
            "continuous_chord"
        }
        .into(),
        status: if util <= 1.0 {
            CheckStatus::Pass
        } else {
            CheckStatus::Fail
        },
    }
}
