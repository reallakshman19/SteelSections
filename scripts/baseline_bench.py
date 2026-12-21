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


def benchmark_native_fea(model: ProjectModel) -> dict[str, Any]:
    """Measure native CPython stage timings, DOFs, memory, and equilibrium residual."""
    from Pynite import FEModel3D

    tracemalloc.start()
    t0 = time.perf_counter()
    ready = validate_solve_ready(model)
    sec_db = ready["sections"]
    t_val = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    fe = FEModel3D()
    cfg = model.analysis
    E = cfg.elastic_modulus_mpa * 1000.0
    nu = cfg.poisson_ratio
    G = E / (2.0 * (1.0 + nu))
    fe.add_material("Steel", E=E, G=G, nu=nu, rho=77.0)
    seen: set[str] = set()
    for m in model.members:
        if m.section not in seen:
            s = sec_db[m.section]
            fe.add_section(m.section, A=s.A, Iy=s.Iyy, Iz=s.Ixx, J=s.J)
            seen.add(m.section)
    for p in model.joint_ports:
        fe.add_node(p.id, *p.xyz_m)
    for m in model.members:
        fe.add_member(m.id, m.ni_port, m.nj_port, "Steel", m.section, rotation=m.rotation_deg)
        if m.pinned:
            fe.def_releases(m.id, Rxi=True, Ryi=True, Rzi=True, Ryj=True, Rzj=True)
    for sp in model.supports:
        fe.def_support(sp.port_id, *sp.restraint_6dof)
    applied_fy = 0.0
    for ld in model.interface_loads:
        for lc, comps in ld.actions_by_case.items():
            for comp, val in comps.items():
                if val:
                    fe.add_node_load(ld.target_id, comp, val, case=lc)
                    if lc == "D" and comp == "FY":
                        applied_fy += val
    uls = model.load_combinations["ULS"]
    sls = model.load_combinations["SLS"]
    for cname, facs in {**uls, **sls}.items():
        fe.add_load_combo(cname, facs)
    t_comp = (time.perf_counter() - t1) * 1000.0

    t2 = time.perf_counter()
    fe.analyze_linear(log=False, check_stability=True, sparse=True)
    t_solve = (time.perf_counter() - t2) * 1000.0

    t3 = time.perf_counter()
    c_check = next(iter(sls))
    rxn_fy = sum(fe.nodes[sp.port_id].RxnFY[c_check] for sp in model.supports)
    d_fac = sls[c_check].get("D", 0.0)
    eq_res_kn = abs(rxn_fy + d_fac * applied_fy)
    t_post = (time.perf_counter() - t3) * 1000.0

    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "project_id": model.project_id,
        "synthetic_benchmark": bool(model.metadata.get("synthetic_benchmark", False)),
        "nodes": len(model.joint_ports),
        "members": len(model.members),
        "supports": len(model.supports),
        "unconstrained_dofs": 6 * (len(model.joint_ports) - len(model.supports)),
        "combos": len(uls) + len(sls),
        "validate_ms": round(t_val, 3),
        "compile_ms": round(t_comp, 3),
        "solve_ms": round(t_solve, 3),
        "postprocess_ms": round(t_post, 3),
        "total_ms": round(t_val + t_comp + t_solve + t_post, 3),
        "peak_python_mib": round(peak_bytes / (1024 * 1024), 3),
        "equilibrium_residual_kn": eq_res_kn,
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
    parser = argparse.ArgumentParser(description="SteelSections STR-01 independent baseline benchmark")
    parser.add_argument("--sizes", default="250,1000,5000", help="Comma-separated synthetic member targets")
    parser.add_argument("--combos", type=int, default=10, help="Load combination count per benchmark")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output file")
    args = parser.parse_args()

    sizes = [int(s.strip()) for s in args.sizes.split(",") if s.strip()]
    report: dict[str, Any] = {
        "templates": benchmark_legacy_templates(),
        "synthetic_fea_native": [],
    }
    for sz in sizes:
        rack = generate_synthetic_rack(sz, n_combos=args.combos)
        res = benchmark_native_fea(rack)
        report["synthetic_fea_native"].append(res)
        print(f"[STR-01 bench] {res['project_id']}: {res['members']} mem, {res['unconstrained_dofs']} DOFs, compile={res['compile_ms']}ms, solve={res['solve_ms']}ms, total={res['total_ms']}ms", flush=True)

    txt = json.dumps(report, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
