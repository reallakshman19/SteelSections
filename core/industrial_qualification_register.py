"""Bounded independent source-frame qualification, not project design approval."""
import copy,hashlib,json,math
from pathlib import Path
DATA=Path(__file__).resolve().parents[1]/'data'
SCHEMA='steel-sections/industrial-qualification-register/1'

def _canonical(d):return json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def _sha(b):return hashlib.sha256(b).hexdigest()
def _register():
 obj=json.loads((DATA/'industrial_qualification_r24.json').read_bytes());assert obj['schema']==SCHEMA;return obj

def catalogue():
 r=_register();return {**r,'cases':[{**{k:v for k,v in c.items() if k!='recipes'},'recipes':[{k:v for k,v in recipe.items() if k not in ('expected','options')} for recipe in c['recipes']]} for c in r['cases']]}

def _case(case_id):
 obj=next((c for c in _register()['cases'] if c['id']==case_id),None)
 if obj is None:raise ValueError('Unknown industrial source qualification case')
 return obj

def _model(c):
 # Registry paths are fixed, committed, not user input; record raw and normalized line endings rather than pretending exact bytes match on Windows.
 p=DATA.parent/c['source'];raw=p.read_bytes();normalized=raw.replace(b'\r\n',b'\n')
 if _sha(normalized)!=c['source_git_sha256']:raise ValueError('Source fixture checksum mismatch')
 src=json.loads(raw);m=copy.deepcopy(src);ex=c['explicit_exclusions'];actual={'foundations':[v['id'] for v in m['foundations']],'sleepers':[v['id'] for v in m.get('sleepers',[])],'metadata':['coupled_sleeper_studies'] if 'coupled_sleeper_studies' in m['metadata'] else []}
 if actual!=ex:raise ValueError('Civil/soil source exclusion mismatch')
 m['foundations']=[]
 if 'sleepers' in m:m['sleepers']=[]
 for s in m['supports']:
  s['foundation_id']=None
  if ex['sleepers']:s['sleeper_id']=None
 for k in ex['metadata']:m['metadata'].pop(k)
 b=_canonical(m)
 if _sha(b)!=c['model_semantic_sha256']:raise ValueError('Source-frame projection checksum mismatch')
 return m,{'source_raw_sha256':_sha(raw),'source_normalized_lf_sha256':_sha(normalized),'line_ending_normalized':raw!=normalized,'model_sha256':_sha(b),'explicit_exclusions':ex,'model_json':b.decode('utf-8')}

def download(case_id):
 c=_case(case_id);_,receipt=_model(c);return {**receipt,'case_id':case_id,'filename':case_id+'-frame-only.json','scope':c['scope'],'engineering_qualified':False}

class Compare:
 def __init__(self): self.count=0;self.max_delta=0.;self.failures=[];self.groups=[]
 def compare(self,label,actual,expected,*,rel=1e-5,floor=1e-7):
  before=self.count;nf=len(self.failures);peak=0.
  def walk(a,b,path):
   nonlocal peak
   if isinstance(b,dict):
    if not isinstance(a,dict) or set(a)!=set(b):self.failures.append({'path':path,'reason':'exact key set mismatch'});return
    for k,v in b.items():walk(a[k],v,path+'/'+k)
   elif isinstance(b,list):
    if not isinstance(a,list) or len(a)!=len(b):self.failures.append({'path':path,'reason':'exact vector length mismatch'});return
    for i,v in enumerate(b):walk(a[i],v,path+'/'+str(i))
   elif type(b) in (float,int):
    if type(a) not in (float,int) or not math.isfinite(a) or not math.isfinite(b):self.failures.append({'path':path,'reason':'nonfinite/non-numeric'});return
    delta=abs(a-b);peak=max(delta,peak);self.count+=1;tol=max(floor,rel*abs(b))
    if delta>tol:self.failures.append({'path':path,'actual':a,'reference':b,'error':delta,'tolerance':tol})
   elif a!=b or type(a)!=type(b):self.failures.append({'path':path,'actual':a,'reference':b})
  walk(actual,expected,label);self.max_delta=max(peak,self.max_delta);self.groups.append({'field':label,'numeric_values':self.count-before,'max_abs_delta':peak,'failed':len(self.failures)-nf,'tolerance_relative':rel,'absolute_floor':floor})
 def require(self,label,condition):
  if not condition:self.failures.append({'path':label,'reason':'required status/coverage/equilibrium failed'})


