"""R17 exact failed/held native witness and bounded one-way wall shear controls."""
import copy
import math
import pytest
from core.trench_rc_combined import prepare_section,assess_gauss_sample,summarize_region
from core.trench_rc_shear import BASIS,wall_vc_capacity
from core.trench_rc_review_witness import DECL,native_patch,review_witness_benchmark
from core.trench_shell import solve_trench_shell

SHEAR={"design_basis":BASIS,"strip_direction":"y","transverse_reinforcement":"NO_DEDICATED_AV_DECLARED",
       "seismic_scope":"NONSEISMIC_DECLARED","axial_tension_basis":"VOLUME_CHANGE_TENSION_INCLUDED_OR_NOT_APPLICABLE",
       "reference":"Synthetic solid one-way vertical walls, no volume change or dedicated shear steel"}
G=dict(length_m=2.,clear_width_m=1.2,wall_height_m=2.,left_thickness_m=.25,right_thickness_m=.25,base_thickness_m=.3,
       concrete_E_mpa=30000.,EI_factor=1.,left_top_kpa=0.,left_bottom_kpa=30.,right_top_kpa=0.,right_bottom_kpa=0.,
       load_level="STRENGTH",case_name="explicit synthetic",source="hand control")
S=dict(nu=.2,E_factor=1.,base_down_kpa=35.,support_mode="WINKLER_COMPRESSION_ONLY",soil_k_kn_m3=20000.,
       horizontal_restraint="THREE_DOF_REFERENCE_ANCHORS",mesh_longitudinal=4,mesh_transverse=6,mesh_height=6,
       source="explicit compression-only source")

def test_native_witness_mixed_exact_nonnumeric_failure_and_held_only():
    r=review_witness_benchmark();rows=r["response"]["regions"]
    c=rows["mixed"]["combined_rc"]
    assert c["status"]=="FAIL_DIRECTIONAL_P_M_SCREEN"
    assert c["max_individual_PM_ratio"]==pytest.approx(.8)
    assert c["governing_numeric_sample"]["sample_id"]["quad"]=="NUMERIC_REVIEW"
    fail=c["failure_witness"];held=c["held_witness"]
    assert fail["sample_id"]["quad"]=="NONNUMERIC_FAILURE"
    assert fail["max_individual_PM_ratio"] is None
    f=fail["directions"]["x"]
    assert f["Pu_compression_positive_kn_per_m"]==pytest.approx(-1099.3366376247334,rel=1e-12)
    assert f["M_native_knm_per_m"]==pytest.approx(0,abs=1e-12)
    assert f["interval_knm_per_m"]==pytest.approx([6.445496314143647,6.775582209223638],rel=1e-11)
    assert f["individual_PM_ratio"] is None and f["status"]=="FAIL_DIRECTIONAL_P_M"
    assert held["sample_id"]["quad"]=="HELD_TENSION_BOUNDARY"
    assert held["max_individual_PM_ratio"] is None
    assert all(v["status"].startswith("NOT_EVALUATED") for v in held["directions"].values())
    only=rows["all_nonnumeric_failure"]["combined_rc"]
    assert only["status"]=="FAIL_DIRECTIONAL_P_M_SCREEN" and only["max_individual_PM_ratio"] is None
    assert only["failure_witness"]==fail
    h=rows["held_only"]["combined_rc"]
    assert h["status"]=="NOT_EVALUATED_PARTIAL_DIRECTIONAL_SCOPE" and h["max_individual_PM_ratio"] is None
    assert h["held_witness"]==held
    for s in r["section_samples"]:
        a=s["combined_rc"]["concurrent_native"]
        assert a["membrane_tension_positive_kn_per_m"]==s["membrane_kn_per_m"]
        assert a["moments_knm_per_m"]==s["moments_knm_per_m"]
        assert a["shear_kn_per_m"]==s["shear_kn_per_m"]

def test_failed_sample_with_held_axis_retains_both_witnesses_not_hidden_by_per_sample_priority():
    sec=prepare_section(.3,DECL)
    T={a:.9*420*sum(x["As_mm2_per_m"] for x in sec["layers"][a].values())/1000 for a in ("x","y")}
    patch=native_patch("MIXED_FAILED_HELD_AXIS",.999*T["x"],T["y"],0.,0.)
    patch["combined_rc"]=assess_gauss_sample(sec,patch,"STRENGTH")
    c=summarize_region(sec,[patch])
    assert c["failed_samples"]==1 and c["held_samples"]==0
    assert c["direction_counts"]=={"reviewed":0,"held":1,"failed":1}
    assert c["failure_witness"]==c["held_witness"]==patch["combined_rc"]
    assert c["max_individual_PM_ratio"] is None

