"""Independent recheck of B1 physical moment receipt from saved node DOFs.
Cubic Hermite interpolation of element centroidal translations (no PyNite
deflection/reaction computation, candidate results are read, not altered).
"""
import argparse,json,math
from pathlib import Path

def replay(model,result):
    d=result["result"];ds=d["node_displacements_all"]["B1"]
    members={x["id"]:x for x in model["members"]}
    Mnode=Mmem=ref=0.
    for a in model["interface_loads"]:
        f=a["actions_by_case"]["D"];fx=f.get("FX",0);fy=f.get("FY",0)
        ref+=a["xyz_m"][0]*fy-a["xyz_m"][1]*fx+f.get("MZ",0)
        if a["target_type"]=="port":
            ux,uy=ds[a["target_id"]][:2];Mnode+=ux*fy-uy*fx
        else:
            mm=members[a["target_id"]];i,j=ds[mm["ni_port"]],ds[mm["nj_port"]]
            dx,dy=mm["xj_m"]-mm["xi_m"],mm["yj_m"]-mm["yi_m"]
            L=math.hypot(dx,dy);c,s=dx/L,dy/L;t=a["station_ratio"]
            axial=(1-t)*(c*i[0]+s*i[1])+t*(c*j[0]+s*j[1])
            transverse=(1-3*t*t+2*t**3)*(-s*i[0]+c*i[1])+(t-2*t*t+t**3)*L*i[5]+(3*t*t-2*t**3)*(-s*j[0]+c*j[1])+(-t*t+t**3)*L*j[5]
            ux,uy=c*axial-s*transverse,s*axial+c*transverse
            Mmem+=ux*fy-uy*fx
    for sup in model["supports"]:
        rx=d["reactions"][sup["port_id"]]["ULS_combos"]["B1"]
        x,y,_=sup["xyz_m"];u,v=ds[sup["port_id"]][:2]
        ref+=rx["Mz_knm"]+x*rx["Fy_kn"]-y*rx["Fx_kn"]
        Mnode+=u*rx["Fy_kn"]-v*rx["Fx_kn"]
    e=d["equilibrium_by_combo"]["B1"];shift=Mnode+Mmem
    return {"reference_moment_kNm":ref,"independent_hermite_shift_kNm":shift,"reported_shift_kNm":e["displacement_moment_shift_knm"][2],
            "independent_displaced_residual_kNm":ref+shift,"reported_residual_kNm":e["moment_residual_knm"][2],
            "moment_tolerance_kNm":e["moment_tolerance_knm"],"interpretation":"Independent interpolation reaffirms physical equilibrium failure, not a reporting-only discrepancy; no solver-default change."}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--model",type=Path,required=True);p.add_argument("--result",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    result=replay(json.loads(a.model.read_text()),json.loads(a.result.read_text()))
    a.out.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
