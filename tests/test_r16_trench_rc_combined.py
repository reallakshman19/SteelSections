"""Independent source-bound ACI TC P-M hand, fiber, signed-shell and falsifier controls."""
import copy
import math
import numpy as np
import pytest
from Pynite import FEModel3D
from core.trench_rc_combined import (BASIS,SOURCE_SHA256,prepare_section,section_response,
    assess_direction,assess_gauss_sample)
from core.trench_shell import solve_trench_shell

DECL={"design_basis":BASIS,"material_basis":"NORMAL_WEIGHT_GRADE420_DEFORMED","fc_mpa":35,
      "fy_mpa":420,"Es_mpa":200000,"reference":"Synthetic explicit Grade 420, measured layer centroids",
      "reinforcement":{"x":{"positive":{"dia_mm":20,"spacing_mm":200,"centroid_depth_mm":45},
                             "negative":{"dia_mm":16,"spacing_mm":150,"centroid_depth_mm":40}},
                       "y":{"positive":{"dia_mm":16,"spacing_mm":150,"centroid_depth_mm":70},
                             "negative":{"dia_mm":12,"spacing_mm":150,"centroid_depth_mm":60}}}}
G=dict(length_m=2.,clear_width_m=1.2,wall_height_m=2.,left_thickness_m=.25,right_thickness_m=.25,
       base_thickness_m=.3,concrete_E_mpa=30000.,EI_factor=1.,left_top_kpa=0.,left_bottom_kpa=30.,
       right_top_kpa=0.,right_bottom_kpa=0.,load_level="STRENGTH",case_name="explicit synthetic",source="hand control")
S=dict(nu=.2,E_factor=1.,base_down_kpa=35.,support_mode="WINKLER_COMPRESSION_ONLY",soil_k_kn_m3=20000.,
       horizontal_restraint="THREE_DOF_REFERENCE_ANCHORS",mesh_longitudinal=4,mesh_transverse=6,mesh_height=6,
       source="explicit compression-only source")
PURE=dict(design_basis="ACI_318M_19_TC_SECTION",material_basis="NORMAL_WEIGHT_GRADE420_DEFORMED",
          fc_mpa=35,fy_mpa=420,Es_mpa=200000,epsilon_cu=None,alpha=None,beta=None,phi=None,
          cover_mm=40,bar_dia_mm=16,spacing_mm=150,reference="separate synthetic pure flexure layout")

def hand(c,half_block=False):
    # Independent hand example, 300mm x 1000mm, compression on negative
    # face. At c=75, compression layer at y=40 has sigma=280 MPa,
    # positive-face y=255 yields in tension. At c=50, stress=120 MPa,
    # block crosses center of compression bar (exact semicircle subtraction).
    As_neg=1000/150*math.pi*16**2/4
    As_pos=1000/200*math.pi*20**2/4
    a=.8*c;C=29.75*1000*a
    if half_block:
        rem=29.75*As_neg/2
        yrem=40-4*8/(3*math.pi)
        fs_neg=120
    else:
        rem=29.75*As_neg;yrem=40;fs_neg=280
    Cs=As_neg*fs_neg;T=As_pos*420
    P=(C-rem+Cs-T)/1000
    M=(C*(150-a/2)-rem*(150-yrem)+Cs*(150-40)-T*(150-255))/1e6
    return P,M

@pytest.mark.parametrize("c,half",[(75,False),(50,True)])
def test_independent_hand_force_moment_and_inverse_both_face_interval(c,half):
    sec=prepare_section(.3,DECL);P,M=hand(c,half)
    r=section_response(sec,"x","negative",c)
    assert r["P_nom_kn_per_m"]==pytest.approx(P,rel=1e-12)
    assert r["M_nom_knm_per_m"]==pytest.approx(M,rel=1e-12)
    actual=assess_direction(sec,"x",.9*P,.8*.9*M)
    assert actual["status"]=="REVIEW_DIRECTIONAL_P_M_ONLY"
    assert actual["individual_PM_ratio"]==pytest.approx(.8,rel=1e-10)
    assert actual["branches"]["negative"]["c_mm"]==pytest.approx(c,abs=1e-10)
    assert actual["interval_knm_per_m"][1]==pytest.approx(.9*M)
    assert abs(actual["interval_knm_per_m"][0])!=pytest.approx(actual["interval_knm_per_m"][1])
    reverse=assess_direction(sec,"x",.9*P,actual["interval_knm_per_m"][0]*1.1)
    assert reverse["status"]=="FAIL_DIRECTIONAL_P_M"
    assert reverse["individual_PM_ratio"]==pytest.approx(1.1)

