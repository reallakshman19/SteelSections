use ss_ir::*;
use ss_soil::coupled_sleeper::{solve_coupled_sleeper_study, BilateralSeatLink};
use ss_soil::footing::{solve_rigid_footing_contact, ContactState};
use ss_soil::sleeper::{
    solve_standalone_winkler_sleeper, SleeperKind, SleeperLoadProvenance, SleeperPointLoad,
    WinklerSleeperSpec,
};
use ss_soil::SubgradeModulusKnM3;
use std::collections::BTreeMap;

#[test]
fn witness_rigid_footing_full_uniaxial_biaxial_and_loss_of_equilibrium() {
    let ks = SubgradeModulusKnM3(20_000.0); // 20 MN/m^3

    // 1. Full contact: B=2m, L=2m, P=200 kN -> q = 50 kPa everywhere
    let r_full = solve_rigid_footing_contact(2.0, 2.0, ks, 200.0, 0.0, 0.0, 10.0, 0.0, 0.45);
    assert_eq!(r_full.contact_state, ContactState::FullContact);
    assert!((r_full.contact_area_ratio - 1.0).abs() < 1e-10);
    assert!((r_full.q_max_kpa - 50.0).abs() < 1e-8);
    assert!((r_full.q_min_kpa - 50.0).abs() < 1e-8);
    assert_eq!(r_full.pressure_coefficients_kpa, Some([50.0, 0.0, 0.0]));
    assert_eq!(r_full.contact_vertices_normalized.len(), 4);

    // 2. Uniaxial uplift: B=2m, L=2m, P=120 kN, e_x = 0.5m (B/4 -> Mz = -60 kNm)
    // Exact analytical triangular pressure: c = 3*(B/2 - e_x) = 1.5 m -> area_ratio = 0.75, q_max = 2*P/(L*c) = 80 kPa
    let r_uni = solve_rigid_footing_contact(2.0, 2.0, ks, 120.0, 0.0, -60.0, 0.0, 0.0, 0.45);
    assert_eq!(r_uni.contact_state, ContactState::PartialContactUniaxial);
    assert!((r_uni.contact_area_ratio - 0.75).abs() < 1e-8);
    assert!((r_uni.q_max_kpa - 80.0).abs() < 1e-6);
    let [q0, qx, qz] = r_uni.pressure_coefficients_kpa.unwrap();
    assert!((q0 - 80.0 / 3.0).abs() < 1e-6);
    assert!((qx - 160.0 / 3.0).abs() < 1e-6);
    assert!(qz.abs() < 1e-8);
    assert!(r_uni
        .contact_vertices_normalized
        .iter()
        .all(|vertex| vertex[0] >= -0.500_000_01));
    assert!(r_uni.force_balance_err_kn < 1e-8);
    assert!(r_uni.moment_balance_err_knm.iter().all(|e| *e < 1e-8));

    // 3. Biaxial corner uplift: e_x = 0.4m, e_z = 0.4m (outside kern) -> exact equilibrium certified
    let r_bi = solve_rigid_footing_contact(2.0, 2.0, ks, 100.0, 40.0, -40.0, 0.0, 0.0, 0.45);
    assert_eq!(r_bi.contact_state, ContactState::PartialContactBiaxial);
    assert!(r_bi.contact_area_ratio > 0.35 && r_bi.contact_area_ratio < 0.90);
    assert!(r_bi.force_balance_err_kn < 1e-7);
    assert!(r_bi.moment_balance_err_knm.iter().all(|e| *e < 1e-7));

    // 4. Loss of equilibrium: resultant outside footprint (e_x = 1.1m > B/2 = 1.0m)
    let r_loss = solve_rigid_footing_contact(2.0, 2.0, ks, 100.0, 0.0, -110.0, 0.0, 0.0, 0.45);
    assert_eq!(r_loss.contact_state, ContactState::LossOfEquilibrium);
}

