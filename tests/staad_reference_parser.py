"""Independent parser for this *bounded* STAAD command subset.
Different code path and same PyNite engine; not a Bentley executable/parser.
"""
import math
from collections import defaultdict
import numpy as np

C=("FX","FY","FZ","MX","MY","MZ")
D=("DX","DY","DZ","RX","RY","RZ")

def parse_std(text):
    result={"nodes":{},"members":{},"properties":{},"beta":{},"releases":{},"supports":{},"constants":{},"primary":{},"combinations":{},"analysis":False}
    lines=[];pending=""
    for line in text.splitlines():
        assert len(line)<=79 and line.isascii()
        if not line.strip() or line.lstrip().startswith("*"):continue
        if line.endswith(" -"):pending+=line[:-1]+" ";continue
        lines.append((pending+line).strip());pending=""
    assert not pending and lines[0]=="STAAD SPACE" and lines[-1]=="FINISH"
    assert "UNIT METER KN" in lines and "SET SHEAR" in lines and "SELFWEIGHT" not in text
    state=None;case=None
    headings={"JOINT COORDINATES":"nodes","MEMBER INCIDENCES":"members","MEMBER PROPERTY":"properties","CONSTANTS":"constants","MEMBER RELEASE":"releases","SUPPORTS":"supports","JOINT LOAD":"joint","MEMBER LOAD":"member"}
    for s in lines[1:]:
        t=s.split()
        if s in ("INPUT WIDTH 79","UNIT METER KN","SET SHEAR","FINISH"):continue
        if s in headings:state=headings[s];continue
        if s.startswith("LOAD COMB "):
            case=int(t[2]);assert case not in result["combinations"] and case not in result["primary"];result["combinations"][case]={};state="combo";continue
        if s.startswith("LOAD "):
            case=int(t[1]);assert case not in result["primary"];result["primary"][case]={"joint":[],"member":[]};state="load";continue
        if s.startswith("PERFORM ANALYSIS"):result["analysis"]=True;state=None;continue
        if s.startswith("PRINT "):continue
        if state=="nodes":
            n=int(t[0]);assert n not in result["nodes"] and len(t)==4;result["nodes"][n]=list(map(float,t[1:]))
        elif state=="members":
            n=int(t[0]);assert n not in result["members"] and len(t)==3;result["members"][n]=tuple(map(int,t[1:]))
        elif state=="properties":
            n=int(t[0]);assert n not in result["properties"] and t[1]=="PRIS" and len(t)==10
            result["properties"][n]={t[i]:float(t[i+1]) for i in range(2,len(t),2)}
            assert set(result["properties"][n])=={"AX","IX","IY","IZ"}
        elif state=="constants":
            if t[0]=="BETA":assert t[2]=="MEMBER" and len(t)==4;result["beta"][int(t[3])]=float(t[1])
            else:assert t[0] in ("E","G","POISSON","DENSITY") and t[2]=="ALL";result["constants"][t[0]]=float(t[1])
        elif state=="releases":
            n=int(t[0]);end=t[1];assert end in ("START","END") and all(c in C for c in t[2:])
            result["releases"][(n,end)]=t[2:]
        elif state=="supports":
            n=int(t[0]);assert n not in result["supports"];fixed=[True]*6;spring={}
            if t[1]=="PINNED":fixed[3:]=[False]*3
            elif t[1:3]==["FIXED","BUT"]:
                i=3;saw_spring=False
                while i<len(t):
                    c=t[i]
                    if c.startswith("K"):j=C.index(c[1:]);spring[D[j]]=float(t[i+1]);fixed[j]=False;i+=2;saw_spring=True
                    else:assert not saw_spring,"STAAD free DOFs must precede springs";fixed[C.index(c)]=False;i+=1
            else:assert t[1:]==["FIXED"]
            result["supports"][n]=(fixed,spring)
        elif state=="joint":
            assert len(t)==3 and t[1] in C;result["primary"][case]["joint"].append((int(t[0]),t[1],float(t[2])))
        elif state=="member":
            assert t[1] in ("CON","CMOM","UNI","TRAP") and t[2] in ("GX","GY","GZ")
            if t[1]=="TRAP" or t[1]=="UNI" and len(t)==6:
                assert len(t)==(7 if t[1]=="TRAP" else 6)
                wa=float(t[3]);wb=float(t[4]) if t[1]=="TRAP" else wa
                x0,x1=map(float,t[-2:])
                result["primary"][case].setdefault("line",[]).append((int(t[0]),t[2],wa,wb,x0,x1))
            else:
                assert len(t)==(4 if t[1]=="UNI" else 5)
                result["primary"][case]["member"].append((int(t[0]),t[1],t[2],float(t[3]),None if len(t)==4 else float(t[4])))
        elif state=="combo":
            assert len(t)%2==0
            for i in range(0,len(t),2):
                c=int(t[i]);assert c in result["primary"] and c not in result["combinations"][case]
                result["combinations"][case][c]=float(t[i+1])
        else:raise AssertionError((state,s))
    assert set(result["members"])==set(result["properties"])
    assert all(i in result["nodes"] and j in result["nodes"] for i,j in result["members"].values())
    return result

