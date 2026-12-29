use blake3::Hasher;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap};

pub type JointId = u32;
pub type PortId = u32;
pub type PhysicalMemberId = u32;
pub type SegmentId = u32;
pub type SectionId = u32;
pub type MaterialId = u32;
pub type CaseId = String;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum BeamFormulation {
    EulerBernoulli,
    Timoshenko,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum AnalysisMode {
    LinearStatic,
    PDeltaSmallRotation,
    ElasticBuckling,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum SectionEligibility {
    FullCodeQualified,
    ElasticReferenceOnly,
    CustomUnverified,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StructuralJoint {
    pub id: JointId,
    pub coords_m: [f64; 3],
    pub source_ref: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AttachmentPort {
    pub id: PortId,
    pub host_joint: JointId,
    pub datum_coords_m: [f64; 3],
    pub independent_of_coincident_joints: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MaterialSpec {
    pub id: MaterialId,
    pub name: String,
    pub e_kpa: f64,
    pub nu: f64,
    pub g_kpa: f64,
    pub unit_weight_kn_m3: f64,
    pub fy_kpa: Option<f64>,
    pub fu_kpa: Option<f64>,
    pub provenance: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SectionSpec {
    pub id: SectionId,
    pub designation: String,
    pub catalog_provenance: String,
    pub eligibility: SectionEligibility,
    pub axis_swapped: bool,
    pub ax_m2: f64,
    pub ay_m2: Option<f64>,
    pub az_m2: Option<f64>,
    pub ix_m4: f64,
    pub iy_m4: f64,
    pub iz_m4: f64,
    pub depth_y_m: f64,
    pub width_z_m: f64,
    pub root_radius_m: Option<f64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PhysicalMember {
    pub id: PhysicalMemberId,
    pub role: String,
    pub start_joint: JointId,
    pub end_joint: JointId,
    pub physical_span_m: f64,
    pub segment_ids: Vec<SegmentId>,
    pub ly_m: Option<f64>,
    pub lz_m: Option<f64>,
    pub lltb_m: Option<f64>,
    pub dj1_joint: Option<JointId>,
    pub dj2_joint: Option<JointId>,
    pub deflection_limit_ratio: Option<f64>,
    pub is_cantilever: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AnalyticalSegment {
    pub id: SegmentId,
    pub physical_member_id: PhysicalMemberId,
    pub span_fraction_start: f64,
    pub span_fraction_end: f64,
    pub node_i: JointId,
    pub node_j: JointId,
    pub material_id: MaterialId,
    pub section_id: SectionId,
    pub beta_rad: f64,
    pub is_truss: bool,
    pub releases: [bool; 12],
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub enum SpringKind {
    Bilateral,
    CompressionOnly { compression_sign: f64 },
    TensionOnly { tension_sign: f64 },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SupportSpec {
    pub joint_id: JointId,
    pub fixed: [bool; 6],
    pub prescribed_disp: [Option<f64>; 6],
    pub springs: [Option<(f64, SpringKind)>; 6],
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum LoadBasis {
    Global,
    Local,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum SegmentAction {
    PointForce {
        basis: LoadBasis,
        force_kn: [f64; 3],
        x_m: f64,
    },
    PointCouple {
        basis: LoadBasis,
        couple_knm: [f64; 3],
        x_m: f64,
    },
    TrapezoidalForce {
        basis: LoadBasis,
        w_start_kn_m: [f64; 3],
        w_end_kn_m: [f64; 3],
        x_start_m: f64,
        x_end_m: f64,
    },
    UniformTorque {
        t_knm_m: f64,
        x_start_m: f64,
        x_end_m: f64,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum CaseState {
    Active,
    ExplicitZero,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PrimaryLoadCase {
    pub id: CaseId,
    pub state: CaseState,
    pub selfweight_factor_y: Option<f64>,
    pub joint_wrenches: BTreeMap<JointId, [f64; 6]>,
    pub port_wrenches: BTreeMap<PortId, [f64; 6]>,
    pub segment_actions: BTreeMap<SegmentId, Vec<SegmentAction>>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LoadCombination {
    pub id: CaseId,
    pub group: String,
    pub factors: Vec<(CaseId, f64)>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StructuralModel {
    pub formulation: BeamFormulation,
    pub analysis_mode: AnalysisMode,
    pub gravity_m_s2: f64,
    pub joints: Vec<StructuralJoint>,
    pub ports: Vec<AttachmentPort>,
    pub materials: Vec<MaterialSpec>,
    pub sections: Vec<SectionSpec>,
    pub physical_members: Vec<PhysicalMember>,
    pub segments: Vec<AnalyticalSegment>,
    pub supports: Vec<SupportSpec>,
    pub primary_loads: BTreeMap<CaseId, PrimaryLoadCase>,
    pub load_combinations: BTreeMap<CaseId, LoadCombination>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Severity {
    Info,
    Warning,
    Hold,
    Error,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub enum DiagnosticCode {
    InvalidGeometry {
        entity: String,
        detail: String,
    },
    MissingShearAreaForTimoshenko {
        section_id: SectionId,
    },
    UnsupportedFeatureCombination {
        feature_a: String,
        feature_b: String,
    },
    DisconnectedGaugeSuppressed {
        joint_id: JointId,
        dof: u8,
    },
    LoadedDisconnectedGaugeRejected {
        joint_id: JointId,
        dof: u8,
        case_id: CaseId,
    },
    UnrestrainedMechanism {
        joint_id: JointId,
        dof: u8,
    },
    NegativeTangentPivot {
        joint_id: JointId,
        dof: u8,
        pivot: f64,
    },
    NonFiniteValue {
        stage: String,
        detail: String,
    },
    AwaitingInput {
        field: String,
    },
    IncompleteCoverageHold {
        scope: String,
        reason: String,
    },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Diagnostic {
    pub severity: Severity,
    pub code: DiagnosticCode,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct TopologyKey(pub [u8; 32]);

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct StiffnessKey(pub [u8; 32]);

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct LoadKey(pub [u8; 32]);

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct AnalysisKey(pub [u8; 32]);

#[inline]
pub fn hash_f64(h: &mut Hasher, v: f64) -> Result<(), &'static str> {
    if !v.is_finite() {
        return Err("non-finite float");
    }
    let norm = if v == 0.0 { 0.0_f64 } else { v };
    h.update(&norm.to_le_bytes());
    Ok(())
}

pub fn validate_and_hash_keys(
    model: &StructuralModel,
) -> (Option<(TopologyKey, StiffnessKey)>, Vec<Diagnostic>) {
    let mut diags = Vec::new();
    let mut joint_map: HashMap<JointId, &StructuralJoint> = HashMap::new();
    let mut mat_map: HashMap<MaterialId, &MaterialSpec> = HashMap::new();
    let mut sec_map: HashMap<SectionId, &SectionSpec> = HashMap::new();

    if model.formulation == BeamFormulation::Timoshenko
        && model.analysis_mode == AnalysisMode::PDeltaSmallRotation
    {
        diags.push(Diagnostic {
            severity: Severity::Error,
            code: DiagnosticCode::UnsupportedFeatureCombination {
                feature_a: "Timoshenko".into(),
                feature_b: "PDeltaSmallRotation".into(),
            },
        });
    }

    for j in &model.joints {
        if j.coords_m.iter().any(|c| !c.is_finite()) {
            diags.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::NonFiniteValue {
                    stage: "validate_joints".into(),
                    detail: format!("Joint {} has non-finite coordinates", j.id),
                },
            });
        }
        if joint_map.insert(j.id, j).is_some() {
            diags.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::InvalidGeometry {
                    entity: format!("Joint {}", j.id),
                    detail: "Duplicate joint ID".into(),
                },
            });
        }
    }

    for m in &model.materials {
        if !m.e_kpa.is_finite() || m.e_kpa <= 0.0 || !m.g_kpa.is_finite() || m.g_kpa <= 0.0 {
            diags.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::InvalidGeometry {
                    entity: format!("Material {}", m.id),
                    detail: "E and G must be finite and strictly positive".into(),
                },
            });
        }
        mat_map.insert(m.id, m);
    }

    for s in &model.sections {
        if model.formulation == BeamFormulation::Timoshenko
            && (s.ay_m2.is_none_or(|v| !v.is_finite() || v <= 0.0)
                || s.az_m2.is_none_or(|v| !v.is_finite() || v <= 0.0))
        {
            diags.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::MissingShearAreaForTimoshenko { section_id: s.id },
            });
        }
        sec_map.insert(s.id, s);
    }

    for seg in &model.segments {
        match (joint_map.get(&seg.node_i), joint_map.get(&seg.node_j)) {
            (Some(ni), Some(nj)) => {
                let len = ((nj.coords_m[0] - ni.coords_m[0]).powi(2)
                    + (nj.coords_m[1] - ni.coords_m[1]).powi(2)
                    + (nj.coords_m[2] - ni.coords_m[2]).powi(2))
                .sqrt();
                if !len.is_finite() || len <= 1e-9 {
                    diags.push(Diagnostic {
                        severity: Severity::Error,
                        code: DiagnosticCode::InvalidGeometry {
                            entity: format!("Segment {}", seg.id),
                            detail: "Zero-length or non-finite segment".into(),
                        },
                    });
                }
            }
            _ => diags.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::InvalidGeometry {
                    entity: format!("Segment {}", seg.id),
                    detail: format!("Missing end joint {} or {}", seg.node_i, seg.node_j),
                },
            }),
        }
        if !mat_map.contains_key(&seg.material_id) || !sec_map.contains_key(&seg.section_id) {
            diags.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::InvalidGeometry {
                    entity: format!("Segment {}", seg.id),
                    detail: "Missing material_id or section_id reference".into(),
                },
            });
        }
    }

    if model.formulation == BeamFormulation::Timoshenko {
        for sup in &model.supports {
            for sp in sup.springs.iter().flatten() {
                if !matches!(sp.1, SpringKind::Bilateral) {
                    diags.push(Diagnostic {
                        severity: Severity::Error,
                        code: DiagnosticCode::UnsupportedFeatureCombination {
                            feature_a: "Timoshenko".into(),
                            feature_b: "DirectionalSpring".into(),
                        },
                    });
                }
            }
        }
    }

    if diags.iter().any(|d| d.severity == Severity::Error) {
        return (None, diags);
    }

    let mut ht = Hasher::new();
    for j in &model.joints {
        ht.update(&j.id.to_le_bytes());
    }
    for seg in &model.segments {
        ht.update(&seg.id.to_le_bytes());
        ht.update(&seg.node_i.to_le_bytes());
        ht.update(&seg.node_j.to_le_bytes());
        ht.update(&[seg.is_truss as u8]);
        let rel_bits: u16 = seg
            .releases
            .iter()
            .enumerate()
            .fold(0u16, |acc, (i, &r)| acc | ((r as u16) << i));
        ht.update(&rel_bits.to_le_bytes());
    }
    for sup in &model.supports {
        ht.update(&sup.joint_id.to_le_bytes());
        for d in 0..6 {
            let restrained = sup.fixed[d] || sup.prescribed_disp[d].is_some();
            ht.update(&[restrained as u8, sup.springs[d].is_some() as u8]);
        }
    }
    let topo_key = TopologyKey(*ht.finalize().as_bytes());

    let mut hs = Hasher::new();
    hs.update(&topo_key.0);
    hs.update(&[model.formulation as u8]);
    for j in &model.joints {
        for &c in &j.coords_m {
            let _ = hash_f64(&mut hs, c);
        }
    }
    for seg in &model.segments {
        let m = mat_map[&seg.material_id];
        let s = sec_map[&seg.section_id];
        let _ = hash_f64(&mut hs, seg.beta_rad);
        let _ = hash_f64(&mut hs, m.e_kpa);
        let _ = hash_f64(&mut hs, m.g_kpa);
        hs.update(&[s.axis_swapped as u8]);
        let _ = hash_f64(&mut hs, s.ax_m2);
        let _ = hash_f64(&mut hs, s.ay_m2.unwrap_or(0.0));
        let _ = hash_f64(&mut hs, s.az_m2.unwrap_or(0.0));
        let _ = hash_f64(&mut hs, s.ix_m4);
        let _ = hash_f64(&mut hs, s.iy_m4);
        let _ = hash_f64(&mut hs, s.iz_m4);
    }
    for sup in &model.supports {
        for sp in &sup.springs {
            let _ = hash_f64(&mut hs, sp.as_ref().map_or(0.0, |&(k, _)| k));
        }
    }
    let stiff_key = StiffnessKey(*hs.finalize().as_bytes());

    (Some((topo_key, stiff_key)), diags)
}

#[inline]
pub fn transport_wrench_once(
    port_coords_m: [f64; 3],
    host_coords_m: [f64; 3],
    wrench: [f64; 6],
) -> [f64; 6] {
    let r = [
        port_coords_m[0] - host_coords_m[0],
        port_coords_m[1] - host_coords_m[1],
        port_coords_m[2] - host_coords_m[2],
    ];
    let f = [wrench[0], wrench[1], wrench[2]];
    let rxf = [
        r[1] * f[2] - r[2] * f[1],
        r[2] * f[0] - r[0] * f[2],
        r[0] * f[1] - r[1] * f[0],
    ];
    [
        wrench[0],
        wrench[1],
        wrench[2],
        wrench[3] + rxf[0],
        wrench[4] + rxf[1],
        wrench[5] + rxf[2],
    ]
}
