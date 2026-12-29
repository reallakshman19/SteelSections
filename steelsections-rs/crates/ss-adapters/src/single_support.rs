use crate::{insert_combination, AdapterError, CompatibilityContext, DecodedInput, EngineMode};
use serde::{Deserialize, Serialize};
use ss_ir::*;
use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TemplateKind {
    TPost,
    Cantilever,
    Goalpost,
    InvertedGoalpost,
    LType,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum BaseRestraint {
    Fixed,
    Pinned,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum HydrotestRule {
    TotalVertical,
    IncrementalDelta,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SingleSupportCode {
    Bs5950Bs8110,
    Eurocode,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PipeLoadItem {
    pub pipe_tag: String,
    pub station_ratio: f64,
    #[serde(default)]
    pub eccentricity_m: [f64; 3],
    pub fy_operating_kn: f64,
    #[serde(default)]
    pub fy_empty_kn: Option<f64>,
    #[serde(default)]
    pub fy_hydrotest_kn: Option<f64>,
    #[serde(default)]
    pub fx_friction_kn: f64,
    #[serde(default)]
    pub fz_friction_kn: f64,
    #[serde(default)]
    pub lateral_kn: [f64; 3],
    #[serde(default)]
    pub seismic_kn: [f64; 3],
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SingleSupportDoc {
    #[serde(default = "default_ss_schema", alias = "schema_version")]
    pub schema: String,
    pub template: TemplateKind,
    pub height_m: f64,
    pub span_m: f64,
    #[serde(default)]
    pub post_offset_m: f64,
    #[serde(default)]
    pub has_knee_brace: bool,
    #[serde(default)]
    pub brace_col_drop_m: f64,
    #[serde(default)]
    pub brace_beam_offset_m: f64,
    #[serde(default = "default_restraint")]
    pub base_restraint: BaseRestraint,
    #[serde(default)]
    pub column_beta_deg: f64,
    #[serde(default)]
    pub beam_beta_deg: f64,
    #[serde(default)]
    pub brace_beta_deg: f64,
    pub material: MaterialSpec,
    pub column_section: SectionSpec,
    pub beam_section: SectionSpec,
    #[serde(default)]
    pub brace_section: Option<SectionSpec>,
    #[serde(default = "default_formulation")]
    pub formulation: BeamFormulation,
    #[serde(default = "default_gravity")]
    pub gravity_m_s2: f64,
    #[serde(default = "default_true")]
    pub include_self_weight: bool,
    #[serde(default = "default_hydro_rule")]
    pub hydrotest_rule: HydrotestRule,
    pub pipes: Vec<PipeLoadItem>,
    #[serde(default)]
    pub combinations: Vec<LoadCombination>,
    #[serde(default)]
    pub enable_p_delta: bool,
    #[serde(default = "default_code")]
    pub design_code: SingleSupportCode,
}

fn default_ss_schema() -> String {
    "single-support-v1".into()
}
fn default_restraint() -> BaseRestraint {
    BaseRestraint::Fixed
}
fn default_formulation() -> BeamFormulation {
    BeamFormulation::EulerBernoulli
}
fn default_gravity() -> f64 {
    9.80665
}
fn default_true() -> bool {
    true
}
fn default_hydro_rule() -> HydrotestRule {
    HydrotestRule::TotalVertical
}
fn default_code() -> SingleSupportCode {
    SingleSupportCode::Bs5950Bs8110
}

struct BeamSegmentSpan {
    seg_id: SegmentId,
    x_start: f64,
    x_end: f64,
}

pub fn lower_single_support(doc: SingleSupportDoc) -> Result<DecodedInput, AdapterError> {
    if doc.height_m <= 0.0 || doc.span_m <= 0.0 {
        return Err(AdapterError::Schema(
            "height_m and span_m must be strictly positive".into(),
        ));
    }
    for pipe in &doc.pipes {
        if !(0.0..=1.0).contains(&pipe.station_ratio) {
            return Err(AdapterError::Schema(format!(
                "Pipe '{}' must have a station_ratio between 0 and 1",
                pipe.pipe_tag
            )));
        }
    }
    let (mut joints, mut segments, mut physical_members, mut supports) =
        (Vec::new(), Vec::new(), Vec::new(), Vec::new());
    let (mut joint_name_by_id, mut segment_name_by_id) = (BTreeMap::new(), BTreeMap::new());
    let mut beam_spans: Vec<BeamSegmentSpan> = Vec::new();

    let mut add_joint = |id: u32, name: &str, coords: [f64; 3]| {
        joint_name_by_id.insert(id, name.to_string());
        joints.push(StructuralJoint {
            id,
            coords_m: coords,
            source_ref: Some(name.to_string()),
        });
    };
    let mut add_seg = |id: u32,
                       phys_id: u32,
                       name: &str,
                       ni: u32,
                       nj: u32,
                       sec_id: u32,
                       beta_deg: f64,
                       f0: f64,
                       f1: f64| {
        segment_name_by_id.insert(id, name.to_string());
        segments.push(AnalyticalSegment {
            id,
            physical_member_id: phys_id,
            span_fraction_start: f0,
            span_fraction_end: f1,
            node_i: ni,
            node_j: nj,
            material_id: 1,
            section_id: sec_id,
            beta_rad: beta_deg.to_radians(),
            is_truss: false,
            releases: [false; 12],
        });
    };

    let fixed_mask = match doc.base_restraint {
        BaseRestraint::Fixed => [true; 6],
        BaseRestraint::Pinned => [true, true, true, false, true, false],
    };

    let mut mat = doc.material.clone();
    mat.id = 1;
    let mut col_sec = doc.column_section.clone();
    col_sec.id = 1;
    let mut beam_sec = doc.beam_section.clone();
    beam_sec.id = 2;
    let mut sections = vec![col_sec, beam_sec];
    let brace_sec_id = if let Some(mut bs) = doc.brace_section.clone() {
        bs.id = 3;
        sections.push(bs);
        3
    } else {
        2
    };

    match doc.template {
        TemplateKind::TPost => {
            let x_post =
                (0.5 * doc.span_m + doc.post_offset_m).clamp(0.05 * doc.span_m, 0.95 * doc.span_m);
            let h = doc.height_m;
            add_joint(1, "BASE_1", [x_post, 0.0, 0.0]);
            add_joint(2, "POST_TOP", [x_post, h, 0.0]);
            add_joint(3, "ARM_LEFT", [0.0, h, 0.0]);
            add_joint(4, "ARM_RIGHT", [doc.span_m, h, 0.0]);
            supports.push(SupportSpec {
                joint_id: 1,
                fixed: fixed_mask,
                prescribed_disp: [None; 6],
                springs: [None; 6],
            });

            if doc.has_knee_brace && doc.brace_col_drop_m > 0.0 && doc.brace_beam_offset_m > 0.0 {
                let yb = (h - doc.brace_col_drop_m).max(0.05 * h);
                let xl = (x_post - doc.brace_beam_offset_m).max(0.01);
                let xr = (x_post + doc.brace_beam_offset_m).min(doc.span_m - 0.01);
                add_joint(5, "COL_BRACE", [x_post, yb, 0.0]);
                add_joint(6, "BEAM_BRACE_L", [xl, h, 0.0]);
                add_joint(7, "BEAM_BRACE_R", [xr, h, 0.0]);
                add_seg(1, 1, "COL_LOWER", 1, 5, 1, doc.column_beta_deg, 0.0, yb / h);
                add_seg(2, 1, "COL_UPPER", 5, 2, 1, doc.column_beta_deg, yb / h, 1.0);
                add_seg(
                    3,
                    2,
                    "ARM_L_OUT",
                    3,
                    6,
                    2,
                    doc.beam_beta_deg,
                    0.0,
                    xl / doc.span_m,
                );
                add_seg(
                    4,
                    2,
                    "ARM_L_IN",
                    6,
                    2,
                    2,
                    doc.beam_beta_deg,
                    xl / doc.span_m,
                    x_post / doc.span_m,
                );
                add_seg(
                    5,
                    2,
                    "ARM_R_IN",
                    2,
                    7,
                    2,
                    doc.beam_beta_deg,
                    x_post / doc.span_m,
                    xr / doc.span_m,
                );
                add_seg(
                    6,
                    2,
                    "ARM_R_OUT",
                    7,
                    4,
                    2,
                    doc.beam_beta_deg,
                    xr / doc.span_m,
                    1.0,
                );
                add_seg(
                    7,
                    3,
                    "BRACE_L",
                    5,
                    6,
                    brace_sec_id,
                    doc.brace_beta_deg,
                    0.0,
                    1.0,
                );
                add_seg(
                    8,
                    4,
                    "BRACE_R",
                    5,
                    7,
                    brace_sec_id,
                    doc.brace_beta_deg,
                    0.0,
                    1.0,
                );
                beam_spans.extend([
                    BeamSegmentSpan {
                        seg_id: 3,
                        x_start: 0.0,
                        x_end: xl,
                    },
                    BeamSegmentSpan {
                        seg_id: 4,
                        x_start: xl,
                        x_end: x_post,
                    },
                    BeamSegmentSpan {
                        seg_id: 5,
                        x_start: x_post,
                        x_end: xr,
                    },
                    BeamSegmentSpan {
                        seg_id: 6,
                        x_start: xr,
                        x_end: doc.span_m,
                    },
                ]);
            } else {
                add_seg(1, 1, "COLUMN", 1, 2, 1, doc.column_beta_deg, 0.0, 1.0);
                add_seg(
                    2,
                    2,
                    "ARM_LEFT",
                    3,
                    2,
                    2,
                    doc.beam_beta_deg,
                    0.0,
                    x_post / doc.span_m,
                );
                add_seg(
                    3,
                    2,
                    "ARM_RIGHT",
                    2,
                    4,
                    2,
                    doc.beam_beta_deg,
                    x_post / doc.span_m,
                    1.0,
                );
                beam_spans.extend([
                    BeamSegmentSpan {
                        seg_id: 2,
                        x_start: 0.0,
                        x_end: x_post,
                    },
                    BeamSegmentSpan {
                        seg_id: 3,
                        x_start: x_post,
                        x_end: doc.span_m,
                    },
                ]);
            }
            physical_members.push(PhysicalMember {
                id: 1,
                role: "column".into(),
                start_joint: 1,
                end_joint: 2,
                physical_span_m: h,
                segment_ids: if doc.has_knee_brace {
                    vec![1, 2]
                } else {
                    vec![1]
                },
                ly_m: Some(h),
                lz_m: Some(h),
                lltb_m: Some(h),
                dj1_joint: Some(1),
                dj2_joint: Some(2),
                deflection_limit_ratio: Some(200.0),
                is_cantilever: true,
            });
            physical_members.push(PhysicalMember {
                id: 2,
                role: "crossbeam".into(),
                start_joint: 3,
                end_joint: 4,
                physical_span_m: doc.span_m,
                segment_ids: beam_spans.iter().map(|b| b.seg_id).collect(),
                ly_m: Some(doc.span_m),
                lz_m: Some(doc.span_m),
                lltb_m: Some(x_post.max(doc.span_m - x_post)),
                dj1_joint: Some(3),
                dj2_joint: Some(4),
                deflection_limit_ratio: Some(360.0),
                is_cantilever: true,
            });
        }
        TemplateKind::Cantilever => {
            add_joint(1, "BASE_WALL", [0.0, doc.height_m, 0.0]);
            add_joint(2, "TIP", [doc.span_m, doc.height_m, 0.0]);
            supports.push(SupportSpec {
                joint_id: 1,
                fixed: [true; 6],
                prescribed_disp: [None; 6],
                springs: [None; 6],
            });
            if doc.has_knee_brace && doc.brace_col_drop_m > 0.0 && doc.brace_beam_offset_m > 0.0 {
                let xb = doc
                    .brace_beam_offset_m
                    .clamp(0.05 * doc.span_m, 0.95 * doc.span_m);
                add_joint(
                    3,
                    "BRACE_WALL",
                    [0.0, doc.height_m - doc.brace_col_drop_m, 0.0],
                );
                add_joint(4, "BEAM_BRACE", [xb, doc.height_m, 0.0]);
                supports.push(SupportSpec {
                    joint_id: 3,
                    fixed: fixed_mask,
                    prescribed_disp: [None; 6],
                    springs: [None; 6],
                });
                add_seg(
                    1,
                    2,
                    "ARM_IN",
                    1,
                    4,
                    2,
                    doc.beam_beta_deg,
                    0.0,
                    xb / doc.span_m,
                );
                add_seg(
                    2,
                    2,
                    "ARM_OUT",
                    4,
                    2,
                    2,
                    doc.beam_beta_deg,
                    xb / doc.span_m,
                    1.0,
                );
                add_seg(
                    3,
                    3,
                    "BRACE",
                    3,
                    4,
                    brace_sec_id,
                    doc.brace_beta_deg,
                    0.0,
                    1.0,
                );
                beam_spans.extend([
                    BeamSegmentSpan {
                        seg_id: 1,
                        x_start: 0.0,
                        x_end: xb,
                    },
                    BeamSegmentSpan {
                        seg_id: 2,
                        x_start: xb,
                        x_end: doc.span_m,
                    },
                ]);
            } else {
                add_seg(1, 2, "ARM", 1, 2, 2, doc.beam_beta_deg, 0.0, 1.0);
                beam_spans.push(BeamSegmentSpan {
                    seg_id: 1,
                    x_start: 0.0,
                    x_end: doc.span_m,
                });
            }
            physical_members.push(PhysicalMember {
                id: 2,
                role: "cantilever".into(),
                start_joint: 1,
                end_joint: 2,
                physical_span_m: doc.span_m,
                segment_ids: beam_spans.iter().map(|b| b.seg_id).collect(),
                ly_m: Some(doc.span_m),
                lz_m: Some(doc.span_m),
                lltb_m: Some(doc.span_m),
                dj1_joint: Some(1),
                dj2_joint: Some(2),
                deflection_limit_ratio: Some(360.0),
                is_cantilever: true,
            });
        }
        TemplateKind::LType => {
            let h = doc.height_m;
            add_joint(1, "BASE_1", [0.0, 0.0, 0.0]);
            add_joint(2, "KNEE", [0.0, h, 0.0]);
            add_joint(3, "ARM_TIP", [doc.span_m, h, 0.0]);
            supports.push(SupportSpec {
                joint_id: 1,
                fixed: fixed_mask,
                prescribed_disp: [None; 6],
                springs: [None; 6],
            });
            if doc.has_knee_brace && doc.brace_col_drop_m > 0.0 && doc.brace_beam_offset_m > 0.0 {
                let yb = (h - doc.brace_col_drop_m).max(0.05 * h);
                let xb = doc
                    .brace_beam_offset_m
                    .clamp(0.05 * doc.span_m, 0.95 * doc.span_m);
                add_joint(4, "COL_BRACE", [0.0, yb, 0.0]);
                add_joint(5, "BEAM_BRACE", [xb, h, 0.0]);
                add_seg(1, 1, "COL_LOWER", 1, 4, 1, doc.column_beta_deg, 0.0, yb / h);
                add_seg(2, 1, "COL_UPPER", 4, 2, 1, doc.column_beta_deg, yb / h, 1.0);
                add_seg(
                    3,
                    2,
                    "ARM_IN",
                    2,
                    5,
                    2,
                    doc.beam_beta_deg,
                    0.0,
                    xb / doc.span_m,
                );
                add_seg(
                    4,
                    2,
                    "ARM_OUT",
                    5,
                    3,
                    2,
                    doc.beam_beta_deg,
                    xb / doc.span_m,
                    1.0,
                );
                add_seg(
                    5,
                    3,
                    "BRACE",
                    4,
                    5,
                    brace_sec_id,
                    doc.brace_beta_deg,
                    0.0,
                    1.0,
                );
                beam_spans.extend([
                    BeamSegmentSpan {
                        seg_id: 3,
                        x_start: 0.0,
                        x_end: xb,
                    },
                    BeamSegmentSpan {
                        seg_id: 4,
                        x_start: xb,
                        x_end: doc.span_m,
                    },
                ]);
            } else {
                add_seg(1, 1, "COLUMN", 1, 2, 1, doc.column_beta_deg, 0.0, 1.0);
                add_seg(2, 2, "ARM", 2, 3, 2, doc.beam_beta_deg, 0.0, 1.0);
                beam_spans.push(BeamSegmentSpan {
                    seg_id: 2,
                    x_start: 0.0,
                    x_end: doc.span_m,
                });
            }
            physical_members.push(PhysicalMember {
                id: 1,
                role: "column".into(),
                start_joint: 1,
                end_joint: 2,
                physical_span_m: h,
                segment_ids: if doc.has_knee_brace {
                    vec![1, 2]
                } else {
                    vec![1]
                },
                ly_m: Some(h),
                lz_m: Some(h),
                lltb_m: Some(h),
                dj1_joint: Some(1),
                dj2_joint: Some(2),
                deflection_limit_ratio: Some(200.0),
                is_cantilever: true,
            });
            physical_members.push(PhysicalMember {
                id: 2,
                role: "cantilever".into(),
                start_joint: 2,
                end_joint: 3,
                physical_span_m: doc.span_m,
                segment_ids: beam_spans.iter().map(|b| b.seg_id).collect(),
                ly_m: Some(doc.span_m),
                lz_m: Some(doc.span_m),
                lltb_m: Some(doc.span_m),
                dj1_joint: Some(2),
                dj2_joint: Some(3),
                deflection_limit_ratio: Some(360.0),
                is_cantilever: true,
            });
        }
        TemplateKind::Goalpost | TemplateKind::InvertedGoalpost => {
            let inv = doc.template == TemplateKind::InvertedGoalpost;
            let (y_sup, y_beam, pfx) = if inv {
                (doc.height_m, 0.0, "OVERHEAD")
            } else {
                (0.0, doc.height_m, "BASE")
            };
            add_joint(1, &format!("{pfx}_L"), [0.0, y_sup, 0.0]);
            add_joint(2, &format!("{pfx}_R"), [doc.span_m, y_sup, 0.0]);
            add_joint(3, "BEAM_L", [0.0, y_beam, 0.0]);
            add_joint(4, "BEAM_R", [doc.span_m, y_beam, 0.0]);
            supports.push(SupportSpec {
                joint_id: 1,
                fixed: fixed_mask,
                prescribed_disp: [None; 6],
                springs: [None; 6],
            });
            supports.push(SupportSpec {
                joint_id: 2,
                fixed: fixed_mask,
                prescribed_disp: [None; 6],
                springs: [None; 6],
            });
            if doc.has_knee_brace && doc.brace_col_drop_m > 0.0 && doc.brace_beam_offset_m > 0.0 {
                let yb = if inv {
                    doc.brace_col_drop_m.min(0.9 * doc.height_m)
                } else {
                    (doc.height_m - doc.brace_col_drop_m).max(0.1 * doc.height_m)
                };
                let xb = doc
                    .brace_beam_offset_m
                    .clamp(0.05 * doc.span_m, 0.45 * doc.span_m);
                let xr = doc.span_m - xb;
                add_joint(5, "COL_L_BRACE", [0.0, yb, 0.0]);
                add_joint(6, "COL_R_BRACE", [doc.span_m, yb, 0.0]);
                add_joint(7, "BEAM_BRACE_L", [xb, y_beam, 0.0]);
                add_joint(8, "BEAM_BRACE_R", [xr, y_beam, 0.0]);
                let f_col = (yb - y_sup).abs() / doc.height_m;
                add_seg(1, 1, "COL_L_1", 1, 5, 1, doc.column_beta_deg, 0.0, f_col);
                add_seg(2, 1, "COL_L_2", 5, 3, 1, doc.column_beta_deg, f_col, 1.0);
                add_seg(3, 2, "COL_R_1", 2, 6, 1, doc.column_beta_deg, 0.0, f_col);
                add_seg(4, 2, "COL_R_2", 6, 4, 1, doc.column_beta_deg, f_col, 1.0);
                add_seg(
                    5,
                    3,
                    "BEAM_L",
                    3,
                    7,
                    2,
                    doc.beam_beta_deg,
                    0.0,
                    xb / doc.span_m,
                );
                add_seg(
                    6,
                    3,
                    "BEAM_MID",
                    7,
                    8,
                    2,
                    doc.beam_beta_deg,
                    xb / doc.span_m,
                    xr / doc.span_m,
                );
                add_seg(
                    7,
                    3,
                    "BEAM_R",
                    8,
                    4,
                    2,
                    doc.beam_beta_deg,
                    xr / doc.span_m,
                    1.0,
                );
                add_seg(
                    8,
                    4,
                    "BRACE_L",
                    5,
                    7,
                    brace_sec_id,
                    doc.brace_beta_deg,
                    0.0,
                    1.0,
                );
                add_seg(
                    9,
                    5,
                    "BRACE_R",
                    6,
                    8,
                    brace_sec_id,
                    doc.brace_beta_deg,
                    0.0,
                    1.0,
                );
                beam_spans.extend([
                    BeamSegmentSpan {
                        seg_id: 5,
                        x_start: 0.0,
                        x_end: xb,
                    },
                    BeamSegmentSpan {
                        seg_id: 6,
                        x_start: xb,
                        x_end: xr,
                    },
                    BeamSegmentSpan {
                        seg_id: 7,
                        x_start: xr,
                        x_end: doc.span_m,
                    },
                ]);
            } else {
                add_seg(1, 1, "COL_L", 1, 3, 1, doc.column_beta_deg, 0.0, 1.0);
                add_seg(2, 2, "COL_R", 2, 4, 1, doc.column_beta_deg, 0.0, 1.0);
                add_seg(3, 3, "BEAM", 3, 4, 2, doc.beam_beta_deg, 0.0, 1.0);
                beam_spans.push(BeamSegmentSpan {
                    seg_id: 3,
                    x_start: 0.0,
                    x_end: doc.span_m,
                });
            }
            physical_members.push(PhysicalMember {
                id: 3,
                role: "crossbeam".into(),
                start_joint: 3,
                end_joint: 4,
                physical_span_m: doc.span_m,
                segment_ids: beam_spans.iter().map(|b| b.seg_id).collect(),
                ly_m: Some(doc.span_m),
                lz_m: Some(doc.span_m),
                lltb_m: Some(doc.span_m),
                dj1_joint: Some(3),
                dj2_joint: Some(4),
                deflection_limit_ratio: Some(360.0),
                is_cantilever: false,
            });
        }
    }

    let locate_pipe = |ratio: f64| -> (SegmentId, f64) {
        let x = ratio.clamp(0.0, 1.0) * doc.span_m;
        for b in &beam_spans {
            if x >= b.x_start - 1e-9 && x <= b.x_end + 1e-9 {
                return (b.seg_id, (x - b.x_start).clamp(0.0, b.x_end - b.x_start));
            }
        }
        let last = beam_spans.last().unwrap();
        (last.seg_id, last.x_end - last.x_start)
    };

    let push_pipe = |map: &mut BTreeMap<SegmentId, Vec<SegmentAction>>,
                     ratio: f64,
                     ecc: [f64; 3],
                     force: [f64; 3]| {
        if force.iter().all(|&v| v == 0.0) {
            return;
        }
        let (sid, x_loc) = locate_pipe(ratio);
        let entry = map.entry(sid).or_default();
        entry.push(SegmentAction::PointForce {
            basis: LoadBasis::Global,
            force_kn: force,
            x_m: x_loc,
        });
        let couple = [
            ecc[1] * force[2] - ecc[2] * force[1],
            ecc[2] * force[0] - ecc[0] * force[2],
            ecc[0] * force[1] - ecc[1] * force[0],
        ];
        if couple.iter().any(|&v| v.abs() > 1e-12) {
            entry.push(SegmentAction::PointCouple {
                basis: LoadBasis::Global,
                couple_knm: couple,
                x_m: x_loc,
            });
        }
    };

    let new_lc = |id: &str, sw: Option<f64>| PrimaryLoadCase {
        id: id.to_string(),
        state: CaseState::Active,
        selfweight_factor_y: sw,
        joint_wrenches: BTreeMap::new(),
        port_wrenches: BTreeMap::new(),
        segment_actions: BTreeMap::new(),
    };
    let dl = new_lc(
        "DL",
        if doc.include_self_weight {
            Some(-1.0)
        } else {
            None
        },
    );
    let (mut op, mut empty, mut hydro, mut fric, mut lat, mut seis) = (
        new_lc("OP", None),
        new_lc("EMPTY", None),
        new_lc("HYDRO", None),
        new_lc("FRIC", None),
        new_lc("LAT", None),
        new_lc("SEIS", None),
    );

    for p in &doc.pipes {
        push_pipe(
            &mut op.segment_actions,
            p.station_ratio,
            p.eccentricity_m,
            [0.0, p.fy_operating_kn, 0.0],
        );
        if let Some(fe) = p.fy_empty_kn {
            push_pipe(
                &mut empty.segment_actions,
                p.station_ratio,
                p.eccentricity_m,
                [0.0, fe, 0.0],
            );
        }
        if let Some(fh) = p.fy_hydrotest_kn {
            let fy_h = match doc.hydrotest_rule {
                HydrotestRule::TotalVertical => fh,
                HydrotestRule::IncrementalDelta => fh - p.fy_empty_kn.unwrap_or(p.fy_operating_kn),
            };
            push_pipe(
                &mut hydro.segment_actions,
                p.station_ratio,
                p.eccentricity_m,
                [0.0, fy_h, 0.0],
            );
        }
        push_pipe(
            &mut fric.segment_actions,
            p.station_ratio,
            p.eccentricity_m,
            [p.fx_friction_kn, 0.0, p.fz_friction_kn],
        );
        push_pipe(
            &mut lat.segment_actions,
            p.station_ratio,
            p.eccentricity_m,
            p.lateral_kn,
        );
        push_pipe(
            &mut seis.segment_actions,
            p.station_ratio,
            p.eccentricity_m,
            p.seismic_kn,
        );
    }

    let mut primary_loads = BTreeMap::new();
    for lc in [dl, op, empty, hydro, fric, lat, seis] {
        primary_loads.insert(lc.id.clone(), lc);
    }
    let mut load_combinations = BTreeMap::new();
    for comb in &doc.combinations {
        insert_combination(&mut load_combinations, &primary_loads, comb.clone())?;
    }

    let mut inherited_holds = Vec::new();
    if doc.design_code == SingleSupportCode::Eurocode {
        inherited_holds.push(Diagnostic {
            severity: Severity::Hold,
            code: DiagnosticCode::IncompleteCoverageHold {
                scope: "single_support.ec_footing".into(),
                reason: "Single Support Eurocode path holds footing resistance; use Workbench EC2 footing scope".into(),
            },
        });
    }

    Ok(DecodedInput {
        model: StructuralModel {
            formulation: doc.formulation,
            analysis_mode: if doc.enable_p_delta {
                AnalysisMode::PDeltaSmallRotation
            } else {
                AnalysisMode::LinearStatic
            },
            gravity_m_s2: doc.gravity_m_s2,
            joints,
            ports: Vec::new(),
            materials: vec![mat],
            sections,
            physical_members,
            segments,
            supports,
            primary_loads,
            load_combinations,
        },
        context: CompatibilityContext {
            mode: EngineMode::SingleSupport,
            schema_version: doc.schema,
            source_binding_hash: None,
            joint_name_by_id,
            segment_name_by_id,
            inherited_holds,
            design_meta: None,
            workbench_p_delta_max_iter: None,
        },
    })
}
