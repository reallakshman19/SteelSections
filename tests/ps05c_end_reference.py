"""Independent end-action recovery for the existing ten STAAD exchange models.
No STAAD run is implied. Local nodal force convention, all 12 components.
"""
import json,pathlib,sys,hashlib
from dataclasses import asdict
import numpy as np
from ps05b_frame_reference import fixtures,model_data,loads,local_stiffness,reference,staad_deck
from core.frame_solver import build_and_solve

def recover(inp,topo,ms,E,G,factors,displacements):
    _,uniform=loads(inp,topo,ms,factors)
    ends={}
    for name,m in ms.items():
        R=np.kron(np.eye(4),m["R"])
        d=R@np.r_[displacements[m["ni"]],displacements[m["nj"]]]
        k=local_stiffness(m,E,G);L=m["length"];q=m["R"]@np.array([0,uniform.get(name,0),0])
        f=np.zeros(12);f[:3]=f[6:9]=q*L/2
        f[4]=-q[2]*L**2/12;f[10]=-f[4];f[5]=q[1]*L**2/12;f[11]=-f[5]
        rel=[3,4,5,10,11] if m.get("pinned") else m.get("joint_release_local_dofs",[])
        if rel:
            active=[i for i in range(12) if i not in rel]
            d[rel]=np.linalg.solve(k[np.ix_(rel,rel)],f[rel]-k[np.ix_(rel,active)]@d[active])
        ends[name]=(k@d-f).tolist()
    return ends

def run(out):
    out.mkdir(parents=True,exist_ok=True);summary=[]
    for i,inp in enumerate(fixtures(),1):
        topo,ms,E,G,combos=model_data(inp);actual=build_and_solve(inp)
        deck,ns,ids=staad_deck(inp,topo,ms,E,G,combos)
        tag=f"{i:02d}-{inp.support_type.replace(' ','-')}";(out/(tag+".std")).write_text(deck)
        refs={};maxr=maxd=maxe=0.;nr=nd=ne=0
        for num,(combo,f) in enumerate(combos.items(),1):
            r,d=reference(inp,topo,ms,E,G,f);ends=recover(inp,topo,ms,E,G,f,d)
            ar={n:[(actual["reactions"][n]["ULS_combos"]|actual["reactions"][n]["SLS_combos"])[combo][k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")] for n in r}
            ad=actual["node_displacements_all"][combo];ae=actual["member_local_end_actions"][combo]
            for expected,observed in ((r,ar),(d,ad),(ends,ae)):
                for key in expected:
                    np.testing.assert_allclose(expected[key],observed[key],rtol=1e-7,atol=1e-7,err_msg=f"{tag}:{combo}:{key}")
            maxr=max(maxr,max(abs(a-b) for n in r for a,b in zip(r[n],ar[n])));nr+=6*len(r)
            maxd=max(maxd,max(abs(a-b) for n in d for a,b in zip(d[n],ad[n])));nd+=6*len(d)
            maxe=max(maxe,max(abs(a-b) for n in ends for a,b in zip(ends[n],ae[n])));ne+=12*len(ends)
            refs[str(num)]={"name":combo,"reactions":r,"displacements_m_rad":d,"member_end_actions_local":ends}
        (out/(tag+".json")).write_text(json.dumps({"input":asdict(inp),"deck_sha256":hashlib.sha256(deck.encode()).hexdigest(),"node_ids":ns,"member_ids":ids,
            "expected_independent":refs,"pynite": {"displacements":actual["node_displacements_all"],"end_actions":actual["member_local_end_actions"],"reactions":actual["reactions"],"stability":actual["elastic_stability"]},
            "external_staad_status":"NOT_RUN"},indent=2))
        summary.append({"case":tag,"combos":len(combos),"reaction_components":nr,"displacement_rotation_components":nd,
                        "member_end_components":ne,"max_reaction_difference":maxr,"max_displacement_rotation_difference":maxd,"max_member_end_difference":maxe,"STAAD":"NOT_RUN"})
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))
    return summary
if __name__=="__main__":run(pathlib.Path(sys.argv[1]))
