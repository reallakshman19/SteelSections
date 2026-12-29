use crate::invariant::*;
use ss_ir::SectionEligibility;
use std::f64::consts::PI;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BsSteelGrade {
    S275,
    S355,
    S460,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BsStrutCurve {
    A,
    B,
    C,
    D,
}

impl BsStrutCurve {
    #[inline]
    pub fn robertson_a(self) -> f64 {
        match self {
            Self::A => 2.0,
            Self::B => 3.5,
            Self::C => 5.5,
            Self::D => 8.0,
        }
    }
}

pub fn bs5950_table9_py_kpa(grade: BsSteelGrade, max_thickness_mm: f64) -> f64 {
    let py_mpa = match grade {
        BsSteelGrade::S275 => {
            if max_thickness_mm <= 16.0 {
                275.0
            } else if max_thickness_mm <= 40.0 {
                265.0
            } else if max_thickness_mm <= 63.0 {
                255.0
            } else if max_thickness_mm <= 80.0 {
                245.0
            } else if max_thickness_mm <= 100.0 {
                235.0
            } else {
                225.0
            }
        }
        BsSteelGrade::S355 => {
            if max_thickness_mm <= 16.0 {
                355.0
            } else if max_thickness_mm <= 40.0 {
                345.0
            } else if max_thickness_mm <= 63.0 {
                335.0
            } else if max_thickness_mm <= 80.0 {
                325.0
            } else if max_thickness_mm <= 100.0 {
                315.0
            } else {
                295.0
            }
        }
        BsSteelGrade::S460 => {
            if max_thickness_mm <= 16.0 {
                460.0
            } else if max_thickness_mm <= 40.0 {
                440.0
            } else if max_thickness_mm <= 63.0 {
                430.0
            } else if max_thickness_mm <= 80.0 {
                410.0
            } else {
                400.0
            }
        }
    };
    py_mpa * 1000.0
}

#[inline]
pub fn bs5950_perry_robertson_pc_kpa(
    lambda: f64,
    e_kpa: f64,
    py_kpa: f64,
    curve: BsStrutCurve,
) -> f64 {
    if lambda <= 1e-6 {
        return py_kpa;
    }
    let lambda_0 = 0.2 * (PI * PI * e_kpa / py_kpa).sqrt();
    if lambda <= lambda_0 {
        return py_kpa;
    }
    let pe = PI * PI * e_kpa / (lambda * lambda);
    let eta = 0.001 * curve.robertson_a() * (lambda - lambda_0);
    let phi = 0.5 * (py_kpa + (eta + 1.0) * pe);
    let disc = (phi * phi - pe * py_kpa).max(0.0).sqrt();
    (pe * py_kpa) / (phi + disc)
}

#[inline]
pub fn bs5950_perry_robertson_pb_kpa(lambda_lt: f64, e_kpa: f64, py_kpa: f64) -> f64 {
    if lambda_lt <= 1e-6 {
        return py_kpa;
    }
    let lambda_l0 = 0.4 * (PI * PI * e_kpa / py_kpa).sqrt();
    if lambda_lt <= lambda_l0 {
        return py_kpa;
    }
    let pe_lt = PI * PI * e_kpa / (lambda_lt * lambda_lt);
    let eta_lt = 0.007 * (lambda_lt - lambda_l0);
    let phi_lt = 0.5 * (py_kpa + (eta_lt + 1.0) * pe_lt);
    let disc = (phi_lt * phi_lt - pe_lt * py_kpa).max(0.0).sqrt();
    (pe_lt * py_kpa) / (phi_lt + disc)
}

#[inline]
pub fn bs5950_table18_mlt(m2: f64, m3: f64, m4: f64, m_max_abs: f64, is_cantilever: bool) -> f64 {
    if is_cantilever || m_max_abs <= 1e-12 {
        return 1.0;
    }
    (0.2 + (0.15 * m2 + 0.5 * m3 + 0.15 * m4) / m_max_abs).clamp(0.44, 1.0)
}

#[derive(Debug, Clone)]
pub struct Bs5950MemberCache {
    pub profile: SteelProfileGeometry,
    pub axis_map: PrincipalAxisMap,
    pub e_kpa: f64,
    pub py_kpa: f64,
    pub epsilon: f64,
    pub is_cantilever: bool,
    pub pt_kn: f64,
    pub pv_maj_kn: f64,
    pub pv_min_kn: f64,
    pub sv_web_m3: f64,
    pub flange_class: u8,
    pub pc_maj_kn: f64,
    pub pc_min_kn: f64,
    pub pc_gov_kn: f64,
    pub mb_class12_knm: f64,
    pub mb_class3_knm: f64,
}

#[allow(clippy::too_many_arguments)]
pub fn build_bs5950_member_cache(
    profile: SteelProfileGeometry,
    e_kpa: f64,
    grade: BsSteelGrade,
    override_py_kpa: Option<f64>,
    le_maj_m: f64,
    le_min_m: f64,
    le_lt_m: f64,
    is_cantilever: bool,
) -> Bs5950MemberCache {
    let max_t_mm = profile.tf_m.max(profile.tw_m) * 1000.0;
    let py_kpa = override_py_kpa.unwrap_or_else(|| bs5950_table9_py_kpa(grade, max_t_mm));
    let epsilon = (275.0 / (py_kpa / 1000.0).max(1.0)).sqrt();

    let b_t = profile.b_out_bs_m() / profile.tf_m.max(1e-9);
    let flange_class = if b_t <= 9.0 * epsilon {
        1
    } else if b_t <= 10.0 * epsilon {
        2
    } else if b_t <= 15.0 * epsilon {
        3
    } else {
        4
    };
    let (curve_maj, curve_min) = if profile.tf_m * 1000.0 <= 40.0 {
        (BsStrutCurve::A, BsStrutCurve::B)
    } else {
        (BsStrutCurve::B, BsStrutCurve::C)
    };

    let lam_maj = le_maj_m / profile.r_gyr_maj_m().max(1e-9);
    let lam_min = le_min_m / profile.r_gyr_min_m().max(1e-9);
    let pc_maj_kn = profile.a_m2 * bs5950_perry_robertson_pc_kpa(lam_maj, e_kpa, py_kpa, curve_maj);
    let pc_min_kn = profile.a_m2 * bs5950_perry_robertson_pc_kpa(lam_min, e_kpa, py_kpa, curve_min);

    let lam_lt_raw = le_lt_m / profile.r_gyr_min_m().max(1e-9);
    let u = profile.bs_u_factor.unwrap_or(0.9);
    let x = profile
        .bs_x_index
        .unwrap_or_else(|| (profile.h_m / profile.tf_m.max(1e-9)).max(5.0));
    let v = (1.0 + 0.05 * (lam_lt_raw / x).powi(2)).powf(-0.25);

    let lambda_lt_12 = u * v * lam_lt_raw;
    let pb_12 = bs5950_perry_robertson_pb_kpa(lambda_lt_12, e_kpa, py_kpa);
    let beta_w_3 = (profile.w_el_maj_m3 / profile.w_pl_maj_m3.max(1e-12)).clamp(0.5, 1.0);
    let pb_3 = bs5950_perry_robertson_pb_kpa(lambda_lt_12 * beta_w_3.sqrt(), e_kpa, py_kpa);

    Bs5950MemberCache {
        axis_map: PrincipalAxisMap::from_profile(&profile),
        e_kpa,
        py_kpa,
        epsilon,
        is_cantilever,
        pt_kn: profile.a_m2 * py_kpa,
        pv_maj_kn: 0.6 * py_kpa * (profile.tw_m * profile.h_m),
        pv_min_kn: 0.6 * py_kpa * (0.9 * 2.0 * profile.b_m * profile.tf_m),
        sv_web_m3: 0.25 * profile.tw_m * profile.h_m * profile.h_m,
        flange_class,
        pc_maj_kn,
        pc_min_kn,
        pc_gov_kn: pc_maj_kn.min(pc_min_kn),
        mb_class12_knm: pb_12 * profile.w_pl_maj_m3,
        mb_class3_knm: pb_3 * profile.w_el_maj_m3,
        profile,
    }
}

#[inline]
pub fn classify_bs5950_table11(cache: &Bs5950MemberCache, fc_kn: f64, m_maj_abs_knm: f64) -> u8 {
    let p = &cache.profile;
    let eps = cache.epsilon;
    let d_t = p.cw_m() / p.tw_m.max(1e-9);
    let web_class = if fc_kn <= 0.0 && m_maj_abs_knm <= 1e-12 {
        1
    } else if m_maj_abs_knm <= 1e-12 {
        if d_t <= 40.0 * eps {
            3
        } else {
            4
        }
    } else {
        let r1 = (fc_kn / (p.cw_m() * p.tw_m * cache.py_kpa).max(1e-9)).clamp(-1.0, 1.0);
        let r2 = (fc_kn / (p.a_m2 * cache.py_kpa).max(1e-9)).clamp(-1.0, 1.0);
        let lim1 = if r1 <= 0.0 {
            80.0 * eps / (1.0 + r1).max(0.1)
        } else {
            (80.0 * eps / (1.0 + r1)).max(40.0 * eps)
        };
        let lim2 = if r1 <= 0.0 {
            100.0 * eps / (1.0 + 1.5 * r1).max(0.1)
        } else {
            (100.0 * eps / (1.0 + 1.5 * r1)).max(40.0 * eps)
        };
        let lim3 = (120.0 * eps / (1.0 + 2.0 * r2).max(0.1)).max(40.0 * eps);
        if d_t <= lim1 {
            1
        } else if d_t <= lim2 {
            2
        } else if d_t <= lim3 {
            3
        } else {
            4
        }
    };
    let flg = if fc_kn <= 0.0 && m_maj_abs_knm <= 1e-12 {
        1
    } else {
        cache.flange_class
    };
    web_class.max(flg)
}

#[inline]
#[allow(clippy::too_many_arguments)]
pub fn eval_bs5950_station(
    cache: &Bs5950MemberCache,
    grad: &CaseMomentGradient,
    n_kn: f64,
    vy_kn: f64,
    vz_kn: f64,
    tx_knm: f64,
    my_knm: f64,
    mz_knm: f64,
    limit_ratio: f64,
) -> StationEvalOut {
    let (m_maj, m_min, v_maj, v_min) = cache.axis_map.project(vy_kn, vz_kn, my_knm, mz_knm);
    let (mx_abs, my_abs) = (m_maj.abs(), m_min.abs());
    let (vx_abs, vy_abs) = (v_maj.abs(), v_min.abs());
    let fc = (-n_kn).max(0.0);
    let sec_class = classify_bs5950_table11(cache, fc, mx_abs);

    let u_vmaj = vx_abs / cache.pv_maj_kn.max(1e-9);
    let u_vmin = vy_abs / cache.pv_min_kn.max(1e-9);
    let rho = if vx_abs > 0.6 * cache.pv_maj_kn {
        (2.0 * u_vmaj - 1.0).powi(2).min(1.0)
    } else {
        0.0
    };
    let cap_mult = if cache.is_cantilever { 1.5 } else { 1.2 };
    let mcx = if sec_class <= 2 {
        (cache.py_kpa * (cache.profile.w_pl_maj_m3 - rho * cache.sv_web_m3).max(1e-9))
            .min(cap_mult * cache.py_kpa * cache.profile.w_el_maj_m3)
    } else {
        (cache.py_kpa * (cache.profile.w_el_maj_m3 - rho * cache.sv_web_m3 / 1.5)).max(1e-9)
    };
    let mcy = if sec_class <= 2 {
        (cache.py_kpa * cache.profile.w_pl_min_m3)
            .min(cap_mult * cache.py_kpa * cache.profile.w_el_min_m3)
    } else {
        cache.py_kpa * cache.profile.w_el_min_m3
    };

    let u_local =
        n_kn.abs() / cache.pt_kn.max(1e-9) + mx_abs / mcx.max(1e-9) + my_abs / mcy.max(1e-9);
    let (mut best_u, mut best_clause) = (u_vmaj, "BS 5950-1 4.2.3 (V_maj)");
    if u_vmin > best_u {
        best_u = u_vmin;
        best_clause = "BS 5950-1 4.2.3 (V_min)";
    }
    if u_local > best_u {
        best_u = u_local;
        best_clause = "BS 5950-1 4.8.3.2 (Local Capacity)";
    }

    let mb = if sec_class <= 2 {
        cache.mb_class12_knm
    } else {
        cache.mb_class3_knm
    };
    let py_zx = (cache.py_kpa * cache.profile.w_el_maj_m3).max(1e-9);
    let py_zy = (cache.py_kpa * cache.profile.w_el_min_m3).max(1e-9);
    if fc > 1e-12 {
        let u_flex = fc / cache.pc_gov_kn.max(1e-9)
            + grad.m_x_bs * mx_abs / py_zx
            + grad.m_y_bs * my_abs / py_zy;
        let u_ltb = fc / cache.pc_min_kn.max(1e-9)
            + grad.m_lt_bs * mx_abs / mb.max(1e-9)
            + grad.m_y_bs * my_abs / py_zy;
        if u_flex > best_u {
            best_u = u_flex;
            best_clause = "BS 5950-1 4.8.3.3.1(a)";
        }
        if u_ltb > best_u {
            best_u = u_ltb;
            best_clause = "BS 5950-1 4.8.3.3.1(b) (LTB)";
        }
    } else {
        let u_ltb = grad.m_lt_bs * mx_abs / mb.max(1e-9);
        if u_ltb > best_u {
            best_u = u_ltb;
            best_clause = "BS 5950-1 4.3.6 (LTB)";
        }
    }

    let open_torsion_hold = matches!(
        cache.profile.family,
        ShapeFamily::RolledIH | ShapeFamily::WeldedIH | ShapeFamily::Channel
    ) && tx_knm.abs() > 0.05 * mcy.max(0.1);
    let status = if cache.profile.eligibility == SectionEligibility::ElasticReferenceOnly {
        CheckStatus::ElasticReferenceOnly
    } else if sec_class >= 4 || open_torsion_hold {
        CheckStatus::Hold
    } else if best_u <= limit_ratio {
        CheckStatus::Pass
    } else {
        CheckStatus::Fail
    };

    StationEvalOut {
        utilization: best_u,
        clause: best_clause,
        status,
        section_class: sec_class,
    }
}
