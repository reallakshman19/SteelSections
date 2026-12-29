"""Independent vertical and biaxial sleeper design: ground_winkler_rc, pedestal_rc, and pedestal_steel.

Separates pipe interface semantics (shoe without friction double-counting, guide, stop, anchor)
and uses non-blended BS 8110 / EN 1992-1-1 (RC) or BS 5950 / EN 1993-1-1 (steel) member checks.
"""
from __future__ import annotations

import math
from typing import Any
import numpy as np

from core.bs8110_footing import _vc_bs8110
from core.bs5950_check import evaluate_member_combos_bs5950
from core.eurocode_check import evaluate_member_combos_ec3
from core.foundation_detail import flexure
from core.workbench_actions import ACTIONS, actions_at_target


def simple_span_demands(L, points, w, couples=()):
    """Simply supported, downward-positive forces and signed couples about +section z."""
    R2 = (sum(p*x for x,p in points) + w*L*L/2. - sum(c for _,c in couples))/L
    R1 = sum(p for _,p in points) + w*L - R2
    stations = sorted({0., L, *(x for x,_ in points), *(x for x,_ in couples)})
    candidates = set(stations)
    for a,b in zip(stations,stations[1:]):
        if w:
            x = (R1 - sum(p for t,p in points if t<=a))/w
            if a<x<b:
                candidates.add(x)

    def moment(x, right=False):
        return R1*x - w*x*x/2. - sum(p*(x-t) for t,p in points if t<x) - sum(
            c for t,c in couples if t<x or (right and t==x)
        )

    vals = [moment(x,side) for x in sorted(candidates) for side in (False,True)]
    shears = [R1-w*x-sum(p for t,p in points if t<x or (side and t==x))
              for x in stations for side in (False,True)]
    return {
        "left_reaction_kn":R1,"right_reaction_kn":R2,
        "moment_max_knm":max(vals),"moment_min_knm":min(vals),
        "max_abs_moment_knm":max(map(abs,vals)), "max_abs_shear_kn":max(map(abs,shears)),
        "force_residual_kn":R1+R2-sum(p for _,p in points)-w*L,
        "moment_residual_knm":R2*L-sum(p*x for x,p in points)-w*L*L/2.+sum(c for _,c in couples),
        "moment_quarters_knm":[moment(x*L, x < 1.) for x in (0.,.25,.5,.75,1.)],
    }


def axial_torsion_demands(L, points, mode):
    """Prismatic linear EA or Saint-Venant GJ, no warping/cracked-section model.
    Reactions are signed in the applied direction, cut values positive in tension
    (axial) or +local x torque on the left segment's right face.
    """
    active=any(abs(v)>1e-9 for _,v in points)
    if mode not in {"left","right","both","none"}:
        raise ValueError("Invalid axial/torsional restraint")
    if mode=="none":
        return {"status":"NOT_EVALUATED" if active else "NOT_REQUIRED",
                "reactions":None,"cut_values":None,"max_positive":None,
                "max_negative":None,"max_abs":None,"force_or_torque_residual":None}
    total=sum(v for _,v in points)
    left=(-total if mode=="left" else 0. if mode=="right"
          else -sum(v*(L-x)/L for x,v in points))
    right=-total-left
    stations=sorted({0.,L,*(x for x,_ in points)})
    cuts=[{"x_m":a,"to_m":b,"value":-left-sum(v for x,v in points if x<=a)}
          for a,b in zip(stations,stations[1:])]
    m=max([0.,*(c["value"] for c in cuts)])
    n=min([0.,*(c["value"] for c in cuts)])
    return {"status":"DEMAND_EVALUATED","reactions":[left,right],"cut_values":cuts,
            "max_positive":m,"max_negative":n,"max_abs":max(m,-n),
            "force_or_torque_residual":left+right+total,
            "integrated_cut":sum((c["to_m"]-c["x_m"])*c["value"] for c in cuts),
            "basis":"uniform EA/GJ, rigid indicated endpoint(s); warping and cracked-section stiffness not established"}


