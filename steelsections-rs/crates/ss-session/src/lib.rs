use serde::{Deserialize, Serialize};
use ss_adapters::{CompatibilityContext, DecodedInput};
use ss_ir::*;
pub use ss_recovery::StationQueryResult;
use ss_recovery::{query_stations_bulk, SessionRecoveryCache};
use ss_solver::buckling::{
    solve_elastic_buckling_coarse_fine, BucklingStatus, CoarseFineBucklingReceipt,
};
use ss_solver::pdelta::{solve_pdelta_combination, PDeltaCaseResult, PDeltaOptions, PDeltaStatus};
use ss_solver::{
    compile_topology, solve_linear_static, CompiledTopology, LinearSolveError, LinearSolveOutput,
    SolvedCase,
};
use std::collections::{BTreeMap, HashMap};
use thiserror::Error;

pub type CompiledId = u64;
pub type SessionId = u64;

#[derive(Error, Debug)]
pub enum SessionError {
    #[error("Unknown compiled_id {0}")]
    UnknownCompiled(CompiledId),
    #[error("Unknown session_id {0}")]
    UnknownSession(SessionId),
    #[error("Unknown result case '{0}'")]
    UnknownCase(String),
    #[error("Unknown result segment {0}")]
    UnknownSegment(SegmentId),
    #[error("Invalid code-check request: {0}")]
    InvalidCodeCheck(String),
    #[error("Solve failed: {0}")]
    SolveFailed(String),
    #[error("Serialization failed: {0}")]
    Encode(#[from] serde_json::Error),
}

pub struct Stopwatch {
    #[cfg(not(target_arch = "wasm32"))]
    start: std::time::Instant,
    #[cfg(target_arch = "wasm32")]
    start_ms: f64,
}

impl Stopwatch {
    pub fn start() -> Self {
        #[cfg(not(target_arch = "wasm32"))]
        {
            Self {
                start: std::time::Instant::now(),
            }
        }
        #[cfg(target_arch = "wasm32")]
        {
            Self {
                start_ms: js_sys::Date::now(),
            }
        }
    }
    pub fn elapsed_ms(&self) -> f64 {
        #[cfg(not(target_arch = "wasm32"))]
        {
            self.start.elapsed().as_secs_f64() * 1000.0
        }
        #[cfg(target_arch = "wasm32")]
        {
            js_sys::Date::now() - self.start_ms
        }
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct StageTimingsMs {
    pub validate_and_hash: f64,
    pub compile_topology: f64,
    pub solve_and_recover: f64,
    pub encode_and_hash: f64,
    pub topology_cache_hit: bool,
    pub n_free_dofs: usize,
    pub nnz_lower: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SolveOptions {
    #[serde(default = "default_stations")]
    pub n_stations_per_segment: usize,
}

impl Default for SolveOptions {
    fn default() -> Self {
        Self {
            n_stations_per_segment: default_stations(),
        }
    }
}

fn default_stations() -> usize {
    14
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompileReceipt {
    pub compiled_id: CompiledId,
    pub model_revision: u64,
    pub topology_key_hex: Option<String>,
    pub stiffness_key_hex: Option<String>,
    pub diagnostics: Vec<Diagnostic>,
    pub has_blocking_error: bool,
    pub timings: StageTimingsMs,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SolveSummaryReceipt {
    pub session_id: SessionId,
    pub model_revision: u64,
    pub solved_primary_count: usize,
    pub solved_combination_count: usize,
    pub max_disp_m: f64,
    pub governing_disp_joint: String,
    pub governing_disp_case: String,
    pub max_reaction_kn: f64,
    pub max_equilibrium_residual: f64,
    pub diagnostics: Vec<Diagnostic>,
    pub timings: StageTimingsMs,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub buckling_by_case: Option<BTreeMap<String, CoarseFineBucklingReceipt>>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum StepStatus {
    InProgress {
        completed_units: usize,
        total_units: usize,
        stage: String,
    },
    Completed(SolveSummaryReceipt),
    Cancelled,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExportedCase {
    pub case_id: String,
    pub is_explicit_zero: bool,
    pub joint_displacements: BTreeMap<String, [f64; 6]>,
    pub fixed_reactions: BTreeMap<String, [f64; 6]>,
    pub prescribed_reactions: BTreeMap<String, [f64; 6]>,
    pub spring_reactions: BTreeMap<String, [f64; 6]>,
    pub segment_end_forces_local: BTreeMap<String, [f64; 12]>,
    pub max_release_residual_knm: f64,
    pub force_balance_err_kn: [f64; 3],
    pub moment_balance_err_knm: [f64; 3],
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PDeltaConvergenceReceipt {
    pub status: PDeltaStatus,
    pub iterations: usize,
    pub iteration_limit: usize,
    pub free_force_max_kn: f64,
    pub free_moment_max_knm: f64,
    pub force_tolerance_kn: f64,
    pub moment_tolerance_knm: f64,
    pub active_directional_springs: usize,
    pub tangent_certificate: ss_solver::tangent::TangentCertificate,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompatibleExportBundle {
    pub engine: String,
    pub schema_version: String,
    pub model_revision: u64,
    pub topology_key_hex: String,
    pub stiffness_key_hex: String,
    pub primary_cases: BTreeMap<String, ExportedCase>,
    pub combinations: BTreeMap<String, ExportedCase>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub p_delta_convergence_by_combo: Option<BTreeMap<String, PDeltaConvergenceReceipt>>,
    pub diagnostics: Vec<Diagnostic>,
    pub timings: StageTimingsMs,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub buckling_by_case: Option<BTreeMap<String, CoarseFineBucklingReceipt>>,
}

pub struct VerifiedExport {
    pub bytes: Vec<u8>,
    pub blake3_hex: String,
    pub encode_ms: f64,
}

struct CompiledEntry {
    revision: u64,
    topology_key: TopologyKey,
    stiffness_key: StiffnessKey,
    decoded: DecodedInput,
    base_timings: StageTimingsMs,
}

struct InFlightJob {
    compiled_id: CompiledId,
    revision: u64,
    stage: u8,
    solved_output: Option<LinearSolveOutput>,
    buckling_by_case: Option<BTreeMap<String, CoarseFineBucklingReceipt>>,
    p_delta_convergence_by_combo: Option<BTreeMap<String, PDeltaConvergenceReceipt>>,
    solve_ms: f64,
}

struct SolvedEntry {
    revision: u64,
    model: StructuralModel,
    context: CompatibilityContext,
    output: LinearSolveOutput,
    buckling_by_case: Option<BTreeMap<String, CoarseFineBucklingReceipt>>,
    p_delta_convergence_by_combo: Option<BTreeMap<String, PDeltaConvergenceReceipt>>,
    recovery_cache: SessionRecoveryCache,
    timings: StageTimingsMs,
}

pub struct EngineSession {
    next_id: u64,
    active_revision: u64,
    topo_cache: HashMap<TopologyKey, CompiledTopology>,
    compiled: HashMap<CompiledId, CompiledEntry>,
    in_flight: HashMap<SessionId, InFlightJob>,
    solved: HashMap<SessionId, SolvedEntry>,
}

impl Default for EngineSession {
    fn default() -> Self {
        Self::new()
    }
}

impl EngineSession {
    pub fn new() -> Self {
        Self {
            next_id: 1,
            active_revision: 0,
            topo_cache: HashMap::new(),
            compiled: HashMap::new(),
            in_flight: HashMap::new(),
            solved: HashMap::new(),
        }
    }

    pub fn set_revision(&mut self, rev: u64) {
        if rev > self.active_revision {
            self.active_revision = rev;
            self.in_flight.clear();
        }
    }

    pub fn validate_and_compile(&mut self, decoded: DecodedInput, revision: u64) -> CompileReceipt {
        self.set_revision(revision);
        let t_val = Stopwatch::start();
        let (keys_opt, mut diagnostics) = validate_and_hash_keys(&decoded.model);
        diagnostics.extend(decoded.context.inherited_holds.iter().cloned());
        let val_ms = t_val.elapsed_ms();

        let has_source_errors = decoded
            .context
            .inherited_holds
            .iter()
            .any(|diag| diag.severity == Severity::Error);
        let Some((topo_key, stiff_key)) = keys_opt.filter(|_| !has_source_errors) else {
            return CompileReceipt {
                compiled_id: 0,
                model_revision: revision,
                topology_key_hex: None,
                stiffness_key_hex: None,
                diagnostics,
                has_blocking_error: true,
                timings: StageTimingsMs {
                    validate_and_hash: val_ms,
                    ..Default::default()
                },
            };
        };

        let t_comp = Stopwatch::start();
        let hit = self.topo_cache.contains_key(&topo_key);
        if !hit {
            match compile_topology(&decoded.model, topo_key) {
                Ok(topo) => {
                    diagnostics.extend(topo.diagnostics.iter().cloned());
                    self.topo_cache.insert(topo_key, topo);
                }
                Err(LinearSolveError::BlockedByDiagnostics(ds)) => {
                    diagnostics.extend(ds);
                    return CompileReceipt {
                        compiled_id: 0,
                        model_revision: revision,
                        topology_key_hex: Some(hex32(&topo_key.0)),
                        stiffness_key_hex: Some(hex32(&stiff_key.0)),
                        diagnostics,
                        has_blocking_error: true,
                        timings: StageTimingsMs {
                            validate_and_hash: val_ms,
                            ..Default::default()
                        },
                    };
                }
                Err(e) => {
                    diagnostics.push(Diagnostic {
                        severity: Severity::Error,
                        code: DiagnosticCode::InvalidGeometry {
                            entity: "topology".into(),
                            detail: e.to_string(),
                        },
                    });
                    return CompileReceipt {
                        compiled_id: 0,
                        model_revision: revision,
                        topology_key_hex: Some(hex32(&topo_key.0)),
                        stiffness_key_hex: Some(hex32(&stiff_key.0)),
                        diagnostics,
                        has_blocking_error: true,
                        timings: StageTimingsMs {
                            validate_and_hash: val_ms,
                            ..Default::default()
                        },
                    };
                }
            }
        }
        let comp_ms = t_comp.elapsed_ms();
        let topo = &self.topo_cache[&topo_key];

        let timings = StageTimingsMs {
            validate_and_hash: val_ms,
            compile_topology: comp_ms,
            topology_cache_hit: hit,
            n_free_dofs: topo.n_free,
            nnz_lower: topo.symbolic_mat.compute_nnz(),
            ..Default::default()
        };
        if topo.n_free == 0 && decoded.model.analysis_mode == AnalysisMode::ElasticBuckling {
            // The shared topology key excludes analysis mode. A cached fully
            // restrained static topology still has no buckling degrees of freedom.
            diagnostics.push(Diagnostic {
                severity: Severity::Error,
                code: DiagnosticCode::InvalidGeometry {
                    entity: "topology".into(),
                    detail: LinearSolveError::NoFreeDofs.to_string(),
                },
            });
            return CompileReceipt {
                compiled_id: 0,
                model_revision: revision,
                topology_key_hex: Some(hex32(&topo_key.0)),
                stiffness_key_hex: Some(hex32(&stiff_key.0)),
                diagnostics,
                has_blocking_error: true,
                timings,
            };
        }
        let compiled_id = self.alloc_id();
        self.compiled.insert(
            compiled_id,
            CompiledEntry {
                revision,
                topology_key: topo_key,
                stiffness_key: stiff_key,
                decoded,
                base_timings: timings.clone(),
            },
        );

        CompileReceipt {
            compiled_id,
            model_revision: revision,
            topology_key_hex: Some(hex32(&topo_key.0)),
            stiffness_key_hex: Some(hex32(&stiff_key.0)),
            diagnostics,
            has_blocking_error: false,
            timings,
        }
    }

    pub fn begin_solve(
        &mut self,
        compiled_id: CompiledId,
        _opts: SolveOptions,
    ) -> Result<SessionId, SessionError> {
        let revision = self
            .compiled
            .get(&compiled_id)
            .ok_or(SessionError::UnknownCompiled(compiled_id))?
            .revision;
        let sid = self.alloc_id();
        self.in_flight.insert(
            sid,
            InFlightJob {
                compiled_id,
                revision,
                stage: 0,
                solved_output: None,
                buckling_by_case: None,
                p_delta_convergence_by_combo: None,
                solve_ms: 0.0,
            },
        );
        Ok(sid)
    }

    pub fn step_solve(
        &mut self,
        session_id: SessionId,
        _unit_budget: usize,
    ) -> Result<StepStatus, SessionError> {
        let Some(job) = self.in_flight.get_mut(&session_id) else {
            return Ok(StepStatus::Cancelled);
        };
        if job.revision < self.active_revision {
            self.in_flight.remove(&session_id);
            return Ok(StepStatus::Cancelled);
        }
        if job.stage == 0 {
            let comp = self
                .compiled
                .get(&job.compiled_id)
                .ok_or(SessionError::UnknownCompiled(job.compiled_id))?;
            let model = &comp.decoded.model;
            let topo = self.topo_cache.get(&comp.topology_key);
            let t0 = Stopwatch::start();
            let mut p_delta_convergence_by_combo = None;
            let (output, buckling_by_case, stage_label) = match model.analysis_mode {
                AnalysisMode::LinearStatic => {
                    let out = solve_linear_static(model, topo)
                        .map_err(|e| SessionError::SolveFailed(e.to_string()))?;
                    (out, None, "linear_solve_complete")
                }
                AnalysisMode::PDeltaSmallRotation => {
                    let iteration_limit = comp.decoded.context.workbench_p_delta_max_iter;
                    let mut opts = PDeltaOptions::default();
                    if let Some(limit) = iteration_limit {
                        opts.max_iters = limit;
                        opts.force_rel_tol = 1e-7;
                        opts.moment_rel_tol = 1e-7;
                        opts.force_abs_floor_kn = 1e-7;
                        opts.moment_abs_floor_knm = 1e-7;
                    }
                    let map_pdelta = |res: PDeltaCaseResult| -> Result<SolvedCase, SessionError> {
                        if res.status != PDeltaStatus::Converged {
                            return Err(SessionError::SolveFailed(format!(
                                "P_DELTA_NONCONVERGENCE: P-Delta case '{}' did not converge ({:?}) within {} iterations",
                                res.case_id, res.status, opts.max_iters
                            )));
                        }
                        Ok(SolvedCase {
                            case_id: res.case_id,
                            is_explicit_zero: false,
                            joint_displacements: res.joint_displacements,
                            fixed_reactions: res.fixed_reactions,
                            prescribed_reactions: BTreeMap::new(),
                            spring_reactions: res.spring_reactions,
                            segment_end_forces_local: res.segment_end_forces_local,
                            segment_local_displacements: res.segment_local_displacements,
                            max_release_residual_knm: res.max_release_residual_knm,
                            force_balance_err_kn: res.displaced_force_balance_err_kn,
                            moment_balance_err_knm: res.displaced_moment_balance_err_knm,
                        })
                    };
                    let mut primary_cases = BTreeMap::new();
                    if iteration_limit.is_none() {
                        for (cid, lc) in &model.primary_loads {
                            if lc.state == CaseState::ExplicitZero {
                                primary_cases.insert(
                                    cid.clone(),
                                    SolvedCase {
                                        case_id: cid.clone(),
                                        is_explicit_zero: true,
                                        joint_displacements: BTreeMap::new(),
                                        fixed_reactions: BTreeMap::new(),
                                        prescribed_reactions: BTreeMap::new(),
                                        spring_reactions: BTreeMap::new(),
                                        segment_end_forces_local: BTreeMap::new(),
                                        segment_local_displacements: BTreeMap::new(),
                                        max_release_residual_knm: 0.0,
                                        force_balance_err_kn: [0.0; 3],
                                        moment_balance_err_knm: [0.0; 3],
                                    },
                                );
                            } else {
                                let res = solve_pdelta_combination(
                                    model,
                                    cid,
                                    &[(cid.clone(), 1.0)],
                                    &opts,
                                );
                                primary_cases.insert(cid.clone(), map_pdelta(res)?);
                            }
                        }
                    }
                    let mut combinations = BTreeMap::new();
                    let mut convergence = BTreeMap::new();
                    for (comb_id, comb) in &model.load_combinations {
                        let res = solve_pdelta_combination(model, comb_id, &comb.factors, &opts);
                        let receipt = PDeltaConvergenceReceipt {
                            status: res.status,
                            iterations: res.iterations,
                            iteration_limit: opts.max_iters,
                            free_force_max_kn: res.force_residual_inf_kn,
                            free_moment_max_knm: res.moment_residual_inf_knm,
                            force_tolerance_kn: res.force_tol_used_kn,
                            moment_tolerance_knm: res.moment_tol_used_knm,
                            active_directional_springs: res
                                .active_directional_springs
                                .iter()
                                .filter(|&&active| active)
                                .count(),
                            tangent_certificate: res.final_tangent_cert.clone(),
                        };
                        combinations.insert(comb_id.clone(), map_pdelta(res)?);
                        convergence.insert(comb_id.clone(), receipt);
                    }
                    p_delta_convergence_by_combo = Some(convergence);
                    let out = LinearSolveOutput {
                        topology_key: comp.topology_key,
                        stiffness_key: comp.stiffness_key,
                        primary_cases,
                        combinations,
                        diagnostics: Vec::new(),
                    };
                    (out, None, "pdelta_solve_complete")
                }
                AnalysisMode::ElasticBuckling => {
                    let mut out = solve_linear_static(model, topo)
                        .map_err(|e| SessionError::SolveFailed(e.to_string()))?;
                    let mut b_map = BTreeMap::new();
                    let target_cases: Vec<(&String, &SolvedCase)> = if !out.combinations.is_empty()
                    {
                        out.combinations.iter().collect()
                    } else {
                        out.primary_cases
                            .iter()
                            .filter(|(_, sc)| !sc.is_explicit_zero)
                            .collect()
                    };
                    for (cid, sc) in target_cases {
                        let axial: BTreeMap<SegmentId, f64> = sc
                            .segment_end_forces_local
                            .iter()
                            .map(|(&sid, f12)| (sid, 0.5 * (f12[6] - f12[0])))
                            .collect();
                        let buck =
                            solve_elastic_buckling_coarse_fine(model, &axial, 2, 4, 1e-6, false);
                        if matches!(buck.fine, BucklingStatus::ElasticStiffnessNotSpd) {
                            return Err(SessionError::SolveFailed(format!(
                                "Elastic buckling failed on case '{cid}': ElasticStiffnessNotSpd"
                            )));
                        }
                        if let BucklingStatus::Inconclusive { ref reason, .. } = buck.fine {
                            out.diagnostics.push(Diagnostic {
                                severity: Severity::Warning,
                                code: DiagnosticCode::InvalidGeometry {
                                    entity: format!("Buckling:{cid}"),
                                    detail: reason.clone(),
                                },
                            });
                        }
                        b_map.insert(cid.clone(), buck);
                    }
                    (out, Some(b_map), "buckling_solve_complete")
                }
            };
            job.solve_ms = t0.elapsed_ms();
            job.solved_output = Some(output);
            job.buckling_by_case = buckling_by_case;
            job.p_delta_convergence_by_combo = p_delta_convergence_by_combo;
            job.stage = 1;
            return Ok(StepStatus::InProgress {
                completed_units: 1,
                total_units: 2,
                stage: stage_label.into(),
            });
        }

        let job = self.in_flight.remove(&session_id).unwrap();
        let comp = self
            .compiled
            .get(&job.compiled_id)
            .ok_or(SessionError::UnknownCompiled(job.compiled_id))?;
        let output = job.solved_output.unwrap();
        let mut timings = comp.base_timings.clone();
        timings.solve_and_recover = job.solve_ms;

        let summary = build_summary(
            session_id,
            job.revision,
            &comp.decoded.context,
            &output,
            &timings,
            job.buckling_by_case.clone(),
        );
        let recovery_cache = SessionRecoveryCache::build(&comp.decoded.model);

        if self.solved.len() >= 2 {
            if let Some(&oldest) = self.solved.keys().min() {
                self.solved.remove(&oldest);
            }
        }
        self.solved.insert(
            session_id,
            SolvedEntry {
                revision: job.revision,
                model: comp.decoded.model.clone(),
                context: comp.decoded.context.clone(),
                output,
                buckling_by_case: job.buckling_by_case,
                p_delta_convergence_by_combo: job.p_delta_convergence_by_combo,
                recovery_cache,
                timings,
            },
        );
        Ok(StepStatus::Completed(summary))
    }

    pub fn list_case_ids(&self, session_id: SessionId) -> Result<Vec<String>, SessionError> {
        let entry = self
            .solved
            .get(&session_id)
            .ok_or(SessionError::UnknownSession(session_id))?;
        let mut ids: Vec<String> = entry.output.primary_cases.keys().cloned().collect();
        ids.extend(entry.output.combinations.keys().cloned());
        Ok(ids)
    }

    pub fn query_member_stations(
        &self,
        session_id: SessionId,
        segment_ids: &[u32],
        case_ids: &[String],
        n_uniform: usize,
    ) -> Result<(StationQueryResult, f64), SessionError> {
        let entry = self
            .solved
            .get(&session_id)
            .ok_or(SessionError::UnknownSession(session_id))?;
        let t0 = Stopwatch::start();
        for &id in segment_ids {
            if !entry.recovery_cache.seg_lengths.contains_key(&id) {
                return Err(SessionError::UnknownSegment(id));
            }
        }
        for id in case_ids {
            if !entry.output.primary_cases.contains_key(id)
                && !entry.output.combinations.contains_key(id)
            {
                return Err(SessionError::UnknownCase(id.clone()));
            }
        }
        let all_segs: Vec<u32>;
        let segs = if segment_ids.is_empty() {
            all_segs = entry.model.segments.iter().map(|s| s.id).collect();
            &all_segs
        } else {
            segment_ids
        };
        let all_cases: Vec<String>;
        let cases = if case_ids.is_empty() {
            all_cases = self.list_case_ids(session_id)?;
            &all_cases
        } else {
            case_ids
        };
        let res = query_stations_bulk(
            &entry.model,
            &entry.output,
            &entry.recovery_cache,
            segs,
            cases,
            n_uniform.max(2),
        );
        Ok((res, t0.elapsed_ms()))
    }

    pub fn export_verified_bundle(
        &self,
        session_id: SessionId,
    ) -> Result<VerifiedExport, SessionError> {
        let entry = self
            .solved
            .get(&session_id)
            .ok_or(SessionError::UnknownSession(session_id))?;
        let t0 = Stopwatch::start();
        let map_case = |sc: &SolvedCase| -> ExportedCase {
            let map_j = |m: &BTreeMap<JointId, [f64; 6]>| -> BTreeMap<String, [f64; 6]> {
                m.iter()
                    .map(|(id, &v)| {
                        (
                            entry
                                .context
                                .joint_name_by_id
                                .get(id)
                                .cloned()
                                .unwrap_or_else(|| id.to_string()),
                            v,
                        )
                    })
                    .collect()
            };
            let segment_end_forces_local = sc
                .segment_end_forces_local
                .iter()
                .map(|(id, &v)| {
                    (
                        entry
                            .context
                            .segment_name_by_id
                            .get(id)
                            .cloned()
                            .unwrap_or_else(|| id.to_string()),
                        v,
                    )
                })
                .collect();
            ExportedCase {
                case_id: sc.case_id.clone(),
                is_explicit_zero: sc.is_explicit_zero,
                joint_displacements: map_j(&sc.joint_displacements),
                fixed_reactions: map_j(&sc.fixed_reactions),
                prescribed_reactions: map_j(&sc.prescribed_reactions),
                spring_reactions: map_j(&sc.spring_reactions),
                segment_end_forces_local,
                max_release_residual_knm: sc.max_release_residual_knm,
                force_balance_err_kn: sc.force_balance_err_kn,
                moment_balance_err_knm: sc.moment_balance_err_knm,
            }
        };
        let bundle = CompatibleExportBundle {
            engine: if cfg!(target_arch = "wasm32") {
                "rust-wasm"
            } else {
                "rust-native"
            }
            .into(),
            schema_version: entry.context.schema_version.clone(),
            model_revision: entry.revision,
            topology_key_hex: hex32(&entry.output.topology_key.0),
            stiffness_key_hex: hex32(&entry.output.stiffness_key.0),
            primary_cases: entry
                .output
                .primary_cases
                .iter()
                .map(|(k, v)| (k.clone(), map_case(v)))
                .collect(),
            combinations: entry
                .output
                .combinations
                .iter()
                .map(|(k, v)| (k.clone(), map_case(v)))
                .collect(),
            p_delta_convergence_by_combo: entry.p_delta_convergence_by_combo.clone(),
            diagnostics: entry.output.diagnostics.clone(),
            timings: entry.timings.clone(),
            buckling_by_case: entry.buckling_by_case.clone(),
        };
        let bytes = serde_json::to_vec(&bundle)?;
        let blake3_hex = blake3::hash(&bytes).to_hex().to_string();
        Ok(VerifiedExport {
            bytes,
            blake3_hex,
            encode_ms: t0.elapsed_ms(),
        })
    }

    fn alloc_id(&mut self) -> u64 {
        let id = self.next_id;
        self.next_id += 1;
        id
    }
}

fn build_summary(
    session_id: SessionId,
    revision: u64,
    ctx: &CompatibilityContext,
    out: &LinearSolveOutput,
    timings: &StageTimingsMs,
    buckling_by_case: Option<BTreeMap<String, CoarseFineBucklingReceipt>>,
) -> SolveSummaryReceipt {
    let (mut max_disp, mut max_reac, mut max_eq) = (0.0_f64, 0.0_f64, 0.0_f64);
    let (mut gov_joint, mut gov_case) = (String::new(), String::new());
    for sc in out.primary_cases.values().chain(out.combinations.values()) {
        for (jid, u) in &sc.joint_displacements {
            let mag = (u[0] * u[0] + u[1] * u[1] + u[2] * u[2]).sqrt();
            if mag > max_disp {
                max_disp = mag;
                gov_joint = ctx
                    .joint_name_by_id
                    .get(jid)
                    .cloned()
                    .unwrap_or_else(|| jid.to_string());
                gov_case = sc.case_id.clone();
            }
        }
        for r in sc
            .fixed_reactions
            .values()
            .chain(sc.prescribed_reactions.values())
            .chain(sc.spring_reactions.values())
        {
            max_reac = max_reac.max((r[0] * r[0] + r[1] * r[1] + r[2] * r[2]).sqrt());
        }
        for &e in sc
            .force_balance_err_kn
            .iter()
            .chain(sc.moment_balance_err_knm.iter())
        {
            max_eq = max_eq.max(e.abs());
        }
    }
    SolveSummaryReceipt {
        session_id,
        model_revision: revision,
        solved_primary_count: out.primary_cases.len(),
        solved_combination_count: out.combinations.len(),
        max_disp_m: max_disp,
        governing_disp_joint: gov_joint,
        governing_disp_case: gov_case,
        max_reaction_kn: max_reac,
        max_equilibrium_residual: max_eq,
        diagnostics: out.diagnostics.clone(),
        timings: timings.clone(),
        buckling_by_case,
    }
}

fn hex32(bytes: &[u8; 32]) -> String {
    let mut s = String::with_capacity(64);
    for b in bytes {
        use std::fmt::Write;
        let _ = write!(&mut s, "{b:02x}");
    }
    s
}

// ---- Stage 2: Native Bulk Rust Code Checks (EC3 / BS 5950 / AISC 360 + SLS) ----
use ss_adapters::section_catalog::{CatalogFamily, CatalogProfile};
use ss_checks::aisc360::{build_aisc_member_cache, eval_aisc_station};
use ss_checks::bs5950::{build_bs5950_member_cache, eval_bs5950_station, BsSteelGrade};
use ss_checks::bulk_eval::sweep_stations_for_case;
use ss_checks::ec3::{build_ec3_member_cache, eval_ec3_station, Ec3Config};
use ss_checks::invariant::{CaseMomentGradient, CheckStatus, ShapeFamily, SteelProfileGeometry};
use ss_checks::serviceability::{evaluate_span_serviceability, ServiceabilityReceipt};
use ss_checks::{DesignCodeBasis, Ec3InteractionMethod, GoverningReceipt};

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CodeCheckRequest {
    #[serde(default = "default_code_basis")]
    pub code_basis: DesignCodeBasis,
    #[serde(default = "default_stations_chk")]
    pub n_stations_per_segment: usize,
    #[serde(default = "default_ratio_limit")]
    pub default_ratio_limit: f64,
    #[serde(default)]
    pub uls_case_ids: Vec<String>,
    #[serde(default)]
    pub sls_case_ids: Vec<String>,
}

fn default_code_basis() -> DesignCodeBasis {
    DesignCodeBasis::Eurocode3 {
        gamma_m0_milli: 1000,
        gamma_m1_milli: 1000,
        gamma_m2_milli: 1250,
        interaction_method: Ec3InteractionMethod::AnnexB,
    }
}
fn default_stations_chk() -> usize {
    14
}
fn default_ratio_limit() -> f64 {
    1.0
}

impl Default for CodeCheckRequest {
    fn default() -> Self {
        Self {
            code_basis: default_code_basis(),
            n_stations_per_segment: 14,
            default_ratio_limit: 1.0,
            uls_case_ids: Vec::new(),
            sls_case_ids: Vec::new(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CodeCheckBundle {
    pub code_basis: DesignCodeBasis,
    pub uls_case_count: usize,
    pub sls_case_count: usize,
    pub station_eval_count: usize,
    pub recovery_ms: f64,
    pub checks_ms: f64,
    pub max_utilization: f64,
    pub governing_member_id: u32,
    pub governing_case_id: String,
    pub fail_count: usize,
    pub hold_count: usize,
    pub member_receipts: Vec<GoverningReceipt>,
    pub serviceability_receipts: Vec<ServiceabilityReceipt>,
}

fn catalog_to_steel_geom(sec: &SectionSpec, cat: Option<&CatalogProfile>) -> SteelProfileGeometry {
    if let Some(c) = cat {
        let family = match c.family {
            CatalogFamily::RolledIH => ShapeFamily::RolledIH,
            CatalogFamily::WeldedIH => ShapeFamily::WeldedIH,
            CatalogFamily::Channel => ShapeFamily::Channel,
            CatalogFamily::HollowRectangular => ShapeFamily::HollowRectangular,
            CatalogFamily::HollowCircular => ShapeFamily::HollowCircular,
            CatalogFamily::Angle => ShapeFamily::Angle,
        };
        return SteelProfileGeometry {
            section_id: sec.id,
            designation: sec.designation.clone(),
            family,
            eligibility: sec.eligibility,
            axis_swapped: sec.axis_swapped,
            h_m: c.h_m,
            b_m: c.b_m,
            tw_m: c.tw_m,
            tf_m: c.tf_m,
            r_m: c.r_m,
            a_m2: c.a_m2,
            i_maj_m4: c.i_maj_m4,
            i_min_m4: c.i_min_m4,
            w_el_maj_m3: c.w_el_maj_m3,
            w_el_min_m3: c.w_el_min_m3,
            w_pl_maj_m3: c.w_pl_maj_m3,
            w_pl_min_m3: c.w_pl_min_m3,
            it_m4: c.ix_m4,
            iw_m6: c.iw_m6,
            bs_u_factor: Some(0.9),
            bs_x_index: None,
        };
    }
    // Fallback elastic-only geometry if full plate dims were not supplied
    let w_el_maj = sec.iz_m4 / (0.5 * sec.depth_y_m).max(1e-6);
    let w_el_min = sec.iy_m4 / (0.5 * sec.width_z_m).max(1e-6);
    SteelProfileGeometry {
        section_id: sec.id,
        designation: sec.designation.clone(),
        family: ShapeFamily::RolledIH,
        eligibility: SectionEligibility::ElasticReferenceOnly,
        axis_swapped: sec.axis_swapped,
        h_m: sec.depth_y_m,
        b_m: sec.width_z_m,
        tw_m: 0.008,
        tf_m: 0.012,
        r_m: sec.root_radius_m.unwrap_or(0.0),
        a_m2: sec.ax_m2,
        i_maj_m4: sec.iz_m4,
        i_min_m4: sec.iy_m4,
        w_el_maj_m3: w_el_maj,
        w_el_min_m3: w_el_min,
        w_pl_maj_m3: w_el_maj * 1.12,
        w_pl_min_m3: w_el_min * 1.50,
        it_m4: sec.ix_m4,
        iw_m6: 0.0,
        bs_u_factor: Some(0.9),
        bs_x_index: None,
    }
}

impl EngineSession {
    /// Runs native Rust bulk 14-station recovery + EC3/BS5950/AISC360 + SLS checks inside one pass.
    pub fn run_code_checks(
        &self,
        session_id: SessionId,
        req: &CodeCheckRequest,
    ) -> Result<CodeCheckBundle, SessionError> {
        let entry = self
            .solved
            .get(&session_id)
            .ok_or(SessionError::UnknownSession(session_id))?;
        let dmeta = entry.context.design_meta.as_ref();

        // Resolve ULS & SLS case sets (request overrides -> STAAD design_meta -> all combinations/primary)
        let all_combs: Vec<String> = entry.output.combinations.keys().cloned().collect();
        let all_cases: Vec<String> = self.list_case_ids(session_id)?;
        let is_solved_case = |id: &String| {
            entry.output.primary_cases.contains_key(id)
                || entry.output.combinations.contains_key(id)
        };
        for id in req.uls_case_ids.iter().chain(&req.sls_case_ids) {
            if !is_solved_case(id) {
                return Err(SessionError::UnknownCase(id.clone()));
            }
        }
        if !req.default_ratio_limit.is_finite() || req.default_ratio_limit <= 0.0 {
            return Err(SessionError::InvalidCodeCheck(
                "default_ratio_limit must be finite and positive".into(),
            ));
        }
        if let DesignCodeBasis::Eurocode3 {
            gamma_m0_milli,
            gamma_m1_milli,
            gamma_m2_milli,
            ..
        } = req.code_basis
        {
            if [gamma_m0_milli, gamma_m1_milli, gamma_m2_milli].contains(&0) {
                return Err(SessionError::InvalidCodeCheck(
                    "Eurocode partial factors must be positive".into(),
                ));
            }
        }
        let uls_cases: Vec<String> = if !req.uls_case_ids.is_empty() {
            req.uls_case_ids.clone()
        } else if let Some(dm) = dmeta.filter(|d| !d.strength_case_ids.is_empty()) {
            dm.strength_case_ids
                .iter()
                .filter(|id| is_solved_case(id))
                .cloned()
                .collect()
        } else if !all_combs.is_empty() {
            all_combs.clone()
        } else {
            all_cases.clone()
        };
        let sls_cases: Vec<String> = if !req.sls_case_ids.is_empty() {
            req.sls_case_ids.clone()
        } else if let Some(dm) = dmeta.filter(|d| !d.serviceability_case_ids.is_empty()) {
            dm.serviceability_case_ids
                .iter()
                .filter(|id| is_solved_case(id))
                .cloned()
                .collect()
        } else {
            Vec::new()
        };

        if uls_cases.is_empty() {
            return Err(SessionError::InvalidCodeCheck(
                "no solved strength cases".into(),
            ));
        }
        let all_seg_ids: Vec<u32> = entry.model.segments.iter().map(|s| s.id).collect();
        let (buf, recovery_ms) = self.query_member_stations(
            session_id,
            &all_seg_ids,
            &uls_cases,
            req.n_stations_per_segment.max(2),
        )?;

        let t_chk = Stopwatch::start();
        let mat_map: HashMap<MaterialId, &MaterialSpec> =
            entry.model.materials.iter().map(|m| (m.id, m)).collect();
        let sec_map: HashMap<SectionId, &SectionSpec> =
            entry.model.sections.iter().map(|s| (s.id, s)).collect();

        // Index contiguous slices in `buf` by (segment_id, case_idx) in one linear pass
        let mut slice_ranges: HashMap<(u32, u32), std::ops::Range<usize>> = HashMap::new();
        let n_rows = buf.len();
        let mut start = 0usize;
        while start < n_rows {
            let key = (buf.segment_ids[start], buf.case_indices[start]);
            let mut end = start + 1;
            while end < n_rows && (buf.segment_ids[end], buf.case_indices[end]) == key {
                end += 1;
            }
            slice_ranges.insert(key, start..end);
            start = end;
        }

        let support_fixed_by_joint: HashMap<JointId, [bool; 6]> = entry
            .model
            .supports
            .iter()
            .map(|s| (s.joint_id, s.fixed))
            .collect();
        let is_staad_ec3 = entry.context.mode == ss_adapters::EngineMode::StaadImportReview
            && dmeta.is_some_and(|d| d.code_name.to_ascii_uppercase().contains("1993"));
        let mut member_receipts = Vec::with_capacity(entry.model.segments.len());

        for seg in &entry.model.segments {
            let mat = mat_map[&seg.material_id];
            let sec = sec_map[&seg.section_id];
            let cat = dmeta.and_then(|d| d.catalog_profiles.get(&sec.id));
            let geom = catalog_to_steel_geom(sec, cat);
            let len = entry
                .recovery_cache
                .seg_lengths
                .get(&seg.id)
                .copied()
                .unwrap_or(1.0);
            let ov = dmeta.and_then(|d| d.member_overrides.get(&seg.id));
            let limit_ratio = ov
                .and_then(|o| o.ratio_limit)
                .unwrap_or(req.default_ratio_limit);

            let ky = ov.and_then(|o| o.ky).unwrap_or(1.0);
            let kz = ov.and_then(|o| o.kz).unwrap_or(1.0);
            let le_y = ov.and_then(|o| o.ly_m).unwrap_or(len) * ky;
            let le_z = ov.and_then(|o| o.lz_m).unwrap_or(len) * kz;
            let (l_maj, l_min, major_k, minor_k) = if !geom.axis_swapped {
                (le_z, le_y, kz, ky)
            } else {
                (le_y, le_z, ky, kz)
            };
            let l_lt =
                ov.and_then(|o| o.unl_m).unwrap_or(len) * ov.and_then(|o| o.unf).unwrap_or(1.0);
            let is_cant = ov.is_some_and(|o| o.is_cantilever);

            let t_max = geom.tw_m.max(geom.tf_m);
            let (fy_eff, grade_known) = if let Some(fy_ov) = ov.and_then(|o| o.fy_kpa) {
                (fy_ov, true)
            } else if is_staad_ec3 {
                match ov.and_then(|o| o.sgr).unwrap_or(0) {
                    0 => (if t_max <= 0.040 { 235_000.0 } else { 215_000.0 }, true),
                    1 => (if t_max <= 0.040 { 275_000.0 } else { 255_000.0 }, true),
                    2 => (if t_max <= 0.040 { 355_000.0 } else { 335_000.0 }, true),
                    _ => (mat.fy_kpa.unwrap_or(275_000.0), false),
                }
            } else {
                (mat.fy_kpa.unwrap_or(275_000.0), mat.fy_kpa.is_some())
            };

            let mut gov = GoverningReceipt {
                physical_member_id: seg.physical_member_id,
                code_basis: req.code_basis,
                status: if !grade_known {
                    CheckStatus::Hold
                } else if geom.eligibility == SectionEligibility::ElasticReferenceOnly {
                    CheckStatus::ElasticReferenceOnly
                } else {
                    CheckStatus::Pass
                },
                governing_utilization: 0.0,
                limit_ratio,
                governing_clause: "none".into(),
                governing_case_id: String::new(),
                governing_station_x_m: 0.0,
                governing_side_flag: 1,
                section_class: 1,
                concurrent_demands_kn_knm: [0.0; 6],
                material_grade_provenance: mat.provenance.clone(),
                section_provenance: sec.catalog_provenance.clone(),
                inherited_holds: entry.context.inherited_holds.clone(),
            };
            if !gov.inherited_holds.is_empty() {
                gov.status = CheckStatus::Hold;
            }

            let fy = fy_eff;
            let base_c1 = ov
                .and_then(|o| o.c1)
                .unwrap_or(if is_staad_ec3 { 1.132 } else { 1.0 });
            let rot = &entry.recovery_cache.seg_rots[&seg.id];
            match req.code_basis {
                DesignCodeBasis::Eurocode3 {
                    gamma_m0_milli,
                    gamma_m1_milli,
                    ..
                } => {
                    let cfg = Ec3Config {
                        gamma_m0: gamma_m0_milli as f64 / 1000.0,
                        gamma_m1: gamma_m1_milli as f64 / 1000.0,
                        torsion_mode: ov.and_then(|o| o.torsion_mode).unwrap_or(0),
                        staad_source_mode: is_staad_ec3,
                        biaxial_alpha: ov.and_then(|o| o.alpha),
                        biaxial_beta: ov.and_then(|o| o.beta),
                        ..Default::default()
                    };
                    let cache = build_ec3_member_cache(
                        geom, mat.e_kpa, mat.g_kpa, fy, l_maj, l_min, l_lt, cfg,
                    );
                    let ends_supported = support_fixed_by_joint
                        .get(&seg.node_i)
                        .zip(support_fixed_by_joint.get(&seg.node_j));
                    let table_b3 = |m0: f64, m1: f64| -> f64 {
                        let (large, small) = if m0.abs() >= m1.abs() {
                            (m0, m1)
                        } else {
                            (m1, m0)
                        };
                        if large.abs() > 1e-12 {
                            (0.6 + 0.4 * small / large).max(0.4)
                        } else {
                            1.0
                        }
                    };
                    for (c_idx, cid) in uls_cases.iter().enumerate() {
                        if let Some(rng) = slice_ranges.get(&(seg.id, c_idx as u32)) {
                            let mut grad = CaseMomentGradient {
                                c1_ltb: base_c1,
                                c_my: if major_k > 1.0 { 0.9 } else { 1.0 },
                                c_mz: if minor_k > 1.0 { 0.9 } else { 1.0 },
                                ..Default::default()
                            };
                            if is_staad_ec3 && !seg.is_truss {
                                if let Some((fix_i, fix_j)) = ends_supported {
                                    let comb_opt = entry.model.load_combinations.get(cid);
                                    let has_transverse_load = |plane_axis: usize| -> bool {
                                        let dir_axis = rot[plane_axis];
                                        let check_prim = |pcid: &str| -> bool {
                                            entry
                                                .model
                                                .primary_loads
                                                .get(pcid)
                                                .and_then(|lc| lc.segment_actions.get(&seg.id))
                                                .is_some_and(|acts| !acts.is_empty())
                                        };
                                        let has_any = comb_opt.map_or_else(
                                            || check_prim(cid),
                                            |c| c.factors.iter().any(|(pc, _)| check_prim(pc)),
                                        );
                                        let unrestrained = (0..3).any(|k| {
                                            dir_axis[k].abs() > 1e-12 && (!fix_i[k] || !fix_j[k])
                                        });
                                        has_any || unrestrained
                                    };
                                    let (m0_maj, m1_maj, m0_min, m1_min) = if !sec.axis_swapped {
                                        (
                                            buf.mz_knm[rng.start],
                                            buf.mz_knm[rng.end - 1],
                                            buf.my_knm[rng.start],
                                            buf.my_knm[rng.end - 1],
                                        )
                                    } else {
                                        (
                                            buf.my_knm[rng.start],
                                            buf.my_knm[rng.end - 1],
                                            buf.mz_knm[rng.start],
                                            buf.mz_knm[rng.end - 1],
                                        )
                                    };
                                    if !has_transverse_load(if !sec.axis_swapped { 1 } else { 2 }) {
                                        grad.c_my = table_b3(m0_maj, m1_maj);
                                    }
                                    if !has_transverse_load(if !sec.axis_swapped { 2 } else { 1 }) {
                                        grad.c_mz = table_b3(m0_min, m1_min);
                                    }
                                }
                            }
                            let is_truss = seg.is_truss;
                            sweep_stations_for_case(
                                cid,
                                &buf,
                                rng.clone(),
                                limit_ratio,
                                |n, vy, vz, tx, my, mz| {
                                    let (vy, vz, tx, my, mz) = if is_truss {
                                        (0.0, 0.0, 0.0, 0.0, 0.0)
                                    } else {
                                        (vy, vz, tx, my, mz)
                                    };
                                    eval_ec3_station(
                                        &cache,
                                        &grad,
                                        n,
                                        vy,
                                        vz,
                                        tx,
                                        my,
                                        mz,
                                        limit_ratio,
                                    )
                                },
                                &mut gov,
                            );
                        }
                    }
                }
                DesignCodeBasis::Bs5950 => {
                    let grad = CaseMomentGradient {
                        c1_ltb: base_c1,
                        ..Default::default()
                    };
                    let cache = build_bs5950_member_cache(
                        geom,
                        mat.e_kpa,
                        BsSteelGrade::S275,
                        mat.fy_kpa,
                        l_maj,
                        l_min,
                        l_lt,
                        is_cant,
                    );
                    let is_truss = seg.is_truss;
                    for (c_idx, cid) in uls_cases.iter().enumerate() {
                        if let Some(rng) = slice_ranges.get(&(seg.id, c_idx as u32)) {
                            sweep_stations_for_case(
                                cid,
                                &buf,
                                rng.clone(),
                                limit_ratio,
                                |n, vy, vz, tx, my, mz| {
                                    let (vy, vz, tx, my, mz) = if is_truss {
                                        (0.0, 0.0, 0.0, 0.0, 0.0)
                                    } else {
                                        (vy, vz, tx, my, mz)
                                    };
                                    eval_bs5950_station(
                                        &cache,
                                        &grad,
                                        n,
                                        vy,
                                        vz,
                                        tx,
                                        my,
                                        mz,
                                        limit_ratio,
                                    )
                                },
                                &mut gov,
                            );
                        }
                    }
                }
                DesignCodeBasis::Aisc360 { method, .. } => {
                    let cache = build_aisc_member_cache(
                        geom, mat.e_kpa, fy, l_maj, l_min, l_lt, is_cant, method,
                    );
                    let is_truss = seg.is_truss;
                    for (c_idx, cid) in uls_cases.iter().enumerate() {
                        if let Some(rng) = slice_ranges.get(&(seg.id, c_idx as u32)) {
                            sweep_stations_for_case(
                                cid,
                                &buf,
                                rng.clone(),
                                limit_ratio,
                                |n, vy, vz, tx, my, mz| {
                                    let (vy, vz, tx, my, mz) = if is_truss {
                                        (0.0, 0.0, 0.0, 0.0, 0.0)
                                    } else {
                                        (vy, vz, tx, my, mz)
                                    };
                                    eval_aisc_station(
                                        &cache,
                                        1.0,
                                        n,
                                        vy,
                                        vz,
                                        tx,
                                        my,
                                        mz,
                                        limit_ratio,
                                    )
                                },
                                &mut gov,
                            );
                        }
                    }
                }
            }
            member_receipts.push(gov);
        }

        // SLS deflection checks across requested SLS cases (including continuous interior station translations)
        let mut serviceability_receipts = Vec::new();
        if !sls_cases.is_empty() {
            let joint_coords: BTreeMap<JointId, [f64; 3]> = entry
                .model
                .joints
                .iter()
                .map(|j| (j.id, j.coords_m))
                .collect();
            let sls_solved: Vec<(&str, &BTreeMap<JointId, [f64; 6]>)> = sls_cases
                .iter()
                .filter_map(|cid| {
                    entry
                        .output
                        .combinations
                        .get(cid)
                        .or_else(|| entry.output.primary_cases.get(cid))
                        .map(|sc| (cid.as_str(), &sc.joint_displacements))
                })
                .collect();

            let sls_seg_ids: Vec<u32> = entry
                .model
                .segments
                .iter()
                .filter(|seg| {
                    dmeta
                        .and_then(|d| d.member_overrides.get(&seg.id))
                        .and_then(|o| o.dff_ratio)
                        .is_some()
                })
                .map(|seg| seg.id)
                .collect();
            type SlsStationPt = (f64, [f64; 3]);
            let mut sls_pts_by_seg_case: HashMap<(u32, usize), Vec<SlsStationPt>> = HashMap::new();
            if !sls_seg_ids.is_empty() {
                if let Ok((sls_buf, _)) = self.query_member_stations(
                    session_id,
                    &sls_seg_ids,
                    &sls_cases,
                    req.n_stations_per_segment.max(2),
                ) {
                    let seg_rots = &entry.recovery_cache.seg_rots;
                    for i in 0..sls_buf.len() {
                        let sid = sls_buf.segment_ids[i];
                        let c_idx = sls_buf.case_indices[i] as usize;
                        let r = &seg_rots[&sid];
                        let (lx, ly, lz) = (sls_buf.ux_m[i], sls_buf.uy_m[i], sls_buf.uz_m[i]);
                        let u_glob = [
                            r[0][0] * lx + r[1][0] * ly + r[2][0] * lz,
                            r[0][1] * lx + r[1][1] * ly + r[2][1] * lz,
                            r[0][2] * lx + r[1][2] * ly + r[2][2] * lz,
                        ];
                        sls_pts_by_seg_case
                            .entry((sid, c_idx))
                            .or_default()
                            .push((sls_buf.span_ratio[i], u_glob));
                    }
                }
            }

            type SlsCaseInput<'a> = (&'a str, &'a BTreeMap<JointId, [f64; 6]>, &'a [SlsStationPt]);
            let empty_pts: Vec<SlsStationPt> = Vec::new();
            for seg in &entry.model.segments {
                let ov = dmeta.and_then(|d| d.member_overrides.get(&seg.id));
                let Some(dff) = ov.and_then(|o| o.dff_ratio) else {
                    continue;
                };
                let dj1 = ov.and_then(|o| o.dj1_joint).unwrap_or(seg.node_i);
                let dj2 = ov.and_then(|o| o.dj2_joint).unwrap_or(seg.node_j);
                let is_cant = ov.is_some_and(|o| o.is_cantilever);
                let p1 = joint_coords.get(&dj1).copied().unwrap_or([0.0; 3]);
                let p2 = joint_coords.get(&dj2).copied().unwrap_or([1.0, 0.0, 0.0]);
                let span_m =
                    ((p2[0] - p1[0]).powi(2) + (p2[1] - p1[1]).powi(2) + (p2[2] - p1[2]).powi(2))
                        .sqrt()
                        .max(1e-6);

                let sls_inputs: Vec<SlsCaseInput<'_>> = sls_solved
                    .iter()
                    .enumerate()
                    .map(|(c_idx, &(cid, jd))| {
                        let pts = sls_pts_by_seg_case
                            .get(&(seg.id, c_idx))
                            .map(Vec::as_slice)
                            .unwrap_or(empty_pts.as_slice());
                        (cid, jd, pts)
                    })
                    .collect();

                serviceability_receipts.push(evaluate_span_serviceability(
                    seg.physical_member_id,
                    is_cant,
                    span_m,
                    dff,
                    dj1,
                    dj2,
                    &joint_coords,
                    &sls_inputs,
                ));
            }
        }

        let checks_ms = t_chk.elapsed_ms();
        let (mut max_u, mut gov_mem, mut gov_cid, mut fails, mut holds) =
            (0.0_f64, 0u32, String::new(), 0usize, 0usize);
        for r in &member_receipts {
            if r.governing_utilization > max_u {
                max_u = r.governing_utilization;
                gov_mem = r.physical_member_id;
                gov_cid = r.governing_case_id.clone();
            }
            if r.status == CheckStatus::Fail {
                fails += 1;
            }
            if matches!(
                r.status,
                CheckStatus::Hold | CheckStatus::ElasticReferenceOnly
            ) {
                holds += 1;
            }
        }

        Ok(CodeCheckBundle {
            code_basis: req.code_basis,
            uls_case_count: uls_cases.len(),
            sls_case_count: sls_cases.len(),
            station_eval_count: buf.len(),
            recovery_ms,
            checks_ms,
            max_utilization: max_u,
            governing_member_id: gov_mem,
            governing_case_id: gov_cid,
            fail_count: fails,
            hold_count: holds,
            member_receipts,
            serviceability_receipts,
        })
    }
}
