"""SI-02: explicit source-to-canonical geometry and mechanical property mapping.

The returned geometry is a draft fragment, not an admitted ProjectModel.
Unknown dimensions and source materials are never synthesized. Separate
source-elastic analysis may consume the mechanical properties, not the
catalogue suggestions. IDs and source line pointers survive JSON transport.
"""
from __future__ import annotations
import math
import numpy as np
from core.spatial_axes import member_axes
from core.staad_import import SCHEMA, DOF, SourceError

DOF_TARGET = ('DX','DY','DZ','RX','RY','RZ')
PROPERTY_KEYS = ('AX','IX','IY','IZ')

def transform(up):
    if up == 'Y':
        return np.eye(3)
    if up == 'Z':
        return np.array([[1.,0.,0.],[0.,0.,1.],[0.,-1.,0.]])
    raise SourceError('Unknown global up axis')

def source_axes(a,b,up,beta=0.,ref=None):
    """Rows are STAAD local axes in source global coordinates."""
    a,b=np.asarray(a,dtype=float),np.asarray(b,dtype=float)
    d=b-a; L=float(np.linalg.norm(d))
    if L<=1e-6 or not math.isfinite(L):
        raise SourceError('Degenerate member geometry')
    x=d/L
    if up=='Y':
        basis=member_axes(a,b)
    elif up=='Z':
        h=math.hypot(x[0],x[1])
        if h<=1e-12:
            y=np.array([0.,1.,0.]); y-=np.dot(y,x)*x; y/=np.linalg.norm(y)
            z=np.cross(x,y)
        else:
            z=np.array([0.,0.,1.])-x[2]*x; z/=np.linalg.norm(z)
            y=np.cross(z,x)
        basis=np.vstack([x,y,z])
    else:
        raise SourceError('Unknown up axis')
    x,y,z=basis
    if ref is not None:
        v=np.asarray(ref,dtype=float)-a
        v-=np.dot(v,x)*x
        n=float(np.linalg.norm(v))
        if n<=1e-9*max(1.,float(np.linalg.norm(np.asarray(ref)-a))):
            raise SourceError('REF point parallel to member axis')
        if beta:
            raise SourceError('Concurrent BETA and REF requires explicit reconciliation')
        if up=='Y': y=v/n; z=np.cross(x,y)
        else: z=v/n; y=np.cross(z,x)
    theta=math.radians(beta); c,s=math.cos(theta),math.sin(theta)
    return np.vstack([x,c*y+s*z,-s*y+c*z])

def property_candidates(props,catalogue,rel_tol=1e-7):
    """Exact elastic-property suggestions, not identity, dimensions or resistance."""
    if any(k not in props for k in PROPERTY_KEYS):
        return []
    result=[]
    for name,sec in sorted(catalogue.items()):
        for rotation in (False,True):
            iy,iz=(sec.Ixx,sec.Iyy) if rotation else (sec.Iyy,sec.Ixx)
            expected=(sec.A,sec.J,iy,iz)
            if all(math.isclose(props[k],v,rel_tol=rel_tol,abs_tol=0.) for k,v in zip(PROPERTY_KEYS,expected)):
                result.append({'section':name,'rotated_90':rotation,'source':sec.source,
                               'match':'ELASTIC_PROPERTIES_ONLY'})
    return result

def table_candidates(property_record,catalogue):
    """Exact designation suggestion only; vendor table edition is not established."""
    tokens=property_record.get('tokens',[])
    if property_record.get('kind')!='TABLE' or len(tokens)<2 or tokens[0].upper()!='ST':
        return []
    normalize=lambda v: ''.join(str(v).split()).casefold()
    name=normalize(' '.join(tokens[1:]))
    return [{'section':key,'source':sec.source,'match':'DESIGNATION_ONLY_REQUIRES_SOURCE_TABLE_EDITION'}
            for key,sec in sorted(catalogue.items()) if normalize(key)==name]

