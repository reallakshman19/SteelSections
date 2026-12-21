"""Separate component screening using concurrent actions, not a coupled soil model.

All structural reactions are support-on-structure. Transport to soil datum
before calling compression-only contact. Report missing design coverage.
"""
from dataclasses import asdict
import math
import numpy as np
from core.contact_polygon import solve_contact
from core.foundation_detail import foundation_weights
from core.bs8110_footing import evaluate_pad_footing_combos_bs8110
from core.workbench_sleeper import sleeper_screen

FORCES=("Fx_kn","Fy_kn","Fz_kn")
MOMENTS=("Mx_knm","My_knm","Mz_knm")


def foundation_resultant(foundation, supports, reactions):
    """Reaction resultant at soil underside; no envelope mixing."""
    cx,cz=foundation.center_xz_m
    F=np.zeros(3); M=np.zeros(3)
    for support in supports:
        r=reactions[support.port_id]
        v=np.array([r[k] for k in FORCES])
        arm=np.array([support.xyz_m[0]-cx,foundation.pedestal_h_m+foundation.h_m,support.xyz_m[2]-cz])
        F+=v
        M+=np.array([r[k] for k in MOMENTS])+np.cross(arm,v)
    return F,M


def foundation_screen(foundation, supports, reactions, uls, sls, code_basis):
    f=foundation
    if not supports or any(s.port_id not in reactions for s in supports):
        return {"status":"NOT_EVALUATED","reason":"No corresponding structural reaction"}
    # This rigid footing screen requires all column base elevations to coincide.
    if max(s.xyz_m[1] for s in supports)-min(s.xyz_m[1] for s in supports)>1e-6:
        return {"status":"NOT_EVALUATED","reason":"Multiple support base elevations need explicit underside datum"}
    if any(abs(s.xyz_m[0]-f.center_xz_m[0])+f.pedestal_m/2>f.B_m/2+1e-6 or abs(s.xyz_m[2]-f.center_xz_m[1])+f.pedestal_m/2>f.L_m/2+1e-6 for s in supports):
        return {"status":"FAIL","reason":"Pedestal footprint lies outside pad; global X width B and global Z length L"}
    area=f.B_m*f.L_m
    ped_area=len(supports)*f.pedestal_m**2
    try:
        w=foundation_weights(area,f.h_m,ped_area,f.pedestal_h_m,f.overburden_m,f.soil_gamma_kn_m3,f.gwt_depth_m,f.soil_gamma_sat_kn_m3)
    except ValueError as e:
        return {"status":"NOT_EVALUATED","reason":str(e)}
    # Eccentric pedestal dead weights and excluded backfill locations.
    per_ped=w["pedestal_kn"]/len(supports)
    excluded_soil=w["soil_kn"]*f.pedestal_m**2/(area-ped_area) if area>ped_area else 0.
    offset_moment=np.zeros(3)
    for s in supports:
        arm=np.array([s.xyz_m[0]-f.center_xz_m[0],0.,s.xyz_m[2]-f.center_xz_m[1]])
        offset_moment+=np.cross(arm,[0.,per_ped-excluded_soil,0.])
    cases={}
    for group, names in (("SLS",sls),("ULS",uls)):
        for name in names:
            if group=="ULS" and (f.uls_dead_factor is None or f.uls_water_factor is None):
                cases[name]={"state":group,"status":"NOT_EVALUATED","reason":"Explicit foundation dead/water factors required"}
                continue
            gd=1. if group=="SLS" else f.uls_dead_factor
            gw=1. if group=="SLS" else f.uls_water_factor
            rr={s.port_id:reactions[s.port_id][group+"_combos"][name] for s in supports}
            F,M=foundation_resultant(f,supports,rr)
            M+=gd*offset_moment
            P=float(F[1]+gd*(w["pad_kn"]+w["pedestal_kn"]+w["soil_kn"])-gw*w["water_uplift_kn"])
            # Upward compression pressure at (x,z) gives Mx=-z*Fy, Mz=x*Fy.
            contact=solve_contact(P,-float(M[0]),float(M[2]),f.B_m,f.L_m)
            q=contact.q_max if contact.status=="EQUILIBRIUM" else None
            bearing=q/f.q_allow_kpa if q is not None and f.q_allow_kpa is not None and group=="SLS" else None
            H=math.hypot(F[0],F[2])
            friction_capacity=f.mu_soil*P if f.mu_soil is not None and P>0 else None
            sliding=H/friction_capacity if friction_capacity is not None and friction_capacity>0 else None
            fail=contact.status!="EQUILIBRIUM" or (bearing is not None and bearing>1) or (sliding is not None and sliding>1) or (friction_capacity==0 and H>0)
            cases[name]={"state":group,"status":"FAIL" if fail else "REVIEW",
                "soil_contact":asdict(contact),"net_compression_kn":P,"force_kn":F.tolist(),
                "moment_at_underside_knm":M.tolist(),"bearing_ur_sls":bearing,
                "sliding_ur":sliding,"horizontal_kn":float(H),
                "winkler_local_peak_displacement_m":q/f.soil_k_kn_m3 if q is not None and f.soil_k_kn_m3 is not None else None,
                "torsion_about_vertical_not_checked":abs(float(M[1]))>1e-9}
    out={"status":"FAIL" if any(c["status"]=="FAIL" for c in cases.values()) else "REVIEW",
         "basis":"Rigid compression-only bearing and sliding screen; concurrent reactions; no soil flexibility fed back to frame",
         "cases":cases,"weights":w,"structural_design":{"status":"NOT_EVALUATED","reason":"Arbitrary combined/eccentric concrete design, punching/rebar and anchors require separate qualification"}}
    centered=len(supports)==1 and math.hypot(supports[0].xyz_m[0]-f.center_xz_m[0],supports[0].xyz_m[2]-f.center_xz_m[1])<=1e-6
    if centered and code_basis=="BS5950_BS8110_LEGACY" and f.q_allow_kpa is not None and f.mu_soil is not None and f.uls_dead_factor is not None and f.uls_water_factor is not None:
        kwargs={k:getattr(f,k) for k in ("B_m","L_m","h_m","q_allow_kpa","fcu_mpa","fy_mpa","cover_mm","pedestal_m","pedestal_h_m","overburden_m","soil_gamma_kn_m3","mu_soil","gwt_depth_m","soil_gamma_sat_kn_m3","uls_dead_factor","uls_water_factor")}
        # Allowed existing layout fields only; absent layout remains screening.
        layout=f.rebar_layout or {}
        kwargs.update({k:v for k,v in layout.items() if k in ("bar_x_mm","bar_z_mm","spacing_x_mm","spacing_z_mm","top_bar_x_mm","top_bar_z_mm","top_spacing_x_mm","top_spacing_z_mm","starter_layout")})
        try:
            out["structural_design"]=evaluate_pad_footing_combos_bs8110({supports[0].port_id:reactions[supports[0].port_id]},**kwargs)
            if out["structural_design"].get("Status")=="FAIL":out["status"]="FAIL"
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as e:
            out["structural_design"]={"status":"NOT_EVALUATED","reason":str(e)}
    return out


def assess_support_components(model,reactions,uls,sls,sections):
    supports={s.id:s for s in model.supports}
    foundations={f.id:foundation_screen(f,[supports[x] for x in f.support_ids],reactions,uls,sls,model.code_basis) for f in model.foundations}
    sleepers={s.id:sleeper_screen(s,[l for l in model.interface_loads if l.target_type=="sleeper" and l.target_id==s.id],uls,sls,sections,model.analysis,
                 include_self_weight=model.metadata.get("include_self_weight",True),
                 coupled=bool(s.coupled_tie_ids or any(sp.sleeper_id==s.id for sp in model.supports))) for s in model.sleepers}
    return {"status":"FAIL" if any(x["status"]=="FAIL" for x in [*foundations.values(),*sleepers.values()]) else "REVIEW",
            "foundations":foundations,"sleepers":sleepers,"coverage":"Separate component screens; NOT_EVALUATED fields do not count as completed design"}