#[test]
fn footing_certifies_near_edge_contact_without_newton_iteration() {
    let (bx, bz, load) = (2.6, 2.4, 200.0);
    let ks = SubgradeModulusKnM3(30_000.0);
    for (rx, rz, state, area_ratio, pressure_ratio, vertex_count) in [
        (
            0.999,
            -0.998,
            ContactState::PartialContactBiaxial,
            2.0 * 0.001 * 0.002,
            3.0,
            3,
        ),
        (
            -0.9999,
            0.0,
            ContactState::PartialContactUniaxial,
            1.5 * 0.0001,
            2.0,
            4,
        ),
        (
            0.0,
            0.9999,
            ContactState::PartialContactUniaxial,
            1.5 * 0.0001,
            2.0,
            4,
        ),
    ] {
        let result = solve_rigid_footing_contact(
            bx,
            bz,
            ks,
            load,
            rz * bz * load / 2.0,
            -rx * bx * load / 2.0,
            0.0,
            0.0,
            0.45,
        );
        assert_eq!(result.contact_state, state);
        assert_eq!(result.iterations, 0);
        let expected_peak = pressure_ratio * load / (bx * bz * area_ratio);
        assert!((result.contact_area_ratio / area_ratio - 1.0).abs() < 1e-10);
        assert!((result.q_max_kpa / expected_peak - 1.0).abs() < 1e-10);
        assert_eq!(result.q_min_kpa, 0.0);
        assert_eq!(result.contact_vertices_normalized.len(), vertex_count);
        let [q0, qx, qz] = result.pressure_coefficients_kpa.unwrap();
        let vertex_pressures: Vec<_> = result
            .contact_vertices_normalized
            .iter()
            .map(|[x, z]| q0 + qx * *x + qz * *z)
            .collect();
        let min = vertex_pressures
            .iter()
            .copied()
            .fold(f64::INFINITY, f64::min);
        let max = vertex_pressures
            .iter()
            .copied()
            .fold(f64::NEG_INFINITY, f64::max);
        assert!(min.abs() < 1e-10 * expected_peak);
        assert!((max / expected_peak - 1.0).abs() < 1e-10);
        assert!(result.force_balance_err_kn < 1e-8);
        assert!(result.moment_balance_err_knm.iter().all(|e| *e < 1e-8));
    }
}

#[test]
fn witness_winkler_sleeper_vs_hetenyi_closed_form() {
    // Long beam on elastic foundation (Hetenyi infinite-beam witness):
    // L = 12 m, B = 0.5 m, ks = 20,000 kN/m^3 -> k = ks*B = 10,000 kN/m^2
    // EI = 10,000 kN*m^2 -> lambda = (k / (4*EI))^(1/4) = 0.70710678 m^-1 -> lambda*L = 8.485 (long beam!)
    // Center point load P = 100 kN -> exact Hetenyi w_max = P * lambda / (2 * k), M_max = P / (4 * lambda)
    let (l, b, ks_val, ei, p): (f64, f64, f64, f64, f64) = (12.0, 0.5, 20_000.0, 10_000.0, 100.0);
    let k: f64 = ks_val * b;
    let lambda = (k / (4.0 * ei)).powf(0.25);
    let w_hetenyi = p * lambda / (2.0 * k);
    let m_hetenyi = p / (4.0 * lambda);

    let spec = WinklerSleeperSpec {
        kind: SleeperKind::GroundWinklerRc,
        length_m: l,
        bearing_width_b_m: b,
        concrete_e_kpa: 3.0e7,
        effective_ei_knm2: ei,
        unit_weight_kn_m3: 25.0,
        cross_section_area_m2: 0.15,
        subgrade_modulus: SubgradeModulusKnM3(ks_val),
        seat_positions_m: vec![6.0],
        end_restraints: [false, false],
    };
    let loads = vec![SleeperPointLoad {
        x_m: 6.0,
        p_down_kn: p,
        provenance: SleeperLoadProvenance::DirectAction {
            label: "center".into(),
        },
    }];

    // 1. Precompressed full-contact Hetenyi witness: self-weight overburden (3.75 kN/m) exceeds peak
    //    Hetenyi uplift (~1.53 kN/m) so bilateral closed-form holds across all 12 m with zero liftoff.
    let rec_precomp = solve_standalone_winkler_sleeper(&spec, &loads, true, 0.15);
    assert!(rec_precomp.converged);
    assert!(rec_precomp.force_balance_err_kn < 1e-6);
    assert!(
        (rec_precomp.contact_area_ratio - 1.0).abs() < 1e-9,
        "Expected full contact under self-weight, got contact_area_ratio={:.4}",
        rec_precomp.contact_area_ratio
    );
    assert!(rec_precomp.max_uplift_m < 1e-9);

    let w_sw_kn_m = spec.unit_weight_kn_m3 * spec.cross_section_area_m2;
    let w_exact_precomp = w_hetenyi + w_sw_kn_m / k;
    let w_err_pct =
        100.0 * (rec_precomp.max_settlement_m - w_exact_precomp).abs() / w_exact_precomp;
    let m_err_pct = 100.0 * (rec_precomp.max_moment_knm - m_hetenyi).abs() / m_hetenyi;
    assert!(
        w_err_pct < 1.0,
        "Precompressed Hetenyi deflection mismatch: got={:.6}, exact={:.6} ({w_err_pct:.2}%)",
        rec_precomp.max_settlement_m,
        w_exact_precomp
    );
    assert!(
        m_err_pct < 1.5,
        "Precompressed Hetenyi moment mismatch: got={:.4}, exact={:.4} ({m_err_pct:.2}%)",
        rec_precomp.max_moment_knm,
        m_hetenyi
    );

    // 2. Unballasted compression-only liftoff witness: zero overburden lets outer flanks lift off
    //    beyond lambda*x = 3*pi/4, reducing active footprint and increasing center settlement.
    let rec_liftoff = solve_standalone_winkler_sleeper(&spec, &loads, false, 0.15);
    assert!(rec_liftoff.converged);
    assert!(rec_liftoff.force_balance_err_kn < 1e-6);
    assert!(rec_liftoff.contact_area_ratio < 0.75);
    assert!(rec_liftoff.max_uplift_m > 1e-4);
    assert!(rec_liftoff.max_settlement_m > w_hetenyi);
}

