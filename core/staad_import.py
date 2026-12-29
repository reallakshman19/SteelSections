"""Source-preserving, bounded STAAD text import. No solver is invoked here.

The reader emits a typed, inspectable IR and a disposition for every logical
statement. Unrecognized commands are retained and prohibit analysis; they are
never silently discarded. All normalized engineering quantities use kN and m
in the *source* global axis convention; SI-02 handles coordinate transforms.
"""
from __future__ import annotations
import hashlib
import math
import re
import shlex
from dataclasses import dataclass
from typing import Iterable

SCHEMA = 'steel-sections/staad-source-ir/v1'
MAX_BYTES = 16 * 1024 * 1024
MAX_RECORDS = 350_000
MAX_LIST = 100_000
MAX_TOTAL_SELECTIONS = 500_000
MAX_ID = 2_147_483_647
NUM = re.compile(r'^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?$')
INT = re.compile(r'^\d+$')
DOF = ('FX', 'FY', 'FZ', 'MX', 'MY', 'MZ')
LENGTH = {'METER': 1., 'METERS': 1., 'METRE': 1., 'METRES': 1., 'M': 1.,
          'MM': .001, 'CM': .01, 'INCH': .0254, 'INCHES': .0254,
          'IN': .0254, 'FEET': .3048, 'FOOT': .3048, 'FT': .3048}
FORCE = {'KN': 1., 'NEWTON': .001, 'NEWTONS': .001, 'N': .001,
         'KIP': 4.4482216152605, 'KIPS': 4.4482216152605,
         'POUND': .0044482216152605, 'POUNDS': .0044482216152605,
         'LB': .0044482216152605, 'LBS': .0044482216152605}
PROP_POWER = {'AX': 2, 'IX': 4, 'IY': 4, 'IZ': 4, 'AY': 2, 'AZ': 2,
              'YD': 1, 'ZD': 1, 'YB': 1, 'ZB': 1, 'C1': 1, 'C2': 1}
AXES = ('X', 'Y', 'Z', 'GX', 'GY', 'GZ', 'PX', 'PY', 'PZ')
JOB_START = ('START', 'JOB', 'INFORMATION')
JOB_END = ('END', 'JOB', 'INFORMATION')
MATERIAL_ENDS = {('END', 'DEFINE', 'MATERIAL'), ('END', 'MATERIAL'), ('END', 'MATERIAL', 'DEFINITION')}
UBC_PARAMETERS = {'ZONE', 'I', 'RWX', 'RWZ', 'STYP', 'NA', 'NV', 'CT', 'PX', 'PZ'}
DESIGN_LENGTHS = {'LY', 'LZ', 'UNL'}
STRENGTH_ENVELOPE_TYPES = frozenset({'STRESS', 'STRENGTH'})
DESIGN_PARAMETERS = DESIGN_LENGTHS | {
    'KY', 'KZ', 'DFF', 'CAN', 'RATIO', 'TRACK', 'BEAM', 'PY', 'FYLD', 'FU', 'DJ1', 'DJ2', 'TORSION', 'SGR',
    'UNF', 'C1', 'ALPHA', 'BETA',
}

class SourceError(ValueError):
    pass

@dataclass(frozen=True)
class Statement:
    line_start: int
    line_end: int
    text: str
    tokens: tuple[str, ...]
    comment: bool = False

def numeric(s: str) -> float:
    if not NUM.fullmatch(s): raise SourceError(f'Expected finite number, got {s!r}')
    value = float(s)
    if not math.isfinite(value) or abs(value)>1e100: raise SourceError('Nonfinite or excessive numeric value')
    return value

def ident(s: str) -> int:
    if not INT.fullmatch(s) or len(s) > 10: raise SourceError(f'Expected positive STAAD ID, got {s!r}')
    i = int(s)
    if not 1 <= i <= MAX_ID: raise SourceError('STAAD ID outside bounded positive integer range')
    return i

def _semicolon(line: str) -> list[str]:
    # Semicolons inside a quoted TITLE must remain part of that title.
    out, buf, quote = [], [], None
    for ch in line:
        if ch == '"':
            quote = ch if quote is None else None
        if ch == ';' and quote is None:
            out.append(''.join(buf).strip()); buf = []
        else: buf.append(ch)
    out.append(''.join(buf).strip())
    if quote: raise SourceError('Unterminated quoted command')
    return [x for x in out if x]

