use crate::invariant::*;
use ss_ir::SectionEligibility;
use std::f64::consts::PI;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Ec3BucklingCurve {
    A0,
    A,
    B,
    C,
    D,
}

impl Ec3BucklingCurve {
    #[inline]
    pub fn alpha_imp(self) -> f64 {
        match self {
            Self::A0 => 0.13,
            Self::A => 0.21,
            Self::B => 0.34,
            Self::C => 0.49,
            Self::D => 0.76,
        }
    }
}

#[derive(Debug, Clone, Copy)]
pub struct Ec3Config {
    pub gamma_m0: f64,
    pub gamma_m1: f64,
    pub eta_shear: f64,
    pub lambda_lt0_rolled: f64,
    pub beta_lt_rolled: f64,
    pub susceptible_to_ltb: bool,
    pub torsion_mode: u32,
    pub staad_source_mode: bool,
    pub biaxial_alpha: Option<f64>,
    pub biaxial_beta: Option<f64>,
}

impl Default for Ec3Config {
    fn default() -> Self {
        Self {
            gamma_m0: 1.0,
            gamma_m1: 1.0,
            eta_shear: 1.0,
            lambda_lt0_rolled: 0.4,
            beta_lt_rolled: 0.75,
            susceptible_to_ltb: true,
            torsion_mode: 0,
            staad_source_mode: false,
            biaxial_alpha: None,
            biaxial_beta: None,
        }
    }
}

#[derive(Debug, Clone)]
pub struct Ec3MemberCache {
    pub profile: SteelProfileGeometry,
    pub axis_map: PrincipalAxisMap,
    pub cfg: Ec3Config,
    pub e_kpa: f64,
    pub g_kpa: f64,
    pub fy_kpa: f64,
    pub epsilon: f64,
    pub av_maj_m2: f64,
    pub av_min_m2: f64,
    pub n_rk_kn: f64,
    pub n_pl_rd_kn: f64,
    pub v_pl_maj_rd_kn: f64,
    pub v_pl_min_rd_kn: f64,
    pub m_pl_maj_rk_knm: f64,
    pub m_el_maj_rk_knm: f64,
    pub m_pl_min_rk_knm: f64,
    pub m_el_min_rk_knm: f64,
    pub flange_class_comp: u8,
    pub l_cr_maj_m: f64,
    pub l_cr_min_m: f64,
    pub l_lt_m: f64,
    pub lambda_bar_maj: f64,
    pub lambda_bar_min: f64,
    pub chi_maj: f64,
    pub chi_min: f64,
    pub curve_ltb: Ec3BucklingCurve,
    pub m_cr_c1_1_knm: f64,
}

pub fn select_ec3_curves_rolled_ih(
    p: &SteelProfileGeometry,
    fy_mpa: f64,
) -> (Ec3BucklingCurve, Ec3BucklingCurve, Ec3BucklingCurve) {
    let h_over_b = p.h_m / p.b_m.max(1e-9);
    let tf_mm = p.tf_m * 1000.0;
    let s460 = fy_mpa >= 450.0;
    let (c_maj, c_min) = if h_over_b > 1.2 {
        if tf_mm <= 40.0 {
            if s460 {
                (Ec3BucklingCurve::A0, Ec3BucklingCurve::A0)
            } else {
                (Ec3BucklingCurve::A, Ec3BucklingCurve::B)
            }
        } else if tf_mm <= 100.0 {
            if s460 {
                (Ec3BucklingCurve::A, Ec3BucklingCurve::A)
            } else {
                (Ec3BucklingCurve::B, Ec3BucklingCurve::C)
            }
        } else {
            (Ec3BucklingCurve::D, Ec3BucklingCurve::D)
        }
    } else if tf_mm <= 100.0 {
        if s460 {
            (Ec3BucklingCurve::A, Ec3BucklingCurve::A)
        } else {
            (Ec3BucklingCurve::B, Ec3BucklingCurve::C)
        }
    } else if s460 {
        (Ec3BucklingCurve::C, Ec3BucklingCurve::C)
    } else {
        (Ec3BucklingCurve::D, Ec3BucklingCurve::D)
    };
    let c_ltb = if h_over_b <= 2.0 {
        Ec3BucklingCurve::B
    } else {
        Ec3BucklingCurve::C
    };
    (c_maj, c_min, c_ltb)
}

