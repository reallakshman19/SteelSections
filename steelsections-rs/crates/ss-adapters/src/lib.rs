pub mod section_catalog;
pub mod single_support;
pub mod staad_exchange;
pub mod staad_export;
pub mod workbench_v2;

use section_catalog::CatalogProfile;
use serde::{Deserialize, Serialize};
use ss_ir::{BeamFormulation, Diagnostic, JointId, SectionId, SegmentId, StructuralModel};
use std::collections::BTreeMap;
use thiserror::Error;

#[derive(Error, Debug)]
pub enum AdapterError {
    #[error("Failed to parse JSON payload: {0}")]
    Json(#[from] serde_json::Error),
    #[error("Unsupported or invalid schema: {0}")]
    Schema(String),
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
}

#[derive(Debug, Clone)]
pub struct DecodedInput {
    pub model: StructuralModel,
    pub context: CompatibilityContext,
}

/// Decodes raw STAAD `.std` text, Single Support JSON, canonical workbench-v2 JSON, or direct ss-ir JSON.
pub fn decode_payload(payload_bytes: &[u8]) -> Result<DecodedInput, AdapterError> {
    if let Ok(text) = std::str::from_utf8(payload_bytes) {
        let trimmed = text.trim_start();
        if trimmed.len() >= 5 && trimmed[..5].eq_ignore_ascii_case("STAAD") {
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

    if schema.starts_with("workbench-v2") || raw.get("members").is_some() {
        let doc: workbench_v2::WorkbenchV2Doc = serde_json::from_value(raw)?;
        return workbench_v2::lower_workbench_v2(doc);
    }

    let model: StructuralModel = serde_json::from_value(raw)?;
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
        },
    })
}
