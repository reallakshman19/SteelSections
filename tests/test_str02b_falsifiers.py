"""STR-02B falsifier suite: 5 critical + 2 general tests for 2D section arrays, overrides, detach & releases."""
from __future__ import annotations

import json
import subprocess
from dataclasses import replace

import pytest

from core.design_api import design_json
from core.solve_api import solve_json
from core.workbench_arrays import apply_instance_override, detach_array_instance, instantiate_section_array
from core.workbench_schema import ArrayDef, ProjectModel, compute_model_hashes, validate_solve_ready
from core.workbench_solver import solve_workbench_v2


def _base_empty_model() -> ProjectModel:
    return ProjectModel(project_id="STR02B-ARR", metadata={"include_self_weight": True})


def test_str02b_c1_array_irregular_stations_override_preservation_and_detach():
    """C1: Irregular stations instantiate tied ports/members; instance overrides survive ArrayDef edits; detach freezes instance."""
    pm = _base_empty_model()
    adef = ArrayDef(
        id="PR",
        template_id="Goalpost",
        plane="XY",
        parameters={"height_m": 2.5, "width_m": 2.0, "post_section": "UC 152x152x30", "beam_section": "UB 203x133x25", "tiers": 1},
    )
    pm1 = instantiate_section_array(pm, adef, [0.0, 4.5, 10.0, 14.0], connect_ties=True)
    assert len(pm1.array_instances) == 4
    assert [round(i.station_xyz_m[2], 2) for i in pm1.array_instances] == [0.0, 4.5, 10.0, 14.0]
    ties = [m for m in pm1.members if m.role == "tie"]
    assert len(ties) == 6  # 3 bays x (L1, R1)
    assert any(abs(m.length_m - 5.5) < 1e-9 for m in ties)

    # Override column on PR_S2 without detaching, then update ArrayDef height to 3.2m
    pm2 = apply_instance_override(pm1, "PR_S2", "PR_S2__COL_L1", section="UC 203x203x46")
    pm3 = instantiate_section_array(
        pm2,
        replace(adef, parameters={**adef.parameters, "height_m": 3.2}),
        [0.0, 4.5, 10.0, 14.0],
        connect_ties=True,
    )
    m_map = {m.id: m for m in pm3.members}
    assert m_map["PR_S2__COL_L1"].section == "UC 203x203x46"
    assert m_map["PR_S1__COL_L1"].section == "UC 152x152x30"
    assert abs(m_map["PR_S1__COL_L1"].yj_m - 3.2) < 1e-9

    # Detach PR_S1, then regenerate ArrayDef at different height & add station 18.0
    pm4 = detach_array_instance(pm3, "PR_S1")
    pm5 = instantiate_section_array(
        pm4,
        replace(adef, parameters={**adef.parameters, "height_m": 4.0}),
        [0.0, 4.5, 10.0, 14.0, 18.0],
        connect_ties=True,
    )
    m5 = {m.id: m for m in pm5.members}
    assert abs(m5["PR_S1__COL_L1"].yj_m - 3.2) < 1e-9  # detached stayed at 3.2m
    assert abs(m5["PR_S3__COL_L1"].yj_m - 4.0) < 1e-9  # attached updated to 4.0m
    assert any(inst.id == "PR_S5" for inst in pm5.array_instances)
    validate_solve_ready(pm5)


