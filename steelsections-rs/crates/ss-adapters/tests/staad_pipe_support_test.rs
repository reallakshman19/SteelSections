use ss_adapters::staad_exchange::parse_staad_std;
use ss_adapters::EngineMode;
use ss_ir::BeamFormulation;
use ss_solver::solve_linear_static;

/// Exact T-Post _PS-34105 excerpt from PS_Habur Steam MF_Rev02.std
const STEAM_MF_TPOST_STD: &str = r#"
STAAD SPACE
UNIT METER KN
JOINT COORDINATES
1 0 0.3 0; 2 0 1.3 0; 3 -0.25 1.3 0; 4 0.25 1.3 0;
MEMBER INCIDENCES
1 1 2; 2 3 2; 3 2 4;
DEFINE MATERIAL START
ISOTROPIC STEEL_275_NMM2
E 2.05e+08
POISSON 0.3
DENSITY 78
TYPE STEEL
STRENGTH FY 275000 FU 410000
END DEFINE MATERIAL
MEMBER PROPERTY EUROPEAN
1 TO 3 TABLE ST HE260A
CONSTANTS
BETA 90 MEMB 1
MATERIAL STEEL_275_NMM2 ALL
SUPPORTS
1 FIXED
DEFINE WIND LOAD
TYPE 1 WIND 1 WIND ON STRUCTURE
INT 1.352 1.832 HEIG 2 5
LOAD 3 DEAD LOADS DL
SELFWEIGHT Y -1
LOAD 10 THERMAL ANCHOR LOAD (TA)
JOINT LOAD
2 FX 5 FZ 80
LOAD 11 WIND LOAD +X
WIND LOAD X 1 TYPE 1 OPEN
JOINT LOAD
2 FX 1.4
LOAD COMB 210 1.2DL + 1.2TA + 1.2WLX
3 1.2 10 1.2 11 1.2
PERFORM ANALYSIS PRINT STATICS CHECK
FINISH
"#;

#[test]
fn witness_steam_mf_tpost_staad_parse_and_solve() {
    let decoded = parse_staad_std(
        STEAM_MF_TPOST_STD,
        BeamFormulation::Timoshenko,
        EngineMode::StaadImportReview,
    )
    .expect("parse STAAD .std");
    assert_eq!(decoded.model.joints.len(), 4);
    assert_eq!(decoded.model.segments.len(), 3);

    let out = solve_linear_static(&decoded.model, None).expect("solve T-post");

    // 1. Exact self-weight check: HE260A A = 86.82 cm^2, total L = 1.5 m, gamma = 78 kN/m^3 -> 1.015794 kN
    let ry_dl = out.primary_cases["3"].fixed_reactions[&1][1];
    assert!(
        (ry_dl - 1.015794).abs() < 1e-4,
        "Expected ~1.0158 kN, got {ry_dl:.6}"
    );

    // 2. Load 10 thermal anchor: FX=5, FZ=80 at h=1.0m above base -> Rx=-5, Rz=-80, Mx=-80, Mz=+5
    let r_ta = out.primary_cases["10"].fixed_reactions[&1];
    assert!((r_ta[0] + 5.0).abs() < 1e-8);
    assert!((r_ta[2] + 80.0).abs() < 1e-8);
    assert!((r_ta[3] + 80.0).abs() < 1e-8);
    assert!((r_ta[5] - 5.0).abs() < 1e-8);

    // 3. Load 11 OPEN wind: must exceed joint load 1.4 kN by structural wind on column 1
    let rx_wind = out.primary_cases["11"].fixed_reactions[&1][0];
    assert!(
        rx_wind < -1.65,
        "Expected structural OPEN wind + 1.4 kN pipe wind, got {rx_wind:.4}"
    );

    // 4. Linear combination 210 superposition check
    let ry_210 = out.combinations["210"].fixed_reactions[&1][1];
    assert!((ry_210 - 1.2 * ry_dl).abs() < 1e-8);
}