def statements(text: str) -> Iterable[Statement]:
    if not isinstance(text, str) or len(text.encode('utf-8')) > MAX_BYTES:
        raise SourceError('STAAD text exceeds the bounded 16 MiB input profile')
    if '\x00' in text: raise SourceError('Binary/NUL data is not STAAD text')
    pending, start, count = '', 0, 0
    in_job = False
    for number, raw in enumerate(text.removeprefix('\ufeff').splitlines(), 1):
        line = raw.strip()
        if not line: continue
        if line.startswith('*'):
            count += 1
            if count > MAX_RECORDS: raise SourceError('Logical statement budget exceeded')
            yield Statement(number, number, raw, (), True); continue
        if len(raw) > 65536: raise SourceError(f'Physical line {number} too long')
        if in_job:
            # Job information is opaque text. Quotes, semicolons and trailing
            # hyphens here have no command syntax.
            count += 1
            if count > MAX_RECORDS:
                raise SourceError('Logical statement budget exceeded')
            tokens = tuple(line.split())
            if tuple(token.upper() for token in tokens) == JOB_END:
                in_job = False
            yield Statement(number, number, raw, tokens)
            continue
        if not pending: start = number
        continued = bool(re.search(r'\s-\s*$', line))
        pending += (' ' if pending else '') + (line[:-1].rstrip() if continued else line)
        if len(pending) > 262144: raise SourceError(f'Logical line from {start} too long')
        if continued: continue
        for part in _semicolon(pending):
            count += 1
            if count > MAX_RECORDS: raise SourceError('Logical statement budget exceeded')
            # STAAD titles can contain ordinary apostrophes; only double quotes delimit.
            lexer = shlex.shlex(part, posix=True); lexer.whitespace_split = True
            lexer.commenters = ''; lexer.quotes = '"'; lexer.escape = ''
            try: tokens = tuple(lexer)
            except ValueError as exc: raise SourceError(f'Line {start}: {exc}') from exc
            if len(tokens) > MAX_LIST: raise SourceError(f'Line {start}: token budget exceeded')
            if tokens:
                command = tuple(token.upper() for token in tokens)
                if command == JOB_START:
                    in_job = True
                elif in_job and command == JOB_END:
                    in_job = False
                yield Statement(start, number, part, tokens)
        pending = ''
    if pending: raise SourceError(f'Unterminated continuation at line {start}')

def expand_ids(tokens, *, universe=(), groups=None):
    """Positive IDs, inclusive TO/BY; no implicit duplicate removal or guessing."""
    if not tokens: raise SourceError('Empty entity list')
    groups = groups or {}
    out = []; i = 0
    while i < len(tokens):
        s = tokens[i].upper(); i += 1
        if s == 'ALL': values = list(universe)
        elif s.startswith('_'):
            if s not in groups: raise SourceError(f'Unknown group {s}')
            values = groups[s]
        else:
            a = ident(s); values = [a]
            if i < len(tokens) and tokens[i].upper() == 'TO':
                if i + 1 >= len(tokens): raise SourceError('TO missing end ID')
                b = ident(tokens[i+1]); i += 2; step = 1
                if i < len(tokens) and tokens[i].upper() == 'BY':
                    if i + 1 >= len(tokens): raise SourceError('BY missing step')
                    step = ident(tokens[i+1]); i += 2
                if b < a or (b - a)//step + 1 > MAX_LIST: raise SourceError('Invalid or excessive TO/BY range')
                values = range(a, b+1, step)
        if len(out) + len(values) > MAX_LIST: raise SourceError('Expanded entity list budget exceeded')
        out.extend(values)
    if not out or len(out) != len(set(out)): raise SourceError('Empty or duplicated selector IDs')
    u = set(universe)
    if u and set(out)-u: raise SourceError('Selector references undefined entity IDs')
    return out

def _unit_scale(tokens, previous):
    l, f = previous.get('length_m'), previous.get('force_kn')
    found = set()
    for s in tokens:
        if s in LENGTH and 'length' not in found: l = LENGTH[s]; found.add('length')
        elif s in FORCE and 'force' not in found: f = FORCE[s]; found.add('force')
        else: raise SourceError(f'Unsupported or duplicate UNIT token {s}')
    if not found or l is None or f is None: raise SourceError('Both length and force units must be explicit before numeric records')
    return {'length_m': l, 'force_kn': f, 'source_tokens': list(tokens)}


def _material_scales(length_m, force_kn):
    stress = force_kn / length_m**2
    return {
        'E': stress, 'G': stress, 'DENSITY': force_kn / length_m**3,
        'POISSON': 1.0, 'ALPHA': 1.0, 'DAMP': 1.0,
    }