@pytest.mark.parametrize("axis,face,c",[("x","positive",45),("x","negative",50),("y","positive",65),("y","negative",80)])
def test_independent_fine_fiber_quadrature(axis,face,c):
    # Numerical integration of actual concrete slice widths and full steel
    # resultant, independent of analytic displaced-circle segment integration.
    sec=prepare_section(.3,DECL);t=300.;a=.8*c;n=150000
    y=(np.arange(n)+.5)*a/n;dy=a/n;width=np.full(n,1000.)
    steelP=steelM=0.
    for l in sec["layers"][axis].values():
        z=l["local_z_mm"];center=t/2-z if face=="positive" else t/2+z
        r=l["dia_mm"]/2
        width-=2*np.sqrt(np.maximum(0.,r*r-(y-center)**2))*(1000/l["spacing_mm"])
        As=math.pi*r*r*1000/l["spacing_mm"]
        stress=max(-420,min(420,200000*.003*(1-center/c)))
        steelP+=As*stress;steelM+=As*stress*(t/2-center)
    concrete=width*29.75*dy
    P=(concrete.sum()+steelP)/1000
    M=(np.dot(concrete,t/2-y)+steelM)/1e6*(1 if face=="negative" else -1)
    r=section_response(sec,axis,face,c)
    assert r["P_nom_kn_per_m"]==pytest.approx(P,abs=1e-4)
    assert r["M_nom_knm_per_m"]==pytest.approx(M,abs=1e-5)

@pytest.mark.parametrize("axis,sign",[("x",1),("x",-1),("y",1),("y",-1)])
def test_native_quad_sign_from_prescribed_extension_and_curvature(axis,sign):
    fe=FEModel3D();fe.add_material("M",30e6,15e6,0,0)
    for i,(x,y) in enumerate(((0.,0.),(1.,0.),(1.,1.),(0.,1.))):fe.add_node(str(i),x,y,0)
    fe.add_quad("Q","0","1","2","3",.2,"M")
    k=.001*sign
    # u(x,z)=u0+theta_y*z; v(y,z)=v0-theta_x*z.
    # Positive curvature below causes tension on +local z face.
    for n in fe.nodes.values():
        x,y=n.X,n.Y;ux=k*x if axis=="x" else 0;uy=k*y if axis=="y" else 0
        w=-k*x*x/2 if axis=="x" else -k*y*y/2
        rx=-k*y if axis=="y" else 0;ry=k*x if axis=="x" else 0
        for key,val in zip(("DX","DY","DZ","RX","RY","RZ"),(ux,uy,w,rx,ry,0)):getattr(n,key)["C"]=val
    q=fe.quads["Q"];q._local_coords()
    expected=[0.,0.,0.];expected[0 if axis=="x" else 1]=sign*20
    assert q.moment(combo_name="C").flatten()==pytest.approx(expected,abs=1e-8)
    expected[0 if axis=="x" else 1]=sign*6000
    assert q.membrane(combo_name="C").flatten()*.2==pytest.approx(expected,abs=1e-8)

def test_axial_intervals_and_explicit_holds():
    sec=prepare_section(.3,DECL);assert sec["source"]["source_sha256"]==SOURCE_SHA256
    tension=.9*420*sum(l["As_mm2_per_m"] for l in sec["layers"]["x"].values())/1000
    assert assess_direction(sec,"x",-1.1*tension,0)["status"]=="FAIL_AXIAL_TENSION_LIMIT"
    assert assess_direction(sec,"x",-tension,0)["status"]=="NOT_EVALUATED_INCOMPLETE_TC_MOMENT_INTERVAL"
    assert assess_direction(sec,"x",1e5,200)["status"]=="NOT_EVALUATED_INCOMPLETE_TC_MOMENT_INTERVAL"
    # At near-pure tensile yielding, asymmetric reinforcement can shift the
    # moment interval entirely to one sign. No ordinary M/capacity ratio.
    v=assess_direction(sec,"x",-.999*tension,0)
    assert v["status"]=="FAIL_DIRECTIONAL_P_M"
    assert v["individual_PM_ratio"] is None
    assert not v["interval_knm_per_m"][0]<=0<=v["interval_knm_per_m"][1]
    with pytest.raises(ValueError,match="factor overrides"):prepare_section(.3,{**DECL,"phi":.85})
    with pytest.raises(ValueError,match="fy=420"):prepare_section(.3,{**DECL,"fy_mpa":500})
    with pytest.raises(ValueError,match="reference"):prepare_section(.3,{**DECL,"reference":""})
    bad=copy.deepcopy(DECL);bad["reinforcement"]["y"]["positive"]["centroid_depth_mm"]=45
    with pytest.raises(ValueError,match="overlap"):prepare_section(.3,bad)
    bad=copy.deepcopy(DECL);bad["reinforcement"]["x"].pop("negative")
    with pytest.raises(ValueError,match="Both actual"):prepare_section(.3,bad)

