import copy, json, math
import pytest
from core.foundation_resistance import contact_checks,anchor_screen,assess_trench_foundation,trench_basis_snapshot,SCHEMA
from test_r15d_coupled_sleeper import portal,review,run
from core.workbench_schema import ProjectModel

def contact(N=100.,p=70.,d=.003):
    return {"pressure_kpa":[p,p/2],"ground_reaction_kn":[N*.6,N*.4],"settlement_m":[d,-.001]}

def declaration(level="SLS"):
    mode="ALLOWABLE_SERVICE" if level=="SLS" else "FACTORED_STRENGTH"
    return {"level":level,"source":"Synthetic independent source; not project properties","vertical_basis_confirmed":True,
        "bearing":{"capacity_kpa":50.,"pressure_basis":"NET_ADDITIONAL","removed_overburden_kpa":10.,"resistance_level":mode,"source":"Synthetic geotechnical allowable/factored limit"},
        "settlement":{"limit_mm":2.,"source":"Synthetic settlement criterion"} if level=="SLS" else None,
        "sliding":{"source":"Synthetic friction and factor","mu":.4,"factor":1.5 if level=="SLS" else .7,"resistance_level":mode,
                   "ground_plane_path_confirmed":True,"action_basis":"EXTERNAL_GROUND_PLANE_ONLY_NO_FRAME_REALLOCATION","Fx_kn":18.,"Fz_kn":24.,"My_knm":0.,"action_reference":"Synthetic distinct concurrent 18/24 kN horizontal plane action"}}

def test_independent_scalar_ground_controls_no_factor_mixing():
    d=declaration();r=contact_checks(fine=contact(),coarse=contact(N=90,p=65,d=.004),declaration=d,level="SLS")
    assert r["bearing"]["demand"]==60 and r["bearing"]["ur"]==pytest.approx(1.2)
    assert r["settlement"]["demand"]==4 and r["settlement"]["ur"]==2
    assert r["sliding"]["demand"]==30 and r["sliding"]["resistance"]==pytest.approx(.4*90/1.5) and r["sliding"]["ur"]==pytest.approx(1.25)
    assert r["status"]=="FAIL_BOUNDED_SCREEN"
    d["sliding"]["My_knm"]=.01
    assert contact_checks(fine=contact(),coarse=contact(),declaration=d,level="SLS")["sliding"]["status"]=="NOT_EVALUATED"
    d["sliding"]["My_knm"]=0;d["sliding"]["resistance_level"]="FACTORED_STRENGTH"
    assert contact_checks(fine=contact(),coarse=contact(),declaration=d,level="SLS")["sliding"]["status"]=="NOT_EVALUATED"
    d=declaration("ULS");r=contact_checks(fine=contact(),coarse=contact(),declaration=d,level="ULS")
    assert r["sliding"]["resistance"]==pytest.approx(.7*.4*100)
    d["sliding"]["action_basis"]="FRAME_REACTIONS"
    assert contact_checks(fine=contact(),coarse=contact(),declaration=d,level="ULS")["sliding"]["status"]=="NOT_EVALUATED"
    d["vertical_basis_confirmed"]=False
    assert contact_checks(fine=contact(),coarse=contact(),declaration=d,level="ULS")["bearing"]["status"]=="NOT_EVALUATED"

