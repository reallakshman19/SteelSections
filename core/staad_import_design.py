"""Source-bound EN 1993-1-1 strength screening for the STAAD replay."""
from __future__ import annotations

from collections import defaultdict
import math

import numpy as np

from core.eurocode_check import check_member_ec3
from core.open_section_warping import sectorial_properties
from core.staad_european_sections import source_design_section
from core.staad_import import STRENGTH_ENVELOPE_TYPES
from core.staad_import_actions import map_actions


GRADES = {0: 'S235', 1: 'S275', 2: 'S355'}


def _strength_cases(load_list, envelopes):
    if not load_list:
        return ()
    strength = {str(case) for envelope in envelopes.values() if envelope['type'] in STRENGTH_ENVELOPE_TYPES
                for case in envelope['case_ids']}
    if 'case_ids' in load_list:
        return [str(case) for case in load_list['case_ids'] if str(case) in strength]
    selected = [envelopes.get(key, envelopes.get(str(key), {})) for key in load_list.get('envelope_ids', ())]
    return list(dict.fromkeys(str(case) for envelope in selected if envelope.get('type') in STRENGTH_ENVELOPE_TYPES
                              for case in envelope['case_ids']))


def _local_primary_actions(mapped):
    rows = {}
    for case, data in mapped['source_cases'].items():
        members = defaultdict(list)
        for action in data['actions']:
            kind = action['kind']
            if kind in ('JOINT', 'THERMAL'):
                continue
            member = str(action['member'])
            axes = np.asarray(mapped['mechanics'][member]['axes_rows_canonical'])
            if kind == 'LINE':
                members[member].append((
                    kind, action['start_m'], action['end_m'],
                    axes @ action['start_kn_m'], axes @ action['end_kn_m'],
                ))
            else:
                members[member].append((kind, action['station_m'], None, axes @ action['vector'], None))
        rows[case] = members
    return rows


def _section_actions(station, length, end_actions, loads, *, before_point=False):
    force = np.array(end_actions[:3], dtype=float)
    moment = np.array(end_actions[3:6], dtype=float) + np.cross([-station, 0, 0], force)
    for factor, (kind, start, end, a, b) in loads:
        if kind == 'LINE':
            dx = min(station, end) - start
            if dx <= 0:
                continue
            rate = (b - a) / (end - start)
            applied = dx * a + dx**2 / 2 * rate
            arm = (start - station) * applied + dx**2 / 2 * a + dx**3 / 3 * rate
            force += factor * applied
            moment += factor * np.array([0, -arm[2], arm[1]])
        elif start < station or (start == station and station < length and not before_point):
            if kind == 'CON':
                force += factor * a
                moment += factor * np.cross([start - station, 0, 0], a)
            else:
                moment += factor * a
    return -force, -moment


def _max_mz_station(length, end_actions, loads):
    """Find the peak absolute local Mz at boundaries and exact shear zeros."""
    boundaries = sorted({0.0, length, *(point for _, (_, start, end, _, _) in loads
                                        for point in (start, end) if point is not None)})
    candidates = {(station, False) for station in boundaries}
    candidates.update((start, True) for _, (kind, start, _, _, _) in loads
                      if kind == 'CMOM' and 0 < start < length)
    for start, end in zip(boundaries, boundaries[1:]):
        shear = -_section_actions(start, length, end_actions, loads)[0][1]
        intensity = gradient = 0.0
        for factor, (kind, first, last, a, b) in loads:
            if kind == 'LINE' and first <= start < last:
                slope = (b[1] - a[1]) / (last - first)
                intensity += factor * (a[1] + slope * (start - first))
                gradient += factor * slope
        for root in np.polynomial.polynomial.polyroots([shear, intensity, gradient / 2]):
            if np.isreal(root) and 0 < root.real < end - start:
                candidates.add((start + root.real, False))

    def abs_mz(candidate):
        station, before_point = candidate
        return abs(_section_actions(station, length, end_actions, loads, before_point=before_point)[1][2])

    return max(sorted(candidates), key=abs_mz)


