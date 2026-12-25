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


def span_serviceability(model: ProjectModel, fe, sls_combos):
    """Project-entered L/ratio screens on straight physical spans.

    This is elastic FEA displacement recovery, not a code-prescribed limit or
    a full frame serviceability qualification. Preserve absolute global
    displacement separately. A simply supported or continuous member's chord
    removes endpoint translation; a declared cantilever uses its attached
    root translation (rotation/drift are not silently deducted).
    """
    import numpy as np
    from core.member_deflection import _T, _stationary_parameters, pdelta_element_translation

    ports = {p.id: np.asarray(p.xyz_m, dtype=float) for p in model.joint_ports}
    incident = defaultdict(set)
    for m in model.members:
        incident[m.ni_port].add(m.id)
        incident[m.nj_port].add(m.id)
    supports = {s.port_id: s for s in model.supports}
    groups = defaultdict(list)
    for m in model.members:
        groups[m.physical_span_id or m.id].append(m)
    pdelta = getattr(fe, "solution", None) == "P-Delta"
    rows = []
    for sid, members in groups.items():
        if not any(m.is_cantilever or m.role in {"beam", "girder", "tie"} for m in members):
            continue  # global displacement/drift is a separate criterion
        ids = {m.id for m in members}
        ends = defaultdict(list)
        for m in members:
            ends[m.ni_port].append(m)
            ends[m.nj_port].append(m)
        boundary = [p for p, edges in ends.items() if len(edges) == 1]
        row = {"span_id": sid, "member_ids": sorted(ids), "status": "NOT_EVALUATED", "cases": {}}
        rows.append(row)
        if (len(boundary) != 2 or any(len(v) > 2 for v in ends.values())
                or len({m.is_cantilever for m in members}) != 1):
            row["reason"] = "Ambiguous physical span chain or mixed cantilever classification"
            continue
        a, b = boundary
        length = float(np.linalg.norm(ports[b]-ports[a]))
        if length <= 1e-8 or not math.isclose(sum(m.length_m for m in members), length, rel_tol=1e-9, abs_tol=1e-8):
            row["reason"] = "Physical span is not a continuous straight chain"
            continue
        seen = {a}
        current = a
        while len(seen) < len(ends):
            links = [m.nj_port if m.ni_port == current else m.ni_port for m in ends[current]]
            nxt = [p for p in links if p not in seen]
            if len(nxt) != 1:
                break
            current = nxt[0]
            seen.add(current)
        if seen != set(ends) or current != b or any(p in supports for p in ends if p not in boundary):
            row["reason"] = "Disconnected span or intermediate declared support; specify physical spans"
            continue
        cantilever = members[0].is_cantilever
        root = None
        if cantilever:
            # An actual attached end or fixed rotational support identifies the
            # root. Out-of-plane-only tip restraint is not a moment root.
            attached = [p for p in boundary if incident[p]-ids or
                        (p in supports and any(supports[p].restraint_6dof[3:]))]
            if len(attached) != 1:
                row["reason"] = "Cantilever root not uniquely established from attached topology/restraint"
                continue
            root = attached[0]
            if root == b:
                a,b = b,a
        axis = (ports[b]-ports[a])/length
        if not cantilever:
            def reference_end(p):
                if incident[p] - ids:
                    return True
                sp=supports.get(p)
                if sp is None:
                    return False
                springs=sp.spring_stiffness_6dof or {}
                return any(abs(axis[k]) < 1-1e-9 and (sp.restraint_6dof[k] or springs.get(("DX","DY","DZ")[k],0)>0)
                           for k in range(3))
            if not all(reference_end(p) for p in (a,b)):
                row["reason"] = "Unrestrained beam endpoint; declare cantilever/root or establish both span reference ends"
                continue
        ratio = model.analysis.cantilever_deflection_ratio if cantilever else model.analysis.portal_deflection_ratio
        limit = length * 1000 / ratio
        row.update(span_length_m=length, limit_mm=limit, entered_ratio=ratio,
                   reference_ports=[a,b], root_port=root,
                   criterion="cantilever_transverse_from_root_translation" if cantilever else "transverse_relative_to_endpoint_chord",
                   method="P-Delta discrete Hermite FEA" if pdelta else "linear continuous FEA")
        for combo in sls_combos:
            def nodal(p):
                n=fe.nodes[p]
                return np.array([n.DX[combo],n.DY[combo],n.DZ[combo]],dtype=float)
            ua, ub = nodal(a), nodal(b)
            peak = {"max_mm":0., "member_id":None, "station_m":None, "relative_global_mm":[0.,0.,0.]}
            withheld = []
            def relative(v, xyz):
                t=float(np.dot(xyz-ports[a],axis)/length)
                w=v-ua if cantilever else v-((1-t)*ua+t*ub)
                return w-axis*np.dot(w,axis)
            def consider(v, m, s, xyz):
                vector=relative(v,xyz)
                value=float(np.linalg.norm(vector))*1000
                if value > peak["max_mm"]:
                    peak.update(max_mm=value, member_id=m.id, station_m=float(s), relative_global_mm=(1000*vector).tolist())
            for m in members:
                mi,mj=ports[m.ni_port],ports[m.nj_port]
                consider(nodal(m.ni_port),m,0.,mi)
                consider(nodal(m.nj_port),m,m.length_m,mj)
                element=fe.members[m.id]
                offset=0.
                for sub in element.sub_members.values():
                    L=sub.L()
                    if not sub.active[combo] or (pdelta and any(sub.Releases)):
                        withheld.append(m.id)
                        offset+=L
                        continue
                    start=np.array([sub.i_node.X,sub.i_node.Y,sub.i_node.Z])
                    direction=(np.array([sub.j_node.X,sub.j_node.Y,sub.j_node.Z])-start)/L
                    transform=sub.T()[:3,:3].T
                    if pdelta:
                        segments=[(0.,L,lambda x: pdelta_element_translation(sub,combo,x/L))]
                    else:
                        sub.deflection("dx",0.,combo)
                        segments=[]
                        for z,y in zip(sub.SegmentsZ,sub.SegmentsY,strict=True):
                            segments.append((z.x1,z.x2,lambda x,z=z,y=y:transform @ np.array([z.axial_deflection(x-z.x1),z.deflection(x-z.x1),y.deflection(x-z.x1)])))
                    for left,right,eval_at in segments:
                        def point(t):
                            x=left+(t+1)*(right-left)/2
                            return x,eval_at(x),start+x*direction
                        values=np.array([relative(v,xyz) for _,v,xyz in (point(t) for t in _T)])
                        if not np.isfinite(values).all():
                            raise ValueError("Non-finite physical-span relative displacement")
                        for t in [-1.,1.,*_stationary_parameters(values)]:
                            x,v,xyz=point(t)
                            consider(v,m,offset+x,xyz)
                    offset+=L
            coverage="NODAL_ONLY_OR_INACTIVE" if withheld else "DISCRETE_MESH_REVIEW" if pdelta else "CONTINUOUS"
            status="FAIL" if peak["max_mm"]>limit else "REVIEW" if pdelta or withheld else "PASS"
            row["cases"][combo]={**peak,"ur":peak["max_mm"]/limit if coverage=="CONTINUOUS" or status=="FAIL" else None,
                                  "diagnostic_ur":peak["max_mm"]/limit if coverage!="CONTINUOUS" else None,
                                  "status":status,"coverage":coverage,"withheld_member_ids":sorted(set(withheld))}
        row["status"]="FAIL" if any(v["status"]=="FAIL" for v in row["cases"].values()) else "REVIEW" if any(v["status"]=="REVIEW" for v in row["cases"].values()) else "PASS"
    status="FAIL" if any(r["status"]=="FAIL" for r in rows) else "REVIEW" if any(r["status"] in {"REVIEW","NOT_EVALUATED"} for r in rows) else "PASS" if rows else "NOT_EVALUATED"
    return {"status":status,"basis":"Project-entered transverse physical-span L/ratio criteria; no code limit inferred. Absolute movement and global drift separate.","spans":rows}
