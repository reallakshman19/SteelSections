"""Independent baseline generator & FEA timing/resource benchmarker (STR-01).

Generates labeled synthetic 2-tier multi-bay pipe racks (250 / 1,000 / 5,000 / 10,000 members),
runs native CPython FEModel3D stage timings, and supports Pyodide WASM / Chromium replay.
"""
from __future__ import annotations

import argparse
import json
import math
import time
import tracemalloc
from pathlib import Path
from typing import Any

from core.analysis_settings import AnalysisSettings
from core.frame_topology import SUPPORT_TYPES, SupportInput
from core.template_converter import solve_workbench_v2, support_input_to_workbench_v2
from core.workbench_schema import (
    ArrayDef,
    ArrayInstance,
    FoundationSpec,
    GridSpec,
    InterfaceLoad,
    JointPort,
    PhysicalMember,
    ProjectModel,
    SupportAssembly,
    compute_model_hashes,
    validate_solve_ready,
)


def generate_synthetic_rack(
    target_members: int = 250,
    n_combos: int = 10,
    *,
    bay_len_m: float = 6.0,
    width_m: float = 4.0,
    tier1_y_m: float = 3.5,
    tier2_y_m: float = 5.5,
) -> ProjectModel:
    """Build a labeled synthetic 2-tier 3D pipe-rack ProjectModel (~target_members, exact XYZ ports)."""
    n_bents = max(2, round((target_members + 6) / 12))
    ports: list[JointPort] = []
    members: list[PhysicalMember] = []
    supports: list[SupportAssembly] = []
    foundations: list[FoundationSpec] = []
    loads: list[InterfaceLoad] = []

    z_stations = tuple(round(i * bay_len_m, 6) for i in range(n_bents))
    x_stations = (0.0, round(width_m, 6))
    y_stations = (0.0, round(tier1_y_m, 6), round(tier2_y_m, 6))

    port_xyz: dict[str, tuple[float, float, float]] = {}

    def add_port(pid: str, x: float, y: float, z: float, kind: str = "welded_moment") -> str:
        xyz = (round(x, 6), round(y, 6), round(z, 6))
        port_xyz[pid] = xyz
        ports.append(JointPort(id=pid, xyz_m=xyz, connection_kind=kind))
        return pid

    def add_mem(mid: str, pi: str, pj: str, sec: str, role: str, span_id: str, pinned: bool = False) -> None:
        xi, yi, zi = port_xyz[pi]
        xj, yj, zj = port_xyz[pj]
        L = math.dist((xi, yi, zi), (xj, yj, zj))
        ri = (False, False, False, True, True, True) if pinned else (False,) * 6
        rj = (False, False, False, False, True, True) if pinned else (False,) * 6
        members.append(
            PhysicalMember(
                id=mid,
                ni_port=pi,
                nj_port=pj,
                xi_m=xi,
                yi_m=yi,
                zi_m=zi,
                xj_m=xj,
                yj_m=yj,
                zj_m=zj,
                section=sec,
                role=role,
                physical_span_id=span_id,
                Le_x_m=L,
                Le_y_m=L,
                L_ltb_m=L,
                releases_i=ri,  # type: ignore[arg-type]
                releases_j=rj,  # type: ignore[arg-type]
                pinned=pinned,
                provenance={"synthetic_benchmark": True},
            )
        )

    for b, zv in enumerate(z_stations):
        b_l0 = add_port(f"P_B{b}_L0", 0.0, 0.0, zv)
        b_r0 = add_port(f"P_B{b}_R0", width_m, 0.0, zv)
        b_l1 = add_port(f"P_B{b}_L1", 0.0, tier1_y_m, zv)
        b_r1 = add_port(f"P_B{b}_R1", width_m, tier1_y_m, zv)
        b_l2 = add_port(f"P_B{b}_L2", 0.0, tier2_y_m, zv)
        b_r2 = add_port(f"P_B{b}_R2", width_m, tier2_y_m, zv)

        add_mem(f"COL_L1_B{b}", b_l0, b_l1, "UC 203x203x46", "column", f"COL_L_B{b}")
        add_mem(f"COL_L2_B{b}", b_l1, b_l2, "UC 203x203x46", "column", f"COL_L_B{b}")
        add_mem(f"COL_R1_B{b}", b_r0, b_r1, "UC 203x203x46", "column", f"COL_R_B{b}")
        add_mem(f"COL_R2_B{b}", b_r1, b_r2, "UC 203x203x46", "column", f"COL_R_B{b}")
        add_mem(f"BM_T1_B{b}", b_l1, b_r1, "UB 254x146x37", "beam", f"BM_T1_B{b}")
        add_mem(f"BM_T2_B{b}", b_l2, b_r2, "UB 254x146x37", "beam", f"BM_T2_B{b}")

        for side, pid, xv in (("L", b_l0, 0.0), ("R", b_r0, width_m)):
            f_id = f"FND_{side}_B{b}"
            s_id = f"SUP_{side}_B{b}"
            supports.append(SupportAssembly(id=s_id, port_id=pid, xyz_m=(xv, 0.0, zv), foundation_id=f_id))
            foundations.append(
                FoundationSpec(
                    id=f_id,
                    foundation_type="isolated",
                    support_ids=(s_id,),
                    center_xz_m=(xv, zv),
                    q_allow_kpa=150.0,
                    mu_soil=0.45,
                )
            )

        loads.append(
            InterfaceLoad(
                id=f"LD_B{b}_T1",
                label=f"RackLoad_B{b}",
                target_type="port",
                target_id=b_l1,
                xyz_m=port_xyz[b_l1],
                interface_kind="shoe",
                actions_by_case={
                    "D": {"FY": -18.0},
                    "T": {"FZ": 5.4},
                    "W": {"FX": 4.0},
                },
            )
        )

        if b > 0:
            add_mem(f"GRD_L1_B{b}", f"P_B{b-1}_L1", b_l1, "UB 203x133x25", "girder", f"GRD_L1_B{b}")
            add_mem(f"GRD_R1_B{b}", f"P_B{b-1}_R1", b_r1, "UB 203x133x25", "girder", f"GRD_R1_B{b}")
            add_mem(f"GRD_L2_B{b}", f"P_B{b-1}_L2", b_l2, "UB 203x133x25", "girder", f"GRD_L2_B{b}")
            add_mem(f"GRD_R2_B{b}", f"P_B{b-1}_R2", b_r2, "UB 203x133x25", "girder", f"GRD_R2_B{b}")
            add_mem(f"BR_L_B{b}", f"P_B{b-1}_L0", b_l1, "EA 75x75x8", "brace", f"BR_L_B{b}", pinned=True)
            add_mem(f"BR_R_B{b}", f"P_B{b-1}_R0", b_r1, "EA 75x75x8", "brace", f"BR_R_B{b}", pinned=True)

    uls_combos = {f"ULS{i}": {"D": 1.2 + 0.02 * i, "T": 1.0, "W": 1.0 if i % 2 else -1.0} for i in range(1, max(n_combos - 1, 2))}
    sls_combos = {"SLS1": {"D": 1.0, "T": 1.0, "W": 1.0}}
    if len(uls_combos) + len(sls_combos) < n_combos:
        sls_combos["SLS2"] = {"D": 1.0, "T": -1.0}

    return ProjectModel(
        project_id=f"SYNTH-RACK-{len(members)}",
        grid=GridSpec(x_stations_m=x_stations, y_elevations_m=y_stations, z_stations_m=z_stations),
        array_defs=(ArrayDef(id="ADEF-RACK", template_id="2-Tier-Bent", plane="XY", parameters={"width_m": width_m}),),
        array_instances=tuple(ArrayInstance(id=f"ARR-B{b}", array_def_id="ADEF-RACK", station_xyz_m=(0.0, 0.0, zv)) for b, zv in enumerate(z_stations)),
        joint_ports=tuple(ports),
        members=tuple(members),
        supports=tuple(supports),
        foundations=tuple(foundations),
        interface_loads=tuple(loads),
        load_combinations={"ULS": uls_combos, "SLS": sls_combos},
        metadata={"synthetic_benchmark": True, "target_members": target_members, "include_self_weight": True},
    )


