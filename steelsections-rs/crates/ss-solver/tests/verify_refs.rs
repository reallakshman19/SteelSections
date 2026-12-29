use ss_ir::*;
use ss_solver::{solve_linear_static, LinearSolveError};
use std::collections::BTreeMap;

fn steel_mat() -> MaterialSpec {
    let e = 2.05e8;
    let nu = 0.3;
    MaterialSpec {
        id: 1,
        name: "S275".into(),
        e_kpa: e,
        nu,
        g_kpa: e / (2.0 * (1.0 + nu)),
        unit_weight_kn_m3: 78.0,
        fy_kpa: Some(275_000.0),
        fu_kpa: Some(410_000.0),
        provenance: "EN 10025-2".into(),
    }
}

fn he200a_sec() -> SectionSpec {
    SectionSpec {
        id: 1,
        designation: "HE200A".into(),
        catalog_provenance: "published:EN-HE".into(),
        eligibility: SectionEligibility::FullCodeQualified,
        axis_swapped: false,
        ax_m2: 5.38e-3,
        ay_m2: Some(1.81e-3),
        az_m2: Some(3.90e-3),
        ix_m4: 2.10e-7,
        iy_m4: 1.336e-5,
        iz_m4: 3.692e-5,
        depth_y_m: 0.190,
        width_z_m: 0.200,
        root_radius_m: Some(0.018),
    }
}

fn base_cantilever(formulation: BeamFormulation, len: f64, tip_fy_kn: f64) -> StructuralModel {
    let mut jw = BTreeMap::new();
    jw.insert(2, [0.0, tip_fy_kn, 0.0, 0.0, 0.0, 0.0]);
    let mut pl = BTreeMap::new();
    pl.insert(
        "LC1".into(),
        PrimaryLoadCase {
            id: "LC1".into(),
            state: CaseState::Active,
            selfweight_factor_y: None,
            joint_wrenches: jw,
            port_wrenches: BTreeMap::new(),
            segment_actions: BTreeMap::new(),
        },
    );
    StructuralModel {
        formulation,
        analysis_mode: AnalysisMode::LinearStatic,
        gravity_m_s2: 9.80665,
        joints: vec![
            StructuralJoint {
                id: 1,
                coords_m: [0.0, 0.0, 0.0],
                source_ref: None,
            },
            StructuralJoint {
                id: 2,
                coords_m: [len, 0.0, 0.0],
                source_ref: None,
            },
        ],
        ports: vec![],
        materials: vec![steel_mat()],
        sections: vec![he200a_sec()],
        physical_members: vec![],
        segments: vec![AnalyticalSegment {
            id: 10,
            physical_member_id: 10,
            span_fraction_start: 0.0,
            span_fraction_end: 1.0,
            node_i: 1,
            node_j: 2,
            material_id: 1,
            section_id: 1,
            beta_rad: 0.0,
            is_truss: false,
            releases: [false; 12],
        }],
        supports: vec![SupportSpec {
            joint_id: 1,
            fixed: [true; 6],
            prescribed_disp: [None; 6],
            springs: [None; 6],
        }],
        primary_loads: pl,
        load_combinations: BTreeMap::new(),
    }
}

#[test]
fn witness_short_timoshenko_vs_eb_cantilever() {
    let (len, p) = (0.60, 50.0);
    let (mat, sec) = (steel_mat(), he200a_sec());

    let out_eb = solve_linear_static(
        &base_cantilever(BeamFormulation::EulerBernoulli, len, -p),
        None,
    )
    .unwrap();
    let c_eb = &out_eb.primary_cases["LC1"];
    let uy_eb = -p * len.powi(3) / (3.0 * mat.e_kpa * sec.iz_m4);
    let rz_eb = -p * len.powi(2) / (2.0 * mat.e_kpa * sec.iz_m4);
    assert!((c_eb.joint_displacements[&2][1] - uy_eb).abs() < 1e-12);
    assert!((c_eb.joint_displacements[&2][5] - rz_eb).abs() < 1e-12);
    assert!((c_eb.fixed_reactions[&1][1] - p).abs() < 1e-10);
    assert!((c_eb.fixed_reactions[&1][5] - p * len).abs() < 1e-10);

    let out_tm =
        solve_linear_static(&base_cantilever(BeamFormulation::Timoshenko, len, -p), None).unwrap();
    let c_tm = &out_tm.primary_cases["LC1"];
    let uy_tm = uy_eb - p * len / (mat.g_kpa * sec.ay_m2.unwrap());
    assert!((c_tm.joint_displacements[&2][1] - uy_tm).abs() < 1e-12);
    assert!(c_tm.force_balance_err_kn.iter().all(|e| e.abs() < 1e-10));
}