def test_exact_concurrent_vector_service_and_directional_scope():
    sec=prepare_section(.3,DECL);P,M=hand(75)
    sample={"quad":"Q1","region":"base","xi":-.577,"eta":.577,"xyz_m":[1,0,2],
            "membrane_kn_per_m":[-.9*P,-12,88],"moments_knm_per_m":[.8*.9*M,-2,11],
            "shear_kn_per_m":[30,-42]}
    v=assess_gauss_sample(sec,sample,"STRENGTH")
    assert v["directions"]["x"]["individual_PM_ratio"]==pytest.approx(.8)
    assert v["status"]=="REVIEW_DIRECTIONAL_P_M_ONLY"
    assert v["concurrent_native"]["membrane_tension_positive_kn_per_m"]==sample["membrane_kn_per_m"]
    assert v["concurrent_native"]["moments_knm_per_m"]==sample["moments_knm_per_m"]
    assert v["concurrent_native"]["shear_kn_per_m"]==sample["shear_kn_per_m"]
    assert v["sample_id"]["xyz_m"]==sample["xyz_m"]
    assert "NOT_EVALUATED" in v["holds"][0]
    assert assess_gauss_sample(sec,sample,"SERVICE")["status"]=="NOT_EVALUATED_NOT_STRENGTH_LEVEL"
    assert not assess_gauss_sample(sec,sample,"SERVICE")["directions"]

def test_actual_shell_preserves_pure_and_raw_concurrent_outputs():
    old=solve_trench_shell(G,{**S,"rc_design":PURE})
    combined=solve_trench_shell(G,{**S,"rc_design":PURE,"rc_combined":DECL})
    assert combined["equilibrium"]==old["equilibrium"]
    assert combined["supports"]==old["supports"]
    assert combined["nodes"]==old["nodes"]
    assert combined["elements"]==old["elements"]
    assert len(old["section_samples"])==len(combined["section_samples"])==352
    for a,b in zip(old["section_samples"],combined["section_samples"]):
        assert {k:v for k,v in b.items() if k!="combined_rc"}==a
        rc=b["combined_rc"]
        assert rc["concurrent_native"]["membrane_tension_positive_kn_per_m"]==b["membrane_kn_per_m"]
        assert rc["concurrent_native"]["moments_knm_per_m"]==b["moments_knm_per_m"]
        assert rc["concurrent_native"]["shear_kn_per_m"]==b["shear_kn_per_m"]
        for i,axis in enumerate(("x","y")):
            assert rc["directions"][axis]["Pu_compression_positive_kn_per_m"]==-b["membrane_kn_per_m"][i]
            assert rc["directions"][axis]["M_native_knm_per_m"]==b["moments_knm_per_m"][i]
    for r,expect in (("left",.2506813317514),("right",.00357555907525),("base",.2785371684119)):
        a=old["response"]["regions"][r];b=combined["response"]["regions"][r]
        assert a["rc_capacity"]==b["rc_capacity"]
        assert a["max_individual_flexure_ur"]==b["max_individual_flexure_ur"]
        c=b["combined_rc"];assert c["status"]=="REVIEW_DIRECTIONAL_P_M_ONLY"
        assert c["max_individual_PM_ratio"]==pytest.approx(expect,rel=1e-8)
        assert c["held_samples"]==c["failed_samples"]==0
    base=combined["response"]["regions"]["base"]["combined_rc"]["governing_numeric_sample"]
    assert abs(base["concurrent_native"]["membrane_tension_positive_kn_per_m"][1])>90
    assert abs(base["concurrent_native"]["membrane_tension_positive_kn_per_m"][2])>30
    assert combined["status"]=="REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL"

def test_metric_beta1_exact_table_branch_shared_with_foundation():
    for fc,expected in ((17.,.85),(28.,.85),(35.,.80),(55.,.65)):
        assert prepare_section(.3,{**DECL,"fc_mpa":fc})["beta"]==pytest.approx(expected)