#[test]
fn witness_optional_all_pipe_support_std_directory() {
    // Set SS_PIPE_SUPPORT_DIR=/path/to/PipeSupport to parse & solve all 5 real .std fixtures in cargo test
    let Ok(dir) = std::env::var("SS_PIPE_SUPPORT_DIR") else {
        return;
    };
    for rel in [
        "PS_Habur Steam MF_Rev02.std",
        "Sleeper/SL_Habur RMS_Rev01.std",
        "PS_Habur RMS_Rev02_input Rev03.std",
        "PS_Habur Cooler Support_Rev03.std",
        "Pipe Support of  QSP - R8_for R5 stress input.STD",
    ] {
        let path = std::path::Path::new(&dir).join(rel);
        let text = std::fs::read_to_string(&path)
            .unwrap_or_else(|e| panic!("read {}: {e}", path.display()));
        let decoded = parse_staad_std(
            &text,
            BeamFormulation::Timoshenko,
            EngineMode::StaadImportReview,
        )
        .unwrap_or_else(|e| panic!("parse {rel}: {e}"));
        let out = solve_linear_static(&decoded.model, None)
            .unwrap_or_else(|e| panic!("solve {rel}: {e}"));
        assert!(!out.primary_cases.is_empty(), "{rel} solved 0 cases");
    }
}

#[test]
fn witness_staad_extensions_workbench_casing_and_anl_summary() {
    let std_ext = r#"
STAAD SPACE
UNIT METER KN
JOINT COORDINATES
1 0 0 0; 2 0 3 0;
MEMBER INCIDENCES
1 1 2
DEFINE MATERIAL START
ISOTROPIC S235
E 2.05e+08
POISSON 0.3
DENSITY 78.5
TYPE STEEL
END DEFINE MATERIAL
MEMBER PROPERTY EUROPEAN
1 TABLE ST L90X90X8
SUPPORTS
1 FIXED
DEFINE WIND LOAD
TYPE 1 WIND 1
INT 1.0 2.0 HEIG 2.0 5.0
LOAD 1 DL
MEMBER LOAD
1 TRAP GX 1.0 2.0 0.0 3.0
1 CMOM MZ 3.0 1.5
LOAD 2 WL
WIND LOAD X 1 TYPE 1 OPEN
LOAD 3 RPT
REPEAT LOAD
1 1.5 2 0.5
PARAMETER 1
CODE EN 1993-1-1:2005
TORSION 3 MEMB 1
SGR 0 MEMB 1
C1 1.25 MEMB 1
PERFORM ANALYSIS
FINISH
"#;
    let decoded = parse_staad_std(
        std_ext,
        ss_ir::BeamFormulation::Timoshenko,
        EngineMode::StaadImportReview,
    )
    .expect("parse extended staad");
    let sec = &decoded.model.sections[0];
    assert!(
        sec.axis_swapped,
        "Equal angle L90X90X8 should swap local Z to minor principal axis"
    );
    assert!((sec.iy_m4 - 43.057e-8).abs() < 1e-11);
    assert!((sec.iz_m4 - 170.264e-8).abs() < 1e-11);
    let ov = &decoded
        .context
        .design_meta
        .as_ref()
        .unwrap()
        .member_overrides[&1];
    assert_eq!(ov.torsion_mode, Some(3));
    assert_eq!(ov.sgr, Some(0));
    assert_eq!(ov.c1, Some(1.25));
    let out = solve_linear_static(&decoded.model, None).expect("solve extended staad");
    let r1 = out.primary_cases["1"].fixed_reactions[&1][0];
    let r2 = out.primary_cases["2"].fixed_reactions[&1][0];
    let r3 = out.primary_cases["3"].fixed_reactions[&1][0];
    assert!((r3 - (1.5 * r1 + 0.5 * r2)).abs() < 1e-8);

    let anl_sample = r#"
     TOTAL REACTION LOAD( KN METE ) SUMMARY (LOADING   1 )
     SUMMATION FORCE-X =       -1.23
     SUMMATION FORCE-Y =       45.67
     SUMMATION FORCE-Z =        0.89
    "#;
    let st = ss_adapters::staad_exchange::parse_staad_anl_statics(anl_sample);
    assert_eq!(
        st.reaction_sums_by_case.get("1"),
        Some(&[-1.23, 45.67, 0.89])
    );

    let wb_ok = br#"{"schema":"workbench-v2","formulation":"Timoshenko","analysis_mode":"PDelta","mode":"WorkbenchV2","joints":[{"id":"1","x":0,"y":0,"z":0},{"id":"2","x":2,"y":0,"z":0}],"materials":[{"id":"m1","name":"S275","e_kpa":205000000,"nu":0.3,"unit_weight_kn_m3":78.5}],"sections":[{"id":"s1","designation":"HE200A","ax_m2":5.38e-3,"ay_m2":1.81e-3,"az_m2":3.9e-3,"ix_m4":2.1e-7,"iy_m4":1.336e-5,"iz_m4":3.692e-5,"depth_y_m":0.19,"width_z_m":0.20}],"members":[{"id":"1","node_i":"1","node_j":"2","material_id":"m1","section_id":"s1"}],"supports":[{"joint_id":"1","fixed":[true,true,true,true,true,true]}],"primary_loads":[{"id":"L1","joint_loads":[{"joint_id":"2","wrench":[0,-10,0,0,0,0]}]}]}"#;
    let d_wb = ss_adapters::decode_payload(wb_ok).expect("workbench pascal case");
    assert_eq!(d_wb.model.formulation, ss_ir::BeamFormulation::Timoshenko);
    assert_eq!(
        d_wb.model.analysis_mode,
        ss_ir::AnalysisMode::PDeltaSmallRotation
    );

    let wb_bad = br#"{"schema":"workbench-v2","formulation":"UnknownBeam","joints":[],"materials":[],"sections":[],"members":[],"supports":[]}"#;
    assert!(ss_adapters::decode_payload(wb_bad).is_err());
}

