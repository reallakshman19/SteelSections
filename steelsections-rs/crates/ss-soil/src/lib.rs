pub mod coupled_sleeper;
pub mod footing;
pub mod reserved_scopes;
pub mod sleeper;
pub mod transport;

use serde::{Deserialize, Serialize};
use ss_ir::{Diagnostic, DiagnosticCode, Severity};

/// Distinct physical quantity (kN/m^3) — never interchangeable with nodal spring stiffness (kN/m).
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct SubgradeModulusKnM3(pub f64);

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SoilProfile {
    pub subgrade_modulus: SubgradeModulusKnM3,
    pub allowable_bearing_sls_kpa: Option<f64>,
    pub design_bearing_uls_kpa: Option<f64>,
    pub friction_coeff_mu: f64,
    pub backfill_unit_weight_kn_m3: f64,
    pub groundwater_depth_below_grade_m: Option<f64>,
    pub water_unit_weight_kn_m3: f64,
    pub source_report_ref: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum SoilCapability {
    RigidFootingAssessment,
    IndependentWinklerSleeper,
    OneWayReactionTransferSleeper,
    SimultaneousCoupledSleeperFirstOrder,
    Mitc4BaseplateContact,
    TrenchShellContact,
    CombinedPDeltaAndSoilContact,
    ContinuumOrPileSoil,
}

pub fn check_soil_admission(
    cap: SoilCapability,
    is_p_delta_frame: bool,
    source_binding_stale: bool,
) -> Vec<Diagnostic> {
    let mut diags = Vec::new();
    if is_p_delta_frame && matches!(cap, SoilCapability::SimultaneousCoupledSleeperFirstOrder) {
        diags.push(Diagnostic {
            severity: Severity::Error,
            code: DiagnosticCode::UnsupportedFeatureCombination {
                feature_a: "PDeltaSmallRotation".into(),
                feature_b: "SimultaneousCoupledSleeper".into(),
            },
        });
    }
    if matches!(
        cap,
        SoilCapability::CombinedPDeltaAndSoilContact | SoilCapability::ContinuumOrPileSoil
    ) {
        diags.push(Diagnostic {
            severity: Severity::Error,
            code: DiagnosticCode::UnsupportedFeatureCombination {
                feature_a: format!("{cap:?}"),
                feature_b: "StandardProductionPath".into(),
            },
        });
    }
    if source_binding_stale {
        diags.push(Diagnostic {
            severity: Severity::Hold,
            code: DiagnosticCode::IncompleteCoverageHold {
                scope: format!("{cap:?}"),
                reason: "Inherited hold: upstream frame reaction transfer binding is stale".into(),
            },
        });
    }
    diags
}