#[test]
fn witness_simultaneous_coupled_sleeper_coarse_fine_and_admission_gates() {
    // 2-column steel portal frame resting on a 5 m continuous Winkler RC sleeper (seats at x=1.0 m and x=4.0 m)
    let e = 2.05e8;
    let mat = MaterialSpec {
        id: 1,
        name: "S275".into(),
        e_kpa: e,
        nu: 0.3,
        g_kpa: e / 2.6,
        unit_weight_kn_m3: 78.0,
        fy_kpa: Some(275_000.0),
        fu_kpa: Some(410_000.0),
        provenance: "ref".into(),
    };
    let sec = SectionSpec {
        id: 1,
        designation: "HE200A".into(),
        catalog_provenance: "ref".into(),
        eligibility: SectionEligibility::FullCodeQualified,
        axis_swapped: false,
        ax_m2: 5.38e-3,
        ay_m2: None,
        az_m2: None,
        ix_m4: 2.1e-7,
        iy_m4: 1.336e-5,
        iz_m4: 3.692e-5,
        depth_y_m: 0.19,
        width_z_m: 0.20,
        root_radius_m: None,
    };

    // Asymmetric downward loads: 60 kN on left column top, 30 kN on right column top
    let mut jw = BTreeMap::new();
    jw.insert(3, [0.0, -60.0, 0.0, 0.0, 0.0, 0.0]);
    jw.insert(4, [0.0, -30.0, 0.0, 0.0, 0.0, 0.0]);
    let mut pl = BTreeMap::new();
    pl.insert(
        "OP".into(),
        PrimaryLoadCase {
            id: "OP".into(),
            state: CaseState::Active,
            selfweight_factor_y: None,
            joint_wrenches: jw,
            port_wrenches: BTreeMap::new(),
            segment_actions: BTreeMap::new(),
        },
    );

    let frame = StructuralModel {
        formulation: BeamFormulation::EulerBernoulli,
        analysis_mode: AnalysisMode::LinearStatic,
        gravity_m_s2: 9.80665,
        joints: vec![
            StructuralJoint {
                id: 1,
                coords_m: [1.0, 0.0, 0.0],
                source_ref: Some("SEAT_L".into()),
            },
            StructuralJoint {
                id: 2,
                coords_m: [4.0, 0.0, 0.0],
                source_ref: Some("SEAT_R".into()),
            },
            StructuralJoint {
                id: 3,
                coords_m: [1.0, 2.0, 0.0],
                source_ref: None,
            },
            StructuralJoint {
                id: 4,
                coords_m: [4.0, 2.0, 0.0],
                source_ref: None,
            },
        ],
        ports: vec![],
        materials: vec![mat],
        sections: vec![sec],
        physical_members: vec![],
        segments: vec![
            AnalyticalSegment {
                id: 1,
                physical_member_id: 1,
                span_fraction_start: 0.0,
                span_fraction_end: 1.0,
                node_i: 1,
                node_j: 3,
                material_id: 1,
                section_id: 1,
                beta_rad: 0.0,
                is_truss: false,
                releases: [false; 12],
            },
            AnalyticalSegment {
                id: 2,
                physical_member_id: 2,
                span_fraction_start: 0.0,
                span_fraction_end: 1.0,
                node_i: 2,
                node_j: 4,
                material_id: 1,
                section_id: 1,
                beta_rad: 0.0,
                is_truss: false,
                releases: [false; 12],
            },
            AnalyticalSegment {
                id: 3,
                physical_member_id: 3,
                span_fraction_start: 0.0,
                span_fraction_end: 1.0,
                node_i: 3,
                node_j: 4,
                material_id: 1,
                section_id: 1,
                beta_rad: 0.0,
                is_truss: false,
                releases: [false; 12],
            },
        ],
        supports: vec![
            SupportSpec {
                joint_id: 1,
                fixed: [true; 6],
                prescribed_disp: [None; 6],
                springs: [None; 6],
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

    let sleepers = vec![WinklerSleeperSpec {
        kind: SleeperKind::GroundWinklerRc,
        length_m: 5.0,
        bearing_width_b_m: 0.6,
        concrete_e_kpa: 3.0e7,
        effective_ei_knm2: 18_000.0,
        unit_weight_kn_m3: 25.0,
        cross_section_area_m2: 0.18,
        subgrade_modulus: SubgradeModulusKnM3(25_000.0),
        seat_positions_m: vec![1.0, 4.0],
        end_restraints: [false, false],
    }];
    let links = vec![
        BilateralSeatLink {
            seat_id: "SEAT_L".into(),
            frame_joint_id: 1,
            sleeper_index: 0,
            sleeper_x_m: 1.0,
        },
        BilateralSeatLink {
            seat_id: "SEAT_R".into(),
            frame_joint_id: 2,
            sleeper_index: 0,
            sleeper_x_m: 4.0,
        },
    ];

    let rec = solve_coupled_sleeper_study(
        &frame,
        &sleepers,
        &links,
        "OP",
        &[("OP".into(), 1.0)],
        true,
        0.25,
        false,
    );
    assert!(rec.coarse.converged && rec.fine.converged);
    assert!(rec.holds.is_empty());

    // Sum of signed seat forces must equal total vertical frame load (60 + 30 = 90 kN)
    let sum_seats: f64 = rec
        .fine
        .signed_seat_forces_on_sleeper_kn
        .iter()
        .map(|(_, f)| *f)
        .sum();
    assert!(
        (sum_seats - 90.0).abs() < 1e-6,
        "Seat force sum mismatch: {sum_seats}"
    );
    // Exact frame-to-sleeper and sleeper-to-soil equilibrium (including sleeper self-weight)
    assert!(rec.fine.frame_to_sleeper_balance_err_kn < 1e-6);
    assert!(rec.fine.sleeper_to_soil_balance_err_kn < 1e-6);
    assert!(rec.fine.frame_free_residual < 1e-6);
    assert!(rec
        .fine
        .frame_force_residual_xyz_kn
        .iter()
        .all(|v| v.abs() < 1e-6));
    assert!(rec
        .fine
        .frame_moment_residual_xyz_knm
        .iter()
        .all(|v| v.abs() < 1e-6));
    assert_eq!(rec.fine.sleeper_meshes.len(), sleepers.len());
    for strip in &rec.fine.sleeper_meshes {
        assert!(strip.force_balance_err_kn < 1e-6);
        assert!(strip.moment_balance_err_knm < 1e-6);
    }
    // Coarse-to-fine mesh convergence within 2%
    assert!(rec.max_settlement_mesh_delta_pct < 2.0);
    assert!(rec.max_seat_force_mesh_delta_pct < 1.0);

    // Verify frame selfweight_factor_y + segment_actions are included in coupled solve
    let mut frame_sw = frame.clone();
    if let Some(op) = frame_sw.primary_loads.get_mut("OP") {
        op.selfweight_factor_y = Some(-1.0);
        op.segment_actions.insert(
            3,
            vec![SegmentAction::TrapezoidalForce {
                basis: LoadBasis::Global,
                w_start_kn_m: [0.0, -4.0, 0.0],
                w_end_kn_m: [0.0, -4.0, 0.0],
                x_start_m: 0.0,
                x_end_m: 3.0,
            }],
        );
    }
    let rec_sw = solve_coupled_sleeper_study(
        &frame_sw,
        &sleepers,
        &links,
        "OP_SW",
        &[("OP".into(), 1.0)],
        true,
        0.25,
        false,
    );
    assert!(rec_sw.fine.converged);
    assert!(rec_sw.fine.frame_to_sleeper_balance_err_kn < 1e-6);
    assert!(rec_sw.fine.sleeper_to_soil_balance_err_kn < 1e-6);
    let sum_seats_sw: f64 = rec_sw
        .fine
        .signed_seat_forces_on_sleeper_kn
        .iter()
        .map(|(_, f)| *f)
        .sum();
    // Frame total weight: (2 + 2 + 3) m * 5.38e-3 * 78 = 2.93748 kN, plus 4*3 = 12 kN beam UDL + 90 kN nodal = 104.93748 kN
    assert!(
        (sum_seats_sw - 104.93748).abs() < 1e-3,
        "Expected ~104.94 kN, got {sum_seats_sw:.6}"
    );

    // Admission gate: PDelta + CoupledSleeper must be rejected cleanly
    let mut pd_frame = frame;
    pd_frame.analysis_mode = AnalysisMode::PDeltaSmallRotation;
    let blocked = solve_coupled_sleeper_study(
        &pd_frame,
        &sleepers,
        &links,
        "OP",
        &[("OP".into(), 1.0)],
        true,
        0.25,
        false,
    );
    assert!(!blocked.coarse.converged);
    assert!(blocked
        .holds
        .iter()
        .any(|d| matches!(d.code, DiagnosticCode::UnsupportedFeatureCombination { .. })));
}

#[test]
fn footing_two_lifted_corners_can_still_be_biaxial() {
    let rec = solve_rigid_footing_contact(
        2.0,
        2.0,
        SubgradeModulusKnM3(20_000.0),
        120.0,
        1.0,
        -60.0,
        0.0,
        0.0,
        0.45,
    );
    assert_eq!(rec.contact_state, ContactState::PartialContactBiaxial);
    assert!(rec.force_balance_err_kn < 1e-7);
    let invalid = solve_rigid_footing_contact(
        2.0,
        2.0,
        SubgradeModulusKnM3(0.0),
        120.0,
        1.0,
        -60.0,
        0.0,
        0.0,
        0.45,
    );
    assert_eq!(invalid.contact_state, ContactState::Indeterminate);
}

#[test]
fn sleeper_end_pins_balance_self_weight_without_soil_stiffness() {
    let spec = WinklerSleeperSpec {
        kind: SleeperKind::PedestalRc,
        length_m: 4.0,
        bearing_width_b_m: 1.0,
        concrete_e_kpa: 30_000_000.0,
        effective_ei_knm2: 20_000.0,
        unit_weight_kn_m3: 25.0,
        cross_section_area_m2: 0.2,
        subgrade_modulus: SubgradeModulusKnM3(0.0),
        seat_positions_m: Vec::new(),
        end_restraints: [true, true],
    };
    let result = solve_standalone_winkler_sleeper(&spec, &[], true, 4.0);
    assert!(result.converged);
    assert_eq!(result.settlement_m[0], 0.0);
    assert_eq!(result.settlement_m[1], 0.0);
    assert!(result
        .end_pin_reactions_up_kn
        .iter()
        .all(|value| (value - 10.0).abs() < 1e-9));
    assert!(result.force_balance_err_kn < 1e-9);
    assert!(result.moment_balance_err_knm < 1e-9);
    assert!((result.moment_min_knm + 10.0).abs() < 1e-9);
    assert!(result.moment_max_knm.abs() < 1e-9);
    assert!((result.max_moment_knm - 10.0).abs() < 1e-9);
    assert!((result.max_shear_kn - 10.0).abs() < 1e-9);
}
