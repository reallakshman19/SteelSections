"""CL-03/04/06b: ownership/custody across conversion, station translation and reload."""
import json
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from core.analysis_settings import AnalysisSettings
from core.frame_topology import PipeLoad, SupportInput
from core.published_supplement import bindings
from core.template_converter import solve_workbench_v2, support_input_to_workbench_v2
from core.workbench_arrays import instantiate_section_array, move_array_station
from core.workbench_schema import ArrayDef, ProjectModel, compute_model_hashes

ROOT = Path(__file__).resolve().parents[1]
TYPES = {
    "Cantilever": "wall_cantilever", "L-Type": "floor_l_frame", "T-Post": "floor_t_post",
    "Inverted Goalpost": "overhead_goalpost", "Goalpost": "floor_goalpost",
}
SUP_RHS = "SUP-R01 | RHS 120x60x5 | Celsius 355"

def projection(kind, published=False):
    inp = SupportInput(kind, 3., 2.4, "UC 152x152x30", SUP_RHS if published else "UB 203x133x25",
        0., 0., 0., use_knee_brace=kind!="Cantilever", brace_offset_m=.3,
        pipe_loads=(PipeLoad("A",.36,12.,1.,2.,13.,1.,.02,.03),
                    PipeLoad("B",.82,8.,-.5,1.,0.,-.25,-.03,.01)),
        analysis=AnalysisSettings(portal_joint_json='{"left":"major_pin"}' if kind=="Goalpost" else ""))
    return support_input_to_workbench_v2(inp, {"footing":{"mode":"Combined Strip"}})

def old_wire(m, kind):
    """Exactly the identity markings emitted by the legacy converter."""
    d = m.array_defs[0]
    params = {k:v for k,v in d.parameters.items() if not k.startswith("_source_")}
    return replace(m, array_defs=(replace(d, template_id=kind, parameters=params),),
        joint_ports=tuple(replace(p,provenance={k:v for k,v in p.provenance.items()
                                               if k not in {"array_def_id","array_instance_id"}}
                                  ) for p in m.joint_ports),
        members=tuple(replace(p,provenance={k:v for k,v in p.provenance.items()
                                            if k not in {"array_def_id","template_member"}}
                               ) for p in m.members))

def node_replay(m, key, expect):
    exe=shutil.which("node")
    if not exe: pytest.skip("Node not available")
    code="""
import fs from 'node:fs'; import assert from 'node:assert/strict';
import { createWorkbenchStore, savedArrayTopologyId, arrayStationPortIds } from './web/workbench-store.mjs';
const {data,key,expect}=JSON.parse(fs.readFileSync(0,'utf8'));
const store=createWorkbenchStore(data), first=JSON.stringify(store.getModel()), d=data.array_defs[0];
assert.equal(savedArrayTopologyId(data,d), key);
assert.throws(()=>store.buildSectionArray(d,[0,4]),/create a separate array with a new ID/);
assert.equal(JSON.stringify(store.getModel()),first);
assert.equal(store.canUndo(),false);
assert.deepEqual([...arrayStationPortIds(data,'ARR-01')].sort(),data.joint_ports.map(p=>p.id).sort());
if (data.foundations.length) {
  assert.throws(()=>store.moveArrayStation('ARR-01',4.125),/Choose keep or move/);
  assert.equal(JSON.stringify(store.getModel()),first);
}
store.moveArrayStation('ARR-01',4.125,{foundationPolicy:'move'});
const after=structuredClone(store.getModel());
const normalize=m=>JSON.parse(JSON.stringify({...m, revision:1}));
assert.deepEqual(normalize(after),normalize(expect));
store.undo();assert.equal(JSON.stringify(store.getModel()),first);
store.redo();assert.deepEqual(store.getModel(),after);
const reopen=createWorkbenchStore(JSON.parse(JSON.stringify(after)));
assert.deepEqual(reopen.getModel(),after);
assert.throws(()=>reopen.buildSectionArray(d,[4.125]),/create a separate array with a new ID/);
assert.deepEqual(reopen.getModel(),after);
"""
    subprocess.run([exe,"--input-type=module","-e",code],cwd=ROOT,check=True,text=True,
        input=json.dumps(dict(data=m.to_dict(),key=key,expect=expect.to_dict())))


