"""Independent analytical controls of actual PyNite quadrilateral shell."""
import copy
import math
import pytest
from core.trench_shell import solve_trench_shell,rc_flexure_capacity

G=dict(length_m=2.,clear_width_m=1.2,wall_height_m=2.,left_thickness_m=.25,right_thickness_m=.25,base_thickness_m=.3,
       concrete_E_mpa=30000.,EI_factor=1.,left_top_kpa=0.,left_bottom_kpa=30.,right_top_kpa=0.,right_bottom_kpa=20.,
       load_level="STRENGTH",case_name="explicit synthetic",source="independent analytical pressure control")
S=dict(nu=0.,E_factor=1.,base_down_kpa=0.,support_mode="FIXED_JUNCTION_LINES",
       mesh_longitudinal=4,mesh_transverse=4,mesh_height=4,source="explicit idealized shell support")
RC=dict(fc_mpa=30.,fy_mpa=500.,Es_mpa=200000.,epsilon_cu=.003,alpha=.85,beta=.85,phi=.9,
        cover_mm=40.,bar_dia_mm=16.,spacing_mm=150.,reference="synthetic stress block, not adopted code")

def check_balance(r):
    e=r["equilibrium"];assert e["status"]=="PASS"
    assert e["force_norm_kn"]<1e-6 and e["moment_norm_knm"]<1e-6
    assert r["status"]=="REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL"
    assert r["load_basis"]["factors"]=={G["case_name"]:1.}

def hand_tip(pb,pt,E,t,H,e):
    # Independent virtual-work integral for Timoshenko cantilever strip:
    # integrate q(y)*(y^2*(3L-y)/(6EI)+y/(kGA)) on offset-loaded interval.
    L=H+e;A=pb-(pt-pb)*e/H;B=(pt-pb)/H
    EI=E*t**3/12;K=(5/6)*(E/2)*t
    def primitive(y):
        return (A*(L*y**3-y**4/4)+B*(3*L*y**4/4-y**5/5))/(6*EI)+(A*y**2/2+B*y**3/3)/K
    return primitive(L)-primitive(e)

def test_fixed_shell_signed_moments_shear_and_mesh_refinement():
    ref=hand_tip(30,0,30e6,.25,2,.15);errors=[]
    for n in (4,8,12):
        r=solve_trench_shell(G,{**S,"mesh_height":n});check_balance(r)
        actual=r["response"]["left"]["tip_center_inward_m"]
        errors.append(abs(actual-ref)/ref)
        # Shared nodes, not an isolated collection of independent plates.
        base={x for e in r["elements"] if e["region"]=="base" for x in e["nodes"]}
        for side,pb,sign in (("left",30,1),("right",20,-1)):
            wall={x for e in r["elements"] if e["region"]==side for x in e["nodes"]}
            assert len(base&wall)==5
            s=min((s for s in r["section_samples"] if s["region"]==side),key=lambda s:s["xyz_m"][1])
            y=s["xyz_m"][1]
            shear=pb*2/2;moment=pb*2**2/6+shear*(.15-y)
            assert s["moments_knm_per_m"][1]==pytest.approx(sign*moment,abs=1e-6)
            assert s["shear_kn_per_m"][1]==pytest.approx(-sign*shear,abs=1e-6)
        assert r["response"]["right"]["tip_center_inward_m"]==pytest.approx(actual*2/3,rel=1e-8)
    assert errors[2]<errors[1]<errors[0] and errors[2]<.005

def test_fixed_base_slab_shell_exact_independent_fixed_strip():
    # Uniform cylindrical bending, nu=0, wall junctions fixed, actual slab span 1.45m.
    g={**G,"left_bottom_kpa":0,"right_bottom_kpa":0}
    q=60.;L=1.45;E=30e6;t=.3
    ref=q*L**4/(384*E*t**3/12)+q*L**2/(8*(5/6)*(E/2)*t)
    for n in (4,8,12):
        r=solve_trench_shell(g,{**S,"base_down_kpa":q,"mesh_transverse":n,"mesh_height":2});check_balance(r)
        mid=min((x for x in r["nodes"] if abs(x["xyz_m"][1])<1e-12),key=lambda x:abs(x["xyz_m"][0])+abs(x["xyz_m"][2]-1))
        assert -mid["displacement_m"][1]==pytest.approx(ref,rel=1e-7)
        assert r["supports"]["contact_status"]=="NOT_EVALUATED_FIXED_JUNCTION"

