from dataclasses import replace
import json, math, subprocess
from pathlib import Path
import pytest
from core.workbench_arrays import instantiate_section_array, apply_instance_override, move_array_station, detach_array_instance
from core.workbench_schema import ProjectModel, ArrayDef, InterfaceLoad, FoundationSpec, validate_solve_ready, compute_model_hashes
from core.workbench_solver import solve_workbench_v2

ROOT=Path(__file__).resolve().parents[1]


def fixture(plane="XY",with_footing=True):
    d=ArrayDef("ARR","Goalpost",plane,{"height_m":3.,"width_m":2.4})
    if plane == "XZ":
        historic = json.loads((ROOT/"tests"/"fixtures"/"legacy_xz_arrays.json").read_text())
        m=ProjectModel.from_dict(historic["fixtures"]["str06_station_move"])
    else:
        m=instantiate_section_array(ProjectModel(project_id="STR06-MOVE"),d,[0.,4.,8.])
    inst=m.array_instances[1]; p=next(p for p in m.joint_ports if p.provenance.get("array_instance_id")==inst.id and not any(s.port_id==p.id for s in m.supports))
    col=next(x for x in m.members if x.provenance.get("array_instance_id")==inst.id and x.role=="column")
    m=apply_instance_override(m,inst.id,col.id,section="UC 203x203x46")
    m=replace(m,joint_ports=tuple(replace(x,spec="Retain station port spec") if x.id==p.id else x for x in m.joint_ports))
    tie=next(x for x in m.members if x.role=="tie" and p.id in (x.ni_port,x.nj_port))
    a=(tie.xi_m,tie.yi_m,tie.zi_m); b=(tie.xj_m,tie.yj_m,tie.zj_m)
    ratio=.25
    loads=(InterfaceLoad("PORTLOAD","signed actions","port",p.id,p.xyz_m,action_reference="interface",eccentricity_xyz_m=(.01,.02,.03),actions_by_case={"D":{"FY":-8.,"FX":3.,"MZ":1.}}),
           InterfaceLoad("TIELOAD","ratio load","member",tie.id,tuple(x+(y-x)*ratio for x,y in zip(a,b)),station_ratio=ratio,action_reference="target",actions_by_case={"D":{"FY":-3.,"FX":-.5}}))
    m=replace(m,interface_loads=loads,metadata={"include_self_weight":False})
    sup=next(s for s in m.supports if s.id.startswith(inst.id+"__"))
    if with_footing:
        f=FoundationSpec("F_MOVE","isolated",(sup.id,),center_xz_m=(sup.xyz_m[0],sup.xyz_m[2]),B_m=3.,L_m=3.,column_offsets_xz_m=((0.,0.),))
        m=replace(m,foundations=(f,),supports=tuple(replace(x,foundation_id=f.id) if x.id==sup.id else x for x in m.supports))
    return m,inst.id


def compare(a,b):
    if isinstance(a,dict):
        assert set(a)==set(b),(set(a)-set(b),set(b)-set(a))
        for k in a:
            if k!="revision":compare(a[k],b[k])
    elif isinstance(a,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):compare(x,y)
    elif isinstance(a,(float,int)) and not isinstance(a,bool):
        assert math.isclose(a,b,abs_tol=1e-8,rel_tol=1e-10),(a,b)
    else:assert a==b,(a,b)


def browser_store(m,i,target,policy):
    code="""import fs from 'node:fs'; import assert from 'node:assert/strict';
    import {createWorkbenchStore} from './web/workbench-store.mjs';
    const {model,id,target,policy}=JSON.parse(fs.readFileSync(0,'utf8'));
    const store=createWorkbenchStore(model);const before=JSON.stringify(store.getModel());
    store.moveArrayStation(id,target,{foundationPolicy:policy});
    const moved=structuredClone(store.getModel());const after=JSON.stringify(moved);
    assert(store.canUndo());store.undo();assert.equal(JSON.stringify(store.getModel()),before);
    store.redo();assert.equal(JSON.stringify(store.getModel()),after);
    let rejected=false;try {store.moveArrayStation(id,8,{foundationPolicy:policy});}catch(e){rejected=true}
    assert(rejected);assert.equal(JSON.stringify(store.getModel()),after);
    console.log(JSON.stringify(moved));"""
    proc=subprocess.run(["node","--input-type=module","-e",code],cwd=ROOT,input=json.dumps(dict(model=json.loads(m.to_json()),id=i,target=target,policy=policy)),encoding="utf-8",capture_output=True,check=True)
    return json.loads(proc.stdout)


@pytest.mark.parametrize("plane,policy",[("XY","keep"),("YZ","move"),("XZ","move"),("XY","move"),("YZ","keep")])
def test_explicit_move_parity_and_dependencies(plane,policy):
    m,i=fixture(plane)
    moved=move_array_station(m,i,4.5,foundation_policy=policy)
    js=browser_store(m,i,4.5,policy); compare(json.loads(moved.to_json()),js)
    validate_solve_ready(moved)
    assert [p.id for p in moved.joint_ports]==[p.id for p in m.joint_ports]
    assert [x.id for x in moved.members]==[x.id for x in m.members]
    assert [x.id for x in moved.supports]==[x.id for x in m.supports]
    assert moved.array_instances[1].override_ownership==m.array_instances[1].override_ownership
    for a,b in zip(m.interface_loads,moved.interface_loads):
        assert a.id==b.id and a.target_id==b.target_id and a.station_ratio==b.station_ratio
        assert a.actions_by_case==b.actions_by_case and a.eccentricity_xyz_m==b.eccentricity_xyz_m
        assert a.xyz_m!=b.xyz_m
    assert moved.foundations[0].support_ids==m.foundations[0].support_ids
    assert compute_model_hashes(m)["geometry_sha256"]!=compute_model_hashes(moved)["geometry_sha256"]
    reopened=ProjectModel.from_dict(js)
    assert compute_model_hashes(moved)["canonical_sha256"]==compute_model_hashes(reopened)["canonical_sha256"]


@pytest.mark.parametrize("plane",["XY","YZ","XZ"])
def test_move_without_footing_actual_solve(plane):
    m,i=fixture(plane,False)
    new=move_array_station(m,i,4.5);r=solve_workbench_v2(new,analysis_method="linear")
    assert all(e["status"]=="PASS" for e in r["equilibrium_by_combo"].values())
    assert len(r["reactions"])==len(new.supports)


def test_atomic_rejections_and_rebuild():
    m,i=fixture("XY")
    h=compute_model_hashes(m)["canonical_sha256"]
    for station,policy in [(8.,"move"),(9.,"move"),(4.5,None),(5.5,"keep")]:
        with pytest.raises(ValueError):move_array_station(m,i,station,foundation_policy=policy)
        assert compute_model_hashes(m)["canonical_sha256"]==h
    with pytest.raises(ValueError):move_array_station(detach_array_instance(m,i),i,4.5,foundation_policy="move")
    moved=move_array_station(m,i,4.5,foundation_policy="move")
    rebuilt=instantiate_section_array(moved,moved.array_defs[0],[0.,4.5,8.])
    assert [p.id for p in rebuilt.joint_ports]==[p.id for p in moved.joint_ports]
    assert [p.spec for p in rebuilt.joint_ports]==[p.spec for p in moved.joint_ports]
    assert rebuilt.interface_loads==moved.interface_loads
    validate_solve_ready(rebuilt)

