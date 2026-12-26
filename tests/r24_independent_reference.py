"""Fresh independent OpenSees source-frame controls; no protected source data.
Exact linear and modal inputs, explicit frame-only exclusions; never plant/design approval.
OpenSees elasticBeamColumn: https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/elasticBeamColumn.html
"""
from pathlib import Path
import sys,json,copy,hashlib,math
import numpy as np
import openseespy.opensees as ops
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from core.bs_sections import BS_SECTIONS
from core.workbench_modal_3d import solve_modal_3d
from shear_3d_external_reference import axes_independent
from industrial_source_preflight import projection
OUT=None
sources=['T1_2Tier_Rack_BS5950.json','R15D_coupled_spatial_rack.json','T3_Equipment_Combined_Footing_Plate2D_EC3.json']

def source_model(fn):
 raw=(ROOT/'data/examples'/fn).read_bytes();src=json.loads(raw);m,removed=projection(src)
 reduced={'foundations':removed,'sleepers':[],'metadata':[]}
 if m.get('sleepers'):
  reduced['sleepers']=[v['id'] for v in m['sleepers']];m['sleepers']=[]
  for s in m['supports']:s['sleeper_id']=None
 if m['metadata'].pop('coupled_sleeper_studies',None) is not None:reduced['metadata'].append('coupled_sleeper_studies')
 return src,m,hashlib.sha256(raw.replace(b"\r\n",b"\n")).hexdigest(),reduced

def build(m, mass_nodes, mass_stations):
 ops.wipe();ops.model('basic','-ndm',3,'-ndf',6)
 ids={p['id']:i+1 for i,p in enumerate(m['joint_ports'])};pts={p['id']:np.array(p['xyz_m'],float) for p in m['joint_ports']};xyz={i:pts[k] for k,i in ids.items()}
 mass={i:mass_nodes.get(k,0.) for k,i in ids.items()};fixed={};supports={};nextnode=len(ids)+1;nextel=1;edges={};station_nodes={}
 for i,x in xyz.items():ops.node(i,*x)
 for s in m['supports']:
  i=ids[s['port_id']];assert not s.get('spring_stiffness_6dof') and not s.get('spring_directions'); fixed[i]=s['restraint_6dof'];ops.fix(i,*map(int,fixed[i]));supports[s['id']]=i
 E=m['analysis']['elastic_modulus_mpa']*1000;G=E/(2*(1+m['analysis']['poisson_ratio']))
 for tr,v in enumerate(m['members'],1):
  a,b=pts[v['ni_port']],pts[v['nj_port']];L=float(np.linalg.norm(b-a));sec=BS_SECTIONS[v['section']];iy,iz=sec.Iyy,sec.Ixx
  if v['rotated_90']:iy,iz=iz,iy
  ri,rj=([False]*3+[True]*3,[False]*4+[True]*2) if v['pinned'] else (v['releases_i'],v['releases_j'])
  assert not any(ri[:3]+rj[:3])
  t=sorted({0.,1.,*[r['station_ratio'] for r in mass_stations if r['member_id']==v['id']]});idx={0.:ids[v['ni_port']],1.:ids[v['nj_port']]}
  for s in t[1:-1]:
   i=nextnode;nextnode+=1;idx[s]=i;xyz[i]=(1-s)*a+s*b;ops.node(i,*xyz[i]);mass[i]=0.
  for r in mass_stations:
   if r['member_id']==v['id']:mass[idx[r['station_ratio']]]+=r['mass_kg']
  axes=axes_independent(a,b,v['rotation_deg']);ops.geomTransf('Linear',tr,*axes[2]);tags=[]
  # Torsion uncoupled: one released end on an unsegmented prismatic member has no end-to-end torsional stiffness. No internal rotary loads/masses.
  if ri[3] or rj[3]:assert len(t)==2,(v['id'],'torsion release with internal station unsupported')
  for k,(s,e) in enumerate(zip(t,t[1:])):
   ia,ib=idx[s],idx[e];ell=L*(e-s);mass[ia]+=sec.mass_kg_m*ell/2;mass[ib]+=sec.mass_kg_m*ell/2
   r1=ri if k==0 else [False]*6;r2=rj if k==len(t)-2 else [False]*6
   ry=int(r1[4])+2*int(r2[4]);rz=int(r1[5])+2*int(r2[5]);J=0. if r1[3] or r2[3] else sec.J
   ops.element('elasticBeamColumn',nextel,ia,ib,sec.A,E,G,J,iy,iz,tr,'-releasey',ry,'-releasez',rz);tags.append(nextel);nextel+=1
  edges[v['id']]=tags
 for i,w in mass.items():ops.mass(i,w/1000,w/1000,w/1000,0,0,0)
 return ids,mass,xyz,fixed,supports,edges

