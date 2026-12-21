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

    if tip == "Cantilever":
        ports = [("BASE", 0.0, 0.0, True), ("TOP", 0.0, h, False), ("TIP", w, h, False)]
        mems = [
            ("COL", "BASE", "TOP", "column", "post_section", False),
            ("BEAM", "TOP", "TIP", "beam", "beam_section", False),
        ]
        if use_brace:
            ports.extend([("BRC_P", 0.0, h - b_off, False), ("BRC_B", b_off, h, False)])
            mems.append(("BRACE", "BRC_P", "BRC_B", "brace", "brace_section", True))
        return ports, mems

    if tip == "T-Post":
        ports = [("BASE", 0.0, 0.0, True), ("TOP", 0.0, h, False), ("L_TIP", -0.5 * w, h, False), ("R_TIP", 0.5 * w, h, False)]
        mems = [
            ("COL", "BASE", "TOP", "column", "post_section", False),
            ("BEAM_L", "TOP", "L_TIP", "beam", "beam_section", False),
            ("BEAM_R", "TOP", "R_TIP", "beam", "beam_section", False),
        ]
        return ports, mems

    if tip == "Inverted Goalpost":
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

    if tip == "L-Type":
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
    ports_spec, mems_spec = _section_topology(array_def.template_id, params)

    new_ports: list[JointPort] = list(model.joint_ports)
    new_members: list[PhysicalMember] = list(model.members)
    new_supports: list[SupportAssembly] = list(model.supports)
    new_instances: list[ArrayInstance] = [inst for inst in model.array_instances if inst.array_def_id != array_def.id]
    new_defs: list[ArrayDef] = [d for d in model.array_defs if d.id != array_def.id] + [replace(array_def, parameters=params)]

    # Preserve existing non-array entities or detached instances.
    detached_ids = {inst.id for inst in model.array_instances if inst.detached and inst.array_def_id == array_def.id}
    prev_inst_map = {inst.id: inst for inst in model.array_instances if inst.array_def_id == array_def.id and not inst.detached}

    old_inst_ids = {inst.id for inst in model.array_instances if inst.array_def_id == array_def.id and not inst.detached}
    old_members_by_id = {m.id: m for m in new_members}
    old_supports_by_id = {s.id: s for s in new_supports}

    new_ports = [p for p in new_ports if p.provenance.get("array_def_id") != array_def.id or p.provenance.get("array_instance_id") in detached_ids]
    new_members = [m for m in new_members if m.provenance.get("array_def_id") != array_def.id or m.provenance.get("array_instance_id") in detached_ids]
    new_supports = [s for s in new_supports if not any(s.id.startswith(f"{iid}__") for iid in old_inst_ids)]

    existing_port_map = {p.id: p for p in new_ports}
    tie_sec = tie_section or str(params.get("tie_section", params["beam_section"]))

    active_instances: list[ArrayInstance] = []
    sorted_stations = sorted(clean_stations)
    for idx, st_m in enumerate(sorted_stations):
        inst_id = f"{array_def.id}_S{idx + 1}"
        if inst_id in detached_ids:
            continue
        prev = prev_inst_map.get(inst_id)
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
                new_ports.append(jp)
                existing_port_map[pid] = jp
            if is_sup:
                sid = _support_id(inst_id, f"SUP_{slot}")
                old_sup = old_supports_by_id.get(sid)
                if old_sup and sid in overrides:
                    new_supports.append(old_sup)
                else:
                    new_supports.append(SupportAssembly(
                        id=sid,
                        port_id=pid,
                        xyz_m=xyz,
                        orientation="ceiling_hanger" if array_def.template_id in {"Inverted Goalpost", "L-Type"} else "floor_post",
                        restraint_6dof=(True, True, True, True, True, True),
                    ))

        for slot, ni_s, nj_s, role, sec_key, pinned in mems_spec:
            mid = _member_id(inst_id, slot)
            old_m = old_members_by_id.get(mid)
            if old_m is not None and (mid in overrides or f"{mid}.section" in overrides or f"{mid}.rotation_deg" in overrides):
                # Preserve overridden properties while updating endpoints cleanly to new station coords.
                xa, ya, za = slot_xyz[ni_s]
                xb, yb, zb = slot_xyz[nj_s]
                new_members.append(replace(
                    old_m,
                    xi_m=xa, yi_m=ya, zi_m=za,
                    xj_m=xb, yj_m=yb, zj_m=zb,
                ))
            else:
                xa, ya, za = slot_xyz[ni_s]
                xb, yb, zb = slot_xyz[nj_s]
                new_members.append(PhysicalMember(
                    id=mid,
                    ni_port=_port_id(inst_id, ni_s),
                    nj_port=_port_id(inst_id, nj_s),
                    xi_m=xa, yi_m=ya, zi_m=za,
                    xj_m=xb, yj_m=yb, zj_m=zb,
                    section=str(params[sec_key]),
                    role=role,
                    pinned=pinned,
                    releases_i=(False, False, False, True, True, True) if pinned else (False, False, False, False, False, False),
                    releases_j=(False, False, False, False, True, True) if pinned else (False, False, False, False, False, False),
                    physical_span_id=mid,
                    provenance={"array_def_id": array_def.id, "array_instance_id": inst_id, "slot": slot, "section_key": sec_key},
                ))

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
    return replace(
        model,
        grid=grid,
        array_defs=tuple(new_defs),
        array_instances=tuple(new_instances),
        joint_ports=tuple(new_ports),
        members=tuple(synced_members),
        supports=tuple(new_supports),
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