def run(case_id,recipe_id):
 c=_case(case_id);recipe=next((v for v in c['recipes'] if v['id']==recipe_id),None)
 if recipe is None:raise ValueError('Unknown industrial source qualification recipe')
 m,receipt=_model(c);receipt.pop('model_json');expected=recipe['expected'];check=Compare()
 if recipe_id=='linear':
  from core.solve_api import solve_json
  raw=json.loads(solve_json(json.dumps(m)));r=raw['result'];comp={n for g in m['load_combinations'].values() for n in g};check.require('named-case coverage',comp=={x['case'] for x in expected['cases']}==set(r['equilibrium_by_combo']))
  for row in expected['cases']:
   name=row['case'];ref=row['reference'];check.require(name+'/equilibrium',r['equilibrium_by_combo'][name]['status']=='PASS');react={s['id']:[(r['reactions'][s['port_id']]['ULS_combos']|r['reactions'][s['port_id']]['SLS_combos'])[name][k] for k in ('Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm')] for s in m['supports']}
   check.compare(name+'/nodes',r['node_displacements_all'][name],ref['nodes']);check.compare(name+'/reactions',react,ref['reactions']);check.compare(name+'/end_actions',r['member_local_end_actions'][name],ref['end_actions'])
 elif recipe_id.startswith('nonlinear-'):
  from core.workbench_corot_3d import solve_corotational_3d
  r=solve_corotational_3d(m,recipe['options']);coarse=solve_corotational_3d(m,{**recipe['options'],'subdivisions':2});check.require('candidate equilibrium',r['equilibrium']['status']==coarse['equilibrium']['status']=='PASS');check.require('independent equilibrium',max(abs(v) for v in expected['independent_deformed_statics'])<1e-6)
  # Signed local comparisons use fixed predeclared per-component tolerances (not a global envelope).
  for label,a,b,n,rel,floor in [('joint_translation',r['node_displacements_m_rad'],expected['nodes'],3,.01,1e-8),('support_force',r['support_reactions_kn_knm'],expected['reactions'],3,.005,1e-7),('support_couple',r['support_reactions_kn_knm'],expected['reactions'],3,.005,1e-7)]:
   sl=slice(3,6) if label.endswith('couple') else slice(0,n);check.compare(label,{k:v[sl] for k,v in a.items()},{k:v[sl] for k,v in b.items()},rel=rel,floor=floor)
  endings={k:v['global_end_actions_current'] for k,v in r['member_actions'].items()}
  for j in (0,1):
   for sl,rel,label in ((slice(6*j,6*j+3),.01,'force'),(slice(6*j+3,6*j+6),.01,'couple')):check.compare(f'end{j+1}/{label}',{k:v[sl] for k,v in endings.items()},{k:v[sl] for k,v in expected['member_global_end_actions'].items()},rel=rel)
  # Compare relative maximum joint translation mesh change without accepting a near-zero-only scale.
  import numpy as np
  f=np.array([v[:3] for v in r['node_displacements_m_rad'].values()]);g=np.array([coarse['node_displacements_m_rad'][k][:3] for k in r['node_displacements_m_rad']]);mesh=float(np.max(np.linalg.norm(f-g,axis=1))/max(1e-12,np.max(np.linalg.norm(f,axis=1))));check.require('mesh sensitivity <1%',mesh<.01);r={'fine':r,'coarse':coarse,'mesh_translation_relative':mesh}
 else:
  from core.workbench_modal_3d import solve_modal_3d
  r=solve_modal_3d(m,recipe['options']);check.compare('modal qualification',r['spectrum_qualification'],expected['status']);check.compare('frequencies',[x['frequency_hz'] for x in r['modes']],expected['frequency_hz'],rel=1e-5,floor=1e-8);check.compare('mass kg',r['mass']['total_kg'],expected['mass_kg'],rel=1e-9,floor=1e-7)
  if 'directions' in expected:
   check.require('exact spectrum direction set',set(r['spectrum_directions'])==set(expected['directions']))
   for axis,ref in expected['directions'].items():
    d=r['spectrum_directions'][axis];check.require(axis+'/mode equilibrium',max(d['modal_force_balance_max_kn'],d['modal_moment_balance_max_knm'])<1e-6)
    for k,v in ref.items():check.compare(axis+'/'+k,r['participation'][axis]['effective_mass_kg'] if k=='effective_mass_kg' else d.get(k),v)
   for k,v in expected['directional'].items():check.compare('directional/'+k,r['directional_peak'].get(k),v)
 return {**receipt,'schema':'steel-sections/industrial-qualification-receipt/1','case_id':case_id,'recipe_id':recipe_id,'method_class':recipe['method_class'],'reference_version':c['ref_version'],'scope':c['scope'],'nonlinear_scope':c['nonlinear_scope'],'comparison':'MATCH_INDEPENDENT_REFERENCE' if not check.failures else 'HOLD_DISCREPANCY','checked_numeric_values':check.count,'maximum_absolute_difference':check.max_delta,'checks':check.groups,'failure_count':len(check.failures),'failures':check.failures,'result':r,'engineering_qualified':False}