def run(fn):
 src,m,srcsha,removed=source_model(fn);mass_nodes={};mass_stations=[]
 for v in m['interface_loads']:
  d=v['actions_by_case'].get('D',{}).get('FY',0.)
  if d>=0:continue
  kg=-d*1000/m['analysis']['gravity_m_s2']
  if v['target_type']=='port':mass_nodes[v['target_id']]=mass_nodes.get(v['target_id'],0.)+kg
  elif v['target_type']=='member':mass_stations.append({'id':v['id'],'member_id':v['target_id'],'station_ratio':v['station_ratio'],'mass_kg':kg,'source':'D/g sensitivity only; not actual mass schedule'})
 count=12; combo=next(iter(m['load_combinations']['ULS']));curves={k:[[0.,.6*scale],[.08,1.9*scale],[.25,3.2*scale],[.7,1.6*scale],[2.5,.8*scale],[10.,.3*scale]] for k,scale in zip('XYZ',(1.,.65,1.25))}
 opt={'method':'modal_spectrum_3d','combination':combo,'subdivisions':1,'shear_areas':{},'use_aisc_gross_web':False,'modal':{'include_steel_mass':True,'additional_masses':mass_nodes,'member_station_masses':mass_stations,'source':'Steel mass plus explicit source D/g sensitivity only; analytic nonflat spectrum, not code hazard','formulation':'euler_bernoulli','mode_count':count,'damping_ratio':.05,'modal_combination':'CQC','directional_combination':'100/30','spectra':curves}}
 cand=solve_modal_3d(m,opt);print(fn,'candidate',cand['spectrum_qualification'],[round(x['frequency_hz'],5) for x in cand['modes']][:3],flush=True)
 ids,mass,xyz,fixed,supports,edges=build(m,mass_nodes,mass_stations)
 # OpenSees full generalized eigensolver handles zero rotary mass; no production k/m assembly used.
 ops.constraints('Transformation');ops.numberer('RCM');ops.system('FullGeneral')
 vals=np.array(ops.eigen('-fullGenLapack',count));f=np.sqrt(vals)/(2*np.pi);cv=np.array([x['frequency_hz'] for x in cand['modes']]);assert len(f)==len(cv)==count
 err=float(max(abs(f/cv-1)));print(fn,'OpenSees',f[:3],err,flush=True)
 d={'name':fn,'source_sha256':srcsha,'explicit_frame_projection_exclusions':removed,'model':m,'options':opt,'candidate':cand,'reference':{'version':ops.version(),'frequency_hz':f.tolist(),'mass_kg':sum(mass.values()),'max_freq_error_relative':err},'engineering_qualified':False}
 assert err<=1e-5 and abs(sum(mass.values())-cand['mass']['total_kg'])<=1e-7,(err,sum(mass.values()),cand['mass']['total_kg'])
 (OUT/(Path(fn).stem+'-modal-preflight.json')).write_text(json.dumps(d,indent=2));ops.wipe()

