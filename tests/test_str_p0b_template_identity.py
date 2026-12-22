"""Independent support geometry witnesses and JS/Python array identity parity."""
import json
import math
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from core.frame_topology import SupportInput, build_frame_topology
from core.workbench_arrays import instantiate_section_array
from core.workbench_schema import ArrayDef, ProjectModel

W = 2.4
H = 3.0
PARAMS = {"height_m": H, "width_m": W}
IDENTITIES = [
    ("wall_cantilever", "Cantilever", ((0.,0.),), ((0.,0.),(W,0.)), "wall_bracket", 1),
    ("floor_l_frame", "L-Type", ((0.,0.),), ((0.,0.),(0.,H),(W,H)), "floor_post", 2),
    ("overhead_l_frame", None, ((0.,H),), ((0.,H),(0.,0.),(W,0.)), "overhead_hanger", 2),
    ("floor_t_post", "T-Post", ((0.,0.),), ((0.,0.),(0.,H),(-W/2,H),(W/2,H)), "floor_post", 3),
    ("floor_goalpost", "Goalpost", ((0.,0.),(W,0.)), ((0.,0.),(W,0.),(0.,H),(W,H)), "floor_post", 3),
    ("overhead_goalpost", "Inverted Goalpost", ((0.,H),(W,H)), ((0.,H),(W,H),(0.,0.),(W,0.)), "overhead_hanger", 3),
]
ALIASES = {
    "Cantilever": "floor_l_frame", "L-Type": "overhead_l_frame", "T-Post": "floor_t_post",
    "Goalpost": "floor_goalpost", "Inverted Goalpost": "overhead_goalpost",
}

def build(template, plane="XY", stations=(0.,4.5), params=PARAMS, base=None):
    return instantiate_section_array(base or ProjectModel(), ArrayDef("A",template,plane,params),
                                     stations, connect_ties=False)

def historic_xz(template):
    p = Path(__file__).with_name("fixtures") / "legacy_xz_arrays.json"
    d = json.loads(p.read_text())
    assert d["source_commit"] == "4dccecbf134876459b6f55ece59e1b54df9b1dc5"
    return ProjectModel.from_dict(d["fixtures"]["unit:"+template])


def node_descriptors(model):
    return {p.xyz_m for p in model.joint_ports}

@pytest.mark.parametrize("topology,parametric,supports,nodes,orient,member_count", IDENTITIES)
def test_independent_topology_and_parametric_orientation(topology,parametric,supports,nodes,orient,member_count):
    m = build(topology,stations=(0.,))
    assert m.array_defs[0].template_id == topology
    assert node_descriptors(m) == {(*p,0.) for p in nodes}
    assert {s.xyz_m for s in m.supports} == {(*p,0.) for p in supports}
    assert all(s.orientation == orient and s.restraint_6dof == (True,)*6 for s in m.supports)
    assert len(m.members) == member_count
    assert all(not any(p.releases_6dof) for p in m.joint_ports)
    assert all(not any((*member.releases_i,*member.releases_j)) for member in m.members)
    if parametric:
        reference = build_frame_topology(SupportInput(parametric,H,W,"UC 152x152x30","UB 203x133x25",0., 0., 0.))
        assert reference["anchor_orientation"] == orient
        assert {reference["nodes"][s] for s in reference["support_nodes"]} == {(*p,0.) for p in supports}
        assert node_descriptors(m) <= set(reference["nodes"].values())
    if topology == "wall_cantilever":
        arm, = m.members
        assert (arm.is_cantilever,arm.Le_x_m,arm.Le_y_m,arm.L_ltb_m)==(True,2*W,2*W,W)

@pytest.mark.parametrize("legacy,explicit", ALIASES.items())
def test_legacy_wire_and_canonical_geometry_unchanged_on_reopen_and_rebuild(legacy,explicit):
    original = historic_xz(legacy)
    reopened = ProjectModel.from_dict(json.loads(original.to_json()))
    rebuilt = build(explicit, "XZ", base=reopened)
    assert rebuilt.to_dict() == original.to_dict()
    assert rebuilt.array_defs[0].template_id == legacy
    assert all(s.orientation == ("ceiling_hanger" if legacy in {"L-Type","Inverted Goalpost"} else "floor_post")
               for s in rebuilt.supports)

