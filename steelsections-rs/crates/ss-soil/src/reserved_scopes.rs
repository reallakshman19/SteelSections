use serde::{Deserialize, Serialize};
use ss_ir::{Diagnostic, DiagnosticCode, Severity};

/// Distinct interface boundary for the Mindlin MITC4 baseplate/grout + tension-anchor model.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Mitc4BaseplateSpec {
    pub plate_bx_m: f64,
    pub plate_bz_m: f64,
    pub plate_thickness_m: f64,
    pub grout_ks_kn_m3: f64,
    pub anchor_coords_m: Vec<[f64; 2]>,
    pub anchor_tension_stiffness_kn_m: f64,
    pub washer_patch_radius_m: Option<f64>,
}

/// Distinct interface boundary for the explicit trench shell study route.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TrenchShellSpec {
    pub trench_depth_m: f64,
    pub wall_thickness_m: f64,
    pub soil_ks_lateral_kn_m3: f64,
    pub compression_only_backfill: bool,
}

pub fn reserved_scope_hold(scope_name: &str) -> Diagnostic {
    Diagnostic {
        severity: Severity::Hold,
        code: DiagnosticCode::IncompleteCoverageHold {
            scope: scope_name.to_string(),
            reason: "Reserved distinct scope: retain qualified Python/reference route until independently benchmarked".into(),
        },
    }
}
