import copy
import json
from pathlib import Path

import pytest

from core.solve_api import solve_json
from core.staad_export import export_staad
from core.staad_import import parse_staad
from core.staad_import_load_generation import workbench_oneway_floor


def test_oneway_floor_uses_receiving_direction_and_closed_bay_width():
    nodes = [[0, 2, 0], [4, 2, 0], [4, 2, 3], [0, 2, 3]]
    corners = [str(i) for i in range(len(nodes))]
    edges = [{"id": f"B{i}", "ni_port": a, "nj_port": b, "role": "beam"}
             for i, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1]))]
    model = {
        "joint_ports": [{"id": i, "xyz_m": p} for i, p in zip(corners, nodes)], "members": edges,
        "load_cases": {"DL": {"name": "Deck pressure", "category": "gravity", "zero": False}},
    }
    report = workbench_oneway_floor(model, {
        "name": "Deck A", "case_id": "DL", "member_ids": [m["id"] for m in edges],
        "towards": "B0", "pressure_kn_m2": 2.0,
    })
    assert report["total_area_m2"] == pytest.approx(12)
    assert report["total_force_y_kn"] == pytest.approx(-24)
    assert [(row["member_id"], row["length_m"], row["width_m"], row["line_kn_m"]) for row in report["rows"]] == [
        ("B0", 4, 1.5, -3), ("B2", 4, 1.5, -3),
    ]


def test_authored_truss_transfers_member_loads_and_exports_the_native_specification():
    fixture = Path(__file__).parent / "fixtures" / "shear-frame-cantilever.json"
    model = json.loads(fixture.read_text())["model"]
    model["joint_ports"][1]["xyz_m"] = [0.0, 2.0, 0.0]
    member = model["members"][0]
    member.update(xj_m=0.0, yj_m=2.0, pinned=True,
                  releases_i=[False, False, False, True, True, True],
                  releases_j=[False, False, False, False, True, True])
    member.setdefault("provenance", {})["analysis_member_kind"] = "TRUSS"
    model["supports"].append({**model["supports"][0], "id": "SB", "port_id": "B", "xyz_m": [0, 2, 0],
                              "restraint_6dof": [True, False, True, False, False, False]})
    model["interface_loads"] = []
    model["load_combinations"] = {"ULS": {"U L": {"L": 1.0}}, "SLS": {"S L": {"L": 1.0}}}
    model["member_line_loads"] = [{"id": "L1", "member_id": "M", "axes": "global", "start_ratio": 0, "end_ratio": 1,
                                     "actions_by_case": {"L": {"start_kn_m": [4, -3, 0], "end_kn_m": [4, -3, 0]}}}]
    truss = json.loads(solve_json(json.dumps(model)))["result"]
    assert truss["reactions"]["A"]["ULS_combos"]["U L"]["Fx_kn"] == pytest.approx(-4)
    assert truss["reactions"]["B"]["ULS_combos"]["U L"]["Fx_kn"] == pytest.approx(-4)
    assert truss["reactions"]["A"]["ULS_combos"]["U L"]["Fy_kn"] == pytest.approx(6)
    assert truss["members"]["M"]["Mx_knm"] == pytest.approx(0, abs=1e-8)
    assert truss["members"]["M"]["My_knm"] == pytest.approx(0, abs=1e-8)

    exported = export_staad(model)
    assert exported["mapping"]["members"][0]["member_kind"] == "TRUSS"
    assert parse_staad(exported["std_text"])["trusses"]

    frame = copy.deepcopy(model)
    frame["members"][0]["pinned"] = False
    del frame["members"][0]["provenance"]["analysis_member_kind"]
    frame["supports"][1]["restraint_6dof"][3:] = [True, True, True]
    released = json.loads(solve_json(json.dumps(frame)))["result"]["members"]["M"]
    assert max(abs(released["Mx_knm"]), abs(released["My_knm"])) == pytest.approx(2)
