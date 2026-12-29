use crate::invariant::*;
use crate::AiscMethod;
use ss_ir::SectionEligibility;
use std::f64::consts::PI;

#[derive(Debug, Clone, Copy)]
pub struct AiscFactors {
    pub phi: f64,
    pub omega: f64,
}

impl AiscFactors {
    pub const TENSION_YIELD: Self = Self {
        phi: 0.90,
        omega: 1.67,
    };
    pub const COMPRESSION: Self = Self {
        phi: 0.90,
        omega: 1.67,
    };
    pub const FLEXURE: Self = Self {
        phi: 0.90,
        omega: 1.67,
    };
    pub const SHEAR_ROLLED_I: Self = Self {
        phi: 1.00,
        omega: 1.50,
    };
    pub const SHEAR_GENERAL: Self = Self {
        phi: 0.90,
        omega: 1.67,
    };
    pub const TORSION: Self = Self {
        phi: 0.90,
        omega: 1.67,
    };

    #[inline]
    pub fn available(self, rn: f64, method: AiscMethod) -> f64 {
        match method {
            AiscMethod::Lrfd => self.phi * rn,
            AiscMethod::Asd => rn / self.omega,
        }
    }
}

#[derive(Debug, Clone)]
pub struct AiscMemberCache {
    pub profile: SteelProfileGeometry,
    pub method: AiscMethod,
    pub axis_map: PrincipalAxisMap,
    pub e_kpa: f64,
    pub fy_kpa: f64,
    pub is_cantilever: bool,
    pub is_slender_compression: bool,
    pub pt_avail_kn: f64,
    pub pc_avail_kn: f64,
    pub vy_avail_kn: f64,
    pub vz_avail_kn: f64,
    pub t_avail_knm: Option<f64>,
    pub mp_maj_knm: f64,
    pub mr_maj_knm: f64,
    pub mc_min_avail_knm: f64,
    pub lb_m: f64,
    pub lp_m: f64,
    pub lr_m: f64,
    pub fcr_cb1_kpa: f64,
    pub s_maj_m3: f64,
}

/// Builds Tier-A + Tier-B AISC 360-16/22 member capacity cache (LRFD or ASD) in canonical kN, m, kPa.
#[allow(clippy::too_many_arguments)]
pub fn build_aisc_member_cache(
    profile: SteelProfileGeometry,
    e_kpa: f64,
    fy_kpa: f64,
    lc_maj_m: f64,
    lc_min_m: f64,
    lb_m: f64,
    is_cantilever: bool,
    method: AiscMethod,
) -> AiscMemberCache {
    let sqrt_e_fy = (e_kpa / fy_kpa.max(1.0)).sqrt();

    // Chapter B Table B4.1a compression slenderness check (rolled I/H)
    let bf_2tf = 0.5 * profile.b_m / profile.tf_m.max(1e-9);
    let h_tw = profile.cw_m() / profile.tw_m.max(1e-9);
    let is_slender_comp = match profile.family {
        ShapeFamily::RolledIH | ShapeFamily::WeldedIH => {
            bf_2tf > 0.56 * sqrt_e_fy || h_tw > 1.49 * sqrt_e_fy
        }
        ShapeFamily::HollowCircular => {
            (profile.h_m / profile.tw_m.max(1e-9)) > 0.11 * (e_kpa / fy_kpa.max(1.0))
        }
        _ => false,
    };

    // Chapter D tension yielding
    let pt_avail_kn = AiscFactors::TENSION_YIELD.available(fy_kpa * profile.a_m2, method);

    // Chapter E3 flexural buckling (governs max KL/r)
    let kl_r = (lc_maj_m / profile.r_gyr_maj_m().max(1e-9))
        .max(lc_min_m / profile.r_gyr_min_m().max(1e-9));
    let fe = PI * PI * e_kpa / (kl_r * kl_r).max(1e-9);
    let fcr_e = if kl_r <= 4.71 * sqrt_e_fy {
        (0.658_f64.powf(fy_kpa / fe)) * fy_kpa
    } else {
        0.877 * fe
    };
    let pc_avail_kn = AiscFactors::COMPRESSION.available(fcr_e * profile.a_m2, method);

    // Chapter F2 doubly symmetric I/H LTB parameters
    let ho = (profile.h_m - profile.tf_m).max(1e-9);
    let r_y = profile.r_gyr_min_m().max(1e-9);
    let lp_m = 1.76 * r_y * sqrt_e_fy;
    let cw = if profile.iw_m6 > 0.0 {
        profile.iw_m6
    } else {
        0.25 * profile.i_min_m4 * ho * ho
    };
    let rts = ((profile.i_min_m4 * cw).sqrt() / profile.w_el_maj_m3.max(1e-12))
        .sqrt()
        .max(r_y);
    let c_sym = 1.0;
    let jc_sxho = (profile.it_m4 * c_sym) / (profile.w_el_maj_m3 * ho).max(1e-12);
    let ratio_7 = 0.7 * fy_kpa / e_kpa;
    let lr_m = 1.95
        * rts
        * (e_kpa / (0.7 * fy_kpa))
        * (jc_sxho + (jc_sxho * jc_sxho + 6.76 * ratio_7 * ratio_7).sqrt()).sqrt();

    let lb_rts = (lb_m / rts).max(1e-6);
    let fcr_cb1_kpa =
        (PI * PI * e_kpa / (lb_rts * lb_rts)) * (1.0 + 0.078 * jc_sxho * lb_rts * lb_rts).sqrt();

    let mp_maj_knm = fy_kpa * profile.w_pl_maj_m3;
    let mr_maj_knm = 0.7 * fy_kpa * profile.w_el_maj_m3;

    // Chapter F6 minor-axis bending (capped at 1.6 * Fy * Sy)
    let mn_min = (fy_kpa * profile.w_pl_min_m3).min(1.6 * fy_kpa * profile.w_el_min_m3);
    let mc_min_avail_knm = AiscFactors::FLEXURE.available(mn_min, method);

    // Chapter G2 shear
    let aw_maj = profile.h_m * profile.tw_m;
    let shear_fac = if matches!(profile.family, ShapeFamily::RolledIH) && h_tw <= 2.24 * sqrt_e_fy {
        AiscFactors::SHEAR_ROLLED_I
    } else {
        AiscFactors::SHEAR_GENERAL
    };
    let vy_avail_kn = shear_fac.available(0.6 * fy_kpa * aw_maj, method);
    let vz_avail_kn = AiscFactors::SHEAR_GENERAL
        .available(0.6 * fy_kpa * (2.0 * profile.b_m * profile.tf_m), method);

    // Chapter H3 closed HSS circular torsion
    let t_avail_knm = if profile.family == ShapeFamily::HollowCircular {
        let c_tor = 0.5 * PI * (profile.h_m - profile.tw_m).powi(2) * profile.tw_m;
        Some(AiscFactors::TORSION.available(0.6 * fy_kpa * c_tor, method))
    } else {
        None
    };

    AiscMemberCache {
        axis_map: PrincipalAxisMap::from_profile(&profile),
        method,
        e_kpa,
        fy_kpa,
        is_cantilever,
        is_slender_compression: is_slender_comp,
        pt_avail_kn,
        pc_avail_kn,
        vy_avail_kn,
        vz_avail_kn,
        t_avail_knm,
        mp_maj_knm,
        mr_maj_knm,
        mc_min_avail_knm,
        lb_m,
        lp_m,
        lr_m,
        fcr_cb1_kpa,
        s_maj_m3: profile.w_el_maj_m3,
        profile,
    }
}

