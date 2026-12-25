"""Compact independent R16 RC section numerical witness with exact shell inputs."""
import argparse,json,math
from pathlib import Path
import numpy as np
from core.trench_rc_combined import prepare_section,section_response,assess_direction,BASIS,SOURCE_SHA256
from core.trench_shell import solve_trench_shell

DECL={"design_basis":BASIS,"material_basis":"NORMAL_WEIGHT_GRADE420_DEFORMED","fc_mpa":35,"fy_mpa":420,"Es_mpa":200000,
      "reference":"Synthetic explicit Grade 420, measured layer centroids",
      "reinforcement":{"x":{"positive":{"dia_mm":20,"spacing_mm":200,"centroid_depth_mm":45},"negative":{"dia_mm":16,"spacing_mm":150,"centroid_depth_mm":40}},
                       "y":{"positive":{"dia_mm":16,"spacing_mm":150,"centroid_depth_mm":70},"negative":{"dia_mm":12,"spacing_mm":150,"centroid_depth_mm":60}}}}
G=dict(length_m=2.,clear_width_m=1.2,wall_height_m=2.,left_thickness_m=.25,right_thickness_m=.25,base_thickness_m=.3,
       concrete_E_mpa=30000.,EI_factor=1.,left_top_kpa=0.,left_bottom_kpa=30.,right_top_kpa=0.,right_bottom_kpa=0.,
       load_level="STRENGTH",case_name="explicit synthetic",source="hand control")
S=dict(nu=.2,E_factor=1.,base_down_kpa=35.,support_mode="WINKLER_COMPRESSION_ONLY",soil_k_kn_m3=20000.,
       horizontal_restraint="THREE_DOF_REFERENCE_ANCHORS",mesh_longitudinal=4,mesh_transverse=6,mesh_height=6,
       source="explicit compression-only source",rc_combined=DECL)
def main():
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    sec=prepare_section(.3,DECL);Asn=1000/150*math.pi*16**2/4;Asp=1000/200*math.pi*20**2/4
    hand=[]
    for c in (50,75):
        dep=.8*c;C=29.75*1000*dep;full=c==75
        rem=29.75*Asn*(1 if full else .5);yrem=40 if full else 40-4*8/(3*math.pi)
        Cs=Asn*(280 if full else 120);T=Asp*420
        P=(C-rem+Cs-T)/1000;M=(C*(150-dep/2)-rem*(150-yrem)+Cs*(150-40)-T*(150-255))/1e6
        native=section_response(sec,"x","negative",c);inv=assess_direction(sec,"x",.9*P,.8*.9*M)
        hand.append({"c_mm":c,"hand_P_nom_kn_m":P,"hand_M_nom_knm_m":M,"native":native,"inverse":inv})
    fibers=[]
    for axis,face,c in [("x","positive",45),("x","negative",50),("y","positive",65),("y","negative",80)]:
        dep=.8*c;n=150000;y=(np.arange(n)+.5)*dep/n;dy=dep/n;width=np.full(n,1000.);steelP=steelM=0.
        for l in sec["layers"][axis].values():
            center=150-l["local_z_mm"] if face=="positive" else 150+l["local_z_mm"]
            rad=l["dia_mm"]/2;width-=2*np.sqrt(np.maximum(0.,rad*rad-(y-center)**2))*1000/l["spacing_mm"]
            A=math.pi*rad*rad*1000/l["spacing_mm"];fs=max(-420,min(420,200000*.003*(1-center/c)))
            steelP+=A*fs;steelM+=A*fs*(150-center)
        C=width*29.75*dy;P=(C.sum()+steelP)/1000;M=(np.dot(C,150-y)+steelM)/1e6*(1 if face=="negative" else -1)
        r=section_response(sec,axis,face,c)
        fibers.append({"axis":axis,"compression_face":face,"c_mm":c,"independent_P_kn_m":P,"native_P_kn_m":r["P_nom_kn_per_m"],"independent_M_knm_m":M,"native_M_knm_m":r["M_nom_knm_per_m"]})
    r=solve_trench_shell(G,S)
    (a.evidence/"actual-native-shell.json").write_text(json.dumps(r,indent=2),encoding="utf-8")
    witness={"schema":"steel-sections/r16-rc-section-native-witness-v1","source_sha256":SOURCE_SHA256,"source_scope":"Owner supplied ACI 318M-19; synthetic hand and actual shell mechanics, no project or complete code qualification","section":sec,
             "hand":hand,"fiber":fibers,"native_shell":{"input_sha256":r["input_sha256"],"inputs":r["inputs"],"mesh":r["mesh"],"equilibrium":r["equilibrium"],"regions":{z:v["combined_rc"] for z,v in r["response"]["regions"].items()}}}
    (a.evidence/"native-summary.json").write_text(json.dumps(witness,indent=2)+"\n",encoding="utf-8")
if __name__=="__main__":main()
