"""Reproducible R17 exact native witness and one-way wall shear evidence."""
import argparse,json,math
from pathlib import Path
from core.trench_rc_review_witness import DECL,review_witness_benchmark
from core.trench_rc_combined import prepare_section,assess_gauss_sample
from core.trench_rc_shear import BASIS,wall_vc_capacity
from core.trench_shell import solve_trench_shell

SHEAR={"design_basis":BASIS,"strip_direction":"y","transverse_reinforcement":"NO_DEDICATED_AV_DECLARED",
       "seismic_scope":"NONSEISMIC_DECLARED","axial_tension_basis":"VOLUME_CHANGE_TENSION_INCLUDED_OR_NOT_APPLICABLE",
       "reference":"Synthetic solid one-way vertical walls, no volume change or dedicated shear steel"}
G=dict(length_m=2.,clear_width_m=1.2,wall_height_m=2.,left_thickness_m=.25,right_thickness_m=.25,base_thickness_m=.3,
       concrete_E_mpa=30000.,EI_factor=1.,left_top_kpa=0.,left_bottom_kpa=30.,right_top_kpa=0.,right_bottom_kpa=0.,
       load_level="STRENGTH",case_name="explicit synthetic",source="hand control")
S=dict(nu=.2,E_factor=1.,base_down_kpa=35.,support_mode="WINKLER_COMPRESSION_ONLY",soil_k_kn_m3=20000.,
       horizontal_restraint="THREE_DOF_REFERENCE_ANCHORS",mesh_longitudinal=4,mesh_transverse=6,mesh_height=6,
       source="explicit compression-only source",rc_combined={**DECL,"wall_shear":SHEAR})
def independent(fc,t,d,As,Pu):
    size=min(1,math.sqrt(2/(1+.004*d)));rho=As/(1000*d)
    base=.66*size*rho**(1/3)*math.sqrt(fc);ax=min(1000*Pu/(6*1000*t),.05*fc)
    cap=.42*math.sqrt(fc)
    return .75*d*max(0,min(cap,base+min(0,ax))),.75*d*max(0,min(cap,base+ax))
def main():
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    witness=review_witness_benchmark()
    (a.evidence/"native-witness.json").write_text(json.dumps(witness,indent=2),encoding="utf-8")
    numeric=[]
    for name,args in [("thin",(35,250,180,1340.4128655,0)),("thick",(35,500,420,1800,0)),("compression-cap",(55,500,420,1800,10000)),("tension",(35,250,180,1340.4128655,-500)),("zero",(35,250,180,1340.4128655,-5000)),("opposite-face",(35,250,190,1000/150*math.pi*12**2/4,0))]:
        r=wall_vc_capacity(*args);screen,code=independent(*args)
        numeric.append({"case":name,"fc_t_d_As_Pu":args,"independent_phi_screen_kn_m":screen,"independent_phi_code_kn_m":code,"native":r})
    actual=solve_trench_shell(G,S)
    (a.evidence/"actual-native-wall-shear.json").write_text(json.dumps(actual,indent=2),encoding="utf-8")
    fixed=solve_trench_shell({**G,"right_bottom_kpa":20},{**S,"nu":0,"base_down_kpa":0,"support_mode":"FIXED_JUNCTION_LINES","mesh_height":8})
    hand=[]
    for zone,pb,sgn,d,As in (("left",30,-1,180,math.pi*16**2/4*1000/150),("right",20,1,190,math.pi*12**2/4*1000/150)):
        s=min([x for x in fixed["section_samples"] if x["region"]==zone],key=lambda x:x["xyz_m"][1])
        v=sgn*pb;phi=.75*.66*(As/(1000*d))**(1/3)*math.sqrt(35)*d
        hand.append({"region":zone,"hand_signed_Qy_kn_m":v,"hand_phiVc_kn_m":phi,"native":s["combined_rc"]["wall_shear"]})
    sec=prepare_section(.25,S["rc_combined"]);counter=[]
    for case in ["service","base","zero_moment","failed_pm","held_pm"]:
        x={"quad":"QCONTROL","region":"base" if case=="base" else "left","xi":-.577,"eta":.577,"xyz_m":[0,1,2],
           "membrane_kn_per_m":[0,-1e5 if case=="held_pm" else 0,3.5],"moments_knm_per_m":[0,0 if case=="zero_moment" else 1e5 if case=="failed_pm" else 10,2.3],"shear_kn_per_m":[5,30]}
        counter.append({"case":case,"native":assess_gauss_sample(sec,x,"SERVICE" if case=="service" else "STRENGTH")["wall_shear"]})
    summary={"schema":"steel-sections/r17-rc-review-native-evidence/v1","scope":"Synthetic hand/actual native section and U-trench shell, no overall design approval",
             "witness_sha":witness["input_sha256"],"witness_regions":witness["response"]["regions"],
             "independent_shear_controls":numeric,"counterexamples":counter,"fixed_wall_hand":hand,
             "actual_shell":{"input_sha256":actual["input_sha256"],"mesh":actual["mesh"],"equilibrium":actual["equilibrium"],"region_shear":{z:v["combined_rc"]["wall_shear"] for z,v in actual["response"]["regions"].items()}}}
    (a.evidence/"native-summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
if __name__=="__main__":main()
