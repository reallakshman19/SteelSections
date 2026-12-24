"""Validate active source actions against their reviewed immutable receipts.

This is a model integrity check, not validation of the upstream piping solve.
Historical deleted receipts are retained; a live action needs exactly one
receipt and all reviewed cases. No copying of measured source actions.
"""
from __future__ import annotations

from dataclasses import asdict
import math
import re

AXES = ("FX", "FY", "FZ", "MX", "MY", "MZ")
ABSOLUTE = {"SUS", "SUS2", "OPE1", "OPE2", "HYD"}
ROTATIONS = {
    "zup-x": ((0, 1), (2, 1), (1, -1)),
    "zup-z": ((1, 1), (2, 1), (0, 1)),
    "zup-negx": ((0, -1), (2, 1), (1, 1)),
    "zup-negz": ((1, -1), (2, 1), (0, -1)),
}


def _num(x):
    return type(x) in (int, float) and math.isfinite(x)


def _vec(x, n):
    return isinstance(x, (tuple, list)) and len(x) == n and all(_num(v) for v in x)


def _equal(a, b):
    """Strict JSON value equality, including type safety for bool vs number."""
    if _num(a) and _num(b):
        return a == b
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(_equal(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def _close(a, b, n):
    return _vec(a, n) and _vec(b, n) and all(math.isclose(x, y, rel_tol=1e-12, abs_tol=0.0) for x, y in zip(a, b))


def _pipe(load):
    return load.id.startswith("PCD-") or any(c.startswith("PCD_") for c in load.actions_by_case)


def pipe_custody_errors(model):
    errors = []
    def err(load, why):
        errors.append(f"Pipe source custody {load}: {why}")
    records = model.metadata.get("pipe_reaction_imports", [])
    if not isinstance(records, list):
        return ["Pipe source custody: invalid receipt history"]
    by_id = {}
    for record in records:
        if not isinstance(record, dict) or record.get("schema") != "pcd-review-v1" or not isinstance(record.get("source"), dict) or not isinstance(record.get("rows"), list) or not isinstance(record.get("loadSnapshots"), list):
            err("history", "invalid receipt structure")
            continue
        source = record["source"]
        digest = source.get("sha256")
        fingerprint = source.get("fingerprint")
        basis = record.get("axes")
        if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest) or not isinstance(fingerprint, str) or not re.fullmatch("[a-f0-9]{8}", fingerprint) or source.get("exportFreshness") != "DONE" or not isinstance(basis, str) or basis not in ROTATIONS:
            err("history", "invalid source SHA-256, freshness, fingerprint or axis mapping")
            continue
        rows_by_id = {}
        for row in record["rows"]:
            if not isinstance(row, dict) or not isinstance(row.get("loadId"), str):
                err("history", "invalid source case row")
                continue
            rows_by_id.setdefault(row["loadId"], []).append(row)
        snap_ids = set()
        for snap in record["loadSnapshots"]:
            if not isinstance(snap, dict) or not isinstance(snap.get("id"), str) or snap["id"] in snap_ids:
                err("history", "invalid or duplicate source snapshot")
                continue
            snap_ids.add(snap["id"])
            by_id.setdefault(snap["id"], []).append((source, basis, snap, rows_by_id.get(snap["id"], [])))
        if snap_ids != set(rows_by_id):
            err("history", "snapshot/row identity mismatch")
    scenario = model.metadata.get("pipe_hypothetical_scenario")
    hypothetical = [l for l in model.interface_loads if l.id.startswith("HYP-PCD-") or any(c.startswith("HYP_PCD_") for c in l.actions_by_case)]
    if scenario is not None or hypothetical:
        if (not isinstance(scenario, dict) or scenario.get("schema") != "pcd-hypothetical-v1" or not isinstance(scenario.get("reason"), str) or not scenario["reason"].strip()
                or not isinstance(scenario.get("original_receipts"), list) or not scenario["original_receipts"]
                or not isinstance(scenario.get("original_loads"), list) or not scenario["original_loads"]
                or not model.project_id.endswith("-HYPOTHETICAL")):
            err("project", "hypothetical actions require a separate named study and original source custody/reason")
        if any(_pipe(l) for l in model.interface_loads) or records:
            err("project", "do not mix actual source actions with the hypothetical scenario")
        cases = {c for l in hypothetical for c in l.actions_by_case if c.startswith("HYP_PCD_")}
        if hypothetical:
            for group in ("ULS", "SLS"):
                used = set()
                for factors in (model.load_combinations or {}).get(group, {}).values():
                    active = {c for c in cases if _num(factors.get(c)) and factors[c] != 0}
                    if len(active) > 1 or any(factors[c] <= 0 for c in active):
                        err("project", "hypothetical absolute cases must retain separate positive combinations")
                    used.update(active)
                if not cases or used != cases:
                    err("project", f"hypothetical absolute cases require explicit {group} coverage")
    active_digests = set()
    seen_sources = set()
    source_cases = {}
    target_cases = {}
    for load in model.interface_loads:
        if not _pipe(load) and load.id not in by_id:
            continue
        matches = by_id.get(load.id, [])
        if len(matches) != 1:
            err(load.id, "exactly one original reviewed receipt required; copied/unreviewed source actions cannot be solved")
            continue
        source, basis, snapshot, rows = matches[0]
        digest = source["sha256"]
        active_digests.add(digest)
        canonical = asdict(load)
        # Ignore a display-only label. Match every analytical field including
        # absent friction (legacy imported snapshots omit explicit null).
        fields = ("id", "target_type", "target_id", "xyz_m", "station_ratio", "interface_kind", "friction_mu", "action_reference", "eccentricity_xyz_m", "actions_by_case")
        if any(not _equal(canonical.get(k), snapshot.get(k)) for k in fields):
            err(load.id, "current analytical action or target differs from reviewed source snapshot; remove/re-import with reviewed mapping")
        if not rows or load.target_type != "member":
            err(load.id, "missing source case rows or unsupported target")
            continue
        cases = set()
        nodes = set()
        for row in rows:
            node, case, target = row.get("node"), row.get("sourceCase"), row.get("targetCase")
            if not isinstance(node, str) or not node or not isinstance(case, str) or case not in ABSOLUTE or not isinstance(target, str) or not target.startswith("PCD_"):
                err(load.id, "invalid source node or absolute case identity")
                continue
            nodes.add(node)
            key = (digest, node, case)
            if key in seen_sources or target in cases:
                err(load.id, "duplicate active source node/case or target case")
            seen_sources.add(key)
            cases.add(target)
            if source_cases.setdefault(case, target) != target or target_cases.setdefault(target, case) != case:
                err(load.id, "inconsistent source/target case map")
            if row.get("fingerprint") != source["fingerprint"] or row.get("sourceStatus") != "CALCULATED" or row.get("sourceBasis") != case:
                err(load.id, "invalid source case status or fingerprint")
            raw, offset = row.get("rawSupportOnPipe_N_Nmm"), row.get("offset_mm")
            if not _vec(raw, 6) or not _vec(offset, 3):
                err(load.id, "incomplete original six actions or offset")
                continue
            force = [-raw[i] * sign / 1000 for i, sign in ROTATIONS[basis]]
            moment = [-raw[3+i] * sign / 1e6 for i, sign in ROTATIONS[basis]]
            converted = force + moment
            if any(x == 0 and raw[i + start] != 0 for start, values in ((0, force), (3, moment)) for (i, _), x in zip(ROTATIONS[basis], values)):
                err(load.id, "source unit conversion underflow")
            actual = load.actions_by_case.get(target, {})
            if set(actual) != set(AXES) or not _close([actual.get(k) for k in AXES], converted, 6) or not _close(row.get("loadOnSteel_kN_kNm"), converted, 6):
                err(load.id, "signed source vector does not reconcile with active action")
            reference = row.get("reference")
            r = [x / 1000 for x in offset]
            if reference not in ("target", "interface") or reference == "target" and any(r) or reference != load.action_reference or not _equal(r, load.eccentricity_xyz_m) or row.get("targetMember") != load.target_id or not _equal(row.get("targetXYZ_m"), load.xyz_m):
                err(load.id, "source datum, mapped member, offset or XYZ no longer reconciles")
            x, y, z = r
            fx, fy, fz = force
            at_target = [moment[0]+y*fz-z*fy, moment[1]+z*fx-x*fz, moment[2]+x*fy-y*fx] if reference == "interface" else moment
            if not _close(row.get("targetMoment_kNm"), at_target, 3):
                err(load.id, "reviewed target moment is inconsistent with r × F")
        if len(nodes) != 1 or cases != set(load.actions_by_case):
            err(load.id, "receipt must cover one exact source node and every live case")
    if len(active_digests) > 1:
        err("project", "multiple active source file digests; remove superseded actions and re-import one reviewed original")
    return errors