@pytest.mark.parametrize("kind,key", TYPES.items())
@pytest.mark.parametrize("legacy", [False, True])
def test_converted_snapshot_preserves_real_graph_through_station_and_reopen(kind,key,legacy):
    m = projection(kind)
    assert m.array_defs[0].template_id == key
    assert m.array_defs[0].id == "ADEF-01"
    assert m.array_instances[0].id == "ARR-01"
    for e in (*m.joint_ports,*m.members):
        assert (e.provenance["array_def_id"],e.provenance["array_instance_id"]) == ("ADEF-01","ARR-01")
    if legacy:
        m=old_wire(m,kind)
    before=compute_model_hashes(m)
    with pytest.raises(ValueError, match="create a separate array with a new ID"):
        instantiate_section_array(m,m.array_defs[0],[0,4])
    assert compute_model_hashes(m) == before
    if m.foundations:
        with pytest.raises(ValueError, match="Choose keep or move"):
            move_array_station(m,"ARR-01",4.125)
    moved=move_array_station(m,"ARR-01",4.125,foundation_policy="move")
    assert moved.array_instances[0].station_xyz_m == (0.,0.,4.125)
    assert ProjectModel.from_dict(json.loads(moved.to_json())).to_json() == moved.to_json()
    assert [(p.id, p.xyz_m, p.provenance) for p in moved.joint_ports] == [
        (p.id, (*p.xyz_m[:2],4.125), p.provenance) for p in m.joint_ports]
    assert [(l.id, l.target_id,l.actions_by_case,l.eccentricity_xyz_m) for l in moved.interface_loads] == [
        (l.id,l.target_id,l.actions_by_case,l.eccentricity_xyz_m) for l in m.interface_loads]
    assert all(l.xyz_m[2] == 4.125 for l in moved.interface_loads)
    assert tuple(replace(x,zi_m=0.,zj_m=0.) for x in moved.members) == m.members
    assert tuple(replace(x,xyz_m=(*x.xyz_m[:2],0.)) for x in moved.supports) == m.supports
    assert [f.center_xz_m for f in moved.foundations] == [(f.center_xz_m[0],4.125) for f in m.foundations]
    node_replay(m,key,moved)


@pytest.mark.parametrize("alias,explicit", [("Inverted Goalpost","overhead_goalpost"),("L-Type","overhead_l_frame")])
@pytest.mark.parametrize("plane", ["XY","YZ"])
def test_new_overhead_alias_wire_retained_existing_legacy_orientation_not_rewritten(alias,explicit,plane):
    d=ArrayDef("A",alias,plane)
    model=instantiate_section_array(ProjectModel(),d,[0],connect_ties=False)
    assert model.array_defs[0].template_id==alias
    assert {s.orientation for s in model.supports}=={"overhead_hanger"}
    old=replace(model,supports=tuple(replace(s,orientation="ceiling_hanger") for s in model.supports))
    rebuilt=instantiate_section_array(old,replace(d,template_id=explicit),[0,4],connect_ties=False)
    assert all(s.orientation=="ceiling_hanger" if "_S1__" in s.id else s.orientation=="overhead_hanger"
               for s in rebuilt.supports)

    node=shutil.which("node")
    if node:
        code="""
import fs from 'node:fs'; import assert from 'node:assert/strict';
import {createEmptyWorkbench,createWorkbenchStore} from './web/workbench-store.mjs';
const {saved,d,explicit,expected}=JSON.parse(fs.readFileSync(0,'utf8'));
const fresh=createWorkbenchStore(createEmptyWorkbench());
fresh.buildSectionArray(d,[0],{connect_ties:false});
assert.ok(fresh.getModel().supports.every(s=>s.orientation==='overhead_hanger'));
const restored=createWorkbenchStore(saved);
restored.buildSectionArray({...d,template_id:explicit},[0,4],{connect_ties:false});
assert.deepEqual(restored.getModel().supports,expected);
"""
        subprocess.run([node,"--input-type=module","-e",code],cwd=ROOT,check=True,text=True,
            input=json.dumps(dict(saved=old.to_dict(),d={"id":"A","template_id":alias,"plane":plane},
                                  explicit=explicit,expected=rebuilt.to_dict()["supports"])))


def test_published_material_identity_and_native_reactions_unchanged_after_move():
    m=projection("Cantilever",published=True)
    assert m.metadata["published_section_bindings"]==bindings([SUP_RHS])
    moved=move_array_station(m,"ARR-01",4.125)
    assert ProjectModel.from_dict(json.loads(moved.to_json())).metadata['published_section_bindings']==m.metadata['published_section_bindings']
    assert compute_model_hashes(moved)["load_sha256"]!=compute_model_hashes(m)["load_sha256"]
    assert all(x.section==SUP_RHS for x in moved.members)
    r0=solve_workbench_v2(m)
    r1=solve_workbench_v2(moved)
    assert r0["max_defl_mm"]==pytest.approx(r1["max_defl_mm"],abs=1e-7)
    for k,moved_r in r1["equilibrium_by_combo"].items():
        assert r0["equilibrium_by_combo"][k]["status"]==moved_r["status"]=="PASS"
    for node,out in r1["reactions"].items():
        for name,components in out["ULS_combos"].items():
            assert components==pytest.approx(r0["reactions"][node]["ULS_combos"][name],abs=1e-7)


def test_eager_scipy_absent_on_conversion_import():
    cmd="""import sys
from core.template_converter import SupportInput, support_input_to_workbench_v2
support_input_to_workbench_v2(SupportInput('Cantilever',3,2,'UC 152x152x30','UB 203x133x25',10,0,0))
assert not any(k.split('.')[0] in ('scipy','Pynite') for k in sys.modules)
"""
    subprocess.run([sys.executable,"-c",cmd],cwd=ROOT,check=True)
