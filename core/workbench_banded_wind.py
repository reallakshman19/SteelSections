"""Project-input pressure bands converted to native Workbench member line loads."""
from __future__ import annotations

from types import SimpleNamespace

from core.bs_sections import BS_SECTIONS
from core.environmental_wind_contract import add, cross, equal, member_snapshot, mul, num, projection, sub, text
from core.staad_import_load_generation import GEOMETRY_TOLERANCE, height_band_intervals


META = "banded_wind_receipts"
SCHEMA = "steel-sections/workbench-banded-wind/v1"
LINE_PREFIX = "WBL_"
DIRECTIONS = {"+X": [1, 0, 0], "-X": [-1, 0, 0], "+Z": [0, 0, 1], "-Z": [0, 0, -1]}


def _inputs(model, draft):
    case = draft.get("case_id")
    registered = model.get("load_cases", {}).get(case, {})
    if registered.get("category") != "wind" or registered.get("zero") is not False:
        raise ValueError("Select a named wind case that can receive generated loads")
    axis = draft.get("direction")
    if axis not in DIRECTIONS:
        raise ValueError("Choose a signed horizontal wind direction")
    datum = draft.get("datum_y_m")
    multiplier = draft.get("exposure_multiplier")
    if not num(datum) or not num(multiplier) or multiplier <= 0:
        raise ValueError("Supply a finite wind datum and positive exposure multiplier")
    envelope = draft.get("open_envelope_reviewed")
    source = draft.get("source_ref")
    if type(envelope) is not bool or not text(source):
        raise ValueError("Record the pressure source and the open-section projection choice")
    ids = draft.get("member_ids")
    if not isinstance(ids, list) or not ids or not all(map(text, ids)) or len(set(ids)) != len(ids):
        raise ValueError("Choose distinct exposed frame members")
    band_rows = draft.get("bands")
    if not isinstance(band_rows, list) or not 1 <= len(band_rows) <= 64:
        raise ValueError("Supply one to 64 pressure bands")
    tops, pressures = [], []
    for row in band_rows:
        top, pressure = row["top_m"], row["pressure_kn_m2"]
        if not num(top) or not num(pressure) or top <= (tops[-1] if tops else 0) or pressure < 0:
            raise ValueError("Band tops must increase above zero and pressures must be nonnegative")
        tops.append(top)
        pressures.append(pressure)
    request = {
        "case_id": case, "direction": axis, "datum_y_m": datum, "exposure_multiplier": multiplier,
        "open_envelope_reviewed": envelope, "source_ref": source, "member_ids": sorted(ids),
        "bands": [{"top_m": top, "pressure_kn_m2": pressure} for top, pressure in zip(tops, pressures)],
    }
    return request, [0.0, *tops], pressures


def _section(model, name):
    custom = [r for r in model.get("custom_sections", ()) if r["name"] == name]
    if custom:
        if len(custom) != 1 or name in BS_SECTIONS:
            raise ValueError(f"Ambiguous section identity for {name}")
        data = custom[0]
        dimensions = {key: data.get(key) for key in ("D", "B", "t", "T")}
        if not all(num(value) and value > 0 for value in dimensions.values()):
            raise ValueError(f"Wind projection needs positive, explicit outer dimensions and thicknesses for {name}")
        if dimensions["t"] >= dimensions["B"] or dimensions["T"] >= dimensions["D"]:
            raise ValueError(f"Invalid section shape for the wind projection of {name}")
        return SimpleNamespace(section_type=data.get("section_type"), **dimensions)
    if name in BS_SECTIONS:
        return BS_SECTIONS[name]
    from core.published_supplement import is_reserved, section_registry
    section = section_registry(name)[0].get(name) if is_reserved(name) else None
    if section is None:
        raise ValueError(f"No supported section geometry for {name}")
    return section