def soil(**overrides):
    return {**S,"nu":.2,"base_down_kpa":60.,"support_mode":"WINKLER_COMPRESSION_ONLY","soil_k_kn_m3":20000.,"horizontal_restraint":"THREE_DOF_REFERENCE_ANCHORS",**overrides}

def test_uniform_winkler_full_contact_exact_q_over_k():
    r=solve_trench_shell({**G,"left_bottom_kpa":0,"right_bottom_kpa":0},soil());check_balance(r)
    assert r["supports"]["lifted_nodes"]==0 and r["supports"]["contact_nodes"]==35
    assert r["supports"]["base_area_m2"]==pytest.approx(3.4)
    for c in r["soil_contact"]:
        assert c["settlement_m"]==pytest.approx(60/20000,rel=1e-8)
        assert c["pressure_kpa"]==pytest.approx(60,rel=1e-8)
    assert sum(c["reaction_kn"] for c in r["soil_contact"])==pytest.approx(204,rel=1e-8)

def test_symmetric_bar_capacity_and_asymmetric_contact_mesh_with_signed_resultant():
    cap=rc_flexure_capacity(.25,RC)
    A=1000/150*math.pi*16**2/4;d=250-40-1.5*16;a=A*500/(.85*30*1000)
    assert cap["M_screen_knm_per_m"]==pytest.approx(.9*A*500*(d-a/2)/1e6,rel=1e-12)
    assert cap["tension_strain"]>cap["yield_strain"]
    g={**G,"right_bottom_kpa":0}
    tips=[];max_pressures=[];urs=[]
    for n in (4,6,8,12):
        r=solve_trench_shell(g,soil(base_down_kpa=35.,mesh_height=n,mesh_transverse=n,rc_design=RC));check_balance(r)
        contacts=r["soil_contact"];nodes={n["id"]:n for n in r["nodes"]}
        assert 0<r["supports"]["lifted_nodes"]<len(contacts)
        assert all(c["reaction_kn"]>=-1e-7 for c in contacts)
        assert all(abs(c["spring_residual_kn"])<1e-6 for c in contacts)
        assert sum(c["reaction_kn"] for c in contacts)==pytest.approx(119.,abs=1e-6)
        # Left resultant 60 kN at y=.15+2/3. In-plane base anchor reactions
        # have y=0; vertical soil resultant must counter 49 kNm about Z.
        moment=sum(nodes[c["node"]]["xyz_m"][0]*c["reaction_kn"] for c in contacts)
        assert moment==pytest.approx(49.,abs=1e-6)
        assert r["load_basis"]["applied_force_kn"]==pytest.approx([60.,-119.,0],abs=1e-7)
        tips.append(r["response"]["left"]["tip_center_inward_m"])
        max_pressures.append(r["supports"]["max_pressure_kpa"])
        rr=r["response"]["regions"]["left"];urs.append(rr["max_individual_flexure_ur"])
        assert rr["rc_status"]=="REVIEW_FLEXURE_ONLY"
        m=rr["governing_moment_sample"]["moments_knm_per_m"]
        assert rr["max_individual_flexure_ur"]==pytest.approx(max(abs(m[0]),abs(m[1]))/cap["M_screen_knm_per_m"])
    assert abs(tips[-1]/tips[-2]-1)<.05
    assert abs(max_pressures[-1]/max_pressures[-2]-1)<.05
    assert abs(urs[-1]/urs[-2]-1)<.05

