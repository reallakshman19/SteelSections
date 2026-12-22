"""Independent hand-control and PR12 parity for the bounded H5 load-only path."""
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest

from core.bs_sections import BS_SECTIONS
from core.workbench_schema import InterfaceLoad, JointPort, PhysicalMember, ProjectModel, SupportAssembly
from core.workbench_solver import solve_workbench_v2

ROOT = Path(__file__).resolve().parents[1]
FORCE = {"FX":2.,"FY":-5.,"FZ":1.,"MX":.3,"MY":-.4,"MZ":.6}
COMBOS = {"ULS":{"check":{"D":1.}},"SLS":{"service":{"D":1.}}}
EA = "EA 100x100x10"
UC = "UC 152x152x37"
NODE = """
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {applyPhysicalStub,previewPhysicalStub,removePhysicalStub} from './web/workbench-physical-stub.mjs';
import {attachMember} from './web/workbench-attachment.mjs';
const {model,opts}=JSON.parse(fs.readFileSync(0,'utf8'));
const initial=JSON.stringify(model);
const out=applyPhysicalStub(model,opts);
assert.equal(JSON.stringify(model),initial);
assert.deepEqual(removePhysicalStub(out.model,opts.loadId),model);
assert.equal(out.model.members.length,model.members.length);
assert.equal(out.model.joint_ports.length,model.joint_ports.length);
assert.throws(()=>applyPhysicalStub(out.model,opts),/already exists/);
for(const bad of [{majorAxis:opts.axis},{selfWeightMode:undefined},{stationMm:-1},{tipPointMm:[300,2000,0]},
  {faceMode:'explicit',facePointMm:[500,1000,0]}])assert.throws(()=>previewPhysicalStub(model,{...opts,...bad}));
assert.throws(()=>applyPhysicalStub({...model,metadata:{...model.metadata,analysis_method:'p_delta'}},opts),/first-order/);
assert.throws(()=>previewPhysicalStub({...model,custom_sections:[{name:opts.section}]},opts),/custom stub section/);
assert.throws(()=>previewPhysicalStub({...model,custom_sections:[{name:model.members[0].section}]},opts),/host section|custom stub section/);
if(opts.faceMode==='top_flange_center'){
 const rolled=structuredClone(model);rolled.members[0].rotation_deg=90;
 assert.throws(()=>previewPhysicalStub(rolled,opts),/unrotated/);
}
const centre=attachMember(model,{hostId:opts.hostId,location:'station',stationMm:opts.stationMm,heightMm:opts.heightMm,
  direction:opts.axis,section:opts.section,rotationDeg:0});
console.log(JSON.stringify({out,centre}));
"""


def project():
    a,b=(0.,1.,0.),(1.,1.,0.)
    return ProjectModel(joint_ports=(JointPort("I",a),JointPort("J",b)),
       members=(PhysicalMember("M","I","J",*a,*b,UC,"beam"),),
       supports=(SupportAssembly(id="ROOT",port_id="I",xyz_m=a,restraint_6dof=(True,)*6),),
       load_combinations=COMBOS,metadata={"include_self_weight":False})


def execute(m, section, height, **opts):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    options=dict(hostId="M",stationMm=300,axis="+Y",majorAxis="+X",heightMm=height,
        section=section,sections=[vars(BS_SECTIONS[k]) for k in {section,UC}],loadId="H5",
        actionsByCase={"D":FORCE},faceMode="top_flange_center",selfWeightMode="excluded") | opts
    js=subprocess.run(["node","--input-type=module","-e",NODE],text=True,capture_output=True,check=True,cwd=ROOT,
        input=json.dumps(dict(model=m.to_dict(),opts=options)))
    x=json.loads(js.stdout)
    return ProjectModel.from_dict(x["out"]["model"]),x