def test_wrong_shape_plane_and_unrecognised_ids_never_guess():
    legacy=build("Cantilever")
    with pytest.raises(ValueError, match="use a new Array ID"):
        build("wall_cantilever",base=legacy)
    for shape, plane in [("wall_cantilever","YZ"),("floor_l_frame","XZ"),("overhead_l_frame","XZ")]:
        with pytest.raises(ValueError, match="global Y is vertical"):
            build(shape,plane)
    for alias in ALIASES:
        with pytest.raises(ValueError,match="global Y is vertical"):
            build(alias,"XZ")
    with pytest.raises(ValueError,match="global Y is vertical"):
        build("Cantilever","XZ",base=legacy)
    with pytest.raises(ValueError,match="cannot be reoriented in place"):
        build("L-Type","XY",base=historic_xz("L-Type"))
    with pytest.raises(ValueError,match="Unknown array topology"):
        build("typo-portal")
    # Existing historical fallback can still rebuild exactly, without migrating.
    existing = build("Goalpost")
    previous = replace(existing, array_defs=(replace(existing.array_defs[0],template_id="legacy-vendor-name"),))
    assert build("floor_goalpost",base=previous).to_dict() == previous.to_dict()

@pytest.mark.parametrize("template,plane", [(x[0], "XY") for x in IDENTITIES] +
    [(x[0], "YZ") for x in IDENTITIES if x[0] != "wall_cantilever"] +
    [(x,"XZ") for x in ALIASES])
def test_native_browser_store_array_identity_and_analysis_parity(template,plane):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    native=historic_xz(template) if plane == "XZ" else build(template,plane)
    js = """
    import { createEmptyWorkbench, createWorkbenchStore, resolveArrayTemplateId } from './web/workbench-store.mjs';
    import assert from 'node:assert/strict';
    const [id, plane, p, historic] = JSON.parse(process.argv[1]);
    const s = createWorkbenchStore(historic || createEmptyWorkbench());
    const definition = {id:'A', template_id:id, plane, parameters:p};
    if (plane === "XZ") {
      const fresh = createWorkbenchStore(createEmptyWorkbench());
      assert.throws(() => fresh.buildSectionArray(definition, [0,4.5]), /global Y is vertical/);
      assert.throws(() => s.buildSectionArray({...definition, plane:"XY"}, [0,4.5]), /cannot be reoriented in place/);
    } else {
      s.buildSectionArray(definition, [0,4.5], { connect_ties:false });
      if (id !== "wall_cantilever") {
        assert.throws(() => s.buildSectionArray({...definition, plane:"XZ"}, [0,4.5]), /global Y is vertical/);
      }
    }
    const first = s.getModel();
    const reopened = createWorkbenchStore(JSON.parse(JSON.stringify(first)));
    const explicit = resolveArrayTemplateId(id);
    reopened.buildSectionArray({...definition, template_id:explicit}, [0,4.5], {connect_ties:false});
    assert.deepEqual({...reopened.getModel(), revision:first.revision}, first);
    const rebuilt = reopened.getModel();
    assert.throws(() => reopened.buildSectionArray({...definition, template_id: id === 'wall_cantilever' ? 'floor_goalpost' : 'wall_cantilever'}, [0,4.5]), /use a new Array ID/);
    assert.deepEqual(reopened.getModel(), rebuilt);
    console.log(JSON.stringify(first));
    """
    result=subprocess.run([node,"--input-type=module","-e",js,json.dumps([template,plane,PARAMS,native.to_dict() if plane=="XZ" else None])],
                          check=True, text=True,capture_output=True)
    jsmodel=json.loads(result.stdout)
    for field in ("array_defs","array_instances","joint_ports","supports","members","grid"):
        assert jsmodel[field] == json.loads(native.to_json())[field], field

