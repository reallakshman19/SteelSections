use clap::{Parser, Subcommand};
use serde::Serialize;
use ss_ir::*;
use ss_session::{
    CodeCheckRequest, CompatibleExportBundle, EngineSession, ExportedCase, SolveOptions, StepStatus,
};
use ss_solver::solve_linear_static;
use std::collections::BTreeMap;
use std::fs;
use std::path::PathBuf;
use std::process::ExitCode;

#[derive(Parser)]
#[command(
    name = "ss-cli",
    about = "SteelSections Rust solver CLI, closed-form witness & parity diff"
)]
struct Cli {
    #[command(subcommand)]
    cmd: Command,
}

#[derive(Subcommand)]
enum Command {
    Solve {
        #[arg(long)]
        input: PathBuf,
        #[arg(long)]
        out: PathBuf,
        #[arg(long, default_value_t = true)]
        export_full: bool,
    },
    VerifyRefs {
        #[arg(long)]
        report_out: Option<PathBuf>,
    },
    /// Directly ingest a STAAD .std deck, solve all cases, run bulk 14-station EC3/SLS checks & optional .anl audit
    StaadAudit {
        #[arg(long)]
        std_file: PathBuf,
        #[arg(long)]
        anl_file: Option<PathBuf>,
        #[arg(long)]
        out: PathBuf,
    },
    /// Export any supported model (.std or workbench-v2/ss-ir JSON) to STAAD .std syntax
    StaadExport {
        #[arg(long)]
        input: PathBuf,
        #[arg(long)]
        out_std: PathBuf,
        #[arg(long)]
        report_out: Option<PathBuf>,
    },
    /// Validate lossless .std -> IR -> .std' -> IR -> solve round-trip across input, solver, EC3, and SLS
    StaadRoundtrip {
        #[arg(long)]
        std_file: PathBuf,
        #[arg(long)]
        out_std: Option<PathBuf>,
        #[arg(long)]
        report_out: PathBuf,
    },
    ParityDiff {
        #[arg(long)]
        baseline: PathBuf,
        #[arg(long)]
        candidate: PathBuf,
        #[arg(long, default_value = "backend", value_parser = ["backend", "wasm"])]
        profile: String,
        #[arg(long)]
        report_out: PathBuf,
    },
}

#[derive(Serialize)]
struct WitnessResult {
    name: &'static str,
    passed: bool,
    max_abs_err: f64,
    detail: String,
}

#[derive(Serialize)]
struct DiffViolation {
    entity: String,
    ref_val: f64,
    cand_val: f64,
    abs_err: f64,
    rel_err: f64,
    sign_flip: bool,
}

#[derive(Serialize)]
struct ParityDiffReport {
    profile: String,
    passed: bool,
    checked_scalars: usize,
    violations: Vec<DiffViolation>,
}

fn main() -> ExitCode {
    match Cli::parse().cmd {
        Command::Solve {
            input,
            out,
            export_full,
        } => run_solve(input, out, export_full),
        Command::VerifyRefs { report_out } => run_verify_refs(report_out),
        Command::StaadAudit {
            std_file,
            anl_file,
            out,
        } => run_staad_audit(std_file, anl_file, out),
        Command::StaadExport {
            input,
            out_std,
            report_out,
        } => run_staad_export(input, out_std, report_out),
        Command::StaadRoundtrip {
            std_file,
            out_std,
            report_out,
        } => run_staad_roundtrip(std_file, out_std, report_out),
        Command::ParityDiff {
            baseline,
            candidate,
            profile,
            report_out,
        } => run_parity_diff(baseline, candidate, &profile, report_out),
    }
}

