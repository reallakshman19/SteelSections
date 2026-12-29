"""SI-02/03: editable canonical draft, deliberately not design-solve admitted."""
from __future__ import annotations
from copy import deepcopy
import numpy as np
from core.staad_import import SourceError
from core.staad_import_actions import map_actions
from core.bs_sections import BS_SECTIONS
from core.workbench_schema import ProjectModel, validate_draft
from core.analysis_settings import AnalysisSettings

def stage_workbench(ir,basis,*,mapped=None):
    if not isinstance(basis,dict) or not basis.get('code_basis') or not basis.get('grade'):
        raise SourceError('Explicit provisional target project code and grade are required')
    mapped=map_actions(ir,BS_SECTIONS) if mapped is None else mapped
    if mapped.get("source_sha256")!=ir.get("source_sha256"):raise SourceError("Mapped source digest mismatch")
    graph=deepcopy(mapped['geometry'])
    if not graph['members'] or any(m['rotation_deg'] is None for m in graph['members']):
        raise SourceError('Geometry has unresolved/degenerate member axes; only source preview permitted')
    nodes={p['provenance']['source_node_id']:p['xyz_m'] for p in graph['joint_ports']}
    for s in graph['supports']:
        s.pop('source_record_id');s.pop('source_node_id')
    loads=[]; lines=[]
    for cid,c in mapped['source_cases'].items():
        for index,r in enumerate(c['actions'],1):
            ident=f'STAAD-{cid}-{index}'
            # Keep primary action bases separate. Repeat/result definitions are held in metadata.
            if r['kind'] == 'THERMAL':
                continue  # Preserved in source case metadata on the provisional draft.
            if r['kind']=='JOINT':
                target=f"STAAD-N{r['node']}";pt=nodes[r['node']];ratio=None;kind='port'
                actions=r['force_kn']+r['moment_knm']
            else:
                m=mapped['mechanics'][str(r['member'])];a,b=map(np.array,(nodes[n] for n in m['source_nodes']))
                if r['kind']=='LINE':
                    lines.append({'id':ident,'member_id':f"STAAD-M{r['member']}",
                        'axes':'global','start_ratio':r['start_m']/m['length_m'],
                        'end_ratio':r['end_m']/m['length_m'],'actions_by_case':{f'STAAD_{cid}':{
                            'start_kn_m':r['start_kn_m'],'end_kn_m':r['end_kn_m']}}})
                    continue
                ratio=r['station_m']/m['length_m'];pt=(a+(b-a)*ratio).tolist()
                target=f"STAAD-M{r['member']}";kind='member'
                actions=r['vector']+[0.]*3 if r['kind']=='CON' else [0.]*3+r['vector']
            loads.append({'id':ident,'label':f'STAAD source line record {r["source_record_id"]}',
                          'target_type':kind,'target_id':target,'xyz_m':pt,'station_ratio':ratio,
                          'action_reference':'target','interface_kind':'shoe','eccentricity_xyz_m':[0.,0.,0.],
                          'actions_by_case':{f'STAAD_{cid}':dict(zip(('FX','FY','FZ','MX','MY','MZ'),actions))}})
    model={'schema':'steel-sections/workbench-v2','project_id':'STAAD-'+ir['source_sha256'][:8],
           'revision':1,'units':'kN-m-deg','axes':{'X':'transverse','Y':'vertical','Z':'longitudinal'},
           'code_basis':basis['code_basis'],'grade':basis['grade'],'analysis':AnalysisSettings().to_dict(),
           'grid':{'x_stations_m':sorted({p[0] for p in nodes.values()}),'y_elevations_m':sorted({p[1] for p in nodes.values()}),'z_stations_m':sorted({p[2] for p in nodes.values()})},
           'weld_leg_mm':8.,'array_defs':[],'array_instances':[],'foundations':[],'sleepers':[],'custom_sections':[],'design_opts':{},'joint_ports':graph['joint_ports'],
           'members':graph['members'],'supports':graph['supports'],'interface_loads':loads,
           'member_line_loads':lines,'load_combinations':{},
           'metadata':{'include_self_weight':False,'staad_import_draft':True,
                       'staad_source_sha256':ir['source_sha256'],'staad_import_basis':'PROVISIONAL_TARGET_NOT_SOURCE_GRADE',
                       'staad_source_cases':mapped['source_cases'],'staad_result_combinations':mapped['result_combinations'],
                       'staad_source_mechanics':mapped['mechanics'],'staad_source_holds':mapped['holds'],
                       'staad_source_lineage':ir['coverage']}}
    if any(ir.get('design', {}).values()):
        model['metadata']['staad_source_design'] = ir['design']
    if ir.get('changes'):
        model['metadata']['staad_source_analysis_stages'] = {'analysis': ir['analysis'], 'changes': ir['changes']}
    typed=ProjectModel.from_dict(model)
    validate_draft(typed)
    return model