def test_anchor_source_and_mesh_and_aci_existing_product_scope():
    a={"seat_id":"S","tension_only_path_confirmed":True,"method":"DECLARED_GROUP_DESIGN_RESISTANCE","source":"Synthetic factored group design resistance","design_tension_kn":8.}
    r=anchor_screen(seat_id="S",coarse_kn=-10,fine_kn=-9,mesh_status="REVIEW_DIRECTION_ONLY",level="ULS",declaration=a)
    assert r["ur"]==1.25 and r["demand"]==10 and r["status"]=="FAIL_SCREEN"
    assert anchor_screen(seat_id="S",coarse_kn=-10,fine_kn=9,mesh_status="MESH_SENSITIVE",level="ULS",declaration=a)["status"]=="NOT_EVALUATED"
    assert anchor_screen(seat_id="S",coarse_kn=-10,fine_kn=-9,mesh_status="REVIEW_DIRECTION_ONLY",level="SLS",declaration=a)["status"]=="NOT_EVALUATED"
    # Frozen independently calculable clipped one-edge breakout geometry:
    # near=60mm requires min spacing 120mm, side=(400-120)/2=140mm.
    s=ProjectModel.from_dict(portal()).sleepers[0]
    a.update(method="ACI_ESR2691_TWO_ANCHOR_DIAGNOSTIC",spacing_mm=120.,fc_mpa=30.,concrete_phi=.65,confirm_equal_centered_transverse_pair=True)
    o=anchor_screen(seat_id="S",coarse_kn=-10,fine_kn=-9,mesh_status="REVIEW_DIRECTION_ONLY",level="ULS",declaration=a,sleeper=s,station_ratio=.02)
    assert o["limit_states"]["steel_tension"]["available_kn"]==pytest.approx(43.5)
    expected=.65*(90+60)*(180+120)/(9*60**2)*(.7+.3*60/90)*7.1*math.sqrt(30)*60**1.5/1000
    assert o["limit_states"]["concrete_breakout"]["resistance"]==pytest.approx(expected)
    assert o["limit_states"]["pullout"]["status"]=="NOT_APPLICABLE_SOURCE_PRODUCT"
    assert o["engineering_qualified"] is False
    a["spacing_mm"]=100.
    bad=anchor_screen(seat_id="S",coarse_kn=-10,fine_kn=-9,mesh_status="REVIEW_DIRECTION_ONLY",level="ULS",declaration=a,sleeper=s,station_ratio=.02)
    assert bad["status"]=="NOT_EVALUATED" and "coupled edge-spacing" in bad["reason"]

def actual():
    raw=portal(); l=copy.deepcopy(raw["interface_loads"][0])
    l.update(id="UP",target_id="D",xyz_m=[2.,2.,0.],actions_by_case={"D":{"FY":7.}})
    raw["interface_loads"]=list(raw["interface_loads"])+[l];return review(raw,64)

def test_actual_coupled_tension_and_contact_resistance_current_basis():
    raw=actual();before=run(raw);study=before["coupled_sleeper_studies"]["SL"]
    assert study["status"]=="REVIEW_ONLY"
    d=declaration("ULS")
    d["anchors"]={"SC":{"seat_id":"SC","tension_only_path_confirmed":True,"method":"DECLARED_GROUP_DESIGN_RESISTANCE","source":"Synthetic 0.2 kN factored independent group limit for falsifier","design_tension_kn":.2}}
    raw["metadata"]["foundation_resistance_reviews"]={"SL":{"schema":SCHEMA,"study_basis_sha256":study["resistance_study_basis_sha256"],"confirmed":True,"cases":{"S":declaration(),"U":d}}}
    current=run(raw);o=current["coupled_sleeper_studies"]["SL"];assert o["resistance_study_basis_sha256"]==study["resistance_study_basis_sha256"]
    assert current["reactions"]==before["reactions"]
    for k in ("S","U"):assert o["cases"][k]["fine"]==study["cases"][k]["fine"]
    a=o["foundation_resistance"]["cases"]["U"]["anchors"]["SC"];assert a["status"]=="FAIL_SCREEN"
    c=o["cases"]["U"];idx=c["seat_ids"].index("SC")
    assert a["demand"]==pytest.approx(max(0.,-c["fine"]["seat_force_down_kn"][idx],-c["coarse"]["seat_force_down_kn"][idx]))
    assert a["ur"]==pytest.approx(a["demand"]/.2)
    assert current["analysis_status"]!="PASS"
    raw["interface_loads"][1]["actions_by_case"]["D"]["FY"]=6.
    again=run(raw)["coupled_sleeper_studies"]["SL"]["foundation_resistance"]
    assert again["status"]=="NOT_EVALUATED" and not again["cases"]

