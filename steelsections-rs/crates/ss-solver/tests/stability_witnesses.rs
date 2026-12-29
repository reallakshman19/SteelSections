use ss_ir::*;
use ss_solver::buckling::{solve_elastic_buckling_coarse_fine, BucklingStatus};
use ss_solver::pdelta::{solve_pdelta_combination, PDeltaOptions, PDeltaStatus};
use ss_solver::solve_linear_static;
use ss_solver::tangent::TangentCertificate;
use std::collections::BTreeMap;
use std::f64::consts::PI;

fn steel_mat() -> MaterialSpec {
    let e = 2.0e8; // 200 GPa in kPa
    MaterialSpec {
        id: 1,
        name: "S275".into(),
        e_kpa: e,
        nu: 0.3,
        g_kpa: e / 2.6,
        unit_weight_kn_m3: 78.5,
        fy_kpa: Some(275_000.0),
        fu_kpa: Some(410_000.0),
        provenance: "ref".into(),
    }
}

fn col_sec() -> SectionSpec {
    // Symmetric square section so major/minor bending match identically (EI = 2.0e8 * 1e-4 = 20,000 kN*m^2)
    SectionSpec {
        id: 1,
        designation: "REF_COL".into(),
        catalog_provenance: "ref".into(),
        eligibility: SectionEligibility::FullCodeQualified,
        axis_swapped: false,
        ax_m2: 1.0e-2,
        ay_m2: None,
        az_m2: None,
        ix_m4: 1.5e-4,
        iy_m4: 1.0e-4,
        iz_m4: 1.0e-4,
        depth_y_m: 0.20,
        width_z_m: 0.20,
        root_radius_m: None,
    }
}

