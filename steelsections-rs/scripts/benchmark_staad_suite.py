#!/usr/bin/env python3
"""Head-to-head Input, Solver, Results & Round-Trip STAAD benchmark suite.

Evaluates steelsections-rs (CLI / WASM / ss-py) and SteelSections (Python/Workbench)
against native STAAD decks inside Pipe Support.zip without modifying any baseline repo or zip.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

INCH_M = 0.0254
KIP_KN = 4.4482216152605
RECORD = struct.Struct("<I6f")
DISP_SCALES = (INCH_M, INCH_M, INCH_M, 1.0, 1.0, 1.0)
REACT_SCALES = (KIP_KN,) * 3 + (KIP_KN * INCH_M,) * 3
DISP_ZERO = 1e-8
REACT_ZERO = 1e-4
FORCE_FLOOR_KN = 0.5
MOMENT_FLOOR_KNM = 0.5
EC3_MIN_FLOOR = 0.05
RELATIVE_LIMIT = 0.10
CRITICAL_DISP_POINTS = {"steam": [("7", "24", 1)]}
CRITICAL_EC3_MEMBERS = {"steam": {"16"}, "rms": {"43"}}

NUMBER = r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][-+]?[0-9]+)?"
DISPLACEMENTS_RE = re.compile(r"MAXIMUM DISPLACEMENTS \(\s*CM\s*/RADIANS\)\s*\(LOADING\s+(\d+)\)")
REACTIONS_RE = re.compile(r"TOTAL REACTION LOAD\(\s*KN\s+METE\s*\)\s*SUMMARY\s*\(LOADING\s+(\d+)\s*\)")
EXTREMUM_RE = re.compile(r"^\s*(R?[XYZ])\s*=\s*(" + NUMBER + r")\s+(\d+)\s*$", re.M)
SUM_FORCE_RE = re.compile(r"SUMMATION FORCE-([XYZ])\s*=\s*(" + NUMBER + r")")
SUM_MOMENT_RE = re.compile(r"\bM([XYZ])\s*=\s*(" + NUMBER + r")")
STRENGTH_RE = re.compile(
    r"^[ \t]*(\d+)[ \t]+ST[ \t]+\S+(?:[ \t]+\S+)?[ \t]+\(EUROPEAN SECTIONS\)[ \t]*\n"
    r"[ \t]+(PASS|FAIL)[ \t]+(.+?)[ \t]+(" + NUMBER + r")[ \t]+(\d+)[ \t]*\n"
    r"[ \t]*(" + NUMBER + r")[ \t]+(?:([CT])[ \t]+)?(" + NUMBER + r")[ \t]+(" + NUMBER + r")[ \t]+(" + NUMBER + r")",
    re.M,
)

DECK_SPECS = [
    ("steam", "PS_Habur Steam MF_Rev02", True),
    ("sleepers", "Sleeper/SL_Habur RMS_Rev01", True),
    ("rms", "PS_Habur RMS_Rev02_input Rev03", True),
    ("cooler", "PS_Habur Cooler Support_Rev03", True),
    ("qsp", "Pipe Support of  QSP - R8_for R5 stress input", False),
]


def is_win_exe(exe_path: str) -> bool:
    return sys.platform != "win32" and exe_path.lower().endswith(".exe")


def to_tool_path(p: Path, win_exe: bool) -> str:
    if not win_exe:
        return str(p)
    res = p.resolve()
    if res.exists():
        return subprocess.check_output(["wslpath", "-w", str(res)], text=True).strip()
    parent_win = subprocess.check_output(["wslpath", "-w", str(res.parent)], text=True).strip()
    parent_win = parent_win.rstrip("\\/")
    return f"{parent_win}\\{res.name}"


def find_ci_file(base_dir: Path, stem_rel: str, exts: tuple[str, ...]) -> Path | None:
    rel = Path(stem_rel)
    parent = base_dir / rel.parent
    target_stem = rel.name.lower()
    if not parent.exists():
        return None
    for item in parent.iterdir():
        if not item.is_file():
            continue
        if item.stem.lower() == target_stem and item.suffix.lower() in exts:
            return item
    return None


def parse_std_order(std_text: str):
    lines = std_text.splitlines()
    mode = None
    nodes, supports, primaries, combs = [], [], [], []
    stress_cases, service_cases = set(), set()
    in_env = False
    cur_env_cases: list[str] = []
    for raw in lines:
        line = raw.split("*")[0].strip()
        if not line:
            continue
        toks = line.split()
        u = [t.upper() for t in toks]
        if u[:2] == ["JOINT", "COORDINATES"]:
            mode = "JOINTS"
            continue
        if u[:2] == ["MEMBER", "INCIDENCES"]:
            mode = "MEMBERS"
            continue
        if u[0] in (
            "CONSTANTS", "MEMBER", "GROUP", "DEFINE", "SUPPORTS", "LOAD",
            "PARAMETER", "UNIT", "FINISH", "CHECK", "STEEL", "PERFORM", "PRINT",
        ):
            if u[0] == "SUPPORTS":
                mode = "SUPPORTS"
                continue
            mode = None
        if mode == "JOINTS":
            for rec in line.split(";"):
                rt = rec.strip().split()
                if len(rt) >= 4 and rt[0].isdigit():
                    nodes.append(rt[0])
        elif mode == "SUPPORTS" and ("FIXED" in u or "PINNED" in u):
            idx = u.index("FIXED") if "FIXED" in u else u.index("PINNED")
            head = u[:idx]
            i = 0
            while i < len(head):
                if i + 2 < len(head) and head[i + 1] == "TO" and head[i].isdigit() and head[i + 2].isdigit():
                    for nid in range(int(head[i]), int(head[i + 2]) + 1):
                        if str(nid) not in supports:
                            supports.append(str(nid))
                    i += 3
                elif head[i].isdigit():
                    if head[i] not in supports:
                        supports.append(head[i])
                    i += 1
                else:
                    i += 1
        if len(u) >= 2 and u[0] == "LOAD" and u[1] == "COMB":
            combs.append(toks[2])
        elif len(u) >= 2 and u[0] == "LOAD" and u[1].isdigit():
            primaries.append(toks[1])
        if u[:2] == ["DEFINE", "ENVELOPE"]:
            in_env = True
            cur_env_cases = []
            continue
        if in_env:
            if u[:2] == ["END", "ENVELOPE"]:
                in_env = False
                cur_env_cases = []
                continue
            stop = len(u)
            for marker in ("ENVELOPE", "TYPE"):
                if marker in u:
                    stop = min(stop, u.index(marker))
            head = u[:stop]
            i = 0
            while i < len(head):
                if i + 2 < len(head) and head[i + 1] == "TO" and head[i].isdigit() and head[i + 2].isdigit():
                    cur_env_cases.extend(str(c) for c in range(int(head[i]), int(head[i + 2]) + 1))
                    i += 3
                elif head[i].isdigit():
                    cur_env_cases.append(head[i])
                    i += 1
                else:
                    i += 1
            if "TYPE" in u:
                tail = u[u.index("TYPE"):]
                if "STRESS" in tail or "STRENGTH" in tail:
                    stress_cases.update(cur_env_cases)
                elif "SERVICEABILITY" in tail:
                    service_cases.update(cur_env_cases)
                cur_env_cases = []
    return nodes, supports, primaries, combs, stress_cases, service_cases


def read_bin_rows(path: Path, case_order, expected_ids, scales):
    data = path.read_bytes()
    exp_len = RECORD.size * len(case_order) * len(expected_ids)
    if len(data) != exp_len:
        raise ValueError(f"{path.name}: size {len(data)} != expected {exp_len}")
    rows = iter(RECORD.iter_unpack(data))
    id_set = set(expected_ids)
    out = {}
    for cid in case_order:
        blk = {}
        for _ in expected_ids:
            eid, *vals = next(rows)
            sid = str(eid)
            if sid not in id_set:
                raise ValueError(f"{path.name}: unexpected ID {sid}")
            if sid in blk or not all(math.isfinite(v) for v in vals):
                raise ValueError(f"{path.name}: duplicate ID or non-finite data for case {cid} ID {sid}")
            blk[sid] = [v * s for v, s in zip(vals, scales)]
        out[cid] = blk
    return out


def qualify_native(std_path: Path, anl_path: Path, dsp_path: Path, rea_path: Path, comb_factors: dict):
    std_text = std_path.read_text(encoding="utf-8", errors="replace")
    anl_text = anl_path.read_text(encoding="cp1252", errors="replace").replace("\r\n", "\n")
    nodes, supports, primaries, combs, stress_cases, service_cases = parse_std_order(std_text)
    case_order = primaries + combs
    disps = read_bin_rows(dsp_path, case_order, nodes, DISP_SCALES)
    reacts = read_bin_rows(rea_path, case_order, supports, REACT_SCALES)

    disp_headers = {m[1]: m for m in DISPLACEMENTS_RE.finditer(anl_text)}
    rx_headers = {m[1]: m for m in REACTIONS_RE.finditer(anl_text)}
    max_ext_err = 0.0
    for cid, m in disp_headers.items():
        exts = EXTREMUM_RE.findall(anl_text[m.end():m.end() + 1024])[:6]
        for i, (_, val_s, nid) in enumerate(exts):
            exp = float(val_s) * (0.01 if i < 3 else 1.0)
            got = 0.0 if nid == "0" else disps[cid][nid][i]
            max_ext_err = max(max_ext_err, abs(got - exp))

    max_comb_err = 0.0
    for cid, factors in comb_factors.items():
        if cid not in disps:
            continue
        for nid in nodes:
            for k in range(6):
                exp = math.fsum(f * disps[p][nid][k] for p, f in factors)
                max_comb_err = max(max_comb_err, abs(disps[cid][nid][k] - exp))
        for sid in supports:
            for k in range(6):
                exp = math.fsum(f * reacts[p][sid][k] for p, f in factors)
                max_comb_err = max(max_comb_err, abs(reacts[cid][sid][k] - exp))

    native_ec3 = {}
    native_fails = set()
    for mid, status, clause, ratio_s, cid, fx_s, ct, my_s, mz_s, loc_s in STRENGTH_RE.findall(anl_text):
        if stress_cases and cid not in stress_cases:
            continue
        ratio = float(ratio_s)
        fx = float(fx_s)
        if ct == "C":
            fx = -abs(fx)
        elif ct == "T":
            fx = abs(fx)
        if status == "FAIL":
            native_fails.add(mid)
        if mid not in native_ec3 or ratio > native_ec3[mid]["ratio"]:
            native_ec3[mid] = {
                "status": status,
                "clause": " ".join(clause.split()),
                "ratio": ratio,
                "case_id": cid,
                "fx_kn": fx,
                "my_knm": float(my_s),
                "mz_knm": float(mz_s),
                "location_m": float(loc_s),
            }

    return {
        "qualified": bool(disp_headers) and bool(rx_headers) and max_ext_err < 5e-4 and max_comb_err < 1e-4,
        "nodes": nodes,
        "supports": supports,
        "primaries": primaries,
        "combs": combs,
        "case_order": case_order,
        "stress_cases": sorted(stress_cases),
        "service_cases": sorted(service_cases),
        "anl_dsp_max_ext_err": max_ext_err,
        "native_comb_superposition_err": max_comb_err,
        "disps": disps,
        "reacts": reacts,
        "native_ec3": native_ec3,
        "native_fails": native_fails,
        "text_reaction_case_count": len(rx_headers),
    }


def rel_report(pairs, zero_tol):
    rel, nz_total, nz_fail, within_90 = [], 0, 0, 0
    for act, ref in pairs:
        err = abs(act - ref)
        if abs(ref) <= zero_tol:
            nz_total += 1
            if err > zero_tol:
                nz_fail += 1
        else:
            r = err / abs(ref)
            rel.append(r)
            if r <= RELATIVE_LIMIT:
                within_90 += 1
    mare = math.fsum(rel) / len(rel) if rel else 0.0
    return {
        "n_rel": len(rel),
        "mare_pct": round(mare * 100.0, 6),
        "mean_accuracy_pct": round((1.0 - mare) * 100.0, 6),
        "max_rel_err_pct": round((max(rel) if rel else 0.0) * 100.0, 6),
        "within_10pct_frac": f"{within_90}/{len(rel)}",
        "near_zero_total": nz_total,
        "near_zero_fail": nz_fail,
    }


def score_results(cases, disps_ref, reacts_ref, nodes, supports, solved_cases, ec3_map, native_ec3, native_fails, *, benchmark_tag=None):
    disp_pairs, react_pairs = [], []
    crit_failures, crit_worst = 0, 0.0
    cases_matched, missing_disp_nodes, missing_react_nodes = 0, 0, 0
    for cid in cases:
        sc = solved_cases.get(cid)
        if sc is None:
            continue
        cases_matched += 1
        for nid in nodes:
            u_act = sc["disp"].get(nid)
            if u_act is not None:
                for a, r in zip(u_act, disps_ref[cid][nid]):
                    disp_pairs.append((a, r))
            else:
                missing_disp_nodes += 1
        for sid in supports:
            r_act = sc["react"].get(sid)
            if r_act is None:
                # A reaction map may omit zero reactions.
                if any(abs(v) > REACT_ZERO for v in reacts_ref[cid][sid]):
                    missing_react_nodes += 1
                r_act = [0.0] * 6
            for a, r in zip(r_act, reacts_ref[cid][sid]):
                react_pairs.append((a, r))
    points = {
        (cid, max(disps_ref[cid], key=lambda n: abs(disps_ref[cid][n][axis])), axis)
        for cid in cases for axis in range(3)
    }
    points.update(CRITICAL_DISP_POINTS.get(benchmark_tag, ()))
    for cid, nid, axis in sorted(points):
        ref = disps_ref.get(cid, {}).get(nid)
        actual = solved_cases.get(cid, {}).get("disp", {}).get(nid)
        if ref is None or actual is None:
            crit_failures += 1
            continue
        error = abs(actual[axis] - ref[axis])
        if abs(ref[axis]) > DISP_ZERO:
            crit_worst = max(crit_worst, error / abs(ref[axis]))
        tolerance = DISP_ZERO if abs(ref[axis]) <= DISP_ZERO else abs(ref[axis]) * RELATIVE_LIMIT
        if error > tolerance:
            crit_failures += 1

    matched = set(native_ec3.keys()) & set(ec3_map.keys())
    measured = [m for m in matched if native_ec3[m]["ratio"] >= EC3_MIN_FLOOR]
    ec3_rels = [abs(ec3_map[m]["util"] - native_ec3[m]["ratio"]) / native_ec3[m]["ratio"] for m in measured]
    ec3_mare = math.fsum(ec3_rels) / len(ec3_rels) if ec3_rels else None
    false_pass = sorted([m for m in matched & native_fails if ec3_map[m]["status"] != "Fail"], key=int)
    false_fail = sorted([m for m in matched - native_fails if ec3_map[m]["status"] == "Fail"], key=int)
    holds = sorted([m for m in matched if ec3_map[m]["status"] == "Hold"], key=int)
    critical = CRITICAL_EC3_MEMBERS.get(benchmark_tag, set()).copy()
    if native_ec3:
        critical.add(max(native_ec3, key=lambda m: native_ec3[m]["ratio"]))
    critical_ec3_failures = sorted(
        (m for m in critical if m not in matched or ec3_map[m]["status"] == "Hold"
         or ec3_map[m]["util"] < (1 - RELATIVE_LIMIT) * native_ec3[m]["ratio"]),
        key=int,
    )
    return {
        "cases_matched": cases_matched,
        "cases_total": len(cases),
        "missing_disp_nodes": missing_disp_nodes,
        "missing_react_nodes": missing_react_nodes,
        "displacement": rel_report(disp_pairs, DISP_ZERO),
        "reaction": rel_report(react_pairs, REACT_ZERO),
        "critical_disp_failures": crit_failures,
        "critical_disp_worst_rel_pct": round(crit_worst * 100.0, 4),
        "ec3": {
            "native_count": len(native_ec3),
            "rs_count": len(ec3_map),
            "matched": len(matched),
            "measured_ge_0_05": len(measured),
            "mare_pct": round(ec3_mare * 100.0, 4) if ec3_mare is not None else None,
            "mean_accuracy_pct": round((1.0 - ec3_mare) * 100.0, 4) if ec3_mare is not None else None,
            "false_pass": false_pass,
            "false_fail": false_fail,
            "hold_ids": holds,
            "missing_ids": sorted(native_ec3.keys() - matched, key=int),
            "critical_underprediction_ids": critical_ec3_failures,
        },
    }


def extract_bundle_norm(bundle: dict) -> dict[str, dict]:
    all_c = {**bundle["primary_cases"], **bundle["combinations"]}
    out = {}
    for cid, sc in all_c.items():
        rx = {}
        all_rx_nodes = set(sc["fixed_reactions"]) | set(sc["prescribed_reactions"]) | set(sc["spring_reactions"])
        for nid in all_rx_nodes:
            tot = [0.0] * 6
            for k in ("fixed_reactions", "prescribed_reactions", "spring_reactions"):
                vec = sc[k].get(nid)
                if vec:
                    for i in range(6):
                        tot[i] += vec[i]
            rx[nid] = tot
        out[cid] = {"disp": sc["joint_displacements"], "react": rx}
    return out


def extract_ss_py_results(repo_dir: Path, ss_py_so: Path, out_dir: Path, deck_items: list[dict]) -> dict:
    if not ss_py_so.exists():
        return {"skipped": f"missing {ss_py_so}"}
    py_mod_dir = out_dir / "ss_py_mod"
    py_mod_dir.mkdir(parents=True, exist_ok=True)
    link_so = py_mod_dir / "ss_py.so"
    if link_so.exists() or link_so.is_symlink():
        link_so.unlink()
    shutil.copy2(ss_py_so, link_so)

    runner = f"""
