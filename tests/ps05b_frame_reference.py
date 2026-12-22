"""Independent Euler-Bernoulli stiffness reference and unrun STAAD input decks.

Uses production topology and catalogue as shared input; independent assembly,
release condensation and load vectors. Does not import PyNite in reference.
"""
import json, math, pathlib
from dataclasses import asdict
import numpy as np
from core.frame_topology import SUPPORT_TYPES,SupportInput,PipeLoad,build_frame_topology
from core.analysis_settings import load_combinations
from core.bs_sections import BS_SECTIONS


def fixtures():
    for t in SUPPORT_TYPES:
        for variant in (0,1):
            yield SupportInput(t,2.5,1.8,"UC 152x152x30","UB 203x133x25",35,10.5,8,45,-4,
              rotate_post_90=bool(variant),use_knee_brace=bool(variant and t!="Cantilever"),
              include_self_weight=bool(variant),load_offset_ratio=.85,
              pipe_loads=(PipeLoad("A",.15,13,-6,2,16,3),PipeLoad("B",.85,22,7,-5,0,-4)) if variant else None)


def model_data(inp):
    topo=build_frame_topology(inp);cfg=inp.analysis
    E=cfg.elastic_modulus_mpa*1000;G=E/(2*(1+cfg.poisson_ratio))
    nodes=topo["nodes"];members={}
    for name,m in topo["members"].items():
        a,b=np.array(nodes[m["ni"]]),np.array(nodes[m["nj"]])
        axis=b-a;L=float(np.linalg.norm(axis));x=axis/L
        z=np.array([0.,0.,1.]) if abs(x[0])<1e-10 or x[0]>0 else np.array([0.,0.,-1.])
        y=np.cross(z,x)
        angle=math.radians(m.get("section_rotation_deg",0.));c,si=math.cos(angle),math.sin(angle)
        R=np.vstack([x,c*y+si*z,-si*y+c*z])
        s=BS_SECTIONS[m["section"]]
        Iy,Iz=(s.Ixx,s.Iyy) if m["rotated_90"] else (s.Iyy,s.Ixx)
        members[name]={**m,"length":L,"R":R,"A":s.A,"Iy":Iy,"Iz":Iz,"J":s.J,
                       "weight":s.mass_kg_m*cfg.gravity_m_s2/1000}
    hydro=any(p.fy_hydrotest_kn!=0 for _,p in topo["applied_loads"])
    seismic=any(p.fx_seismic_kn!=0 for _,p in topo["applied_loads"])
    uls,sls=load_combinations(cfg,hydro,seismic)
    return topo,members,E,G,{**uls,**sls}


def loads(inp,topo,members,factors):
    nodal={n:np.zeros(6) for n in topo["nodes"]};uniform={}
    D,T,W,H,E=[factors.get(k,0) for k in ("D","T","W","H","E")]
    for n,p in topo["applied_loads"]:
        h=p.fy_vertical_kn+p.fy_hydrotest_kn if inp.analysis.hydrotest_basis=="incremental" else (p.fy_hydrotest_kn or p.fy_vertical_kn)
        nodal[n][:3]+=np.array([p.fx_lateral_kn*W+p.fx_seismic_kn*E,
            -D*p.fy_vertical_kn-H*h,T*p.fz_friction_kn+E*inp.analysis.seismic_z_ratio*p.fx_seismic_kn])
    if inp.include_self_weight:
        for name,m in members.items():
            w=-(D+H)*m["weight"]
            if abs(m["R"][0,1])<1e-10:
                uniform[name]=w
            else:
                for n in (m["ni"],m["nj"]):nodal[n][1]+=w*m["length"]/2
    return nodal,uniform


def local_stiffness(m,E,G):
    L=m["length"];k=np.zeros((12,12))
    for idx,value in [([0,6],E*m["A"]/L),([3,9],G*m["J"]/L)]:
        k[np.ix_(idx,idx)]=value*np.array([[1.,-1.],[-1.,1.]])
    for idx,I,sign in [([1,5,7,11],m["Iz"],1),([2,4,8,10],m["Iy"],-1)]:
        base=E*I/L**3*np.array([[12,6*L,-12,6*L],[6*L,4*L*L,-6*L,2*L*L],
            [-12,-6*L,12,-6*L],[6*L,2*L*L,-6*L,4*L*L]])
        S=np.diag([1,sign,1,sign]);k[np.ix_(idx,idx)]=S@base@S
    return k


def reference(inp,topo,members,E,G,factors):
    names=list(topo["nodes"]); nd=len(names)*6
    ids={n:np.arange(i*6,i*6+6) for i,n in enumerate(names)}
    nodal,uniform=loads(inp,topo,members,factors)
    F=np.concatenate([nodal[n] for n in names]);K=np.zeros((nd,nd))
    for name,m in members.items():
        idx=np.r_[ids[m["ni"]],ids[m["nj"]]]
        k=local_stiffness(m,E,G);f=np.zeros(12)
        q=m["R"]@np.array([0,uniform.get(name,0),0]);L=m["length"]
        f[:3]=f[6:9]=q*L/2
        f[4]=-q[2]*L*L/12; f[10]=-f[4];f[5]=q[1]*L*L/12;f[11]=-f[5]
        rel=[3,4,5,10,11] if m.get("pinned") else m.get("joint_release_local_dofs",[])
        if rel:
            active=[i for i in range(12) if i not in rel]
            kab=k[np.ix_(active,rel)];kbb=k[np.ix_(rel,rel)]
            condensed=k[np.ix_(active,active)]-kab@np.linalg.solve(kbb,kab.T)
            loads_condensed=f[active]-kab@np.linalg.solve(kbb,f[rel])
            k=np.zeros((12,12));k[np.ix_(active,active)]=condensed
            f=np.zeros(12);f[active]=loads_condensed
        R=np.kron(np.eye(4),m["R"]);K[np.ix_(idx,idx)]+=R.T@k@R;F[idx]+=R.T@f
    fixed=np.concatenate([ids[n] for n in topo["support_nodes"]]);free=np.setdiff1d(np.arange(nd),fixed)
    d=np.zeros(nd);d[free]=np.linalg.solve(K[np.ix_(free,free)],F[free]);r=K@d-F
    return {n:r[ids[n]].tolist() for n in topo["support_nodes"]},{n:d[ids[n]].tolist() for n in names}


