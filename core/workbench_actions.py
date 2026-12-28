"""Canonical six-component load transport at actual target station."""
from __future__ import annotations
import numpy as np
from core.workbench_validation import ACTIONS


def authored_truss(member):
    return member.provenance.get("analysis_member_kind") == "TRUSS"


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
    return distribute_steel_weight(
        (member.i_node.X, member.i_node.Y, member.i_node.Z),
        (member.j_node.X, member.j_node.Y, member.j_node.Z), pinned,
    )


def distribute_steel_weight(start, end, pinned):
    horizontal=abs(start[1]-end[1])<1e-6
    vertical=abs(start[0]-end[0])<1e-6 and abs(start[2]-end[2])<1e-6
    return horizontal or (not pinned and not vertical)


def _node_translation(fe, port_id, combo):
    node = fe.nodes[port_id]
    return np.array([node.DX[combo], node.DY[combo], node.DZ[combo]], dtype=float)


def _member_translation(fe, member_id, ratio, combo):
    member = fe.members[member_id]
    # The canonical compiler has one sub-member per explicit edge. Nodal
    # positions are authoritative at the endpoints; interior recovery uses
    # the actual released element's local solution, transformed into XYZ.
    if ratio == 0.:
        return _node_translation(fe, member.i_node.name, combo)
    if ratio == 1.:
        return _node_translation(fe, member.j_node.name, combo)
    sub, = member.sub_members.values()
    if getattr(fe, "solution", None) == "P-Delta" and not any(sub.Releases):
        from core.member_deflection import pdelta_element_translation
        return pdelta_element_translation(sub, combo, ratio)
    local = np.array([sub.deflection(axis, ratio*sub.L(), combo)
                      for axis in ("dx", "dy", "dz")], dtype=float)
    return sub.T()[:3, :3].T @ local


def _gravity_translation(fe, member_id, pinned, combo):
    member = fe.members[member_id]
    if not gravity_uses_distributed(member, pinned):
        return .5*(_node_translation(fe, member.i_node.name, combo) +
                   _node_translation(fe, member.j_node.name, combo))
    # Integrate the displaced centroid of the actual consistent line load
    # across the member's load segments (including point-load breakpoints).
    sub, = member.sub_members.values()
    sub.deflection("dx", 0., combo)
    pts, weights = np.polynomial.legendre.leggauss(4)
    result = np.zeros(3)
    for seg in sub.SegmentsZ:
        a, b = seg.x1/sub.L(), seg.x2/sub.L()
        for q, w in zip(pts, weights):
            result += .5*(b-a)*w*_member_translation(
                fe, member_id, .5*(a+b)+.5*(b-a)*q, combo)
    return result


