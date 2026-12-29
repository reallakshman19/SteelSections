use js_sys::{Float64Array, Object, Reflect, Uint32Array, Uint8Array};
use serde::de::DeserializeOwned;
use ss_session::{CodeCheckRequest, EngineSession, SolveOptions};
use wasm_bindgen::prelude::*;

fn to_js_err(e: impl std::fmt::Display) -> JsValue {
    JsValue::from_str(&e.to_string())
}

#[wasm_bindgen]
pub fn solve_soil_json(payload: &str) -> Result<String, JsValue> {
    ss_soil::transport::solve_soil_json(payload).map_err(to_js_err)
}

fn optional_arg<T: Default + DeserializeOwned>(value: JsValue) -> Result<T, JsValue> {
    if value.is_null() || value.is_undefined() {
        return Ok(T::default());
    }
    serde_wasm_bindgen::from_value(value).map_err(to_js_err)
}

#[wasm_bindgen]
pub struct WasmEngine {
    inner: EngineSession,
}

impl Default for WasmEngine {
    fn default() -> Self {
        Self::new()
    }
}

#[wasm_bindgen]
impl WasmEngine {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self {
            inner: EngineSession::new(),
        }
    }

    pub fn set_revision(&mut self, revision: u32) {
        self.inner.set_revision(revision as u64);
    }

    pub fn validate_and_compile(
        &mut self,
        payload_bytes: &[u8],
        revision: u32,
    ) -> Result<JsValue, JsValue> {
        let decoded = ss_adapters::decode_payload(payload_bytes).map_err(to_js_err)?;
        let receipt = self.inner.validate_and_compile(decoded, revision as u64);
        serde_wasm_bindgen::to_value(&receipt).map_err(to_js_err)
    }

    pub fn begin_solve(&mut self, compiled_id: u32, opts_js: JsValue) -> Result<u32, JsValue> {
        let opts: SolveOptions = optional_arg(opts_js)?;
        self.inner
            .begin_solve(compiled_id as u64, opts)
            .map(|id| id as u32)
            .map_err(to_js_err)
    }

    pub fn step_solve(&mut self, session_id: u32, unit_budget: u32) -> Result<JsValue, JsValue> {
        let status = self
            .inner
            .step_solve(session_id as u64, unit_budget as usize)
            .map_err(to_js_err)?;
        serde_wasm_bindgen::to_value(&status).map_err(to_js_err)
    }

    pub fn query_member_stations(
        &self,
        session_id: u32,
        segment_ids: &[u32],
        case_ids_js: JsValue,
        n_uniform: u32,
    ) -> Result<Object, JsValue> {
        let case_ids: Vec<String> = optional_arg(case_ids_js)?;
        let (buf, recovery_ms) = self
            .inner
            .query_member_stations(
                session_id as u64,
                segment_ids,
                &case_ids,
                n_uniform as usize,
            )
            .map_err(to_js_err)?;

        let out = Object::new();
        Reflect::set(&out, &"recovery_ms".into(), &JsValue::from_f64(recovery_ms))?;
        Reflect::set(
            &out,
            &"segment_ids".into(),
            &Uint32Array::new_from_slice(&buf.segment_ids),
        )?;
        Reflect::set(
            &out,
            &"case_indices".into(),
            &Uint32Array::new_from_slice(&buf.case_indices),
        )?;
        Reflect::set(
            &out,
            &"side_flag".into(),
            &Uint8Array::new_from_slice(&buf.side_flag),
        )?;

        let set_f64 = |k: &str, v: &[f64]| -> Result<(), JsValue> {
            Reflect::set(
                &out,
                &JsValue::from_str(k),
                &Float64Array::new_from_slice(v),
            )?;
            Ok(())
        };
        set_f64("station_x_m", &buf.station_x_m)?;
        set_f64("span_ratio", &buf.span_ratio)?;
        set_f64("n_kn", &buf.n_kn)?;
        set_f64("vy_kn", &buf.vy_kn)?;
        set_f64("vz_kn", &buf.vz_kn)?;
        set_f64("tx_knm", &buf.tx_knm)?;
        set_f64("my_knm", &buf.my_knm)?;
        set_f64("mz_knm", &buf.mz_knm)?;
        set_f64("ux_m", &buf.ux_m)?;
        set_f64("uy_m", &buf.uy_m)?;
        set_f64("uz_m", &buf.uz_m)?;
        set_f64("rx_rad", &buf.rx_rad)?;
        set_f64("ry_rad", &buf.ry_rad)?;
        set_f64("rz_rad", &buf.rz_rad)?;
        Ok(out)
    }

    pub fn run_code_checks(&self, session_id: u32, req_js: JsValue) -> Result<JsValue, JsValue> {
        let req: CodeCheckRequest = optional_arg(req_js)?;
        let bundle = self
            .inner
            .run_code_checks(session_id as u64, &req)
            .map_err(to_js_err)?;
        serde_wasm_bindgen::to_value(&bundle).map_err(to_js_err)
    }

    pub fn export_verified_bundle(&self, session_id: u32) -> Result<Object, JsValue> {
        let b = self
            .inner
            .export_verified_bundle(session_id as u64)
            .map_err(to_js_err)?;
        let out = Object::new();
        Reflect::set(&out, &"bytes".into(), &Uint8Array::new_from_slice(&b.bytes))?;
        Reflect::set(
            &out,
            &"blake3_hex".into(),
            &JsValue::from_str(&b.blake3_hex),
        )?;
        Reflect::set(
            &out,
            &"byte_len".into(),
            &JsValue::from_f64(b.bytes.len() as f64),
        )?;
        Reflect::set(&out, &"encode_ms".into(), &JsValue::from_f64(b.encode_ms))?;
        Ok(out)
    }
}
