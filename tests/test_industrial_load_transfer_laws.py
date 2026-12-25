"""Explicit load-law falsifiers; source transport does not establish kinematics."""
import copy,json
from pathlib import Path
import numpy as np
import pytest
from core.workbench_corot_joints_3d import PIN_METHOD,solve_corotational_joints_3d
from industrial_source_preflight import ROOT,SOURCES,projection
from test_corotational_joints_3d import opt,plain
from test_workbench_shear_3d import setup

F="fixed_global_wrench"
R="rotating_material_arm"

def independent_fixed_target_model(model,ids=None):
    # Independent Cartesian cross product on each original load case;
    # no call to production transport or nonlinear solver helpers.
    m=copy.deepcopy(model)
    for ld in m["interface_loads"]:
        if ld["action_reference"]!="interface" or not any(ld["eccentricity_xyz_m"]):continue
        if ids is not None and ld["id"] not in ids:continue
        x,y,z=ld["eccentricity_xyz_m"]
        for a in ld["actions_by_case"].values():
            fx,fy,fz=[a.get(k,0.) for k in ("FX","FY","FZ")]
            a["MX"]=a.get("MX",0.)+y*fz-z*fy
            a["MY"]=a.get("MY",0.)+z*fx-x*fz
            a["MZ"]=a.get("MZ",0.)+x*fy-y*fx
        ld["action_reference"]="target"
        ld["eccentricity_xyz_m"]=[0.,0.,0.]
        # The physical source location is not a target location; assign
        # the actual target coordinate for the derived load model only.
        ports={p["id"]:np.asarray(p["xyz_m"]) for p in m["joint_ports"]}
        if ld["target_type"]=="port":ld["xyz_m"]=ports[ld["target_id"]].tolist()
        else:
            mem=next(x for x in m["members"] if x["id"]==ld["target_id"])
            t=ld["station_ratio"]
            ld["xyz_m"]=((1-t)*ports[mem["ni_port"]]+t*ports[mem["nj_port"]]).tolist()
    return m

@pytest.mark.parametrize("fn",SOURCES)
def test_original_source_fixed_law_matches_independent_target_preflight(fn):
    model,_=projection(json.loads((ROOT/"data/examples"/fn).read_bytes()))
    before=copy.deepcopy(model);derived=independent_fixed_target_model(model)
    for group in model["load_combinations"].values():
        for combo in group:
            for n in (1,2,4):
                o={"method":PIN_METHOD,"combination":combo,"subdivisions":n}
                legacy=solve_corotational_joints_3d(model,o,preflight_only=True)
                fixed=solve_corotational_joints_3d(model,{**o,"interface_offset_law":F},preflight_only=True)
                oracle=solve_corotational_joints_3d(derived,o,preflight_only=True)
                assert fixed["initial_screen"]["elastic_load_factor"]==pytest.approx(oracle["initial_screen"]["elastic_load_factor"],rel=1e-8)
                assert fixed["initial_screen"]["elastic_load_factor"]==pytest.approx(legacy["axial_only_diagnostic"]["elastic_load_factor"],rel=1e-8)
                assert fixed["input_sha256"]==legacy["input_sha256"]
                assert fixed["analysis_input_sha256"]!=legacy["analysis_input_sha256"]
                assert all(x["law"]==F and x["selection"]=="explicit_reviewer_choice" for x in fixed["interface_offset_load_laws"])
                assert all(x["selection"]=="legacy_hypothesis_not_source_verified" for x in legacy["interface_offset_load_laws"])
    assert model==before

def small_fixture():
    m=plain(setup((2.,0.,0.),load=(.01,-.04,.02,0.,0.,0.)))
    ld=m["interface_loads"][0]
    ld.update(action_reference="interface",eccentricity_xyz_m=[.0,.18,.05])
    ld["xyz_m"]=[2.,0.,0.]
    return m

def test_actual_finite_solution_fixed_wrench_equivalent_and_nonmutating():
    m=small_fixture();before=copy.deepcopy(m);o={**opt(2),"method":PIN_METHOD}
    fixed=solve_corotational_joints_3d(m,{**o,"interface_offset_law":F})
    oracle=solve_corotational_joints_3d(independent_fixed_target_model(m),o)
    rotating=solve_corotational_joints_3d(m,{**o,"interface_offset_law":R})
    for key in ("node_displacements_m_rad","support_reactions_kn_knm"):
        for item in fixed[key]:
            assert fixed[key][item]==pytest.approx(oracle[key][item],abs=1e-8)
    assert fixed["equilibrium"]["status"]==oracle["equilibrium"]["status"]==rotating["equilibrium"]["status"]=="PASS"
    assert fixed["convergence"]["eccentric_interface_witness"][0]["current_arm_xyz_m"] is None
    assert fixed["node_displacements_m_rad"]["B"]!=rotating["node_displacements_m_rad"]["B"]
    assert m==before

def test_mixed_per_interface_laws_and_reject_unknown():
    m=small_fixture();ld=copy.deepcopy(m["interface_loads"][0]);ld["id"]="SECOND"
    m["interface_loads"].append(ld);first=m["interface_loads"][0]["id"];o={**opt(2),"method":PIN_METHOD}
    r=solve_corotational_joints_3d(m,{**o,"interface_offset_law":R,"interface_offset_laws":{first:F}},preflight_only=True)
    assert {x["load_id"]:x["law"] for x in r["interface_offset_load_laws"]}=={first:F,"SECOND":R}
    with pytest.raises(ValueError,match="unknown or non-offset"):solve_corotational_joints_3d(m,{**o,"interface_offset_laws":{"bogus":F}},preflight_only=True)
    with pytest.raises(ValueError,match="Unknown interface"):solve_corotational_joints_3d(m,{**o,"interface_offset_law":"guessed"},preflight_only=True)

def test_external_gate_rejects_masked_sign_flip_and_missing_end():
    from industrial_load_transfer_reference import signed_local_gate,external_closure_gate
    from spatial_eb_external import discrepancy
    ref={"A":[400.,0,0],"B":[-.2,0,0]}
    candidate={"A":[400.,0,0],"B":[.2,0,0],"EXTRA":[0.,0,0]}
    assert discrepancy(candidate,ref,slice(0,3))[1]<.005
    gate=signed_local_gate(candidate,ref,slice(0,3),.005,1e-7)
    assert gate["status"]=="HOLD" and gate["extra_keys"]==["EXTRA"] and gate["failure_count"]==1
    assert signed_local_gate({"A":ref["A"]},ref,slice(0,3),.005,1e-7)["missing_keys"]==["B"]
    assert signed_local_gate(ref,ref,slice(0,3),.005,1e-7)["status"]=="MATCH"
    r={"external_independent_deformed_statics":[0.]*6,"external_independent_deformed_statics_tolerance":[1e-7]*6}
    assert external_closure_gate(r)
    r["external_independent_deformed_statics"][5]=1e-6
    assert not external_closure_gate(r)
