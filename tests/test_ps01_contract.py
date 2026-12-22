"""Analytical external-force equilibrium oracles (independent of topology builder)."""
from dataclasses import replace
import math,json
import numpy as np
import pytest
from core.frame_solver import SUPPORT_TYPES,SupportInput,PipeLoad,build_and_solve,build_frame_topology
from core.analysis_settings import AnalysisSettings
from core.bs_sections import BS_SECTIONS
from core.solve_api import solve_json
from dataclasses import asdict

P="UC 152x152x30"; B="UB 203x133x30"; R="EA 75x75x8"
CASE="ULS2: 1.2D + 1.2T + 1.2W"
FKEY=("Fx_kn","Fy_kn","Fz_kn"); MKEY=("Mx_knm","My_knm","Mz_knm")
def case(typ,rot,variant):
    return SupportInput(typ,2,2,P,B,0,0,0,rotate_post_90=rot,
        use_knee_brace=variant==1 and typ!="Cantilever",brace_offset_m=.25,brace_section=R,
        pipe_loads=(PipeLoad("A",.25,12,4,3,16,-2),PipeLoad("B",.8,8,-2,-1,0,-3)),
        include_self_weight=variant==1,
        analysis=AnalysisSettings(hydrotest_basis="incremental" if variant==2 else "total"))
def coords(typ,frac):
    return (2*frac-1 if typ=="T-Post" else 2*frac, 0 if typ in {"Cantilever","Inverted Goalpost"} else 2,0)
def anchor_coords(typ):
    if typ=="Inverted Goalpost": return {"N_H1":(0,2,0),"N_H2":(2,2,0)}
    if typ=="Goalpost":return {"N_B1":(0,0,0),"N_B2":(2,0,0)}
    return {"N_WALL" if typ=="Cantilever" else "N_BASE":(0,0,0)}
def weights(inp):
    typ=inp.support_type
    beam=coords(typ,.5)
    items=[(B,2,beam)]
    if typ!="Cantilever":
        items.append((P,2,(0,1,0)))
        if typ in {"Goalpost","Inverted Goalpost"}:items.append((P,2,(2,1,0)))
    if inp.use_knee_brace:
        d=inp.brace_offset_m;y=d/2 if typ=="Inverted Goalpost" else 2-d/2
        items.append((R,d*math.sqrt(2),(d/2,y,0)))
        if typ=="T-Post":items.append((R,d*math.sqrt(2),(-d/2,y,0)))
        if typ in {"Goalpost","Inverted Goalpost"}:items.append((R,d*math.sqrt(2),(2-d/2,y,0)))
    return [(r,np.array([0,-BS_SECTIONS[s].mass_kg_m*9.81*length/1000,0])) for s,length,r in items]
def oracle(inp,factors):
    actions=[]
    for p in inp.pipe_loads:
        hydro=p.fy_vertical_kn+p.fy_hydrotest_kn if inp.analysis.hydrotest_basis=="incremental" else (p.fy_hydrotest_kn or p.fy_vertical_kn)
        e=factors.get("E",0)*p.fx_seismic_kn
        v=np.array([factors.get("W",0)*p.fx_lateral_kn+e,
                    -factors.get("D",0)*p.fy_vertical_kn-factors.get("H",0)*hydro,
                    factors.get("T",0)*p.fz_friction_kn+.3*e])
        actions.append((coords(inp.support_type,p.offset_ratio),v))
    if inp.include_self_weight:
        actions.extend((r,v*(factors.get("D",0)+factors.get("H",0))) for r,v in weights(inp))
    return sum((v for r,v in actions),np.zeros(3)),sum((np.cross(r,v) for r,v in actions),np.zeros(3))
