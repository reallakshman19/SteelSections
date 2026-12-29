from __future__ import annotations
import contextlib, contextvars, time, tracemalloc
from dataclasses import dataclass, field
from typing import Any, Iterator

_ACTIVE_PROFILER: contextvars.ContextVar[StageProfiler | None] = contextvars.ContextVar("ss_active_stage_profiler", default=None)

@dataclass
class StageStat:
    total_ms: float = 0.0
    calls: int = 0
    max_ms: float = 0.0
    def record(self, dt_ms: float) -> None:
        self.total_ms += dt_ms
        self.calls += 1
        if dt_ms > self.max_ms:
            self.max_ms = dt_ms

@dataclass
class StageProfiler:
    workload_id: str
    stages: dict[str, StageStat] = field(default_factory=dict)
    counters: dict[str, int | float | bool | str] = field(default_factory=dict)
    wall_ms: float = 0.0
    py_peak_alloc_bytes: int = 0
    vm_hwm_kb: int | None = None

    def record_stage(self, name: str, dt_ms: float) -> None:
        stat = self.stages.setdefault(name, StageStat())
        stat.record(dt_ms)

    def inc(self, key: str, delta: int | float = 1) -> None:
        self.counters[key] = self.counters.get(key, 0) + delta

    def set_metric(self, key: str, value: int | float | bool | str) -> None:
        self.counters[key] = value

    def to_dict(self) -> dict[str, Any]:
        return {
            "workload_id": self.workload_id,
            "wall_ms": round(self.wall_ms, 4),
            "py_peak_alloc_bytes": self.py_peak_alloc_bytes,
            "vm_hwm_kb": self.vm_hwm_kb,
            "counters": dict(self.counters),
            "stages_ms": {k: {"total_ms": round(v.total_ms, 4), "calls": v.calls, "max_ms": round(v.max_ms, 4)} for k, v in sorted(self.stages.items())},
        }

def _read_linux_vm_hwm_kb() -> int | None:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1])
    except OSError:
        return None
    return None

@contextlib.contextmanager
def profile_run(workload_id: str, track_py_alloc: bool = True) -> Iterator[StageProfiler]:
    prof = StageProfiler(workload_id=workload_id)
    token = _ACTIVE_PROFILER.set(prof)
    started_tm = False
    if track_py_alloc and not tracemalloc.is_tracing():
        tracemalloc.start()
        started_tm = True
    elif track_py_alloc:
        tracemalloc.reset_peak()
    t0 = time.perf_counter()
    try:
        yield prof
    finally:
        prof.wall_ms = (time.perf_counter() - t0) * 1000.0
        if track_py_alloc:
            _, peak = tracemalloc.get_traced_memory()
            prof.py_peak_alloc_bytes = peak
            if started_tm:
                tracemalloc.stop()
        prof.vm_hwm_kb = _read_linux_vm_hwm_kb()
        _ACTIVE_PROFILER.reset(token)

@contextlib.contextmanager
def measure_stage(stage_name: str) -> Iterator[None]:
    prof = _ACTIVE_PROFILER.get()
    if prof is None:
        yield
        return
    t0 = time.perf_counter()
    try:
        yield
    finally:
        prof.record_stage(stage_name, (time.perf_counter() - t0) * 1000.0)

def record_metric(key: str, value: int | float | bool | str) -> None:
    prof = _ACTIVE_PROFILER.get()
    if prof is not None:
        prof.set_metric(key, value)

def inc_counter(key: str, delta: int | float = 1) -> None:
    prof = _ACTIVE_PROFILER.get()
    if prof is not None:
        prof.inc(key, delta)
