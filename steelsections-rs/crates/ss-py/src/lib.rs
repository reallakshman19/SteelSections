use numpy::IntoPyArray;
use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::types::PyDict;
use ss_session::{CodeCheckRequest, EngineSession, SolveOptions, StepStatus};

fn to_py_err(e: impl std::fmt::Display) -> PyErr {
    PyRuntimeError::new_err(e.to_string())
}

#[pyclass]
struct PyEngineSession {
    inner: EngineSession,
}

#[pymethods]
impl PyEngineSession {
    #[new]
    fn new() -> Self {
        Self {
            inner: EngineSession::new(),
        }
    }

    fn set_revision(&mut self, revision: u64) {
        self.inner.set_revision(revision);
    }

    fn validate_and_compile(&mut self, payload_bytes: &[u8], revision: u64) -> PyResult<String> {
        let decoded = ss_adapters::decode_payload(payload_bytes).map_err(to_py_err)?;
        let receipt = self.inner.validate_and_compile(decoded, revision);
        serde_json::to_string(&receipt).map_err(to_py_err)
    }

    fn solve_all(&mut self, compiled_id: u64, n_stations: usize) -> PyResult<String> {
        let opts = SolveOptions {
            n_stations_per_segment: n_stations,
        };
        let sid = self
            .inner
            .begin_solve(compiled_id, opts)
            .map_err(to_py_err)?;
        loop {
            match self.inner.step_solve(sid, usize::MAX).map_err(to_py_err)? {
                StepStatus::Completed(summary) => {
                    return serde_json::to_string(&summary).map_err(to_py_err)
                }
                StepStatus::InProgress { .. } => continue,
                StepStatus::Cancelled => return Err(PyRuntimeError::new_err("Solve cancelled")),
            }
        }
    }

    fn list_case_ids(&self, session_id: u64) -> PyResult<Vec<String>> {
        self.inner.list_case_ids(session_id).map_err(to_py_err)
    }

    fn query_stations_numpy<'py>(
        &self,
        py: Python<'py>,
        session_id: u64,
        segment_ids: Vec<u32>,
        case_ids: Vec<String>,
        n_uniform: usize,
    ) -> PyResult<Bound<'py, PyDict>> {
        py.import("numpy").map_err(|e| {
            PyRuntimeError::new_err(format!("numpy is required for query_stations_numpy: {e}"))
        })?;
        let (buf, recovery_ms) = self
            .inner
            .query_member_stations(session_id, &segment_ids, &case_ids, n_uniform)
            .map_err(to_py_err)?;
        let d = PyDict::new(py);
        d.set_item("recovery_ms", recovery_ms)?;
        d.set_item("segment_ids", buf.segment_ids.into_pyarray(py))?;
        d.set_item("case_indices", buf.case_indices.into_pyarray(py))?;
        d.set_item("station_x_m", buf.station_x_m.into_pyarray(py))?;
        d.set_item("span_ratio", buf.span_ratio.into_pyarray(py))?;
        d.set_item("side_flag", buf.side_flag.into_pyarray(py))?;
        d.set_item("n_kn", buf.n_kn.into_pyarray(py))?;
        d.set_item("vy_kn", buf.vy_kn.into_pyarray(py))?;
        d.set_item("vz_kn", buf.vz_kn.into_pyarray(py))?;
        d.set_item("tx_knm", buf.tx_knm.into_pyarray(py))?;
        d.set_item("my_knm", buf.my_knm.into_pyarray(py))?;
        d.set_item("mz_knm", buf.mz_knm.into_pyarray(py))?;
        d.set_item("ux_m", buf.ux_m.into_pyarray(py))?;
        d.set_item("uy_m", buf.uy_m.into_pyarray(py))?;
        d.set_item("uz_m", buf.uz_m.into_pyarray(py))?;
        d.set_item("rx_rad", buf.rx_rad.into_pyarray(py))?;
        d.set_item("ry_rad", buf.ry_rad.into_pyarray(py))?;
        d.set_item("rz_rad", buf.rz_rad.into_pyarray(py))?;
        Ok(d)
    }

    fn run_code_checks_json(&self, session_id: u64, req_json: Option<&str>) -> PyResult<String> {
        let req: CodeCheckRequest = match req_json {
            Some(s) => serde_json::from_str(s).map_err(to_py_err)?,
            None => CodeCheckRequest::default(),
        };
        let bundle = self
            .inner
            .run_code_checks(session_id, &req)
            .map_err(to_py_err)?;
        serde_json::to_string(&bundle).map_err(to_py_err)
    }

    fn export_verified_json(&self, session_id: u64) -> PyResult<(Vec<u8>, String, f64)> {
        let b = self
            .inner
            .export_verified_bundle(session_id)
            .map_err(to_py_err)?;
        Ok((b.bytes, b.blake3_hex, b.encode_ms))
    }
}

#[pyfunction]
fn solve_soil_json(payload: &str) -> PyResult<String> {
    ss_soil::transport::solve_soil_json(payload).map_err(to_py_err)
}

#[pymodule]
fn ss_py(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyEngineSession>()?;
    m.add_function(wrap_pyfunction!(solve_soil_json, m)?)?;
    Ok(())
}
