use ss_checks::aisc360::*;
use ss_checks::bs5950::*;
use ss_checks::ec3::*;
use ss_checks::invariant::*;
use ss_checks::serviceability::evaluate_span_serviceability;
use ss_checks::AiscMethod;
use ss_ir::SectionEligibility;
use std::collections::BTreeMap;

fn he220a_profile() -> SteelProfileGeometry {
    SteelProfileGeometry {
        section_id: 1,
        designation: "HE220A".into(),
        family: ShapeFamily::RolledIH,
        eligibility: SectionEligibility::FullCodeQualified,
        axis_swapped: false,
        h_m: 0.210,
        b_m: 0.220,
        tw_m: 0.007,
        tf_m: 0.011,
        r_m: 0.018,
        a_m2: 6.43e-3,
        i_maj_m4: 5.410e-5,
        i_min_m4: 1.955e-5,
        w_el_maj_m3: 5.152e-4,
        w_el_min_m3: 1.777e-4,
        w_pl_maj_m3: 5.685e-4,
        w_pl_min_m3: 2.706e-4,
        it_m4: 2.846e-7,
        iw_m6: 1.933e-7,
        bs_u_factor: Some(0.875),
        bs_x_index: Some(19.1),
    }
}

#[test]
fn witness_ec3_root_radius_av_and_dynamic_classification() {
    let p = he220a_profile();
    let cache = build_ec3_member_cache(
        p.clone(),
        2.05e8,
        2.05e8 / 2.6,
        275_000.0,
        3.0,
        3.0,
        3.0,
        Ec3Config::default(),
    );
    assert!((cache.av_maj_m2 - 2.063e-3).abs() < 1e-6);
    assert_eq!(classify_ec3_table_5_2(&cache, 0.0, 100.0), 1);

    let mut slender = p;
    slender.h_m = 0.600;
    slender.tw_m = 0.004;
    slender.r_m = 0.0;
    let c_slender = build_ec3_member_cache(
        slender,
        2.05e8,
        2.05e8 / 2.6,
        275_000.0,
        3.0,
        3.0,
        3.0,
        Ec3Config::default(),
    );
    let out = eval_ec3_station(
        &c_slender,
        &CaseMomentGradient::default(),
        -200.0,
        0.0,
        0.0,
        0.0,
        0.0,
        10.0,
        1.0,
    );
    assert_eq!(out.section_class, 4);
    assert_eq!(out.status, CheckStatus::Hold);
}

#[test]
fn witness_bs5950_table9_perry_robertson_and_mlt() {
    assert!((bs5950_table9_py_kpa(BsSteelGrade::S275, 11.0) - 275_000.0).abs() < 1e-6);
    assert!((bs5950_table9_py_kpa(BsSteelGrade::S275, 22.0) - 265_000.0).abs() < 1e-6);
    let pc_mpa =
        bs5950_perry_robertson_pc_kpa(80.0, 205_000_000.0, 275_000.0, BsStrutCurve::B) / 1000.0;
    assert!((pc_mpa - 181.39).abs() < 0.5);
    assert!((bs5950_table18_mlt(50.0, 0.0, -50.0, 100.0, false) - 0.44).abs() < 1e-9);
}

#[test]
fn witness_aisc360_lrfd_and_asd_consistency() {
    let p = he220a_profile();
    let lrfd = build_aisc_member_cache(
        p.clone(),
        2.0e8,
        345_000.0,
        3.5,
        3.5,
        3.5,
        false,
        AiscMethod::Lrfd,
    );
    let asd = build_aisc_member_cache(p, 2.0e8, 345_000.0, 3.5, 3.5, 3.5, false, AiscMethod::Asd);

    // Exact LRFD / ASD ratio for phi=0.90, Omega=1.67 is 0.90 * 1.67 = 1.503
    assert!((lrfd.pc_avail_kn / asd.pc_avail_kn - 1.503).abs() < 1e-6);
    let u_lrfd = eval_aisc_station(&lrfd, 1.0, -300.0, 20.0, 0.0, 0.0, 10.0, 70.0, 1.0);
    let u_asd = eval_aisc_station(&asd, 1.0, -200.0, 13.3, 0.0, 0.0, 6.65, 46.5, 1.0);
    assert_eq!(u_lrfd.status, CheckStatus::Pass);
    assert_eq!(u_asd.status, CheckStatus::Pass);
    assert!((u_lrfd.utilization - u_asd.utilization).abs() < 0.02);
}

#[test]
fn witness_sls_cantilever_vs_chord_deflection() {
    let mut coords = BTreeMap::new();
    coords.insert(1, [0.0, 0.0, 0.0]);
    coords.insert(2, [4.0, 0.0, 0.0]);
    let mut j_disps = BTreeMap::new();
    j_disps.insert(1, [0.0, -0.002, 0.0, 0.0, 0.0, 0.0]); // 2 mm uniform settlement
    j_disps.insert(2, [0.0, -0.002, 0.0, 0.0, 0.0, 0.0]);
    let stations = vec![(0.5, [0.0, -0.012, 0.0])]; // 10 mm relative sag at midspan

    let rec = evaluate_span_serviceability(
        1,
        false,
        4.0,
        360.0,
        1,
        2,
        &coords,
        &[("SLS1", &j_disps, &stations)],
    );
    assert!((rec.max_deflection_mm - 10.0).abs() < 1e-6); // Uniform 2mm settlement subtracted by chord!
    assert!((rec.allowable_deflection_mm - (4000.0 / 360.0)).abs() < 1e-6);
    assert_eq!(rec.status, CheckStatus::Pass);
}