def _member_settings(row, settings):
    grade = GRADES.get(settings.get('SGR', 0))
    mode = settings.get('TORSION', 0)
    beam = settings.get('BEAM', 3)
    if grade is None or mode not in (0, 1, 3) or beam not in (1, 2, 3):
        raise ValueError('Source grade, detailed warping or section-check stations are outside the strength screening profile')
    if settings.get('PY', 0) and settings.get('FYLD', 0) and settings['PY'] != settings['FYLD']:
        raise ValueError('Conflicting source design yield strengths')
    if any(settings.get(key, 1) <= 0 for key in ('RATIO', 'LY', 'LZ', 'UNL', 'KY', 'KZ', 'UNF', 'C1', 'ALPHA', 'BETA')):
        raise ValueError('Source design lengths, factors and limit must be positive')
    length = row['length_m']
    strong_z = row['properties_si']['IZ'] >= row['properties_si']['IY']
    ky, kz = settings.get('KY', 1), settings.get('KZ', 1)
    le_y = ky * settings.get('LY', length)
    le_z = kz * settings.get('LZ', length)
    forces = {
        'L_m': length, 'Le_x_m': le_z if strong_z else le_y, 'Le_y_m': le_y if strong_z else le_z,
        'L_ltb_m': settings.get('UNL', length) * settings.get('UNF', 1),
        'E_mpa': row['material_si']['E'] / 1000, 'G_mpa': row['material_si']['G'] / 1000,
    }
    # Match the STAAD EN 1993 source default unless the deck supplies C1.
    major_k, minor_k = (kz, ky) if strong_z else (ky, kz)
    # Treat source K > 1 as a sway length basis for Table B.3 in that direction.
    options = {
        'torsion': mode, 'c1': settings.get('C1', 1.132),
        'cm_major': 0.9 if major_k > 1 else 1.0,
        'cm_minor': 0.9 if minor_k > 1 else 1.0,
    }
    if beam != 3:
        options['beam'] = int(beam)
    for key in ('ALPHA', 'BETA'):
        if key in settings:
            options[key.lower()] = settings[key]
    yield_strength = settings.get('PY', settings.get('FYLD'))
    if yield_strength is not None:
        options['fy_mpa'] = yield_strength / 1000
    if 'FU' in settings:
        options['fu_mpa'] = settings['FU'] / 1000
    return grade, strong_z, forces, options


def _uniform_moment_factor(at_start, at_end):
    """EN 1993-1-1 Table B.3 for a linear diagram between braced ends."""
    larger, smaller = sorted((at_start, at_end), key=abs, reverse=True)
    return max(0.4, 0.6 + 0.4 * smaller / larger) if larger else 1.0


def _case_moment_factors(row, end_actions, loads, supports, major, minor):
    # Only use the linear-diagram reduction between restraints established by
    # the source supports. Member loads transverse to the axis invalidate it.
    axes = np.asarray(row['axes_rows_canonical'])
    output = {}
    if not all(node in supports for node in row['source_nodes']):
        return output
    _, start = _section_actions(0.0, row['length_m'], end_actions, loads)
    _, end = _section_actions(row['length_m'], row['length_m'], end_actions, loads)
    for name, bending, translation in (('cm_major', major, minor), ('cm_minor', minor, major)):
        if any(
            any(abs(value) > 1e-12 and not fixed for value, fixed in zip(axes[translation], supports[node]))
            for node in row['source_nodes']
        ):
            continue
        if any(
            abs(a[bending]) > 1e-12 if kind == 'CMOM' else
            abs(a[translation]) > 1e-12 or (b is not None and abs(b[translation]) > 1e-12)
            for _, (kind, _, _, a, b) in loads
        ):
            continue
        output[name] = _uniform_moment_factor(start[bending], end[bending])
    return output


