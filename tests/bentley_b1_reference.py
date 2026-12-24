"""Independent B1 source fixture and direct 2D displacement-method oracle.

Published source: Bentley STAAD.Pro 2025 verification, 2D Frame 2 Step
P-Delta Displacement; original older American shape-table edition not stated.
Use pinned third-party AISC v16 properties only as a separately declared
approximation to the original STAAD table; never substitute BS profiles.
No STAAD executable required. Do not set engineering tolerances from candidate.
"""
from __future__ import annotations
import argparse, hashlib, json, math
from pathlib import Path
import numpy as np
from core.aisc_benchmark_sections import read_benchmark_csv
from core.analysis_settings import AnalysisSettings
from core.workbench_schema import ProjectModel, JointPort, PhysicalMember, SupportAssembly, InterfaceLoad, GridSpec
FT=.3048; KIP=4.4482216152605; IN=.0254
E=29000*KIP/IN**2 # kN/m²
DENSITY=.489024*KIP/FT**3 # kN/m³
SOURCE="https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2025.0.0/Help/en/topics/Verification/07%20Nonlinear%20Analysis/v-stpst_Static_Nonlin_01.html"
Z=[0,15,27,39,51,63,75,87,99,111,123]
X=[0,20,40,60]
BEAMS=["W24X55"]*4+["W21X50"]*2+["W21X44"]*2+["W16X40"]*2
EXTERIOR=["W14X109"]*2+["W14X82"]*2+["W14X68"]*2+["W14X53"]*2+["W14X43"]*2
INTERIOR=["W14X159"]*2+["W14X109"]*2+["W14X90"]*2+["W14X68"]*2+["W14X48"]*2
LATERAL=[2.97,5.34,7.71,10.08,12.45,14.83,17.2,19.57,21.94,30.22]
PUBLISHED_UX=[.82891,1.67612,2.62313,3.53893,4.53306,5.50759,6.48197,7.32004,8.09379,8.65347]
PUBLISHED_REACTIONS=[[-24,167.66,266.10],[-44.43,728.95,450.70],[-44.18,735.97,450.22],[-29.70,562.02,299.68]]
def source_geometry():
    pts=np.array([(x*FT,y*FT) for y in Z for x in X])
    elements=[]
    for level in range(10):
        low=level*4
        for c in range(4):
            elements.append((low+c,low+c+4,(EXTERIOR if c in (0,3) else INTERIOR)[level],0.0))
        for c in range(3):
            elements.append((low+c+4,low+c+5,BEAMS[level],(3 if level==9 else 3.6)*KIP/FT))
    return pts,elements
def _dump(path,doc):
    raw=json.dumps(doc,indent=2,sort_keys=True,allow_nan=False);path.write_text(raw+"\n");return hashlib.sha256(path.read_bytes()).hexdigest()