import json, time
import ss_py
from pathlib import Path
items = json.loads({json.dumps(json.dumps(deck_items))})
out = {{}}
for it in items:
    tag = it["tag"]
    raw = Path(it["std_path"]).read_bytes()
    s = ss_py.PyEngineSession()
    t0 = time.perf_counter()
    comp = json.loads(s.validate_and_compile(raw, 1))
    t_comp = (time.perf_counter() - t0) * 1000.0
    if comp["has_blocking_error"]:
        out[tag] = {{"status": "compile_blocked", "diags": comp["diagnostics"]}}
        continue
    t1 = time.perf_counter()
    summ = json.loads(s.solve_all(comp["compiled_id"], 14))
    t_solve = (time.perf_counter() - t1) * 1000.0
    sid = summ["session_id"]
    t2 = time.perf_counter()
    chk = json.loads(s.run_code_checks_json(sid, None))
    t_chk = (time.perf_counter() - t2) * 1000.0
    exp_bytes, blake, enc_ms = s.export_verified_json(sid)
    Path(it["py_solve_out"]).write_bytes(bytes(exp_bytes))
    out[tag] = {{
        "status": "ok",
        "compile_ms": round(t_comp, 3),
        "solve_ms": round(t_solve, 3),
        "checks_ms": round(t_chk, 3),
        "encode_ms": round(enc_ms, 3),
        "blake3_hex": blake,
        "ec3_max_utilization": round(chk["max_utilization"], 6),
        "ec3_governing_member_id": chk["governing_member_id"],
        "ec3_governing_case_id": chk["governing_case_id"],
        "ec3_hold_count": chk["hold_count"],
        "ec3_fail_count": chk["fail_count"],
    }}
