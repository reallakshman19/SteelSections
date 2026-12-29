"""Generate explicit loads for qualified STAAD open wind and one-way floors."""
from __future__ import annotations

from bisect import bisect_left
import math

import numpy as np

from core.staad_import import SourceError


AXES = {'X': 0, 'Y': 1, 'Z': 2}
GEOMETRY_TOLERANCE = 1e-7


def _line(member, start, end, load, record_id, basis):
    return {
        'kind': 'LINE', 'member': member, 'start_m': start, 'end_m': end,
        'start_kn_m': load, 'end_kn_m': load.copy(), 'source_record_id': record_id, 'basis': basis,
    }


def _wind_breadth(member, across):
    properties = member['properties_si']
    if not all(properties.get(key, 0) > 0 for key in ('YD', 'ZD')):
        raise SourceError(f"Open wind needs qualified outer dimensions for member {member['member_id']}")
    depth, width = properties['YD'], properties['ZD']
    section = member.get('source_elastic_section_reference', {})
    if section.get('family') == 'CIRCULAR' or member['source_property'].get('kind') == 'PARAMETRIC_PIPE':
        return depth
    axes = np.asarray(member['axes_rows_canonical'])
    a, b = float(across @ axes[1]), float(across @ axes[2])
    if section.get('family') == 'ANGLE':
        thickness = section['web_m']
        polygon = ((0, 0), (depth, 0), (depth, thickness), (thickness, thickness), (thickness, width), (0, width))
        offsets = [(a*(y+z) + b*(z-y)) / math.sqrt(2) for y, z in polygon]
        return max(offsets) - min(offsets)
    return abs(a) * depth + abs(b) * width


def height_band_intervals(start, end, heights):
    """Fractional member intervals and the pressure-band index at each midpoint."""
    rise = end - start
    stations = [0.0, 1.0]
    if abs(rise) > GEOMETRY_TOLERANCE:
        stations.extend((height - start) / rise for height in heights if min(start, end) < height < max(start, end))
    stations.sort()
    for a, b in zip(stations, stations[1:]):
        yield a, b, bisect_left(heights, start + (a+b) / 2 * rise)


def open_wind_actions(request, profile, source_nodes, source_up, frame, transform):
    if not profile or 'heights_m' not in profile:
        raise SourceError('Open wind requires an explicit intensity and height profile')
    if request['axis'] == source_up:
        raise SourceError('Open wind is qualified for horizontal directions')
    heights, pressures = profile['heights_m'], profile['intensity_kn_m2']
    direction = transform[:, AXES[request['axis']]]
    up = AXES[source_up]
    for row in frame.values():
        start, end = (source_nodes[node] for node in row['source_nodes'])
        if any(
            min(start[AXES[axis[0]]], end[AXES[axis[0]]]) < lo - GEOMETRY_TOLERANCE
            or max(start[AXES[axis[0]]], end[AXES[axis[0]]]) > hi + GEOMETRY_TOLERANCE
            for axis, (lo, hi) in request['ranges'].items()
        ):
            continue
        if row['axes_rows_canonical'] is None:
            raise SourceError(f"Open wind needs qualified axes for member {row['member_id']}")
        projection = np.cross(row['axes_rows_canonical'][0], direction)
        factor = float(np.linalg.norm(projection))
        if factor <= 1e-12:
            continue
        if max(start[up], end[up]) > heights[-1] + GEOMETRY_TOLERANCE:
            raise SourceError(f"Member {row['member_id']} exceeds the wind height profile")
        breadth = _wind_breadth(row, projection / factor)
        for a, b, band in height_band_intervals(start[up], end[up], heights):
            pressure = pressures[min(band, len(heights)-1)]
            load = direction * (pressure * request['factor'] * factor * breadth)
            length = row['length_m']
            yield _line(row['member_id'], a*length, b*length, load.tolist(), request['record_id'], 'SOURCE_OPEN_WIND')


def _floor_faces(edges, points):
    neighbors = {node: [] for node in points}
    for a, b in edges:
        neighbors[a].append(b)
        neighbors[b].append(a)
    for node, adjacent in neighbors.items():
        x, y = points[node]
        adjacent.sort(key=lambda other: math.atan2(points[other][1] - y, points[other][0] - x))
    following = {
        (other, node): (node, adjacent[i-1])
        for node, adjacent in neighbors.items()
        for i, other in enumerate(adjacent)
    }
    visited = set()
    for start in following:
        edge = start
        face = []
        while edge not in visited:
            visited.add(edge)
            face.append(edge)
            edge = following[edge]
        if not face:
            continue
        area = math.fsum(points[a][0]*points[b][1] - points[a][1]*points[b][0] for a, b in face) / 2
        if area > GEOMETRY_TOLERANCE**2:
            yield face, area


