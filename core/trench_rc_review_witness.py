"""Loadable native prescribed-kinematic Quad3D witness regression.
Not a full shell equilibrium solve. Explicit synthetic plate kinematics are
recovered through the same native Quad3D moment/membrane/shear methods, then
processed through actual P-M assessment and region summary.
"""
import hashlib
import json
import math
from Pynite import FEModel3D
from core.trench_rc_combined import prepare_section,assess_gauss_sample,summarize_region,BASIS

DECL={"design_basis":BASIS,"material_basis":"NORMAL_WEIGHT_GRADE420_DEFORMED","fc_mpa":35,"fy_mpa":420,"Es_mpa":200000,
      "reference":"Synthetic explicit Grade420 two-face asymmetric layer witness, not project design",
      "reinforcement":{"x":{"positive":{"dia_mm":20,"spacing_mm":200,"centroid_depth_mm":45},
                            "negative":{"dia_mm":16,"spacing_mm":150,"centroid_depth_mm":40}},
                       "y":{"positive":{"dia_mm":16,"spacing_mm":150,"centroid_depth_mm":70},
                            "negative":{"dia_mm":12,"spacing_mm":150,"centroid_depth_mm":60}}}}

def native_patch(name,nx,ny,mx,my):
    """Actual native section recovery from prescribed constant extension and
    curvature. For nu=0, N=Et*eps and M=Et^3*kappa/12. No solved load case
    or fabricated equilibrium claim; input is a kinematic patch."""
    E=30e6;t=.3
    ex,ey=nx/(E*t),ny/(E*t)
    kx,ky=mx/(E*t**3/12),my/(E*t**3/12)
    fe=FEModel3D();fe.add_material("M",E,E/2,0,0)
    for i,(x,y) in enumerate(((0.,0.),(1.,0.),(1.,1.),(0.,1.))):fe.add_node(str(i),x,y,0)
    fe.add_quad(name,"0","1","2","3",t,"M")
    for node in fe.nodes.values():
        x,y=node.X,node.Y
        w=-(kx*x*x+ky*y*y)/2
        values=[ex*x,ey*y,w,-ky*y,kx*x,0.]
        for key,v in zip(("DX","DY","DZ","RX","RY","RZ"),values):getattr(node,key)["C"]=v
    q=fe.quads[name];q._local_coords()
    xi=eta=1/math.sqrt(3);coord=(1+xi)/2
    n=(q.membrane(xi,eta,combo_name="C")*t).reshape(-1).tolist()
    m=q.moment(xi,eta,combo_name="C").reshape(-1).tolist()
    v=q.shear(xi,eta,combo_name="C").reshape(-1).tolist()
    return {"quad":name,"region":"native_patch","xi":xi,"eta":eta,"xyz_m":[coord,coord,0.],
            "membrane_kn_per_m":n,"moments_knm_per_m":m,"shear_kn_per_m":v,
            "prescribed_kinematics":{"eps_x":ex,"eps_y":ey,"curvature_x_per_m":kx,"curvature_y_per_m":ky,
                                     "known_target_N_M":[nx,ny,mx,my]}}

def review_witness_benchmark():
    section=prepare_section(.3,DECL)
    # Independent hand P/M witness at c=75 mm. x negative-face compression
    # bar stress 280 MPa, x positive-face tensile bar stress -420 MPa.
    Asn=1000/150*math.pi*16**2/4;Asp=1000/200*math.pi*20**2/4
    C=29.75*1000*60;rem=29.75*Asn;Cs=Asn*280;T=Asp*420
    P=(C-rem+Cs-T)/1000
    M=(C*(150-30)-rem*(150-40)+Cs*(150-40)-T*(150-255))/1e6
    tension={axis:.9*420*sum(l["As_mm2_per_m"] for l in section["layers"][axis].values())/1000 for axis in ("x","y")}
    numeric=native_patch("NUMERIC_REVIEW",-.9*P,0.,.8*.9*M,0.)
    # Both axes near asymmetric pure-tension limit, zero M. Native recovered
    # N is not inferred from a numeric ratio; the x interval is [6.445...,6.775...].
    failure=native_patch("NONNUMERIC_FAILURE",.999*tension["x"],.999*tension["y"],0.,0.)
    held=native_patch("HELD_TENSION_BOUNDARY",tension["x"],tension["y"],0.,0.)
    for sample in (numeric,failure,held):
        sample["combined_rc"]=assess_gauss_sample(section,sample,"STRENGTH")
    rows={"mixed":{"combined_rc":summarize_region(section,[numeric,failure,held])},
          "all_nonnumeric_failure":{"combined_rc":summarize_region(section,[failure])},
          "held_only":{"combined_rc":summarize_region(section,[held])}}
    data={"source":"Synthetic independent hand plus actual native prescribed-kinematics Quad3D witness; not a project load, structural equilibrium solution or construction approval.",
          "section":DECL,"known_hand_Pn_kn_per_m":P,"known_hand_Mn_knm_per_m":M,"tension_limit_kn_per_m":tension,
          "samples":[s["prescribed_kinematics"] for s in (numeric,failure,held)]}
    digest=hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return {"schema":"steel-sections/trench-rc-review-witness/v1","input_sha256":digest,
            "status":"NATIVE_SECTION_WITNESS_REVIEW_NOT_DESIGN_APPROVAL","inputs":data,
            "section_samples":[numeric,failure,held],"response":{"regions":rows}}