#[inline]
pub fn compute_aisc_cb(m_max: f64, ma: f64, mb: f64, mc: f64, is_cantilever: bool) -> f64 {
    if is_cantilever || m_max <= 1e-12 {
        return 1.0;
    }
    let denom = 2.5 * m_max + 3.0 * ma + 4.0 * mb + 3.0 * mc;
    if denom <= 1e-12 {
        1.0
    } else {
        ((12.5 * m_max) / denom).clamp(1.0, 3.0)
    }
}

#[inline]
pub fn aisc_mc_major_avail(cache: &AiscMemberCache, cb: f64) -> f64 {
    let mn = if cache.lb_m <= cache.lp_m {
        cache.mp_maj_knm
    } else if cache.lb_m <= cache.lr_m {
        let frac = (cache.lb_m - cache.lp_m) / (cache.lr_m - cache.lp_m).max(1e-9);
        (cb * (cache.mp_maj_knm - (cache.mp_maj_knm - cache.mr_maj_knm) * frac))
            .min(cache.mp_maj_knm)
    } else {
        (cb * cache.fcr_cb1_kpa * cache.s_maj_m3).min(cache.mp_maj_knm)
    };
    AiscFactors::FLEXURE.available(mn, cache.method)
}

#[inline]
#[allow(clippy::too_many_arguments)]
pub fn eval_aisc_station(
    cache: &AiscMemberCache,
    cb: f64,
    n_kn: f64,
    vy_kn: f64,
    vz_kn: f64,
    tx_knm: f64,
    my_knm: f64,
    mz_knm: f64,
    limit_ratio: f64,
) -> StationEvalOut {
    let (m_maj, m_min, _v_maj, _v_min) = cache.axis_map.project(vy_kn, vz_kn, my_knm, mz_knm);
    let mc_maj = aisc_mc_major_avail(cache, cb);
    let u_vy = vy_kn.abs() / cache.vy_avail_kn.max(1e-9);
    let u_vz = vz_kn.abs() / cache.vz_avail_kn.max(1e-9);

    let pr = n_kn.abs();
    let pc = if n_kn >= 0.0 {
        cache.pt_avail_kn
    } else {
        cache.pc_avail_kn
    };
    let ax = pr / pc.max(1e-9);
    let bend = m_maj.abs() / mc_maj.max(1e-9) + m_min.abs() / cache.mc_min_avail_knm.max(1e-9);
    let (mut best_u, mut best_clause) = if ax >= 0.2 {
        (ax + (8.0 / 9.0) * bend, "AISC 360 H1-1a")
    } else {
        (0.5 * ax + bend, "AISC 360 H1-1b")
    };

    if u_vy > best_u {
        best_u = u_vy;
        best_clause = "AISC 360 G2 (Vy)";
    }
    if u_vz > best_u {
        best_u = u_vz;
        best_clause = "AISC 360 G2 (Vz)";
    }

    let mut torsion_hold = false;
    if tx_knm.abs() > 1e-6 {
        if let Some(t_avail) = cache.t_avail_knm {
            let u_t = tx_knm.abs() / t_avail.max(1e-9);
            if u_t > best_u {
                best_u = u_t;
                best_clause = "AISC 360 H3.1";
            }
        } else if tx_knm.abs() > 0.05 * cache.mc_min_avail_knm.max(0.1) {
            torsion_hold = true;
        }
    }

    let status = if cache.profile.eligibility == SectionEligibility::ElasticReferenceOnly {
        CheckStatus::ElasticReferenceOnly
    } else if cache.is_slender_compression || torsion_hold {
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
        section_class: if cache.is_slender_compression { 4 } else { 1 },
    }
}