def equilibrium_receipt(model, reactions, combinations, sections, *, deformed_fe=None):
    """Compute independent totals about global origin for each frame combination."""
    from core.spatial_axes import member_axes
    members={m.id:m for m in model.members}
    receipt={}
    for cname,factors in combinations.items():
        F=np.zeros(3);M=np.zeros(3);M_shift=np.zeros(3)
        applied=0.;applied_moment=0.
        withheld_field=set()
        for l in model.interface_loads:
            if l.target_type=="sleeper":
                continue
            for case,factor in factors.items():
                a=actions_at_target(l,case)
                f=factor*np.array([a[k] for k in ACTIONS[:3]])
                m=factor*np.array([a[k] for k in ACTIONS[3:]])+np.cross(l.xyz_m,f)
                F+=f;M+=m;applied+=np.linalg.norm(f);applied_moment+=np.linalg.norm(m)
                if deformed_fe is not None and np.any(f):
                    u = (_node_translation(deformed_fe,l.target_id,cname)
                         if l.target_type=="port" else
                         _member_translation(deformed_fe,l.target_id,l.station_ratio,cname))
                    if l.target_type=="member" and l.station_ratio not in (0.,1.) and any(
                        sub.Releases and any(sub.Releases) for sub in deformed_fe.members[l.target_id].sub_members.values()):
                        withheld_field.add(l.target_id)
                    M_shift+=np.cross(u,f)
        for ld in model.member_line_loads:
            m=members[ld.member_id]
            a=(m.xi_m,m.yi_m,m.zi_m);b=(m.xj_m,m.yj_m,m.zj_m)
            R=member_axes(a,b,m.rotation_deg).T
            for case,factor in factors.items():
                if case not in ld.actions_by_case or factor==0:continue
                line=ld.intensity_for(case)
                f,moment=line.resultants(a,b,R)
                F+=factor*f;M+=factor*moment
                wa,wb=line.global_ends(R)
                total_abs_force=abs(factor)*m.length_m*(line.end_ratio-line.start_ratio)*(np.linalg.norm(wa)+np.linalg.norm(wb))/2
                applied+=total_abs_force
                applied_moment+=total_abs_force*max(np.linalg.norm(a),np.linalg.norm(b))
                if deformed_fe is not None and (np.any(wa) or np.any(wb)):
                    member=deformed_fe.members[ld.member_id]
                    if any(any(sub.Releases) for sub in member.sub_members.values()):
                        withheld_field.add(ld.member_id)
                    # Degree at most four for conforming Hermite displacement
                    # times linear load. Released interpolation is diagnostic only.
                    pts,weights=np.polynomial.legendre.leggauss(4)
                    for t,w in zip(pts,weights):
                        r=(1+t)/2
                        ratio=line.start_ratio+r*(line.end_ratio-line.start_ratio)
                        u=_member_translation(deformed_fe,ld.member_id,ratio,cname)
                        intensity=(1-r)*wa+r*wb
                        M_shift+=factor*0.5*w*m.length_m*(line.end_ratio-line.start_ratio)*np.cross(u,intensity)
        if model.metadata.get("include_self_weight",True):
            has_hydro=any("H" in l.actions_by_case for l in (*model.interface_loads,*model.member_line_loads))
            factor=factors.get("D",0.)+(factors.get("H",0.) if has_hydro else 0.)
            for member in model.members:
                sec=sections[member.section]
                f=np.array([0.,-factor*sec.mass_kg_m*model.analysis.gravity_m_s2*member.length_m/1000,0.])
                a=np.array([member.xi_m,member.yi_m,member.zi_m])
                b=np.array([member.xj_m,member.yj_m,member.zj_m])
                M+=np.cross((a+b)/2,f);F+=f
                applied+=np.linalg.norm(f);applied_moment+=np.linalg.norm(np.cross((a+b)/2,f))
                if deformed_fe is not None and np.any(f):
                    fe_member=deformed_fe.members[member.id]
                    if gravity_uses_distributed(fe_member,member.pinned) and any(
                        any(sub.Releases) for sub in fe_member.sub_members.values()):
                        withheld_field.add(member.id)
                    M_shift+=np.cross(_gravity_translation(deformed_fe,member.id,member.pinned,cname),f)
        for s in model.supports:
            r=reactions[s.port_id]
            all_cases={**r["ULS_combos"],**r["SLS_combos"]}
            rx=all_cases[cname]
            f=np.array([rx[k] for k in ("Fx_kn","Fy_kn","Fz_kn")])
            m=np.array([rx[k] for k in ("Mx_knm","My_knm","Mz_knm")])
            F+=f;M+=m+np.cross(s.xyz_m,f)
            if deformed_fe is not None:
                M_shift+=np.cross(_node_translation(deformed_fe,s.port_id,cname),f)
        M_reference=M.copy()
        M+=M_shift
        eF=float(np.linalg.norm(F));eM=float(np.linalg.norm(M))
        receipt[cname]={"force_residual_kn":F.tolist(),"moment_residual_knm":M.tolist(),
            "force_norm_kn":eF,"moment_norm_knm":eM,
            "status":"PASS" if eF<=1e-7*max(1.,applied) and eM<=1e-7*max(1.,applied_moment) else "FAIL"}
        if deformed_fe is not None:
            receipt[cname].update({
                "equilibrium_basis": "displaced_geometry_dead_loads_small_rotation",
                "reference_moment_residual_knm": M_reference.tolist(),
                "displacement_moment_shift_knm": M_shift.tolist(),
                "force_tolerance_kn": 1e-7*max(1.,applied),
                "moment_tolerance_knm": 1e-7*max(1.,applied_moment),
                "displacement_field_basis":"authoritative solved endpoints; conforming discrete P-Delta interpolation for rigid member interior",
            })
            if withheld_field:
                # Force closure is independent of displacement recovery. The
                # approximate displaced moment residual remains available,
                # but cannot prove either physical balance or imbalance.
                e=receipt[cname]
                e["unverified_released_member_fields"]=sorted(withheld_field)
                e["force_status"]="PASS" if eF<=e["force_tolerance_kn"] else "FAIL"
                e["moment_status"]="NOT_EVALUATED"
                e["diagnostic_moment_status"]="PASS" if eM<=e["moment_tolerance_knm"] else "FAIL"
                e["diagnostic_moment_exceeds_tolerance"]=bool(eM>e["moment_tolerance_knm"])
                e["reason"]="Displaced load field on released member is unverified; moment residual is diagnostic only."
                e["status"]="FAIL" if e["force_status"]=="FAIL" else "NOT_EVALUATED"
    return receipt