def dynamic_witness(fn):
 src,m,srcsha,excluded=source_model(fn)
 prior=json.loads((OUT/(Path(fn).stem+'-modal-preflight.json')).read_text());opt=prior['options'];opt['modal']['mode_count']=60; candidate=solve_modal_3d(m,opt); cfg=opt['modal'];n=len(candidate['modes']); sopt=copy.deepcopy(opt);sopt['modal']['modal_combination']='SRSS';sopt['modal']['directional_combination']='SRSS';srss=solve_modal_3d(m,sopt);ids,mass,xyz,fixed,supports,edges=build(m,cfg['additional_masses'],cfg['member_station_masses'])
 ops.constraints('Transformation');ops.numberer('RCM');ops.system('FullGeneral');vals=np.array(ops.eigen('-fullGenLapack',n));freq=np.sqrt(vals)/(2*np.pi);period=1/freq;assert np.allclose(freq,[m['frequency_hz'] for m in candidate['modes']],rtol=1e-5,atol=1e-8)
 keys=sorted(xyz);ix={k:i for i,k in enumerate(keys)};U=np.array([[ops.nodeEigenvector(k,j+1) for j in range(n)] for k in keys]).transpose(0,2,1);weights=np.array([mass[k]/1000 for k in keys]);assert U.shape==(len(keys),6,n)
 for j in range(n):U[:,:,j]/=math.sqrt(float(np.sum(weights[:,None]*U[:,:3,j]**2)))
 # Independent scalar CQC evaluation of each pair, including sign cancellation, not imported production correlation.
 z=cfg['damping_ratio'];R=np.array([[1. if i==j else 8*z*z*(a*b)**1.5*(a+b)/((a*a-b*b)**2+4*z*z*a*b*(a+b)**2) for j,b in enumerate(np.sqrt(vals))] for i,a in enumerate(np.sqrt(vals))]);assert np.max(abs(R-R.T))<1e-12
 def pk(v):v=np.asarray(v,float);return np.sqrt(np.maximum(0,np.einsum('i...,ij,j...->...',v,R,v)))
 actual={};srss_reference={};modes={};comparisons=[];all_ext=[];tag=1
 ops.algorithm('Linear');ops.integrator('LoadControl',1.);ops.analysis('Static')
 for axis,curve in cfg['spectra'].items():
  d='XYZ'.index(axis); gamma=(weights[:,None]*U[:,d,:]).sum(axis=0);sa=np.interp(period,[x[0] for x in curve],[x[1] for x in curve]);records=[];peaks_nodes=[];peaks_support=[];peaks_members=[];closures=[]
  for j in range(n):
   if tag>1:ops.remove('loadPattern',tag-1)
   ops.setTime(0.);ops.timeSeries('Linear',tag);ops.pattern('Plain',tag,tag)
   forces=np.zeros((len(keys),6));forces[:,:3]=weights[:,None]*U[:,:3,j]*(gamma[j]*sa[j]);
   for k,f in zip(keys,forces):ops.load(k,*f)
   ret=ops.analyze(1);assert ret==0,(fn,axis,j,ret);ops.reactions()
   nd=np.array([ops.nodeDisp(ids[k]) for k in ids]);re=np.array([ops.nodeReaction(i) for i in supports.values()]);ends=np.array([[*ops.eleResponse(t[0],'localForce')[:6],*ops.eleResponse(t[-1],'localForce')[6:]] for t in edges.values()]);
   support_actions=np.zeros_like(forces)
   for row,i in zip(re,supports.values()):support_actions[ix[i]]=row
   total=forces+support_actions;ar=np.array([xyz[k] for k in keys])-xyz[keys[0]];balance=np.r_[total[:,:3].sum(axis=0),(total[:,3:]+np.cross(ar,total[:,:3])).sum(axis=0)];assert max(abs(balance))<=1e-6,(fn,axis,j,balance)
   # Static-equivalent mode displacement must match independent external eigenshape, not only combined peaks.
   predicted=np.array([U[ix[i],:,j]*gamma[j]*sa[j]/vals[j] for i in ids.values()]);err=float(np.max(abs(nd-predicted)));assert err<=1e-7,(fn,axis,j,err)
   closures.append({'mode':j+1,'balance':balance.tolist(),'shape_static_max_error':err});peaks_nodes.append(nd);peaks_support.append(re);peaks_members.append(ends);tag+=1
  current=candidate['spectrum_directions'][axis];actual[axis]={'base_shear_peak_kn':float(pk(gamma*gamma*sa)),'effective_mass_kg':(gamma*gamma*1000).tolist(),'node_peak_m_rad':dict(zip(ids,pk(peaks_nodes).tolist())),'support_peak_kn_knm':dict(zip(supports,pk(peaks_support).tolist())),'member_end_peak_local_kn_knm':dict(zip(edges,pk(peaks_members).tolist())),'equilibrium':closures,'Sa_m_s2':sa.tolist()}
  sp=lambda v:np.sqrt(np.sum(np.asarray(v)**2,axis=0));srss_reference[axis]={'base_shear_peak_kn':float(sp(gamma*gamma*sa)),'node_peak_m_rad':dict(zip(ids,sp(peaks_nodes).tolist())),'support_peak_kn_knm':dict(zip(supports,sp(peaks_support).tolist())),'member_end_peak_local_kn_knm':dict(zip(edges,sp(peaks_members).tolist()))};assert abs(srss_reference[axis]['base_shear_peak_kn']-srss['spectrum_directions'][axis]['base_shear_peak_kn'])<=1e-6
  for field in ('node_peak_m_rad','support_peak_kn_knm','member_end_peak_local_kn_knm'):
   assert all(np.allclose(v,srss['spectrum_directions'][axis][field][k],rtol=1e-5,atol=1e-7) for k,v in srss_reference[axis][field].items()),(fn,axis,field,'SRSS')
  assert abs(actual[axis]['base_shear_peak_kn']-current['base_shear_peak_kn'])<=1e-6
  for field in ('node_peak_m_rad','support_peak_kn_knm','member_end_peak_local_kn_knm'):
   ref=actual[axis][field];cur=current[field];assert set(ref)==set(cur);error=0.;checked=0
   for k,v in ref.items():
    x=np.array(v);y=np.array(cur[k]);assert x.shape==y.shape;diff=abs(x-y);error=max(error,float(max(diff)));checked+=len(x);assert np.all(diff<=np.maximum(1e-7,1e-5*abs(x))),(fn,axis,field,k,x.tolist(),y.tolist(),diff.tolist())
   comparisons.append({'direction':axis,'field':field,'values':checked,'maximum_absolute_error':error})
  assert np.allclose(actual[axis]['effective_mass_kg'],candidate['participation'][axis]['effective_mass_kg'],rtol=1e-5,atol=1e-7)
  print(fn,axis,'signed modes',n,'max force/moment residual',max(max(abs(x) for x in row['balance']) for row in closures),flush=True)
 # Independent 100/30 maximum of all directional sign-bound envelopes, non concurrent.
 direction={}
 for field in ('node_peak_m_rad','support_peak_kn_knm','member_end_peak_local_kn_knm'):
  direction[field]={}
  for name in actual['X'][field]:
   a=np.array([actual[k][field][name] for k in 'XYZ']);direction[field][name]=np.max(.7*a+.3*a.sum(axis=0),axis=0).tolist()
  assert all(np.allclose(v,candidate['directional_peak'][field][k],rtol=1e-5,atol=1e-7) for k,v in direction[field].items())
 srss_direction={field:{k:np.sqrt(sum(np.asarray(srss_reference[a][field][k])**2 for a in 'XYZ')).tolist() for k in srss_reference['X'][field]} for field in ('node_peak_m_rad','support_peak_kn_knm','member_end_peak_local_kn_knm')};assert all(np.allclose(v,srss['directional_peak'][field][k],rtol=1e-5,atol=1e-7) for field,group in srss_direction.items() for k,v in group.items());print('CQC and SRSS',fn,n,candidate['spectrum_qualification'],srss['spectrum_qualification'],flush=True)
 result={'candidate_cqc':candidate,'candidate_srss':srss,'reference_srss':srss_reference,'reference_directional_srss':srss_direction,'source':fn,'source_sha256':srcsha,'frame_only_exclusions':excluded,'OpenSees':ops.version(),'modal_frequency_hz':freq.tolist(),'reference_directions':actual,'reference_directional_100_30':direction,'comparisons':comparisons,'engineering_qualified':False}
 (OUT/(Path(fn).stem+'-modal-full-reference.json')).write_text(json.dumps(result,indent=2));ops.wipe()