def benchmark_native_fea(model: ProjectModel, *, measure_memory: bool = False) -> dict[str, Any]:
    """Exact production workbench path, including stability/LTB/components and all output.
    Wall time measured without tracemalloc instrumentation distortion; report
    Python heap separately via measure_memory=True on a paired call.
    """
    from dataclasses import replace as dc_replace
    from core.template_converter import solve_workbench_v2
    from core.workbench_solver import clear_linear_solve_cache

    clear_linear_solve_cache()
    t0 = time.perf_counter()
    result = solve_workbench_v2(model)
    total = (time.perf_counter() - t0) * 1000.0
    timings = result["phase_timings_ms"]
    eq = result["equilibrium_by_combo"]

    cache_hit_ms = None
    if model.interface_loads:
        ld0 = model.interface_loads[0]
        fc_key = next(iter(ld0.actions_by_case))
        mut_actions = {k: {ck: (cv * 1.05 if k == fc_key else cv) for ck, cv in cmap.items()} for k, cmap in ld0.actions_by_case.items()}
        mut_model = dc_replace(model, interface_loads=(dc_replace(ld0, actions_by_case=mut_actions), *model.interface_loads[1:]))
        t_ch0 = time.perf_counter()
        ch_res = solve_workbench_v2(mut_model)
        cache_hit_ms = {
            "total_ms": round((time.perf_counter() - t_ch0) * 1000.0, 2),
            "cache_hit": bool(ch_res.get("stiffness_cache_hit")),
            "assemble_ms": round(ch_res["phase_timings_ms"].get("assemble", 0.0), 2),
            "solve_ms": round(ch_res["phase_timings_ms"].get("solve", 0.0), 2),
            "stability_ms": round(ch_res["phase_timings_ms"].get("stability", 0.0), 2),
        }

    peak_mib = None
    if measure_memory:
        clear_linear_solve_cache()
        tracemalloc.start()
        try:
            _ = solve_workbench_v2(model)
            _cur, peak = tracemalloc.get_traced_memory()
            peak_mib = round(peak / (1024.0 * 1024.0), 3)
        finally:
            tracemalloc.stop()

    return {
        "project_id": model.project_id,
        "synthetic_benchmark": bool(model.metadata.get("synthetic_benchmark", False)),
        "nodes": len(model.joint_ports),
        "members": len(model.members),
        "supports": len(model.supports),
        "unconstrained_dofs": 6 * len(model.joint_ports) - sum(sum(s.restraint_6dof) for s in model.supports),
        "combos": len(eq),
        "validate_ms": round(timings["validate"], 2),
        "compile_ms": round(timings["compile"], 2),
        "assemble_ms": round(timings.get("assemble", 0.0), 2),
        "solve_ms": round(timings["solve"], 2),
        "postprocess_ms": round(timings.get("postprocess", timings.get("results", 0.0)), 2),
        "stability_ms": round(timings.get("stability", 0.0), 2),
        "ltb_ms": round(timings.get("ltb", 0.0), 2),
        "components_ms": round(timings.get("components_and_equilibrium", 0.0), 2),
        "phase_timings_ms": {k: round(v, 2) for k, v in timings.items()},
        "total_ms": round(total, 2),
        "cache_hit_resolve": cache_hit_ms,
        "paired_peak_mib": peak_mib,
        "equilibrium_residual_kn": max(v["force_norm_kn"] for v in eq.values()),
        "equilibrium_residual_knm": max(v["moment_norm_knm"] for v in eq.values()),
        "equilibrium_by_combo": eq,
        "stability_status": result["elastic_stability"]["status"],
        "stability_alpha_cr": result["elastic_stability"].get("alpha_cr"),
        "coverage": result["component_design"]["coverage"],
    }