def staad_deck(inp,topo,members,E,G,combos):
    nodes={n:i+1 for i,n in enumerate(topo["nodes"])};ms={n:i+1 for i,n in enumerate(members)}
    fmt=lambda v:format(v,".12g")
    out=["STAAD SPACE","START JOB INFORMATION","ENGINEER DATE 20-Dec-2026","END JOB INFORMATION","UNIT METER KN","SET SHEAR","JOINT COORDINATES"]
    out += [f"{nodes[n]} "+" ".join(map(fmt,v)) for n,v in topo["nodes"].items()]
    out+=["MEMBER INCIDENCES"]+[f"{ms[n]} {nodes[m['ni']]} {nodes[m['nj']]}" for n,m in members.items()]
    out+=["MEMBER PROPERTY"]
    out += [f"{ms[n]} PRIS AX {fmt(m['A'])} IX {fmt(m['J'])} IY {fmt(m['Iy'])} IZ {fmt(m['Iz'])}" for n,m in members.items()]
    out+=["CONSTANTS",f"E {fmt(E)} ALL",f"POISSON {fmt(inp.analysis.poisson_ratio)} ALL"]
    if any(m.get("pinned") for m in members.values()):
        out+=["MEMBER RELEASE"]
        for n,m in members.items():
            if m.get("pinned"): out += [f"{ms[n]} START MX MY MZ",f"{ms[n]} END MY MZ"]
    out+=["SUPPORTS"," ".join(str(nodes[n]) for n in topo["support_nodes"])+" FIXED"]
    for i,(name,f) in enumerate(combos.items(),1):
        nloads,uniform=loads(inp,topo,members,f)
        out += [f"LOAD {i} TITLE CASE_{i}","JOINT LOAD"]
        for n,v in nloads.items():
            if any(v):out += [f"{nodes[n]} "+" ".join(f"{key} {fmt(val)}" for key,val in zip(("FX","FY","FZ","MX","MY","MZ"),v) if val)]
        if uniform:out+=["MEMBER LOAD"]+[f"{ms[n]} UNI GY {fmt(v)}" for n,v in uniform.items() if v]
    out+=["PERFORM ANALYSIS","PRINT SUPPORT REACTION","PRINT JOINT DISPLACEMENTS","PRINT MEMBER FORCES","FINISH"]
    return "\n".join(out)+"\n",nodes,ms


def run(out):
    from core.frame_solver import build_and_solve
    out.mkdir(parents=True,exist_ok=True);receipts=[]
    for i,inp in enumerate(fixtures(),1):
        topo,ms,E,G,combos=model_data(inp);actual=build_and_solve(inp)
        deck,ns,ids=staad_deck(inp,topo,ms,E,G,combos)
        tag=f"{i:02d}-{inp.support_type.replace(' ','-')}"
        (out/(tag+".std")).write_text(deck)
        expected={};mr=md=0.;nrx=nd=0
        for num,(combo,f) in enumerate(combos.items(),1):
            r,d=reference(inp,topo,ms,E,G,f);expected[str(num)]={"name":combo,"reactions":r,"displacement_m_rad":d}
            for n,v in r.items():
                py=actual["reactions"][n];py=(py["ULS_combos"]|py["SLS_combos"])[combo]
                vals=[py[k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")]
                mr=max(mr,max(abs(a-b) for a,b in zip(v,vals)));nrx+=6
                assert np.allclose(v,vals,rtol=1e-7,atol=1e-7),(tag,combo,n,v,vals)
            if combo==actual["sls_combo"]:
                for n,v in d.items():
                    md=max(md,max(abs(a-b) for a,b in zip(v[:3],actual["node_disp_sls"][n])));nd+=3
                    assert np.allclose(v[:3],actual["node_disp_sls"][n],rtol=1e-7,atol=1e-9),(tag,n,v)
        (out/(tag+".json")).write_text(json.dumps({"input":asdict(inp),"nodes":ns,"members":ids,
             "reference":expected,"pynite_reactions":actual["reactions"],"pynite_primary_displacements":actual["node_disp_sls"],
             "external_staad_status":"NOT_RUN"},indent=2))
        receipts.append({"case":tag,"combinations":len(combos),"reaction_components":nrx,"translation_components":nd,
                         "max_abs_reaction_kn_knm":mr,"max_abs_translation_m":md,"staad":"NOT_RUN"})
    (out/"reference-summary.json").write_text(json.dumps(receipts,indent=2))
    print(json.dumps(receipts,indent=2))
    return receipts

if __name__=="__main__":
    import sys
    run(pathlib.Path(sys.argv[1]))