#[inline]
pub fn ec3_chi(lambda_bar: f64, curve: Ec3BucklingCurve) -> f64 {
    if lambda_bar <= 0.2 {
        return 1.0;
    }
    let phi = 0.5 * (1.0 + curve.alpha_imp() * (lambda_bar - 0.2) + lambda_bar * lambda_bar);
    let disc = (phi * phi - lambda_bar * lambda_bar).max(0.0).sqrt();
    (1.0 / (phi + disc)).min(1.0)
}

#[inline]
pub fn ec3_chi_lt_rolled(lambda_lt: f64, curve: Ec3BucklingCurve, cfg: &Ec3Config) -> f64 {
    if lambda_lt <= cfg.lambda_lt0_rolled {
        return 1.0;
    }
    let l2 = lambda_lt * lambda_lt;
    let phi_lt = 0.5
        * (1.0 + curve.alpha_imp() * (lambda_lt - cfg.lambda_lt0_rolled) + cfg.beta_lt_rolled * l2);
    let disc = (phi_lt * phi_lt - cfg.beta_lt_rolled * l2).max(0.0).sqrt();
    (1.0 / (phi_lt + disc)).min(1.0).min(1.0 / l2)
}

pub fn ec3_shear_areas(p: &SteelProfileGeometry, eta: f64) -> (f64, f64) {
    match p.family {
        ShapeFamily::RolledIH => {
            let av_web = (p.a_m2 - 2.0 * p.b_m * p.tf_m + (p.tw_m + 2.0 * p.r_m) * p.tf_m)
                .max(eta * p.hw_m() * p.tw_m);
            let av_flange = (p.a_m2 - p.hw_m() * p.tw_m).max(0.0);
            (av_web, av_flange)
        }
        ShapeFamily::WeldedIH => (
            eta * p.hw_m() * p.tw_m,
            (p.a_m2 - p.hw_m() * p.tw_m).max(0.0),
        ),
        ShapeFamily::Channel => (
            (p.a_m2 - 2.0 * p.b_m * p.tf_m + (p.tw_m + p.r_m) * p.tf_m)
                .max(eta * p.hw_m() * p.tw_m),
            (2.0 * p.b_m * p.tf_m).min(p.a_m2),
        ),
        ShapeFamily::HollowCircular => {
            let av = 2.0 * p.a_m2 / PI;
            (av, av)
        }
        ShapeFamily::HollowRectangular => {
            let d = (p.b_m + p.h_m).max(1e-9);
            (p.a_m2 * p.h_m / d, p.a_m2 * p.b_m / d)
        }
        ShapeFamily::Angle => (p.h_m * p.tw_m, p.b_m * p.tf_m),
    }
}

