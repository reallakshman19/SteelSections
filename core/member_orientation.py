"""Explicit section principal-axis rotation and portal beam-end releases."""
import json
import math

MODES={"rigid":(), "major_pin":(5,), "biaxial_pin":(4,5)}

def connection_metadata(inp,nodes,members):
    spins=json.loads(inp.analysis.section_rotation_json or "{}")
    if not isinstance(spins,dict) or not set(spins)<={"beam","post","hanger","brace"}:
        raise ValueError("Section rotation JSON: role to angle (degrees about member +x)")
    if any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>360 for v in spins.values()):
        raise ValueError("Section rotations must be finite degrees from -360 to 360")
    if inp.rotate_post_90 and ("post" in spins or "hanger" in spins):
        raise ValueError("Use explicit post/hanger rotation OR legacy rotate_post_90, not both")
    joints=json.loads(inp.analysis.portal_joint_json or "{}")
    if not isinstance(joints,dict) or not set(joints)<={"left","right"} or any(v not in MODES for v in joints.values()):
        raise ValueError("Portal joint JSON: left/right = rigid, major_pin or biaxial_pin")
    if joints and inp.support_type not in {"Goalpost","Inverted Goalpost"}:
        raise ValueError("Portal joints only apply to Goalpost and Inverted Goalpost")
    for m in members.values():
        angle=float(spins.get(m["role"],0.))
        # Explicit rotation is a PyNite member rotation, not a swap of Iy/Iz.
        if m["role"] in spins:m["section_rotation_deg"]=angle
        if joints and m["role"]=="beam":
            ni,nj=nodes[m["ni"]],nodes[m["nj"]]
            release_i=MODES[joints.get("left","rigid")] if abs(ni[0])<1e-9 else ()
            release_j=MODES[joints.get("right","rigid")] if abs(nj[0]-inp.width_m)<1e-9 else ()
            if release_i or release_j:m["joint_release_local_dofs"]=[*release_i,*(6+d for d in release_j)]
    return spins,joints

def release_kwargs(meta):
    dofs=meta.get("joint_release_local_dofs",[])
    return {("Ryi" if d==4 else "Rzi" if d==5 else "Ryj" if d==10 else "Rzj"):True for d in dofs}

def attached_plate_rotation(inp):
    """Plate coordinates are declared co-rotating with the member principal axes."""
    role={"Cantilever":"beam","Inverted Goalpost":"hanger"}.get(inp.support_type,"post")
    return float(json.loads(inp.analysis.section_rotation_json or "{}").get(role,0.))