#[test]
fn witness_propped_cantilever_release_condensation_and_rotation() {
    let (len, w) = (4.0, 12.0);
    let (mat, sec) = (steel_mat(), he200a_sec());
    let mut seg_actions = BTreeMap::new();
    seg_actions.insert(
        10,
        vec![SegmentAction::TrapezoidalForce {
            basis: LoadBasis::Global,
            w_start_kn_m: [0.0, -w, 0.0],
            w_end_kn_m: [0.0, -w, 0.0],
            x_start_m: 0.0,
            x_end_m: len,
        }],
    );
    let mut pl = BTreeMap::new();
    pl.insert(
        "UDL".into(),
        PrimaryLoadCase {
            id: "UDL".into(),
            state: CaseState::Active,
            selfweight_factor_y: None,
            joint_wrenches: BTreeMap::new(),
            port_wrenches: BTreeMap::new(),
            segment_actions: seg_actions,
        },
    );
    let mut releases = [false; 12];
    releases[5] = true;
    let model = StructuralModel {
        formulation: BeamFormulation::EulerBernoulli,
        analysis_mode: AnalysisMode::LinearStatic,
        gravity_m_s2: 9.80665,
        joints: vec![
            StructuralJoint {
                id: 1,
                coords_m: [0.0, 0.0, 0.0],
                source_ref: None,
            },
            StructuralJoint {
                id: 2,
                coords_m: [len, 0.0, 0.0],
                source_ref: None,
            },
        ],
        ports: vec![],
        materials: vec![mat.clone()],
        sections: vec![sec.clone()],
        physical_members: vec![],
        segments: vec![AnalyticalSegment {
            id: 10,
            physical_member_id: 10,
            span_fraction_start: 0.0,
            span_fraction_end: 1.0,
            node_i: 1,
            node_j: 2,
            material_id: 1,
            section_id: 1,
            beta_rad: 0.0,
            is_truss: false,
            releases,
        }],
        supports: vec![
            SupportSpec {
                joint_id: 1,
                fixed: [false, true, true, true, true, true],
                prescribed_disp: [None; 6],
                springs: [
                    Some((1e6, SpringKind::Bilateral)),
                    None,
                    None,
                    None,
                    None,
                    None,
                ],
            },
            SupportSpec {
                joint_id: 2,
                fixed: [true; 6],
                prescribed_disp: [None; 6],
                springs: [None; 6],
            },
        ],
        primary_loads: pl,
        load_combinations: BTreeMap::new(),
    };
    let out = solve_linear_static(&model, None).unwrap();
    let c = &out.primary_cases["UDL"];
    let f = c.segment_end_forces_local[&10];
    let u_mem = c.segment_local_displacements[&10];
    assert!((f[1] - 0.375 * w * len).abs() < 1e-10);
    assert!(f[5].abs() < 1e-10);
    assert!((f[7] - 0.625 * w * len).abs() < 1e-10);
    assert!((f[11] + 0.125 * w * len * len).abs() < 1e-10);
    let theta1 = -w * len.powi(3) / (48.0 * mat.e_kpa * sec.iz_m4);
    assert!((u_mem[5] - theta1).abs() < 1e-12);
    assert!(c.max_release_residual_knm < 1e-10);
}

