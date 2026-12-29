from __future__ import annotations
import json
from typing import Any
import ss_py
from steelsections.telemetry.stage_profiler import measure_stage, record_metric

class RustEngineAdapter:
    def __init__(self) -> None:
        self._session = ss_py.PyEngineSession()
        self._rev = 0

    def solve_and_recover(
        self, payload_dict: dict[str, Any], n_stations: int = 14,
        segment_ids: list[int] | None = None, case_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        self._rev += 1
        payload_bytes = json.dumps(payload_dict).encode("utf-8")
        with measure_stage("rust_compile"):
            comp = json.loads(self._session.validate_and_compile(payload_bytes, self._rev))
        record_metric("topology_cache_hit", comp["timings"]["topology_cache_hit"])
        record_metric("n_free_dofs", comp["timings"]["n_free_dofs"])
        if comp["has_blocking_error"]:
            return {"status": "blocked", "compile_receipt": comp}

        with measure_stage("rust_solve"):
            summary = json.loads(self._session.solve_all(comp["compiled_id"], n_stations))
        sid = summary["session_id"]
        resolved_cases = case_ids if case_ids is not None else self._session.list_case_ids(sid)

        with measure_stage("rust_bulk_station_recovery"):
            stations_np = self._session.query_stations_numpy(sid, segment_ids or [], resolved_cases, n_stations)
        record_metric("station_eval_count", int(len(stations_np["station_x_m"])))

        with measure_stage("rust_export_verified"):
            export_bytes, blake3_hex, encode_ms = self._session.export_verified_json(sid)
        return {
            "status": "ok", "compile_receipt": comp, "summary": summary,
            "bundle": json.loads(export_bytes.decode("utf-8")),
            "case_ids": resolved_cases, "stations_np": stations_np,
            "export_blake3": blake3_hex, "export_encode_ms": encode_ms,
        }