def _station_checks(member, row, section, grade, forces, cases, solution, factors, primary_actions, supports,
                    *, source_options=None):
    options = None if source_options is None else dict(source_options)
    if options is not None and grade == 'S235':
        thickness = max(section.t, section.T)
        if thickness > 0.08:
            raise ValueError('Source S235 thickness exceeds the supported EN 1993-1-1 Table 3.1 range')
        options.setdefault('fy_mpa', 235.0 if thickness <= 0.04 else 215.0)
        options.setdefault('fu_mpa', 340.0 if section.section_type == 'CHS' and thickness > 0.04 else 360.0)
    if options is not None:
        sectorial = sectorial_properties(section)
        options['cw_m6'] = sectorial['Cw_m6'] if sectorial else 0.0
    length = row['length_m']
    axial_only = row.get('member_kind') == 'TRUSS'
    major, minor = (2, 1) if row['properties_si']['IZ'] >= row['properties_si']['IY'] else (1, 2)
    for case in cases:
        end_actions = solution['results'][case]['member_local_end_actions'][member]
        loads = [(f, load) for parent, f in factors[case].items() if f
                 for load in primary_actions[parent].get(member, ())]
        case_options = options
        stations = {(length * index / 13, False) for index in range(14)}
        if options is not None and not axial_only:
            case_options = {**options, **_case_moment_factors(row, end_actions, loads, supports, major, minor)}
        beam = options.get('beam', 3) if options is not None else 3
        if beam == 1:
            stations = {_max_mz_station(length, end_actions, loads)}
        elif beam == 2:
            stations = {(0.0, False), (length, False), _max_mz_station(length, end_actions, loads)}
        if options is None:
            # Include exact action boundaries and both interior faces of each
            # point action in the general Workbench screen.
            for _, (kind, start, end, _, _) in loads:
                stations.add((start, False))
                if kind == 'LINE':
                    stations.add((end, False))
                elif 0 < start < length:
                    stations.add((start, True))
        for station, before_point in sorted(stations):
            force, moment = _section_actions(station, length, end_actions, loads, before_point=before_point)
            if axial_only:
                # Truss transverse loads are transferred to the joints in the source solve.
                force[1:] = 0
                moment[:] = 0
            demands = {
                **forces, 'combo': case, 'F_comp_kn': max(-force[0], 0), 'F_tens_kn': max(force[0], 0),
                'Vy_kn': force[minor], 'Vz_kn': force[major],
                'Mx_knm': moment[major], 'My_knm': moment[minor], 'T_knm': moment[0],
            }
            check = check_member_ec3(section, demands, grade=grade, source_design=case_options)
            yield case, station, check, demands, case_options


def _governing_member(member, row, section, settings, cases, solution, factors, primary_actions, supports):
    grade, _, forces, options = _member_settings(row, settings)
    limit = settings.get('RATIO', 1.0)
    best = None
    for case, station, check, _, case_options in _station_checks(
        member, row, section, grade, forces, cases, solution, factors, primary_actions, supports,
        source_options=options,
    ):
        utilization = check['Gov. UR']
        if best is None or utilization > best['utilization']:
            best = {
                'utilization': utilization, 'case_id': case, 'station_m': station,
                'clause': check['Governing clause'], 'limit': limit, 'within_source_limit': utilization <= limit,
                'design_grade': grade, 'torsion_parameter': options['torsion'], 'section_class': check['Class'],
                'cm_major': case_options['cm_major'], 'cm_minor': case_options['cm_minor'],
            }
    return best


def screen_source_ec3(source, solution):
    """Screen source strength selections and preserve incomplete design coverage."""
    design = source.get('design', {})
    if not design.get('parameter_sets'):
        return {'status': 'NO_SOURCE_DESIGN', 'members': {}, 'holds': []}
    mapped = map_actions(source)
    factors = {case: data['action_factors'] for case, data in {
        **mapped['source_cases'], **mapped['result_combinations'],
    }.items()}
    primary_actions = _local_primary_actions(mapped)
    supports = {row['source_node_id']: row['restraint_6dof'][:3] for row in mapped['geometry']['supports']}
    members = {}
    holds = []
    for parameter_set in design['parameter_sets']:
        if parameter_set['code'] != 'EN 1993-1-1:2005':
            holds.append({'record_id': parameter_set['record_id'], 'reason': 'Source design code is outside the EC3 screen'})
            continue
        settings = defaultdict(dict)
        for parameter in parameter_set['parameters']:
            for member in parameter['members']:
                settings[str(member)][parameter['name']] = parameter['value_si']
        for request in parameter_set['checks']:
            cases = _strength_cases(request['load_list'], design['envelopes'])
            for key in request['members']:
                member = str(key)
                if not cases or settings[member].get('TRACK') == 4:
                    continue
                try:
                    row = mapped['mechanics'][member]
                    section = source_design_section(row)
                    if section is None:
                        raise ValueError('Source section needs qualified EC3 geometry and moduli')
                    result = _governing_member(member, row, section, settings[member], cases, solution, factors, primary_actions, supports)
                except (KeyError, ValueError, OverflowError) as error:
                    holds.append({'member': member, 'record_id': request['record_id'], 'reason': str(error)})
                    continue
                if result:
                    previous = members.get(member, result)
                    governing = max(previous, result, key=lambda row: row['utilization'])
                    # A lower-utilization check can have a stricter source RATIO.
                    members[member] = {
                        **governing,
                        'within_source_limit': previous['within_source_limit'] and result['within_source_limit'],
                    }
    return {'status': 'REVIEW_ONLY', 'members': members, 'holds': holds}
