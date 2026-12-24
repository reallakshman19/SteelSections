"""Independent B1 method reconciliation only (not production analysis).
Input: the previously frozen B1 reference JSON and pinned private AISC extract.
Bentley theory: fixed elastic matrix with previous-iterate secondary load.
Bentley KB0028354: wide-flange effective major shear area = gross depth * web thickness.
No stiffness, load, material, geometric or acceptance parameters fit to results.
"""
import numpy as np
import scipy.linalg as la
from pathlib import Path
import argparse,json,csv,hashlib
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--frozen',type=Path,required=True)
parser.add_argument('--csv',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args()
frozen=args.frozen
assert hashlib.sha256(frozen.read_bytes()).hexdigest()=='f137b3c0c424e206e6d4e63e461befcccd444dbe19e3f680152e15029f077b62'
doc=json.loads(frozen.read_text())
src=args.csv
assert hashlib.sha256(src.read_bytes()).hexdigest()=='4748bc7fa63fddcd9d2460515e49ed0a91a9ae7c18dfb025cf8cf98870f1d3d2'
sec={r['AISC_Manual_Label']:r for r in csv.DictReader(src.open())}
P=np.array(doc['geometry_m']); nd=P.size//2*3; free=slice(12,None)
KIP=4.4482216152605; IN=.0254; FT=.3048; E=29000*KIP/IN**2; G=E/2.6
F=np.zeros(nd); elems=[]
for i,f in enumerate([2.97,5.34,7.71,10.08,12.45,14.83,17.2,19.57,21.94,30.22],1): F[12*i]=f*KIP
for e in doc['members']:
 i,j=e['ni']-1,e['nj']-1
 d=P[j]-P[i]; L=la.norm(d); c,s=d/L
 T=np.array([[c,s,0,0,0,0],[-s,c,0,0,0,0],[0,0,1,0,0,0],[0,0,0,c,s,0],[0,0,0,-s,c,0],[0,0,0,0,0,1]])
 r=sec[e['section']]; A=float(r['A'])*IN**2; I=float(r['Ix'])*IN**4; Av=float(r['tw'])*float(r['d'])*IN**2; Av_clear=float(r['tw'])*(float(r['d'])-2*float(r['tf']))*IN**2
 w=e['density_weight_kN_m']+e['source_superimposed_kN_m']; qa=-w*s; qt=-w*c
 fl=np.array([qa*L/2,qt*L/2,qt*L**2/12,qa*L/2,qt*L/2,-qt*L**2/12])
 idx=np.array([3*i,3*i+1,3*i+2,3*j,3*j+1,3*j+2]); F[idx]+=T.T@fl
 elems.append((i,j,idx,L,T,A,I,Av,Av_clear,qa,qt,w,fl))
def elastic(shear='none'):
 K=np.zeros((nd,nd))
 for i,j,idx,L,T,A,I,Av,Av_clear,qa,qt,w,fl in elems:
  phi=12*E*I/(G*(Av if shear=='gross' else Av_clear)*L**2) if shear!='none' else 0
  a=E*A/L;b=E*I/(L**3*(1+phi))
  k=np.array([[a,0,0,-a,0,0],[0,12*b,6*b*L,0,-12*b,6*b*L],[0,6*b*L,(4+phi)*b*L*L,0,-6*b*L,(2-phi)*b*L*L],[-a,0,0,a,0,0],[0,-12*b,-6*b*L,0,12*b,-6*b*L],[0,6*b*L,(2-phi)*b*L*L,0,-6*b*L,(4+phi)*b*L*L]])
  K[np.ix_(idx,idx)]+=T.T@k@T
 return K
xi, wi = np.polynomial.legendre.leggauss(4)
def geometric(u,kind):
 H=np.zeros((nd,nd))
 for i,j,idx,L,T,A,I,Av,Av_clear,qa,qt,w,fl in elems:
  loc=T@u[idx]; N=E*A/L*(loc[3]-loc[0]); ge=np.zeros((6,6))
  for v,weight in zip(xi,wi):
   t=(v+1)/2
   if kind=='large': B=np.array([0,-1/L,0,0,1/L,0])
   else: B=np.array([0,(-6*t+6*t*t)/L,1-4*t+3*t*t,0,(6*t-6*t*t)/L,-2*t+3*t*t])
   axial=N+qa*L*(.5-t) if kind=='variable' else N
   ge+=axial*np.outer(B,B)*weight*L/2
  H[np.ix_(idx,idx)]+=T.T@ge@T
 return H
def solve(K,f):
 u=np.zeros(nd); factor=la.cho_factor(K[free,free]); u[free]=la.cho_solve(factor,f[free]);return u
def describe(u,reactions):
 ux=u[12::12]/IN
 ref=np.array(doc['published']['ux_in'])
 # Independent spatial moment balance using exact integral of the
 # interpolated nodal displacement along originally uniform line loads.
 # The symmetric Timoshenko interpolation has the same mean as Hermite.
 applied_shift=0.
 for level,f in enumerate([2.97,5.34,7.71,10.08,12.45,14.83,17.2,19.57,21.94,30.22],1):
  applied_shift -= f*KIP*u[12*level+1]
 for i,j,idx,L,T,A,I,Av,Av_clear,qa,qt,w,fl in elems:
  loc=T@u[idx]; mean=np.array([(loc[0]+loc[3])/2,(loc[1]+loc[4])/2+L*(loc[2]-loc[5])/12])
  xmean=(T.T@np.array([*mean,0,0,0,0]))[0]
  applied_shift-=w*L*xmean
 original_moment=sum(P[i,0]*(F[3*i+1]+reactions[3*i+1])-P[i,1]*(F[3*i]+reactions[3*i])+F[3*i+2]+reactions[3*i+2] for i in range(len(P)))
 y=u[13::12]/IN; theta=u[14::12]; yref=np.array([-.03236,-.05711,-.08857,-.11821,-.15114,-.18037,-.21244,-.23784,-.25973,-.26998]); tref=np.array([-.00489,-.00505,-.00526,-.00526,-.00599,-.00583,-.00576,-.00526,-.00516,-.00483])
 react=reactions[:12].reshape(4,3)/[KIP,KIP,KIP*FT]
 return {'top_mm':u[120]*1000,'story_ux_in':ux.tolist(),'story_uy_in':y.tolist(),'story_rz_rad':theta.tolist(),'max_uy_abs_error_in':float(max(abs(y-yref))),'max_rz_abs_error_rad':float(max(abs(theta-tref))),'physical_moment_residual_kNm':float(original_moment+applied_shift),'undeformed_moment_residual_kNm':float(original_moment),'load_shift_moment_kNm':float(applied_shift),'max_story_relative_error':float(np.max(abs(ux/ref-1))), 'base_reactions_kip_kipft':react.tolist(), 'max_action_relative_error':float(np.max(abs(react/np.array(doc['published']['base_reactions_kip_kipft'])-1)))}
results={}
for shear in ['none','clear','gross']:
 K=elastic(shear);u0=solve(K,F); label={'none':'euler_bernoulli','clear':'timoshenko_clear_web_area','gross':'timoshenko_gross_web_area'}[shear]
 results[label]={'linear':describe(u0,K@u0-F)}
 for k in ['large','consistent','variable']:
  H=geometric(u0,k)
  u=u0.copy(); hist=[]; snapshots={}
  for step in range(1,31):
   # Same fixed elastic matrix and updated equivalent secondary RHS.
   H=geometric(u,k); ff=F-H@u;un=solve(K,ff)
   hist.append(un[120]*1000)
   if step in (1,2,3,10,30): snapshots[str(step)]=describe(un,K@un-ff)
   u=un
  ug=solve(K+geometric(u0,k),F)
  results[label][k]={'rhs_iterations':snapshots,'rhs_history_top_mm':hist,'one_kg':describe(ug,(K+geometric(u0,k))@ug-F)}
# Published rounded 30 nonzero displacement/rotation components and
# 12 base actions. Comparison gates were frozen in PR63 before reconciliation.
base=results["euler_bernoulli"]["linear"]
assert np.allclose(np.array(base["story_ux_in"])*IN,doc["linear"]["story_ux_m"],rtol=1e-10,atol=1e-12)
gross=results["timoshenko_gross_web_area"]["consistent"]["rhs_iterations"]["2"]
assert gross["max_story_relative_error"]<doc["criteria"]["story_displacement_relative"]
assert gross["max_action_relative_error"]<doc["criteria"]["actions_relative"]
assert gross["max_uy_abs_error_in"]<=0.0000051
assert gross["max_rz_abs_error_rad"]<=0.0000051
assert max(abs(np.array(gross["story_ux_in"])-np.array(doc["published"]["ux_in"])))<=0.0000051
assert np.max(abs(np.array(gross["base_reactions_kip_kipft"])-np.array(doc["published"]["base_reactions_kip_kipft"])))<=0.0051
assert results["euler_bernoulli"]["consistent"]["rhs_iterations"]["2"]["max_story_relative_error"]>.01
# Physical moment balance is a distinct gate, never waived because printed values match.
results["acceptance"]={"published_comparison":"PASS_DIAGNOSTIC_ONLY","42_rounded_components_match":True,
 "production_solver":"UNCHANGED_B1_FAIL","physical_moment_equilibrium":"NOT_QUALIFIED",
 "licensed_staad_execution":"NOT_RUN","source_table_exact_edition":"NOT_VERIFIED"}
args.out.parent.mkdir(parents=True,exist_ok=True)
args.out.write_text(json.dumps(results,indent=2,allow_nan=False)+"\n")
print(json.dumps({"no_shear_2steps_mm":results["euler_bernoulli"]["consistent"]["rhs_iterations"]["2"]["top_mm"],
 "clear_web_2steps_mm":results["timoshenko_clear_web_area"]["consistent"]["rhs_iterations"]["2"]["top_mm"],
 "gross_web_2steps":gross,"acceptance":results["acceptance"]},indent=2))
