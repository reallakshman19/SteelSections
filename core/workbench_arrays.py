"""Canonical 2D Section Array instantiation, irregular stations, override preservation, and detach."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from core.workbench_schema import (
    ArrayDef,
    ArrayInstance,
    JointPort,
    PhysicalMember,
    ProjectModel,
    SupportAssembly,
)


# Only array wire aliases: identical parametric picker names meant different shapes.
_ARRAY_ALIASES = {
    "Goalpost": "floor_goalpost", "T-Post": "floor_t_post", "Cantilever": "floor_l_frame",
    "Inverted Goalpost": "overhead_goalpost", "L-Type": "overhead_l_frame",
}
_ARRAY_ORIENTATIONS = {
    "floor_goalpost": "floor_post", "floor_t_post": "floor_post", "floor_l_frame": "floor_post",
    "wall_cantilever": "wall_bracket",
    "overhead_goalpost": "overhead_hanger", "overhead_l_frame": "overhead_hanger",
}


def _resolve_array_topology(template_id: str, *, stored_legacy: bool = False) -> str:
    if template_id in _ARRAY_ORIENTATIONS:
        return template_id
    if template_id in _ARRAY_ALIASES:
        return _ARRAY_ALIASES[template_id]
    if stored_legacy:
        # Previously generated unknown IDs used the old portal fallback.
        return "floor_goalpost"
    raise ValueError(f"Unknown array topology: {template_id!r}")


def _is_parametric_snapshot(model: ProjectModel, definition: ArrayDef) -> bool:
    if definition.parameters.get("_source_kind") == "parametric_snapshot":
        return True
    # Legacy converter used this exact pair and kept the instance tag on
    # members only. Do not infer the parametric shape from a bare alias.
    if definition.id != "ADEF-01" or definition.template_id not in _ARRAY_ALIASES:
        return False
    if not any(i.id == "ARR-01" and i.array_def_id == definition.id for i in model.array_instances):
        return False
    source = model.metadata.get("source_template_input")
    if isinstance(source, dict) and source.get("support_type") == definition.template_id:
        return True
    return (any(m.provenance.get("array_instance_id") == "ARR-01"
                and not m.provenance.get("array_def_id") for m in model.members)
            and any(p.provenance.get("template_node") == p.id
                    and p.provenance.get("support_type") == definition.template_id for p in model.joint_ports))


def _station_port_ids(model: ProjectModel, instance: ArrayInstance, definition: ArrayDef) -> set[str]:
    linked = {p.id for p in model.joint_ports if p.provenance.get("array_instance_id") == instance.id}
    if not _is_parametric_snapshot(model, definition):
        return linked
    if definition.parameters.get("_source_kind") == "parametric_snapshot":
        expected = {pid for m in model.members
                    if m.provenance.get("array_instance_id") == instance.id
                    and m.provenance.get("template_member") == m.id
                    for pid in (m.ni_port, m.nj_port)}
        if not expected <= linked:
            raise ValueError("Converted station has incomplete source port ownership; restore its source model before moving.")
        return linked
    # The old snapshot owned actual endpoint IDs, not the generic slot names.
    # Recover only source-tagged endpoints, never coordinate coincidences.
    endpoints = {pid for m in model.members if m.provenance.get("array_instance_id") == instance.id
                 and not m.provenance.get("array_def_id") for pid in (m.ni_port, m.nj_port)}
    recoverable = {p.id for p in model.joint_ports if p.id in endpoints
                   and p.provenance.get("template_node") == p.id
                   and p.provenance.get("support_type") == definition.template_id
                   and p.provenance.get("array_instance_id") in (None, instance.id)
                   and p.provenance.get("array_def_id") in (None, definition.id)}
    if not endpoints or recoverable != endpoints:
        raise ValueError("Legacy converted station ownership is incomplete; restore its source model before moving.")
    return linked | recoverable


def _coords_for_plane(plane: str, station_m: float, u: float, v: float) -> tuple[float, float, float]:
    """Map local (u, v) in array section plane onto global XYZ (Y vertical)."""
    p = plane.upper()
    if p == "XY":
        return (u, v, station_m)
    if p == "YZ":
        return (station_m, v, u)
    if p == "XZ":
        return (u, station_m, v)
    raise ValueError(f"Unsupported array plane: {plane}")


def _port_id(instance_id: str, slot: str) -> str:
    return f"{instance_id}__{slot}"


def _member_id(instance_id: str, slot: str) -> str:
    return f"{instance_id}__{slot}"


def _support_id(instance_id: str, slot: str) -> str:
    return f"{instance_id}__{slot}"


def _section_topology(template_id: str, params: dict[str, Any]) -> tuple[
    list[tuple[str, float, float, bool]],
    list[tuple[str, str, str, str, str, bool]],
]:
    """Return port slots [(slot, u, v, is_support)] and member slots [(slot, ni, nj, role, sec_key, pinned)]."""
    h = float(params.get("height_m", 2.5))
    w = float(params.get("width_m", 1.8))
    b_off = float(params.get("brace_offset_m", 0.45))
    use_brace = bool(params.get("use_knee_brace", False))
    tip = template_id

    if tip == "wall_cantilever":
        # Parametric Cantilever meaning: a single arm from the XY wall datum.
        return ([("WALL", 0.0, 0.0, True), ("TIP", w, 0.0, False)],
                [("BEAM", "WALL", "TIP", "beam", "beam_section", False)])

    if tip == "floor_l_frame":
        ports = [("BASE", 0.0, 0.0, True), ("TOP", 0.0, h, False), ("TIP", w, h, False)]
        mems = [
            ("COL", "BASE", "TOP", "column", "post_section", False),
            ("BEAM", "TOP", "TIP", "beam", "beam_section", False),
        ]
        if use_brace and 0 < b_off < min(h, w) * 0.9:
            ports.extend([("BRC_P", 0.0, h - b_off, False), ("BRC_B", b_off, h, False)])
            mems.append(("BRACE", "BRC_P", "BRC_B", "brace", "brace_section", True))
        return ports, mems

    if tip == "floor_t_post":
        ports = [("BASE", 0.0, 0.0, True), ("TOP", 0.0, h, False), ("L_TIP", -0.5 * w, h, False), ("R_TIP", 0.5 * w, h, False)]
        mems = [
            ("COL", "BASE", "TOP", "column", "post_section", False),
            ("BEAM_L", "TOP", "L_TIP", "beam", "beam_section", False),
            ("BEAM_R", "TOP", "R_TIP", "beam", "beam_section", False),
        ]
        return ports, mems

    if tip == "overhead_goalpost":
        ports = [
            ("L_TOP", 0.0, h, True),
            ("R_TOP", w, h, True),
            ("L_BOT", 0.0, 0.0, False),
            ("R_BOT", w, 0.0, False),
        ]
        mems = [
            ("COL_L", "L_TOP", "L_BOT", "hanger", "post_section", False),
            ("COL_R", "R_TOP", "R_BOT", "hanger", "post_section", False),
            ("BEAM", "L_BOT", "R_BOT", "beam", "beam_section", False),
        ]
        return ports, mems

    if tip == "overhead_l_frame":
        ports = [("TOP", 0.0, h, True), ("BOT", 0.0, 0.0, False), ("TIP", w, 0.0, False)]
        mems = [
            ("HANGER", "TOP", "BOT", "hanger", "post_section", False),
            ("BEAM", "BOT", "TIP", "beam", "beam_section", False),
        ]
        return ports, mems

    # Default Goalpost / Pipe Rack portal
    tiers = max(1, int(params.get("tiers", 1)))
    tier_heights = [float(x) for x in params.get("tier_heights_m", ())]
    if len(tier_heights) != tiers:
        tier_heights = [(h * (i + 1)) / tiers for i in range(tiers)]

    ports: list[tuple[str, float, float, bool]] = [("L0", 0.0, 0.0, True), ("R0", w, 0.0, True)]
    mems: list[tuple[str, str, str, str, str, bool]] = []
    prev_l, prev_r = "L0", "R0"
    for ti, y_val in enumerate(tier_heights, start=1):
        nl, nr = f"L{ti}", f"R{ti}"
        ports.extend([(nl, 0.0, y_val, False), (nr, w, y_val, False)])
        mems.extend([
            (f"COL_L{ti}", prev_l, nl, "column", "post_section", False),
            (f"COL_R{ti}", prev_r, nr, "column", "post_section", False),
            (f"BEAM_T{ti}", nl, nr, "beam", "beam_section", False),
        ])
        if use_brace and b_off > 0 and b_off < 0.49 * w:
            y_prev = 0.0 if ti == 1 else tier_heights[ti - 2]
            if b_off < (y_val - y_prev) * 0.9:
                pl, bl = f"BLP{ti}", f"BLB{ti}"
                pr, br = f"BRP{ti}", f"BRB{ti}"
                ports.extend([
                    (pl, 0.0, y_val - b_off, False),
                    (bl, b_off, y_val, False),
                    (pr, w, y_val - b_off, False),
                    (br, w - b_off, y_val, False),
                ])
                mems.extend([
                    (f"BRACE_L{ti}", pl, bl, "brace", "brace_section", True),
                    (f"BRACE_R{ti}", pr, br, "brace", "brace_section", True),
                ])
        prev_l, prev_r = nl, nr
    return ports, mems


def _explicit_primary_segments(ports, members):
    """Split only at generated knee-brace joints; arbitrary coincidence is not intent."""
    locations = {slot: (u, v) for slot, u, v, _ in ports}
    intended = {p for _, i, j, role, _, _ in members if role == "brace" for p in (i, j)}
    for slot, ni, nj, role, sec, pinned in members:
        x, y = locations[ni]
        vx, vy = (locations[nj][0] - x, locations[nj][1] - y)
        length2 = vx*vx + vy*vy
        joints = []
        if role in {"beam", "column"} and length2 > 0:
            for key in intended - {ni, nj}:
                dx, dy = locations[key][0] - x, locations[key][1] - y
                t = (dx*vx + dy*vy)/length2
                if 1e-9 < t < 1-1e-9 and abs(vx*dy-vy*dx) <= 1e-10*max(1.,length2):
                    joints.append((t,key))
        keys = [ni, *(k for _,k in sorted(joints)), nj]
        for k,(a,b) in enumerate(zip(keys,keys[1:]),1):
            yield (f"{slot}_SEG{k}" if joints else slot, a,b,role,sec,pinned,slot,math.sqrt(length2))


def _same_span_load_targets(loads, old_members, members):
    """Rebind only a disappearing segment when the declared global load point is unchanged."""
    by_span = {}
    for member in members:
        by_span.setdefault(member.physical_span_id or member.id, []).append(member)
    known = {m.id for m in members}
    for load in loads:
        prior = old_members.get(load.target_id)
        if load.target_type != "member" or load.target_id in known or prior is None:
            yield load
            continue
        candidates = []
        for m in by_span.get(prior.physical_span_id or prior.id, ()):
            start, end = (m.xi_m,m.yi_m,m.zi_m),(m.xj_m,m.yj_m,m.zj_m)
            vec = tuple(b-a for a,b in zip(start,end))
            denom = sum(x*x for x in vec)
            if denom <= 0.: continue
            frac = sum((p-a)*d for p,a,d in zip(load.xyz_m,start,vec))/denom
            if -1e-9 <= frac <= 1+1e-9 and math.dist(load.xyz_m, (a+frac*d for a,d in zip(start,vec))) <= 1e-6:
                candidates.append((m.id, min(1.,max(0.,frac))))
        # No first-match guess at a shared joint, and no drop on unresolved deletion.
        yield replace(load,target_id=candidates[0][0],station_ratio=candidates[0][1]) if len(candidates)==1 else load


def _validate_line_load_geometry_edit(model, members):
    """Do not silently rebind a line load on a changed member axis or length."""
    old={m.id:m for m in model.members};new={m.id:m for m in members}
    for ld in model.member_line_loads:
        a,b=old.get(ld.member_id),new.get(ld.member_id)
        if a is None or b is None:
            raise ValueError(f"Reassign line load {ld.id} before deleting its member")
        def direction(m):
            return tuple(getattr(m,k+"j_m")-getattr(m,k+"i_m") for k in "xyz")
        if (a.ni_port!=b.ni_port or a.nj_port!=b.nj_port or a.rotation_deg!=b.rotation_deg
                or math.dist(direction(a),direction(b))>1e-8):
            raise ValueError(f"Loaded member geometry changed; review line load {ld.id} before editing its array")


def instantiate_section_array(
    model: ProjectModel,
    array_def: ArrayDef,
    stations_m: list[float] | tuple[float, ...],
    *,
    connect_ties: bool = True,
    tie_section: str | None = None,
    pinned_ties: bool = True,
) -> ProjectModel:
    """Create explicit ArrayDef + ArrayInstances + ports/members/supports + optional longitudinal ties."""
    clean_stations = [float(s) for s in stations_m]
    if not clean_stations or any(not math.isfinite(s) for s in clean_stations):
        raise ValueError("Array requires non-empty finite stations_m")
    if len(set(clean_stations)) != len(clean_stations):
        raise ValueError("Array stations must be distinct")

    params = {
        "height_m": 2.5,
        "width_m": 2.0,
        "post_section": "UC 152x152x30",
        "beam_section": "UB 203x133x25",
        "brace_section": "EA 75x75x8",
        "brace_offset_m": 0.45,
        "use_knee_brace": False,
        "tiers": 1,
        **array_def.parameters,
    }
    base_u = float(params.get("origin_u_m", 0.0))
    base_v = float(params.get("origin_v_m", 0.0))
    old_def = next((d for d in model.array_defs if d.id == array_def.id), None)
    if old_def and _is_parametric_snapshot(model, old_def):
        raise ValueError(
            f"Converted array {array_def.id} retains its source geometry and cannot be rebuilt by the generic builder. "
            "Use Move station for translation; reconvert the parametric template or create a separate array with a new ID.")
    topology = _resolve_array_topology(
        array_def.template_id, stored_legacy=bool(old_def and old_def.template_id == array_def.template_id))
    if old_def and _resolve_array_topology(old_def.template_id, stored_legacy=True) != topology:
        raise ValueError(f"Array {array_def.id} already has a different topology; use a new Array ID.")
    stored_id = old_def.template_id if old_def else array_def.template_id
    is_wall = topology == "wall_cantilever"
    plane = array_def.plane.upper()
    legacy_xz = bool(old_def and old_def.template_id not in _ARRAY_ORIENTATIONS
                     and old_def.plane.upper() == "XZ")
    if legacy_xz and plane != "XZ":
        raise ValueError(f"Legacy XZ array {array_def.id} cannot be reoriented in place; use a new Array ID.")
    saved_xz = (legacy_xz and plane == "XZ"
                and any(i.array_def_id == array_def.id for i in model.array_instances))
    permitted = {"XY"} if is_wall else {"XY", "YZ"}
    if plane not in permitted and not saved_xz:
        raise ValueError(f"Topology {topology} requires {' or '.join(sorted(permitted))}; global Y is vertical.")
    if is_wall and (not math.isfinite(float(params["width_m"])) or float(params["width_m"]) <= 0):
        raise ValueError("Wall-mounted cantilever span must be finite and positive.")
    orientation = ("ceiling_hanger" if saved_xz and stored_id in {"Inverted Goalpost", "L-Type"} else _ARRAY_ORIENTATIONS[topology])
    ports_spec, templates = _section_topology(topology, params)
    mems_spec = list(_explicit_primary_segments(ports_spec, templates))

    new_ports: list[JointPort] = list(model.joint_ports)
    new_members: list[PhysicalMember] = list(model.members)
    new_supports: list[SupportAssembly] = list(model.supports)
    old_axis = {"XY": 2, "YZ": 0, "XZ": 1}[(old_def or array_def).plane.upper()]
    previous = [i for i in model.array_instances if i.array_def_id == array_def.id]
    by_station = {i.station_xyz_m[old_axis]: i for i in previous}
    if len(by_station) != len(previous):
        raise ValueError("Array has ambiguous existing station coordinates")
    new_instances = [i for i in model.array_instances if i.array_def_id != array_def.id or i.detached]
    prefix = f"{array_def.id}_S"
    suffixes = [int(i.id[len(prefix):]) for i in previous
                if i.id.startswith(prefix) and i.id[len(prefix):].isdigit()]
    saved_next = (old_def.parameters.get("_next_station_id", 1) if old_def else 1)
    if type(saved_next) is not int or not 1 <= saved_next < 2**53:
        raise ValueError("Invalid array station identity counter")
    next_id = max(saved_next, max(suffixes, default=0) + 1)
    used_ids = {i.id for i in model.array_instances}

    # Preserve existing non-array entities or detached instances.
    detached_ids = {inst.id for inst in model.array_instances if inst.detached and inst.array_def_id == array_def.id}

    old_inst_ids = {inst.id for inst in model.array_instances if inst.array_def_id == array_def.id and not inst.detached}
    old_ports_by_id = {p.id: p for p in new_ports}
    old_members_by_id = {m.id: m for m in new_members}
    old_supports_by_id = {s.id: s for s in new_supports}

    new_ports = [p for p in new_ports if p.provenance.get("array_def_id") != array_def.id or p.provenance.get("array_instance_id") in detached_ids]
    new_members = [m for m in new_members if m.provenance.get("array_def_id") != array_def.id or m.provenance.get("array_instance_id") in detached_ids]
    new_supports = [s for s in new_supports if not any(s.id.startswith(f"{iid}__") for iid in old_inst_ids)]

    existing_port_map = {p.id: p for p in new_ports}
    tie_sec = tie_section or str(params.get("tie_section", params["beam_section"]))

    active_instances: list[ArrayInstance] = []
    sorted_stations = sorted(clean_stations)
    for st_m in sorted_stations:
        prev = by_station.get(st_m)
        if prev and prev.detached:
            continue
        if prev:
            inst_id = prev.id
        else:
            while f"{prefix}{next_id}" in used_ids:
                next_id += 1
            inst_id = f"{prefix}{next_id}"
            used_ids.add(inst_id)
            next_id += 1
        overrides = dict(prev.override_ownership) if prev else {}
        station_xyz = _coords_for_plane(array_def.plane, st_m, base_u, base_v)
        inst = ArrayInstance(
            id=inst_id,
            array_def_id=array_def.id,
            station_xyz_m=station_xyz,
            override_ownership=overrides,
            detached=False,
        )
        new_instances.append(inst)
        active_instances.append(inst)

        slot_xyz: dict[str, tuple[float, float, float]] = {}
        for slot, u, v, is_sup in ports_spec:
            pid = _port_id(inst_id, slot)
            xyz = _coords_for_plane(array_def.plane, st_m, base_u + u, base_v + v)
            slot_xyz[slot] = xyz
            if pid not in existing_port_map:
                jp = JointPort(
                    id=pid,
                    xyz_m=xyz,
                    connection_kind="pinned_gusset" if not is_sup else "welded_moment",
                    provenance={"array_def_id": array_def.id, "array_instance_id": inst_id, "slot": slot},
                )
                if pid in old_ports_by_id:
                    jp = replace(old_ports_by_id[pid], xyz_m=xyz, provenance={**old_ports_by_id[pid].provenance,**jp.provenance})
                new_ports.append(jp)
                existing_port_map[pid] = jp
            if is_sup:
                sid = _support_id(inst_id, f"SUP_{slot}")
                old_sup = old_supports_by_id.get(sid)
                if old_sup:
                    new_supports.append(replace(old_sup, port_id=pid, xyz_m=xyz))
                else:
                    new_supports.append(SupportAssembly(
                        id=sid,
                        port_id=pid,
                        xyz_m=xyz,
                        orientation=orientation,
                        restraint_6dof=(True, True, True, True, True, True),
                    ))

        for slot, ni_s, nj_s, role, sec_key, pinned, parent, length in mems_spec:
            mid = _member_id(inst_id, slot)
            parent_id = _member_id(inst_id, parent)
            xa, ya, za = slot_xyz[ni_s]
            xb, yb, zb = slot_xyz[nj_s]
            member = PhysicalMember(
                id=mid, ni_port=_port_id(inst_id, ni_s), nj_port=_port_id(inst_id, nj_s),
                xi_m=xa, yi_m=ya, zi_m=za, xj_m=xb, yj_m=yb, zj_m=zb,
                section=str(params[sec_key]), role=role, pinned=pinned,
                is_cantilever=is_wall,
                Le_x_m=2.0*length if is_wall else None,
                Le_y_m=2.0*length if is_wall else None,
                L_ltb_m=length if is_wall else None,
                releases_i=(False, False, False, True, True, True) if pinned else (False,)*6,
                releases_j=(False, False, False, False, True, True) if pinned else (False,)*6,
                physical_span_id=parent_id,
                provenance={"array_def_id":array_def.id,"array_instance_id":inst_id,
                            "slot":slot,"section_key":sec_key,"physical_span_m":length},
            )
            old = old_members_by_id.get(mid)
            if old is not None and mid in overrides:
                member = replace(old, id=mid, ni_port=member.ni_port, nj_port=member.nj_port,
                                 xi_m=xa,yi_m=ya,zi_m=za,xj_m=xb,yj_m=yb,zj_m=zb,
                                 physical_span_id=parent_id, provenance=member.provenance)
            elif old is not None:
                member = replace(member,
                    section=old.section if f"{mid}.section" in overrides else member.section,
                    rotation_deg=old.rotation_deg if f"{mid}.rotation_deg" in overrides else member.rotation_deg)
            elif mid != parent_id and parent_id in old_members_by_id:
                old = old_members_by_id[parent_id]
                if parent_id in overrides or f"{parent_id}.section" in overrides:
                    member = replace(member,section=old.section)
                if parent_id in overrides or f"{parent_id}.rotation_deg" in overrides:
                    member = replace(member,rotation_deg=old.rotation_deg)
            new_members.append(member)

    if connect_ties and len(active_instances) > 1:
        tie_slots = [slot for slot, _u, _v, is_sup in ports_spec if not is_sup and not slot.startswith(("BRC_", "BL", "BR"))]
        for k in range(len(active_instances) - 1):
            a_inst = active_instances[k]
            b_inst = active_instances[k + 1]
            for slot in tie_slots:
                pa = existing_port_map.get(_port_id(a_inst.id, slot))
                pb = existing_port_map.get(_port_id(b_inst.id, slot))
                if pa is None or pb is None:
                    continue
                tid = f"{array_def.id}_TIE_{a_inst.id}_TO_{b_inst.id}_{slot}"
                old_t = old_members_by_id.get(tid)
                if old_t is not None and tid in a_inst.override_ownership:
                    new_members.append(old_t)
                elif not any(m.id == tid for m in new_members):
                    new_members.append(PhysicalMember(
                        id=tid,
                        ni_port=pa.id,
                        nj_port=pb.id,
                        xi_m=pa.xyz_m[0], yi_m=pa.xyz_m[1], zi_m=pa.xyz_m[2],
                        xj_m=pb.xyz_m[0], yj_m=pb.xyz_m[1], zj_m=pb.xyz_m[2],
                        section=tie_sec,
                        role="tie",
                        pinned=pinned_ties,
                        releases_i=(False, False, False, True, True, True) if pinned_ties else (False, False, False, False, False, False),
                        releases_j=(False, False, False, False, True, True) if pinned_ties else (False, False, False, False, False, False),
                        physical_span_id=tid,
                        provenance={"array_def_id": array_def.id, "array_instance_id": a_inst.id, "slot": f"TIE_{slot}"},
                    ))

    # Synchronize all member endpoints (including detached ties & manual cross-members) to bound JointPort coordinates
    synced_members: list[PhysicalMember] = []
    for m in new_members:
        pa = existing_port_map.get(m.ni_port)
        pb = existing_port_map.get(m.nj_port)
        if pa is not None and pb is not None:
            synced_members.append(replace(
                m,
                xi_m=pa.xyz_m[0], yi_m=pa.xyz_m[1], zi_m=pa.xyz_m[2],
                xj_m=pb.xyz_m[0], yj_m=pb.xyz_m[1], zj_m=pb.xyz_m[2],
            ))
        else:
            synced_members.append(m)

    # Update Grid stations from generated ports for clean grid-aware UI display
    xs = tuple(sorted({round(p.xyz_m[0], 6) for p in new_ports}))
    ys = tuple(sorted({round(p.xyz_m[1], 6) for p in new_ports}))
    zs = tuple(sorted({round(p.xyz_m[2], 6) for p in new_ports}))
    grid = replace(model.grid, x_stations_m=xs, y_elevations_m=ys, z_stations_m=zs)
    # Persist the high-water mark even when the highest station was removed.
    params["_next_station_id"] = next_id
    new_defs = [d for d in model.array_defs if d.id != array_def.id] + [replace(array_def, template_id=stored_id, parameters=params)]
    _validate_line_load_geometry_edit(model,synced_members)
    return replace(
        model,
        grid=grid,
        array_defs=tuple(new_defs),
        array_instances=tuple(new_instances),
        joint_ports=tuple(new_ports),
        members=tuple(synced_members),
        supports=tuple(new_supports),
        interface_loads=tuple(_same_span_load_targets(model.interface_loads,old_members_by_id,synced_members)),
    )


def apply_instance_override(
    model: ProjectModel,
    instance_id: str,
    member_id: str,
    *,
    section: str | None = None,
    rotation_deg: float | None = None,
    pinned: bool | None = None,
) -> ProjectModel:
    """Apply an explicit local property override to one instance member without detaching the array."""
    found_inst = any(inst.id == instance_id and not inst.detached for inst in model.array_instances)
    if not found_inst:
        raise ValueError(f"Active non-detached ArrayInstance {instance_id} not found")
    new_members = []
    updated = False
    for m in model.members:
        if m.id == member_id and m.provenance.get("array_instance_id") == instance_id:
            kwargs: dict[str, Any] = {}
            if section is not None:
                kwargs["section"] = section
            if rotation_deg is not None:
                kwargs["rotation_deg"] = float(rotation_deg)
            if pinned is not None:
                kwargs["pinned"] = bool(pinned)
                kwargs["releases_i"] = (False, False, False, True, True, True) if pinned else (False, False, False, False, False, False)
                kwargs["releases_j"] = (False, False, False, False, True, True) if pinned else (False, False, False, False, False, False)
            new_members.append(replace(m, **kwargs))
            updated = True
        else:
            new_members.append(m)
    if not updated:
        raise ValueError(f"Member {member_id} does not belong to instance {instance_id}")
    new_insts = [
        replace(inst, override_ownership={**inst.override_ownership, member_id: "instance_override"})
        if inst.id == instance_id
        else inst
        for inst in model.array_instances
    ]
    _validate_line_load_geometry_edit(model,new_members)
    return replace(model, members=tuple(new_members), array_instances=tuple(new_insts))


def detach_array_instance(model: ProjectModel, instance_id: str) -> ProjectModel:
    """Detach an array instance so subsequent ArrayDef updates never modify its members/ports."""
    if not any(inst.id == instance_id for inst in model.array_instances):
        raise ValueError(f"ArrayInstance {instance_id} not found")
    new_insts = [
        replace(inst, detached=True) if inst.id == instance_id else inst
        for inst in model.array_instances
    ]
    return replace(model, array_instances=tuple(new_insts))


def move_array_station(model: ProjectModel, instance_id: str, station_m: float, *, foundation_policy: str | None = None) -> ProjectModel:
    """Translate one linked station, not delete/recreate it.

    All incident edges and ratio-bound actions keep identity. Civil geometry
    is independent: linked footings either remain fixed (offsets recomputed)
    or translate only if all their support IDs move. Sleeper coupling requires
    a separate explicit mechanical transaction.
    """
    if isinstance(station_m, bool) or not math.isfinite(float(station_m)):
        raise ValueError("Station must be finite")
    inst = next((i for i in model.array_instances if i.id == instance_id and not i.detached), None)
    if inst is None:
        raise ValueError("Select a linked array station")
    definition = next(d for d in model.array_defs if d.id == inst.array_def_id)
    axis = {"XY":2,"YZ":0,"XZ":1}[definition.plane.upper()]
    target = round(float(station_m),6)
    origin = inst.station_xyz_m[axis]
    delta = target-origin
    if delta == 0:
        return model
    for other in model.array_instances:
        if other.id != inst.id and other.array_def_id == inst.array_def_id:
            x=other.station_xyz_m[axis]
            if abs(x-target)<1e-6 or (x-origin)*(x-target)<0:
                raise ValueError("Station cannot cross or coincide with another station; connectivity must be edited explicitly")
    def shift(xyz):
        a=list(xyz);a[axis]=round(a[axis]+delta,6);return tuple(a)
    moved=_station_port_ids(model, inst, definition)
    if not moved:
        raise ValueError("Station has no bound ports")
    ports=tuple(replace(p,xyz_m=shift(p.xyz_m)) if p.id in moved else p for p in model.joint_ports)
    pm={p.id:p.xyz_m for p in ports}
    touched={m.id for m in model.members if m.ni_port in moved or m.nj_port in moved}
    touched_spans={m.physical_span_id or m.id for m in model.members if m.id in touched}
    if any(set(s.coupled_tie_ids)&touched for s in model.sleepers):
        raise ValueError("Linked sleeper/tie requires a separate civil movement transaction")
    members=[]
    for m in model.members:
        if m.id in touched:
            a,b=pm[m.ni_port], pm[m.nj_port]
            if math.dist(a,b)<=1e-6:
                raise ValueError("Move would collapse an incident member")
            m=replace(m,xi_m=a[0],yi_m=a[1],zi_m=a[2],xj_m=b[0],yj_m=b[1],zj_m=b[2])
        members.append(m)
    total={}; old_total={}
    for m in model.members:
        span=m.physical_span_id or m.id
        if span in touched_spans:
            old_total[span]=old_total.get(span,0.)+m.length_m
    for m in members:
        span=m.physical_span_id or m.id
        if span in touched_spans:
            total[span]=total.get(span,0.)+m.length_m
    members=tuple(replace(m,provenance={**m.provenance,"physical_span_m":total[m.physical_span_id or m.id]})
        if (m.physical_span_id or m.id) in touched_spans and "physical_span_m" in m.provenance
        and math.isclose(float(m.provenance["physical_span_m"]),old_total[m.physical_span_id or m.id],abs_tol=1e-6)
        and not math.isclose(total[m.physical_span_id or m.id],old_total[m.physical_span_id or m.id],abs_tol=1e-9)
        else m for m in members)
    mem={m.id:m for m in members}
    moved_supports={s.id for s in model.supports if s.port_id in moved}
    if any(s.id in moved_supports and s.sleeper_id for s in model.supports):
        raise ValueError("Linked sleeper requires a separate civil movement transaction")
    supports=tuple(replace(s,xyz_m=pm[s.port_id]) if s.id in moved_supports else s for s in model.supports)
    sm={s.id:s for s in supports}
    foundations=[]
    for f in model.foundations:
        linked=set(f.support_ids)
        affected=linked&moved_supports
        if affected:
            if foundation_policy not in ("keep","move"):
                raise ValueError("Choose keep or move for linked foundation geometry")
            if foundation_policy=="move":
                if affected!=linked:
                    raise ValueError("Cannot translate a shared footing unless all its supports move")
                if any(f.id in s.foundation_ids for s in model.sleepers):
                    raise ValueError("Sleeper foundation requires a separate civil movement transaction")
                center=f.center_xz_m
                f=replace(f,center_xz_m=(center[0]+(delta if axis==0 else 0),center[1]+(delta if axis==2 else 0)))
            elif axis==1:
                raise ValueError("Vertical support move requires moving its whole foundation")
            offsets=tuple((sm[i].xyz_m[0]-f.center_xz_m[0],sm[i].xyz_m[2]-f.center_xz_m[1]) for i in f.support_ids)
            if any(abs(x)+f.pedestal_m/2>f.B_m/2+1e-6 or abs(z)+f.pedestal_m/2>f.L_m/2+1e-6 for x,z in offsets):
                raise ValueError("Moved pedestal lies outside its foundation footprint")
            if f.column_offsets_xz_m:
                f=replace(f,column_offsets_xz_m=offsets)
        foundations.append(f)
    loads=[]
    for l in model.interface_loads:
        if l.target_type=="port" and l.target_id in moved:
            l=replace(l,xyz_m=pm[l.target_id])
        elif l.target_type=="member" and l.target_id in touched:
            m=mem[l.target_id];r=l.station_ratio
            if r is None or not 0<=r<=1:
                raise ValueError("Incident member action lacks an explicit station ratio")
            a,b=pm[m.ni_port],pm[m.nj_port]
            l=replace(l,xyz_m=tuple(x+(y-x)*r for x,y in zip(a,b)))
        loads.append(l)
    grid=model.grid
    grid=replace(grid,x_stations_m=tuple(sorted(set(grid.x_stations_m)|{round(p.xyz_m[0],6) for p in ports})),
        y_elevations_m=tuple(sorted(set(grid.y_elevations_m)|{round(p.xyz_m[1],6) for p in ports})),
        z_stations_m=tuple(sorted(set(grid.z_stations_m)|{round(p.xyz_m[2],6) for p in ports})))
    _validate_line_load_geometry_edit(model,members)
    return replace(model,grid=grid,joint_ports=ports,members=members,supports=supports,
        foundations=tuple(foundations),interface_loads=tuple(loads),
        array_instances=tuple(replace(i,station_xyz_m=shift(i.station_xyz_m)) if i.id==inst.id else i for i in model.array_instances))