def test_trench_actual_native_source_screen():
    from test_r15d_trench_shell import G,soil
    from core.trench_shell import solve_trench_shell
    g={**G,"right_bottom_kpa":0,"load_level":"SERVICE"};result=solve_trench_shell(g,soil(base_down_kpa=35.,mesh_height=6,mesh_transverse=6))
    d=declaration();d["case_name"]=g["case_name"];d["sliding"]["action_basis"]="SHELL_REFERENCE_ANCHOR_REPLACEMENT_REVIEW";d["confirmed"]=True;d["basis_snapshot"]=trench_basis_snapshot(result["inputs"]["geometry"],result["inputs"]["shell"])
    r=assess_trench_foundation(result,d)
    assert r["sliding"]["action_basis"]=="ACTUAL_SHELL_APPLIED_RESULTANT_ABOUT_BASE_CENTROID"
    assert r["sliding"]["demand"]==pytest.approx(60.)
    assert r["sliding"]["normal_kn"]==pytest.approx(119.)
    assert r["sliding"]["resistance"]==pytest.approx(.4*119/1.5)
    assert r["sliding"]["ur"]==pytest.approx(60/(.4*119/1.5))
    assert r["status"]=="FAIL_BOUNDED_SCREEN"
    integrated=solve_trench_shell(g,soil(base_down_kpa=35.,mesh_height=6,mesh_transverse=6,foundation_resistance=d))
    assert integrated["foundation_resistance"]==r and integrated["soil_contact"]==result["soil_contact"]
    edited=copy.deepcopy(result);edited["inputs"]["shell"]["base_down_kpa"]+=1
    assert assess_trench_foundation(edited,d)["status"]=="NOT_EVALUATED"
    d["case_name"]="other"
    assert assess_trench_foundation(result,d)["status"]=="NOT_EVALUATED"

def test_numeric_canonical_study_basis_survives_browser_round_trip():
    from pathlib import Path
    m=json.loads((Path(__file__).parents[1]/"data/examples/R16_coupled_resistance.json").read_text())
    def normalize(v):
        if type(v) is float and v.is_integer():return int(v)
        if isinstance(v,list):return [normalize(x) for x in v]
        if isinstance(v,dict):return {k:normalize(x) for k,x in v.items()}
        return v
    a=run(m)["coupled_sleeper_studies"]["SL"];b=run(normalize(m))["coupled_sleeper_studies"]["SL"]
    assert a["resistance_study_basis_sha256"]==b["resistance_study_basis_sha256"]
    assert b["foundation_resistance"]["status"]=="FAIL_BOUNDED_SCREEN"
def test_trench_ground_screen_independent_mesh_witness():
    from test_r15d_trench_shell import G,soil
    from core.trench_shell import solve_trench_shell
    g={**G,"right_bottom_kpa":0,"load_level":"SERVICE"}
    pressures=[];urs=[]
    for n in (4,6,8,12):
        sh=soil(base_down_kpa=35.,mesh_height=n,mesh_transverse=n)
        d=declaration();d.update(confirmed=True,case_name=g["case_name"],basis_snapshot=trench_basis_snapshot(g,sh))
        d["sliding"]["action_basis"]="SHELL_REFERENCE_ANCHOR_REPLACEMENT_REVIEW"
        r=solve_trench_shell(g,{**sh,"foundation_resistance":d})
        checks=r["foundation_resistance"];assert checks["engineering_qualified"] is False
        assert checks["sliding"]["normal_kn"]==pytest.approx(119.,abs=1e-7)
        assert checks["sliding"]["demand"]==pytest.approx(60.,abs=1e-7)
        assert checks["sliding"]["ur"]==pytest.approx(60/(.4*119/1.5),rel=1e-8)
        pressures.append(checks["fine_peak_gross_kpa"]);urs.append(checks["bearing"]["ur"])
    assert abs(pressures[-1]/pressures[-2]-1)<.05
    assert abs(urs[-1]/urs[-2]-1)<.05
def aci_actual():
    raw=actual();raw["project_id"]="R16-ACI-ESR2691-COUPLED-SEAT-SYNTHETIC"
    raw["sleepers"][0]["p2_xyz_m"]=[2.06,0,0];raw["code_basis"]="AISC360_ASCE7_ACI318";raw["grade"]="PROJECT_UNVERIFIED"
    raw["design_opts"]["us_code_basis"]={"aci":"318-19","aisc":"360-22","asce":"7-22","method":"LRFD","jurisdiction":"Synthetic source witness; no actual adoption claim","combination_reference":"Explicit nonseismic synthetic loads"}
    review(raw,64);s=run(raw)["coupled_sleeper_studies"]["SL"];assert s["status"]=="REVIEW_ONLY"
    d=declaration("ULS");d["manual_nonseismic_roles"]={"D":"NONSEISMIC"};d["manual_nonseismic_reference"]="Synthetic known gravity and uplift action vector, nonseismic."
    d["anchors"]={"SC":{"seat_id":"SC","tension_only_path_confirmed":True,"method":"ACI_ESR2691_TWO_ANCHOR_DIAGNOSTIC","source":"Synthetic actual two FH II 12 S M8 anchors at exact seat, concentric transverse pair cracked normal-weight concrete, no supplementary reinforcement; source diagnostic only","spacing_mm":120.,"fc_mpa":30.,"concrete_phi":.65,"confirm_equal_centered_transverse_pair":True}}
    raw["metadata"]["foundation_resistance_reviews"]={"SL":{"schema":SCHEMA,"study_basis_sha256":s["resistance_study_basis_sha256"],"confirmed":True,"case_groups":{"S":"SLS","U":"ULS"},"cases":{"U":d}}}
    return raw