def winkler_demands(
    L: float,
    EI: float,
    width: float,
    k: float,
    points: list[tuple[float, float]],
    w: float,
    divisions: int,
    couples: tuple[tuple[float,float], ...] | list[tuple[float,float]] = (),
) -> dict[str, Any]:
    """Euler-Bernoulli beam on compression-only tributary springs. Downward displacement positive."""
    xs = np.array(sorted({*(float(x) for x in np.linspace(0.0,L,divisions+1)),*(x for x,_ in points),*(x for x,_ in couples)}))
    xs = np.array([x for i, x in enumerate(xs) if i == 0 or x - xs[i - 1] > 1e-10 * L])
    n = len(xs)
    K = np.zeros((2 * n, 2 * n))
    P = np.zeros(2 * n)
    trib = np.zeros(n)
    elements = []
    for i, h in enumerate(np.diff(xs)):
        a = np.array([2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3])
        ke = EI / (h ** 3) * np.array([
            [12.0, 6.0 * h, -12.0, 6.0 * h],
            [6.0 * h, 4.0 * h * h, -6.0 * h, 2.0 * h * h],
            [-12.0, -6.0 * h, 12.0, -6.0 * h],
            [6.0 * h, 2.0 * h * h, -6.0 * h, 4.0 * h * h],
        ])
        pe = w * h * np.array([0.5, h / 12.0, 0.5, -h / 12.0])
        K[np.ix_(a, a)] += ke
        P[a] += pe
        trib[i : i + 2] += h / 2.0
        elements.append((a, ke, pe))
    for x, p in points:
        P[2 * int(np.argmin(np.abs(xs - x)))] += p
    for x, c in couples:
        # Positive physical rotation about +local z decreases downward slope.
        P[2 * int(np.argmin(np.abs(xs - x))) + 1] -= c
    springs = k * width * trib
    active = np.ones(n, dtype=bool)
    seen: set[tuple[bool, ...]] = set()
    for _ in range(2 * n + 10):
        key = tuple(active)
        if key in seen or active.sum() < 2:
            raise ValueError("Unilateral soil contact did not converge")
        seen.add(key)
        ka = K.copy()
        ka[2 * np.arange(n), 2 * np.arange(n)] += springs * active
        u = np.linalg.solve(ka, P)
        new = u[::2] >= -1e-10
        if np.array_equal(new, active):
            break
        active = new
    else:
        raise ValueError("Unilateral soil contact did not converge")

    R = np.maximum(u[::2], 0.0) * springs
    if abs(float(sum(R)) - float(sum(P[::2]))) > 1e-6 * max(1.0, float(sum(abs(P[::2])))):
        raise ValueError("Sleeper vertical equilibrium failure")
    mr = abs(float(R @ xs) - sum(p*x for x,p in points) - w*L*L/2. + sum(c for _,c in couples))
    if mr > 1e-6 * max(1.0, float(abs(R) @ xs)):
        raise ValueError("Sleeper moment equilibrium failure")
    end = [ke @ u[a] - pe for a, ke, pe in elements]
    return {
        "max_pressure_kpa": float(max(R / (width * trib))),
        "max_displacement_m": float(max(u[::2])),
        "max_abs_moment_knm": max(float(max(abs(e[1::2]))) for e in end),
        "moment_min_knm": min(float(min(-e[1],e[3])) for e in end),
        "moment_max_knm": max(float(max(-e[1],e[3])) for e in end),
        "max_abs_shear_kn": max(float(max(abs(e[::2]))) + abs(w) * float(h) / 2.0 for e, h in zip(end, np.diff(xs))),
        "force_residual_kn": float(abs(sum(R) - sum(P[::2]))),
        "moment_residual_knm": mr,
        "contact_nodes": int(np.count_nonzero(R > 0)),
        "mesh_segments": len(xs) - 1,
    }


