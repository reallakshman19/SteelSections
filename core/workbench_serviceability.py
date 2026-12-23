"""Workbench reference length; analytical canvas cuts are not new spans."""
from __future__ import annotations

import math
from collections import defaultdict

from core.workbench_schema import ProjectModel


def _vector(a, b):
    return tuple(y - x for x, y in zip(a, b))


def _point(member, end):
    return tuple(getattr(member, axis + end + "_m") for axis in "xyz")


def _opposite(a, b):
    na, nb = math.hypot(*a), math.hypot(*b)
    return (na > 0 and nb > 0
            and math.hypot(*(x / na + y / nb for x, y in zip(a, b))) <= 1e-8)


def deflection_reference_m(model: ProjectModel) -> float:
    """Retain the historical longest-element fallback, except at proven canvas cuts.

    Extend only across a continuous straight path with exact port identities,
    not through ordinary component/recipe joints or arbitrary span annotations.
    """
    if "defl_ref_m" in model.metadata:
        return float(model.metadata["defl_ref_m"])
    longest = max((member.length_m for member in model.members), default=1.0)
    cuts = {p.id: p for p in model.joint_ports if p.provenance.get("source") == "canvas_split"
            and p.connection_kind == "rigid" and not any(p.releases_6dof)
            and not p.stiffness_6dof and not any(p.eccentric_offset_xyz_m)}
    if not cuts:
        return longest
    incident = defaultdict(list)
    member_by_id = {m.id: m for m in model.members}
    for m in model.members:
        for end, port_id in (("i", m.ni_port), ("j", m.nj_port)):
            if port_id in cuts:
                incident[port_id].append((m, end))
    supported = {s.port_id for s in model.supports}
    neighbors = defaultdict(list)
    for port_id, port in cuts.items():
        ends = incident[port_id]
        if port_id in supported or len(ends) != 2:
            continue
        (a, ae), (b, be) = ends
        span = a.physical_span_id
        parent_id = port.provenance.get("parent_member_id")
        parent = member_by_id.get(parent_id) if isinstance(parent_id, str) else None
        if (not span or span != b.physical_span_id or parent is None or parent.physical_span_id != span
                or a.id == b.id or a.pinned or b.pinned
                or any(getattr(a, "releases_" + ae)) or any(getattr(b, "releases_" + be))):
            continue
        near_a, near_b = _point(a, ae), _point(b, be)
        if max(math.dist(near_a, port.xyz_m), math.dist(near_b, port.xyz_m)) > 1e-6:
            continue
        far_a, far_b = _point(a, "j" if ae == "i" else "i"), _point(b, "j" if be == "i" else "i")
        if not _opposite(_vector(near_a, far_a), _vector(near_b, far_b)):
            continue
        neighbors[a.id].append((b.id, parent.id, ae))
        neighbors[b.id].append((a.id, parent.id, be))
    visited = set()
    for first in neighbors:
        if first in visited:
            continue
        component, stack = set(), [first]
        while stack:
            current = stack.pop()
            if current in component:
                continue
            component.add(current)
            stack.extend(other for other, _, _ in neighbors[current] if other not in component)
        visited.update(component)
        boundary = []
        valid = True
        for member_id in component:
            connections = neighbors[member_id]
            used_ends = {end for _, _, end in connections}
            if len(used_ends) != len(connections) or any(parent not in component for _, parent, _ in connections):
                valid = False
                break
            boundary.extend(_point(member_by_id[member_id], end) for end in ("i", "j") if end not in used_ends)
        if not valid or len(boundary) != 2:
            continue
        chord = math.dist(*boundary)
        # No cumulative turn, loop, overlap or internal backtracking.
        path = math.fsum(member_by_id[mid].length_m for mid in component)
        if math.isclose(chord, path, rel_tol=1e-10, abs_tol=1e-9):
            longest = max(longest, chord)
    return longest