def freeze(csv_path,out):
    rows=read_benchmark_csv(csv_path.read_bytes())
    sec={r["nominal_designation"]:r for r in rows}
    p,m=source_geometry()
    assert len(p)==44 and len(m)==70 and len({s for _,_,s,_ in m})==12
    # Independent 2D Euler–Bernoulli elastic stiffness. Integrate exact
    # uniform global-Y loading using closed-form consistent nodal vectors.
    K=np.zeros((132,132));F=np.zeros(132)
    for i,f in enumerate(LATERAL,1): F[3*(4*i)]=f*KIP
    prepared=[]
    for i,j,section,q in m:
        d=p[j]-p[i];L=np.linalg.norm(d);c,s=d/L
        T=np.array([[c,s,0,0,0,0],[-s,c,0,0,0,0],[0,0,1,0,0,0],[0,0,0,c,s,0],[0,0,0,-s,c,0],[0,0,0,0,0,1]])
        A=sec[section]["A"];I=sec[section]["Ixx"];a=E*A/L;b=E*I/L**3
        k=np.array([[a,0,0,-a,0,0],[0,12*b,6*b*L,0,-12*b,6*b*L],[0,6*b*L,4*b*L*L,0,-6*b*L,2*b*L*L],[-a,0,0,a,0,0],[0,-12*b,-6*b*L,0,12*b,-6*b*L],[0,6*b*L,2*b*L*L,0,-6*b*L,4*b*L*L]])
        weight=DENSITY*A+q;qa=-weight*s;qt=-weight*c
        local_f=np.array([qa*L/2,qt*L/2,qt*L**2/12,qa*L/2,qt*L/2,-qt*L**2/12])
        idx=np.array([i*3,i*3+1,i*3+2,j*3,j*3+1,j*3+2])
        K[np.ix_(idx,idx)]+=T.T@k@T;F[idx]+=T.T@local_f
        prepared.append((idx,L,T,A,k,local_f))
    def displacements(matrix):
        u=np.zeros(132);u[12:]=np.linalg.solve(matrix[12:,12:],F[12:]);return u
    u0=displacements(K)
    def tangent(u):
        G=np.zeros_like(K)
        for idx,L,T,A,k,fl in prepared:
            local=T@u[idx]
            # Mean axial force in tension-positive convention; end-load
            # average for a symmetric uniform axial load gives EA du/L.
            n=E*A/L*(local[3]-local[0])
            g=n/(30*L)*np.array([[0,0,0,0,0,0],[0,36,3*L,0,-36,3*L],[0,3*L,4*L*L,0,-3*L,-L*L],[0,0,0,0,0,0],[0,-36,-3*L,0,36,-3*L],[0,3*L,-L*L,0,-3*L,4*L*L]])
            G[np.ix_(idx,idx)]+=T.T@g@T
        return K+G
    u=u0;history=[]
    for it in range(50):
        tk=tangent(u);un=displacements(tk)
        history.append(float(un[120]))
        if np.max(np.abs(un-u))<1e-12:u=un;break
        u=un
    else:raise ValueError("Independent reference did not converge")
    def outvec(u,matrix):
        return {"story_ux_m":[float(u[j*12]) for j in range(1,11)],"base_reactions_kN_kNm":(matrix@u-F)[:12].reshape(4,3).tolist(),"all_nodes":u.reshape(44,3).tolist()}
    doc={"source":SOURCE,"pin":sec["W16X40"]["source_csv_sha256"],"source_table_note":"AISC v16 extract; exact STAAD 2018 American table not independently established",
         "geometry_m":p.tolist(),"members":[{"id":i+1,"ni":a+1,"nj":b+1,"section":s,"source_superimposed_kN_m":q,"density_weight_kN_m":DENSITY*sec[s]["A"]} for i,(a,b,s,q) in enumerate(m)],
         "published":{"ux_in":PUBLISHED_UX,"base_reactions_kip_kipft":PUBLISHED_REACTIONS,"top_theory_in":8.508,"top_staad_in":8.65347,"source_method":"PDELTA 2 ANALYSIS SMALLDELTA"},
         "criteria":{"story_displacement_relative":0.01,"actions_relative":0.005,"independent_first_order_relative":1e-7,"zero_abs":1e-8,"no_retuning":True},
         "original_units":{"length":"ft","force":"kip","E_ksi":29000,"density_kip_ft3":.489024},"linear":outvec(u0,K),"independent_consistent_pdelta":outvec(u,tangent(u)),
         "independent_update_history_top_ux_m":history,"independent_method":"2D direct stiffness with exact consistent UDL, centroidal Ix, linear elastic and iterative standard transverse geometric stiffness; not STAAD two-step implementation"}
    out.mkdir(parents=True,exist_ok=True)
    digest=_dump(out/"b1-frozen-reference.json",doc)
    return doc,digest,sec
def project(doc,digest,sec,method):
    p=np.array(doc["geometry_m"]);ports=tuple(JointPort(str(i+1),(float(a),float(b),0.)) for i,(a,b) in enumerate(p))
    members=[];loads=[]
    for i,f in enumerate(LATERAL,1):
        port=ports[4*i];loads.append(InterfaceLoad("FX"+port.id,"Published lateral force", "port",port.id,port.xyz_m,action_reference="target",actions_by_case={"D":{"FX":f*KIP}}))
    # Workbench currently has member point actions, not uniform superimposed
    # member actions. Four-point Gauss quadrature gives exact original
    # linear consistent nodal load vector (cubic displacement shape functions)
    # and resultant, but interior load diagram is a discrete representation.
    stations,weights=np.polynomial.legendre.leggauss(4)
    for e in doc["members"]:
        i,j=e["ni"]-1,e["nj"]-1; a,b=ports[i].xyz_m,ports[j].xyz_m;L=math.dist(a,b)
        n=str(e["id"]);members.append(PhysicalMember(n,ports[i].id,ports[j].id,*a,*b,sec[e["section"]]["name"],"column" if e["source_superimposed_kN_m"]==0 else "beam",physical_span_id=n))
        w=e["source_superimposed_kN_m"]+e["density_weight_kN_m"]
        for k,(x,wgt) in enumerate(zip(stations,weights),1):
            t=float((1+x)/2);pt=tuple((1-t)*x+t*y for x,y in zip(a,b))
            loads.append(InterfaceLoad(f"UDL{n}-{k}","Gauss equivalent density + source UDL","member",n,pt,station_ratio=t,action_reference="target",actions_by_case={"D":{"FY":-float(wgt)*w*L/2}}))
    supports=tuple(SupportAssembly("BASE"+port.id if i<4 else "PLANE"+port.id,port.id,port.xyz_m,restraint_6dof=(True,)*6 if i<4 else (False,False,True,True,True,False)) for i,port in enumerate(ports))
    return ProjectModel(project_id="BENTLEY-B1",analysis=AnalysisSettings(elastic_modulus_mpa=E/1000,poisson_ratio=.3),
      grid=GridSpec(x_stations_m=tuple(x*FT for x in X),y_elevations_m=tuple(y*FT for y in Z),z_stations_m=(0.,)),joint_ports=ports,members=tuple(members),supports=supports,
      interface_loads=tuple(loads),custom_sections=tuple(sec[s] for s in sorted({e["section"] for e in doc["members"]})),
      load_combinations={"ULS":{"B1":{"D":1.}},"SLS":{"B1_service":{"D":1.}}},
      metadata={"include_self_weight":False,"analysis_method":method,"benchmark_reference_sha256":digest,
      "benchmark_scope":"ELASTIC ONLY; source density explicit Gauss equivalent member loads; S275 legacy input is not material design grade; no BS/AISC checks"}).to_dict()