def _extract_interface_actions(load: Any, factors: dict[str, float]) -> tuple[dict[str, float], str, list[str]]:
    """Accumulate factored load actions with shoe friction handled without double-counting."""
    a = {k: 0.0 for k in ("FX", "FY", "FZ", "MX", "MY", "MZ")}
    for case, factor in factors.items():
        for k, v in actions_at_target(load, case).items():
            a[k] += factor * v

    notes: list[str] = []
    fric_mode = "not_applicable"
    kind = str(getattr(load, "interface_kind", "shoe"))
    mu = getattr(load, "friction_mu", None)
    if kind == "shoe":
        if mu is not None:
            n_down = max(0.0, -a["FY"])
            h_explicit = math.hypot(a["FX"], a["FZ"])
            fric_mode = "friction_limit_only_no_direction" if h_explicit<=1e-9 else "explicit_actions_not_double_counted"
            if h_explicit > float(mu)*n_down+1e-6:
                notes.append(f"SHOE_LATERAL_EXCEEDS_MU: |H|={h_explicit:.2f} > mu*N={float(mu)*n_down:.2f} kN on {load.id}")
        if a["FY"] > 1e-8:
            notes.append(f"SHOE_UPLIFT: Unanchored shoe {load.id} has uplift FY={a['FY']:.2f} kN")
    elif kind == "guide":
        if math.hypot(a["FX"],a["FZ"]) > 1e-6:
            notes.append(f"GUIDE_DIRECTION_UNVERIFIED: pipe guide axis is unspecified on {load.id}")
    elif kind == "anchor":
        fric_mode = "anchored_6dof"
    elif kind == "stop":
        fric_mode = "axial_stop"
    return a, fric_mode, notes