def totals(parsed):
    result={}
    for case,rows in parsed["primary"].items():
        F=np.zeros(3);M=np.zeros(3)
        def push(c,v,xyz):
            i=C.index(c)
            if i<3:
                f=np.zeros(3);f[i]=v;F[:]+=f;M[:]+=np.cross(xyz,f)
            else:M[i-3]+=v
        for n,c,v in rows["joint"]:push(c,v,parsed["nodes"][n])
        for n,k,c,v,loc in rows["member"]:
            i,j=parsed["members"][n];a,b=map(np.array,(parsed["nodes"][i],parsed["nodes"][j]));L=np.linalg.norm(b-a)
            push(("M" if k=="CMOM" else "F")+c[1],v*L if k=="UNI" else v,(a+b)/2 if k=="UNI" else a+(b-a)*loc/L)
        for n,c,wa,wb,x0,x1 in rows.get("line",[]):
            i,j=parsed["members"][n];a,b=map(np.array,(parsed["nodes"][i],parsed["nodes"][j]));L=np.linalg.norm(b-a)
            assert 0<=x0<x1<=L+1e-7
            # Independent Simpson integration of signed linear force and x*force.
            for x,v,w in ((x0,wa,1),((x0+x1)/2,(wa+wb)/2,4),(x1,wb,1)):
                push("F"+c[1],(x1-x0)*v*w/6,a+(b-a)*x/L)
        result[case]=np.r_[F,M]
    return result

def solve_parsed(parsed):
    from Pynite import FEModel3D
    from Pynite.Member3D import Member3D
    from Pynite.PhysMember import PhysMember
    # STAAD incidences denote explicit analytical edges; coincident/interior
    # nodes never automatically split an edge in this reference adapter.
    class Edge(PhysMember):
        def descritize(self):
            sub=Member3D(self.model,self.name+"a",self.i_node,self.j_node,self.material.name,self.section.name,self.rotation,self.tension_only,self.comp_only)
            sub.Releases=list(self.Releases);sub.DistLoads=[list(x) for x in self.DistLoads];sub.PtLoads=[list(x) for x in self.PtLoads];sub.active={c:True for c in self.model.load_combos};self.sub_members={sub.name:sub}
    class ParsedFrame(FEModel3D):
        def add_member(self,*args,**kw):
            n=super().add_member(*args,**kw);x=self.members[n]
            self.members[n]=Edge(self,n,x.i_node,x.j_node,x.material.name,x.section.name,x.rotation,x.tension_only,x.comp_only);return n
    fe=ParsedFrame();c=parsed["constants"];E=c["E"];nu=c.get("POISSON",E/(2*c.get("G",E/2.6))-1);G=c.get("G",E/(2*(1+nu)))
    fe.add_material("STAAD",E,G,nu,c["DENSITY"])
    for n,xyz in parsed["nodes"].items():fe.add_node(str(n),*xyz)
    rel=("Dxi","Dyi","Dzi","Rxi","Ryi","Rzi","Dxj","Dyj","Dzj","Rxj","Ryj","Rzj")
    for n,(i,j) in parsed["members"].items():
        sec=parsed["properties"][n];name=str(n);fe.add_section("P"+name,sec["AX"],sec["IY"],sec["IZ"],sec["IX"])
        fe.add_member(name,str(i),str(j),"STAAD","P"+name,rotation=parsed["beta"].get(n,0.))
        rr=[x in parsed["releases"].get((n,end),[]) for end in ("START","END") for x in C]
        if any(rr):fe.def_releases(name,**{k:True for k,v in zip(rel,rr) if v})
    for n,(fixed,springs) in parsed["supports"].items():
        fe.def_support(str(n),*fixed)
        for d,k in springs.items():fe.def_support_spring(str(n),d,k*180/math.pi if d.startswith("R") else k)
    for case,rows in parsed["primary"].items():
        for n,c,v in rows["joint"]:fe.add_node_load(str(n),c,v,case=str(case))
        for n,k,c,v,loc in rows["member"]:
            direction=("M" if k=="CMOM" else "F")+c[1]
            if k=="UNI":fe.add_member_dist_load(str(n),direction,v,v,case=str(case))
            else:fe.add_member_pt_load(str(n),direction,v,loc,case=str(case))
        for n,c,wa,wb,x0,x1 in rows.get("line",[]):fe.add_member_dist_load(str(n),"F"+c[1],wa,wb,x0,x1,case=str(case))
    for case,f in parsed["combinations"].items():fe.add_load_combo(str(case),{str(k):v for k,v in f.items()})
    fe.analyze_linear(log=False,check_stability=True,check_statics=False,sparse=True)
    return fe