def plan_banded_wind(model, draft):
    request, heights, pressures = _inputs(model, draft)
    case = request["case_id"]
    direction = DIRECTIONS[request["direction"]]
    members = {m["id"]: m for m in model.get("members", ())}
    rows, witnesses = [], []
    force = [0.0, 0.0, 0.0]
    moment = [0.0, 0.0, 0.0]
    for key in request["member_ids"]:
        member = members.get(key)
        if member is None or member.get("role") == "sleeper":
            raise ValueError(f"Wind member {key} must be an existing frame member")
        snapshot = member_snapshot(member)
        section = _section(model, snapshot["section"])
        span, sine, breadth, _, method = projection(snapshot, section, direction, request["open_envelope_reviewed"], banded=True)
        a, b = snapshot["a"], snapshot["b"]
        start, end = a[1] - request["datum_y_m"], b[1] - request["datum_y_m"]
        if max(start, end) > heights[-1] + GEOMETRY_TOLERANCE and sine > 1e-12:
            raise ValueError(f"Wind profile does not cover the height of {key}")
        projected_area = 0.0
        first_row = len(rows)
        for lo, hi, index in height_band_intervals(start, end, heights):
            if sine <= 1e-12 or start + (lo + hi) / 2 * (end - start) < 0:
                continue
            area = span * (hi - lo) * sine * breadth
            projected_area += area
            pressure = pressures[min(max(index - 1, 0), len(pressures) - 1)]
            density = mul(direction, pressure * request["exposure_multiplier"] * sine * breadth)
            if not any(density):
                continue
            if not all(map(num, density)) or len(rows) >= 10000:
                raise ValueError("The wind profile exceeds the supported action magnitude or record budget")
            mid = add(a, mul(sub(b, a), (lo + hi) / 2))
            resultant = mul(density, span * (hi - lo))
            force = add(force, resultant)
            moment = add(moment, cross(mid, resultant))
            rows.append({
                "id": f"{LINE_PREFIX}{case}_{len(rows) + 1}", "member_id": key, "axes": "global",
                "start_ratio": lo, "end_ratio": hi, "actions_by_case": {case: {"start_kn_m": density, "end_kn_m": density}},
            })
        witnesses.append({
            "snapshot": snapshot, "projection": method, "breadth_m": breadth, "projected_area_m2": projected_area,
            "section_geometry_m": [section.D, section.B, section.t, section.T],
            "line_ids": [row["id"] for row in rows[first_row:]],
        })
    if not rows or not all(map(num, [*force, *moment])):
        raise ValueError("The exposed spans and pressure bands must produce finite nonzero wind actions")
    return {"schema": SCHEMA, "definition": request, "members": witnesses, "generated_rows": rows,
            "total_force_kn": force, "total_moment_origin_knm": moment}


def banded_wind_errors(model, *, require_combinations):
    receipts = (model.get("metadata") or {}).get(META, {})
    line_rows = [row for row in model.get("member_line_loads", ())
                 if isinstance(row, dict) and str(row.get("id", "")).startswith(LINE_PREFIX)]
    if not isinstance(receipts, dict):
        return ["Banded wind receipts must be a case register"]
    found = {row["id"]: row for row in line_rows}
    try:
        for case, receipt in receipts.items():
            if receipt["definition"]["case_id"] != case or not equal(receipt, plan_banded_wind(model, receipt["definition"])):
                raise ValueError(f"wind profile {case} is stale after a model or section change")
            for row in receipt["generated_rows"]:
                if not equal(found.pop(row["id"], None), row):
                    raise ValueError(f"wind line {row['id']} no longer matches its preview")
            if require_combinations and not any(factors.get(case, 0) != 0
                    for group in (model.get("load_combinations") or {}).values() for factors in group.values()):
                raise ValueError(f"include wind case {case} in an explicit load combination")
        if found or len(line_rows) != sum(len(r["generated_rows"]) for r in receipts.values()):
            raise ValueError("generated wind lines require one matching pressure profile")
    except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError) as error:
        return [f"Banded wind: {error}"]
    return []