def reaction(result):
    v=result["reactions"]["I"]["ULS_combos"]["check"]
    return np.array([v[k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")])


@pytest.mark.parametrize("section,height,props",[
    (EA,75,(1.920e-3,2.8e-6,7.3e-7,3.96e-5,1.83e-5)),
    (UC,100,(4.710e-3,2.210e-5,7.060e-6,2.730e-4,9.150e-5)),
])
def test_actual_flange_signed_force_moment_and_independent_local_response(section,height,props):
    m=project()
    L=height/1000
    # Source steel table UC152x152x37 depth is 161.8 mm. The tip load
    # lies 20 mm off the stub centre in the global +Z end-face direction.
    target,x=execute(m,section,height,tipPointMm=[300,1080.9+height,20])
    lim=x["out"]["receipt"]
    np.testing.assert_allclose(lim["base_xyz_m"],[.3,1.0809,0],atol=1e-12)
    np.testing.assert_allclose(lim["tip_xyz_m"],[.3,1.0809+L,0],atol=1e-12)
    result=solve_workbench_v2(target)
    assert result["frame_analysis_status"]=="REVIEW" and result["analysis_status"]=="NOT_EVALUATED"
    assert result["equilibrium_by_combo"]["check"]["status"]=="PASS"
    r=result["physical_stubs"]["H5"]
    assert r["connection_status"]==r["coupled_stability_status"]=="NOT_EVALUATED"
    assert not result["p_delta_active"] and list(result["fe_compiled_edges"])==["M"]
    got=r["by_case"]["D"]
    # Signed independent scalar moments: Mx=Mx+ry*Fz-rz*Fy,
    # My=My+rz*Fx after local station transfer, Mz=Mz-ry*Fx.
    host_m=[.4+.0809+L,-.36,.6-2*(.0809+L)]
    np.testing.assert_allclose(got["host_moment_global_knm"],host_m,atol=1e-11)
    np.testing.assert_allclose(got["base_moment_global_knm"],[.4+L,-.36,.6-2*L],atol=1e-11)
    # Transfer from host station x=.3 to support again: My subtract .3 Fz,
    # Mz add .3 Fy (fixed support takes equal-and-opposite resultant).
    np.testing.assert_allclose(reaction(result),[-2,5,-1,-host_m[0],.66,1.5-host_m[2]],atol=1e-8)
    A,Imaj,Imin,Zmaj,Zmin=props
    E=205e6
    # Positive bending about local major +X moves the axial +Y tip toward +Z;
    # minor moment is global -Z by the specified right-handed orientation.
    flex=[(2*L**3/3-.6*L**2/2)/(E*Imin), -5*L/(E*A),
          (L**3/3+.4*L**2/2)/(E*Imaj)]
    sigma=[-5/A/1000,(.4+L)/Zmaj/1000,(.6-2*L)/Zmin/1000]
    np.testing.assert_allclose(got["relative_tip_axial_bending_mm"],np.array(flex)*1000,atol=1e-11)
    np.testing.assert_allclose(got["nominal_stress_components_mpa"],sigma,atol=1e-10)
    assert got["torsional_demand_knm"]==pytest.approx(-.36)
    for k in got:
        np.testing.assert_allclose(lim["by_case"]["D"][k],got[k],atol=1e-10)
    replay=ProjectModel.from_dict(json.loads(target.to_json()))
    assert solve_workbench_v2(replay)["physical_stubs"]["H5"]==r


def test_zero_base_offset_pr12_centreline_and_reversed_signed_controls():
    m=project()
    target,x=execute(m,EA,75,faceMode="explicit",facePointMm=[300,1000,0])
    centre=ProjectModel.from_dict(x["centre"]["model"])
    p=next(p for p in centre.joint_ports if p.id==x["centre"]["tipPortId"])
    direct=replace(centre,interface_loads=(InterfaceLoad("DIRECT","DIRECT","port",p.id,p.xyz_m,
                   actions_by_case={"D":FORCE},action_reference="target"),))
    h5,pr12=solve_workbench_v2(target),solve_workbench_v2(direct)
    np.testing.assert_allclose(reaction(h5),reaction(pr12),atol=1e-8)
    node_h,node_d=h5["node_displacements_all"]["service"]["J"],pr12["node_displacements_all"]["service"]["J"]
    assert node_h==pytest.approx(node_d,abs=1e-8)
    negative,_=execute(m,UC,100,axis="-Y",faceMode="explicit",facePointMm=[300,919.1,0])
    reversed_model,_=execute(m,UC,100,axis="-Y",faceMode="explicit",facePointMm=[300,919.1,0],
                            actionsByCase={"D":{k:-v for k,v in FORCE.items()}})
    a,b=(solve_workbench_v2(v) for v in (negative,reversed_model))
    np.testing.assert_allclose(reaction(a),-reaction(b),atol=1e-8)
    ca,cb=(v["physical_stubs"]["H5"]["by_case"]["D"] for v in (a,b))
    for k in ("force_global_kn","host_moment_global_knm","base_moment_global_knm","relative_tip_axial_bending_mm"):
        np.testing.assert_allclose(ca[k],-np.array(cb[k]),atol=1e-10)


def test_no_stale_or_second_order_local_receipt():
    m=project()
    target,_=execute(m,UC,100)
    with pytest.raises(ValueError,match="linear analysis only"):
        solve_workbench_v2(target,analysis_method="p_delta")
    edited=replace(target,interface_loads=(replace(target.interface_loads[0],
        actions_by_case={"D":{"FY":17.}}),))
    with pytest.raises(ValueError,match="canonical target or raw signed actions changed"):
        solve_workbench_v2(edited)
    moved=replace(target,members=(replace(target.members[0],rotation_deg=10),))
    with pytest.raises(ValueError,match="host member/section/orientation changed"):
        solve_workbench_v2(moved)
    orphan=replace(target,interface_loads=())
    r=solve_workbench_v2(orphan)
    assert r["physical_stubs"]["H5"]["status"]=="NOT_EVALUATED"
    np.testing.assert_allclose(reaction(r),reaction(solve_workbench_v2(m)),atol=1e-10)
    without_metadata=replace(target,metadata=m.metadata)
    with pytest.raises(ValueError,match="missing its source binding"):
        solve_workbench_v2(without_metadata)


def test_physical_stub_refuses_embedded_section_shadowing_even_if_name_is_unchanged():
    from core.workbench_physical_stub import check_physical_stubs
    model,_=execute(project(),EA,75)
    for name in (UC,EA):
        with pytest.raises(ValueError,match="custom section shadows"):
            check_physical_stubs(replace(model,custom_sections=({"name":name},)),"linear")