def benchmark_legacy_templates() -> list[dict[str, Any]]:
    rows = []
    for typ in SUPPORT_TYPES:
        inp = SupportInput(typ, 2.5, 1.8, "UC 152x152x30", "UB 203x133x25", 35.0, 10.5, 8.0, 45.0, 4.0)
        t0 = time.perf_counter()
        pm = support_input_to_workbench_v2(inp, {"code_basis": "BS5950_BS8110_LEGACY", "grade": "S275", "weld_leg_mm": 8})
        conv_ms = (time.perf_counter() - t0) * 1000.0
        t1 = time.perf_counter()
        res = solve_workbench_v2(pm)
        solve_ms = (time.perf_counter() - t1) * 1000.0
        hashes = compute_model_hashes(pm)
        rows.append({
            "support_type": typ,
            "members": len(pm.members),
            "nodes": len(pm.joint_ports),
            "convert_ms": round(conv_ms, 3),
            "solve_ms": round(solve_ms, 3),
            "max_defl_mm": round(res["max_defl_mm"], 6),
            "canonical_sha256": hashes["canonical_sha256"][:16],
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="SteelSections STR-03 production native benchmark")
    parser.add_argument("--sizes", default="250,1000,5000", help="Comma-separated synthetic member targets")
    parser.add_argument("--combos", default="10,30", help="Comma-separated load combination counts")
    parser.add_argument("--memory", action="store_true", help="Run paired tracemalloc peak heap pass separately from timing")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output file")
    args = parser.parse_args()

    sizes = [int(s.strip()) for s in args.sizes.split(",") if s.strip()]
    combo_counts = [int(c.strip()) for c in args.combos.split(",") if c.strip()]
    report: dict[str, Any] = {
        "templates": benchmark_legacy_templates(),
        "synthetic_fea_native": [],
    }
    for sz in sizes:
        for n_c in combo_counts:
            rack = generate_synthetic_rack(sz, n_combos=n_c)
            res = benchmark_native_fea(rack, measure_memory=args.memory)
            report["synthetic_fea_native"].append(res)
            print(
                f"[STR-03 bench] {res['project_id']} x{n_c}c: {res['unconstrained_dofs']} DOFs, "
                f"asm={res['assemble_ms']}ms, solve={res['solve_ms']}ms, post={res['postprocess_ms']}ms, "
                f"stab={res['stability_ms']}ms, total={res['total_ms']}ms, peak={res['paired_peak_mib']}MiB",
                flush=True,
            )

    txt = json.dumps(report, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