def test_actual_aci_source_group_nonseismic_and_factor_guard():
    raw=aci_actual();study=run(raw)["coupled_sleeper_studies"]["SL"];r=study["foundation_resistance"]["cases"]["U"]["anchors"]["SC"]
    assert r["status"]=="REVIEW_INCOMPLETE" and r["engineering_qualified"] is False
    assert r["geometry"]["edge_mm"]==pytest.approx(60) and r["geometry"]["side_edge_mm"]==pytest.approx(140)
    assert r["limit_states"]["steel_tension"]["available_kn"]==pytest.approx(43.5)
    assert r["action_provenance"]["origin"]=="PROJECT_DECLARED_NONSEISMIC_ACTIONS"
    assert r["limit_states"]["pullout"]["status"]=="NOT_APPLICABLE_SOURCE_PRODUCT"
    changed=copy.deepcopy(raw);changed["metadata"]["foundation_resistance_reviews"]["SL"]["cases"]["U"]["manual_nonseismic_roles"]["D"]="SEISMIC"
    held=run(changed)["coupled_sleeper_studies"]["SL"]["foundation_resistance"]["cases"]["U"]["anchors"]["SC"]
    assert held["status"]=="NOT_EVALUATED" and "seismic" in held["reason"]
    changed=copy.deepcopy(raw);changed["metadata"]["foundation_resistance_reviews"]["SL"]["cases"]["U"]["anchors"]["SC"]["concrete_phi"]=.9
    held=run(changed)["coupled_sleeper_studies"]["SL"]["foundation_resistance"]["cases"]["U"]["anchors"]["SC"]
    assert held["status"]=="NOT_EVALUATED" and "override" in held["reason"]

def test_existing_pad_simultaneous_biaxial_contact_and_vector_sliding():
    # Independent analytic clipped affine oracle q=24 max(0,1+x+z)
    # over [-1,1]^2. In physical applied global signs (Mx+29, Mz-29),
    # contact solver receives positive pressure first moments.
    from core.contact_polygon import solve_contact
    from core.footing_actions import pressure_integrals
    assert 25-3*29/4==3.25  # positive one-axis minimum: misleading
    assert 25-2*3*29/4==-18.5  # simultaneous full-contact invalid
    for sx,sz in ((1,1),(-1,1),(1,-1)):
        c=solve_contact(100,29*sz,29*sx,2,2)
        assert c.status=="EQUILIBRIUM"
        assert c.q_min==pytest.approx(0) and c.q_max==pytest.approx(72,abs=1e-6)
        assert c.area_pct==pytest.approx(87.5,abs=1e-6)
        assert c.pressure_coefficients==pytest.approx((24,24*sx,24*sz),abs=1e-6)
        assert pressure_integrals(c,2,2,-1,1,-1,1)==pytest.approx((100,29*sx,29*sz),abs=1e-6)
    c=solve_contact(100,10,10,2,2)
    assert (c.q_min,c.q_max,c.area_pct)==pytest.approx((10,40,100))
    d=declaration();d["sliding"].update(mu=.6,factor=1.5,Fx_kn=30.,Fz_kn=30.)
    z=contact_checks(fine=contact(),coarse=contact(),declaration=d,level="SLS")["sliding"]
    assert z["resistance"]==pytest.approx(40.)
    assert z["ur"]==pytest.approx(math.sqrt(2*30**2)/40) and z["status"]=="FAIL_SCREEN"