def oneway_floor_actions(request, group, source_nodes, source_up, frame, transform):
    up = AXES[source_up]
    if request['axis'] != source_up:
        raise SourceError('One-way floors are qualified for pressure along the source vertical axis')
    plane = [k for k in range(3) if k != up]
    points, edges = {}, {}
    members = [frame[str(key)] for key in group['ids']]
    if any(row.get('member_kind') == 'TRUSS' for row in members):
        raise SourceError('One-way floor groups must contain frame members rather than trusses')
    start, end = (source_nodes[node] for node in frame[str(request['toward'])]['source_nodes'])
    origin = np.asarray(start, dtype=float)
    along = (np.asarray(end, dtype=float) - origin)[plane]
    length = float(np.linalg.norm(along))
    if length <= GEOMETRY_TOLERANCE:
        raise SourceError('ONEWAY TOWARDS needs a horizontal member')
    along /= length
    across = np.array([-along[1], along[0]])
    for row in members:
        a, b = row['source_nodes']
        edge = tuple(sorted((a, b)))
        if edge in edges:
            raise SourceError('Duplicate member edge in a one-way floor group')
        edges[edge] = row
        for node in edge:
            relative = np.asarray(source_nodes[node]) - origin
            if abs(relative[up]) > GEOMETRY_TOLERANCE:
                raise SourceError('One-way floor group is not horizontal')
            q = relative[plane]
            points[node] = float(q @ along), float(q @ across)
    direction = transform[:, up]
    rows = []
    for face, area in _floor_faces(edges, points):
        u, v = zip(*(points[a] for a, _ in face))
        span, width = max(u) - min(u), max(v) - min(v)
        if len(set(a for a, _ in face)) != len(face) or not math.isclose(area, span*width, rel_tol=1e-8, abs_tol=1e-8):
            raise SourceError('One-way floor qualification requires closed rectangular bays along TOWARDS')
        loaded = []
        for a, b in face:
            du = abs(points[b][0] - points[a][0])
            dv = abs(points[b][1] - points[a][1])
            if min(du, dv) > GEOMETRY_TOLERANCE:
                raise SourceError('One-way floor bay sides must align with TOWARDS')
            if dv <= GEOMETRY_TOLERANCE:
                loaded.append(edges[tuple(sorted((a, b)))])
        if not math.isclose(math.fsum(row['length_m'] for row in loaded), 2*span, rel_tol=1e-8, abs_tol=1e-8):
            raise SourceError('One-way floor bay is missing a supporting side')
        load = direction * (request['pressure_kn_m2'] * width / 2)
        rows.extend(_line(row['member_id'], 0.0, row['length_m'], load.tolist(), request['record_id'], 'SOURCE_ONEWAY_FLOOR')
                    for row in loaded)
    if not rows:
        raise SourceError('One-way floor group does not contain a closed bay')
    return rows


def workbench_oneway_floor(model, draft):
    """Use the same rectangular-bay distribution for authored Workbench groups."""
    group = draft.get('name', '')
    case = draft.get('case_id', '')
    ids = draft.get('member_ids')
    toward = draft.get('towards')
    pressure = draft.get('pressure_kn_m2')
    declaration = model.get('load_cases', {}).get(case)
    if not isinstance(group, str) or not group.strip() or not declaration or declaration['zero']:
        raise ValueError('Provide a group name and a named case that can receive floor loads')
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids) or len(ids) < 4 or len(set(ids)) != len(ids) or not isinstance(toward, str):
        raise ValueError('Choose the floor-group members and a coplanar member to establish the one-way span axis')
    if type(pressure) not in (int, float) or not math.isfinite(pressure) or pressure <= 0:
        raise ValueError('Enter a finite positive downward pressure in kN/m²')
    nodes = {row['id']: row['xyz_m'] for row in model['joint_ports']}
    members = {row['id']: row for row in model['members']}
    frame = {}
    for key in dict.fromkeys([*ids, toward]):
        row = members.get(key)
        if not row or row.get('role') == 'sleeper' or row.get('pinned'):
            raise ValueError(f'Floor group needs frame member {key}')
        ends = [row['ni_port'], row['nj_port']]
        frame[key] = {'member_id': key, 'source_nodes': ends, 'length_m': math.dist(*(nodes[n] for n in ends))}
    generated = oneway_floor_actions(
        {'axis': 'Y', 'toward': toward, 'pressure_kn_m2': -pressure, 'record_id': group},
        {'ids': ids}, nodes, 'Y', frame, np.eye(3),
    )
    intensities = {}
    for action in generated:
        key = action['member']
        intensities[key] = intensities.get(key, 0) + action['start_kn_m'][1]
    rows = [{
        'member_id': key, 'length_m': frame[key]['length_m'], 'width_m': -intensity/pressure,
        'force_y_kn': intensity * frame[key]['length_m'], 'line_kn_m': intensity,
    } for key, intensity in sorted(intensities.items())]
    force = math.fsum(row['force_y_kn'] for row in rows)
    return {'group': group.strip(), 'case_name': case, 'towards': toward, 'member_ids': ids,
            'pressure_kn_m2': pressure, 'total_area_m2': -force/pressure, 'total_force_y_kn': force, 'rows': rows}