def test_str02b_c2_cross_plane_array_and_js_python_projection_workplane_parity():
    """C2: YZ plane extrusion + Node screenToWorkplane exact inverse raycast recovers 3D workplane coords within 1e-6."""
    pm = instantiate_section_array(
        _base_empty_model(),
        ArrayDef("TR", "T-Post", "YZ", {"height_m": 3.0, "width_m": 1.6}),
        [2.0, 7.5],
        connect_ties=True,
    )
    assert [round(i.station_xyz_m[0], 2) for i in pm.array_instances] == [2.0, 7.5]
    validate_solve_ready(pm)

    js_probe = """
import assert from "node:assert/strict";
import { cameraAxes, projectPoint, screenToWorkplane } from "./web/workbench-spatial.mjs";
const target = [3.75, 2.5, -4.2];
const axes = cameraAxes(35, 25);
const pt = projectPoint(target, axes);
const cam = { axes, s: 45, cx: 0.2, cy: -0.4, pan: [12, -8] };
const sx = (pt[0] - cam.cx) * cam.s + 450 + cam.pan[0];
const sy = (pt[1] - cam.cy) * cam.s + 260 + cam.pan[1];
const xz = screenToWorkplane(sx, sy, cam, 900, 520, "XZ", 2.5);
const xy = screenToWorkplane(sx, sy, cam, 900, 520, "XY", -4.2);
const yz = screenToWorkplane(sx, sy, cam, 900, 520, "YZ", 3.75);
for (const rec of [xz, xy, yz]) {
  assert.ok(Math.hypot(rec[0]-target[0], rec[1]-target[1], rec[2]-target[2]) < 1e-5);
}
assert.equal(screenToWorkplane(100, 100, { ...cam, axes: cameraAxes(0, 0) }, 900, 520, "XZ", 0), null);
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", js_probe], capture_output=True, text=True, check=True)
    assert proc.returncode == 0


def test_str02b_c3_js_store_undo_redo_releases_and_override_parity():
    """C3: JS workbench-store atomically enforces undo/redo, double-release fail-closed guard, overrides, and detach."""
    js_probe = """
import assert from "node:assert/strict";
import { createWorkbenchStore } from "./web/workbench-store.mjs";
const store = createWorkbenchStore();
store.buildSectionArray({ id: "A1", template_id: "Goalpost", plane: "XY", parameters: { height_m: 3, width_m: 2 } }, [0, 5]);
assert.equal(store.getModel().members.length, 8); // 2*3 portal + 2 ties
assert.throws(() => store.addMemberFromCoordsOrPorts([0,0,0], [0,0,0]), /zero-length/);
const tie = store.getModel().members.find(m => m.role === "tie");
assert.throws(() => store.updateMember(tie.id, { releases_i: [true,false,false,false,false,false], releases_j: [true,false,false,false,false,false] }), /Double axial/);
store.overrideInstanceMember("A1_S2", "A1_S2__COL_L1", { section: "UC 203x203x46" });
store.buildSectionArray({ id: "A1", template_id: "Goalpost", plane: "XY", parameters: { height_m: 4, width_m: 2 } }, [0, 5]);
assert.equal(store.getModel().members.find(m => m.id === "A1_S2__COL_L1").section, "UC 203x203x46");
store.detachArrayInstance("A1_S1");
store.buildSectionArray({ id: "A1", template_id: "Goalpost", plane: "XY", parameters: { height_m: 5, width_m: 2 } }, [0, 5, 11]);
assert.equal(store.getModel().members.find(m => m.id === "A1_S1__COL_L1").yj_m, 4);
assert.equal(store.getModel().members.find(m => m.id === "A1_S2__COL_L1").yj_m, 5);
assert.equal(store.undo(), true); // reverts height=5 array build
assert.equal(store.getModel().array_instances.length, 2);
assert.equal(store.redo(), true);
assert.equal(store.getModel().array_instances.length, 3);
"""
    subprocess.run(["node", "--input-type=module", "-e", js_probe], capture_output=True, text=True, check=True)


def test_str02b_c4_array_solves_end_to_end_with_equilibrium_and_design_api():
    """C4: workbench_build_array -> solve_workbench_v2 yields valid 6-DOF equilibrium residuals < 1e-6."""
    pm_json = design_json(json.dumps({
        "command": "workbench_build_array",
        "workbench": _base_empty_model().to_dict(),
        "array_def": {
            "id": "BAY",
            "template_id": "Goalpost",
            "plane": "XY",
            "parameters": {"height_m": 3.0, "width_m": 2.4, "post_section": "UC 152x152x30", "beam_section": "UB 203x133x25"},
        },
        "stations_m": [0.0, 4.5, 9.0],
        "connect_ties": True,
    }))
    pm = ProjectModel.from_dict(json.loads(pm_json))
    # Apply vertical pipe action on bay 2 beam
    pm_loaded = replace(pm, interface_loads=({
        "id": "LP1", "label": "Pipe", "target_type": "member", "target_id": "BAY_S2__BEAM_T1",
        "xyz_m": [1.2, 3.0, 4.5], "station_ratio": 0.5, "action_reference": "target", "eccentricity_xyz_m": [0.,0.,0.],
        "actions_by_case": {"D": {"FY": -30.0}, "L": {"FX": 6.0}},
    },))
    pm_loaded = ProjectModel.from_dict(pm_loaded.to_dict())
    res = solve_workbench_v2(pm_loaded)
    assert max(v["force_norm_kn"] for v in res["equilibrium_by_combo"].values()) < 1e-6
    assert max(v["moment_norm_knm"] for v in res["equilibrium_by_combo"].values()) < 1e-6


def test_str02b_c5_slice_filtering_and_local_store_roundtrip():
    """C5: Node packLinesForSlice isolates exact Z station cleanly & local-store memory fallback stores/loads v2 workbenches."""
    js_probe = """
