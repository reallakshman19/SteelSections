use crate::{insert_combination, AdapterError, CompatibilityContext, DecodedInput, EngineMode};
use serde::Deserialize;
use ss_ir::*;
use std::collections::{BTreeMap, HashMap, HashSet};

#[derive(Debug, Clone, PartialEq, Eq, Hash, Deserialize)]
#[serde(untagged)]
pub enum RawId {
    Int(u32),
    Str(String),
}

impl RawId {
    pub fn as_label(&self) -> String {
        match self {
            Self::Int(n) => n.to_string(),
            Self::Str(s) => s.clone(),
        }
    }

    fn canonical_numeric_id(&self) -> Option<u32> {
        match self {
            Self::Int(id) => Some(*id),
            Self::Str(label) => label
                .parse::<u32>()
                .ok()
                .filter(|id| id.to_string() == *label),
        }
    }
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WorkbenchV2Doc {
    #[serde(default = "default_schema", alias = "schema_version")]
    pub schema: String,
    #[serde(default)]
    pub mode: Option<String>,
    #[serde(default)]
    pub formulation: Option<String>,
    #[serde(default)]
    pub analysis_mode: Option<String>,
    #[serde(default = "default_gravity")]
    pub gravity_m_s2: f64,
    #[serde(default)]
    pub source_binding_hash: Option<String>,
    #[serde(default)]
    pub source_binding_stale: bool,
    pub joints: Vec<WbJoint>,
    #[serde(default)]
    pub ports: Vec<WbPort>,
    pub materials: Vec<WbMaterial>,
    pub sections: Vec<WbSection>,
    pub members: Vec<WbMember>,
    #[serde(default)]
    pub supports: Vec<WbSupport>,
    #[serde(default)]
    pub primary_loads: Vec<WbPrimaryLoad>,
    #[serde(default)]
    pub load_combinations: Vec<WbLoadComb>,
}

fn default_schema() -> String {
    "workbench-v2".into()
}
fn default_gravity() -> f64 {
    9.80665
}

#[derive(Debug, Deserialize)]
pub struct WbJoint {
    pub id: RawId,
    pub x: f64,
    pub y: f64,
    pub z: f64,
}

#[derive(Debug, Deserialize)]
pub struct WbPort {
    pub id: RawId,
    pub host_joint: RawId,
    pub x: f64,
    pub y: f64,
    pub z: f64,
}

#[derive(Debug, Deserialize)]
pub struct WbMaterial {
    pub id: RawId,
    pub name: String,
    #[serde(alias = "E_kpa", alias = "e")]
    pub e_kpa: f64,
    #[serde(default = "default_nu", alias = "poisson")]
    pub nu: f64,
    #[serde(default, alias = "G_kpa")]
    pub g_kpa: Option<f64>,
    #[serde(default = "default_gamma", alias = "density_kn_m3")]
    pub unit_weight_kn_m3: f64,
    #[serde(default)]
    pub fy_kpa: Option<f64>,
    #[serde(default)]
    pub fu_kpa: Option<f64>,
    #[serde(default)]
    pub provenance: Option<String>,
}

fn default_nu() -> f64 {
    0.3
}
fn default_gamma() -> f64 {
    78.5
}

#[derive(Debug, Deserialize)]
pub struct WbSection {
    pub id: RawId,
    pub designation: String,
    #[serde(default)]
    pub catalog_provenance: Option<String>,
    #[serde(default)]
    pub elastic_reference_only: bool,
    #[serde(default)]
    pub axis_swapped: bool,
    #[serde(alias = "A")]
    pub ax_m2: f64,
    #[serde(default, alias = "Ay")]
    pub ay_m2: Option<f64>,
    #[serde(default, alias = "Az")]
    pub az_m2: Option<f64>,
    #[serde(alias = "J", alias = "Ix")]
    pub ix_m4: f64,
    #[serde(alias = "Iy")]
    pub iy_m4: f64,
    #[serde(alias = "Iz")]
    pub iz_m4: f64,
    #[serde(default = "default_dim")]
    pub depth_y_m: f64,
    #[serde(default = "default_dim")]
    pub width_z_m: f64,
    #[serde(default)]
    pub root_radius_m: Option<f64>,
}

fn default_dim() -> f64 {
    0.2
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WbMember {
    pub id: RawId,
    #[serde(default)]
    pub physical_member_id: Option<RawId>,
    #[serde(default)]
    pub role: Option<String>,
    pub node_i: RawId,
    pub node_j: RawId,
    pub material_id: RawId,
    pub section_id: RawId,
    #[serde(default)]
    pub beta_deg: f64,
    #[serde(default)]
    pub is_truss: bool,
    #[serde(default)]
    pub releases: [bool; 12],
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WbSupport {
    pub joint_id: RawId,
    #[serde(default)]
    pub fixed: [bool; 6],
    #[serde(default)]
    pub prescribed_disp: [Option<f64>; 6],
    #[serde(default)]
    pub springs_kn_per_m: [Option<f64>; 6],
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WbPrimaryLoad {
    pub id: String,
    #[serde(default)]
    pub explicit_zero: bool,
    #[serde(default)]
    pub selfweight_factor_y: Option<f64>,
    #[serde(default)]
    pub joint_loads: Vec<WbJointLoad>,
    #[serde(default)]
    pub port_loads: Vec<WbPortLoad>,
    #[serde(default)]
    pub member_loads: Vec<WbMemberLoad>,
}

#[derive(Debug, Deserialize)]
pub struct WbJointLoad {
    pub joint_id: RawId,
    pub wrench: [f64; 6],
}

#[derive(Debug, Deserialize)]
pub struct WbPortLoad {
    pub port_id: RawId,
    pub wrench: [f64; 6],
}

#[derive(Debug, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum WbMemberLoad {
    PointForce {
        member_id: RawId,
        #[serde(default)]
        local: bool,
        force_kn: [f64; 3],
        x_m: f64,
    },
    PointCouple {
        member_id: RawId,
        #[serde(default)]
        local: bool,
        couple_knm: [f64; 3],
        x_m: f64,
    },
    Trapezoidal {
        member_id: RawId,
        #[serde(default)]
        local: bool,
        w_start_kn_m: [f64; 3],
        w_end_kn_m: [f64; 3],
        x_start_m: f64,
        x_end_m: f64,
    },
}

#[derive(Debug, Deserialize)]
pub struct WbLoadComb {
    pub id: String,
    #[serde(default = "default_group")]
    pub group: String,
    pub factors: Vec<(String, f64)>,
}

fn default_group() -> String {
    "ULS".into()
}

struct IdInterner {
    by_label: HashMap<String, u32>,
    reserved: HashSet<u32>,
    next_synth: u32,
}

impl IdInterner {
    fn new<'a>(ids: impl IntoIterator<Item = &'a RawId>) -> Self {
        Self {
            by_label: HashMap::new(),
            reserved: ids
                .into_iter()
                .filter_map(RawId::canonical_numeric_id)
                .collect(),
            next_synth: 1_000_000,
        }
    }
    fn intern(&mut self, raw: &RawId) -> Result<u32, AdapterError> {
        let label = raw.as_label();
        if self.by_label.contains_key(&label) {
            return Err(AdapterError::Schema(format!("Duplicate ID '{label}'")));
        }
        let id = if let Some(id) = raw.canonical_numeric_id() {
            id
        } else {
            while self.reserved.contains(&self.next_synth) {
                self.next_synth += 1;
            }
            let id = self.next_synth;
            self.next_synth += 1;
            id
        };
        self.by_label.insert(label, id);
        Ok(id)
    }
    fn lookup(&self, raw: &RawId) -> Result<u32, AdapterError> {
        let label = raw.as_label();
        self.by_label
            .get(&label)
            .copied()
            .ok_or_else(|| AdapterError::Schema(format!("Unknown ref '{label}'")))
    }
}

pub fn lower_workbench_v2(doc: WorkbenchV2Doc) -> Result<DecodedInput, AdapterError> {
    let norm = |s: &str| s.trim().to_ascii_lowercase().replace(['-', '_'], "");
    let formulation = match doc.formulation.as_deref().map(norm).as_deref() {
        None | Some("") | Some("eulerbernoulli") | Some("euler") => BeamFormulation::EulerBernoulli,
        Some("timoshenko") => BeamFormulation::Timoshenko,
        Some(_) => {
            return Err(AdapterError::Schema(format!(
                "Unsupported beam formulation: {:?}",
                doc.formulation
            )));
        }
    };
    let analysis_mode = match doc.analysis_mode.as_deref().map(norm).as_deref() {
        None | Some("") | Some("linearstatic") | Some("linear") => AnalysisMode::LinearStatic,
        Some("pdelta") | Some("pdeltasmallrotation") => AnalysisMode::PDeltaSmallRotation,
        Some("buckling") | Some("elasticbuckling") => AnalysisMode::ElasticBuckling,
        Some(_) => {
            return Err(AdapterError::Schema(format!(
                "Unsupported analysis_mode: {:?}",
                doc.analysis_mode
            )));
        }
    };
    let mode = match doc.mode.as_deref().map(norm).as_deref() {
        None | Some("") | Some("workbenchv2") => EngineMode::WorkbenchV2,
        Some("staadimportreview") => EngineMode::StaadImportReview,
        Some("singlesupport") => EngineMode::SingleSupport,
        Some("directir") => EngineMode::DirectIr,
        Some(_) => {
            return Err(AdapterError::Schema(format!(
                "Unsupported engine mode: {:?}",
                doc.mode
            )));
        }
    };

    let (mut j_ids, mut p_ids, mut m_ids, mut s_ids, mut seg_ids) = (
        IdInterner::new(doc.joints.iter().map(|joint| &joint.id)),
        IdInterner::new(doc.ports.iter().map(|port| &port.id)),
        IdInterner::new(doc.materials.iter().map(|material| &material.id)),
        IdInterner::new(doc.sections.iter().map(|section| &section.id)),
        IdInterner::new(doc.members.iter().flat_map(|member| {
            std::iter::once(&member.id).chain(member.physical_member_id.iter())
        })),
    );

    let mut joint_name_by_id = BTreeMap::new();
    let mut joints = Vec::with_capacity(doc.joints.len());
    for j in &doc.joints {
        let id = j_ids.intern(&j.id)?;
        let label = j.id.as_label();
        joint_name_by_id.insert(id, label.clone());
        joints.push(StructuralJoint {
            id,
            coords_m: [j.x, j.y, j.z],
            source_ref: Some(label),
        });
    }

    let mut ports = Vec::with_capacity(doc.ports.len());
    for p in &doc.ports {
        ports.push(AttachmentPort {
            id: p_ids.intern(&p.id)?,
            host_joint: j_ids.lookup(&p.host_joint)?,
            datum_coords_m: [p.x, p.y, p.z],
            independent_of_coincident_joints: true,
        });
    }

    let mut materials = Vec::with_capacity(doc.materials.len());
    for m in &doc.materials {
        let g_kpa = m.g_kpa.unwrap_or(m.e_kpa / (2.0 * (1.0 + m.nu)));
        materials.push(MaterialSpec {
            id: m_ids.intern(&m.id)?,
            name: m.name.clone(),
            e_kpa: m.e_kpa,
            nu: m.nu,
            g_kpa,
            unit_weight_kn_m3: m.unit_weight_kn_m3,
            fy_kpa: m.fy_kpa,
            fu_kpa: m.fu_kpa,
            provenance: m
                .provenance
                .clone()
                .unwrap_or_else(|| "project-supplied".into()),
        });
    }

    let mut sections = Vec::with_capacity(doc.sections.len());
    for s in &doc.sections {
        sections.push(SectionSpec {
            id: s_ids.intern(&s.id)?,
            designation: s.designation.clone(),
            catalog_provenance: s
                .catalog_provenance
                .clone()
                .unwrap_or_else(|| "published".into()),
            eligibility: if s.elastic_reference_only {
                SectionEligibility::ElasticReferenceOnly
            } else {
                SectionEligibility::FullCodeQualified
            },
            axis_swapped: s.axis_swapped,
            ax_m2: s.ax_m2,
            ay_m2: s.ay_m2,
            az_m2: s.az_m2,
            ix_m4: s.ix_m4,
            iy_m4: s.iy_m4,
            iz_m4: s.iz_m4,
            depth_y_m: s.depth_y_m,
            width_z_m: s.width_z_m,
            root_radius_m: s.root_radius_m,
        });
    }

    for member in &doc.members {
        seg_ids.intern(&member.id)?;
    }

    let mut segment_name_by_id = BTreeMap::new();
    let mut segments = Vec::with_capacity(doc.members.len());
    for mem in &doc.members {
        let id = seg_ids.lookup(&mem.id)?;
        let phys_id = if let Some(raw) = &mem.physical_member_id {
            let label = raw.as_label();
            if let Some(&physical_id) = seg_ids.by_label.get(&label) {
                physical_id
            } else {
                seg_ids.intern(raw)?
            }
        } else {
            id
        };
        segment_name_by_id.insert(id, mem.id.as_label());
        segments.push(AnalyticalSegment {
            id,
            physical_member_id: phys_id,
            span_fraction_start: 0.0,
            span_fraction_end: 1.0,
            node_i: j_ids.lookup(&mem.node_i)?,
            node_j: j_ids.lookup(&mem.node_j)?,
            material_id: m_ids.lookup(&mem.material_id)?,
            section_id: s_ids.lookup(&mem.section_id)?,
            beta_rad: mem.beta_deg.to_radians(),
            is_truss: mem.is_truss,
            releases: mem.releases,
        });
    }

    let analytical_member_id = |raw: &RawId| {
        let id = seg_ids.lookup(raw)?;
        if !segment_name_by_id.contains_key(&id) {
            return Err(AdapterError::Schema(format!(
                "Load references physical member '{}' without an analytical segment",
                raw.as_label()
            )));
        }
        Ok(id)
    };
    let mut supports = Vec::with_capacity(doc.supports.len());
    let mut support_joints = HashSet::new();
    for sup in &doc.supports {
        let joint_id = j_ids.lookup(&sup.joint_id)?;
        if !support_joints.insert(joint_id) {
            return Err(AdapterError::Schema(format!(
                "Duplicate support at joint '{}'",
                sup.joint_id.as_label()
            )));
        }
        let springs = sup
            .springs_kn_per_m
            .map(|opt| opt.map(|k| (k, SpringKind::Bilateral)));
        supports.push(SupportSpec {
            joint_id,
            fixed: sup.fixed,
            prescribed_disp: sup.prescribed_disp,
            springs,
        });
    }

    let mut primary_loads = BTreeMap::new();
    for lc in &doc.primary_loads {
        if primary_loads.contains_key(&lc.id) {
            return Err(AdapterError::Schema(format!(
                "Duplicate primary case '{}'",
                lc.id
            )));
        }
        if lc.explicit_zero
            && (lc.selfweight_factor_y.is_some_and(|factor| factor != 0.0)
                || !lc.joint_loads.is_empty()
                || !lc.port_loads.is_empty()
                || !lc.member_loads.is_empty())
        {
            return Err(AdapterError::Schema(format!(
                "Explicit zero case '{}' also declares loads",
                lc.id
            )));
        }
        let mut joint_wrenches: BTreeMap<JointId, [f64; 6]> = BTreeMap::new();
        for jl in &lc.joint_loads {
            let entry = joint_wrenches
                .entry(j_ids.lookup(&jl.joint_id)?)
                .or_insert([0.0; 6]);
            for d in 0..6 {
                entry[d] += jl.wrench[d];
            }
        }
        let mut port_wrenches: BTreeMap<PortId, [f64; 6]> = BTreeMap::new();
        for pl in &lc.port_loads {
            let entry = port_wrenches
                .entry(p_ids.lookup(&pl.port_id)?)
                .or_insert([0.0; 6]);
            for d in 0..6 {
                entry[d] += pl.wrench[d];
            }
        }
        let mut segment_actions: BTreeMap<SegmentId, Vec<SegmentAction>> = BTreeMap::new();
        for ml in &lc.member_loads {
            match ml {
                WbMemberLoad::PointForce {
                    member_id,
                    local,
                    force_kn,
                    x_m,
                } => {
                    segment_actions
                        .entry(analytical_member_id(member_id)?)
                        .or_default()
                        .push(SegmentAction::PointForce {
                            basis: if *local {
                                LoadBasis::Local
                            } else {
                                LoadBasis::Global
                            },
                            force_kn: *force_kn,
                            x_m: *x_m,
                        });
                }
                WbMemberLoad::PointCouple {
                    member_id,
                    local,
                    couple_knm,
                    x_m,
                } => {
                    segment_actions
                        .entry(analytical_member_id(member_id)?)
                        .or_default()
                        .push(SegmentAction::PointCouple {
                            basis: if *local {
                                LoadBasis::Local
                            } else {
                                LoadBasis::Global
                            },
                            couple_knm: *couple_knm,
                            x_m: *x_m,
                        });
                }
                WbMemberLoad::Trapezoidal {
                    member_id,
                    local,
                    w_start_kn_m,
                    w_end_kn_m,
                    x_start_m,
                    x_end_m,
                } => {
                    segment_actions
                        .entry(analytical_member_id(member_id)?)
                        .or_default()
                        .push(SegmentAction::TrapezoidalForce {
                            basis: if *local {
                                LoadBasis::Local
                            } else {
                                LoadBasis::Global
                            },
                            w_start_kn_m: *w_start_kn_m,
                            w_end_kn_m: *w_end_kn_m,
                            x_start_m: *x_start_m,
                            x_end_m: *x_end_m,
                        });
                }
            }
        }
        primary_loads.insert(
            lc.id.clone(),
            PrimaryLoadCase {
                id: lc.id.clone(),
                state: if lc.explicit_zero {
                    CaseState::ExplicitZero
                } else {
                    CaseState::Active
                },
                selfweight_factor_y: lc.selfweight_factor_y,
                joint_wrenches,
                port_wrenches,
                segment_actions,
            },
        );
    }

    let mut load_combinations = BTreeMap::new();
    for comb in &doc.load_combinations {
        insert_combination(
            &mut load_combinations,
            &primary_loads,
            LoadCombination {
                id: comb.id.clone(),
                group: comb.group.clone(),
                factors: comb.factors.clone(),
            },
        )?;
    }

    let mut inherited_holds = Vec::new();
    if doc.source_binding_stale {
        inherited_holds.push(Diagnostic {
            severity: Severity::Hold,
            code: DiagnosticCode::IncompleteCoverageHold {
                scope: "workbench_v2".into(),
                reason: "Source reaction/model binding is stale".into(),
            },
        });
    }

    Ok(DecodedInput {
        model: StructuralModel {
            formulation,
            analysis_mode,
            gravity_m_s2: doc.gravity_m_s2,
            joints,
            ports,
            materials,
            sections,
            physical_members: Vec::new(),
            segments,
            supports,
            primary_loads,
            load_combinations,
        },
        context: CompatibilityContext {
            mode,
            schema_version: doc.schema,
            source_binding_hash: doc.source_binding_hash,
            joint_name_by_id,
            segment_name_by_id,
            inherited_holds,
            design_meta: None,
            workbench_p_delta_max_iter: None,
        },
    })
}

#[cfg(test)]
mod tests {
    use crate::decode_payload;
    use serde_json::json;

    fn example() -> serde_json::Value {
        json!({
            "schema": "workbench-v2",
            "joints": [
                { "id": "left", "x": 0.0, "y": 0.0, "z": 0.0 },
                { "id": 1000000, "x": 1.0, "y": 0.0, "z": 0.0 }
            ],
            "materials": [],
            "sections": [],
            "members": [],
            "primary_loads": [{ "id": "dead" }],
            "load_combinations": [{ "id": "ultimate", "factors": [["dead", 1.35]] }]
        })
    }

    #[test]
    fn synthetic_ids_skip_declared_numeric_ids() {
        let decoded = decode_payload(example().to_string().as_bytes()).unwrap();
        assert_eq!(decoded.model.joints[1].id, 1_000_000);
        assert_ne!(decoded.model.joints[0].id, decoded.model.joints[1].id);
    }

    #[test]
    fn duplicate_or_undefined_cases_are_rejected() {
        let mut duplicate = example();
        duplicate["primary_loads"] = json!([{ "id": "dead" }, { "id": "dead" }]);
        let error = decode_payload(duplicate.to_string().as_bytes()).unwrap_err();
        assert!(error.to_string().contains("Duplicate primary case 'dead'"));

        let mut undefined = example();
        undefined["load_combinations"][0]["factors"][0][0] = json!("missing");
        let error = decode_payload(undefined.to_string().as_bytes()).unwrap_err();
        assert!(error
            .to_string()
            .contains("undefined primary case 'missing'"));
    }
}