def equilibrium_rows(inp,res):
    for kind, combinations in res["combination_factors"].items():
        for c,factors in combinations.items():
            f,m=oracle(inp,factors);rf=np.zeros(3);rm=np.zeros(3)
            for n,r in anchor_coords(inp.support_type).items():
                v=res["reactions"][n][kind+"_combos"][c]
                ff=np.array([v[k] for k in FKEY])
                rf+=ff;rm+=np.array([v[k] for k in MKEY])+np.cross(r,ff)
            yield {"type":inp.support_type,"rotated":inp.rotate_post_90,"self_weight":inp.include_self_weight,
                   "hydro_basis":inp.analysis.hydrotest_basis,"combo":c,"expected_reaction_F":(-f).tolist(),
                   "actual_reaction_F":rf.tolist(),"expected_reaction_M_origin":(-m).tolist(),
                   "actual_reaction_M_origin":rm.tolist(),"force_residual_max":float(np.max(np.abs(f+rf))),
                   "moment_residual_max":float(np.max(np.abs(m+rm)))}

@pytest.mark.parametrize("typ",SUPPORT_TYPES)
@pytest.mark.parametrize("rot",[False,True])
@pytest.mark.parametrize("variant",[0,1,2])
def test_30_configurations(typ,rot,variant):
    inp=case(typ,rot,variant);res=build_and_solve(inp)
    rows=list(equilibrium_rows(inp,res));assert len(rows)==8
    for row in rows:
        assert row["force_residual_max"]<1e-7,row
        assert row["moment_residual_max"]<1e-7,row
    assert res["action_contract_version"]=="PS01-1"
    for member in res["members"].values():
        for cc in member["combo_forces"].values():
            assert len(cc["signed_station_actions"])==5
            for a in cc["signed_station_actions"]:
                l,s=a["local"],a["section"]
                assert s["M_major_knm"]==pytest.approx(l["My_knm"] if member["rotated_90"] else l["Mz_knm"])
                assert s["M_minor_knm"]==pytest.approx(-l["Mz_knm"] if member["rotated_90"] else l["My_knm"])
                assert s["Vy_kn"]==pytest.approx(-l["Fz_kn"] if member["rotated_90"] else l["Fy_kn"])
                assert s["Vz_kn"]==pytest.approx(l["Fy_kn"] if member["rotated_90"] else l["Fz_kn"])

def test_c1_L_type_hand_rotation():
    inp=SupportInput("L-Type",2,1,P,B,20,8,5,load_offset_ratio=1,include_self_weight=False)
    for rot in (False,True):
        res=build_and_solve(replace(inp,rotate_post_90=rot))
        r=res["reactions"]["N_BASE"]["SLS_combos"][res["sls_combo"]]
        np.testing.assert_allclose([r[k] for k in FKEY+MKEY],[-5,20,-8,-16,8,30],atol=1e-7)
        post=res["members"]["Post_1"]["combo_forces"][CASE]
        assert post["F_comp_kn"]==pytest.approx(24)
        assert post["T_knm"]==pytest.approx(9.6)
        assert (post["Mx_knm"],post["My_knm"])==pytest.approx((19.2,36) if rot else (36,19.2))
def test_c2_inverted_goalpost_hand_tension():
    inp=SupportInput("Inverted Goalpost",2,2,P,B,80,0,0,include_self_weight=False)
    res=build_and_solve(inp);u="ULS1: 1.4D + 1.2T"
    for node in ("N_H1","N_H2"):
        assert res["reactions"][node]["ULS_combos"][u]["Fy_kn"]==pytest.approx(56)
    for name,m in res["members"].items():
        if m["role"]=="hanger":
            assert m["combo_forces"][u]["F_tens_kn"]==pytest.approx(56)
            assert m["combo_forces"][u]["F_comp_kn"]==pytest.approx(0)
def test_c3_brace_release_and_geometry():
    base=SupportInput("L-Type",2,1,P,B,20,8,5,include_self_weight=False,use_knee_brace=True,brace_offset_m=.25)
    for sign in (-1,1):
        r=build_and_solve(replace(base,fx_lateral_kn=sign*5,fz_friction_kn=sign*8))
        for m in r["members"].values():
            if m["role"]=="brace":
                assert m["T_knm"]<1e-7
                for c in m["combo_forces"].values():
                    assert abs(c["m_start"])<1e-7 and abs(c["m_end"])<1e-7
    with pytest.raises(ValueError):build_frame_topology(replace(base,brace_offset_m=1.2))