#[test]
fn witness_eccentric_port_single_wrench_transport() {
    let mut pw = BTreeMap::new();
    pw.insert(100, [0.0, -10.0, 0.0, 0.0, 0.0, 0.0]);
    let mut pl = BTreeMap::new();
    pl.insert(
        "PIPE".into(),
        PrimaryLoadCase {
            id: "PIPE".into(),
            state: CaseState::Active,
            selfweight_factor_y: None,
            joint_wrenches: BTreeMap::new(),
            port_wrenches: pw,
            segment_actions: BTreeMap::new(),
        },
    );
    let model = StructuralModel {
        formulation: BeamFormulation::EulerBernoulli,
        analysis_mode: AnalysisMode::LinearStatic,
        gravity_m_s2: 9.80665,
        joints: vec![
            StructuralJoint {
                id: 1,
                coords_m: [0.0, 0.0, 0.0],
                source_ref: None,
            },
            StructuralJoint {
                id: 2,
                coords_m: [0.0, 2.0, 0.0],
                source_ref: None,
            },
        ],
        ports: vec![AttachmentPort {
            id: 100,
            host_joint: 2,
            datum_coords_m: [0.5, 2.0, 0.3],
            independent_of_coincident_joints: true,
        }],
        materials: vec![steel_mat()],
        sections: vec![he200a_sec()],
        physical_members: vec![],
        segments: vec![AnalyticalSegment {
            id: 1,
            physical_member_id: 1,
            span_fraction_start: 0.0,
            span_fraction_end: 1.0,
            node_i: 1,
            node_j: 2,
            material_id: 1,
            section_id: 1,
            beta_rad: 0.0,
            is_truss: false,
            releases: [false; 12],
        }],
        supports: vec![SupportSpec {
            joint_id: 1,
            fixed: [true; 6],
            prescribed_disp: [None; 6],
            springs: [None; 6],
        }],
        primary_loads: pl,
        load_combinations: BTreeMap::new(),
    };
    let out = solve_linear_static(&model, None).unwrap();
    let r1 = out.primary_cases["PIPE"].fixed_reactions[&1];
    assert!((r1[1] - 10.0).abs() < 1e-10);
    assert!((r1[3] + 3.0).abs() < 1e-10);
    assert!((r1[5] - 5.0).abs() < 1e-10);
}

#[test]
fn witness_loaded_disconnected_rotational_gauge_rejected() {
    let mut jw = BTreeMap::new();
    jw.insert(2, [0.0, 0.0, 0.0, 0.0, 0.0, 5.0]);
    let mut pl = BTreeMap::new();
    pl.insert(
        "BAD".into(),
        PrimaryLoadCase {
            id: "BAD".into(),
            state: CaseState::Active,
            selfweight_factor_y: None,
            joint_wrenches: jw,
            port_wrenches: BTreeMap::new(),
            segment_actions: BTreeMap::new(),
        },
    );
    let model = StructuralModel {
        formulation: BeamFormulation::EulerBernoulli,
        analysis_mode: AnalysisMode::LinearStatic,
        gravity_m_s2: 9.80665,
        joints: vec![
            StructuralJoint {
                id: 1,
                coords_m: [0.0, 0.0, 0.0],
                source_ref: None,
            },
            StructuralJoint {
                id: 2,
                coords_m: [2.0, 0.0, 0.0],
                source_ref: None,
            },
            StructuralJoint {
                id: 3,
                coords_m: [2.0, 2.0, 0.0],
                source_ref: None,
            },
        ],
        ports: vec![],
        materials: vec![steel_mat()],
        sections: vec![he200a_sec()],
        physical_members: vec![],
        segments: vec![
            AnalyticalSegment {
                id: 1,
                physical_member_id: 1,
                span_fraction_start: 0.0,
                span_fraction_end: 1.0,
                node_i: 1,
                node_j: 2,
                material_id: 1,
                section_id: 1,
                beta_rad: 0.0,
                is_truss: true,
                releases: [false; 12],
            },
            AnalyticalSegment {
                id: 2,
                physical_member_id: 2,
                span_fraction_start: 0.0,
                span_fraction_end: 1.0,
                node_i: 3,
                node_j: 2,
                material_id: 1,
                section_id: 1,
                beta_rad: 0.0,
                is_truss: true,
                releases: [false; 12],
            },
        ],
        supports: vec![
            SupportSpec {
                joint_id: 1,
                fixed: [true, true, true, false, false, false],
                prescribed_disp: [None; 6],
                springs: [None; 6],
            },
            SupportSpec {
                joint_id: 3,
                fixed: [true, true, true, false, false, false],
                prescribed_disp: [None; 6],
                springs: [None; 6],
            },
            SupportSpec {
                joint_id: 2,
                fixed: [false, false, true, false, false, false],
                prescribed_disp: [None; 6],
                springs: [None; 6],
            },
        ],
        primary_loads: pl,
        load_combinations: BTreeMap::new(),
    };
    let err = solve_linear_static(&model, None).unwrap_err();
    assert!(
        matches!(err, LinearSolveError::BlockedByDiagnostics(ds) if ds.iter().any(|d| matches!(d.code, DiagnosticCode::LoadedDisconnectedGaugeRejected { joint_id: 2, dof: 5, .. })))
    );
}