#[allow(clippy::too_many_arguments)]
pub fn build_ec3_member_cache(
    profile: SteelProfileGeometry,
    e_kpa: f64,
    g_kpa: f64,
    fy_kpa: f64,
    l_cr_maj_m: f64,
    l_cr_min_m: f64,
    l_lt_m: f64,
    cfg: Ec3Config,
) -> Ec3MemberCache {
    let fy_mpa = fy_kpa / 1000.0;
    let epsilon = (235.0 / fy_mpa.max(1.0)).sqrt();
    let (av_maj_m2, mut av_min_m2) = ec3_shear_areas(&profile, cfg.eta_shear);
    if cfg.staad_source_mode
        && matches!(profile.family, ShapeFamily::RolledIH | ShapeFamily::Channel)
    {
        av_min_m2 = ((4.0 / 3.0) * profile.b_m * profile.tf_m)
            .min(profile.a_m2)
            .max(1e-9);
    }
    let flange_class_comp = match profile.family {
        ShapeFamily::HollowCircular => {
            let dt = profile.h_m / profile.tw_m.max(1e-9);
            let e2 = epsilon * epsilon;
            if dt <= 50.0 * e2 {
                1
            } else if dt <= 70.0 * e2 {
                2
            } else if dt <= 90.0 * e2 {
                3
            } else {
                4
            }
        }
        ShapeFamily::HollowRectangular => {
            let flat = (profile.h_m.max(profile.b_m) - 3.0 * profile.tw_m).max(0.0)
                / profile.tw_m.max(1e-9);
            if flat <= 33.0 * epsilon {
                1
            } else if flat <= 38.0 * epsilon {
                2
            } else if flat <= 42.0 * epsilon {
                3
            } else {
                4
            }
        }
        ShapeFamily::Angle => {
            let t = profile.tf_m.max(1e-9);
            if profile.h_m / t <= 15.0 * epsilon
                && (profile.h_m + profile.b_m) / (2.0 * t) <= 11.5 * epsilon
            {
                3
            } else {
                4
            }
        }
        ShapeFamily::Channel => {
            let cf_tf =
                (profile.b_m - profile.tw_m - profile.r_m).max(0.0) / profile.tf_m.max(1e-9);
            if cf_tf <= 9.0 * epsilon {
                1
            } else if cf_tf <= 10.0 * epsilon {
                2
            } else if cf_tf <= 14.0 * epsilon {
                3
            } else {
                4
            }
        }
        ShapeFamily::RolledIH | ShapeFamily::WeldedIH => {
            let cf_tf = profile.cf_ec3_m() / profile.tf_m.max(1e-9);
            if cf_tf <= 9.0 * epsilon {
                1
            } else if cf_tf <= 10.0 * epsilon {
                2
            } else if cf_tf <= 14.0 * epsilon {
                3
            } else {
                4
            }
        }
    };
    let (c_maj, c_min, curve_ltb) = match profile.family {
        ShapeFamily::HollowCircular | ShapeFamily::HollowRectangular => (
            Ec3BucklingCurve::A,
            Ec3BucklingCurve::A,
            Ec3BucklingCurve::A,
        ),
        ShapeFamily::Channel | ShapeFamily::Angle => (
            Ec3BucklingCurve::C,
            Ec3BucklingCurve::C,
            Ec3BucklingCurve::D,
        ),
        ShapeFamily::RolledIH | ShapeFamily::WeldedIH => {
            select_ec3_curves_rolled_ih(&profile, fy_mpa)
        }
    };
    let n_rk_kn = profile.a_m2 * fy_kpa;
    let n_cr_maj = PI * PI * e_kpa * profile.i_maj_m4 / (l_cr_maj_m * l_cr_maj_m).max(1e-9);
    let n_cr_min = PI * PI * e_kpa * profile.i_min_m4 / (l_cr_min_m * l_cr_min_m).max(1e-9);
    let lambda_bar_maj = (n_rk_kn / n_cr_maj).sqrt();
    let lambda_bar_min = (n_rk_kn / n_cr_min).sqrt();

    let l_lt2 = (l_lt_m * l_lt_m).max(1e-9);
    let iz_term = PI * PI * e_kpa * profile.i_min_m4 / l_lt2;
    let iw_ratio = if profile.iw_m6 > 0.0 {
        profile.iw_m6 / profile.i_min_m4
    } else if matches!(
        profile.family,
        ShapeFamily::RolledIH | ShapeFamily::WeldedIH
    ) {
        0.25 * (profile.h_m - profile.tf_m).powi(2)
    } else {
        0.0
    };
    let torsion_ratio = (l_lt2 * g_kpa * profile.it_m4) / (PI * PI * e_kpa * profile.i_min_m4);
    let m_cr_c1_1_knm = iz_term * (iw_ratio + torsion_ratio).max(0.0).sqrt();

    Ec3MemberCache {
        axis_map: PrincipalAxisMap::from_profile(&profile),
        av_maj_m2,
        av_min_m2,
        n_rk_kn,
        n_pl_rd_kn: n_rk_kn / cfg.gamma_m0,
        v_pl_maj_rd_kn: av_maj_m2 * (fy_kpa / 3.0_f64.sqrt()) / cfg.gamma_m0,
        v_pl_min_rd_kn: av_min_m2 * (fy_kpa / 3.0_f64.sqrt()) / cfg.gamma_m0,
        m_pl_maj_rk_knm: profile.w_pl_maj_m3 * fy_kpa,
        m_el_maj_rk_knm: profile.w_el_maj_m3 * fy_kpa,
        m_pl_min_rk_knm: profile.w_pl_min_m3 * fy_kpa,
        m_el_min_rk_knm: profile.w_el_min_m3 * fy_kpa,
        flange_class_comp,
        l_cr_maj_m,
        l_cr_min_m,
        l_lt_m,
        lambda_bar_maj,
        lambda_bar_min,
        chi_maj: ec3_chi(lambda_bar_maj, c_maj),
        chi_min: ec3_chi(lambda_bar_min, c_min),
        curve_ltb,
        m_cr_c1_1_knm,
        profile,
        cfg,
        e_kpa,
        g_kpa,
        fy_kpa,
        epsilon,
    }
}

