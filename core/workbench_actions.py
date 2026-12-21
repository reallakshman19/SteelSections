"""Canonical six-component load transport at actual target station."""
from __future__ import annotations
import numpy as np
from core.workbench_validation import ACTIONS


def actions_at_target(load, case):
    a = load.actions_by_case.get(case,{})
    f=np.array([a.get(k,0.) for k in ACTIONS[:3]],dtype=float)
    m=np.array([a.get(k,0.) for k in ACTIONS[3:]],dtype=float)
    if load.action_reference=="interface":
        m+=np.cross(np.array(load.eccentricity_xyz_m,dtype=float),f)
    elif any(load.eccentricity_xyz_m) and load.action_reference!="target":
        raise ValueError(f"Load {load.id}: undeclared reference for eccentric actions")
    return {k:float(v) for k,v in zip(ACTIONS,np.r_[f,m])}


def member_station_m(load, length):
    ratio=load.station_ratio
    if ratio is None or not 0<=ratio<=1:
        raise ValueError(f"Load {load.id}: station ratio outside [0,1]")
    return float(ratio)*length


def gravity_uses_distributed(member, pinned):
    """Vertical and pin-ended axial idealizations retain nodal equivalent weight;
    other inclined/nonvertical flexural members receive consistent line load."""
    horizontal=abs(member.i_node.Y-member.j_node.Y)<1e-6
    vertical=abs(member.i_node.X-member.j_node.X)<1e-6 and abs(member.i_node.Z-member.j_node.Z)<1e-6
    return horizontal or (not pinned and not vertical)


def equilibrium_receipt(model, reactions, combinations, sections):
    """Compute independent totals about global origin for each frame combination."""
    receipt={}
    for cname,factors in combinations.items():
        F=np.zeros(3);M=np.zeros(3)
        applied=0.;applied_moment=0.
        for l in model.interface_loads:
            if l.target_type=="sleeper":
                continue
            for case,factor in factors.items():
                a=actions_at_target(l,case)
                f=factor*np.array([a[k] for k in ACTIONS[:3]])
                m=factor*np.array([a[k] for k in ACTIONS[3:]])+np.cross(l.xyz_m,f)
                F+=f;M+=m;applied+=np.linalg.norm(f);applied_moment+=np.linalg.norm(m)
        if model.metadata.get("include_self_weight",True):
            has_hydro=any(l.target_type!="sleeper" and "H" in l.actions_by_case for l in model.interface_loads)
            factor=factors.get("D",0.)+(factors.get("H",0.) if has_hydro else 0.)
            for member in model.members:
                sec=sections[member.section]
                f=np.array([0.,-factor*sec.mass_kg_m*model.analysis.gravity_m_s2*member.length_m/1000,0.])
                a=np.array([member.xi_m,member.yi_m,member.zi_m])
                b=np.array([member.xj_m,member.yj_m,member.zj_m])
                M+=np.cross((a+b)/2,f);F+=f
                applied+=np.linalg.norm(f);applied_moment+=np.linalg.norm(np.cross((a+b)/2,f))
        for s in model.supports:
            r=reactions[s.port_id]
            all_cases={**r["ULS_combos"],**r["SLS_combos"]}
            rx=all_cases[cname]
            f=np.array([rx[k] for k in ("Fx_kn","Fy_kn","Fz_kn")])
            m=np.array([rx[k] for k in ("Mx_knm","My_knm","Mz_knm")])
            F+=f;M+=m+np.cross(s.xyz_m,f)
        eF=float(np.linalg.norm(F));eM=float(np.linalg.norm(M))
        receipt[cname]={"force_residual_kn":F.tolist(),"moment_residual_knm":M.tolist(),
            "force_norm_kn":eF,"moment_norm_knm":eM,
            "status":"PASS" if eF<=1e-7*max(1.,applied) and eM<=1e-7*max(1.,applied_moment) else "FAIL"}
    return receipt
