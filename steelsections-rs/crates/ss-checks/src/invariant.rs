use serde::{Deserialize, Serialize};
use ss_ir::{SectionEligibility, SectionId};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum CheckStatus {
    Pass,
    Fail,
    Hold,
    Provisional,
    ElasticReferenceOnly,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ShapeFamily {
    RolledIH,
    WeldedIH,
    Channel,
    HollowRectangular,
    HollowCircular,
    Angle,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SteelProfileGeometry {
    pub section_id: SectionId,
    pub designation: String,
    pub family: ShapeFamily,
    pub eligibility: SectionEligibility,
    pub axis_swapped: bool,
    pub h_m: f64,
    pub b_m: f64,
    pub tw_m: f64,
    pub tf_m: f64,
    pub r_m: f64,
    pub a_m2: f64,
    pub i_maj_m4: f64,
    pub i_min_m4: f64,
    pub w_el_maj_m3: f64,
    pub w_el_min_m3: f64,
    pub w_pl_maj_m3: f64,
    pub w_pl_min_m3: f64,
    pub it_m4: f64,
    pub iw_m6: f64,
    pub bs_u_factor: Option<f64>,
    pub bs_x_index: Option<f64>,
}

impl SteelProfileGeometry {
    #[inline]
    pub fn hw_m(&self) -> f64 {
        (self.h_m - 2.0 * self.tf_m).max(0.0)
    }
    #[inline]
    pub fn cw_m(&self) -> f64 {
        (self.h_m - 2.0 * self.tf_m - 2.0 * self.r_m).max(0.0)
    }
    #[inline]
    pub fn cf_ec3_m(&self) -> f64 {
        (0.5 * (self.b_m - self.tw_m - 2.0 * self.r_m)).max(0.0)
    }
    #[inline]
    pub fn b_out_bs_m(&self) -> f64 {
        0.5 * self.b_m
    }
    #[inline]
    pub fn r_gyr_maj_m(&self) -> f64 {
        (self.i_maj_m4 / self.a_m2).sqrt()
    }
    #[inline]
    pub fn r_gyr_min_m(&self) -> f64 {
        (self.i_min_m4 / self.a_m2).sqrt()
    }
}

#[derive(Debug, Clone, Copy)]
pub struct PrincipalAxisMap {
    pub major_is_local_z: bool,
}

impl PrincipalAxisMap {
    #[inline]
    pub fn from_profile(p: &SteelProfileGeometry) -> Self {
        Self {
            major_is_local_z: !p.axis_swapped,
        }
    }

    #[inline]
    pub fn project(&self, vy: f64, vz: f64, my: f64, mz: f64) -> (f64, f64, f64, f64) {
        if self.major_is_local_z {
            (mz, my, vy, vz)
        } else {
            (my, mz, vz, vy)
        }
    }
}

#[derive(Debug, Clone, Copy)]
pub struct CaseMomentGradient {
    pub c1_ltb: f64,
    pub c_my: f64,
    pub c_mz: f64,
    pub c_mlt: f64,
    pub m_lt_bs: f64,
    pub m_x_bs: f64,
    pub m_y_bs: f64,
}

impl Default for CaseMomentGradient {
    fn default() -> Self {
        Self {
            c1_ltb: 1.0,
            c_my: 1.0,
            c_mz: 1.0,
            c_mlt: 1.0,
            m_lt_bs: 1.0,
            m_x_bs: 1.0,
            m_y_bs: 1.0,
        }
    }
}

#[derive(Debug, Clone, Copy)]
pub struct StationEvalOut {
    pub utilization: f64,
    pub clause: &'static str,
    pub status: CheckStatus,
    pub section_class: u8,
}