fn run_solve(input: PathBuf, out: PathBuf, export_full: bool) -> ExitCode {
    let bytes = match fs::read(&input) {
        Ok(b) => b,
        Err(e) => {
            eprintln!("Read error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let decoded = match ss_adapters::decode_payload(&bytes) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("Decode error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let mut session = EngineSession::new();
    let comp = session.validate_and_compile(decoded, 1);
    if comp.has_blocking_error {
        eprintln!("Compile blocked: {:?}", comp.diagnostics);
        let _ = fs::write(&out, serde_json::to_vec_pretty(&comp).unwrap_or_default());
        return ExitCode::FAILURE;
    }
    let sid = match session.begin_solve(comp.compiled_id, SolveOptions::default()) {
        Ok(id) => id,
        Err(e) => {
            eprintln!("Begin solve error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let summary = loop {
        match session.step_solve(sid, usize::MAX) {
            Ok(StepStatus::Completed(s)) => break s,
            Ok(StepStatus::InProgress { .. }) => continue,
            Ok(StepStatus::Cancelled) => {
                eprintln!("Cancelled");
                return ExitCode::FAILURE;
            }
            Err(e) => {
                eprintln!("Solve error: {e}");
                return ExitCode::FAILURE;
            }
        }
    };
    if export_full {
        match session.export_verified_bundle(sid) {
            Ok(bundle) => {
                if let Err(e) = fs::write(&out, &bundle.bytes) {
                    eprintln!("Write error: {e}");
                    return ExitCode::FAILURE;
                }
                println!("Solved {} primary + {} comb cases in {:.2} ms | export {} bytes ({:.2} ms) | blake3={}",
                    summary.solved_primary_count, summary.solved_combination_count,
                    summary.timings.solve_and_recover, bundle.bytes.len(), bundle.encode_ms, bundle.blake3_hex);
            }
            Err(e) => {
                eprintln!("Export error: {e}");
                return ExitCode::FAILURE;
            }
        }
    } else {
        let _ = fs::write(
            &out,
            serde_json::to_vec_pretty(&summary).unwrap_or_default(),
        );
    }
    ExitCode::SUCCESS
}

fn run_verify_refs(report_out: Option<PathBuf>) -> ExitCode {
    let results = vec![
        witness_timoshenko_cantilever(),
        witness_eccentric_port_wrench(),
    ];
    let all_ok = results.iter().all(|r| r.passed);
    let text = serde_json::to_string_pretty(
        &serde_json::json!({ "passed": all_ok, "witnesses": results }),
    )
    .unwrap();
    if let Some(p) = report_out {
        if let Some(parent) = p.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let _ = fs::write(&p, &text);
    }
    println!("{text}");
    if all_ok {
        ExitCode::SUCCESS
    } else {
        ExitCode::FAILURE
    }
}

fn witness_timoshenko_cantilever() -> WitnessResult {
    let (e, nu) = (2.05e8, 0.3);
    let g = e / (2.0 * (1.0 + nu));
    let (l, p, iz, ay) = (0.60, 50.0, 3.692e-5, 1.81e-3);
    let mut jw = BTreeMap::new();
    jw.insert(2, [0.0, -p, 0.0, 0.0, 0.0, 0.0]);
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
    let model = StructuralModel {
        formulation: BeamFormulation::Timoshenko,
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
                coords_m: [l, 0.0, 0.0],
                source_ref: None,
            },
        ],
        ports: vec![],
        materials: vec![MaterialSpec {
            id: 1,
            name: "S275".into(),
            e_kpa: e,
            nu,
            g_kpa: g,
            unit_weight_kn_m3: 78.0,
            fy_kpa: Some(275_000.0),
            fu_kpa: Some(410_000.0),
            provenance: "ref".into(),
        }],
        sections: vec![SectionSpec {
            id: 1,
            designation: "HE200A".into(),
            catalog_provenance: "ref".into(),
            eligibility: SectionEligibility::FullCodeQualified,
            axis_swapped: false,
            ax_m2: 5.38e-3,
            ay_m2: Some(ay),
            az_m2: Some(3.9e-3),
            ix_m4: 2.1e-7,
            iy_m4: 1.336e-5,
            iz_m4: iz,
            depth_y_m: 0.19,
            width_z_m: 0.20,
            root_radius_m: Some(0.018),
        }],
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
    let uy_got = out.primary_cases["LC1"].joint_displacements[&2][1];
    let uy_exact = -p * l.powi(3) / (3.0 * e * iz) - p * l / (g * ay);
    let err = (uy_got - uy_exact).abs();
    WitnessResult {
        name: "short_timoshenko_cantilever",
        passed: err < 1e-12,
        max_abs_err: err,
        detail: format!("got={uy_got:.12e}, exact={uy_exact:.12e}"),
    }
}

fn witness_eccentric_port_wrench() -> WitnessResult {
    let mut pw = BTreeMap::new();
    pw.insert(10, [0.0, -10.0, 0.0, 0.0, 0.0, 0.0]);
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
            id: 10,
            host_joint: 2,
            datum_coords_m: [0.5, 2.0, 0.3],
            independent_of_coincident_joints: true,
        }],
        materials: vec![MaterialSpec {
            id: 1,
            name: "S275".into(),
            e_kpa: 2.05e8,
            nu: 0.3,
            g_kpa: 2.05e8 / 2.6,
            unit_weight_kn_m3: 78.0,
            fy_kpa: None,
            fu_kpa: None,
            provenance: "ref".into(),
        }],
        sections: vec![SectionSpec {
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
        }],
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
    let r = out.primary_cases["PIPE"].fixed_reactions[&1];
    let err = (r[1] - 10.0)
        .abs()
        .max((r[3] + 3.0).abs())
        .max((r[5] - 5.0).abs());
    WitnessResult {
        name: "eccentric_port_single_wrench",
        passed: err < 1e-10,
        max_abs_err: err,
        detail: format!("Ry={:.6}, Mx={:.6}, Mz={:.6}", r[1], r[3], r[5]),
    }
}

fn run_parity_diff(
    baseline_path: PathBuf,
    candidate_path: PathBuf,
    profile: &str,
    report_out: PathBuf,
) -> ExitCode {
    let read_bundle = |path: &PathBuf| -> Result<CompatibleExportBundle, String> {
        let bytes = fs::read(path).map_err(|e| format!("Read {}: {e}", path.display()))?;
        serde_json::from_slice(&bytes).map_err(|e| format!("Parse {}: {e}", path.display()))
    };
    let (base, cand) = match (read_bundle(&baseline_path), read_bundle(&candidate_path)) {
        (Ok(base), Ok(cand)) => (base, cand),
        (Err(e), _) | (_, Err(e)) => {
            eprintln!("{e}");
            return ExitCode::FAILURE;
        }
    };
    let (rtol, abs_floor) = match profile {
        "wasm" => (1e-11, 1e-12),
        _ => (1e-6, 1e-9),
    };
    let (mut checked, mut violations) = (0usize, Vec::new());

    let mut diff_case_map =
        |scope: &str, bm: &BTreeMap<String, ExportedCase>, cm: &BTreeMap<String, ExportedCase>| {
            for cid in cm.keys().filter(|cid| !bm.contains_key(*cid)) {
                violations.push(presence_difference(
                    format!("{scope}:{cid} unexpected"),
                    false,
                ));
            }
            for (cid, bc) in bm {
                let Some(cc) = cm.get(cid) else {
                    violations.push(presence_difference(format!("{scope}:{cid} missing"), true));
                    continue;
                };
                if bc.case_id != *cid
                    || cc.case_id != *cid
                    || bc.is_explicit_zero != cc.is_explicit_zero
                {
                    violations.push(presence_difference(
                        format!("{scope}:{cid} metadata mismatch"),
                        true,
                    ));
                }
                diff_vec_map(
                    &format!("{scope}:{cid}:disp"),
                    &bc.joint_displacements,
                    &cc.joint_displacements,
                    rtol,
                    abs_floor,
                    &mut checked,
                    &mut violations,
                );
                diff_vec_map(
                    &format!("{scope}:{cid}:fixed_rx"),
                    &bc.fixed_reactions,
                    &cc.fixed_reactions,
                    rtol,
                    abs_floor,
                    &mut checked,
                    &mut violations,
                );
                diff_vec_map(
                    &format!("{scope}:{cid}:prescribed_rx"),
                    &bc.prescribed_reactions,
                    &cc.prescribed_reactions,
                    rtol,
                    abs_floor,
                    &mut checked,
                    &mut violations,
                );
                diff_vec_map(
                    &format!("{scope}:{cid}:spring_rx"),
                    &bc.spring_reactions,
                    &cc.spring_reactions,
                    rtol,
                    abs_floor,
                    &mut checked,
                    &mut violations,
                );
                diff_vec_map(
                    &format!("{scope}:{cid}:end_f"),
                    &bc.segment_end_forces_local,
                    &cc.segment_end_forces_local,
                    rtol,
                    abs_floor,
                    &mut checked,
                    &mut violations,
                );
            }
        };
    diff_case_map("primary", &base.primary_cases, &cand.primary_cases);
    diff_case_map("comb", &base.combinations, &cand.combinations);

    if checked == 0 {
        violations.push(presence_difference(
            "no numerical results compared".into(),
            true,
        ));
    }
    let passed = violations.is_empty();
    let report = ParityDiffReport {
        profile: profile.to_string(),
        passed,
        checked_scalars: checked,
        violations,
    };
    if let Err(e) = (|| -> std::io::Result<()> {
        if let Some(parent) = report_out.parent().filter(|p| !p.as_os_str().is_empty()) {
            fs::create_dir_all(parent)?;
        }
        fs::write(&report_out, serde_json::to_vec_pretty(&report)?)
    })() {
        eprintln!("Write parity report: {e}");
        return ExitCode::FAILURE;
    }
    println!(
        "parity-diff ({profile}): passed={passed} checked={checked} violations={}",
        report.violations.len()
    );
    if passed {
        ExitCode::SUCCESS
    } else {
        ExitCode::FAILURE
    }
}

fn presence_difference(entity: String, missing: bool) -> DiffViolation {
    DiffViolation {
        entity,
        ref_val: if missing { 1.0 } else { 0.0 },
        cand_val: if missing { 0.0 } else { 1.0 },
        abs_err: 1.0,
        rel_err: 1.0,
        sign_flip: false,
    }
}

fn diff_vec_map<const N: usize>(
    prefix: &str,
    bm: &BTreeMap<String, [f64; N]>,
    cm: &BTreeMap<String, [f64; N]>,
    rtol: f64,
    abs_floor: f64,
    checked: &mut usize,
    violations: &mut Vec<DiffViolation>,
) {
    let mut peak = 0.0_f64;
    for arr in bm.values() {
        for &v in arr {
            peak = peak.max(v.abs());
        }
    }
    let band = abs_floor.max(peak * 1e-6);
    for k in cm.keys().filter(|key| !bm.contains_key(*key)) {
        violations.push(presence_difference(
            format!("{prefix}:{k} unexpected"),
            false,
        ));
    }
    for (k, ba) in bm {
        let Some(ca) = cm.get(k) else {
            violations.push(presence_difference(format!("{prefix}:{k} missing"), true));
            continue;
        };
        for i in 0..N {
            *checked += 1;
            let (rv, cv) = (ba[i], ca[i]);
            let abs_err = (cv - rv).abs();
            if rv.abs() <= band && cv.abs() <= band {
                if abs_err > band {
                    violations.push(DiffViolation {
                        entity: format!("{prefix}:{k}[{i}]"),
                        ref_val: rv,
                        cand_val: cv,
                        abs_err,
                        rel_err: abs_err / band,
                        sign_flip: false,
                    });
                }
                continue;
            }
            let rel_err = abs_err / rv.abs().max(band);
            let sign_flip = rv.signum() != cv.signum();
            if rel_err > rtol || sign_flip {
                violations.push(DiffViolation {
                    entity: format!("{prefix}:{k}[{i}]"),
                    ref_val: rv,
                    cand_val: cv,
                    abs_err,
                    rel_err,
                    sign_flip,
                });
            }
        }
    }
}

fn run_staad_audit(std_file: PathBuf, anl_file: Option<PathBuf>, out: PathBuf) -> ExitCode {
    let text = match fs::read_to_string(&std_file) {
        Ok(t) => t,
        Err(e) => {
            eprintln!("Read .std error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let decoded = match ss_adapters::staad_exchange::parse_staad_std(
        &text,
        BeamFormulation::Timoshenko,
        ss_adapters::EngineMode::StaadImportReview,
    ) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("STAAD parse error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let input_metrics = ss_adapters::staad_exchange::compute_model_input_metrics(&decoded);
    let mut session = EngineSession::new();
    let comp = session.validate_and_compile(decoded, 1);
    if comp.has_blocking_error {
        eprintln!("Compile blocked: {:?}", comp.diagnostics);
        return ExitCode::FAILURE;
    }
    let sid = session
        .begin_solve(comp.compiled_id, SolveOptions::default())
        .unwrap();
    let summary = loop {
        match session.step_solve(sid, usize::MAX).unwrap() {
            StepStatus::Completed(s) => break s,
            StepStatus::InProgress { .. } => continue,
            StepStatus::Cancelled => return ExitCode::FAILURE,
        }
    };
    let checks = session
        .run_code_checks(sid, &CodeCheckRequest::default())
        .unwrap();
    let anl_report = anl_file
        .and_then(|p| fs::read_to_string(p).ok())
        .map(|t| ss_adapters::staad_exchange::parse_staad_anl_report(&t));

    let mut anl_compared = 0usize;
    let mut anl_max_err_kn = 0.0_f64;
    let mut anl_max_rx_moment_err_knm = 0.0_f64;
    let mut applied_comparisons = Vec::new();
    let mut applied_max_force_err_kn = 0.0_f64;
    let mut applied_max_moment_err_knm = 0.0_f64;
    let mut takeoff_abs_err_kn: Option<f64> = None;
    let mut ec3_force_comparisons = Vec::new();

    if let Some(ref anl) = anl_report {
        if let Some(ref_wt) = anl.steel_takeoff_total_kn {
            takeoff_abs_err_kn = Some((input_metrics.steel_takeoff_total_kn - ref_wt).abs());
        }
        for (cid, anl_w) in &anl.applied_wrenches_by_case {
            if let Some(rs_w) = input_metrics.applied_wrenches_by_case.get(cid) {
                let df = (0..3)
                    .map(|k| (rs_w[k] - anl_w[k]).abs())
                    .fold(0.0_f64, f64::max);
                let dm = (3..6)
                    .map(|k| (rs_w[k] - anl_w[k]).abs())
                    .fold(0.0_f64, f64::max);
                applied_max_force_err_kn = applied_max_force_err_kn.max(df);
                applied_max_moment_err_knm = applied_max_moment_err_knm.max(dm);
                applied_comparisons.push(serde_json::json!({
                    "case_id": cid,
                    "rs_wrench": rs_w,
                    "anl_wrench": anl_w,
                    "max_force_err_kn": df,
                    "max_moment_err_knm": dm,
                }));
            }
        }
        if let Ok(exp) = session.export_verified_bundle(sid) {
            if let Ok(bundle) = serde_json::from_slice::<CompatibleExportBundle>(&exp.bytes) {
                for (cid, ref_w) in &anl.reaction_wrenches_by_case {
                    if let Some(sc) = bundle
                        .primary_cases
                        .get(cid)
                        .or_else(|| bundle.combinations.get(cid))
                    {
                        let mut got_sum = [0.0_f64; 3];
                        for r in sc
                            .fixed_reactions
                            .values()
                            .chain(sc.prescribed_reactions.values())
                            .chain(sc.spring_reactions.values())
                        {
                            got_sum[0] += r[0];
                            got_sum[1] += r[1];
                            got_sum[2] += r[2];
                        }
                        anl_compared += 1;
                        for (got, ref_v) in got_sum.iter().zip(ref_w.iter()) {
                            anl_max_err_kn = anl_max_err_kn.max((got - ref_v).abs());
                        }
                        if let Some(rs_app) = input_metrics.applied_wrenches_by_case.get(cid) {
                            let dm = (3..6)
                                .map(|k| (-rs_app[k] - ref_w[k]).abs())
                                .fold(0.0_f64, f64::max);
                            anl_max_rx_moment_err_knm = anl_max_rx_moment_err_knm.max(dm);
                        }
                    }
                }
            }
        }
        if !anl.design_checks.is_empty() {
            let mut seg_ids: Vec<u32> = anl.design_checks.iter().map(|r| r.member_id).collect();
            seg_ids.sort_unstable();
            seg_ids.dedup();
            let mut case_ids: Vec<String> = anl
                .design_checks
                .iter()
                .map(|r| r.case_id.clone())
                .collect();
            case_ids.sort();
            case_ids.dedup();
            if let Ok((qres, _)) = session.query_member_stations(sid, &seg_ids, &case_ids, 41) {
                let c_pos: BTreeMap<&str, usize> = case_ids
                    .iter()
                    .enumerate()
                    .map(|(i, c)| (c.as_str(), i))
                    .collect();
                for row in &anl.design_checks {
                    let Some(&cidx) = c_pos.get(row.case_id.as_str()) else {
                        continue;
                    };
                    if let Some((n_kn, my_knm, mz_knm, x_used)) =
                        interp_station_forces(&qres, row.member_id, cidx, row.location_m)
                    {
                        ec3_force_comparisons.push(serde_json::json!({
                            "member_id": row.member_id,
                            "case_id": row.case_id,
                            "location_m": row.location_m,
                            "station_x_m": x_used,
                            "anl_clause": row.clause,
                            "anl_ratio": row.ratio,
                            "anl_fx_kn": row.fx_kn_signed,
                            "anl_my_knm": row.my_knm,
                            "anl_mz_knm": row.mz_knm,
                            "rs_n_kn": n_kn,
                            "rs_my_knm": my_knm,
                            "rs_mz_knm": mz_knm,
                            "abs_fx_err_kn": (n_kn.abs() - row.fx_kn_signed.abs()).abs(),
                            "abs_moment_pair_err_knm": (my_knm.hypot(mz_knm) - row.my_knm.hypot(row.mz_knm)).abs(),
                        }));
                    }
                }
            }
        }
    }

    let report = serde_json::json!({
        "std_file": std_file,
        "input_metrics": input_metrics,
        "compile": comp,
        "summary": summary,
        "code_checks": {
            "uls_cases": checks.uls_case_count,
            "sls_cases": checks.sls_case_count,
            "station_eval_count": checks.station_eval_count,
            "recovery_ms": checks.recovery_ms,
            "checks_ms": checks.checks_ms,
            "max_utilization": checks.max_utilization,
            "governing_member_id": checks.governing_member_id,
            "governing_case_id": checks.governing_case_id,
            "fail_count": checks.fail_count,
            "hold_count": checks.hold_count,
            "member_receipts": checks.member_receipts,
            "serviceability_receipts": checks.serviceability_receipts,
        },
        "anl_statics_cases_found": anl_report.as_ref().map(|r| r.reaction_wrenches_by_case.len()).unwrap_or(0),
        "anl_statics_cases_compared": anl_compared,
        "anl_statics_max_err_kn": anl_max_err_kn,
        "anl_statics_max_moment_err_knm": anl_max_rx_moment_err_knm,
        "anl_takeoff_total_kn": anl_report.as_ref().and_then(|r| r.steel_takeoff_total_kn),
        "anl_takeoff_abs_err_kn": takeoff_abs_err_kn,
        "anl_applied_cases_compared": applied_comparisons.len(),
        "anl_applied_max_force_err_kn": applied_max_force_err_kn,
        "anl_applied_max_moment_err_knm": applied_max_moment_err_knm,
        "anl_applied_comparisons": applied_comparisons,
        "anl_deflection_checks": anl_report.as_ref().map(|r| &r.deflection_checks),
        "anl_ec3_forces_compared": ec3_force_comparisons.len(),
        "anl_ec3_force_comparisons": ec3_force_comparisons,
    });
    if let Some(parent) = out.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let _ = fs::write(&out, serde_json::to_vec_pretty(&report).unwrap());
    println!(
        "STAAD Audit OK: {} primary + {} comb | solve={:.2}ms | {} station checks (rec={:.2}ms, ec3={:.2}ms) | max_util={:.3} (M{}, case {})",
        summary.solved_primary_count, summary.solved_combination_count,
        summary.timings.solve_and_recover, checks.station_eval_count,
        checks.recovery_ms, checks.checks_ms, checks.max_utilization,
        checks.governing_member_id, checks.governing_case_id
    );
    ExitCode::SUCCESS
}

fn interp_station_forces(
    qres: &ss_session::StationQueryResult,
    seg_id: u32,
    case_idx: usize,
    x_target: f64,
) -> Option<(f64, f64, f64, f64)> {
    let mut idxs: Vec<usize> = (0..qres.len())
        .filter(|&i| qres.segment_ids[i] == seg_id && qres.case_indices[i] as usize == case_idx)
        .collect();
    if idxs.is_empty() {
        return None;
    }
    idxs.sort_by(|&a, &b| qres.station_x_m[a].total_cmp(&qres.station_x_m[b]));
    let mut best = idxs[0];
    let mut best_d = (qres.station_x_m[best] - x_target).abs();
    for &i in &idxs {
        let d = (qres.station_x_m[i] - x_target).abs();
        if d < best_d {
            best_d = d;
            best = i;
        }
    }
    if best_d <= 1e-6 {
        return Some((
            qres.n_kn[best],
            qres.my_knm[best],
            qres.mz_knm[best],
            qres.station_x_m[best],
        ));
    }
    for w in idxs.windows(2) {
        let (a, b) = (w[0], w[1]);
        let (xa, xb) = (qres.station_x_m[a], qres.station_x_m[b]);
        if xa <= x_target && x_target <= xb && xb - xa > 1e-9 {
            let t = (x_target - xa) / (xb - xa);
            let lerp = |va: f64, vb: f64| va + t * (vb - va);
            return Some((
                lerp(qres.n_kn[a], qres.n_kn[b]),
                lerp(qres.my_knm[a], qres.my_knm[b]),
                lerp(qres.mz_knm[a], qres.mz_knm[b]),
                x_target,
            ));
        }
    }
    Some((
        qres.n_kn[best],
        qres.my_knm[best],
        qres.mz_knm[best],
        qres.station_x_m[best],
    ))
}

fn run_staad_export(input: PathBuf, out_std: PathBuf, report_out: Option<PathBuf>) -> ExitCode {
    let bytes = match fs::read(&input) {
        Ok(b) => b,
        Err(e) => {
            eprintln!("Read error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let decoded = match ss_adapters::decode_payload(&bytes) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("Decode error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let exported = match ss_adapters::staad_export::export_staad_std(
        &decoded,
        &ss_adapters::staad_export::StaadExportOptions::default(),
    ) {
        Ok(e) => e,
        Err(e) => {
            eprintln!("Export error: {e}");
            return ExitCode::FAILURE;
        }
    };
    if let Some(parent) = out_std.parent() {
        let _ = fs::create_dir_all(parent);
    }
    if let Err(e) = fs::write(&out_std, exported.std_text.as_bytes()) {
        eprintln!("Write error: {e}");
        return ExitCode::FAILURE;
    }
    if let Some(rp) = report_out {
        if let Some(parent) = rp.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let summary = serde_json::json!({
            "input": input,
            "out_std": out_std,
            "bytes": exported.std_text.len(),
            "exported_member_count": exported.exported_member_count,
            "exported_primary_cases": exported.exported_primary_cases,
            "exported_combinations": exported.exported_combinations,
            "warnings": exported.warnings,
        });
        let _ = fs::write(&rp, serde_json::to_vec_pretty(&summary).unwrap());
    }
    println!(
        "Exported {} members, {} primary + {} comb -> {} bytes",
        exported.exported_member_count,
        exported.exported_primary_cases,
        exported.exported_combinations,
        exported.std_text.len()
    );
    ExitCode::SUCCESS
}

fn solve_decoded_for_rt(
    decoded: ss_adapters::DecodedInput,
) -> Result<
    (
        ss_session::SolveSummaryReceipt,
        CompatibleExportBundle,
        ss_session::CodeCheckBundle,
    ),
    String,
> {
    let mut sess = EngineSession::new();
    let comp = sess.validate_and_compile(decoded, 1);
    if comp.has_blocking_error {
        return Err(format!("Compile blocked: {:?}", comp.diagnostics));
    }
    let sid = sess
        .begin_solve(comp.compiled_id, SolveOptions::default())
        .map_err(|e| e.to_string())?;
    let summary = loop {
        match sess
            .step_solve(sid, usize::MAX)
            .map_err(|e| e.to_string())?
        {
            StepStatus::Completed(s) => break s,
            StepStatus::InProgress { .. } => continue,
            StepStatus::Cancelled => return Err("Cancelled".into()),
        }
    };
    let exp = sess
        .export_verified_bundle(sid)
        .map_err(|e| e.to_string())?;
    let bundle: CompatibleExportBundle =
        serde_json::from_slice(&exp.bytes).map_err(|e| e.to_string())?;
    let checks = sess
        .run_code_checks(sid, &CodeCheckRequest::default())
        .map_err(|e| e.to_string())?;
    Ok((summary, bundle, checks))
}

fn run_staad_roundtrip(
    std_file: PathBuf,
    out_std: Option<PathBuf>,
    report_out: PathBuf,
) -> ExitCode {
    let orig_text = match fs::read_to_string(&std_file) {
        Ok(t) => t,
        Err(e) => {
            eprintln!("Read error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let d1 = match ss_adapters::staad_exchange::parse_staad_std(
        &orig_text,
        BeamFormulation::Timoshenko,
        ss_adapters::EngineMode::StaadImportReview,
    ) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("Original STAAD parse error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let m1 = ss_adapters::staad_exchange::compute_model_input_metrics(&d1);
    let exported = match ss_adapters::staad_export::export_staad_std(
        &d1,
        &ss_adapters::staad_export::StaadExportOptions::default(),
    ) {
        Ok(e) => e,
        Err(e) => {
            eprintln!("Round-trip export error: {e}");
            return ExitCode::FAILURE;
        }
    };
    if let Some(ref p) = out_std {
        if let Some(parent) = p.parent() {
            let _ = fs::create_dir_all(parent);
        }
        if let Err(e) = fs::write(p, exported.std_text.as_bytes()) {
            eprintln!("Write exported std error: {e}");
            return ExitCode::FAILURE;
        }
    }
    let d2 = match ss_adapters::staad_exchange::parse_staad_std(
        &exported.std_text,
        BeamFormulation::Timoshenko,
        ss_adapters::EngineMode::StaadImportReview,
    ) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("Re-parse exported STAAD error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let m2 = ss_adapters::staad_exchange::compute_model_input_metrics(&d2);

    // Input IR comparisons before moving d1 / d2 into session
    let j1: BTreeMap<u32, [f64; 3]> = d1.model.joints.iter().map(|j| (j.id, j.coords_m)).collect();
    let j2: BTreeMap<u32, [f64; 3]> = d2.model.joints.iter().map(|j| (j.id, j.coords_m)).collect();
    let joint_coords_max_err_m = j1
        .iter()
        .map(|(id, c1)| {
            j2.get(id).map_or(f64::INFINITY, |c2| {
                (0..3).map(|k| (c1[k] - c2[k]).abs()).fold(0.0, f64::max)
            })
        })
        .fold(0.0_f64, f64::max);

    let seg1: BTreeMap<u32, &AnalyticalSegment> =
        d1.model.segments.iter().map(|s| (s.id, s)).collect();
    let seg2: BTreeMap<u32, &AnalyticalSegment> =
        d2.model.segments.iter().map(|s| (s.id, s)).collect();
    let sec1: BTreeMap<u32, &SectionSpec> = d1.model.sections.iter().map(|s| (s.id, s)).collect();
    let sec2: BTreeMap<u32, &SectionSpec> = d2.model.sections.iter().map(|s| (s.id, s)).collect();

    let input_coverage_match = j1.keys().eq(j2.keys())
        && seg1.keys().eq(seg2.keys())
        && m1
            .applied_wrenches_by_case
            .keys()
            .eq(m2.applied_wrenches_by_case.keys());
    let mut beta_max_err_deg = 0.0_f64;
    let mut release_mismatch_count = 0usize;
    let mut truss_mismatch_count = 0usize;
    let mut section_prop_max_rel_err = 0.0_f64;

    for (sid, s1) in &seg1 {
        let Some(s2) = seg2.get(sid) else {
            release_mismatch_count += 1;
            continue;
        };
        if s1.node_i != s2.node_i || s1.node_j != s2.node_j || s1.releases != s2.releases {
            release_mismatch_count += 1;
        }
        if s1.is_truss != s2.is_truss {
            truss_mismatch_count += 1;
        }
        beta_max_err_deg = beta_max_err_deg.max((s1.beta_rad - s2.beta_rad).to_degrees().abs());
        if let (Some(p1), Some(p2)) = (sec1.get(&s1.section_id), sec2.get(&s2.section_id)) {
            for (a, b) in [
                (p1.ax_m2, p2.ax_m2),
                (p1.iy_m4, p2.iy_m4),
                (p1.iz_m4, p2.iz_m4),
                (p1.ix_m4, p2.ix_m4),
                (p1.ay_m2.unwrap_or(0.0), p2.ay_m2.unwrap_or(0.0)),
                (p1.az_m2.unwrap_or(0.0), p2.az_m2.unwrap_or(0.0)),
            ] {
                if a.abs() > 1e-18 {
                    section_prop_max_rel_err =
                        section_prop_max_rel_err.max((a - b).abs() / a.abs());
                }
            }
        }
    }

    let mut applied_force_max_err_kn = 0.0_f64;
    let mut applied_moment_max_err_knm = 0.0_f64;
    for (cid, w1) in &m1.applied_wrenches_by_case {
        if let Some(w2) = m2.applied_wrenches_by_case.get(cid) {
            applied_force_max_err_kn = applied_force_max_err_kn
                .max((0..3).map(|k| (w1[k] - w2[k]).abs()).fold(0.0, f64::max));
            applied_moment_max_err_knm = applied_moment_max_err_knm
                .max((3..6).map(|k| (w1[k] - w2[k]).abs()).fold(0.0, f64::max));
        } else {
            applied_force_max_err_kn = f64::INFINITY;
        }
    }

    let dm1 = d1.context.design_meta.as_ref();
    let dm2 = d2.context.design_meta.as_ref();
    let sls_case_list_match =
        dm1.map(|d| &d.serviceability_case_ids) == dm2.map(|d| &d.serviceability_case_ids);
    let uls_case_list_match =
        dm1.map(|d| &d.strength_case_ids) == dm2.map(|d| &d.strength_case_ids);

    let (sum1, b1, chk1) = match solve_decoded_for_rt(d1) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("Original solve error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let (sum2, b2, chk2) = match solve_decoded_for_rt(d2) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("Round-trip solve error: {e}");
            return ExitCode::FAILURE;
        }
    };

    let (mut disp_t_err, mut disp_r_err, mut rx_f_err, mut rx_m_err, mut ef_err) =
        (0.0_f64, 0.0_f64, 0.0_f64, 0.0_f64, 0.0_f64);
    let mut result_coverage_match = true;
    for (c1_map, c2_map) in [
        (&b1.primary_cases, &b2.primary_cases),
        (&b1.combinations, &b2.combinations),
    ] {
        result_coverage_match &= c1_map.keys().eq(c2_map.keys());
        for (cid, ec1) in c1_map {
            let Some(ec2) = c2_map.get(cid) else {
                continue;
            };
            result_coverage_match &= ec1.is_explicit_zero == ec2.is_explicit_zero
                && ec1
                    .joint_displacements
                    .keys()
                    .eq(ec2.joint_displacements.keys())
                && ec1
                    .segment_end_forces_local
                    .keys()
                    .eq(ec2.segment_end_forces_local.keys());
            for (nid, v1) in &ec1.joint_displacements {
                if let Some(v2) = ec2.joint_displacements.get(nid) {
                    for k in 0..3 {
                        disp_t_err = disp_t_err.max((v1[k] - v2[k]).abs());
                        disp_r_err = disp_r_err.max((v1[k + 3] - v2[k + 3]).abs());
                    }
                }
            }
            for (m1_rx, m2_rx) in [
                (&ec1.fixed_reactions, &ec2.fixed_reactions),
                (&ec1.prescribed_reactions, &ec2.prescribed_reactions),
                (&ec1.spring_reactions, &ec2.spring_reactions),
            ] {
                result_coverage_match &= m1_rx.keys().eq(m2_rx.keys());
                for (nid, v1) in m1_rx {
                    if let Some(v2) = m2_rx.get(nid) {
                        for k in 0..3 {
                            rx_f_err = rx_f_err.max((v1[k] - v2[k]).abs());
                            rx_m_err = rx_m_err.max((v1[k + 3] - v2[k + 3]).abs());
                        }
                    }
                }
            }
            for (sid, v1) in &ec1.segment_end_forces_local {
                if let Some(v2) = ec2.segment_end_forces_local.get(sid) {
                    for (a, b) in v1.iter().zip(v2.iter()) {
                        ef_err = ef_err.max((a - b).abs());
                    }
                }
            }
        }
    }

    let ec3_m1: BTreeMap<u32, _> = chk1
        .member_receipts
        .iter()
        .map(|r| (r.physical_member_id, r))
        .collect();
    let ec3_m2: BTreeMap<u32, _> = chk2
        .member_receipts
        .iter()
        .map(|r| (r.physical_member_id, r))
        .collect();
    let (mut ec3_util_err, mut ec3_clause_mismatch, mut ec3_status_mismatch) =
        (0.0_f64, 0usize, 0usize);
    for (mid, r1) in &ec3_m1 {
        if let Some(r2) = ec3_m2.get(mid) {
            ec3_util_err =
                ec3_util_err.max((r1.governing_utilization - r2.governing_utilization).abs());
            if r1.governing_clause != r2.governing_clause {
                ec3_clause_mismatch += 1;
            }
            if r1.status != r2.status {
                ec3_status_mismatch += 1;
            }
        } else {
            ec3_status_mismatch += 1;
        }
    }

    let sls_m1: BTreeMap<u32, _> = chk1
        .serviceability_receipts
        .iter()
        .map(|r| (r.physical_member_id, r))
        .collect();
    let sls_m2: BTreeMap<u32, _> = chk2
        .serviceability_receipts
        .iter()
        .map(|r| (r.physical_member_id, r))
        .collect();
    let (mut sls_defl_err, mut sls_ratio_err) = (0.0_f64, 0.0_f64);
    let mut sls_status_mismatches = 0;
    for (mid, r1) in &sls_m1 {
        if let Some(r2) = sls_m2.get(mid) {
            sls_status_mismatches += usize::from(r1.status != r2.status);
            sls_defl_err = sls_defl_err.max((r1.max_deflection_mm - r2.max_deflection_mm).abs());
            sls_ratio_err = sls_ratio_err.max((r1.utilization - r2.utilization).abs());
        } else {
            sls_ratio_err = f64::INFINITY;
        }
    }

    let takeoff_err_kn = (m1.steel_takeoff_total_kn - m2.steel_takeoff_total_kn).abs();
    let passed = input_coverage_match
        && result_coverage_match
        && ec3_m1.keys().eq(ec3_m2.keys())
        && sls_m1.keys().eq(sls_m2.keys())
        && sls_status_mismatches == 0
        && joint_coords_max_err_m <= 1e-10
        && release_mismatch_count == 0
        && truss_mismatch_count == 0
        && section_prop_max_rel_err <= 1e-9
        && takeoff_err_kn <= 1e-9
        && applied_force_max_err_kn <= 1e-7
        && applied_moment_max_err_knm <= 1e-7
        && sls_case_list_match
        && uls_case_list_match
        && disp_t_err <= 1e-8
        && disp_r_err <= 1e-8
        && rx_f_err <= 1e-7
        && rx_m_err <= 1e-7
        && ef_err <= 1e-6
        && ec3_util_err <= 1e-6
        && ec3_clause_mismatch == 0
        && ec3_status_mismatch == 0
        && sls_defl_err <= 1e-6
        && sls_ratio_err <= 1e-6;

    let report = serde_json::json!({
        "std_file": std_file,
        "exported_bytes": exported.std_text.len(),
        "export_warnings": exported.warnings,
        "passed": passed,
        "input_diff": {
            "joint_count_orig": m1.joint_count,
            "joint_count_rt": m2.joint_count,
            "joint_coords_max_err_m": joint_coords_max_err_m,
            "segment_count_orig": m1.segment_count,
            "segment_count_rt": m2.segment_count,
            "beta_max_err_deg": beta_max_err_deg,
            "release_mismatch_count": release_mismatch_count,
            "truss_mismatch_count": truss_mismatch_count,
            "section_prop_max_rel_err": section_prop_max_rel_err,
            "steel_takeoff_orig_kn": m1.steel_takeoff_total_kn,
            "steel_takeoff_rt_kn": m2.steel_takeoff_total_kn,
            "steel_takeoff_abs_err_kn": takeoff_err_kn,
            "applied_force_max_err_kn": applied_force_max_err_kn,
            "applied_moment_max_err_knm": applied_moment_max_err_knm,
            "sls_case_list_match": sls_case_list_match,
            "uls_case_list_match": uls_case_list_match,
        },
        "solver_diff": {
            "orig_solve_ms": sum1.timings.solve_and_recover,
            "rt_solve_ms": sum2.timings.solve_and_recover,
            "rt_max_equilibrium_residual": sum2.max_equilibrium_residual,
        },
        "results_diff": {
            "disp_max_abs_err_m": disp_t_err,
            "disp_max_abs_rot_rad": disp_r_err,
            "react_max_abs_err_kn": rx_f_err,
            "react_max_abs_moment_knm": rx_m_err,
            "end_force_max_abs_err": ef_err,
            "ec3_matched_count": ec3_m1.len(),
            "ec3_max_util_abs_err": ec3_util_err,
            "ec3_clause_mismatch_count": ec3_clause_mismatch,
            "ec3_status_mismatch_count": ec3_status_mismatch,
            "sls_matched_count": sls_m1.len(),
            "sls_max_deflection_mm_abs_err": sls_defl_err,
            "sls_max_ratio_abs_err": sls_ratio_err,
        },
    });
    if let Some(parent) = report_out.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let _ = fs::write(&report_out, serde_json::to_vec_pretty(&report).unwrap());
    println!(
        "STAAD Roundtrip passed={passed} | disp_err={disp_t_err:.2e}m rx_err={rx_f_err:.2e}kN ec3_err={ec3_util_err:.2e} sls_err={sls_defl_err:.2e}mm"
    );
    if passed {
        ExitCode::SUCCESS
    } else {
        ExitCode::FAILURE
    }
}