def map_geometry(ir,catalogue=None):
    if ir.get('schema')!=SCHEMA: raise SourceError('Not a STAAD source IR')
    catalogue=catalogue or {}
    T=transform(ir['up_axis'])
    lookup=lambda k: {int(i):v for i,v in ir[k].items()}
    nodes=lookup('nodes'); members=lookup('members'); props=lookup('properties')
    supports=lookup('supports')
    holds=list(ir['issues']); gaps=[]
    def hold(reason,member=None,record_id=None):
        holds.append({'severity':'HOLD','reason':reason,'member':member,'record_id':record_id})
    def gap(reason,member=None):
        gaps.append({'severity':'REVIEW','reason':reason,'member':member})
    xyz={i:(T@np.asarray(n['xyz_source_m'])).tolist() for i,n in nodes.items()}
    ports=[{'id':f'STAAD-N{i}','xyz_m':v,'connection_kind':'rigid',
            'provenance':{'source_node_id':i,'source_record_id':nodes[i]['record_id'],
                          'connection_authority':'ANALYTICAL_ONLY_NO_FABRICATION'}} for i,v in xyz.items()]
    constant_map={i:{} for i in members}
    for rec in ir['constants']:
        for i in rec['members']:
            if rec['kind'] in constant_map[i]:
                hold('Repeated constant assignment requires review',i,rec['record_id'])
            else: constant_map[i][rec['kind']]=rec
    releases={}
    for r in ir['releases']:
        key=(r['member'],r['end'])
        if key in releases: hold('Repeated end release requires review',r['member'],r['record_id'])
        else: releases[key]=r
    trusses = {int(member): row for member, row in ir.get('trusses', {}).items()}
    from core.staad_european_sections import european_table_section

    graph=[]; mechanics={}; candidate_cache={}
    for i,m in members.items():
        a,b=xyz[m['i']],xyz[m['j']]; c=constant_map[i]
        pc=props.get(i,{})
        p=dict(pc.get('properties_si',{}))
        explicit_properties = pc.get('kind') in ('PRIS', 'PARAMETRIC_PIPE')
        table_section = european_table_section(pc)
        if table_section is not None:
            p = table_section['properties_si']
        if not (explicit_properties or table_section is not None) or any(k not in p for k in PROPERTY_KEYS):
            hold('Unresolved source section properties; no elastic substitution',i,pc.get('record_id'))
        beta=c.get('BETA',{}).get('value_si',0.)
        ref=c.get('REF_POINT',{}).get('value_si')
        try:
            R=source_axes(nodes[m['i']]['xyz_source_m'],nodes[m['j']]['xyz_source_m'],ir['up_axis'],beta,ref)@T.T
            R0=member_axes(a,b)
            angle=math.degrees(math.atan2(float(R[1]@R0[2]),float(R[1]@R0[1])))
            if not np.allclose(member_axes(a,b,angle),R,rtol=0.,atol=1e-10):
                raise SourceError('Canonical local-axis projection mismatch')
        except (ValueError,SourceError) as exc:
            hold(str(exc),i,m['record_id']); R=None; angle=None
        elastic_keys = ('E', 'G', 'POISSON', 'DENSITY', 'ALPHA')
        mat = {k: r['value_si'] for k, r in c.items() if k in elastic_keys}
        source_material = None
        if assignment := c.get('MATERIAL'):
            definition = ir.get('materials', {}).get(assignment['name'].upper())
            if definition is None:
                hold('Named material requires qualified source mapping', i, assignment['record_id'])
            else:
                declared = {k: v for k, v in definition['values_si'].items() if k in elastic_keys}
                for key in declared.keys() & mat.keys():
                    if not math.isclose(declared[key], mat[key], rel_tol=1e-12):
                        hold('Conflicting named material and explicit ' + key, i, c[key]['record_id'])
                mat = {**declared, **mat}
                source_material = {
                    'name': definition['name'],
                    'definition_record_id': definition['record_id'],
                    'assignment_record_id': assignment['record_id'],
                }
        if 'E' not in mat: hold('Missing explicit source elastic modulus',i)
        elif mat['E']<=0: hold('Nonpositive source elastic modulus',i)
        if 'POISSON' in mat and not -1.<mat['POISSON']<.5: hold('Invalid source Poisson ratio',i)
        if 'G' in mat and mat['G']<=0: hold('Nonpositive source shear modulus',i)
        if 'DENSITY' in mat and mat['DENSITY']<=0: hold('Nonpositive source weight density',i)
        if 'G' not in mat and 'POISSON' in mat and 'E' in mat and -1.<mat['POISSON']<.5:
            mat['G']=mat['E']/(2*(1+mat['POISSON'])); mat['G_basis']='DERIVED_FROM_SOURCE_E_NU'
        if 'G' not in mat: hold('Missing source shear modulus or E/nu pair',i)
        signature=tuple(sorted(p.items()))
        if signature not in candidate_cache:candidate_cache[signature]=property_candidates(p,catalogue)
        candidates = candidate_cache[signature] if explicit_properties else table_candidates(pc, catalogue)
        gap('Catalogue/design grade and section identity require explicit confirmation',i)
        d=np.asarray(b)-a; L=float(np.linalg.norm(d))
        role='column' if L and abs(d[1])/L>1-1e-8 else 'beam' if L and abs(d[1])/L<1e-8 else 'brace'
        ri=releases.get((i,'START'),{}).get('released',[False]*6)
        rj=releases.get((i,'END'),{}).get('released',[False]*6)
        if i in trusses and (any(ri) or any(rj)):
            hold('Combined truss and frame release assignments need review', i, trusses[i]['record_id'])
        graph.append({'id':f'STAAD-M{i}','ni_port':f"STAAD-N{m['i']}",'nj_port':f"STAAD-N{m['j']}",
                      **dict(zip(('xi_m','yi_m','zi_m','xj_m','yj_m','zj_m'),a+b)),
                      'section':f'STAAD unresolved {i}','role':role,'rotation_deg':angle,
                      'physical_span_id':f'STAAD-M{i}','releases_i':ri,'releases_j':rj,
                      'provenance':{'source_member_id':i,'source_record_id':m['record_id'],
                                    'source_property_record_id':pc.get('record_id'),
                                    'role_basis':'GEOMETRIC_SUGGESTION_ONLY','section_candidates':candidates}})
        mechanics[str(i)]={'member_id':i,'source_nodes':[m['i'],m['j']],'length_m':L,
                           'axes_rows_canonical':None if R is None else R.tolist(),'properties_si':p,
                           'material_si':mat,'constants':{k:{a:b for a,b in rec.items() if a!='members'} for k,rec in c.items()},'source_property':pc,
                           'release_start':ri,'release_end':rj}
        if source_material is not None:
            mechanics[str(i)]['source_material'] = source_material
        if table_section is not None:
            mechanics[str(i)]['source_elastic_section_reference'] = table_section
        if i in trusses:
            mechanics[str(i)]['member_kind'] = 'TRUSS'
            mechanics[str(i)]['truss_record_id'] = trusses[i]['record_id']
    sp=[]
    perm=[0,1,2,3,4,5] if ir['up_axis']=='Y' else [0,2,1,3,5,4]
    for i,s in supports.items():
        k=s['springs_kn_m_or_knm_rad']
        target={DOF_TARGET[j]:k[DOF[src]] for j,src in enumerate(perm) if DOF[src] in k}
        sp.append({'id':f'STAAD-S{i}','port_id':f'STAAD-N{i}','xyz_m':xyz[i],
                   'restraint_6dof':[s['fixed'][src] for src in perm],
                   'spring_stiffness_6dof':target,'source_record_id':s['record_id'],
                   'source_node_id':i})
    if not sp: hold('No explicit source supports')
    if ir['structure']!='SPACE': hold('Only explicit STAAD SPACE frame scope supported')
    return {'schema':'steel-sections/staad-mapped-draft/v1','source_sha256':ir['source_sha256'],
            'up_axis_source':ir['up_axis'],'source_to_canonical_rows':T.tolist(),
            'geometry':{'joint_ports':ports,'members':graph,'supports':sp},
            'mechanics':mechanics,'holds':holds,'design_gaps':gaps,
            'source_elastic_geometry_ready':not holds,'solve_ready':False,
            'design_status':'NOT_EVALUATED'}