def _rc_sleeper_capacity(
    b_m,h_m,cover_mm,fcu_mpa,fy_mpa,mu_vert_knm,vu_vert_kn,
    mu_lat_knm,vu_lat_kn,code_basis,rebar_layout=None,*,signed_demands=None,lateral_qualified=True,
):
    """Separate faces and effective depths; missing bars are not resistance."""
    ec = code_basis=="EUROCODE_EN1993_EN1992"
    if not ec and code_basis!="BS5950_BS8110_LEGACY":
        return {"code_basis":code_basis,"status":"NOT_EVALUATED","reason":"Unsupported reinforcement design basis"}
    b,h = 1000.*b_m,1000.*h_m
    fyd=(fy_mpa/1.15) if ec else .87*fy_mpa
    fck=.8*fcu_mpa
    fcd=.85*fck/1.5
    # Legacy bar layout is a positive vertical bending tension-face record only.
    layout=rebar_layout or {}
    faces=dict(layout.get("faces") or {})
    if {"bar_mm","n_bars_tension"}<=set(layout):
        faces.setdefault("bottom",{"bar_mm":layout["bar_mm"],"count":layout["n_bars_tension"]})
    demands = signed_demands or {"bottom":max(0.,mu_vert_knm),"top":max(0.,-mu_vert_knm),
                                 "side_positive":max(0.,mu_lat_knm),"side_negative":max(0.,-mu_lat_knm)}
    records={}
    for face,v in demands.items():
        is_side=face.startswith("side_")
        if is_side and not lateral_qualified:
            records[face]={"demand_knm":None,"effective_depth_mm":None,"As_req_mm2":None,
                           "As_prov_mm2":None,"upper_capacity_knm":None,"utilization":None,
                           "status":"NOT_EVALUATED","reason":"Transverse load path is not qualified"}
            continue
        width,depth=(h,b) if is_side else (b,h)
        sr=faces.get(face)
        if sr is not None:
            bar=float(sr["bar_mm"])
            n=float(sr["count"])
            cover=float(sr.get("cover_mm",cover_mm))
            if (not all(math.isfinite(x) for x in (bar,n,cover)) or bar<=0 or n<0 or not n.is_integer() or cover<0):
                raise ValueError(f"Invalid {face} reinforcement")
            area=n*math.pi*bar**2/4.
        else:
            bar=0.
            cover=cover_mm
            area=None
        d=depth-cover-bar/2.
        if d <= 0:
            raise ValueError(f"Cover exceeds RC sleeper {face} effective depth")
        moment=max(0.,float(v))
        if ec:
            k=moment*1e6/(width*d*d*fck)
            klim=.167
            ratio=min(.95,.5+math.sqrt(max(.25-moment*1e6/(1.134*width*d*d*fcd),0.)))
            fctm=.30*fck**(2./3.)
            as_req=max(.26*fctm/fy_mpa*width*d,.0013*width*d,moment*1e6/(fyd*ratio*d))
        else:
            per_m,k=flexure(moment/(width/1000.),d,depth,fcu_mpa,fy_mpa)
            as_req=per_m*width/1000.
            klim=.156
        upper=None if area is None else area*fyd*d/1e6
        ur=None if area is None or area==0 else max(k/klim,as_req/area)
        fail = k>klim or (moment>1e-9 and upper is not None and (moment>upper or (ur is not None and ur>1.)))
        covered = moment<=1e-9 or area is not None
        records[face]={"demand_knm":moment,"effective_depth_mm":d,"As_req_mm2":as_req,
                       "As_prov_mm2":area,"upper_capacity_knm":upper,"utilization":ur,
                       "status":"FAIL" if fail else "REVIEW" if covered else "NOT_EVALUATED"}
    # Shear resistance depends on tension steel; require the relevant provided mat.
    # For mixed moment sign use the lesser active mat. Without it report demand only.
    shear={}
    for name,force,candidates,width in (("vertical",vu_vert_kn,("bottom","top"),b),
                                         ("lateral",vu_lat_kn,("side_positive","side_negative"),h)):
        if name=="lateral" and not lateral_qualified:
            shear[name]={"demand_mpa":None,"utilization":None,"status":"NOT_EVALUATED",
                         "reason":"Transverse load path is not qualified"}
            continue
        active=[records[x] for x in candidates if records[x]["demand_knm"]>1e-9]
        selected=min(active,key=lambda q:(q["As_prov_mm2"] is not None,q["As_prov_mm2"] or 0.)) if active else records[candidates[0]]
        d=selected["effective_depth_mm"]
        area=selected["As_prov_mm2"]
        demand=abs(force)*1000./(width*d)
        ur=None
        if demand>1e-9 and area is not None:
            if ec:
                k=min(2.,1.+math.sqrt(200./d))
                rho=min(area/(width*d),.02)
                cap=max(.12*k*(100.*rho*fck)**(1./3.),.035*k**1.5*math.sqrt(fck))
            else:
                cap=_vc_bs8110(min(area,selected["As_req_mm2"])/(width/1000.),d,fcu_mpa)
            ur=demand/cap if cap>0. else None
        shear[name]={"demand_mpa":demand,"utilization":ur,
                     "status":"FAIL" if ur is not None and ur>1. else
                              "NOT_EVALUATED" if demand>1e-9 and ur is None else "REVIEW"}
    statuses={x["status"] for x in [*records.values(),*shear.values()]}
    return {
        "code_basis":code_basis,
        "basis":"EN 1992-1-1 section screen" if ec else "BS 8110-1 section screen",
        "faces":records,"shear_directions":shear,
        "biaxial_interaction_status":"NOT_EVALUATED" if not lateral_qualified or (mu_vert_knm and mu_lat_knm) else "NOT_REQUIRED",
        "flexure_ur":max((x["utilization"] for x in records.values() if x["utilization"] is not None),default=None),
        "shear_ur":max((x["utilization"] for x in shear.values() if x["utilization"] is not None),default=None),
        "As_req_mm2":records["bottom"]["As_req_mm2"],"As_prov_mm2":records["bottom"]["As_prov_mm2"],
        "v_vert_mpa":shear["vertical"]["demand_mpa"],
        "status":"FAIL" if "FAIL" in statuses else "NOT_EVALUATED"
                 if "NOT_EVALUATED" in statuses or (mu_vert_knm and mu_lat_knm) else "REVIEW",
    }


