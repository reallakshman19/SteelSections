use ss_adapters::{decode_payload, EngineMode};
use ss_ir::*;
use ss_session::{CodeCheckRequest, EngineSession, SessionError, SolveOptions, StepStatus};

#[test]
fn session_pdelta_and_buckling_and_sls_interior_deflection() {
    // 1. Verify PDeltaSmallRotation runs end-to-end through EngineSession
    let pdelta_json = serde_json::json!({
        "schema": "workbench-v2",
        "formulation": "euler_bernoulli",
        "analysis_mode": "PDelta",
        "mode": "WorkbenchV2",
        "joints": [
            { "id": "1", "x": 0.0, "y": 0.0, "z": 0.0 },
            { "id": "2", "x": 0.0, "y": 5.0, "z": 0.0 }
        ],
        "materials": [{
            "id": "m1", "name": "S275", "e_kpa": 2.0e8, "nu": 0.3, "unit_weight_kn_m3": 78.5,
            "fy_kpa": 275000.0, "fu_kpa": 410000.0
        }],
        "sections": [{
            "id": "s1", "designation": "COL", "ax_m2": 1.0e-2,
            "ix_m4": 1.5e-4, "iy_m4": 1.0e-4, "iz_m4": 1.0e-4,
            "depth_y_m": 0.2, "width_z_m": 0.2
        }],
        "members": [{ "id": "1", "node_i": "1", "node_j": "2", "material_id": "m1", "section_id": "s1" }],
        "supports": [{ "joint_id": "1", "fixed": [true, true, true, true, true, true] }],
        "primary_loads": [
            { "id": "LC1", "joint_loads": [{ "joint_id": "2", "wrench": [10.0, -600.0, 0.0, 0.0, 0.0, 0.0] }] }
        ],
        "load_combinations": [
            { "id": "C1", "group": "ULS", "factors": [["LC1", 1.0]] }
        ]
    });
    let mut sess = EngineSession::new();
    let dec = decode_payload(pdelta_json.to_string().as_bytes()).unwrap();
    assert_eq!(dec.model.analysis_mode, AnalysisMode::PDeltaSmallRotation);
    let comp = sess.validate_and_compile(dec, 1);
    assert!(!comp.has_blocking_error, "diags: {:?}", comp.diagnostics);
    let sid = sess
        .begin_solve(comp.compiled_id, SolveOptions::default())
        .unwrap();
    let summary = loop {
        match sess.step_solve(sid, usize::MAX).unwrap() {
            StepStatus::Completed(s) => break s,
            StepStatus::InProgress { .. } => continue,
            StepStatus::Cancelled => panic!("cancelled"),
        }
    };
    // Exact amplified P-Delta tip displacement (~0.02978 m vs first-order 0.02083 m)
    assert!(
        summary.max_disp_m > 0.0290 && summary.max_disp_m < 0.0305,
        "got {}",
        summary.max_disp_m
    );

    // 2. Verify ElasticBuckling mode produces coarse/fine eigenvalue receipts in EngineSession & VerifiedExport
    let mut buck_json = pdelta_json;
    buck_json["analysis_mode"] = serde_json::json!("buckling");
    let dec_b = decode_payload(buck_json.to_string().as_bytes()).unwrap();
    let comp_b = sess.validate_and_compile(dec_b, 2);
    let sid_b = sess
        .begin_solve(comp_b.compiled_id, SolveOptions::default())
        .unwrap();
    let sum_b = loop {
        match sess.step_solve(sid_b, usize::MAX).unwrap() {
            StepStatus::Completed(s) => break s,
            StepStatus::InProgress { .. } => continue,
            StepStatus::Cancelled => panic!("cancelled"),
        }
    };
    let bmap = sum_b.buckling_by_case.expect("buckling receipt missing");
    match &bmap["C1"].fine {
        ss_solver::buckling::BucklingStatus::Converged(modes) => {
            assert!(
                (modes[0].lambda_cr - 3.2899).abs() < 0.05,
                "got {}",
                modes[0].lambda_cr
            );
        }
        other => panic!("Expected Converged buckling, got {other:?}"),
    }
    let exported = sess.export_verified_bundle(sid_b).unwrap();
    let parsed: ss_session::CompatibleExportBundle =
        serde_json::from_slice(&exported.bytes).unwrap();
    assert!(parsed.buckling_by_case.is_some());

    // 3. Verify SLS checks capture interior midspan UDL sag (not just end nodes at zero deflection!)
    let sls_std = r#"
STAAD SPACE
UNIT METER KN
JOINT COORDINATES
1 0 0 0; 2 4 0 0;
MEMBER INCIDENCES
1 1 2
DEFINE MATERIAL START
ISOTROPIC S275
E 2.05e+08
POISSON 0.3
DENSITY 78
TYPE STEEL
STRENGTH FY 275000 FU 410000
END DEFINE MATERIAL
MEMBER PROPERTY EUROPEAN
1 TABLE ST HE160A
SUPPORTS
1 PINNED
2 FIXED BUT FX MZ MY
LOAD 1 LIVE
MEMBER LOAD
1 UNI GY -20.0
LOAD COMB 101 SLS
1 1.0
PARAMETER 1
CODE EN 1993-1-1:2005
DFF 360 MEMB 1
DJ1 1 MEMB 1
DJ2 2 MEMB 1
LOAD LIST 101
PERFORM ANALYSIS
FINISH
"#;
    let dec_s = ss_adapters::staad_exchange::parse_staad_std(
        sls_std,
        BeamFormulation::Timoshenko,
        EngineMode::StaadImportReview,
    )
    .unwrap();
    let comp_s = sess.validate_and_compile(dec_s, 3);
    let sid_s = sess
        .begin_solve(comp_s.compiled_id, SolveOptions::default())
        .unwrap();
    loop {
        if let StepStatus::Completed(_) = sess.step_solve(sid_s, usize::MAX).unwrap() {
            break;
        }
    }
    let req = CodeCheckRequest {
        sls_case_ids: vec!["101".into()],
        ..Default::default()
    };
    let chk = sess.run_code_checks(sid_s, &req).unwrap();
    let unknown_uls = CodeCheckRequest {
        uls_case_ids: vec!["undefined".into()],
        ..Default::default()
    };
    assert!(matches!(
        sess.run_code_checks(sid_s, &unknown_uls),
        Err(SessionError::UnknownCase(id)) if id == "undefined"
    ));
    let unknown_sls = CodeCheckRequest {
        sls_case_ids: vec!["undefined".into(), "101".into()],
        ..Default::default()
    };
    assert!(matches!(
        sess.run_code_checks(sid_s, &unknown_sls),
        Err(SessionError::UnknownCase(id)) if id == "undefined"
    ));
    assert!(matches!(
        sess.query_member_stations(sid_s, &[999], &[], 14),
        Err(SessionError::UnknownSegment(999))
    ));
    assert_eq!(chk.serviceability_receipts.len(), 1);
    let sls = &chk.serviceability_receipts[0];
    // Simply supported 4m beam under 20 kN/m: ~19.44 mm bending + ~0.56 mm shear = ~20.0 mm!
    assert!(
        (sls.max_deflection_mm - 20.0).abs() < 1.0,
        "Expected ~20.0 mm midspan sag, got {:.4}",
        sls.max_deflection_mm
    );
}