#[inline]
pub fn classify_ec3_table_5_2(cache: &Ec3MemberCache, n_comp_kn: f64, m_maj_abs_knm: f64) -> u8 {
    let p = &cache.profile;
    let eps = cache.epsilon;
    match p.family {
        ShapeFamily::HollowCircular | ShapeFamily::HollowRectangular => {
            return cache.flange_class_comp
        }
        ShapeFamily::Angle => {
            return if n_comp_kn <= 0.0 && m_maj_abs_knm <= 1e-12 {
                1
            } else {
                cache.flange_class_comp
            };
        }
        ShapeFamily::RolledIH | ShapeFamily::WeldedIH | ShapeFamily::Channel => {}
    }
    let cw = p.cw_m();
    let tw = p.tw_m.max(1e-9);
    let cw_tw = cw / tw;

    let web_class = if n_comp_kn <= 0.0 && m_maj_abs_knm <= 1e-12 {
        1
    } else if m_maj_abs_knm <= 1e-12 {
        if cw_tw <= 33.0 * eps {
            1
        } else if cw_tw <= 38.0 * eps {
            2
        } else if cw_tw <= 42.0 * eps {
            3
        } else {
            4
        }
    } else {
        let alpha = (0.5 * (1.0 + n_comp_kn / (cw * tw * cache.fy_kpa).max(1e-9))).clamp(0.0, 1.0);
        let lim1 = if alpha > 0.5 {
            396.0 * eps / (13.0 * alpha - 1.0)
        } else if alpha > 1e-6 {
            36.0 * eps / alpha
        } else {
            f64::INFINITY
        };
        let lim2 = if alpha > 0.5 {
            456.0 * eps / (13.0 * alpha - 1.0)
        } else if alpha > 1e-6 {
            41.5 * eps / alpha
        } else {
            f64::INFINITY
        };
        if cw_tw <= lim1 {
            1
        } else if cw_tw <= lim2 {
            2
        } else {
            let sig_n = n_comp_kn / p.a_m2;
            let sig_b = m_maj_abs_knm * (0.5 * cw) / p.i_maj_m4.max(1e-12);
            let sig_max = sig_n + sig_b;
            let sig_min = sig_n - sig_b;
            if sig_max <= 0.0 {
                1
            } else {
                let psi = sig_min / sig_max;
                let lim3 = if psi > -1.0 {
                    42.0 * eps / (0.67 + 0.33 * psi)
                } else {
                    62.0 * eps * (1.0 - psi) * (-psi).sqrt()
                };
                if cw_tw <= lim3 {
                    3
                } else {
                    4
                }
            }
        }
    };
    let flange_class = if n_comp_kn <= 0.0 && m_maj_abs_knm <= 1e-12 {
        1
    } else {
        cache.flange_class_comp
    };
    web_class.max(flange_class)
}

