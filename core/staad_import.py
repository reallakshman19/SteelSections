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
    for number, raw in enumerate(text.removeprefix('\ufeff').splitlines(), 1):
        line = raw.strip()
        if not line: continue
        if line.startswith('*'):
            count += 1
            if count > MAX_RECORDS: raise SourceError('Logical statement budget exceeded')
            yield Statement(number, number, raw, (), True); continue
        if len(raw) > 65536: raise SourceError(f'Physical line {number} too long')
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
            if tokens: yield Statement(start, number, part, tokens)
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

def parse_staad(text: str) -> dict:
    """Parse a strict supported linear-frame subset and preserve all other input."""
    if not isinstance(text,str): raise SourceError('STAAD source must be text')
    ir = {'schema': SCHEMA, 'source_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
          'source_bytes_utf8': len(text.encode('utf-8')), 'records': [], 'issues': [],
          'structure': None, 'up_axis': 'Y', 'shear_deformation': 'STAAD_DEFAULT',
          'nodes': {}, 'members': {}, 'properties': {}, 'constants': [], 'groups': {},
          'releases': [], 'supports': {}, 'load_cases': {}, 'combinations': {},
          'analysis': [], 'finished': False}
    units = {}; state = None; case = None; group_kind = None; table_region = None
    expanded_count=0
    def issue(rec, msg, disposition='unsupported'):
        rec['disposition'] = disposition
        ir['issues'].append({'record_id': rec['id'], 'line_start': rec['line_start'],
                             'line_end': rec['line_end'], 'severity': 'HOLD', 'reason': msg})
    def require_units():
        if not units: raise SourceError('Numeric engineering input without a qualified UNIT statement')
        return units['length_m'], units['force_kn']
    def select(t,kind):
        nonlocal expanded_count
        if expanded_count>=MAX_TOTAL_SELECTIONS:raise SourceError('Cumulative expanded entity budget exceeded')
        roster=ir['nodes'] if kind=='joint' else ir['members']
        if not roster: raise SourceError('Entity assignments require explicit geometry first')
        groups={k:v['ids'] for k,v in ir['groups'].items() if v['kind']==kind}
        result=expand_ids(t,universe=roster,groups=groups)
        expanded_count+=len(result)
        if expanded_count>MAX_TOTAL_SELECTIONS:
            raise SourceError('Cumulative expanded entity budget exceeded')
        return result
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
            if k=='STAAD':
                if ir['structure'] or len(t)<2: raise SourceError('Duplicate or incomplete STAAD header')
                ir['structure']=t[1]
                if t[1]!='SPACE': issue(rec,'Only STAAD SPACE frame analysis is qualified; retain other geometry for review')
                state=None;continue
            if not ir['structure']: raise SourceError('STAAD header must precede model records')
            if k=='UNIT':units=_unit_scale(t[1:],units);rec['new_units']=dict(units);continue
            if t[:2]==['INPUT','WIDTH'] and len(t)==3:ident(t[2]);rec['disposition']='retained';continue
            if t in (['SET','Y','UP'],['SET','Z','UP']):
                if ir['nodes']: raise SourceError('Vertical axis must be declared before coordinates')
                ir['up_axis']=t[1];continue
            if t==['SET','SHEAR']:ir['shear_deformation']='OMIT_SHEAR_DISTORTION';continue
            if t==['START','JOB','INFORMATION']:state='job';rec['disposition']='retained';continue
            if state=='job':
                rec['disposition']='retained'
                if t==['END','JOB','INFORMATION']:state=None
                continue
            if t==['FINISH']:ir['finished']=True;state=None;continue
            if t==['START','GROUP','DEFINITION']:state='groups';group_kind=None;continue
            if t==['END','GROUP','DEFINITION'] and state=='groups':state=None;continue
            if state=='groups':
                if t in (['JOINT'],['MEMBER']):group_kind=t[0].lower();continue
                if not group_kind or not k.startswith('_') or k in ir['groups']:raise SourceError('Invalid or duplicate group definition')
                ir['groups'][k]={'kind':group_kind,'ids':select(t[1:],group_kind),'record_id':r};continue
            headings={('JOINT','COORDINATES'):'nodes',('MEMBER','INCIDENCES'):'members',('CONSTANTS',):'constants',
                      ('MEMBER','RELEASE'):'releases',('SUPPORTS',):'supports',('JOINT','LOAD'):'joint_load',('MEMBER','LOAD'):'member_load'}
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
            if t==['REPEAT','LOAD']:
                source_case();state='repeat';continue
            if k=='SELFWEIGHT':
                target=source_case();l,f=require_units()
                if len(t)<3 or t[1] not in ('X','Y','Z'):raise SourceError('Unsupported SELFWEIGHT direction')
                factor=numeric(t[2]);ids=select(t[4:] if len(t)>3 and t[3]=='LIST' else t[3:],'member') if len(t)>3 else select(['ALL'],'member')
                target['selfweight'].append({'axis':t[1],'factor':factor,'members':ids,'record_id':r});state='load';continue
            if t[:2]==['PERFORM','ANALYSIS']:
                if t[2:] not in ([],['PRINT','STATICS','CHECK'],['PRINT','ALL']):issue(rec,'Nonqualified PERFORM ANALYSIS options')
                ir['analysis'].append({'kind':'LINEAR','options':t[2:],'record_id':r});state=None;continue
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
                else:val={'kind':rest[0],'table_region':table_region,'tokens':toks[idx+1:]};rec['disposition']='requires_mapping'
                add_assignment(ir['properties'],ids,val,rec)
            elif state=='constants':
                l,f=require_units();sizes={'E':f/l**2,'G':f/l**2,'DENSITY':f/l**3,'POISSON':1.,'BETA':1.,'ALPHA':1.,'DAMP':1.}
                if k in sizes:
                    if len(t)<3:raise SourceError('Missing value or assignment for '+k)
                    ids=select(t[3:] if t[2]=='MEMBER' else t[2:],'member');v=numeric(t[1])*sizes[k]
                    ir['constants'].append({'kind':k,'value_si':v,'members':ids,'record_id':r})
                elif k=='REF' and len(t)>=6 and t[4]=='MEMBER':
                    ir['constants'].append({'kind':'REF_POINT','value_si':[numeric(v)*l for v in t[1:4]],'members':select(t[5:],'member'),'record_id':r})
                elif k=='MATERIAL' and len(t)>=3:
                    ir['constants'].append({'kind':'MATERIAL','name':toks[1],'members':select(t[3:] if t[2]=='MEMBER' else t[2:],'member'),'record_id':r});rec['disposition']='requires_mapping'
                else:raise SourceError('Unsupported material or orientation syntax')
            elif state=='releases':
                idx=next((i for i,v in enumerate(t) if v in ('START','END')),None)
                if idx is None:raise SourceError('Member release requires START or END')
                ids=select(t[:idx],'member');flags=t[idx+1:]
                if not flags or len(set(flags))!=len(flags) or any(x not in DOF for x in flags):raise SourceError('Unsupported member release flags or partial release')
                ir['releases'].extend({'member':i,'end':t[idx],'released':[d in flags for d in DOF],'record_id':r} for i in ids)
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
    if not ir['finished']:ir['issues'].append({'record_id':None,'severity':'HOLD','reason':'Missing FINISH'})
    if not ir['nodes'] or not ir['members']:ir['issues'].append({'record_id':None,'severity':'HOLD','reason':'No explicit spatial member graph'})
    ir['coverage']={d:sum(z['disposition']==d for z in ir['records']) for d in ('mapped','retained','comment','requires_mapping','invalid','unsupported')}
    ir['parse_status']='REVIEW' if ir['issues'] or ir['coverage']['requires_mapping'] else 'PARSED'
    ir['solve_ready']=False
    return ir
