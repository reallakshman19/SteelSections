pub mod aisc360;
pub mod bs5950;
pub mod bulk_eval;
pub mod ec3;
pub mod invariant;
pub mod serviceability;

use crate::invariant::CheckStatus;
use serde::{Deserialize, Serialize};
use ss_ir::{Diagnostic, PhysicalMemberId};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum AiscMethod {
    Lrfd,
    Asd,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Ec3InteractionMethod {
    AnnexA,
    AnnexB,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum DesignCodeBasis {
    Eurocode3 {
        gamma_m0_milli: u32,
        gamma_m1_milli: u32,
        gamma_m2_milli: u32,
        interaction_method: Ec3InteractionMethod,
    },
    Bs5950,
    Aisc360 {
        edition_year: u16,
        method: AiscMethod,
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GoverningReceipt {
    pub physical_member_id: PhysicalMemberId,
    pub code_basis: DesignCodeBasis,
    pub status: CheckStatus,
    pub governing_utilization: f64,
    pub limit_ratio: f64,
    pub governing_clause: String,
    pub governing_case_id: String,
    pub governing_station_x_m: f64,
    pub governing_side_flag: u8,
    pub section_class: u8,
    pub concurrent_demands_kn_knm: [f64; 6],
    pub material_grade_provenance: String,
    pub section_provenance: String,
    pub inherited_holds: Vec<Diagnostic>,
}
