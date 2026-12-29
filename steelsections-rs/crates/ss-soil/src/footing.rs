use crate::SubgradeModulusKnM3;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum FootingFamily {
    Isolated,
    Eccentric,
    MultiColumnCombined,
    ContinuousStrip,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ContactState {
    FullContact,
    PartialContactUniaxial,
    PartialContactBiaxial,
    LossOfEquilibrium,
    Indeterminate,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FootingContactReceipt {
    pub contact_state: ContactState,
    pub contact_area_ratio: f64,
    /// Pressure in kPa: q = q0 + qx*(x/(B/2)) + qz*(z/(L/2)).
    pub pressure_coefficients_kpa: Option<[f64; 3]>,
    /// Clipped active-contact polygon in normalized half-span coordinates.
    pub contact_vertices_normalized: Vec<[f64; 2]>,
    pub q_min_kpa: f64,
    pub q_max_kpa: f64,
    pub q_avg_active_kpa: f64,
    pub max_settlement_m: f64,
    pub centroid_settlement_m: f64,
    pub sliding_utilization: f64,
    pub overturning_fos_x: f64,
    pub overturning_fos_z: f64,
    pub force_balance_err_kn: f64,
    pub moment_balance_err_knm: [f64; 2],
    pub iterations: usize,
}

struct PolyMoments {
    area: f64,
    ix: f64,
    iz: f64,
    ixx: f64,
    ixz: f64,
    izz: f64,
}

fn polygon_moments(poly: &[[f64; 2]]) -> PolyMoments {
    let n = poly.len();
    if n < 3 {
        return PolyMoments {
            area: 0.0,
            ix: 0.0,
            iz: 0.0,
            ixx: 0.0,
            ixz: 0.0,
            izz: 0.0,
        };
    }
    let (mut a2, mut ix6, mut iz6, mut ixx12, mut izz12, mut ixz24) =
        (0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
    for i in 0..n {
        let [x0, z0] = poly[i];
        let [x1, z1] = poly[(i + 1) % n];
        let c = x0 * z1 - x1 * z0;
        a2 += c;
        ix6 += (x0 + x1) * c;
        iz6 += (z0 + z1) * c;
        ixx12 += (x0 * x0 + x0 * x1 + x1 * x1) * c;
        izz12 += (z0 * z0 + z0 * z1 + z1 * z1) * c;
        ixz24 += (2.0 * x0 * z0 + x0 * z1 + x1 * z0 + 2.0 * x1 * z1) * c;
    }
    PolyMoments {
        area: 0.5 * a2,
        ix: ix6 / 6.0,
        iz: iz6 / 6.0,
        ixx: ixx12 / 12.0,
        ixz: ixz24 / 24.0,
        izz: izz12 / 12.0,
    }
}

fn clip_active_contact(poly: &[[f64; 2]], s0: f64, ax: f64, az: f64) -> Vec<[f64; 2]> {
    let mut out = Vec::with_capacity(poly.len() + 2);
    let n = poly.len();
    if n < 3 {
        return out;
    }
    let eval = |p: [f64; 2]| s0 + ax * p[0] + az * p[1];
    for i in 0..n {
        let (a, b) = (poly[i], poly[(i + 1) % n]);
        let (fa, fb) = (eval(a), eval(b));
        if fa >= 0.0 {
            out.push(a);
        }
        if (fa >= 0.0) != (fb >= 0.0) {
            let t = fa / (fa - fb);
            out.push([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]);
        }
    }
    out
}

fn solve_3x3_sym(a: [[f64; 3]; 3], b: [f64; 3]) -> Option<[f64; 3]> {
    let mut m = [
        [a[0][0], a[0][1], a[0][2], b[0]],
        [a[1][0], a[1][1], a[1][2], b[1]],
        [a[2][0], a[2][1], a[2][2], b[2]],
    ];
    for k in 0..3 {
        let mut piv = k;
        for i in (k + 1)..3 {
            if m[i][k].abs() > m[piv][k].abs() {
                piv = i;
            }
        }
        m.swap(k, piv);
        if m[k][k].abs() < 1e-18 {
            return None;
        }
        for i in (k + 1)..3 {
            let f = m[i][k] / m[k][k];
            for j in k..4 {
                m[i][j] -= f * m[k][j];
            }
        }
    }
    let mut x = [0.0; 3];
    for i in (0..3).rev() {
        let mut s = m[i][3];
        for j in (i + 1)..3 {
            s -= m[i][j] * x[j];
        }
        x[i] = s / m[i][i];
    }
    Some(x)
}

#[allow(clippy::too_many_arguments)]
pub fn solve_rigid_footing_contact(
    bx_m: f64,
    bz_m: f64,
    ks: SubgradeModulusKnM3,
    p_down_kn: f64,
    mx_app_knm: f64,
    mz_app_knm: f64,
    hx_kn: f64,
    hz_kn: f64,
    mu_slide: f64,
) -> FootingContactReceipt {
    let (hx, hz) = (0.5 * bx_m, 0.5 * bz_m);
    let total_area = bx_m * bz_m;
    let rect = [[-hx, -hz], [hx, -hz], [hx, hz], [-hx, hz]];
    let (target_mx_soil, target_mz_soil) = (-mz_app_knm, mx_app_knm);

    let indeterminate = [
        bx_m, bz_m, ks.0, p_down_kn, mx_app_knm, mz_app_knm, hx_kn, hz_kn, mu_slide,
    ]
    .iter()
    .any(|value| !value.is_finite())
        || bx_m <= 0.0
        || bz_m <= 0.0
        || ks.0 <= 0.0
        || mu_slide < 0.0;
    let failed_result = |contact_state| FootingContactReceipt {
        contact_state,
        contact_area_ratio: 0.0,
        pressure_coefficients_kpa: None,
        contact_vertices_normalized: Vec::new(),
        q_min_kpa: 0.0,
        q_max_kpa: f64::INFINITY,
        q_avg_active_kpa: f64::INFINITY,
        max_settlement_m: f64::INFINITY,
        centroid_settlement_m: f64::INFINITY,
        sliding_utilization: f64::INFINITY,
        overturning_fos_x: 0.0,
        overturning_fos_z: 0.0,
        force_balance_err_kn: p_down_kn.abs(),
        moment_balance_err_knm: [mx_app_knm.abs(), mz_app_knm.abs()],
        iterations: 0,
    };
    if indeterminate {
        return failed_result(ContactState::Indeterminate);
    }
    if p_down_kn <= 1e-9
        || (target_mx_soil / p_down_kn).abs() >= hx - 1e-9
        || (target_mz_soil / p_down_kn).abs() >= hz - 1e-9
    {
        return failed_result(ContactState::LossOfEquilibrium);
    }

    let mut s0 = p_down_kn / (ks.0 * total_area);
    let mut ax = target_mx_soil / (ks.0 * bz_m * bx_m.powi(3) / 12.0);
    let mut az = target_mz_soil / (ks.0 * bx_m * bz_m.powi(3) / 12.0);
    let mut iters = 0usize;
    let (f_scale, m_scale) = (p_down_kn.max(1.0), (p_down_kn * bx_m.max(bz_m)).max(1.0));

    for it in 1..=40 {
        iters = it;
        let poly = clip_active_contact(&rect, s0, ax, az);
        let mom = polygon_moments(&poly);
        if mom.area <= 1e-12 * total_area {
            break;
        }
        let r0 = ks.0 * (s0 * mom.area + ax * mom.ix + az * mom.iz) - p_down_kn;
        let r1 = ks.0 * (s0 * mom.ix + ax * mom.ixx + az * mom.ixz) - target_mx_soil;
        let r2 = ks.0 * (s0 * mom.iz + ax * mom.ixz + az * mom.izz) - target_mz_soil;
        if r0.abs() <= 1e-10 * f_scale && r1.abs() <= 1e-10 * m_scale && r2.abs() <= 1e-10 * m_scale
        {
            break;
        }

        let j = [
            [ks.0 * mom.area, ks.0 * mom.ix, ks.0 * mom.iz],
            [ks.0 * mom.ix, ks.0 * mom.ixx, ks.0 * mom.ixz],
            [ks.0 * mom.iz, ks.0 * mom.ixz, ks.0 * mom.izz],
        ];
        let Some([ds0, dax, daz]) = solve_3x3_sym(j, [-r0, -r1, -r2]) else {
            break;
        };
        let r_norm = (r0 / f_scale).hypot((r1 / m_scale).hypot(r2 / m_scale));
        let mut step = 1.0;
        while step > 1e-6 {
            let (ts0, tax, taz) = (s0 + step * ds0, ax + step * dax, az + step * daz);
            let tm = polygon_moments(&clip_active_contact(&rect, ts0, tax, taz));
            if tm.area > 1e-12 * total_area {
                let tr0 = ks.0 * (ts0 * tm.area + tax * tm.ix + taz * tm.iz) - p_down_kn;
                let tr1 = ks.0 * (ts0 * tm.ix + tax * tm.ixx + taz * tm.ixz) - target_mx_soil;
                let tr2 = ks.0 * (ts0 * tm.iz + tax * tm.ixz + taz * tm.izz) - target_mz_soil;
                if (tr0 / f_scale).hypot((tr1 / m_scale).hypot(tr2 / m_scale)) < r_norm {
                    s0 = ts0;
                    ax = tax;
                    az = taz;
                    break;
                }
            }
            step *= 0.5;
        }
    }

    let contact_polygon = clip_active_contact(&rect, s0, ax, az);
    let mom = polygon_moments(&contact_polygon);
    let force_error = (ks.0 * (s0 * mom.area + ax * mom.ix + az * mom.iz) - p_down_kn).abs();
    let moment_errors = [
        (ks.0 * (s0 * mom.iz + ax * mom.ixz + az * mom.izz) - target_mz_soil).abs(),
        (ks.0 * (s0 * mom.ix + ax * mom.ixx + az * mom.ixz) - target_mx_soil).abs(),
    ];
    if ![force_error, moment_errors[0], moment_errors[1]]
        .iter()
        .all(|v| v.is_finite())
        || force_error > 1e-10 * f_scale
        || moment_errors.iter().any(|v| *v > 1e-10 * m_scale)
    {
        return FootingContactReceipt {
            iterations: iters,
            force_balance_err_kn: force_error,
            moment_balance_err_knm: moment_errors,
            ..failed_result(ContactState::Indeterminate)
        };
    }

    let corner_s: [f64; 4] = rect.map(|p| s0 + ax * p[0] + az * p[1]);
    let q_min = corner_s
        .iter()
        .fold(f64::INFINITY, |acc, &s| acc.min((ks.0 * s).max(0.0)));
    let q_max = corner_s
        .iter()
        .fold(0.0_f64, |acc, &s| acc.max((ks.0 * s).max(0.0)));
    let lifted = corner_s.iter().filter(|&&s| s < -1e-11).count();
    let contact_state = match lifted {
        0 => ContactState::FullContact,
        1..=3 => {
            if target_mx_soil.abs().min(target_mz_soil.abs()) <= 1e-10 * m_scale {
                ContactState::PartialContactUniaxial
            } else {
                ContactState::PartialContactBiaxial
            }
        }
        _ => ContactState::LossOfEquilibrium,
    };

    let h_res = hx_kn.hypot(hz_kn);
    FootingContactReceipt {
        contact_state,
        contact_area_ratio: (mom.area / total_area).clamp(0.0, 1.0),
        pressure_coefficients_kpa: Some([ks.0 * s0, ks.0 * ax * hx, ks.0 * az * hz]),
        contact_vertices_normalized: contact_polygon
            .into_iter()
            .map(|[x, z]| [x / hx, z / hz])
            .collect(),
        q_min_kpa: q_min,
        q_max_kpa: q_max,
        q_avg_active_kpa: if mom.area > 0.0 {
            p_down_kn / mom.area
        } else {
            f64::INFINITY
        },
        max_settlement_m: q_max / ks.0,
        centroid_settlement_m: s0.max(0.0),
        sliding_utilization: if mu_slide * p_down_kn > 1e-9 {
            h_res / (mu_slide * p_down_kn)
        } else {
            f64::INFINITY
        },
        overturning_fos_x: if mx_app_knm.abs() > 1e-9 {
            (p_down_kn * hz) / mx_app_knm.abs()
        } else {
            f64::INFINITY
        },
        overturning_fos_z: if mz_app_knm.abs() > 1e-9 {
            (p_down_kn * hx) / mz_app_knm.abs()
        } else {
            f64::INFINITY
        },
        force_balance_err_kn: force_error,
        moment_balance_err_knm: moment_errors,
        iterations: iters,
    }
}