fn vertical_cantilever_model(
    n_elems: usize,
    height_m: f64,
    p_down_kn: f64,
    h_lat_kn: f64,
) -> StructuralModel {
    let mut joints = Vec::new();
    for i in 0..=n_elems {
        joints.push(StructuralJoint {
            id: (i + 1) as u32,
            coords_m: [0.0, height_m * (i as f64) / (n_elems as f64), 0.0],
            source_ref: None,
        });
    }
    let mut segments = Vec::new();
    for i in 0..n_elems {
        segments.push(AnalyticalSegment {
            id: (i + 1) as u32,
            physical_member_id: 1,
            span_fraction_start: (i as f64) / (n_elems as f64),
            span_fraction_end: ((i + 1) as f64) / (n_elems as f64),
            node_i: (i + 1) as u32,
            node_j: (i + 2) as u32,
            material_id: 1,
            section_id: 1,
            beta_rad: 0.0,
            is_truss: false,
            releases: [false; 12],
        });
    }
    let top_id = (n_elems + 1) as u32;
    let mut jw = BTreeMap::new();
    jw.insert(top_id, [h_lat_kn, -p_down_kn, 0.0, 0.0, 0.0, 0.0]);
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
        formulation: BeamFormulation::EulerBernoulli,
        analysis_mode: AnalysisMode::PDeltaSmallRotation,
        gravity_m_s2: 9.80665,
        joints,
        ports: vec![],
        materials: vec![steel_mat()],
        sections: vec![col_sec()],
        physical_members: vec![],
        segments,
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
fn witness_opensees_pdelta_cantilever_exact_amplification() {
    // Classic OpenSees P-Delta cantilever: L = 5 m, EI = 20,000 kN*m^2 -> P_cr = pi^2*EI/(4*L^2) = 1973.92 kN
    // Apply P = 600 kN (~30% P_cr) + tip lateral H = 10 kN across 4 elements
    let (l, ei, p, h) = (5.0, 20_000.0, 600.0, 10.0);
    let model = vertical_cantilever_model(4, l, p, h);
    let res = solve_pdelta_combination(
        &model,
        "PD1",
        &[("LC1".into(), 1.0)],
        &PDeltaOptions::default(),
    );

    assert_eq!(res.status, PDeltaStatus::Converged);
    assert!(matches!(
        res.final_tangent_cert,
        TangentCertificate::PositiveDefinite { .. }
    ));

    // Closed-form beam-column cantilever solution:
    // k = sqrt(P / EI), Delta = H / (k * P) * (tan(kL) - kL), M_base = H / k * tan(kL)
    let k = (p / ei).sqrt();
    let delta_exact = (h / (k * p)) * ((k * l).tan() - k * l);
    let m0_exact = (h / k) * (k * l).tan();

    let delta_got = res.joint_displacements[&5][0];
    let m0_got = res.fixed_reactions[&1][5]; // Reaction Mz at base

    let delta_err_pct = 100.0 * (delta_got - delta_exact).abs() / delta_exact;
    let m0_err_pct = 100.0 * (m0_got - m0_exact).abs() / m0_exact;
    assert!(
        delta_err_pct < 0.05,
        "Tip deflection mismatch: got={delta_got:.6}, exact={delta_exact:.6} ({delta_err_pct:.4}%)"
    );
    assert!(
        m0_err_pct < 0.05,
        "Base moment mismatch: got={m0_got:.4}, exact={m0_exact:.4} ({m0_err_pct:.4}%)"
    );

    // Independent small-rotation displaced-geometry moment balance: M0 = H*L + P*Delta
    // Note: small-rotation x_disp = x_0 + u includes axial shortening u_y = -0.0015 m (contributing -H*u_y = 0.015 kNm).
    let u_y_tip = res.joint_displacements[&5][1];
    assert!(res
        .displaced_force_balance_err_kn
        .iter()
        .all(|e| e.abs() < 1e-6));
    assert!((m0_got - (h * l + p * delta_got)).abs() < 0.02);
    assert!(
        (m0_got - (h * (l + u_y_tip) + p * delta_got) - res.displaced_moment_balance_err_knm[2])
            .abs()
            < 1e-8
    );
    assert!(res
        .displaced_moment_balance_err_knm
        .iter()
        .all(|e| e.abs() < 0.02));
}

#[test]
fn witness_tension_stiffening_and_no_buckling_modes() {
    let (l, ei, p_tens, h) = (5.0, 20_000.0, -600.0, 10.0); // Negative p_down -> upward tension +600 kN
    let model = vertical_cantilever_model(4, l, p_tens, h);
    let res = solve_pdelta_combination(
        &model,
        "TENS",
        &[("LC1".into(), 1.0)],
        &PDeltaOptions::default(),
    );
    assert_eq!(res.status, PDeltaStatus::Converged);

    let delta_lin = h * l.powi(3) / (3.0 * ei);
    let delta_got = res.joint_displacements[&5][0];
    assert!(
        delta_got < delta_lin * 0.85,
        "Tension must stiffen cantilever: got={delta_got:.6} vs lin={delta_lin:.6}"
    );

    // Buckling under pure tension must report NoCompressionModes
    let buck =
        solve_elastic_buckling_coarse_fine(&model, &res.segment_axial_forces_kn, 2, 4, 1e-6, false);
    assert!(matches!(buck.coarse, BucklingStatus::NoCompressionModes));
    assert!(matches!(buck.fine, BucklingStatus::NoCompressionModes));
}

#[test]
fn witness_post_critical_column_rejected_by_ldlt() {
    // P_cr = pi^2 * 20,000 / (4 * 25) = 1973.92 kN -> load at 2150 kN (1.09 * P_cr) must be REJECTED
    let model = vertical_cantilever_model(4, 5.0, 2150.0, 1.0);
    let res = solve_pdelta_combination(
        &model,
        "POST_CRIT",
        &[("LC1".into(), 1.0)],
        &PDeltaOptions::default(),
    );
    assert_eq!(res.status, PDeltaStatus::NegativeTangentRejected);
    assert!(matches!(
        res.final_tangent_cert,
        TangentCertificate::NegativeTangent { .. }
    ));
}

#[test]
fn witness_euler_cantilever_coarse_vs_fine_buckling() {
    // Single-element coarse model vs 4-element fine model under 100 kN reference axial compression
    let (l, ei, p_ref) = (5.0, 20_000.0, 100.0);
    let p_cr_exact = PI * PI * ei / (4.0 * l * l);
    let lambda_exact = p_cr_exact / p_ref;

    let model = vertical_cantilever_model(1, l, p_ref, 0.0);
    let mut axial = BTreeMap::new();
    axial.insert(1, -p_ref); // Compression negative

    let buck = solve_elastic_buckling_coarse_fine(&model, &axial, 2, 4, 1e-6, false);
    let (lam_c, lam_f) = match (&buck.coarse, &buck.fine) {
        (BucklingStatus::Converged(c), BucklingStatus::Converged(f)) => {
            (c[0].lambda_cr, f[0].lambda_cr)
        }
        other => panic!("Expected Converged buckling, got {other:?}"),
    };

    // 1-element coarse overestimates slightly (~0.76%); 4-element fine matches Euler within <0.02%
    assert!(lam_c >= lambda_exact);
    let fine_err_pct = 100.0 * (lam_f - lambda_exact).abs() / lambda_exact;
    assert!(
        fine_err_pct < 0.02,
        "Fine Euler buckling error {fine_err_pct:.5}% (got={lam_f:.4}, exact={lambda_exact:.4})"
    );
    assert!(buck.coarse_to_fine_ratio.unwrap() > 1.0 && buck.coarse_to_fine_ratio.unwrap() < 1.015);
}

#[test]
fn witness_independent_per_combination_directional_springs() {
    // Beam fixed at joint 1, compression-only vertical support spring at joint 2 (compression_sign = -1.0)
    let mut pl = BTreeMap::new();
    let mut jw_up = BTreeMap::new();
    jw_up.insert(2, [0.0, 20.0, 0.0, 0.0, 0.0, 0.0]); // Uplift
    let mut jw_dn = BTreeMap::new();
    jw_dn.insert(2, [0.0, -20.0, 0.0, 0.0, 0.0, 0.0]); // Downward
    pl.insert(
        "UP".into(),
        PrimaryLoadCase {
            id: "UP".into(),
            state: CaseState::Active,
            selfweight_factor_y: None,
            joint_wrenches: jw_up,
            port_wrenches: BTreeMap::new(),
            segment_actions: BTreeMap::new(),
        },
    );
    pl.insert(
        "DN".into(),
        PrimaryLoadCase {
            id: "DN".into(),
            state: CaseState::Active,
            selfweight_factor_y: None,
            joint_wrenches: jw_dn,
            port_wrenches: BTreeMap::new(),
            segment_actions: BTreeMap::new(),
        },
    );

    let model = StructuralModel {
        formulation: BeamFormulation::EulerBernoulli,
        analysis_mode: AnalysisMode::PDeltaSmallRotation,
        gravity_m_s2: 9.80665,
        joints: vec![
            StructuralJoint {
                id: 1,
                coords_m: [0.0, 0.0, 0.0],
                source_ref: None,
            },
            StructuralJoint {
                id: 2,
                coords_m: [3.0, 0.0, 0.0],
                source_ref: None,
            },
        ],
        ports: vec![],
        materials: vec![steel_mat()],
        sections: vec![col_sec()],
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
        supports: vec![
            SupportSpec {
                joint_id: 1,
                fixed: [true; 6],
                prescribed_disp: [None; 6],
                springs: [None; 6],
            },
            SupportSpec {
                joint_id: 2,
                fixed: [false; 6],
                prescribed_disp: [None; 6],
                springs: [
                    None,
                    Some((
                        10_000.0,
                        SpringKind::CompressionOnly {
                            compression_sign: -1.0,
                        },
                    )),
                    None,
                    None,
                    None,
                    None,
                ],
            },
        ],
        primary_loads: pl,
        load_combinations: BTreeMap::new(),
    };

    // Combo 1 (uplift): spring must disengage -> active = [false], spring reaction = 0
    let r_up = solve_pdelta_combination(
        &model,
        "C_UP",
        &[("UP".into(), 1.0)],
        &PDeltaOptions::default(),
    );
    assert_eq!(r_up.status, PDeltaStatus::Converged);
    assert_eq!(r_up.active_directional_springs, vec![false]);
    assert!(r_up.spring_reactions.get(&2).map_or(0.0, |r| r[1]).abs() < 1e-12);

    // Combo 2 (downward): runs independently -> spring engages -> active = [true], positive upward reaction
    let r_dn = solve_pdelta_combination(
        &model,
        "C_DN",
        &[("DN".into(), 1.0)],
        &PDeltaOptions::default(),
    );
    assert_eq!(r_dn.status, PDeltaStatus::Converged);
    assert_eq!(r_dn.active_directional_springs, vec![true]);
    assert!(r_dn.spring_reactions[&2][1] > 10.0);

    // Sanity check linear elastic path still compiles cleanly alongside P-Delta
    let mut lin_model = model;
    lin_model.supports[1].springs[1] = Some((10_000.0, SpringKind::Bilateral));
    assert!(solve_linear_static(&lin_model, None).is_ok());
}

#[test]
fn pdelta_does_not_drop_loads_on_unconnected_rotations() {
    let mut model = vertical_cantilever_model(1, 5.0, 600.0, 0.0);
    model.segments[0].releases[9..].fill(true);
    model
        .primary_loads
        .get_mut("LC1")
        .unwrap()
        .joint_wrenches
        .get_mut(&2)
        .unwrap()[5] = 5.0;
    let result = solve_pdelta_combination(
        &model,
        "LC1",
        &[("LC1".into(), 1.0)],
        &PDeltaOptions::default(),
    );
    assert_eq!(result.status, PDeltaStatus::BlockedByAdmission);
    assert!(matches!(
        result.diagnostics[0].code,
        DiagnosticCode::LoadedDisconnectedGaugeRejected {
            joint_id: 2,
            dof: 5,
            ..
        }
    ));
}

#[test]
fn pdelta_recovers_released_rotation_from_the_final_tangent() {
    let mut model = vertical_cantilever_model(1, 5.0, 600.0, 10.0);
    model.segments[0].releases[9..].fill(true);
    let result = solve_pdelta_combination(
        &model,
        "LC1",
        &[("LC1".into(), 1.0)],
        &PDeltaOptions::default(),
    );
    assert_eq!(result.status, PDeltaStatus::Converged);
    let local = result.segment_local_displacements[&1];
    let elastic = ss_solver::local_stiffness(
        5.0,
        &model.materials[0],
        &model.sections[0],
        model.formulation,
        false,
    );
    let geometric = ss_solver::geom_stiffness::local_geometric_stiffness(
        5.0,
        result.segment_axial_forces_kn[&1],
        false,
        false,
    );
    let released_moment: f64 = (0..12)
        .map(|col| (elastic[11][col] + geometric[11][col]) * local[col])
        .sum();
    assert!(released_moment.abs() < 1e-9);
    assert!(result.segment_end_forces_local[&1][11].abs() < 1e-9);
}

#[test]
fn pdelta_rejects_unimplemented_prescribed_displacement() {
    let mut model = vertical_cantilever_model(1, 5.0, 600.0, 10.0);
    model.supports[0].prescribed_disp[0] = Some(0.001);
    let result = solve_pdelta_combination(
        &model,
        "LC1",
        &[("LC1".into(), 1.0)],
        &PDeltaOptions::default(),
    );
    assert_eq!(result.status, PDeltaStatus::BlockedByAdmission);
    assert!(matches!(
        &result.diagnostics[0].code,
        DiagnosticCode::UnsupportedFeatureCombination { feature_b, .. }
            if feature_b == "PrescribedDisplacement"
    ));
}

#[test]
fn symbolic_topology_reuse_reads_current_prescribed_displacements() {
    let mut model = vertical_cantilever_model(1, 5.0, 0.0, 0.0);
    model.analysis_mode = AnalysisMode::LinearStatic;
    model.supports[0].prescribed_disp[0] = Some(0.001);
    let (key, _) = validate_and_hash_keys(&model).0.unwrap();
    let topology = ss_solver::compile_topology(&model, key).unwrap();
    model.supports[0].prescribed_disp[0] = Some(0.002);
    assert_eq!(validate_and_hash_keys(&model).0.unwrap().0, key);
    let result = solve_linear_static(&model, Some(&topology)).unwrap();
    assert!((result.primary_cases["LC1"].joint_displacements[&2][0] - 0.002).abs() < 1e-12);
}

#[test]
fn linear_solver_blocks_directional_springs_and_dangling_loads() {
    let mut model = vertical_cantilever_model(1, 5.0, 0.0, 0.0);
    model.analysis_mode = AnalysisMode::LinearStatic;
    model.supports.push(SupportSpec {
        joint_id: 2,
        fixed: [false; 6],
        prescribed_disp: [None; 6],
        springs: std::array::from_fn(|dof| {
            (dof == 1).then_some((
                1000.0,
                SpringKind::CompressionOnly {
                    compression_sign: -1.0,
                },
            ))
        }),
    });
    assert!(matches!(
        solve_linear_static(&model, None),
        Err(ss_solver::LinearSolveError::BlockedByDiagnostics(_))
    ));
    model.supports.pop();
    model.load_combinations.insert(
        "C".into(),
        LoadCombination {
            id: "C".into(),
            group: "ULS".into(),
            factors: vec![("undefined".into(), 1.0)],
        },
    );
    assert!(matches!(
        solve_linear_static(&model, None),
        Err(ss_solver::LinearSolveError::BlockedByDiagnostics(_))
    ));
}
