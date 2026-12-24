"""Strict actual support reaction -> isolated concrete-anchor group action.

Not a capacity evaluator or bolt distribution model. Caller must separately
verify a source-bound two-anchor group, concrete host and sole load path.
"""
import math

DIRECTIONS={"+X":(1,0),"-X":(-1,0),"+Z":(0,1),"-Z":(0,-1)}
EPS=1e-6  # numerical roundoff only, no engineering load threshold

def isolated_group_action(reaction,*,mode,edge_direction,confirmed_sole_concentric_path):
    if confirmed_sole_concentric_path is not True or mode not in ("TENSION","SHEAR"):
        raise ValueError("Explicit reviewed sole concentric anchor-group transfer path required")
    if edge_direction not in DIRECTIONS:raise ValueError("Explicit concrete near-edge direction required")
    ks=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
    if not isinstance(reaction,dict) or any(type(reaction.get(k)) not in (float,int) or not math.isfinite(reaction[k]) for k in ks):
        raise ValueError("Exact concurrent signed native support reaction required")
    # Native support-on-frame reaction; structure-on-host is opposite.
    rx,ry,rz,mx,my,mz=(reaction[k] for k in ks)
    if max(abs(mx),abs(my),abs(mz))>EPS:raise ValueError("Eccentric support moment requires anchor group force distribution; outside concentric scope")
    fx,fy,fz=-rx,-ry,-rz;ex,ez=DIRECTIONS[edge_direction]
    normal=fx*ex+fz*ez;parallel=-fx*ez+fz*ex
    if mode=="TENSION":
        if max(abs(fx),abs(fz))>EPS:raise ValueError("Combined lateral action outside isolated tension scope")
        if fy<=EPS:raise ValueError("No positive uplift on host; compression or zero is not tension demand")
        demand=fy
    else:
        if abs(fy)>EPS or abs(parallel)>EPS:raise ValueError("Mixed axial or edge-parallel action outside isolated edge shear")
        if normal<=EPS:raise ValueError("No shear toward declared free edge; reverse/zero action is not this breakout mode")
        demand=normal
    return {"mode":mode,"edge_direction":edge_direction,"native_frame_reaction":{k:reaction[k] for k in ks},"structure_on_host_kn":{"Fx":fx,"Fy":fy,"Fz":fz},
            "edge_normal_kn":normal,"edge_parallel_kn":parallel,"anchor_group_demand_kn":demand,"method":"EXACT_CONCURRENT_NATIVE_REACTION_EXPLICIT_SOLE_PATH_SCREEN","engineering_qualified":False}