from core.workbench_schema import ProjectModel
from core.workbench_solver import solve_workbench_v2
KEYS=('FX','FY','FZ','MX','MY','MZ')

def static_external(fn):
 src,m,h,excluded=source_model(fn);actual=solve_workbench_v2(ProjectModel.from_dict(m),analysis_method='linear');print(fn,'candidate',actual['equilibrium_by_combo'].keys(),flush=True)
 # Build station splits exactly at every source member point, retaining original physical ends.
 stations=[{'member_id':v['target_id'],'station_ratio':v['station_ratio'],'mass_kg':0.} for v in m['interface_loads'] if v['target_type']=='member']
 allrows=[]
 for group,combos in m['load_combinations'].items():
  for case,factors in combos.items():
   ids,mass,xyz,fixed,supports,edges=build(m,{},stations);loads={i:np.zeros(6) for i in xyz};pmap={v['id']:v for v in m['members']};pt={p['id']:np.array(p['xyz_m']) for p in m['joint_ports']};terms=[]
   def term(x,f):terms.append(np.r_[f[:3],f[3:]+np.cross(x-xyz[1],f[:3])])
   def add(i,f):loads[i]+=f;term(xyz[i],f)
   active={c for l in m['interface_loads'] for c in l['actions_by_case']};sw=(factors.get('D',0)+ (factors.get('H',0) if 'H' in active else 0)) if m['metadata'].get('include_self_weight',True) else 0.
   ops.timeSeries('Linear',1);ops.pattern('Plain',1,1)
   for v in m['members']:
    a,b=pt[v['ni_port']],pt[v['nj_port']];L=float(np.linalg.norm(b-a));weight=BS_SECTIONS[v['section']].mass_kg_m*m['analysis']['gravity_m_s2']/1000*sw;f=np.array([0,-weight,0.,0,0,0]);horizontal=abs(a[1]-b[1])<1e-6;vertical=abs(a[0]-b[0])<1e-6 and abs(a[2]-b[2])<1e-6
    if horizontal or not v['pinned'] and not vertical:
     local=axes_independent(a,b,v['rotation_deg'])@f[:3]
     for tag in edges[v['id']]:ops.eleLoad('-ele',tag,'-type','-beamUniform',local[1],local[2],local[0])
     term((a+b)/2,f*L)
    else:add(ids[v['ni_port']],f*L/2);add(ids[v['nj_port']],f*L/2)
   for v in m['interface_loads']:
    f=np.array([sum(factors.get(c,0)*a.get(k,0.) for c,a in v['actions_by_case'].items()) for k in KEYS]);
    if v['action_reference']=='interface':f[3:]+=np.cross(v['eccentricity_xyz_m'],f[:3])
    if v['target_type']=='port':i=ids[v['target_id']]
    else:
     vm=pmap[v['target_id']];a,b=pt[vm['ni_port']],pt[vm['nj_port']];x=(1-v['station_ratio'])*a+v['station_ratio']*b
     # A member's actual station belongs to its own element chain, not other coincident nodes.
     chain=[int(ops.eleNodes(edges[vm['id']][0])[0])]+[int(ops.eleNodes(t)[1]) for t in edges[vm['id']]];match=[i for i in chain if np.linalg.norm(xyz[i]-x)<1e-9];assert len(match)==1; i=match[0]
    add(i,f)
   for i,f in loads.items():ops.load(i,*f)
   ops.constraints('Transformation');ops.numberer('RCM');ops.system('FullGeneral');ops.algorithm('Linear');ops.integrator('LoadControl',1.);ops.analysis('Static');assert ops.analyze(1)==0;ops.reactions()
   refnodes={k:ops.nodeDisp(i) for k,i in ids.items()};refreact={k:ops.nodeReaction(i) for k,i in supports.items()};refends={k:[*ops.eleResponse(v[0],'localForce')[:6],*ops.eleResponse(v[-1],'localForce')[6:]] for k,v in edges.items()}
   for k,i in supports.items():term(xyz[i],np.array(refreact[k]))
   balance=np.sum(terms,axis=0);assert max(abs(balance))<1e-6,(fn,case,balance)
   # Compare the production solver's signed named actions, not utilization or envelope.
   rkeys=('Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm');acreact={s['id']:[(actual['reactions'][s['port_id']]['ULS_combos']|actual['reactions'][s['port_id']]['SLS_combos'])[case][k] for k in rkeys] for s in m['supports']}
   compare=[];issues=[]
   for name,r,c in [('node',refnodes,actual['node_displacements_all'][case]),('reaction',refreact,acreact),('end',refends,actual['member_local_end_actions'][case])]:
    assert set(r)==set(c),(name,set(r)-set(c),set(c)-set(r));maxd=0.;n=0
    for k,v in r.items():
     x=np.array(v);y=np.array(c[k]);delta=abs(x-y);maxd=max(maxd,float(max(delta)));n+=len(v)
     for j in np.flatnonzero(delta>np.maximum(1e-7,1e-5*abs(x))):issues.append([name,k,int(j),float(x[j]),float(y[j]),float(delta[j])])
    compare.append({'field':name,'components':n,'max_abs':maxd})
   row={'source':fn,'case':case,'equilibrium_residual':balance.tolist(),'OpenSees_version':ops.version(),'compared':compare,'difference_count':len(issues),'differences':issues,'qualification':'MATCH' if not issues else 'HOLD_DISCREPANCY','candidate_equilibrium':actual['equilibrium_by_combo'][case],'reference':{'nodes':refnodes,'reactions':refreact,'end_actions':refends}}
   print(fn,case,row['qualification'],len(issues),compare,issues[:2],flush=True);allrows.append(row);ops.wipe()
 (OUT/(Path(fn).stem+'-static-reference.json')).write_text(json.dumps({'source_sha256':h,'explicit_frame_exclusions':excluded,'cases':allrows,'engineering_qualified':False},indent=2));assert all(x['qualification']=='MATCH' for x in allrows)

