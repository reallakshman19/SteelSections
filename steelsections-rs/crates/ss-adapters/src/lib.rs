pub mod section_catalog;
pub mod single_support;
pub mod staad_exchange;
pub mod staad_export;
pub mod workbench_v2;

use section_catalog::CatalogProfile;
use serde::{Deserialize, Serialize};
use ss_ir::{
    AnalysisMode, BeamFormulation, Diagnostic, JointId, LoadCombination, PrimaryLoadCase,
    SectionId, SegmentId, StructuralModel,
};
use std::collections::BTreeMap;
use thiserror::Error;

#[derive(Error, Debug)]
pub enum AdapterError {
    #[error("Failed to parse JSON payload: {0}")]
    Json(#[from] serde_json::Error),
    #[error("Unsupported or invalid schema: {0}")]
    Schema(String),
    #[error("Unsupported or invalid STAAD input: {0}")]
    Staad(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum EngineMode {
    SingleSupport,
    WorkbenchV2,
    StaadImportReview,
    DirectIr,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct MemberDesignOverride {
    pub ly_m: Option<f64>,
    pub lz_m: Option<f64>,
    pub unl_m: Option<f64>,
    pub ky: Option<f64>,
    pub kz: Option<f64>,
    pub dff_ratio: Option<f64>,
    pub ratio_limit: Option<f64>,
    pub is_cantilever: bool,
    pub dj1_joint: Option<JointId>,
    pub dj2_joint: Option<JointId>,
    #[serde(default)]
    pub sgr: Option<u32>,
    #[serde(default)]
    pub torsion_mode: Option<u32>,
    #[serde(default)]
    pub c1: Option<f64>,
    #[serde(default)]
    pub unf: Option<f64>,
    #[serde(default)]
    pub alpha: Option<f64>,
    #[serde(default)]
    pub beta: Option<f64>,
    #[serde(default)]
    pub fy_kpa: Option<f64>,
    #[serde(default)]
    pub fu_kpa: Option<f64>,
    #[serde(default)]
    pub beam_station_flag: Option<u32>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct DesignMetadata {
    pub code_name: String,
    pub serviceability_case_ids: Vec<String>,
    pub strength_case_ids: Vec<String>,
    pub member_overrides: BTreeMap<SegmentId, MemberDesignOverride>,
    pub catalog_profiles: BTreeMap<SectionId, CatalogProfile>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompatibilityContext {
    pub mode: EngineMode,
    pub schema_version: String,
    pub source_binding_hash: Option<String>,
    pub joint_name_by_id: BTreeMap<JointId, String>,
    pub segment_name_by_id: BTreeMap<SegmentId, String>,
    pub inherited_holds: Vec<Diagnostic>,
    #[serde(default)]
    pub design_meta: Option<DesignMetadata>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub workbench_p_delta_max_iter: Option<usize>,
}

#[derive(Debug, Clone)]
pub struct DecodedInput {
    pub model: StructuralModel,
    pub context: CompatibilityContext,
}

fn insert_combination(
    combinations: &mut BTreeMap<String, LoadCombination>,
    primary_loads: &BTreeMap<String, PrimaryLoadCase>,
    combination: LoadCombination,
) -> Result<(), AdapterError> {
    let id = &combination.id;
    if combinations.contains_key(id) || primary_loads.contains_key(id) {
        return Err(AdapterError::Schema(format!("Duplicate load case '{id}'")));
    }
    for (primary_id, factor) in &combination.factors {
        if !primary_loads.contains_key(primary_id) {
            return Err(AdapterError::Schema(format!(
                "Combination '{id}' references undefined primary case '{primary_id}'"
            )));
        }
        if !factor.is_finite() {
            return Err(AdapterError::Schema(format!(
                "Combination '{id}' has a non-finite factor for '{primary_id}'"
            )));
        }
    }
    combinations.insert(id.clone(), combination);
    Ok(())
}

/// Decodes raw STAAD `.std` text, standalone Single Support or Workbench JSON, or direct ss-ir JSON.
pub fn decode_payload(payload_bytes: &[u8]) -> Result<DecodedInput, AdapterError> {
    if let Ok(text) = std::str::from_utf8(payload_bytes) {
        let trimmed = text.trim_start();
        if trimmed
            .as_bytes()
            .get(..5)
            .is_some_and(|prefix| prefix.eq_ignore_ascii_case(b"STAAD"))
        {
            return staad_exchange::parse_staad_std(
                text,
                BeamFormulation::Timoshenko,
                EngineMode::StaadImportReview,
            );
        }
    }

    let raw: serde_json::Value = serde_json::from_slice(payload_bytes)?;
    let schema = raw
        .get("schema")
        .or_else(|| raw.get("schema_version"))
        .and_then(|v| v.as_str())
        .unwrap_or("");

    if schema.starts_with("single-support") || raw.get("template").is_some() {
        let doc: single_support::SingleSupportDoc = serde_json::from_value(raw)?;
        return single_support::lower_single_support(doc);
    }

    if schema == "steel-sections/workbench-v2" {
        return Err(AdapterError::Schema(
            "The application Workbench schema requires lowering to the standalone Rust workbench-v2 schema".into(),
        ));
    }

    if schema.starts_with("workbench-v2") || raw.get("members").is_some() {
        let doc: workbench_v2::WorkbenchV2Doc = serde_json::from_value(raw)?;
        return workbench_v2::lower_workbench_v2(doc);
    }

    // Workbench's direct IR request carries its explicit iteration budget.
    // This mode solves the named combinations only, like the application.
    let workbench_p_delta_max_iter = raw
        .get("workbench_p_delta_max_iter")
        .map(|limit| {
            limit
                .as_u64()
                .and_then(|n| usize::try_from(n).ok())
                .filter(|&n| n > 0)
                .ok_or_else(|| {
                    AdapterError::Schema(
                        "P-Delta iteration limit must be a positive integer".into(),
                    )
                })
        })
        .transpose()?;
    let model: StructuralModel = serde_json::from_value(raw)?;
    if workbench_p_delta_max_iter.is_some()
        && (model.analysis_mode != AnalysisMode::PDeltaSmallRotation
            || model.load_combinations.is_empty())
    {
        return Err(AdapterError::Schema(
            "Workbench P-Delta requires second-order analysis and named combinations".into(),
        ));
    }
    let joint_name_by_id = model
        .joints
        .iter()
        .map(|j| {
            (
                j.id,
                j.source_ref.clone().unwrap_or_else(|| j.id.to_string()),
            )
        })
        .collect();
    let segment_name_by_id = model
        .segments
        .iter()
        .map(|s| (s.id, s.id.to_string()))
        .collect();

    Ok(DecodedInput {
        model,
        context: CompatibilityContext {
            mode: EngineMode::DirectIr,
            schema_version: "ss-ir-v1".into(),
            source_binding_hash: None,
            joint_name_by_id,
            segment_name_by_id,
            inherited_holds: Vec::new(),
            design_meta: None,
            workbench_p_delta_max_iter,
        },
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unicode_non_staad_input_returns_decode_error() {
        assert!(matches!(
            decode_payload("a\u{e9}\u{20ac}".as_bytes()),
            Err(AdapterError::Json(_))
        ));
    }
}
