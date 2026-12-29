"""Strict workbench-v2 solve semantics; draft data may remain incomplete."""
from __future__ import annotations
import math

DOFS=("DX","DY","DZ","RX","RY","RZ")
ACTIONS=("FX","FY","FZ","MX","MY","MZ")
CONNECTIONS={"welded_moment","bolted_endplate","pinned","rigid","major_pin","biaxial_pin","free","semi_rigid","pinned_gusset","uxml_unresolved"}
ROLE_SET={"column","post","hanger","beam","girder","brace","sleeper","tie"}


def finite(x):
    return type(x) in (int,float) and math.isfinite(x)


def vector(v,n):
    return isinstance(v,(list,tuple)) and len(v)==n and all(finite(x) for x in v)


def flags(v):
    return isinstance(v,(list,tuple)) and len(v)==6 and all(type(x) is bool for x in v)


def validate_contract(model):
    """Collect invalid inputs, distinct from unresolved site-design inputs."""
    errors=[]
    def check(cond, msg):
        if not cond: errors.append(msg)
    def unique(items, kind):
        names=[x.id for x in items]
        check(all(isinstance(i,str) and bool(i.strip()) for i in names),f"{kind}: empty ID")
        check(len(names)==len(set(names)),f"{kind}: duplicate ID")
        return {x.id:x for x in items}
    # Direct component/API callers must uphold the same explicit port intent
    # as the full solve gate. Keep its public list-of-errors contract.
    from core.workbench_schema import validate_port_intent
    try:
        validate_port_intent(model)
    except (ValueError, TypeError) as exc:
        errors.append(str(exc))
    ports=unique(model.joint_ports,"JointPort")
    members=unique(model.members,"PhysicalMember")
    supports=unique(model.supports,"SupportAssembly")
    foundations=unique(model.foundations,"FoundationSpec")
    sleepers=unique(model.sleepers,"SleeperSpec")
    arrays=unique(model.array_defs,"ArrayDef")
    unique(model.array_instances,"ArrayInstance")
    unique(model.interface_loads,"InterfaceLoad")
    unique(model.member_line_loads,"MemberLineLoad")
    check(not ({l.id for l in model.interface_loads}&{l.id for l in model.member_line_loads}),"Point and member line load IDs must be distinct")
    warn_ratio=model.metadata.get("large_translation_warning_ratio",0.05)
    check(finite(warn_ratio) and warn_ratio>0,"Invalid large_translation_warning_ratio")
    check(model.units=="kN-m-deg","Unsupported units; convert explicitly to kN-m-deg")
    check(model.axes=={"X":"transverse","Y":"vertical","Z":"longitudinal"},"Unsupported global axis convention")
    for v in (model.grid.x_stations_m,model.grid.y_elevations_m,model.grid.z_stations_m):
        check(all(finite(x) for x in v),"Nonfinite grid coordinate")
    for a in model.array_instances:
        check(a.array_def_id in arrays,f"ArrayInstance {a.id}: undeclared definition")
        check(vector(a.station_xyz_m,3),f"ArrayInstance {a.id}: invalid station")
    for p in model.joint_ports:
        check(vector(p.xyz_m,3) and vector(p.eccentric_offset_xyz_m,3),f"JointPort {p.id}: invalid vector")
        check(flags(p.releases_6dof),f"JointPort {p.id}: invalid release flags")
        # Port-level mechanics are ambiguous at a shared node. Require member-end
        # releases for supported behavior, rather than silently ignoring metadata.
        check(not any(p.releases_6dof) and not p.stiffness_6dof and not any(p.eccentric_offset_xyz_m),
              f"JointPort {p.id}: port-level releases/stiffness/offset not compiled; use supported member-end releases and explicit geometry")
        check(p.connection_kind in CONNECTIONS,f"JointPort {p.id}: unsupported connection kind")
        if p.connection_kind in {"semi_rigid","pinned","major_pin","biaxial_pin","free"}:
            connected=[m for m in model.members if p.id in (m.ni_port,m.nj_port)]
            # A named flexible joint needs an explicit mechanical idealization; a
            # shared node cannot have connection-level flexibility by label alone.
            check(bool(connected) and p.connection_kind!="semi_rigid" and any(
                any(m.releases_i if m.ni_port==p.id else m.releases_j) or m.pinned for m in connected),
                f"JointPort {p.id}: connection kind requires explicit supported member-end releases")
    for m in model.members:
        check(m.role in ROLE_SET,f"Member {m.id}: unsupported role")
        check(vector((m.xi_m,m.yi_m,m.zi_m,m.xj_m,m.yj_m,m.zj_m),6),
              f"Member {m.id}: nonfinite coordinates")
        check(flags(m.releases_i) and flags(m.releases_j),f"Member {m.id}: invalid release flags")
        check(finite(m.rotation_deg),f"Member {m.id}: invalid section rotation")
        check(not (m.releases_i[0] and m.releases_j[0]) and not (m.releases_i[3] and m.releases_j[3]),
              f"Member {m.id}: double axial/torsional release")
    seen_ports=set()
    for s in model.supports:
        check(s.port_id not in seen_ports,f"Support {s.id}: duplicate support on port")
        seen_ports.add(s.port_id)
        check(flags(s.restraint_6dof),f"Support {s.id}: invalid restraint flags")
        check(vector(s.xyz_m,3),f"Support {s.id}: invalid coordinate")
        check(s.foundation_id is None or s.foundation_id in foundations,f"Support {s.id}: unknown foundation")
        check(s.sleeper_id is None or s.sleeper_id in sleepers,f"Support {s.id}: unknown sleeper")
        k=s.spring_stiffness_6dof or {}
        for d,v in k.items():
            check(d in DOFS and finite(v) and v>0,f"Support {s.id}: invalid spring {d}")
            if d in DOFS:
                check(not s.restraint_6dof[DOFS.index(d)],f"Support {s.id}: spring conflicts with fixed {d}")
        check(set(s.spring_directions)<=set(k),f"Support {s.id}: spring direction without stiffness")
        check(all(v in (None,"+","-") for v in s.spring_directions.values()),f"Support {s.id}: invalid spring direction")
    for f in model.foundations:
        check(f.foundation_type in {"isolated","eccentric","n_column_combined","continuous_strip"},f"Foundation {f.id}: unsupported type")
        check(all(finite(x) and x>0 for x in (f.B_m,f.L_m,f.h_m,f.pedestal_m,f.pedestal_h_m,f.fcu_mpa,f.fy_mpa,f.cover_mm)),
              f"Foundation {f.id}: nonpositive geometry/material")
        check(f.pedestal_m<=min(f.B_m,f.L_m),f"Foundation {f.id}: pedestal outside pad")
        check(finite(f.overburden_m) and f.overburden_m>=0,f"Foundation {f.id}: invalid overburden")
        check(vector(f.center_xz_m,2),f"Foundation {f.id}: invalid center")
        check(len(set(f.support_ids))==len(f.support_ids),f"Foundation {f.id}: duplicate supports")
        for sid in f.support_ids:
            check(sid in supports and supports[sid].foundation_id==f.id,f"Foundation {f.id}: inconsistent support {sid}")
        for v,label in ((f.q_allow_kpa,"bearing"),(f.soil_k_kn_m3,"soil stiffness")):
            check(v is None or finite(v) and v>0,f"Foundation {f.id}: invalid {label}")
        check(f.mu_soil is None or finite(f.mu_soil) and f.mu_soil>=0,f"Foundation {f.id}: invalid friction")
    for s in model.supports:
        if s.foundation_id in foundations:
            check(s.id in foundations[s.foundation_id].support_ids,f"Support {s.id}: missing reciprocal foundation reference")
    for s in model.sleepers:
        check(s.sleeper_type in {"ground_winkler_rc","pedestal_rc","pedestal_steel"},f"Sleeper {s.id}: unsupported type")
        check(vector(s.p1_xyz_m,3) and vector(s.p2_xyz_m,3) and math.dist(s.p1_xyz_m,s.p2_xyz_m)>0,
              f"Sleeper {s.id}: invalid endpoints")
        check(all(finite(x) and x>0 for x in (s.width_m,s.depth_m,s.fcu_mpa,s.fy_mpa,s.cover_mm)),
              f"Sleeper {s.id}: nonpositive geometry/material")
        check(all(fid in foundations for fid in s.foundation_ids),f"Sleeper {s.id}: unknown foundation")
        check(all(mid in members for mid in s.coupled_tie_ids),f"Sleeper {s.id}: unknown tie")
        check(s.concrete_E_mpa is None or finite(s.concrete_E_mpa) and s.concrete_E_mpa>0,f"Sleeper {s.id}: invalid concrete modulus")
        check(s.unit_weight_kn_m3 is None or finite(s.unit_weight_kn_m3) and s.unit_weight_kn_m3>0,f"Sleeper {s.id}: invalid unit weight")
        pr=s.pedestal_restraints
        if pr is not None:
            check(s.sleeper_type in {"pedestal_rc","pedestal_steel"} and isinstance(pr,dict)
                  and set(pr)=={"axial","transverse","torsion"}
                  and all(isinstance(pr[k],str) and pr[k] in {"left","right","both","none"} for k in pr)
                  and pr["transverse"] in {"both","none"},
                  f"Sleeper {s.id}: invalid explicit pedestal restraints")
        check(s.soil_k_kn_m3 is None or finite(s.soil_k_kn_m3) and s.soil_k_kn_m3>0,f"Sleeper {s.id}: invalid soil stiffness")
        check(s.q_allow_kpa is None or finite(s.q_allow_kpa) and s.q_allow_kpa>0,f"Sleeper {s.id}: invalid bearing")
        check(s.mu_soil is None or finite(s.mu_soil) and s.mu_soil>=0,f"Sleeper {s.id}: invalid friction")
        if vector(s.p1_xyz_m,3) and vector(s.p2_xyz_m,3):
            L=math.dist(s.p1_xyz_m,s.p2_xyz_m)
            check(all(finite(x) and 0<=x<=L for x in s.pedestal_stations_m),f"Sleeper {s.id}: invalid pedestal station")
    method=str(model.metadata.get("analysis_method","linear")).lower()
    check(method in {"linear","timoshenko","p_delta","p_delta_second_order","p-delta"},f"Unsupported analysis method: {method}")
    active=set()
    for l in model.interface_loads:
        if l.target_type=="port": target=ports.get(l.target_id)
        elif l.target_type=="member": target=members.get(l.target_id)
        elif l.target_type=="sleeper": target=sleepers.get(l.target_id)
        else: target=None
        check(target is not None,f"Load {l.id}: invalid target type or reference")
        check(l.interface_kind in {"shoe","guide","stop","anchor","environmental","environmental_seismic","environmental_external"},f"Load {l.id}: unsupported interface kind")
        check(vector(l.xyz_m,3) and vector(l.eccentricity_xyz_m,3),f"Load {l.id}: invalid coordinate")
        check(l.action_reference in (None,"target","interface"),f"Load {l.id}: invalid action-reference datum")
        check(not any(l.eccentricity_xyz_m) or l.action_reference is not None,
              f"Load {l.id}: eccentric action requires explicit reference datum")
        if l.target_type in ("member","sleeper"):
            check(finite(l.station_ratio) and 0<=l.station_ratio<=1,f"Load {l.id}: station ratio must be explicit in [0,1]")
        if target is not None and vector(l.xyz_m,3):
            if l.target_type=="port": expected=target.xyz_m
            elif finite(l.station_ratio) and 0<=l.station_ratio<=1:
                if l.target_type=="member":
                    a=(target.xi_m,target.yi_m,target.zi_m);b=(target.xj_m,target.yj_m,target.zj_m)
                else: a,b=target.p1_xyz_m,target.p2_xyz_m
                expected=tuple(x+(y-x)*l.station_ratio for x,y in zip(a,b))
            else: expected=None
            if expected is not None: check(math.dist(l.xyz_m,expected)<=1e-6,f"Load {l.id}: target coordinate mismatch")
        check(l.friction_mu is None or finite(l.friction_mu) and l.friction_mu>=0,f"Load {l.id}: invalid friction")
        for c,values in l.actions_by_case.items():
            active.add(c)
            check(bool(c.strip()) and all(k in ACTIONS and finite(v) for k,v in values.items()),f"Load {l.id}: invalid action component or case")
    check("uniform_member_loads" not in model.metadata,"Obsolete draft UDL record; use canonical member_line_loads, never both")
    for l in model.member_line_loads:
        check(l.member_id in members,f"Line load {l.id}: missing member reference")
        active.update(l.actions_by_case)
    from core.workbench_actions import actions_at_target, authored_truss
    trusses = {m.id for m in model.members if authored_truss(m)}
    temperatures = model.design_opts.get("timoshenko_temperature_loads", ())
    check(isinstance(temperatures, (list, tuple)), "Member temperature loads require a list of named-case assignments")
    if isinstance(temperatures, (list, tuple)) and temperatures:
        check(method == "timoshenko" and bool(model.load_combinations),
              "Member temperature loads require Linear Timoshenko and explicit load combinations")
        fields = {"id", "member_id", "case_id", "alpha", "delta", "gradient_y", "gradient_z"}
        temperature_ids = set()
        for row in temperatures:
            if not isinstance(row, dict) or set(row) != fields or not all(
                    isinstance(row[field], str) and row[field].strip() for field in ("id", "member_id", "case_id")):
                check(False, "Invalid member temperature load assignment")
                continue
            label = f"Temperature load {row['id']}"
            check(row["id"] not in temperature_ids, f"{label}: duplicate ID")
            temperature_ids.add(row["id"])
            check(row["member_id"] in members and row["case_id"] in model.load_cases, f"{label}: choose a member and named load case")
            differences = (row["delta"], row["gradient_y"], row["gradient_z"])
            check(all(map(finite, differences)) and any(differences) and finite(row["alpha"]) and row["alpha"] > 0,
                  f"{label}: enter finite temperature changes and a positive expansion coefficient")
            check(row["member_id"] not in trusses or not any(differences[1:]),
                  f"{label}: local temperature gradients require a frame member")
            active.add(row["case_id"])
    if trusses:
        check(method in {"linear", "timoshenko"}, "Authored trusses require linear analysis and transfer member loads to their joints")
        for m in model.members:
            if m.id in trusses:
                check(m.pinned and m.role != "sleeper", f"Truss {m.id} needs the axial member release basis")
                check(not any(m.releases_i[:3] + m.releases_j[:3]), f"Truss {m.id}: translational end releases need review")
        for l in model.interface_loads:
            if l.target_type == "member" and l.target_id in trusses:
                check(not any(actions_at_target(l, c).get(key, 0) for c in l.actions_by_case for key in ("MX", "MY", "MZ")),
                      f"Truss load {l.id}: apply moments to joint ports")
    zero_cases = {case for case, row in model.load_cases.items() if row["zero"]}
    supplied = active | ({"D"} if members and model.metadata.get("include_self_weight", True) else set())
    for case in sorted(zero_cases & supplied):
        check(False, f"Explicit zero-load case {case} also has assigned loads or self-weight")
    combos=model.load_combinations
    if combos:
        check(set(combos)=={"ULS","SLS"} and all(bool(g) for g in combos.values()),"Explicit combinations need nonempty ULS and SLS")
        names=[]
        # Legacy slots preserve their implicit zero behaviour until declared.
        allowed=active | set(model.load_cases) | {"D","L","T","W","H","E"}
        pending = set(model.load_cases) - zero_cases - supplied
        for g in combos.values():
            for name, factors in g.items():
                names.append(name)
                check(bool(name.strip()) and bool(factors) and all(k in allowed and finite(v) for k,v in factors.items()),
                      f"Invalid combination {name}")
                for case in sorted(pending & {k for k, factor in factors.items() if factor != 0}):
                    check(False, f"Combination {name}: declared case {case} is waiting for loads")
        check(len(names)==len(set(names)),"Duplicate combination names")
    # Reserved PCD_ names are imported absolute concurrent pipe-action states.
    # Ordinary combinations and numerical solver defaults are untouched. A
    # balanced solve with an omitted state or two absolute states added together
    # is not a valid reviewed result.
    pipe_cases={c for c in active if c.startswith("PCD_")}
    pipe_loads=[l for l in model.interface_loads if l.id.startswith("PCD-") or any(c.startswith("PCD_") for c in l.actions_by_case)]
    if pipe_loads:
        check(bool(pipe_cases),"Pipe import: no dedicated PCD_ absolute cases remain")
        for l in pipe_loads:
            declared={c for c in l.actions_by_case if c.startswith("PCD_")}
            check(declared==pipe_cases and set(l.actions_by_case)==declared,f"Pipe import {l.id}: complete common absolute case basis required; missing is not zero; other actions need separate loads")
            check(all(set(l.actions_by_case[c])==set(ACTIONS) for c in declared),f"Pipe import {l.id}: all six concurrent signed components required")
        check(bool(combos),"Pipe import: review explicit separate ULS and SLS combinations before solving")
        if combos:
            for group in ("ULS","SLS"):
                covered=set()
                for name,factors in combos.get(group,{}).items():
                    selected={c for c in pipe_cases if finite(factors.get(c)) and factors[c]!=0}
                    check(len(selected)<=1,f"Pipe import combination {name}: do not add two absolute pipe cases")
                    if selected:
                        covered.update(selected)
                        check(all(factors[c]>0 for c in selected),f"Pipe import combination {name}: absolute source factor must be positive")
                        if model.metadata.get("include_self_weight",True):
                            gravity=[c for c in ("D","H") if finite(factors.get(c)) and factors[c]!=0 and (c=="D" or "H" in active)]
                            check(len(gravity)==1 and all(factors[c]>0 for c in gravity),
                                  f"Pipe import combination {name}: review exactly one positive steel self-weight basis D or active H")
                check(covered==pipe_cases,f"Pipe import: {group} combinations must explicitly cover every selected absolute source case")
    from core.workbench_pipe_custody import pipe_custody_errors
    errors.extend(pipe_custody_errors(model))
    # A generated environmental action must match a reviewed project receipt
    # and be covered by explicit combinations, even for direct typed callers.
    if model.metadata.get("environmental_wind_receipts") or any(l.interface_kind=="environmental" or l.id.startswith("ENVW_") or any(c.startswith("ENVW_") for c in l.actions_by_case) for l in model.interface_loads):
        from dataclasses import asdict
        from core.environmental_wind_contract import environmental_wind_errors
        errors.extend(environmental_wind_errors(asdict(model)))
    if model.metadata.get("banded_wind_receipts") or any(l.id.startswith("WBL_") for l in model.member_line_loads):
        from dataclasses import asdict
        from core.workbench_banded_wind import banded_wind_errors
        errors.extend(banded_wind_errors(asdict(model),require_combinations=True))
    if model.metadata.get("environmental_seismic_receipts") or any(l.interface_kind=="environmental_seismic" or l.id.startswith("ENVS_") or any(c.startswith("ENVS_") for c in l.actions_by_case) for l in model.interface_loads):
        from dataclasses import asdict
        from core.environmental_seismic_contract import environmental_seismic_errors
        errors.extend(environmental_seismic_errors(asdict(model)))
    if model.metadata.get("environmental_external_receipts") or model.metadata.get("environmental_external_pairings") or any(l.interface_kind=="environmental_external" or l.id.startswith("ENVR_") or any(c.startswith("ENVR_") for c in l.actions_by_case) for l in model.interface_loads):
        from dataclasses import asdict
        from core.environmental_external_contract import external_action_errors
        errors.extend(external_action_errors(asdict(model)))
    return errors