def test_explicit_sources_and_rc_scope_holds():
    with pytest.raises(ValueError,match="source|reference"):solve_trench_shell(G,{**S,"source":""})
    with pytest.raises(ValueError,match="Winkler"):solve_trench_shell(G,soil(soil_k_kn_m3=None))
    with pytest.raises(ValueError,match="downward pressure"):solve_trench_shell(G,soil(base_down_kpa=0.))
    with pytest.raises(ValueError,match="in-plane"):solve_trench_shell(G,soil(horizontal_restraint=""))
    with pytest.raises(ValueError,match="quads"):solve_trench_shell(G,{**S,"mesh_height":16,"mesh_transverse":16,"mesh_longitudinal":16})
    with pytest.raises(ValueError,match="fit"):rc_flexure_capacity(.14,RC)
    # Strength-level only: service-level data cannot become a resistance UR.
    r=solve_trench_shell({**G,"load_level":"SERVICE"},{**S,"rc_design":RC});check_balance(r)
    assert all(v["rc_status"]=="NOT_EVALUATED" and v["max_individual_flexure_ur"] is None for v in r["response"]["regions"].values())
    assert any("twist" in h and "NOT_EVALUATED" in h for h in r["holds"])
    # Explicit weak reinforcement gives a failing diagnostic, not pass.
    rr=solve_trench_shell(G,{**S,"rc_design":{**RC,"bar_dia_mm":8,"spacing_mm":300}})
    assert rr["response"]["regions"]["left"]["rc_status"]=="FAIL_FLEXURE_SCREEN"
def test_aci_318m_19_explicit_tension_controlled_section():
    # Owner-held metric source pp 391-393, 398-399 (PDF 393-395,400-401).
    # Independently compute block and force couple; no pad/beam minimum steel
    # prescription is imported into the shell section.
    aci={"design_basis":"ACI_318M_19_TC_SECTION","material_basis":"NORMAL_WEIGHT_GRADE420_DEFORMED",
         "fc_mpa":35.,"fy_mpa":420.,"Es_mpa":200000.,"cover_mm":40.,"bar_dia_mm":16.,"spacing_mm":150.,
         "reference":"Synthetic, documented Grade 420 normal-weight section"}
    A=math.pi*16**2/4*1000/150;d=186.;T=A*420
    for fc,beta in ((17.,.85),(28.,.85),(35.,.80),(55.,.65)):
        r=rc_flexure_capacity(.25,{**aci,"fc_mpa":fc});a=T/(.85*fc*1000)
        assert r["stress_block"]["beta"]==pytest.approx(beta)
        assert r["tension_controlled_limit"]==pytest.approx(.0051)
        assert r["M_screen_knm_per_m"]==pytest.approx(.9*T*(d-a/2)/1e6,rel=1e-12)
        assert r["status"]=="ACI_318M_19_TC_SECTION_REVIEW" and r["source_sha256"].startswith("306b8faf")
    # Choose spacing to put Grade420 net tensile strain inside the transition
    # region even though it exceeds the optional rounded 0.005 threshold.
    c=d*.003/(.003+.00505);As=.85*35*1000*.80*c/420
    spacing=math.pi*16**2/4*1000/As
    hold=rc_flexure_capacity(.25,{**aci,"spacing_mm":spacing})
    assert hold["status"]=="NOT_EVALUATED_NOT_TENSION_CONTROLLED" and hold["M_screen_knm_per_m"] is None
    with pytest.raises(ValueError,match="override"):rc_flexure_capacity(.25,{**aci,"phi":1.})
    with pytest.raises(ValueError,match="Grade 420"):rc_flexure_capacity(.25,{**aci,"fy_mpa":500.})
    g={**G,"right_bottom_kpa":0};r=solve_trench_shell(g,soil(base_down_kpa=35.,mesh_height=6,mesh_transverse=6,rc_design=aci));check_balance(r)
    a=T/(.85*35*1000);M=.9*T*(d-a/2)/1e6
    q=r["response"]["regions"]["left"];assert q["rc_capacity"]["M_screen_knm_per_m"]==pytest.approx(M)
    assert q["max_individual_flexure_ur"]==pytest.approx(max(abs(x) for x in q["governing_moment_sample"]["moments_knm_per_m"][:2])/M)
    assert q["rc_status"]=="REVIEW_FLEXURE_ONLY"