#[inline]
#[allow(clippy::too_many_arguments)]
pub fn eval_ec3_station(
    cache: &Ec3MemberCache,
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
    let (m_maj_abs, m_min_abs) = (m_maj.abs(), m_min.abs());
    let (v_maj_abs, v_min_abs) = (v_maj.abs(), v_min.abs());
    let n_comp = (-n_kn).max(0.0);

    let sec_class = classify_ec3_table_5_2(cache, n_comp, m_maj_abs);
    let u_v_maj = v_maj_abs / cache.v_pl_maj_rd_kn.max(1e-9);
    let u_v_min = v_min_abs / cache.v_pl_min_rd_kn.max(1e-9);
    let rho_maj = if v_maj_abs > 0.5 * cache.v_pl_maj_rd_kn {
        (2.0 * u_v_maj - 1.0).powi(2).min(1.0)
    } else {
        0.0
    };

    let (m_maj_rk, m_min_rk) = if sec_class <= 2 && cache.profile.family != ShapeFamily::Angle {
        (cache.m_pl_maj_rk_knm, cache.m_pl_min_rk_knm)
    } else {
        (cache.m_el_maj_rk_knm, cache.m_el_min_rk_knm)
    };
    let aw = cache.profile.hw_m() * cache.profile.tw_m;
    let m_v_red = rho_maj * (aw * aw / (4.0 * cache.profile.tw_m.max(1e-9))) * cache.fy_kpa;
    let m_maj_rd = ((m_maj_rk - m_v_red).max(1e-9)) / cache.cfg.gamma_m0;
    let m_min_rd = m_min_rk / cache.cfg.gamma_m0;

    let n_ratio = n_kn.abs() / cache.n_pl_rd_kn.max(1e-9);
    let u_cs_comb = if cache.cfg.staad_source_mode
        && cache.profile.family == ShapeFamily::RolledIH
        && sec_class <= 2
        && u_v_maj <= 0.5
        && u_v_min <= 0.5
        && n_ratio < 1.0
    {
        let p = &cache.profile;
        let web_share = ((p.a_m2 - 2.0 * p.b_m * p.tf_m) / p.a_m2.max(1e-9)).clamp(0.0, 0.5);
        let red_y =
            (m_maj_rd * ((1.0 - n_ratio) / (1.0 - 0.5 * web_share).max(1e-9)).min(1.0)).max(1e-9);
        let minor_fac = if n_ratio <= web_share {
            1.0
        } else {
            1.0 - ((n_ratio - web_share) / (1.0 - web_share).max(1e-9)).powi(2)
        };
        let red_z = (m_min_rd * minor_fac).max(1e-9);
        let alpha_b = cache.cfg.biaxial_alpha.unwrap_or(2.0);
        let beta_b = cache
            .cfg
            .biaxial_beta
            .unwrap_or_else(|| (5.0 * n_ratio).max(1.0));
        let biaxial = (m_maj_abs / red_y).powf(alpha_b) + (m_min_abs / red_z).powf(beta_b);
        n_ratio
            .max(m_maj_abs / m_maj_rd)
            .max(m_min_abs / m_min_rd)
            .max(biaxial)
    } else {
        n_ratio + m_maj_abs / m_maj_rd + m_min_abs / m_min_rd
    };

    let (mut best_u, mut best_clause) = (u_v_maj, "EN 1993-1-1 6.2.6 (V_maj)");
    if u_v_min > best_u {
        best_u = u_v_min;
        best_clause = "EN 1993-1-1 6.2.6 (V_min)";
    }
    if u_cs_comb > best_u {
        best_u = u_cs_comb;
        best_clause = if n_kn >= 0.0 {
            "EN 1993-1-1 6.2.9 (Tension+Bend)"
        } else {
            "EN 1993-1-1 6.2.9 (Comp+Bend)"
        };
    }

    let t_abs = tx_knm.abs();
    if cache.cfg.staad_source_mode
        && cache.cfg.torsion_mode != 3
        && (t_abs > 1e-9 || cache.cfg.torsion_mode == 1)
    {
        let p = &cache.profile;
        let sigma_allow = (cache.fy_kpa / cache.cfg.gamma_m0).max(1e-9);
        let u_tors = if matches!(p.family, ShapeFamily::RolledIH | ShapeFamily::WeldedIH) {
            let axial = n_kn.abs() / p.a_m2.max(1e-9);
            let major = m_maj_abs / p.w_el_maj_m3.max(1e-12);
            let minor = m_min_abs / p.w_el_min_m3.max(1e-12);
            let twist = t_abs / p.it_m4.max(1e-12);
            let web_half = (0.5 * p.h_m - p.tf_m).max(0.0);
            let flange_q = p.b_m * p.tf_m * (p.h_m - p.tf_m) * 0.5;
            let web_q = flange_q + 0.5 * p.tw_m * web_half * web_half;
            let stress_pts = [
                (axial + major + minor, twist * p.tf_m),
                (
                    axial + major,
                    twist * p.tf_m + v_min_abs * p.b_m * p.b_m / (8.0 * p.i_min_m4.max(1e-12)),
                ),
                (
                    axial + major * (2.0 * web_half / p.h_m.max(1e-9)),
                    twist * p.tw_m
                        + v_maj_abs * flange_q / (p.i_maj_m4.max(1e-12) * p.tw_m.max(1e-9)),
                ),
                (
                    axial,
                    twist * p.tw_m + v_maj_abs * web_q / (p.i_maj_m4.max(1e-12) * p.tw_m.max(1e-9)),
                ),
            ];
            let max_sq = stress_pts
                .iter()
                .map(|&(sig, tau)| sig * sig + 3.0 * tau * tau)
                .fold(0.0_f64, f64::max);
            max_sq / (sigma_allow * sigma_allow)
        } else {
            let normal = n_kn.abs() / p.a_m2.max(1e-9)
                + m_maj_abs / p.w_el_maj_m3.max(1e-12)
                + m_min_abs / p.w_el_min_m3.max(1e-12);
            let tau_t = match p.family {
                ShapeFamily::HollowCircular => t_abs * (0.5 * p.h_m) / p.it_m4.max(1e-12),
                ShapeFamily::HollowRectangular => {
                    let am = ((p.h_m - p.tw_m).max(1e-6)) * ((p.b_m - p.tw_m).max(1e-6));
                    t_abs / (2.0 * p.tw_m.max(1e-6) * am)
                }
                _ => t_abs * p.tf_m.max(p.tw_m) / p.it_m4.max(1e-12),
            };
            let tau_v = (v_maj_abs / cache.av_maj_m2.max(1e-9))
                .hypot(v_min_abs / cache.av_min_m2.max(1e-9));
            let tau_allow = sigma_allow / 3.0_f64.sqrt();
            (normal / sigma_allow).powi(2) + ((tau_t + tau_v) / tau_allow).powi(2)
        };
        if u_tors > best_u {
            best_u = u_tors;
            best_clause = "EN 1993-1-1 6.2.7(5) (Eq.6.1)";
        }
    }

    let is_hollow_ltb_immune = matches!(cache.profile.family, ShapeFamily::HollowCircular)
        || (cache.profile.family == ShapeFamily::HollowRectangular
            && (cache.profile.h_m - cache.profile.b_m).abs() <= 1e-6);
    let m_b_rd = if is_hollow_ltb_immune {
        m_maj_rk / cache.cfg.gamma_m1
    } else {
        let m_cr = (grad.c1_ltb * cache.m_cr_c1_1_knm).max(1e-9);
        let lam_lt = (m_maj_rk / m_cr).sqrt();
        let chi_lt = if cache.cfg.staad_source_mode {
            ec3_chi(lam_lt, cache.curve_ltb)
        } else {
            ec3_chi_lt_rolled(lam_lt, cache.curve_ltb, &cache.cfg)
        };
        (chi_lt * m_maj_rk / cache.cfg.gamma_m1).min(m_maj_rd)
    };

    if n_comp > 1e-12 {
        let n_y = n_comp / (cache.chi_maj * cache.n_rk_kn / cache.cfg.gamma_m1).max(1e-9);
        let n_z = n_comp / (cache.chi_min * cache.n_rk_kn / cache.cfg.gamma_m1).max(1e-9);
        let c_mlt_denom = (grad.c_mlt - 0.25).max(0.15);

        let (k_yy, k_zz, k_yz, k_zy) = if cache.cfg.staad_source_mode {
            let kyy =
                grad.c_my * (1.0 + 0.8 * cache.lambda_bar_maj.min(1.0) * n_y).min(1.0 + 0.8 * n_y);
            let kyz = grad.c_mz
                * 0.6
                * (1.0 + 1.4 * cache.lambda_bar_min.min(1.0) * n_z).min(1.0 + 1.4 * n_z);
            let kzz =
                grad.c_mz * (1.0 + 1.4 * cache.lambda_bar_min.min(1.0) * n_z).min(1.0 + 1.4 * n_z);
            let kzy = 0.8 * kyy;
            (kyy, kzz, kyz, kzy)
        } else if sec_class <= 2 {
            let kyy = grad.c_my * (1.0 + (cache.lambda_bar_maj - 0.2).min(0.8) * n_y);
            let kzz = grad.c_mz * (1.0 + (2.0 * cache.lambda_bar_min - 0.6).min(1.4) * n_z);
            let kyz = 0.6 * kzz;
            let kzy = if cache.cfg.susceptible_to_ltb {
                let t1 = 1.0 - (0.1 * cache.lambda_bar_min / c_mlt_denom) * n_z;
                let t2 = 1.0 - (0.1 / c_mlt_denom) * n_z;
                if cache.lambda_bar_min < 0.4 {
                    (0.6 + cache.lambda_bar_min).min(t1)
                } else {
                    t1.max(t2)
                }
            } else {
                0.6 * kyy
            };
            (kyy, kzz, kyz, kzy)
        } else {
            let kyy = grad.c_my * (1.0 + (0.6 * cache.lambda_bar_maj).min(0.6) * n_y);
            let kzz = grad.c_mz * (1.0 + (0.6 * cache.lambda_bar_min).min(0.6) * n_z);
            let kyz = kzz;
            let kzy = if cache.cfg.susceptible_to_ltb {
                (1.0 - (0.05 * cache.lambda_bar_min / c_mlt_denom) * n_z)
                    .max(1.0 - (0.05 / c_mlt_denom) * n_z)
            } else {
                0.8 * kyy
            };
            (kyy, kzz, kyz, kzy)
        };

        let m_min_rd_m1 = m_min_rk / cache.cfg.gamma_m1;
        let eq_661 = n_y
            + k_yy * (m_maj_abs / m_b_rd.max(1e-9))
            + k_yz * (m_min_abs / m_min_rd_m1.max(1e-9));
        let eq_662 = n_z
            + k_zy * (m_maj_abs / m_b_rd.max(1e-9))
            + k_zz * (m_min_abs / m_min_rd_m1.max(1e-9));
        if eq_661 > best_u {
            best_u = eq_661;
            best_clause = "EN 1993-1-1 6.3.3 Eq.6.61";
        }
        if eq_662 > best_u {
            best_u = eq_662;
            best_clause = "EN 1993-1-1 6.3.3 Eq.6.62";
        }
    } else {
        let u_ltb = m_maj_abs / m_b_rd.max(1e-9);
        if u_ltb > best_u {
            best_u = u_ltb;
            best_clause = "EN 1993-1-1 6.3.2.3 (LTB)";
        }
    }

    let open_torsion_hold = !cache.cfg.staad_source_mode
        && cache.cfg.torsion_mode != 3
        && matches!(
            cache.profile.family,
            ShapeFamily::RolledIH | ShapeFamily::WeldedIH | ShapeFamily::Channel
        )
        && tx_knm.abs() > 0.05 * m_min_rd.max(0.1);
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