#[test]
fn fixed_ends_recover_uniform_load_with_no_free_dofs() {
    let (length, load) = (2.0_f64, 15.0);
    for formulation in [BeamFormulation::EulerBernoulli, BeamFormulation::Timoshenko] {
        let mut model = base_cantilever(formulation, length, 0.0);
        model.supports.push(SupportSpec {
            joint_id: 2,
            fixed: [true; 6],
            prescribed_disp: [None; 6],
            springs: [None; 6],
        });
        model
            .primary_loads
            .get_mut("LC1")
            .unwrap()
            .segment_actions
            .insert(
                10,
                vec![SegmentAction::TrapezoidalForce {
                    basis: LoadBasis::Global,
                    w_start_kn_m: [0.0, -load, 0.0],
                    w_end_kn_m: [0.0, -load, 0.0],
                    x_start_m: 0.0,
                    x_end_m: length,
                }],
            );
        let output = solve_linear_static(&model, None).unwrap();
        let case = &output.primary_cases["LC1"];
        assert_eq!(case.joint_displacements[&1], [0.0; 6]);
        assert_eq!(case.joint_displacements[&2], [0.0; 6]);
        let moment = load * length.powi(2) / 12.0;
        for joint in [1, 2] {
            assert!((case.fixed_reactions[&joint][1] - load * length / 2.0).abs() < 1e-9);
        }
        assert!((case.fixed_reactions[&1][5] - moment).abs() < 1e-9);
        assert!((case.fixed_reactions[&2][5] + moment).abs() < 1e-9);
    }
}

#[test]
fn restrained_frame_recovers_prescribed_axial_movement() {
    let (length, movement) = (2.0, 0.001);
    let mut model = base_cantilever(BeamFormulation::EulerBernoulli, length, 0.0);
    model.supports.push(SupportSpec {
        joint_id: 2,
        fixed: [false, true, true, true, true, true],
        prescribed_disp: [Some(movement), None, None, None, None, None],
        springs: [None; 6],
    });
    let output = solve_linear_static(&model, None).unwrap();
    let case = &output.primary_cases["LC1"];
    let axial = steel_mat().e_kpa * he200a_sec().ax_m2 * movement / length;
    assert_eq!(case.joint_displacements[&2][0], movement);
    assert!((case.fixed_reactions[&1][0] + axial).abs() < 1e-9);
    assert!((case.prescribed_reactions[&2][0] - axial).abs() < 1e-9);
    assert!(case
        .force_balance_err_kn
        .iter()
        .all(|error| error.abs() < 1e-9));
}

#[test]
fn fully_restrained_frame_holds_an_internal_release_mechanism() {
    let mut model = base_cantilever(BeamFormulation::Timoshenko, 2.0, 0.0);
    model.supports.push(SupportSpec {
        joint_id: 2,
        fixed: [true; 6],
        prescribed_disp: [None; 6],
        springs: [None; 6],
    });
    model.segments[0].releases[3] = true;
    model.segments[0].releases[9] = true;
    let Err(LinearSolveError::BlockedByDiagnostics(diagnostics)) =
        solve_linear_static(&model, None)
    else {
        panic!("expected a hold for the disconnected member torsion");
    };
    assert!(diagnostics.iter().any(|diagnostic| matches!(
        &diagnostic.code,
        DiagnosticCode::InvalidGeometry { detail, .. } if detail.contains("Internal member release")
    )));
}