#[test]
fn fixed_frame_cached_topology_allows_pdelta_and_holds_buckling() {
    let payload = serde_json::json!({
        "schema": "workbench-v2",
        "formulation": "euler_bernoulli",
        "joints": [
            { "id": "1", "x": 0, "y": 0, "z": 0 },
            { "id": "2", "x": 2, "y": 0, "z": 0 }
        ],
        "materials": [{ "id": "m", "name": "S275", "e_kpa": 2e8, "nu": 0.3, "unit_weight_kn_m3": 78.5 }],
        "sections": [{ "id": "s", "designation": "Beam", "ax_m2": 0.01, "ix_m4": 1e-4,
                       "iy_m4": 1e-4, "iz_m4": 1e-4, "depth_y_m": 0.2, "width_z_m": 0.2 }],
        "members": [{ "id": "1", "node_i": "1", "node_j": "2", "material_id": "m", "section_id": "s" }],
        "supports": [
            { "joint_id": "1", "fixed": [true, true, true, true, true, true] },
            { "joint_id": "2", "fixed": [true, true, true, true, true, true] }
        ],
        "primary_loads": [{ "id": "LC1", "joint_loads": [{ "joint_id": "2", "wrench": [0, -10, 0, 0, 0, 0] }] }]
    }).to_string();
    let mut session = EngineSession::new();
    let linear = decode_payload(payload.as_bytes()).unwrap();
    let receipt = session.validate_and_compile(linear, 1);
    assert!(!receipt.has_blocking_error, "{:?}", receipt.diagnostics);
    assert_eq!(receipt.timings.n_free_dofs, 0);

    let mut pdelta = decode_payload(payload.as_bytes()).unwrap();
    pdelta.model.analysis_mode = AnalysisMode::PDeltaSmallRotation;
    let compiled = session.validate_and_compile(pdelta, 2);
    assert!(compiled.timings.topology_cache_hit);
    assert!(!compiled.has_blocking_error, "{:?}", compiled.diagnostics);
    let solve = session
        .begin_solve(compiled.compiled_id, SolveOptions::default())
        .unwrap();
    let result = loop {
        match session.step_solve(solve, usize::MAX).unwrap() {
            StepStatus::Completed(result) => break result,
            StepStatus::InProgress { .. } => continue,
            StepStatus::Cancelled => panic!("Fully restrained P-Delta case cancelled"),
        }
    };
    assert_eq!(result.max_disp_m, 0.0);
    assert_eq!(result.max_reaction_kn, 10.0);

    let mut buckling = decode_payload(payload.as_bytes()).unwrap();
    buckling.model.analysis_mode = AnalysisMode::ElasticBuckling;
    let rejected = session.validate_and_compile(buckling, 3);
    assert!(rejected.timings.topology_cache_hit);
    assert!(rejected.has_blocking_error);
}