@pytest.mark.parametrize("name,fc,t,d,As,Pu,ref_screen,ref_code",[
    ("thin wall, size factor capped",35,250,180,1340.4128655,0,102.93595238234386,102.93595238234386),
    ("thick wall size effect",35,500,420,1800,0,172.5879686780827,172.5879686780827),
    ("positive axial cap plus Vc cap, credit not used",55,500,420,1800,10000,216.35046840607464,981.1630598427562),
    ("tension reduces concrete shear",35,250,180,1340.4128655,-500,57.93595238234385,57.93595238234385),
    ("large tension floors Vc",35,250,180,1340.4128655,-5000,0.,0.),
    ("asymmetric other face",35,250,190,1000/150*math.pi*12**2/4,0,88.09041579044694,88.09041579044694)])
def test_independent_six_numeric_concrete_shear_controls(name,fc,t,d,As,Pu,ref_screen,ref_code):
    r=wall_vc_capacity(fc,t,d,As,Pu)
    # Independent arithmetic from source relation (metric): unit width,
    # no dedicated shear steel. Positive axial credit additionally withheld.
    s=min(1,math.sqrt(2/(1+.004*d)));rho=As/(1000*d)
    base=.66*s*rho**(1/3)*math.sqrt(fc);ax=min(1000*Pu/(6*1000*t),.05*fc)
    cap=.42*math.sqrt(fc)
    v=.75*d*max(0,min(cap,base+ax))
    screen=.75*d*max(0,min(cap,base+min(0,ax)))
    assert r["phiVc_code_reference_kn_per_m"]==pytest.approx(v,rel=1e-12)
    assert r["phiVn_screen_kn_per_m"]==pytest.approx(screen,rel=1e-12)
    assert r["phiVn_screen_kn_per_m"]==pytest.approx(ref_screen,rel=1e-10)
    assert r["phiVc_code_reference_kn_per_m"]==pytest.approx(ref_code,rel=1e-10)
    assert r["lambda_size"]==pytest.approx(s)
    assert r["Vs_screen_kn_per_m"]==0
    assert r["phi_diagonal_dimension_screen_kn_per_m"]==pytest.approx(screen+.75*.66*math.sqrt(fc)*d)
    if Pu>0: assert r["axial_term_screen_mpa"]==0 and r["axial_term_code_capped_mpa"]==.05*fc

def declared():
    return {**copy.deepcopy(DECL),"wall_shear":copy.deepcopy(SHEAR)}

def sample(n=0,m=10,q=30,region="left"):
    return {"quad":"QCONTROL","region":region,"xi":-.577,"eta":.577,"xyz_m":[0,1,2],
            "membrane_kn_per_m":[0,n,3.5],"moments_knm_per_m":[0,m,2.3],"shear_kn_per_m":[5,q]}

def test_actual_face_selection_and_held_cross_direction():
    sec=prepare_section(.25,declared())
    pos=assess_gauss_sample(sec,sample(m=10,q=-30),"STRENGTH")["wall_shear"]
    neg=assess_gauss_sample(sec,sample(m=-10,q=30),"STRENGTH")["wall_shear"]
    assert pos["status"]==neg["status"]=="REVIEW_WALL_ONE_WAY_VC_ONLY"
    assert pos["Q_native_signed_kn_per_m"]==-30 and neg["Q_native_signed_kn_per_m"]==30
    assert pos["tension_face"]=="positive" and neg["tension_face"]=="negative"
    assert pos["capacity"]["effective_depth_mm"]==180 and neg["capacity"]["effective_depth_mm"]==190
    assert pos["capacity"]["As_tension_mm2_per_m"]>neg["capacity"]["As_tension_mm2_per_m"]
    assert pos["individual_shear_ratio"]<neg["individual_shear_ratio"]
    assert pos["Q_orthogonal_signed_kn_per_m"]==5
    assert pos["interaction_status"].startswith("NOT_EVALUATED")
    assert pos["concurrent_native"]["moments_knm_per_m"][2]==2.3

@pytest.mark.parametrize("case,expected",[
 ("service","NOT_EVALUATED_NOT_STRENGTH_LEVEL"),
 ("base","NOT_EVALUATED_BASE_SLAB_SCOPE"),
 ("zero_moment","NOT_EVALUATED_AMBIGUOUS_TENSION_FACE"),
 ("failed_pm","NOT_EVALUATED_P_M_DIRECTION_NOT_REVIEWED"),
 ("held_pm","NOT_EVALUATED_P_M_DIRECTION_NOT_REVIEWED")])