def sleeper_screen(
    s: Any,
    loads: list[Any],
    uls: dict[str, dict[str, float]],
    sls: dict[str, dict[str, float]],
    sections: dict[str, Any],
    cfg: Any,
    *,
    coupled: bool = False,
    include_self_weight: bool = True,
    code_basis: str = "BS5950_BS8110_LEGACY",
    grade: str = "S275",
    soil_solve=None,
) -> dict[str, Any]:
    if code_basis not in {"BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992"}:
        return {"status":"NOT_EVALUATED","reason":f"Unsupported sleeper code basis: {code_basis}","code_basis":code_basis}
    if coupled:
        return {"status": "NOT_EVALUATED", "reason": "Coupled structural sleeper needs compatible FE connection and soil model"}
    if not loads:
        return {"status": "NOT_EVALUATED", "reason": "No explicit sleeper interface loads"}

    # This screen can be called directly, bypassing canonical model validation.
    # Never drop an unknown component even when its action case is not factored.
    for load in loads:
        for case, actions in load.actions_by_case.items():
            invalid=[repr(key) for key in actions if key not in ACTIONS]
            if invalid:
                return {"status":"NOT_EVALUATED","code_basis":code_basis,
                        "reason":f"Invalid sleeper action component(s) on {load.id}/{case}: {', '.join(invalid)}"}

    L = math.dist(s.p1_xyz_m, s.p2_xyz_m)
    if L <= 0. or abs(s.p1_xyz_m[1] - s.p2_xyz_m[1]) > 1e-6:
        return {"status": "NOT_EVALUATED", "reason": "Vertical sleeper screen requires horizontal span"}

    if s.sleeper_type == "pedestal_steel":
        if s.section not in sections:
            return {"status": "NOT_EVALUATED", "reason": "Select catalogue steel section"}
        sec = sections[s.section]
        w = sec.mass_kg_m * cfg.gravity_m_s2 / 1000.0
        EI = cfg.elastic_modulus_mpa * 1000.0 * sec.Ixx
    else:
        if s.concrete_E_mpa is None or s.unit_weight_kn_m3 is None:
            return {"status": "NOT_EVALUATED", "reason": "Explicit concrete elastic modulus and unit weight required"}
        EI = s.concrete_E_mpa * 1000.0 * s.width_m * (s.depth_m ** 3) / 12.0
        w = s.unit_weight_kn_m3 * s.width_m * s.depth_m

    if s.sleeper_type != "ground_winkler_rc" and (
        len(s.pedestal_stations_m) != 2 or abs(min(s.pedestal_stations_m)) > 1e-6 or abs(max(s.pedestal_stations_m) - L) > 1e-6
    ):
        return {"status": "NOT_EVALUATED", "reason": "Discrete screen requires two endpoint pedestals; overhangs/multispan not qualified"}
    if s.sleeper_type == "ground_winkler_rc" and s.soil_k_kn_m3 is None:
        return {"status": "NOT_EVALUATED", "reason": "Explicit Winkler modulus required"}

    ex = ((s.p2_xyz_m[0]-s.p1_xyz_m[0])/L,0.,(s.p2_xyz_m[2]-s.p1_xyz_m[2])/L)
    ez = (-ex[2],0.,ex[0])
    cases: dict[str, Any] = {}
    steel_combo_forces: dict[str, dict[str, float]] = {}
    max_rc_flex_ur = None
    max_rc_shear_ur = None
    max_sliding_ur = None

    for state, names in (("ULS", uls), ("SLS", sls)):
        for name, factors in names.items():
            pts_v: list[tuple[float, float]] = []
            pts_lat_z = []
            vertical_couples, lateral_couples = [], []
            axial_actions, torque_actions = [], []
            fric_modes: list[str] = []
            combo_notes: list[str] = []
            for l in loads:
                a, fm, notes = _extract_interface_actions(l, factors)
                fric_modes.append(fm)
                combo_notes.extend(notes)
                loc = L*l.station_ratio
                pts_v.append((loc,-a["FY"]))
                pts_lat_z.append((loc,a["FX"]*ez[0]+a["FZ"]*ez[2]))
                axial_actions.append((loc,a["FX"]*ex[0]+a["FZ"]*ex[2]))
                torque_actions.append((loc,a["MX"]*ex[0]+a["MZ"]*ex[2]))
                vertical_couples.append((loc,a["MX"]*ez[0]+a["MZ"]*ez[2]))
                lateral_couples.append((loc,a["MY"]))
            has_axial = any(abs(x)>1e-9 for _,x in axial_actions)
            has_torsion = any(abs(x)>1e-9 for _,x in torque_actions)
            has_lateral = any(abs(x)>1e-9 for _,x in [*pts_lat_z,*lateral_couples])
            incomplete = any("GUIDE_DIRECTION_UNVERIFIED" in n for n in combo_notes)
            pr=getattr(s,"pedestal_restraints",None)
            axial_mode=pr["axial"] if pr is not None else "none"
            torsion_mode=pr["torsion"] if pr is not None else "none"
            ax=axial_torsion_demands(L,axial_actions,axial_mode)
            tx=axial_torsion_demands(L,torque_actions,torsion_mode)
            missing_ax=has_axial and ax["status"]!="DEMAND_EVALUATED"
            missing_tx=has_torsion and tx["status"]!="DEMAND_EVALUATED"
            incomplete |= missing_ax or missing_tx
            if missing_ax or missing_tx:
                combo_notes.append("AXIAL_TORSIONAL_RESTRAINT_UNQUALIFIED: loaded direction lacks explicit endpoint restraint")
            if has_torsion:
                incomplete=True
                combo_notes.append("TORSION_RESISTANCE_UNQUALIFIED: warping/RC cracking and connection restraint require verification")
            if has_axial and s.sleeper_type!="pedestal_steel":
                incomplete=True
                combo_notes.append("RC_AXIAL_INTERACTION_NOT_EVALUATED")
            if s.sleeper_type=="ground_winkler_rc":
                incomplete |= has_axial or has_torsion

            weight = w * (factors.get("D", 0.0) + factors.get("H", 0.0)) if include_self_weight else 0.0
            try:
                if s.sleeper_type == "ground_winkler_rc":
                    if soil_solve is None:
                        coarse = winkler_demands(L, EI, s.width_m, s.soil_k_kn_m3, pts_v, weight, 32, vertical_couples)
                        r = winkler_demands(L, EI, s.width_m, s.soil_k_kn_m3, pts_v, weight, 64, vertical_couples)
                    else:
                        from core.workbench_rust_soil import winkler_demands as rust_winkler
                        coarse = rust_winkler(soil_solve, s, L, EI, pts_v, weight, 32, vertical_couples)
                        r = rust_winkler(soil_solve, s, L, EI, pts_v, weight, 64, vertical_couples)
                    r["pressure_refinement_pct"] = 100.0 * abs(r["max_pressure_kpa"] - coarse["max_pressure_kpa"]) / max(r["max_pressure_kpa"], 1e-12)
                    r["bearing_ur_sls"] = r["max_pressure_kpa"] / s.q_allow_kpa if s.q_allow_kpa is not None and state == "SLS" else None
                    r["settlement_m"] = r["max_displacement_m"]

                    r["lateral_moment_knm"] = None
                    r["lateral_shear_kn"] = None
                    if has_lateral:
                        incomplete = True
                        combo_notes.append("GROUND_LATERAL_NOT_EVALUATED: no soil lateral load-path model")
                    p_total_down = sum(p for _,p in pts_v)+weight*L
                    h_total = math.hypot(sum(p for _,p in axial_actions),sum(p for _,p in pts_lat_z))
                    cap = None if s.mu_soil is None else s.mu_soil * max(0.,p_total_down)
                    sliding_ur = h_total/cap if cap is not None and cap>0. else None
                    zero_fail = cap == 0. and h_total>1e-8
                    r["sliding_ur"] = sliding_ur
                    r["sliding_status"] = ("FAIL_ZERO_CAPACITY" if zero_fail else
                                           "NOT_EVALUATED" if cap is None else
                                           "FAIL" if sliding_ur is not None and sliding_ur>1. else "REVIEW")
                    incomplete = incomplete or (cap is None and h_total>1e-8)
                    if sliding_ur is not None:
                        max_sliding_ur = max(max_sliding_ur or 0.,sliding_ur)
                    fail = zero_fail or (r["bearing_ur_sls"] is not None and r["bearing_ur_sls"]>1.) or (sliding_ur is not None and sliding_ur>1.)
                else:
                    r = simple_span_demands(L,pts_v,weight,vertical_couples)
                    lateral = simple_span_demands(L,pts_lat_z,0.,lateral_couples)
                    lateral_known=pr is not None and pr["transverse"]=="both"
                    missing_lat=has_lateral and not lateral_known
                    if has_lateral and not lateral_known:
                        incomplete=True
                        combo_notes.append("TRANSVERSE_RESTRAINT_UNQUALIFIED: lateral numbers assume simple endpoint restraints; not a confirmed path")
                    r.update(lateral_restraint_basis="explicit bilateral pins" if lateral_known else "no transverse action" if not has_lateral else "unverified two-pin reference",
                             lateral_force_residual_kn=lateral["force_residual_kn"],
                             lateral_moment_residual_knm=lateral["moment_residual_knm"],
                             lateral_moment_knm=lateral["max_abs_moment_knm"],
                             lateral_moment_max_knm=lateral["moment_max_knm"],
                             lateral_moment_min_knm=lateral["moment_min_knm"],
                             lateral_shear_kn=lateral["max_abs_shear_kn"],
                             lateral_reactions_kn=[-lateral["left_reaction_kn"],-lateral["right_reaction_kn"]],
                             axial_demand_kn=abs(sum(v for _,v in axial_actions)),sliding_ur=None)
                    if missing_lat:
                        r["unrestrained_lateral_reference"]=lateral
                        for k in ("lateral_moment_knm","lateral_moment_max_knm","lateral_moment_min_knm",
                                  "lateral_shear_kn","lateral_reactions_kn","lateral_force_residual_kn","lateral_moment_residual_knm"):
                            r[k]=None
                        r["lateral_restraint_basis"]=("missing explicit transverse restraints; no transverse solution"
                                                     if pr is None else "explicitly unrestrained; no transverse solution")
                    # Pipe-to-sleeper anchor does not tie the sleeper to its pedestals.
                    fail = min(r["left_reaction_kn"],r["right_reaction_kn"]) < -1e-8
                    if fail:
                        combo_notes.append("PEDESTAL_UPLIFT: discrete support would require hold-down")

                r["axial_path"]=ax
                r["torsion_path"]=tx
                if s.sleeper_type!="ground_winkler_rc":
                    resolved = not (missing_ax or missing_tx or (has_lateral and not lateral_known))
                    r["restraint_equilibrium"]={
                        "status":"PASS" if resolved and all(abs(v)<=1e-8 for v in (
                            r["force_residual_kn"],r["moment_residual_knm"],r["lateral_force_residual_kn"] or 0.,
                            r["lateral_moment_residual_knm"] or 0.,ax["force_or_torque_residual"] or 0.,
                            tx["force_or_torque_residual"] or 0.)) else "FAIL" if resolved else "NOT_EVALUATED",
                        "vertical_force_kn":r["force_residual_kn"],"vertical_moment_knm":r["moment_residual_knm"],
                        "transverse_force_kn":r["lateral_force_residual_kn"] if lateral_known else None,
                        "transverse_moment_knm":r["lateral_moment_residual_knm"] if lateral_known else None,
                        "axial_force_kn":ax["force_or_torque_residual"],
                        "torsion_knm":tx["force_or_torque_residual"]}
                    fail |= r["restraint_equilibrium"]["status"]=="FAIL"
                if state == "ULS":
                    if s.sleeper_type == "pedestal_steel" and not (missing_ax or missing_tx or missing_lat):
                        m_maj = r["max_abs_moment_knm"]
                        v_maj = r["max_abs_shear_kn"]
                        m_min = r["lateral_moment_knm"]
                        v_min = r["lateral_shear_kn"]
                        steel_combo_forces[name] = {
                            "Mx_knm": m_maj, "My_knm": m_min,
                            "Vy_kn": v_maj, "Vz_kn": v_min,
                            "F_comp_kn":-(ax["max_negative"] or 0.),"F_tens_kn":ax["max_positive"] or 0.,"T_knm":tx["max_abs"] or 0.,
                            **dict(zip(("m_start","m_q2","m_q3","m_q4","m_end"),r["moment_quarters_knm"])),
                        }
                    elif s.sleeper_type != "pedestal_steel":
                        rc = _rc_sleeper_capacity(
                            s.width_m, s.depth_m, s.cover_mm, s.fcu_mpa, s.fy_mpa,
                            r["max_abs_moment_knm"], r["max_abs_shear_kn"],
                            r["lateral_moment_knm"] or 0., r["lateral_shear_kn"] or 0.,
                            code_basis, getattr(s, "rebar_layout", None),
                            lateral_qualified=(not has_lateral or
                                (s.sleeper_type!="ground_winkler_rc" and lateral_known)),
                            signed_demands={
                                "bottom":max(0.,r["moment_max_knm"]),"top":max(0.,-r["moment_min_knm"]),
                                "side_positive":max(0.,r.get("lateral_moment_max_knm") or 0.),
                                "side_negative":max(0.,-(r.get("lateral_moment_min_knm") or 0.)),
                            },
                        )
                        r["rc_check"] = rc
                        if rc["flexure_ur"] is not None:
                            max_rc_flex_ur = max(max_rc_flex_ur or 0., rc["flexure_ur"])
                        if rc["shear_ur"] is not None:
                            max_rc_shear_ur = max(max_rc_shear_ur or 0., rc["shear_ur"])
                        incomplete = incomplete or rc["status"]=="NOT_EVALUATED"
                        fail = fail or rc["status"]=="FAIL"

                if any("SHOE_UPLIFT" in n or "SHOE_LATERAL_EXCEEDS_MU" in n for n in combo_notes):
                    fail = True
                r.update(
                    status="FAIL" if fail else "NOT_EVALUATED" if incomplete else "REVIEW",
                    state=state,
                    friction_modes=sorted(set(fric_modes)),
                    interface_warnings=combo_notes,
                    other_actions_not_evaluated=incomplete,
                    local_axes={"axial":ex,"vertical":(0.,1.,0.),"transverse":ez},
                )
            except (ValueError, np.linalg.LinAlgError) as exc:
                r = {"status": "NOT_EVALUATED", "reason": str(exc), "state": state}

            cases[name] = r

    steel_check = None
    if s.sleeper_type == "pedestal_steel" and steel_combo_forces:
        sec = sections[s.section]
        m_data = {
            "L_m": L, "Le_x_m": L, "Le_y_m": L, "L_ltb_m": L,
            "E_mpa": cfg.elastic_modulus_mpa,
            "G_mpa": cfg.elastic_modulus_mpa / (2.0 * (1.0 + cfg.poisson_ratio)),
            "gov_combo": next(iter(steel_combo_forces)),
            "combo_forces": steel_combo_forces,
            "Mx_knm": max(v["Mx_knm"] for v in steel_combo_forces.values()),
            "My_knm": max(v["My_knm"] for v in steel_combo_forces.values()),
            "Vy_kn": max(v["Vy_kn"] for v in steel_combo_forces.values()),
            "Vz_kn": max(v["Vz_kn"] for v in steel_combo_forces.values()),
            "F_comp_kn": max(v["F_comp_kn"] for v in steel_combo_forces.values()),
            "F_tens_kn": max(v["F_tens_kn"] for v in steel_combo_forces.values()),
            "T_knm": max(v["T_knm"] for v in steel_combo_forces.values()),
        }
        steel_check = (
            evaluate_member_combos_ec3(sec, m_data, grade)
            if code_basis == "EUROCODE_EN1993_EN1992"
            else evaluate_member_combos_bs5950(sec, m_data, grade)
        )
        check_fn=evaluate_member_combos_ec3 if code_basis=="EUROCODE_EN1993_EN1992" else evaluate_member_combos_bs5950
        for nm,dem in steel_combo_forces.items():
            single=check_fn(sec,{**m_data,"combo_forces":{nm:dem},"gov_combo":nm},grade)
            cases[nm]["steel_screen"]={"status":single["Status"],"gov_ur":single["Gov. UR"],"input_envelope":dem}
            if single.get("Status")=="FAIL":
                cases[nm]["status"]="FAIL"

    overall_fail = any(c.get("status") == "FAIL" for c in cases.values()) or (steel_check is not None and steel_check.get("Status") == "FAIL")
    return {
        "status": "FAIL" if overall_fail else "NOT_EVALUATED" if any(c.get("status")=="NOT_EVALUATED" for c in cases.values()) else "REVIEW",
        "code_basis": code_basis,
        "basis": f"{s.sleeper_type} decoupled biaxial bending, shear, interface semantics, and non-blended {code_basis} check; no coupled soil-structure frame feedback",
        "cases": cases,
        "steel_design": steel_check,
        "steel_design_basis":"screened combinations only; conservative independent component envelopes; no unverified transverse reference in design and torsional resistance not qualified",
        "summary_urs": {
            "rc_flexure_ur": max_rc_flex_ur if s.sleeper_type != "pedestal_steel" else None,
            "rc_shear_ur": max_rc_shear_ur if s.sleeper_type != "pedestal_steel" else None,
            "sliding_ur": max_sliding_ur if s.sleeper_type == "ground_winkler_rc" and s.mu_soil is not None else None,
            "steel_ur": steel_check.get("Gov. UR") if steel_check else None,
        },
    }