#[test]
fn witness_staad_export_and_lossless_roundtrip() {
    use ss_adapters::staad_exchange::compute_model_input_metrics;
    use ss_adapters::staad_export::{export_staad_std, StaadExportOptions};

    let pris_std = r#"
STAAD SPACE
UNIT METER KN
JOINT COORDINATES
1 0 0 0; 2 2 0 0; 3 2 3 0;
MEMBER INCIDENCES
1 1 2; 2 2 3;
DEFINE MATERIAL START
ISOTROPIC S275
E 2.05e+08
POISSON 0.3
DENSITY 78.5
TYPE STEEL
STRENGTH FY 275000 FU 410000
END DEFINE MATERIAL
MEMBER PROPERTY
1 2 PRIS AX 5.38e-3 AY 1.81e-3 AZ 3.9e-3 IX 2.1e-7 IY 1.336e-5 IZ 3.692e-5 YD 0.19 ZD 0.20
CONSTANTS
BETA 90 MEMB 2
MATERIAL S275 ALL
SUPPORTS
1 FIXED
3 FIXED BUT FZ KFX 2500.0
MEMBER RELEASE
2 START MY MZ
LOAD 1 DEAD
SELFWEIGHT Y -1
MEMBER LOAD
1 CON GY -12.0 0.75
1 TRAP GY -2.0 -5.0 0.0 2.0
2 TOR 1.25 0.0 3.0
LOAD COMB 201 ULS
1 1.35
PERFORM ANALYSIS
FINISH
"#;

    for src in [STEAM_MF_TPOST_STD, pris_std] {
        let d1 = parse_staad_std(
            src,
            BeamFormulation::Timoshenko,
            EngineMode::StaadImportReview,
        )
        .expect("parse source");
        let m1 = compute_model_input_metrics(&d1);
        let o1 = solve_linear_static(&d1.model, None).expect("solve orig");

        let exp = export_staad_std(&d1, &StaadExportOptions::default()).expect("export std");
        assert!(
            exp.std_text.lines().all(|l| l.len() <= 79),
            "Line exceeds 79 cols in exported STAAD"
        );

        let d2 = parse_staad_std(
            &exp.std_text,
            BeamFormulation::Timoshenko,
            EngineMode::StaadImportReview,
        )
        .expect("re-parse exported std");
        let m2 = compute_model_input_metrics(&d2);
        let o2 = solve_linear_static(&d2.model, None).expect("solve rt");

        assert!((m1.steel_takeoff_total_kn - m2.steel_takeoff_total_kn).abs() < 1e-10);
        for (cid, w1) in &m1.applied_wrenches_by_case {
            let w2 = &m2.applied_wrenches_by_case[cid];
            for (k, (a, b)) in w1.iter().zip(w2.iter()).enumerate() {
                assert!((a - b).abs() < 1e-9, "case {cid}[{k}] mismatch");
            }
        }
        for (cid, c1) in &o1.primary_cases {
            let c2 = &o2.primary_cases[cid];
            for (jid, u1) in &c1.joint_displacements {
                let u2 = &c2.joint_displacements[jid];
                for (k, (a, b)) in u1.iter().zip(u2.iter()).enumerate() {
                    assert!((a - b).abs() < 1e-10, "disp {cid}/{jid}[{k}]");
                }
            }
        }
    }

    if let Ok(dir) = std::env::var("SS_PIPE_SUPPORT_DIR") {
        for rel in [
            "PS_Habur Steam MF_Rev02.std",
            "Sleeper/SL_Habur RMS_Rev01.std",
            "PS_Habur RMS_Rev02_input Rev03.std",
            "PS_Habur Cooler Support_Rev03.std",
            "Pipe Support of  QSP - R8_for R5 stress input.STD",
        ] {
            let path = std::path::Path::new(&dir).join(rel);
            let text = std::fs::read_to_string(&path).unwrap();
            let d1 = parse_staad_std(
                &text,
                BeamFormulation::Timoshenko,
                EngineMode::StaadImportReview,
            )
            .unwrap();
            let m1 = compute_model_input_metrics(&d1);
            let o1 = solve_linear_static(&d1.model, None).unwrap();
            let exp = export_staad_std(&d1, &StaadExportOptions::default()).unwrap();
            let d2 = parse_staad_std(
                &exp.std_text,
                BeamFormulation::Timoshenko,
                EngineMode::StaadImportReview,
            )
            .unwrap();
            let m2 = compute_model_input_metrics(&d2);
            let o2 = solve_linear_static(&d2.model, None).unwrap();
            assert!(
                (m1.steel_takeoff_total_kn - m2.steel_takeoff_total_kn).abs() < 1e-8,
                "{rel} takeoff mismatch"
            );
            for (cid, w1) in &m1.applied_wrenches_by_case {
                let w2 = &m2.applied_wrenches_by_case[cid];
                for (k, (a, b)) in w1.iter().zip(w2.iter()).enumerate() {
                    assert!((a - b).abs() < 1e-7, "{rel} applied wrench {cid}[{k}]");
                }
            }
            for (cid, c1) in &o1.combinations {
                let c2 = &o2.combinations[cid];
                for (jid, u1) in &c1.joint_displacements {
                    let u2 = &c2.joint_displacements[jid];
                    for (k, (a, b)) in u1.iter().zip(u2.iter()).enumerate() {
                        assert!((a - b).abs() < 1e-8, "{rel} comb disp {cid}/{jid}[{k}]");
                    }
                }
            }
        }
    }
}

#[test]
fn rejects_unsupported_staad_analysis_and_loads() {
    for (command, error) in [
        ("PDELTA 15 ANALYSIS", "analysis command"),
        ("SELFWEIGHT X -1", "self-weight command"),
        ("TEMPERATURE LOAD", "load command"),
        ("UBC LOAD X 1", "zero importance factor"),
    ] {
        let text = format!("STAAD SPACE\nLOAD 1\n{command}\nFINISH\n");
        let result = parse_staad_std(
            &text,
            BeamFormulation::Timoshenko,
            EngineMode::StaadImportReview,
        );
        let Err(actual) = result else {
            panic!("unsupported STAAD command was accepted: {command}");
        };
        assert!(actual.to_string().contains(error));
    }
}
