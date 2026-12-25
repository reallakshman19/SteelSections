"""Record native independent trench hand and refinement benchmarks."""
import argparse,json,math
from pathlib import Path
from core.trench_shell import solve_trench_shell,rc_flexure_capacity

def control():
    g=dict(length_m=2.,clear_width_m=1.2,wall_height_m=2.,left_thickness_m=.25,right_thickness_m=.25,base_thickness_m=.3,
           concrete_E_mpa=30000.,EI_factor=1.,left_top_kpa=0.,left_bottom_kpa=30.,right_top_kpa=0.,right_bottom_kpa=20.,
           load_level="STRENGTH",case_name="explicit synthetic",source="independent hand pressure control")
    s=dict(nu=0.,E_factor=1.,base_down_kpa=0.,support_mode="FIXED_JUNCTION_LINES",
           mesh_longitudinal=4,mesh_transverse=4,mesh_height=4,source="explicit fixed shell source")
    rc=dict(fc_mpa=30.,fy_mpa=500.,Es_mpa=200000.,epsilon_cu=.003,alpha=.85,beta=.85,phi=.9,cover_mm=40.,bar_dia_mm=16.,spacing_mm=150.,reference="synthetic rectangular stress block, not adopted code")
    return g,s,rc

def run(out):
    g,s,rc=control();out.mkdir(parents=True,exist_ok=True)
    # Polynomial virtual work, independent of FE implementation.
    E=30e6;t=.25;H=2.;e=.15;L=H+e;A=30+30*e/H;B=-30/H
    EI=E*t**3/12;K=(5/6)*(E/2)*t
    P=lambda y:(A*(L*y**3-y**4/4)+B*(3*L*y**4/4-y**5/5))/(6*EI)+(A*y**2/2+B*y**3/3)/K
    wall_ref=P(L)-P(e)
    span=1.45;tB=.3;q=60.;slab_ref=q*span**4/(384*E*tB**3/12)+q*span**2/(8*(5/6)*(E/2)*tB)
    native={"schema":"steel-sections/trench-shell-native-evidence/v1","source":"Independent closed-form virtual-work wall + fixed-ended slab, q/k, force/moment balance and rectangular section block; synthetic inputs, no code qualification", "hand":{"wall_tip_m":wall_ref,"base_midspan_m":slab_ref,"uniform_settlement_m":.003,"uniform_pressure_kpa":60.,"asymmetric_vertical_reaction_kn":119.,"asymmetric_soil_moment_knm":49.,"rc_capacity_knm_per_m":rc_flexure_capacity(.25,rc)["M_screen_knm_per_m"]},"rows":[]}
    configs=[("fixed-wall-"+str(n),g,{**s,"mesh_height":n}) for n in (4,8,12)]
    configs += [("fixed-slab-"+str(n),{**g,"left_bottom_kpa":0,"right_bottom_kpa":0},{**s,"mesh_height":2,"mesh_transverse":n,"base_down_kpa":60.}) for n in (4,8,12)]
    soil={**s,"nu":.2,"soil_k_kn_m3":20000.,"support_mode":"WINKLER_COMPRESSION_ONLY","horizontal_restraint":"THREE_DOF_REFERENCE_ANCHORS","base_down_kpa":60.}
    configs += [("uniform",{**g,"left_bottom_kpa":0,"right_bottom_kpa":0},soil)]
    configs += [("asymmetric-"+str(n),{**g,"right_bottom_kpa":0},{**soil,"base_down_kpa":35.,"mesh_height":n,"mesh_transverse":n,"rc_design":rc}) for n in (4,6,8,12)]
    for name,geom,sh in configs:
        r=solve_trench_shell(geom,sh)
        p=out/(name+".json");p.write_text(json.dumps(r,indent=2),encoding="utf-8")
        mid=min((x for x in r["nodes"] if abs(x["xyz_m"][1])<1e-12),key=lambda x:abs(x["xyz_m"][0])+abs(x["xyz_m"][2]-1))
        pos={n["id"]:n["xyz_m"] for n in r["nodes"]}
        row={"case":name,"input_sha256":r["input_sha256"],"mesh":r["mesh"],"equilibrium":r["equilibrium"],"tip_left_m":r["response"]["left"]["tip_center_inward_m"],"tip_right_m":r["response"]["right"]["tip_center_inward_m"],"base_center_down_m":-mid["displacement_m"][1],"max_settlement_m":r["response"]["max_vertical_settlement_m"],"supports":r["supports"],"soil_force_kn":sum(c["reaction_kn"] for c in r["soil_contact"]),"soil_moment_knm":sum(pos[c["node"]][0]*c["reaction_kn"] for c in r["soil_contact"]),"left_flexure_ur":r["response"]["regions"]["left"]["max_individual_flexure_ur"],"rc_status":r["response"]["regions"]["left"]["rc_status"]}
        native["rows"].append(row)
    (out/"native-summary.json").write_text(json.dumps(native,indent=2)+"\n",encoding="utf-8")
    return native
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--evidence",type=Path,required=True);a=ap.parse_args();run(a.evidence)