def compare_parsed(reply,payload,run_solve=True):
    p=parse_std(reply["std_text"]);m=reply["mapping"];r=payload["result"]
    assert payload["input_sha256"]==m["source_input_sha256"]
    assert len(p["nodes"])==len(m["nodes"]) and len(p["members"])==len(m["members"])
    nodes={q["source_id"]:q["staad_id"] for q in m["nodes"]}
    members={q["source_id"]:q["staad_id"] for q in m["members"]}
    for q in m["nodes"]:assert p["nodes"][q["staad_id"]]==q["xyz_m"]
    for q in m["members"]:
        n=q["staad_id"];assert p["members"][n]==(q["i"],q["j"])
        assert p["properties"][n]=={"AX":q["A_m2"],"IX":q["J_m4"],"IY":q["Iy_m4"],"IZ":q["Iz_m4"]}
        assert p["beta"].get(n,0)==q["beta_deg"]
        for which,flags in [("START",q["release_start"]),("END",q["release_end"])]:assert p["releases"].get((n,which),[])==[k for k,v in zip(C,flags) if v]
    for sp in m["supports"]:
        if any(sp["fixed"]) or sp["emitted_springs"]:assert p["supports"][sp["node"]]==(sp["fixed"],sp["emitted_springs"])
    t=totals(p);fmap={q["source_name"]:q["staad_id"] for q in m["primary_cases"]};assert set(t)==set(fmap.values())
    for q in m["primary_cases"]:np.testing.assert_allclose(t[q["staad_id"]],q["force_kN"]+q["moment_kNm"],atol=1e-7,rtol=1e-9)
    for c in m["combinations"]:
        factors={fmap[k]:v for k,v in c["factors"].items()}
        assert p["combinations"][c["staad_id"]]==factors
        applied=sum((t[k]*v for k,v in factors.items()),np.zeros(6))
        np.testing.assert_allclose(applied,c["applied_force_kN"]+c["applied_moment_kNm"],atol=1e-6,rtol=1e-9)
        # Independently compare all support forces/moments about global origin.
        actual=np.zeros(6)
        for source,row in r["reactions"].items():
            vals=row[c["group"]+"_combos"][c["source_name"]];f=np.array([vals[k] for k in ("Fx_kn","Fy_kn","Fz_kn")])
            actual[:3]+=f;actual[3:]+=np.array([vals[k] for k in ("Mx_knm","My_knm","Mz_knm")])+np.cross(p["nodes"][nodes[source]],f)
        np.testing.assert_allclose(actual,-applied,atol=1e-5,rtol=1e-8)
    counts={"reactions":0,"displacements":0,"member_end_actions":0};maxima={k:0. for k in counts}
    if run_solve:
        fe=solve_parsed(p)
        def check(k,a,b,tol):
            a=np.array(a).ravel();b=np.array(b).ravel();np.testing.assert_allclose(a,b,atol=tol,rtol=1e-7)
            counts[k]+=len(a);maxima[k]=max(maxima[k],float(np.max(np.abs(a-b))))
        for q in m["combinations"]:
            c=str(q["staad_id"]);name=q["source_name"]
            for sid,row in r["reactions"].items():
                node=fe.nodes[str(nodes[sid])];v=row[q["group"]+"_combos"][name]
                check("reactions",[getattr(node,k)[c] for k in ("RxnFX","RxnFY","RxnFZ","RxnMX","RxnMY","RxnMZ")],[v[k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")],1e-6)
            for sid,vals in r["node_displacements_all"][name].items():
                node=fe.nodes[str(nodes[sid])];check("displacements",[getattr(node,d)[c] for d in D],vals,1e-9)
            for sid,vals in r["member_local_end_actions"][name].items():
                edge=fe.members[str(members[sid])];sub=next(iter(edge.sub_members.values()))
                check("member_end_actions",sub.f(c),vals,1e-6)
    return {"nodes":len(nodes),"members":len(members),"supports":len(p["supports"]),"combos":len(p["combinations"]),"scalar_comparisons":counts,"maximum_absolute_differences":maxima,"source_input_sha256":m["source_input_sha256"],"std_sha256":m["std_sha256"],"scope":"INDEPENDENT_SUBSET_PARSE_SAME_ENGINE_REASSEMBLY_NOT_STAAD_EXECUTION"}