def parse_staad(text: str) -> dict:
    """Parse a strict supported linear-frame subset and preserve all other input."""
    if not isinstance(text,str): raise SourceError('STAAD source must be text')
    ir = {'schema': SCHEMA, 'source_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
          'source_bytes_utf8': len(text.encode('utf-8')), 'records': [], 'issues': [],
          'structure': None, 'up_axis': 'Y', 'shear_deformation': 'STAAD_DEFAULT',
          'nodes': {}, 'members': {}, 'properties': {}, 'constants': [], 'materials': {}, 'groups': {},
          'releases': [], 'trusses': {}, 'supports': {}, 'load_cases': {}, 'combinations': {},
          'analysis': [], 'changes': [], 'ubc_definition': None, 'wind_profiles': {},
          'design': {'envelopes': {}, 'load_lists': [], 'parameter_sets': []}, 'finished': False}
    units = {}; state = None; case = None; group_kind = None; table_region = None
    active_material = None
    active_wind_type = None
    active_load_list = None
    parameter_set = None
    expanded_count=0
    def issue(rec, msg, disposition='unsupported'):
        rec['disposition'] = disposition
        ir['issues'].append({'record_id': rec['id'], 'line_start': rec['line_start'],
                             'line_end': rec['line_end'], 'severity': 'HOLD', 'reason': msg})
    def require_units():
        if not units: raise SourceError('Numeric engineering input without a qualified UNIT statement')
        return units['length_m'], units['force_kn']
    def bounded_select(t, roster, groups=None):
        nonlocal expanded_count
        if expanded_count>=MAX_TOTAL_SELECTIONS:raise SourceError('Cumulative expanded entity budget exceeded')
        result=expand_ids(t,universe=roster,groups=groups)
        expanded_count+=len(result)
        if expanded_count>MAX_TOTAL_SELECTIONS:
            raise SourceError('Cumulative expanded entity budget exceeded')
        return result
    def select(t,kind):
        roster=ir['nodes'] if kind=='joint' else ir['members']
        if not roster: raise SourceError('Entity assignments require explicit geometry first')
        groups={k:v['ids'] for k,v in ir['groups'].items() if v['kind']==kind}
        return bounded_select(t, roster, groups)
    def select_loads(t):
        roster = [*ir['load_cases'], *ir['combinations']]
        if not roster:
            raise SourceError('Load selection requires declared source cases')
        return bounded_select(t, roster)
    def add_assignment(dst, ids, value, record):
        if any(i in dst for i in ids): raise SourceError('Repeated assignment needs explicit reconciliation; prior assignment preserved')
        for i in ids: dst[i]={**value,'record_id':record['id']}
    def source_case():
        if case not in ir['load_cases']: raise SourceError('Load item without an active primary case')
        return ir['load_cases'][case]
    for stmt in statements(text):
        rec={'id':len(ir['records'])+1,'line_start':stmt.line_start,'line_end':stmt.line_end,
             'text':stmt.text,'tokens':list(stmt.tokens),'unit_context':dict(units),'section':state,'disposition':'mapped'}
        ir['records'].append(rec)
        if stmt.comment: rec['disposition']='comment'; continue
        toks=list(stmt.tokens); t=[s.upper() for s in toks]; k=t[0]; r=rec['id']
        try:
            if ir['finished']: raise SourceError('Command appears after FINISH')
            if state == 'job':
                rec['disposition'] = 'retained'
                if tuple(t) == JOB_END:
                    state = None
                continue
            if k=='STAAD':
                if ir['structure'] or len(t)<2: raise SourceError('Duplicate or incomplete STAAD header')
                ir['structure']=t[1]
                if t[1]!='SPACE': issue(rec,'Only STAAD SPACE frame analysis is qualified; retain other geometry for review')
                state=None;continue
            if not ir['structure']: raise SourceError('STAAD header must precede model records')
            if k=='UNIT':units=_unit_scale(t[1:],units);rec['new_units']=dict(units);continue
            if state == 'materials':
                if tuple(t) in MATERIAL_ENDS:
                    active_material = state = None
                    continue
                if k in ('ISOTROPIC', '2DORTHOTROPIC', 'ORTHOTROPIC'):
                    active_material = None
                    if k != 'ISOTROPIC' or len(t) != 2 or not t[1]:
                        raise SourceError('Expected a named isotropic material definition')
                    if t[1] in ir['materials']:
                        raise SourceError('Duplicate named material definition')
                    active_material = {
                        'name': toks[1], 'record_id': r, 'values_si': {}, 'value_record_ids': {},
                        'material_type': None, 'strength_si': {},
                    }
                    ir['materials'][t[1]] = active_material
                    continue
                if active_material is None:
                    raise SourceError('Material property without a named isotropic definition')
                length, force = require_units()
                scales = _material_scales(length, force)
                if k in scales:
                    if len(t) != 2 or k in active_material['values_si']:
                        raise SourceError('Invalid or duplicate material property ' + k)
                    active_material['values_si'][k] = numeric(t[1]) * scales[k]
                    active_material['value_record_ids'][k] = r
                elif k == 'TYPE' and len(t) == 2 and active_material['material_type'] is None:
                    active_material['material_type'] = t[1]
                    active_material['type_record_id'] = r
                elif k == 'STRENGTH' and len(t) > 1 and len(t) % 2 == 1:
                    strengths = {}
                    existing = active_material['strength_si']
                    for key, value in zip(t[1::2], t[2::2]):
                        if key not in ('FY', 'FU', 'FCU', 'RY', 'RT') or key in existing or key in strengths:
                            raise SourceError('Unsupported or duplicate material strength ' + key)
                        scale = 1.0 if key in ('RY', 'RT') else force / length**2
                        strengths[key] = numeric(value) * scale
                    existing.update(strengths)
                    active_material.setdefault('strength_record_ids', []).append(r)
                else:
                    raise SourceError('Unsupported isotropic material property ' + k)
                continue
            if t == ['DEFINE', 'MATERIAL', 'START']:
                state = 'materials'
                active_material = None
                continue
            if t == ['DEFINE', 'UBC', 'LOAD']:
                if ir['ubc_definition'] is not None:
                    raise SourceError('Repeated UBC definition needs review')
                ir['ubc_definition'] = {'parameters': {}, 'weights': [], 'record_id': r}
                state = 'ubc'
                continue
            if state == 'ubc' and k == 'ZONE':
                definition = ir['ubc_definition']
                if definition['parameters'] or len(t) % 2:
                    raise SourceError('Invalid or repeated UBC parameters')
                parameters = {}
                for key, value in zip(t[::2], t[1::2]):
                    if key not in UBC_PARAMETERS or key in parameters:
                        raise SourceError('Unsupported or repeated UBC parameter ' + key)
                    parameters[key] = numeric(value)
                definition['parameters'] = parameters
                definition['parameter_record_id'] = r
                continue
            if state == 'ubc' and k == 'SELFWEIGHT':
                if len(t) != 2 or ir['ubc_definition']['weights']:
                    raise SourceError('Unsupported or repeated UBC self-weight definition')
                ir['ubc_definition']['weights'].append({'factor': numeric(t[1]), 'record_id': r})
                continue
            if t == ['DEFINE', 'WIND', 'LOAD']:
                state = 'wind_definition'
                active_wind_type = None
                continue
            if state == 'wind_definition' and k == 'TYPE':
                if len(t) < 2:
                    raise SourceError('Missing wind profile ID')
                active_wind_type = ident(t[1])
                if active_wind_type in ir['wind_profiles']:
                    raise SourceError('Duplicate wind profile ID')
                ir['wind_profiles'][active_wind_type] = {'record_id': r, 'title': ' '.join(toks[2:])}
                continue
            if state == 'wind_definition' and k == 'INT':
                length, force = require_units()
                if active_wind_type is None:
                    raise SourceError('Wind intensity requires a defined TYPE')
                profile = ir['wind_profiles'][active_wind_type]
                split = t.index('HEIG')
                intensity = [numeric(value) * force / length**2 for value in t[1:split]]
                heights = [numeric(value) * length for value in t[split+1:]]
                if ('heights_m' in profile or not heights or len(heights) != len(intensity)
                        or min(heights) < 0 or min(intensity) < 0
                        or any(a >= b for a, b in zip(heights, heights[1:]))):
                    raise SourceError('Invalid stepped wind intensity and height table')
                profile.update({'heights_m': heights, 'intensity_kn_m2': intensity, 'intensity_record_id': r})
                continue
            if t[:2]==['INPUT','WIDTH'] and len(t)==3:ident(t[2]);rec['disposition']='retained';continue
            if t in (['SET','Y','UP'],['SET','Z','UP']):
                if ir['nodes']: raise SourceError('Vertical axis must be declared before coordinates')
                ir['up_axis']=t[1];continue
            if t==['SET','SHEAR']:ir['shear_deformation']='OMIT_SHEAR_DISTORTION';continue
            if tuple(t) == JOB_START:
                state = 'job'
                rec['disposition'] = 'retained'
                continue
            if t==['FINISH']:ir['finished']=True;state=None;continue
            if t==['START','GROUP','DEFINITION']:state='groups';group_kind=None;continue
            if t==['END','GROUP','DEFINITION'] and state=='groups':state=None;continue
            if state=='groups':
                if t in (['JOINT'],['MEMBER'],['FLOOR']):group_kind=t[0].lower();continue
                if not group_kind or not k.startswith('_') or k in ir['groups']:raise SourceError('Invalid or duplicate group definition')
                ir['groups'][k]={'kind':group_kind,'ids':select(t[1:],group_kind),'record_id':r};continue
            if t == ['DEFINE', 'ENVELOPE']:
                state = 'envelopes'
                continue
            if state == 'envelopes':
                if t == ['END', 'DEFINE', 'ENVELOPE']:
                    state = None
                    continue
                idx = t.index('ENVELOPE')
                if (len(t) != idx + 4 or t[idx+2] != 'TYPE'
                        or t[-1] not in STRENGTH_ENVELOPE_TYPES | {'SERVICEABILITY'}):
                    raise SourceError('Unsupported design envelope')
                envelope = ident(t[idx+1])
                if envelope in ir['design']['envelopes']:
                    raise SourceError('Repeated design envelope ID')
                ir['design']['envelopes'][envelope] = {
                    'case_ids': select_loads(t[:idx]), 'type': t[-1], 'record_id': r,
                }
                continue
            if t[:2] == ['LOAD', 'LIST']:
                if t[2:3] in (['ENV'], ['ENVELOPE']):
                    if not ir['design']['envelopes']:
                        raise SourceError('Load list requires declared design envelopes')
                    ids = bounded_select(t[3:], ir['design']['envelopes'])
                    active_load_list = {'envelope_ids': ids, 'record_id': r}
                else:
                    active_load_list = {'case_ids': select_loads(t[2:]), 'record_id': r}
                ir['design']['load_lists'].append(active_load_list)
                state = None
                continue
            if t[:4] == ['STEEL', 'MEMBER', 'TAKE', 'OFF']:
                select(t[5:] if t[4:5] in (['MEMB'], ['MEMBER']) else t[4:], 'member')
                rec['disposition'] = 'retained'
                continue
            if k == 'PARAMETER' and len(t) == 2:
                parameter_set = {'id': ident(t[1]), 'record_id': r, 'code': None, 'parameters': [], 'checks': []}
                ir['design']['parameter_sets'].append(parameter_set)
                state = 'design_parameters'
                continue
            if state == 'design_parameters':
                if k == 'CODE' and len(t) > 1 and parameter_set['code'] is None:
                    parameter_set['code'] = ' '.join(t[1:])
                    parameter_set['code_record_id'] = r
                    continue
                if k in DESIGN_PARAMETERS and len(t) >= 3:
                    length, force = require_units()
                    value = numeric(t[1])
                    if k in DESIGN_LENGTHS:
                        value *= length
                    elif k in ('PY', 'FYLD', 'FU'):
                        value *= force / length**2
                    elif k in ('DJ1', 'DJ2'):
                        value = ident(t[1])
                        if value not in ir['nodes']:
                            raise SourceError('Design deflection joint is not in the source geometry')
                    members = select(t[3:] if t[2] in ('MEMBER', 'MEMB') else t[2:], 'member')
                    parameter_set['parameters'].append({'name': k, 'value_si': value, 'members': members, 'record_id': r})
                    continue
                if t[:2] == ['CHECK', 'CODE']:
                    members = select(t[3:] if t[2:3] in (['MEMB'], ['MEMBER']) else t[2:], 'member')
                    parameter_set['checks'].append({'members': members, 'load_list': active_load_list, 'record_id': r})
                    continue
            headings={('JOINT','COORDINATES'):'nodes',('MEMBER','INCIDENCES'):'members',('CONSTANTS',):'constants',
                      ('MEMBER','RELEASE'):'releases',('MEMBER','TRUSS'):'trusses',('SUPPORTS',):'supports',
                      ('JOINT','LOAD'):'joint_load',('MEMBER','LOAD'):'member_load',
                      ('TEMP','LOAD'):'temperature_load',('TEMPERATURE','LOAD'):'temperature_load'}
            if tuple(t) in headings:state=headings[tuple(t)];rec['section']=state;continue
            if t[:2]==['MEMBER','PROPERTY']:
                state='properties';table_region=' '.join(t[2:]) or None;rec['section']=state;continue
            if t[:2]==['LOAD','COMB'] or t[:2]==['LOAD','COMBINATION']:
                if len(t)<3:raise SourceError('Missing combination ID')
                case=ident(t[2]);
                if case in ir['load_cases'] or case in ir['combinations']:raise SourceError('Duplicate load-case ID')
                ir['combinations'][case]={'kind':'RESULT_COMBINATION','title':' '.join(toks[3:]),'factors':{},'record_id':r};state='combo';continue
            if k=='LOAD' and len(t)>1 and INT.fullmatch(t[1]):
                case=ident(t[1]);
                if case in ir['load_cases'] or case in ir['combinations']:raise SourceError('Duplicate load-case ID')
                ir['load_cases'][case]={'title':' '.join(toks[2:]),'joint':[],'member':[],'selfweight':[],'repeat_factors':{},'record_id':r};state='load';continue
            if t[:2] == ['UBC', 'LOAD']:
                target = source_case()
                if len(t) != 4 or t[2] not in ('X', 'Z') or 'ubc' in target:
                    raise SourceError('Unsupported or repeated UBC load application')
                target['ubc'] = {'axis': t[2], 'factor': numeric(t[3]), 'record_id': r}
                state = 'load'
                continue
            if t[:2] == ['WIND', 'LOAD']:
                target = source_case()
                length, _ = require_units()
                if len(t) < 7 or t[2] not in ('X', 'Y', 'Z') or t[4] != 'TYPE' or t[-1] != 'OPEN':
                    raise SourceError('Only directed TYPE wind on open structures is qualified')
                profile = ident(t[5])
                spec = t[6:-1]
                if profile not in ir['wind_profiles'] or len(spec) % 3:
                    raise SourceError('Unknown wind profile or incomplete wind range')
                ranges = {}
                for axis, lower, upper in zip(spec[::3], spec[1::3], spec[2::3]):
                    if axis not in ('XR', 'YR', 'ZR') or axis in ranges:
                        raise SourceError('Unsupported or duplicate wind range axis')
                    lo, hi = numeric(lower) * length, numeric(upper) * length
                    if lo > hi:
                        raise SourceError('Reversed wind range limits')
                    ranges[axis] = [lo, hi]
                target.setdefault('wind', []).append({
                    'axis': t[2], 'factor': numeric(t[3]), 'profile': profile, 'ranges': ranges, 'record_id': r,
                })
                state = 'load'
                continue
            if t == ['ONEWAY', 'LOAD']:
                source_case()
                state = 'oneway_load'
                continue
            if state == 'oneway_load' and k.startswith('_'):
                length, force = require_units()
                group = ir['groups'].get(k)
                if (len(t) != 6 or t[1] != 'ONE' or t[3] not in ('GX', 'GY', 'GZ') or t[4] != 'TOWARDS'
                        or group is None or group['kind'] != 'floor'):
                    raise SourceError('Expected a FLOOR group, uniform pressure, global direction and TOWARDS member')
                toward = ident(t[5])
                if toward not in group['ids']:
                    raise SourceError('ONEWAY TOWARDS member is outside the floor group')
                source_case().setdefault('oneway', []).append({
                    'group': k, 'axis': t[3][1], 'pressure_kn_m2': numeric(t[2]) * force / length**2,
                    'toward': toward, 'record_id': r,
                })
                continue
            if t==['REPEAT','LOAD']:
                source_case();state='repeat';continue
            if k=='SELFWEIGHT':
                target=source_case();l,f=require_units()
                if len(t)<3 or t[1] not in ('X','Y','Z'):raise SourceError('Unsupported SELFWEIGHT direction')
                factor=numeric(t[2]);ids=select(t[4:] if len(t)>3 and t[3]=='LIST' else t[3:],'member') if len(t)>3 else select(['ALL'],'member')
                target['selfweight'].append({'axis':t[1],'factor':factor,'members':ids,'record_id':r});state='load';continue
            if t[:2]==['PERFORM','ANALYSIS']:
                if t[2:] not in ([],['PRINT','STATICS','CHECK'],['PRINT','ALL']):issue(rec,'Nonqualified PERFORM ANALYSIS options')
                previous = ir['analysis'][-1]['record_id'] if ir['analysis'] else 0
                case_ids = [i for i, row in ir['load_cases'].items() if row['record_id'] > previous]
                combination_ids = [i for i, row in ir['combinations'].items() if row['record_id'] > previous]
                ir['analysis'].append({'kind':'LINEAR','options':t[2:],'record_id':r,
                                       'case_ids':case_ids,'combination_ids':combination_ids});state=None;continue
            if t == ['CHANGE']:
                if not ir['analysis'] or state is not None or (
                    ir['changes'] and ir['changes'][-1]['after_analysis'] == ir['analysis'][-1]['record_id']
                ):
                    raise SourceError('CHANGE requires a completed analysis stage')
                ir['changes'].append({'record_id': r, 'after_analysis': ir['analysis'][-1]['record_id']})
                continue
            if k=='PRINT': rec['disposition']='retained';continue
            if k in ('PDELTA','PUSHOVER','CHANGE','CHECK','SELECT','PARAMETER','DEFINE','ELEMENT','FLOOR','AREA','WIND','SEISMIC','SPECTRUM','CUT','MEMBER','LOAD','SET') and not INT.fullmatch(k) and not (state=='constants' and k=='MATERIAL'):
                issue(rec,f'Unsupported command or section: {stmt.text}');state='unsupported';continue
            if state=='nodes':
                if len(ir['nodes'])>=MAX_LIST:raise SourceError('Explicit node budget exceeded')
                l,_=require_units()
                if len(t)!=4:raise SourceError('Expected explicit node ID and three coordinates (generated coordinates not inferred)')
                i=ident(t[0]);xyz=[numeric(x)*l for x in t[1:]];add_assignment(ir['nodes'],[i],{'xyz_source_m':xyz},rec)
            elif state=='members':
                if len(ir['members'])>=MAX_LIST:raise SourceError('Explicit member budget exceeded')
                if len(t)!=3:raise SourceError('Expected explicit member ID and two endpoint node IDs')
                i,a,b=map(ident,t)
                if a==b or a not in ir['nodes'] or b not in ir['nodes']:raise SourceError('Invalid or undefined member endpoints')
                add_assignment(ir['members'],[i],{'i':a,'j':b},rec)
            elif state=='properties':
                l,_=require_units();idx=next((i for i,v in enumerate(t) if v in ('PRIS','TABLE','UPTABLE')),None)
                if idx is None:raise SourceError('Unsupported member property syntax')
                ids=select(t[:idx],'member');rest=t[idx:]
                if rest[0]=='PRIS':
                    if len(rest)<3 or len(rest)%2!=1:raise SourceError('Incomplete PRIS property pairs')
                    props={}
                    for a,b in zip(rest[1::2],rest[2::2]):
                        if a not in PROP_POWER or a in props:raise SourceError('Unknown or duplicate PRIS property '+a)
                        val=numeric(b)*l**PROP_POWER[a]
                        if val<=0:raise SourceError('Nonpositive PRIS property '+a)
                        props[a]=val
                    val={'kind':'PRIS','properties_si':props}
                elif rest[:4] == ['TABLE', 'ST', 'PIPE', 'OD'] and len(rest) == 7 and rest[5] == 'ID':
                    outside, inside = numeric(rest[4]) * l, numeric(rest[6]) * l
                    from core.staad_european_sections import parametric_pipe_property
                    val = parametric_pipe_property(outside, inside, table_region)
                else:val={'kind':rest[0],'table_region':table_region,'tokens':toks[idx+1:]};rec['disposition']='requires_mapping'
                add_assignment(ir['properties'],ids,val,rec)
            elif state=='constants':
                l,f=require_units();sizes={**_material_scales(l,f),'BETA':1.}
                if k in sizes:
                    if len(t)<3:raise SourceError('Missing value or assignment for '+k)
                    ids=select(t[3:] if t[2] in ('MEMBER','MEMB') else t[2:],'member');v=numeric(t[1])*sizes[k]
                    ir['constants'].append({'kind':k,'value_si':v,'members':ids,'record_id':r})
                elif k=='REF' and len(t)>=6 and t[4] in ('MEMBER','MEMB'):
                    ir['constants'].append({'kind':'REF_POINT','value_si':[numeric(v)*l for v in t[1:4]],'members':select(t[5:],'member'),'record_id':r})
                elif k=='MATERIAL' and len(t)>=3:
                    ir['constants'].append({'kind':'MATERIAL','name':toks[1],'members':select(t[3:] if t[2] in ('MEMBER','MEMB') else t[2:],'member'),'record_id':r})
                    if t[1] not in ir['materials']:
                        rec['disposition'] = 'requires_mapping'
                else:raise SourceError('Unsupported material or orientation syntax')
            elif state=='releases':
                idx=next((i for i,v in enumerate(t) if v in ('START','END')),None)
                if idx is None:raise SourceError('Member release requires START or END')
                ids=select(t[:idx],'member');flags=t[idx+1:]
                if not flags or len(set(flags))!=len(flags) or any(x not in DOF for x in flags):raise SourceError('Unsupported member release flags or partial release')
                ir['releases'].extend({'member':i,'end':t[idx],'released':[d in flags for d in DOF],'record_id':r} for i in ids)
            elif state == 'trusses':
                add_assignment(ir['trusses'], select(t, 'member'), {}, rec)
            elif state=='supports':
                l,f=require_units();idx=next((i for i,v in enumerate(t) if v in ('FIXED','PINNED')),None)
                if idx is None:raise SourceError('Unsupported support type')
                ids=select(t[:idx],'joint');rest=t[idx:];fixed=[True]*6;spring={}
                if rest==['PINNED']:fixed[3:]=[False]*3
                elif rest!=['FIXED']:
                    if rest[:2]!=['FIXED','BUT']:raise SourceError('Unsupported support flags')
                    i=2;seen=set();saw_spring=False
                    while i<len(rest):
                        token=rest[i];d=token.removeprefix('K')
                        if d not in DOF or d in seen:raise SourceError('Unknown or duplicate support DOF '+token)
                        seen.add(d);j=DOF.index(d);fixed[j]=False;i+=1
                        if token.startswith('K'):
                            saw_spring=True
                            if i>=len(rest):raise SourceError('Missing spring stiffness')
                            value=numeric(rest[i])*(f/l if j<3 else f*l*180/math.pi);i+=1
                            if value<=0:raise SourceError('Nonpositive support spring stiffness')
                            spring[d]=value
                        elif saw_spring:raise SourceError('Free DOF must precede spring tokens')
                add_assignment(ir['supports'],ids,{'fixed':fixed,'springs_kn_m_or_knm_rad':spring},rec)
            elif state=='joint_load':
                _,f=require_units();l=units['length_m'];idx=next((i for i,v in enumerate(t) if v in DOF),None)
                if idx is None:raise SourceError('Expected joint load components')
                ids=select(t[:idx],'joint');rest=t[idx:];vals={}
                if len(rest)%2:raise SourceError('Missing joint load component value')
                for a,b in zip(rest[::2],rest[1::2]):
                    if a not in DOF or a in vals:raise SourceError('Unsupported or duplicate joint load component')
                    vals[a]=numeric(b)*f*(l if a.startswith('M') else 1)
                source_case()['joint'].extend({'node':i,'actions':vals,'record_id':r} for i in ids)
            elif state == 'temperature_load':
                idx = t.index('TEMP') if 'TEMP' in t else None
                if idx is None or idx == 0 or len(t) - idx not in (2, 3, 4):
                    raise SourceError('Member temperature load needs TEMP and up to three temperature differences')
                ids = select(t[:idx], 'member')
                values = [numeric(value) for value in t[idx+1:]]
                delta, gradient_y, gradient_z = (values + [0.0, 0.0])[:3]
                source_case().setdefault('temperature', []).extend(
                    {'member': member, 'delta': delta, 'gradient_y': gradient_y, 'gradient_z': gradient_z,
                     'record_id': r} for member in ids
                )
            elif state=='member_load':
                l,f=require_units();idx=next((i for i,v in enumerate(t) if v in ('CON','CMOM','UNI','TRAP')),None)
                if idx is None:raise SourceError('Unsupported member load type')
                ids=select(t[:idx],'member');rest=t[idx:];kind=rest[0]
                if len(rest)<3 or rest[1] not in AXES:raise SourceError('Unsupported member load direction')
                vals=[numeric(s) for s in rest[2:]];count={ 'CON':(1,2),'CMOM':(1,2),'UNI':(1,3),'TRAP':(2,4)}[kind]
                if len(vals) not in count:raise SourceError('Unsupported member load interval or offset')
                if kind=='TRAP': vals=[vals[0]*f/l,vals[1]*f/l,*[v*l for v in vals[2:]]]
                else: vals=[vals[0]*(f/l if kind=='UNI' else f*l if kind=='CMOM' else f),*[v*l for v in vals[1:]]]
                source_case()['member'].extend({'member':i,'kind':kind,'axis':rest[1],'values_si':vals,'record_id':r} for i in ids)
            elif state in ('combo','repeat'):
                if len(t)%2:raise SourceError('Incomplete load factor pair')
                dest=ir['combinations'][case]['factors'] if state=='combo' else source_case()['repeat_factors'];vals={}
                for a,b in zip(t[::2],t[1::2]):
                    i=ident(a)
                    if i==case or i in vals or i in dest or i not in ir['load_cases'] and i not in ir['combinations']:raise SourceError('Invalid, duplicate or forward load-case factor')
                    vals[i]=numeric(b)
                dest.update(vals)
            else:issue(rec,f'Unmapped command: {stmt.text}')
        except (SourceError, ValueError, IndexError, TypeError) as exc:
            issue(rec,str(exc),'invalid')
    if state == 'job':
        ir['issues'].append({'record_id': None, 'severity': 'HOLD', 'reason': 'Missing END JOB INFORMATION'})
    if state == 'materials':
        ir['issues'].append({'record_id': None, 'severity': 'HOLD', 'reason': 'Missing END DEFINE MATERIAL'})
    if not ir['finished']:ir['issues'].append({'record_id':None,'severity':'HOLD','reason':'Missing FINISH'})
    if not ir['nodes'] or not ir['members']:ir['issues'].append({'record_id':None,'severity':'HOLD','reason':'No explicit spatial member graph'})
    ir['coverage']={d:sum(z['disposition']==d for z in ir['records']) for d in ('mapped','retained','comment','requires_mapping','invalid','unsupported')}
    ir['parse_status']='REVIEW' if ir['issues'] or ir['coverage']['requires_mapping'] else 'PARSED'
    ir['solve_ready']=False
    return ir