def run(csv_path,out):
    # Freeze before importing candidate solver or asking it for a result.
    doc,digest,sec=freeze(csv_path,out)
    from core.solve_api import solve_json
    from core.staad_export import export_staad
    receipts={}
    for method in ("linear","p_delta"):
        model=project(doc,digest,sec,method)
        model_sha=_dump(out/f"b1-{method}-model.json",model)
        result=json.loads(solve_json(json.dumps(model)))
        _dump(out/f"b1-{method}-result.json",result)
        r=result["result"];u=r["node_displacements_all"]["B1"]
        ux=[u[str(4*i+1)][0] for i in range(1,11)]
        reacts=[[r["reactions"][str(i+1)]["ULS_combos"]["B1"][k] for k in ("Fx_kn","Fy_kn","Mz_knm")] for i in range(4)]
        ref=doc["linear" if method=="linear" else "independent_consistent_pdelta"]
        uxerr=np.max(np.abs((np.array(ux)-ref["story_ux_m"])/ref["story_ux_m"]))
        acterr=np.max(np.abs((np.array(reacts)-ref["base_reactions_kN_kNm"])/ref["base_reactions_kN_kNm"]))
        if method=="linear":
            assert uxerr<1e-7 and acterr<1e-7,(uxerr,acterr)
        export=export_staad(model,{"source_method":"linear_snapshot","precision":"engineering"})
        (out/f"b1-{method}.std").write_text(export["std_text"]);_dump(out/f"b1-{method}-mapping.json",export["mapping"])
        receipts[method]={"model_sha":model_sha,"solver_input_sha":result["input_sha256"],"ux_m":ux,"base_reactions":reacts,
            "max_ux_rel_independent":float(uxerr),"max_action_rel_independent":float(acterr),
            "top_mm":ux[-1]*1000,"published_top_mm":PUBLISHED_UX[-1]*25.4,
            "published_ux_rel_max":float(np.max(np.abs((np.array(ux)-np.array(PUBLISHED_UX)*IN)/(np.array(PUBLISHED_UX)*IN)))),
            "published_reaction_rel_max":float(np.max(np.abs((np.array(reacts)-np.array(PUBLISHED_REACTIONS)*[KIP,KIP,KIP*FT])/(np.array(PUBLISHED_REACTIONS)*[KIP,KIP,KIP*FT])))),
            "equilibrium":r["equilibrium_by_combo"]["B1"],"steel_design_status":r["steel_design"]["status"],
            "analysis_warnings":r["analysis_warnings"],"convergence":r.get("p_delta_convergence_by_combo",{}).get("B1")}
    _dump(out/"b1-summary.json",{"source_freeze_sha256":digest,"receipts":receipts,"qualification":"Comparison only; no exact original STAAD table or two-step implementation, no member design or licensed STAAD execution."})
    print(json.dumps({k:{f:v[f] for f in ["top_mm","max_ux_rel_independent","max_action_rel_independent","published_ux_rel_max","published_reaction_rel_max","steel_design_status"]} for k,v in receipts.items()},indent=2))
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--csv",type=Path,required=True);parser.add_argument("--out",type=Path,required=True);parser.add_argument("--freeze-only",action="store_true");args=parser.parse_args()
    if args.freeze_only:
        _,h,_=freeze(args.csv,args.out);print(h)
    else:run(args.csv,args.out)