print(json.dumps(out))
"""
    env = dict(os.environ, PYTHONPATH=str(py_mod_dir))
    proc = subprocess.run([sys.executable, "-c", runner], env=env, capture_output=True, text=True, check=True)
    return json.loads(proc.stdout.strip().splitlines()[-1])


def run_steelsections_baseline(
    steelsections_dir: Path,
    venv_python: str,
    win_exe: bool,
    out_dir: Path,
    deck_items: list[dict],
) -> dict:
    driver_script = out_dir / "steelsections_head2head_driver.py"
    driver_script.write_text(
        '''import json, math, sys, time
from pathlib import Path

repo_root = Path(sys.argv[1])
sys.path.insert(0, str(repo_root))

from core.design_api import design_json
from core.staad_import import SourceError
from core.staad_import_actions import action_resultant

manifest = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
out = {}

for item in manifest:
    tag = item["tag"]
    std_text = Path(item["std_path"]).read_text(encoding="utf-8", errors="replace")
    rec = {"tag": tag}
    try:
        t0 = time.perf_counter()
        prev = json.loads(design_json(json.dumps({
            "command": "workbench_staad_import_preview",
            "source_text": std_text,
            "basis": {"code_basis": "EUROCODE_EN1993_EN1992", "grade": "S275"},
        })))
        rec["preview_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
    except Exception as exc:
        rec["preview_error"] = str(exc)
        out[tag] = rec
        continue

    src, mapped = prev["source"], prev["mapped"]
    node_vecs = {nid: row["xyz_source_m"] for nid, row in src["nodes"].items()}
    app_wrenches = {}
    for cid, lc in mapped["source_cases"].items():
        tot = [0.0] * 6
        for act in lc["actions"]:
            try:
                r = action_resultant(mapped, act, node_vecs)
                for k in range(6):
                    tot[k] += float(r[k])
            except Exception:
                pass
        app_wrenches[cid] = tot

    steel_wt = 0.0
    for mid, mrow in mapped.get("mechanics", {}).items():
        ax = (mrow.get("properties_si") or {}).get("AX") or 0.0
        gamma = (mrow.get("material_si") or {}).get("DENSITY") or 0.0
        l_m = mrow.get("length_m") or 0.0
        steel_wt += ax * gamma * l_m

    rec["direct_input"] = {
        "parse_status": src["parse_status"],
        "source_elastic_ready": mapped["source_elastic_ready"],
        "node_count": len(src["nodes"]),
        "member_count": len(src["members"]),
        "primary_case_count": len(src["load_cases"]),
        "combination_count": len(src["combinations"]),
        "hold_count": len(mapped["holds"]),
        "hold_sample": [h["reason"] for h in mapped["holds"][:5]],
        "steel_takeoff_kn": steel_wt,
        "applied_wrenches_by_case": app_wrenches,
    }

    if mapped["source_elastic_ready"]:
        try:
            t1 = time.perf_counter()
            sol = json.loads(design_json(json.dumps({
                "command": "workbench_staad_import_solve",
                "source_text": std_text,
                "source_sha256": src["source_sha256"],
                "review_ec3": True,
            })))
            rec["direct_solve_ms"] = round((time.perf_counter() - t1) * 1000.0, 3)
            sol_path = Path(item["py_direct_out"])
            sol_path.write_text(json.dumps(sol), encoding="utf-8")
            rec["direct_solved"] = True
            rec["direct_ec3_holds"] = len(sol["ec3_design_review"]["holds"])
            rec["direct_ec3_members"] = len(sol["ec3_design_review"]["members"])
            if isinstance(sol.get("results"), dict):
                rec["direct_input"]["applied_wrenches_by_case"] = {
                    str(cid): [float(v) for v in row["applied_kn_knm"]]
                    for cid, row in sol["results"].items()
                    if str(cid) in src["load_cases"] and isinstance(row.get("applied_kn_knm"), list)
                }
        except Exception as exc:
            rec["direct_solved"] = False
            rec["direct_solve_error"] = str(exc)

        # Try Workbench Rebuild + Solve + Round-Trip Export
        try:
            t2 = time.perf_counter()
            wb = json.loads(design_json(json.dumps({
                "command": "workbench_staad_rebuild",
                "source_text": std_text,
                "source_sha256": src["source_sha256"],
            })))
            wb_sol = json.loads(design_json(json.dumps({
                "command": "workbench_solve",
                "workbench": wb,
            })))
            rec["rebuild_ms"] = round((time.perf_counter() - t2) * 1000.0, 3)
            rec["rebuild_ok"] = True
            rec["rebuild_eq_pass"] = sum(
                1 for row in wb_sol["result"]["equilibrium_by_combo"].values() if row["status"] == "PASS"
            )
            rec["rebuild_eq_total"] = len(wb_sol["result"]["equilibrium_by_combo"])
            Path(item["py_rebuild_out"]).write_text(json.dumps(wb_sol["result"]), encoding="utf-8")

            # Export STAAD round-trip from Workbench assembly
            try:
                rt_exp = None
                rt_prec = "roundtrip"
                try:
                    rt_exp = json.loads(design_json(json.dumps({
                        "command": "workbench_staad_export",
                        "workbench": wb,
                        "options": {"precision": "roundtrip", "source_method": "linear_snapshot"},
                    })))
                except Exception:
                    rt_prec = "engineering"
                    rt_exp = json.loads(design_json(json.dumps({
                        "command": "workbench_staad_export",
                        "workbench": wb,
                        "options": {"precision": "engineering", "source_method": "linear_snapshot"},
                    })))

                rt_std_path = Path(item["py_rt_std_out"])
                rt_std_path.write_text(rt_exp["std_text"], encoding="utf-8")
                rt_prev = json.loads(design_json(json.dumps({
                    "command": "workbench_staad_import_preview",
                    "source_text": rt_exp["std_text"],
                    "basis": {"code_basis": "EUROCODE_EN1993_EN1992", "grade": "S275"},
                })))
                rt_info = {
                    "export_ok": True,
                    "precision": rt_prec,
                    "bytes": len(rt_exp["std_text"]),
                    "material_density_exported": rt_exp["mapping"]["material"]["density_kN_m3"],
                    "shear_note": rt_exp["mapping"]["material"]["shear_deformation"],
                    "reimport_ready": rt_prev["mapped"]["source_elastic_ready"],
                    "reimport_hold_count": len(rt_prev["mapped"]["holds"]),
                    "reimport_holds": [h["reason"] for h in rt_prev["mapped"]["holds"][:3]],
                }
                if rt_prev["mapped"]["source_elastic_ready"]:
                    rt_sol = json.loads(design_json(json.dumps({
                        "command": "workbench_staad_import_solve",
                        "source_text": rt_exp["std_text"],
                        "source_sha256": rt_prev["source"]["source_sha256"],
                        "review_ec3": True,
                    })))
                    Path(item["py_rt_solve_out"]).write_text(json.dumps(rt_sol), encoding="utf-8")
                    rt_info["reimport_solved"] = True
                    rt_info["reimport_ec3_holds"] = len(rt_sol["ec3_design_review"]["holds"])
                rec["steelsections_roundtrip"] = rt_info
            except Exception as rt_exc:
                rec["steelsections_roundtrip"] = {"export_ok": False, "error": str(rt_exc)}
        except Exception as exc:
            rec["rebuild_ok"] = False
            rec["rebuild_error"] = str(exc)

    out[tag] = rec

Path(sys.argv[3]).write_text(json.dumps(out, indent=2), encoding="utf-8")
''',
        encoding="utf-8",
    )

    manifest_items = []
    for it in deck_items:
        tag = it["tag"]
        manifest_items.append({
            "tag": tag,
            "std_path": to_tool_path(Path(it["std_path"]), win_exe),
            "py_direct_out": to_tool_path(out_dir / f"py_direct_{tag}.json", win_exe),
            "py_rebuild_out": to_tool_path(out_dir / f"py_rebuild_{tag}.json", win_exe),
            "py_rt_std_out": to_tool_path(out_dir / f"py_rt_{tag}.std", win_exe),
            "py_rt_solve_out": to_tool_path(out_dir / f"py_rt_solve_{tag}.json", win_exe),
        })
    manifest_path = out_dir / "steelsections_manifest.json"
    out_json_path = out_dir / "steelsections_results.json"
    manifest_path.write_text(json.dumps(manifest_items, indent=2), encoding="utf-8")

    cmd = [
        venv_python,
        to_tool_path(driver_script, win_exe),
        to_tool_path(steelsections_dir, win_exe),
        to_tool_path(manifest_path, win_exe),
        to_tool_path(out_json_path, win_exe),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return {"error": proc.stderr or proc.stdout}
    return json.loads(out_json_path.read_text(encoding="utf-8"))


def score_steelsections_models(tag: str, nat: dict | None, out_dir: Path, ss_rec: dict) -> dict:
    res: dict[str, Any] = {}
    if not nat:
        return res
    for label, path_name, is_rebuild in [
        ("direct", f"py_direct_{tag}.json", False),
        ("rebuild", f"py_rebuild_{tag}.json", True),
        ("roundtrip", f"py_rt_solve_{tag}.json", False),
    ]:
        p = out_dir / path_name
        if not p.exists():
            continue
        raw = json.loads(p.read_text(encoding="utf-8"))
        solved_norm = {}
        ec3_map = {}
        if is_rebuild:
            for cid, nds in raw["node_displacements_all"].items():
                sc_k = cid.removeprefix("STAAD_")
                rx_map = {}
                for nid in nds:
                    sp = raw["reactions"].get(nid)
                    if sp:
                        named = {**sp["ULS_combos"], **sp["SLS_combos"]}.get(cid)
                        if named:
                            rx_map[nid.removeprefix("STAAD-N")] = [
                                named[k] for k in ("Fx_kn", "Fy_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm")
                            ]
                solved_norm[sc_k] = {
                    "disp": {nid.removeprefix("STAAD-N"): vec for nid, vec in nds.items()},
                    "react": rx_map,
                }
            for mid, row in raw["steel_design"]["members"].items():
                sm = mid.removeprefix("STAAD-M")
                ur = row.get("Gov. UR")
                if ur is None:
                    ec3_map[sm] = {"util": 0.0, "status": "Hold"}
                else:
                    st = "Fail" if row.get("Status") == "FAIL" else "Pass"
                    ec3_map[sm] = {"util": ur, "status": st}
        else:
            for cid, sc in raw["results"].items():
                solved_norm[cid] = {
                    "disp": {nid: row["displacements_m_rad"] for nid, row in sc["nodes"].items()},
                    "react": {nid: row["reactions_kn_knm"] for nid, row in sc["nodes"].items()},
                }
            for mid, row in raw["ec3_design_review"]["members"].items():
                st = "Pass" if row.get("within_source_limit", True) else "Fail"
                ec3_map[mid] = {"util": row["utilization"], "status": st}
            for h in raw["ec3_design_review"]["holds"]:
                ec3_map[str(h["member"])] = {"util": 0.0, "status": "Hold"}
        scored = score_results(
            nat["case_order"], nat["disps"], nat["reacts"],
            nat["nodes"], nat["supports"], solved_norm, ec3_map,
            nat["native_ec3"], nat["native_fails"],
        )
        scored["ids_preserved"] = (
            scored["cases_matched"] == len(nat["case_order"])
            and scored["missing_disp_nodes"] == 0
        )
        # Also evaluate end-force match at location 0 or member length when direct
        if not is_rebuild and label == "direct":
            f_errs, m_errs, n_checked = [], [], 0
            for mid, n_ec3 in nat["native_ec3"].items():
                cid = n_ec3["case_id"]
                sc_ef = raw["results"].get(cid, {}).get("member_local_end_actions", {}).get(mid)
                if not sc_ef:
                    continue
                if n_ec3["location_m"] <= 1e-4:
                    n_checked += 1
                    fx_act = -sc_ef[0]
                    my_act, mz_act = sc_ef[4], sc_ef[5]
                    if abs(n_ec3["fx_kn"]) >= FORCE_FLOOR_KN:
                        f_errs.append(abs(abs(fx_act) - abs(n_ec3["fx_kn"])) / abs(n_ec3["fx_kn"]))
                    m_anl_mag = math.hypot(n_ec3["my_knm"], n_ec3["mz_knm"])
                    if m_anl_mag >= MOMENT_FLOOR_KNM:
                        m_errs.append(abs(math.hypot(my_act, mz_act) - m_anl_mag) / m_anl_mag)
            scored["anl_end0_forces"] = {
                "checked": n_checked,
                "fx_mean_acc_pct": round((1.0 - math.fsum(f_errs) / len(f_errs)) * 100.0, 4) if f_errs else None,
                "moment_pair_mean_acc_pct": round((1.0 - math.fsum(m_errs) / len(m_errs)) * 100.0, 4) if m_errs else None,
            }
        res[label] = scored

    # Compare direct SteelSections applied input wrenches against .anl TOTAL APPLIED LOAD if available
    if "direct_input" in ss_rec:
        res["direct_input_takeoff_kn"] = ss_rec["direct_input"]["steel_takeoff_kn"]
    return res


def check_acceptance(model: dict) -> dict:
    rs = model["steelsections_rs"]
    unmet = []
    if rs["input"]["compile_blocked"] or not rs["roundtrip"]["passed"]:
        unmet.append("input or round-trip")
    if model["has_native"]:
        score = rs["results"]
        if not model["native_qualified"] or score is None:
            unmet.append("qualified native results")
        else:
            ec3 = score["ec3"]
            for metric in ("displacement", "reaction", "ec3"):
                stats = score[metric]
                error = stats["mare_pct"]
                if not stats.get("n_rel", stats.get("measured_ge_0_05")) or error is None or error > RELATIVE_LIMIT * 100:
                    unmet.append(f"{metric} mean")
            if score["cases_matched"] != score["cases_total"] or score["missing_disp_nodes"] or score["missing_react_nodes"]:
                unmet.append("native result coverage")
            if score["critical_disp_failures"]:
                unmet.append("critical displacements")
            if ec3["critical_underprediction_ids"]:
                unmet.append("critical EC3 utilization")
            if ec3["false_pass"]:
                unmet.append("zero false passes")
            if not ec3["native_count"] or ec3["missing_ids"] or ec3["hold_ids"]:
                unmet.append("EC3 coverage")
    return {"passed": not unmet, "unmet": unmet}


def main():
    default_repo = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=default_repo / "benchmark_results" / "latest")
    parser.add_argument("--ss-cli", type=Path, default=default_repo / "target" / "release" / "ss-cli")
    parser.add_argument("--ss-py-so", type=Path, default=default_repo / "target" / "release" / "libss_py.so")
    parser.add_argument("--wasm-runner", type=Path, default=default_repo / "web" / "scripts" / "run_wasm_benchmark_case.mjs")
    parser.add_argument("--node-exe", default="node")
    parser.add_argument("--steelsections-dir", type=Path, default=default_repo.parent)
    parser.add_argument("--venv-python", default=sys.executable)
    parser.add_argument("--skip-steelsections", action="store_true")
    parser.add_argument("--require-python-parity", action="store_true")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_sha256 = hashlib.sha256(args.zip.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="extracted_staad-", dir=out_dir) as extract:
        run_suite(args, out_dir, Path(extract), zip_sha256)


def run_suite(args, out_dir: Path, extract_dir: Path, zip_sha256: str) -> None:
    with zipfile.ZipFile(args.zip, "r") as zf:
        zf.extractall(extract_dir)

    decks = []
    for tag, stem_rel, has_native in DECK_SPECS:
        std_path = find_ci_file(extract_dir, stem_rel, (".std",))
        if std_path is None:
            raise FileNotFoundError(f"Missing .std in zip for {stem_rel}")
        anl_path = find_ci_file(extract_dir, stem_rel, (".anl",)) if has_native else None
        dsp_path = find_ci_file(extract_dir, stem_rel, (".dsp",)) if has_native else None
        rea_path = find_ci_file(extract_dir, stem_rel, (".rea",)) if has_native else None
        if has_native and not all((anl_path, dsp_path, rea_path)):
            raise FileNotFoundError(f"Missing native .anl, .dsp or .rea in zip for {stem_rel}")
        decks.append({
            "tag": tag,
            "stem": stem_rel,
            "has_native": has_native,
            "std_path": str(std_path),
            "anl_path": str(anl_path) if anl_path else None,
            "dsp_path": str(dsp_path) if dsp_path else None,
            "rea_path": str(rea_path) if rea_path else None,
        })

    # 1. Run ss-cli staad-audit, solve, staad-roundtrip
    audits, cli_solves, rt_rs = {}, {}, {}
    wasm_tasks = []
    for d in decks:
        tag = d["tag"]
        audit_out = out_dir / f"rs_audit_{tag}.json"
        solve_out = out_dir / f"rs_cli_solve_{tag}.json"
        rt_std_out = out_dir / f"rs_rt_{tag}.std"
        rt_rep_out = out_dir / f"rs_rt_{tag}.json"

        cmd_audit = [str(args.ss_cli), "staad-audit", "--std-file", d["std_path"], "--out", str(audit_out)]
        if d["anl_path"]:
            cmd_audit.extend(["--anl-file", d["anl_path"]])
        subprocess.run(cmd_audit, check=True)
        audits[tag] = json.loads(audit_out.read_text(encoding="utf-8"))

        t0 = time.perf_counter()
        subprocess.run([str(args.ss_cli), "solve", "--input", d["std_path"], "--out", str(solve_out)], check=True)
        cli_wall_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        cli_solves[tag] = {"wall_ms": cli_wall_ms, "bundle": json.loads(solve_out.read_text(encoding="utf-8"))}

        subprocess.run(
            [str(args.ss_cli), "staad-roundtrip", "--std-file", d["std_path"], "--out-std", str(rt_std_out), "--report-out", str(rt_rep_out)],
            check=True,
        )
        rt_rs[tag] = json.loads(rt_rep_out.read_text(encoding="utf-8"))

        wasm_tasks.append({
            "tag": tag,
            "input": str(Path(d["std_path"])),
            "solve_out": str(out_dir / f"rs_wasm_solve_{tag}.json"),
            "checks_out": str(out_dir / f"rs_wasm_checks_{tag}.json"),
        })
        wasm_tasks.append({
            "tag": f"{tag}_rt",
            "input": str(rt_std_out),
            "solve_out": str(out_dir / f"rs_wasm_rt_solve_{tag}.json"),
            "checks_out": str(out_dir / f"rs_wasm_rt_checks_{tag}.json"),
        })

    # 2. Run WASM batch via Node v22 + parity-diff
    node_win = is_win_exe(args.node_exe)
    wasm_manifest_items = [{
        "tag": t["tag"],
        "input": to_tool_path(Path(t["input"]), node_win),
        "solve_out": to_tool_path(Path(t["solve_out"]), node_win),
        "checks_out": to_tool_path(Path(t["checks_out"]), node_win),
    } for t in wasm_tasks]
    wasm_summary_out = out_dir / "rs_wasm_telemetry.json"
    wasm_manifest_path = out_dir / "rs_wasm_manifest.json"
    wasm_manifest_path.write_text(json.dumps({
        "tasks": wasm_manifest_items,
        "summary_out": to_tool_path(wasm_summary_out, node_win),
    }, indent=2), encoding="utf-8")
    subprocess.run(
        [args.node_exe, to_tool_path(args.wasm_runner, node_win), "--batch", to_tool_path(wasm_manifest_path, node_win)],
        check=True,
    )
    wasm_tel = json.loads(wasm_summary_out.read_text(encoding="utf-8"))

    wasm_parity = {}
    for task in wasm_tasks:
        tag = task["tag"]
        original_tag = tag.removesuffix("_rt")
        if wasm_tel.get(tag, {}).get("status") != "ok":
            raise RuntimeError(f"WASM {tag} did not complete")
        prep_orig = out_dir / f"parity_wasm_{tag}.json"
        subprocess.run([
            str(args.ss_cli), "parity-diff",
            "--baseline", str(out_dir / f"rs_cli_solve_{original_tag}.json"),
            "--candidate", task["solve_out"],
            "--profile", "wasm", "--report-out", str(prep_orig),
        ], check=True)
        wasm_parity[tag] = json.loads(prep_orig.read_text(encoding="utf-8"))

    # 3. Run Python ss-py parity
    py_ext_tel = extract_ss_py_results(
        args.ss_cli.parents[2],
        args.ss_py_so,
        out_dir,
        [{"tag": d["tag"], "std_path": d["std_path"], "py_solve_out": str(out_dir / f"rs_py_solve_{d['tag']}.json")} for d in decks],
    )
    py_parity = {}
    if "skipped" not in py_ext_tel:
        for d in decks:
            tag = d["tag"]
            if py_ext_tel.get(tag, {}).get("status") == "ok":
                prep = out_dir / f"parity_ss_py_{tag}.json"
                subprocess.run([
                    str(args.ss_cli), "parity-diff",
                    "--baseline", str(out_dir / f"rs_cli_solve_{tag}.json"),
                    "--candidate", str(out_dir / f"rs_py_solve_{tag}.json"),
                    "--profile", "wasm", "--report-out", str(prep),
                ], check=True)
                py_parity[tag] = json.loads(prep.read_text(encoding="utf-8"))

    if args.require_python_parity and set(py_parity) != {d["tag"] for d in decks}:
        raise RuntimeError(f"Python extension parity completed for only {sorted(py_parity)}")

    # 4. Run SteelSections Head-to-Head via .venv Python
    py_baseline_raw = {}
    if not args.skip_steelsections and args.steelsections_dir.exists():
        py_win = is_win_exe(args.venv_python)
        py_baseline_raw = run_steelsections_baseline(args.steelsections_dir, args.venv_python, py_win, out_dir, decks)

    # 5. Qualify Native STAAD & Compute Full Head-to-Head Scorecard
    report_models = {}
    for d in decks:
        tag = d["tag"]
        audit = audits[tag]
        bundle = cli_solves[tag]["bundle"]
        comb_factors = {}
        # Build comb factor map from std order if native exists
        nat = None
        if d["has_native"] and d["anl_path"] and d["dsp_path"] and d["rea_path"]:
            # parse LOAD COMB factors quickly from std
            lines = Path(d["std_path"]).read_text(encoding="utf-8", errors="replace").splitlines()
            cur_c = None
            for raw_l in lines:
                cl = raw_l.split("*")[0].strip().split()
                if not cl:
                    continue
                if len(cl) >= 3 and cl[0].upper() == "LOAD" and cl[1].upper() == "COMB":
                    cur_c = cl[2]
                    comb_factors[cur_c] = []
                elif cur_c and cl[0].isdigit() and len(cl) >= 2:
                    i = 0
                    while i + 1 < len(cl):
                        try:
                            comb_factors[cur_c].append((cl[i], float(cl[i + 1])))
                            i += 2
                        except ValueError:
                            break
                elif cur_c and not cl[0].isdigit():
                    cur_c = None
            nat = qualify_native(Path(d["std_path"]), Path(d["anl_path"]), Path(d["dsp_path"]), Path(d["rea_path"]), comb_factors)

        # Score steelsections-rs results
        rs_norm = extract_bundle_norm(bundle)
        ec3_rs_map = {}
        for r in audit["code_checks"]["member_receipts"]:
            st = r["status"]
            ec3_rs_map[str(r["physical_member_id"])] = {"util": r["governing_utilization"], "status": st}

        rs_scores = None
        if nat:
            rs_scores = score_results(
                nat["case_order"], nat["disps"], nat["reacts"],
                nat["nodes"], nat["supports"], rs_norm, ec3_rs_map,
                nat["native_ec3"], nat["native_fails"], benchmark_tag=tag,
            )
            # Member station force accuracy from .anl STEEL DESIGN rows
            fx_rels, mom_rels = [], []
            for row in audit.get("anl_ec3_force_comparisons", []):
                if abs(row["anl_fx_kn"]) >= FORCE_FLOOR_KN:
                    fx_rels.append(row["abs_fx_err_kn"] / abs(row["anl_fx_kn"]))
                m_mag = math.hypot(row["anl_my_knm"], row["anl_mz_knm"])
                if m_mag >= MOMENT_FLOOR_KNM:
                    mom_rels.append(row["abs_moment_pair_err_knm"] / m_mag)
            rs_scores["anl_station_forces"] = {
                "checked": audit.get("anl_ec3_forces_compared", 0),
                "fx_mean_acc_pct": round((1.0 - math.fsum(fx_rels) / len(fx_rels)) * 100.0, 4) if fx_rels else None,
                "moment_pair_mean_acc_pct": round((1.0 - math.fsum(mom_rels) / len(mom_rels)) * 100.0, 4) if mom_rels else None,
            }
            # SLS deflection check comparison against .anl DEFLECTION CHECKS
            anl_defl = audit.get("anl_deflection_checks") or []
            sls_rec = {str(r["physical_member_id"]): r for r in audit["code_checks"]["serviceability_receipts"]}
            sls_rels, defl_errs_mm, sls_matched, sls_status_mismatches = [], [], 0, 0
            for ar in anl_defl:
                sr = sls_rec.get(str(ar["member_id"]))
                if not sr:
                    continue
                sls_matched += 1
                anl_r = ar["actual_defl_m"] / ar["limit_m"] if ar["limit_m"] > 0 else 0.0
                if (sr["status"] == "Pass") != (ar["status"] == "PASS"):
                    sls_status_mismatches += 1
                if ar.get("actual_defl_m") is not None and sr.get("max_deflection_mm") is not None:
                    defl_errs_mm.append(abs(float(sr["max_deflection_mm"]) - float(ar["actual_defl_m"]) * 1000.0))
                if anl_r >= 0.05:
                    sls_rels.append(abs(sr["utilization"] - anl_r) / anl_r)
            rs_scores["sls_deflection_checks"] = {
                "anl_rows": len(anl_defl),
                "matched": sls_matched,
                "measured_ge_0_05": len(sls_rels),
                "ratio_mean_acc_pct": round((1.0 - math.fsum(sls_rels) / len(sls_rels)) * 100.0, 4) if sls_rels else None,
                "max_defl_abs_err_mm": round(max(defl_errs_mm), 4) if defl_errs_mm else None,
                "mean_defl_abs_err_mm": round(math.fsum(defl_errs_mm) / len(defl_errs_mm), 4) if defl_errs_mm else None,
                "status_mismatches": sls_status_mismatches,
            }

        # Score SteelSections head-to-head
        ss_py_base = py_baseline_raw.get(tag, {})
        ss_py_scored = score_steelsections_models(tag, nat, out_dir, ss_py_base)
        # Compute SteelSections applied wrench error vs .anl if direct_input exists
        ss_app_force_err, ss_app_mom_err = None, None
        if audit.get("anl_applied_comparisons") and "direct_input" in ss_py_base:
            ss_app_map = ss_py_base["direct_input"].get("applied_wrenches_by_case", {})
            max_f, max_m = 0.0, 0.0
            for ac in audit["anl_applied_comparisons"]:
                aw = ac["anl_wrench"]
                sw = ss_app_map.get(ac["case_id"])
                if sw:
                    max_f = max(max_f, max(abs(sw[k] - aw[k]) for k in range(3)))
                    max_m = max(max_m, max(abs(sw[k] - aw[k]) for k in range(3, 6)))
            ss_app_force_err = round(max_f, 4)
            ss_app_mom_err = round(max_m, 4)

        # Also score SteelSections exported .std' when re-parsed via ss-cli
        ss_rt_rs_audit = None
        py_rt_std_path = out_dir / f"py_rt_{tag}.std"
        if py_rt_std_path.exists():
            ss_rt_audit_p = out_dir / f"py_rt_rs_audit_{tag}.json"
            p_cmd = [str(args.ss_cli), "staad-audit", "--std-file", str(py_rt_std_path), "--out", str(ss_rt_audit_p)]
            if d["anl_path"]:
                p_cmd.extend(["--anl-file", d["anl_path"]])
            res_cli_pyrt = subprocess.run(p_cmd, capture_output=True, text=True)
            if res_cli_pyrt.returncode == 0 and ss_rt_audit_p.exists():
                ss_rt_rs_audit = json.loads(ss_rt_audit_p.read_text(encoding="utf-8"))

        report_models[tag] = {
            "stem": d["stem"],
            "has_native": d["has_native"],
            "native_qualified": nat["qualified"] if nat else None,
            "native_ext_err": nat["anl_dsp_max_ext_err"] if nat else None,
            "native_comb_err": nat["native_comb_superposition_err"] if nat else None,
            "steelsections_rs": {
                "input": {
                    **audit["input_metrics"],
                    "compile_blocked": audit["compile"]["has_blocking_error"],
                    "anl_takeoff_total_kn": audit["anl_takeoff_total_kn"],
                    "anl_takeoff_abs_err_kn": audit["anl_takeoff_abs_err_kn"],
                    "anl_applied_cases_compared": audit["anl_applied_cases_compared"],
                    "anl_applied_max_force_err_kn": audit["anl_applied_max_force_err_kn"],
                    "anl_applied_max_moment_err_knm": audit["anl_applied_max_moment_err_knm"],
                },
                "solver": {
                    "cli_compile_ms": audit["compile"]["timings"]["compile_topology"],
                    "cli_solve_ms": audit["summary"]["timings"]["solve_and_recover"],
                    "cli_recovery_ms": audit["code_checks"]["recovery_ms"],
                    "cli_checks_ms": audit["code_checks"]["checks_ms"],
                    "cli_wall_ms": cli_solves[tag]["wall_ms"],
                    "n_free_dofs": audit["compile"]["timings"]["n_free_dofs"],
                    "nnz_lower": audit["compile"]["timings"]["nnz_lower"],
                    "max_equilibrium_residual": audit["summary"]["max_equilibrium_residual"],
                    "wasm": wasm_tel.get(tag),
                    "wasm_rt": wasm_tel.get(f"{tag}_rt"),
                    "wasm_rt_parity": wasm_parity.get(f"{tag}_rt"),
                    "wasm_parity": wasm_parity.get(tag),
                    "ss_py": py_ext_tel.get(tag) if isinstance(py_ext_tel, dict) else None,
                    "ss_py_parity": py_parity.get(tag),
                },
                "results": rs_scores,
                "roundtrip": rt_rs[tag],
            },
            "steelsections_python": {
                "baseline": ss_py_base,
                "applied_max_force_err_kn": ss_app_force_err,
                "applied_max_moment_err_knm": ss_app_mom_err,
                "scored": ss_py_scored,
                "exported_std_reimported_via_rs_hold_count": (
                    ss_rt_rs_audit["code_checks"]["hold_count"] if ss_rt_rs_audit else None
                ),
                "exported_std_reimported_via_rs_takeoff_kn": (
                    ss_rt_rs_audit["input_metrics"]["steel_takeoff_total_kn"] if ss_rt_rs_audit else None
                ),
            },
        }

    acceptance = {tag: check_acceptance(model) for tag, model in report_models.items()}

    full_report = {
        "zip_path": str(args.zip),
        "zip_sha256": zip_sha256,
        "models": report_models,
        "benchmark_acceptance": acceptance,
    }
    (out_dir / "benchmark_report.json").write_text(json.dumps(full_report, indent=2), encoding="utf-8")

    # Generate concise side-by-side Markdown report
    md = [
        "# Head-to-Head STAAD Benchmark Report",
        "",
        f"- **Archive:** `{args.zip}` (`sha256={zip_sha256}`)",
        "",
        "## 1. Input (Imported STAAD) Comparison",
        "",
        "| Model | Engine | Ready / Holds | Joints / Members | Steel Takeoff (kN vs ANL) | Applied Max Force Err (kN) | Applied Max Moment Err (kNm) |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for tag, m in report_models.items():
        rs_i = m["steelsections_rs"]["input"]
        anl_wt = f"{rs_i['anl_takeoff_total_kn']:.3f}" if rs_i["anl_takeoff_total_kn"] is not None else "N/A"
        md.append(
            f"| `{tag}` | **steelsections-rs** | Ready (`0` blocked) | {rs_i['joint_count']} / {rs_i['segment_count']} | {rs_i['steel_takeoff_total_kn']:.3f} (ref {anl_wt}) | {rs_i['anl_applied_max_force_err_kn']:.4f} | {rs_i['anl_applied_max_moment_err_knm']:.4f} |"
        )
        py_b = m["steelsections_python"]["baseline"].get("direct_input")
        if py_b:
            rdy = f"Ready (`{py_b['hold_count']}`)" if py_b["source_elastic_ready"] else f"HOLD (`{py_b['hold_count']}`)"
            af = m["steelsections_python"]["applied_max_force_err_kn"]
            am = m["steelsections_python"]["applied_max_moment_err_knm"]
            md.append(
                f"| `{tag}` | SteelSections (.venv) | {rdy} | {py_b['node_count']} / {py_b['member_count']} | {py_b['steel_takeoff_kn']:.3f} (ref {anl_wt}) | {af if af is not None else 'N/A'} | {am if am is not None else 'N/A'} |"
            )

    md += [
        "",
        "## 2. Solver Performance & Runtime Parity",
        "",
        "| Model | Free DOFs | CLI Solve (ms) | WASM Solve (ms) | ss-py Solve (ms) | Max Equil Res | CLI=WASM Viol | CLI=Py Viol | SteelSections Direct (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tag, m in report_models.items():
        sv = m["steelsections_rs"]["solver"]
        w_ms = sv["wasm"]["solve_ms"] if sv.get("wasm") else "N/A"
        p_ms = sv["ss_py"]["solve_ms"] if sv.get("ss_py") else "N/A"
        w_v = len(sv["wasm_parity"]["violations"]) if sv.get("wasm_parity") else "N/A"
        p_v = len(sv["ss_py_parity"]["violations"]) if sv.get("ss_py_parity") else "N/A"
        py_ms = m["steelsections_python"]["baseline"].get("direct_solve_ms", "HOLD")
        md.append(
            f"| `{tag}` | {sv['n_free_dofs']} | {sv['cli_solve_ms']:.2f} | {w_ms} | {p_ms} | {sv['max_equilibrium_residual']:.2e} | {w_v} | {p_v} | {py_ms} |"
        )

    md += [
        "",
        "## 3. Results Accuracy vs Native STAAD (`.dsp`, `.rea`, `.anl`)",
        "",
        "| Model | Engine | Disp Acc % (Crit Fails) | React Acc % | Station FX / M Acc % | EC3 Acc % (Holds/FP/FF) | SLS DEFL Acc % (Max Err mm) |",
        "|---|---|---:|---:|---|---:|---|",
    ]
    for tag, m in report_models.items():
        rs_r = m["steelsections_rs"]["results"]
        if rs_r:
            sf = rs_r["anl_station_forces"]
            sls = rs_r["sls_deflection_checks"]
            ec3 = rs_r["ec3"]
            md.append(
                f"| `{tag}` | **steelsections-rs** | {rs_r['displacement']['mean_accuracy_pct']:.4f}% ({rs_r['critical_disp_failures']}) | {rs_r['reaction']['mean_accuracy_pct']:.4f}% | {sf['fx_mean_acc_pct']}% / {sf['moment_pair_mean_acc_pct']}% (`n={sf['checked']}`) | {ec3['mean_accuracy_pct']}% ({len(ec3['hold_ids'])}/{len(ec3['false_pass'])}/{len(ec3['false_fail'])}) | {sls['ratio_mean_acc_pct']}% (max {sls['max_defl_abs_err_mm']} mm, {sls['status_mismatches']} mism, `n={sls['matched']}`) |"
            )
        else:
            md.append(f"| `{tag}` | **steelsections-rs** | N/A (input-only `.STD`) | N/A | N/A | N/A | N/A |")
        py_d = m["steelsections_python"]["scored"].get("direct")
        if py_d:
            ef = py_d.get("anl_end0_forces", {})
            ec3 = py_d["ec3"]
            md.append(
                f"| `{tag}` | SteelSections Direct | {py_d['displacement']['mean_accuracy_pct']:.4f}% ({py_d['critical_disp_failures']}) | {py_d['reaction']['mean_accuracy_pct']:.4f}% | {ef.get('fx_mean_acc_pct')}% / {ef.get('moment_pair_mean_acc_pct')}% (`n={ef.get('checked',0)}`) | {ec3['mean_accuracy_pct']}% ({len(ec3['hold_ids'])}/{len(ec3['false_pass'])}/{len(ec3['false_fail'])}) | N/A |"
            )

    md += [
        "",
        "> **Note on SLS DEFL Acc %:** STAAD `.anl` `DEFLECTION CHECKS` prints `ACTUAL DEFL.` rounded to `0.001 m` (`1 mm` quantization), which dominates ratio percentage error on sub-`2 mm` members even when absolute deflection error is small and status agreement is 100%.",
        "",
        "## 4. Round-Trip Validation (`.std` -> Import -> Export `.std'` -> Re-Import & Re-Solve)",
        "",
        "| Model | `steelsections-rs` RT Pass | Max Input Force Err (kN) | Max Disp Err (m) | Max React Err (kN) | Max EC3 Diff | WASM RT OK | `SteelSections` RT Export (Hold / Density) |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for tag, m in report_models.items():
        rt = m["steelsections_rs"]["roundtrip"]
        idiff = rt["input_diff"]
        rdiff = rt["results_diff"]
        w_rt = m["steelsections_rs"]["solver"].get("wasm_rt") or {}
        py_rt = m["steelsections_python"]["baseline"].get("steelsections_roundtrip")
        if py_rt and py_rt.get("export_ok"):
            py_rt_str = (
                f"Export `{py_rt.get('precision')}`, ReimportReady={py_rt.get('reimport_ready')} "
                f"(PyHolds={py_rt.get('reimport_hold_count')}, RsEC3Holds={m['steelsections_python'].get('exported_std_reimported_via_rs_hold_count')}, "
                f"Density={py_rt.get('material_density_exported')})"
            )
        elif py_rt:
            py_rt_str = f"FAIL ({str(py_rt.get('error', ''))[:45]})"
        else:
            py_rt_str = "N/A"
        md.append(
            f"| `{tag}` | **{rt['passed']}** | {idiff['applied_force_max_err_kn']:.2e} | {rdiff['disp_max_abs_err_m']:.2e} | {rdiff['react_max_abs_err_kn']:.2e} | {rdiff['ec3_max_util_abs_err']:.2e} | {w_rt.get('status') == 'ok'} | {py_rt_str} |"
        )

    (out_dir / "benchmark_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    failures = {tag: info["unmet"] for tag, info in acceptance.items() if not info["passed"]}
    if failures:
        raise SystemExit(f"Benchmark acceptance failed: {failures}")
    print(f"Benchmark complete -> {out_dir / 'benchmark_report.json'} & {out_dir / 'benchmark_report.md'}")


if __name__ == "__main__":
    main()