def test_c4_seismic_and_endpoints():
    inp=SupportInput("Cantilever",2,2,"NONE",B,0,0,0,include_self_weight=False,
        pipe_loads=(PipeLoad("at-base",0,10,0,0,0,-5),PipeLoad("at-tip",1,20,0,0,0,-2)))
    r=build_and_solve(inp);e=r["reactions"]["N_WALL"]["SLS_combos"]["SLS3: 1.0D + 0.7E"]
    np.testing.assert_allclose([e[k] for k in FKEY+MKEY],[4.9,30,1.47,0,-.84,40],atol=1e-7)
    assert {r["node_coords"][n][0] for n in r["load_nodes"]}=={0,2}
def test_c5_segmentation_invariance():
    inp=SupportInput("L-Type",2,2,P,B,20,8,5,load_offset_ratio=1,include_self_weight=False)
    sub=replace(inp,pipe_loads=(PipeLoad("zero",.35,0),PipeLoad("tip",1,20,8,5)))
    a,b=build_and_solve(inp),build_and_solve(sub)
    for x in (a,b):
        spans=[m for m in x["members"].values() if m["role"]=="beam"]
        assert all(m["physical_span_m"]==2 and m["Le_x_m"]==4 for m in spans)
    np.testing.assert_allclose(list(a["reactions"]["N_BASE"]["ULS_combos"][CASE].values()),
                               list(b["reactions"]["N_BASE"]["ULS_combos"][CASE].values()),atol=1e-7)
    np.testing.assert_allclose(a["node_disp_sls"]["N_TIP"],b["node_disp_sls"]["N_TIP"],atol=1e-9)
def test_g1_validation_and_project_settings():
    inp=case("Goalpost",False,0)
    with pytest.raises(ValueError):build_frame_topology(replace(inp,pipe_loads=(PipeLoad("bad",.5,float("nan")),)))
    with pytest.raises(ValueError):build_frame_topology(replace(inp,load_offset_ratio=1.1))
    r=build_and_solve(replace(inp,analysis=AnalysisSettings(restraint_lengths_json='{"beam":[3,4,5]}',
        combinations_json='{"ULS":{"reverse":{"D":1,"W":-1}},"SLS":{"service":{"D":1}}}')))
    assert r["uls_combos"]==["reverse"]
    assert all(m["Le_x_m"]==3 for m in r["members"].values() if m["role"]=="beam")
def test_g2_serialization():
    inp=case("Inverted Goalpost",True,2)
    payload=json.dumps({"schema":"steel-sections/analysis-v1","input":asdict(inp)})
    a=json.loads(solve_json(payload));b=json.loads(solve_json(payload))
    assert a["input_sha256"]==b["input_sha256"] and a["solver"]["version"]=="3.3.0"
    assert a["result"]==b["result"]
    # Same input after JS serialization of integral floats.
    def integral(x):
        if type(x) is float and x.is_integer():return int(x)
        if isinstance(x,dict):return {k:integral(v) for k,v in x.items()}
        if isinstance(x,list):return [integral(v) for v in x]
        return x
    c=json.loads(solve_json(json.dumps(integral(json.loads(payload)))))
    assert c["input_sha256"]==a["input_sha256"]

def test_unqualified_gradient_no_credit():
    from core.bs5950_check import evaluate_member_combos_bs5950
    r=build_and_solve(case("Goalpost",False,1))
    for m in r["members"].values():
        if m["role"]=="beam":
            v=evaluate_member_combos_bs5950(BS_SECTIONS[m["section"]],m)
            assert v["m_LT / v"].startswith("1.00 /")
            assert any("physical-span moment gradient not qualified" in step for step in v["calc_steps"])