from core.workbench_corot_3d import solve_corotational_3d
from spatial_eb_external import oracle,option
from industrial_load_transfer_reference import signed_local_gate,external_closure_gate
def nonlinear_witness():
 fn=sources[1];src,m,h,excluded=source_model(fn);results=[]
 for group,combos in m['load_combinations'].items():
  for c in combos:
   try:
    a=solve_corotational_3d(m,option(2,c));b=solve_corotational_3d(m,option(4,c));ref=oracle(m,4,c)
    assert a['equilibrium']['status']==b['equilibrium']['status']=='PASS'
    end=lambda v:{(k,j):x[6*j:6*j+6] for k,x in v.items() for j in (0,1)}
    ca=end({k:v['global_end_actions_current'] for k,v in b['member_actions'].items()});ra=end(ref['member_global_end_actions']);checks={}
    for field,x,y,sl,rel,floor in [('translation',b['node_displacements_m_rad'],ref['nodes'],slice(0,3),.01,1e-8),('force',b['support_reactions_kn_knm'],ref['reactions'],slice(0,3),.005,1e-7),('moment',b['support_reactions_kn_knm'],ref['reactions'],slice(3,6),.005,1e-7),('end_force',ca,ra,slice(0,3),.01,1e-7),('end_couple',ca,ra,slice(3,6),.01,1e-7)]: checks[field]=signed_local_gate(x,y,sl,rel,floor)
    closure=ref['independent_deformed_statics'];row={'case':c,'qualification':'MATCH_BOUNDED' if all(x['status']=='MATCH' for x in checks.values()) and max(abs(x) for x in closure)<1e-6 else 'HOLD_DISCREPANCY','coarse':a,'fine':b,'reference':ref,'signed_checks':checks,'external_balance':closure}
    print(fn,c,row['qualification'],{k:v['failure_count'] for k,v in checks.items()},closure,flush=True)
   except (ValueError,RuntimeError,AssertionError) as ex:row={'case':c,'qualification':'HOLD','reason':str(ex)};print(fn,c,'HOLD',repr(ex),flush=True)
   results.append(row)
 (OUT/'R15D-nonlinear-preflight.json').write_text(json.dumps({'source':fn,'source_sha256':h,'frame_only_exclusions':excluded,'cases':results,'engineering_qualified':False},indent=2));assert all(r['qualification']=='MATCH_BOUNDED' for r in results)

if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);args=parser.parse_args();OUT=args.out.resolve();OUT.mkdir(parents=True,exist_ok=True)
 for fn in sources:
  run(fn);static_external(fn);dynamic_witness(fn)
 nonlinear_witness()