def test_explicit_counterexamples_no_invented_shear_ratio(case,expected):
    sec=prepare_section(.25,declared())
    x=sample(region="base" if case=="base" else "left",m=0 if case=="zero_moment" else 1e5 if case=="failed_pm" else 10,n=-1e5 if case=="held_pm" else 0)
    r=assess_gauss_sample(sec,x,"SERVICE" if case=="service" else "STRENGTH")["wall_shear"]
    assert r["status"]==expected and r["individual_shear_ratio"] is None and r["capacity"] is None
    assert r["concurrent_native"]["shear_kn_per_m"]==x["shear_kn_per_m"]

def test_scope_refusals_and_bounded_shear_failure():
    for key,value,match in [("seismic_scope","UNKNOWN","nonseismic"),("transverse_reinforcement","UNKNOWN","dedicated"),("axial_tension_basis","","volume-change"),("strip_direction","xy","one explicit"),("reference","","source")]:
        d=declared();d["wall_shear"][key]=value
        with pytest.raises(ValueError,match=match):prepare_section(.25,d)
    sec=prepare_section(.25,declared())
    fail=assess_gauss_sample(sec,sample(q=200),"STRENGTH")["wall_shear"]
    assert fail["status"]=="FAIL_WALL_ONE_WAY_VC_SCREEN" and fail["individual_shear_ratio"]>1
    dim=assess_gauss_sample(sec,sample(q=1000),"STRENGTH")["wall_shear"]
    assert dim["status"]=="FAIL_WALL_SHEAR_DIMENSION_GUARD"
    # Deep selected face outside the source's longitudinal tension layer scope.
    d=declared();d["reinforcement"]["y"]["positive"]["centroid_depth_mm"]=90
    r=assess_gauss_sample(prepare_section(.25,d),sample(),"STRENGTH")["wall_shear"]
    assert r["status"]=="NOT_EVALUATED_LONGITUDINAL_STEEL_DEPTH" and r["individual_shear_ratio"] is None

def test_actual_shell_shear_review_preserves_p_m_and_exact_raw_native_vector():
    old=solve_trench_shell(G,{**S,"rc_combined":DECL})
    r=solve_trench_shell(G,{**S,"rc_combined":declared()})
    assert r["equilibrium"]==old["equilibrium"] and r["supports"]==old["supports"] and r["nodes"]==old["nodes"] and r["elements"]==old["elements"]
    assert len(r["section_samples"])==len(old["section_samples"])==352
    for a,b in zip(old["section_samples"],r["section_samples"]):
        assert {k:v for k,v in a.items() if k!="combined_rc"}=={k:v for k,v in b.items() if k!="combined_rc"}
        p,q=a["combined_rc"],b["combined_rc"];assert p["directions"]==q["directions"] and p["status"]==q["status"]
        s=q["wall_shear"];assert s["concurrent_native"]==q["concurrent_native"] and s["Q_native_signed_kn_per_m"]==b["shear_kn_per_m"][1]
    for z,ratio in [("left",.3232867127763466),("right",.010465064349861743)]:
        v=r["response"]["regions"][z]["combined_rc"]["wall_shear"]
        assert v["status"]=="REVIEW_WALL_ONE_WAY_VC_ONLY" and v["reviewed_samples"]==112
        assert v["max_numeric_ratio"]==pytest.approx(ratio,rel=1e-8)
    base=r["response"]["regions"]["base"]["combined_rc"]["wall_shear"]
    assert base["status"]=="NOT_EVALUATED_PARTIAL_WALL_SHEAR_SCOPE" and base["held_samples"]==128 and base["max_numeric_ratio"] is None
    assert r["status"]=="REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL"

def test_fixed_wall_native_shear_matches_independent_hand_force_and_capacity():
    g={**G,"right_bottom_kpa":20}
    s={**S,"nu":0,"base_down_kpa":0,"support_mode":"FIXED_JUNCTION_LINES","mesh_height":8,"rc_combined":declared()}
    r=solve_trench_shell(g,s)
    for zone,pb,sgn,d,As in (("left",30,-1,180,math.pi*16**2/4*1000/150),("right",20,1,190,math.pi*12**2/4*1000/150)):
        q=min([x for x in r["section_samples"] if x["region"]==zone],key=lambda x:x["xyz_m"][1])
        expected_V=sgn*pb*2/2
        assert q["shear_kn_per_m"][1]==pytest.approx(expected_V,abs=1e-6)
        s=q["combined_rc"]["wall_shear"]
        expected_phiVc=.75*.66*(As/(1000*d))**(1/3)*math.sqrt(35)*d
        assert s["capacity"]["phiVn_screen_kn_per_m"]==pytest.approx(expected_phiVc,rel=1e-8)
        assert s["individual_shear_ratio"]==pytest.approx(abs(expected_V)/expected_phiVc,rel=1e-8)