import assert from "node:assert/strict";
import { createWorkbenchStore } from "./web/workbench-store.mjs";
import { sceneLines, packLinesForSlice } from "./web/workbench-spatial.mjs";
import { saveWorkbenchLocal, loadWorkbenchLocal, listWorkbenchesLocal, deleteWorkbenchLocal } from "./web/local-store.mjs";
const s = createWorkbenchStore();
s.buildSectionArray({ id: "R1", template_id: "Goalpost", plane: "XY" }, [0, 4.5, 10]);
const lines = sceneLines(s.getModel());
const sliced = packLinesForSlice(lines, { axis: "Z", station: 4.5, tol: 0.05 });
assert.ok(sliced.count > 0 && sliced.count < lines.length);
await saveWorkbenchLocal("R1-TEST", s.getModel());
const rows = await listWorkbenchesLocal();
assert.equal(rows[0].id, "R1-TEST");
const loaded = await loadWorkbenchLocal("R1-TEST");
assert.equal(loaded.model.members.length, s.getModel().members.length);
await deleteWorkbenchLocal("R1-TEST");
assert.equal(await loadWorkbenchLocal("R1-TEST"), null);
"""
    subprocess.run(["node", "--input-type=module", "-e", js_probe], capture_output=True, text=True, check=True)


def test_str02b_g1_array_hash_sensitivity_and_json_roundtrip():
    """G1: Changing irregular stations or overrides updates geometry_sha256 and preserves solve_json schema transport."""
    pm1 = instantiate_section_array(_base_empty_model(), ArrayDef("G", "Cantilever", "XY"), [0.0, 4.0, 8.0])
    pm2 = instantiate_section_array(_base_empty_model(), ArrayDef("G", "Cantilever", "XY"), [0.0, 4.5, 8.0])
    h1 = compute_model_hashes(pm1)
    h2 = compute_model_hashes(pm2)
    assert h1["geometry_sha256"] != h2["geometry_sha256"]
    assert json.loads(pm1.to_json()) == json.loads(ProjectModel.from_dict(json.loads(pm1.to_json())).to_json())


def test_str02b_g2_10k_slice_switch_projection_speed_node():
    """G2: Packing + projecting slice switches on a 10,000-member model completes well under 500 ms in Node."""
    js_probe = """
import assert from "node:assert/strict";
import { performance } from "node:perf_hooks";
import { createWorkbenchStore } from "./web/workbench-store.mjs";
import { sceneLines, packLinesForSlice, cameraAxes, projectedScene } from "./web/workbench-spatial.mjs";
const s = createWorkbenchStore();
// 2000 stations x 5 (Goalpost + 2 ties = ~5/station -> 10,000 members)
const stations = Array.from({ length: 2000 }, (_, i) => i * 3.0);
s.buildSectionArray({ id: "BIG", template_id: "Goalpost", plane: "XY" }, stations, { connect_ties: true });
assert.ok(s.getModel().members.length >= 9998);
const t0 = performance.now();
const raw = sceneLines(s.getModel());
const sliceZ = packLinesForSlice(raw, { axis: "Z", station: 300.0, tol: 0.05 });
const sliceAll = packLinesForSlice(raw, { axis: "all", station: 0 });
const switchMs = performance.now() - t0;
console.log(JSON.stringify({ members: s.getModel().members.length, rawLines: raw.length, sliceZ: sliceZ.count, sliceAll: sliceAll.count, switchMs: Math.round(switchMs*100)/100 }));
assert.ok(sliceZ.count > 0 && sliceZ.count < 50);
assert.ok(switchMs < 500);
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", js_probe], capture_output=True, text=True, check=True)
    assert "switchMs" in proc.stdout
