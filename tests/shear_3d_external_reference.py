"""Independent OpenSees 3D ElasticTimoshenkoBeam comparator, local opt-in.
Primary API: https://opensees.berkeley.edu/wiki/index.php/Elastic_Timoshenko_Beam_Column_Element
No candidate element assembly or equivalent load interpolation in reference.
Point actions are on independently inserted nodes; one released axis is an
explicit coincident joint tied in its other five coordinates.
"""
import argparse,json,math
from pathlib import Path
import numpy as np
from core.bs_sections import BS_SECTIONS
from core.workbench_schema import ProjectModel,JointPort,PhysicalMember,SupportAssembly,InterfaceLoad

SEC=next(s for s in BS_SECTIONS.values() if s.section_type=="UB")
E=205e6;G=E/2.6;AY=.35*SEC.A;AZ=.55*SEC.A

def fixture():
    xyz={"A":(0.,0.,0.),"B":(0.,2.,0.),"C":(3.,2.,0.),"D":(3.,0.,0.),"E":(1.,1.7,2.),"F":(1.,0.,2.)}
    ports=tuple(JointPort(k,v) for k,v in xyz.items())
    data=[("AB","A","B",12.,False),("BC","B","C",0.,False),("DC","D","C",37.,True),("BE","B","E",-23.,False),("CE","C","E",41.,False),("FE","F","E",8.,False)]
    members=[]
    for n,i,j,beta,r90 in data:
        members.append(PhysicalMember(n,i,j,*xyz[i],*xyz[j],SEC.name,"beam",rotation_deg=beta,rotated_90=r90,
             releases_j=(False,False,False,False,False,True) if n=="BC" else (False,)*6))
    supports=tuple(SupportAssembly("S"+n,n,xyz[n]) for n in ("A","D","F"))
    loads=[]
    for n,f in [("B",[5.,-8.,3.,.4,.3,.2]),("C",[2.,-7.,1.,-.3,.8,.5]),("E",[-3.,-4.,8.,.5,.4,-.7])]:
        loads.append(InterfaceLoad("L"+n,"joint","port",n,xyz[n],action_reference="target",actions_by_case={"D":dict(zip(("FX","FY","FZ","MX","MY","MZ"),f))}))
    t=.37;pos=tuple((1-t)*a+t*b for a,b in zip(xyz["B"],xyz["E"]))
    loads.append(InterfaceLoad("LP","actual interior","member","BE",pos,station_ratio=t,action_reference="target",actions_by_case={"D":{"FX":2.,"FY":-3.,"FZ":1.,"MY":.5,"MZ":-.25}}))
    model=ProjectModel(project_id="3D-SHEAR-EXTERNAL",joint_ports=ports,members=tuple(members),supports=supports,interface_loads=tuple(loads),metadata={"include_self_weight":False,"analysis_method":"linear"},load_combinations={"ULS":{"C":{"D":1.}},"SLS":{"S":{"D":1.}}}).to_dict()
    opts={"method":"linear_shear_3d","combination":"C","shear_areas":{SEC.name:{"major_mm2":AY*1e6,"minor_mm2":AZ*1e6,"source":"Synthetic external solver reference, not catalogue claims"}}}
    return model,opts

def axes_independent(a,b,beta):
    x=np.array(b)-a;x=x/np.linalg.norm(x)
    # y-up: project global +Y onto normal plane; exact vertical uses +Z
    if abs(abs(x[1])-1)<1e-14:
        z=np.array([0.,0.,1.]);y=np.cross(z,x)
    else:
        y=np.array([0.,1.,0.])-x*x[1];y/=np.linalg.norm(y);z=np.cross(x,y)
    t=math.radians(beta)
    return np.vstack([x,y*math.cos(t)+z*math.sin(t),z*math.cos(t)-y*math.sin(t)])

def run(model):
    import openseespy.opensees as ops
    ops.wipe();ops.model("basic","-ndm",3,"-ndf",6)
    ids={p["id"]:i+1 for i,p in enumerate(model["joint_ports"])};pts={p["id"]:np.array(p["xyz_m"]) for p in model["joint_ports"]}
    for name,node in ids.items():ops.node(node,*pts[name])
    for s in model["supports"]:ops.fix(ids[s["port_id"]],*[int(v) for v in s["restraint_6dof"]])
    nextnode=len(ids)+1;nextel=1;trans=1;maps={};points={}
    for m in model["members"]:
        a,b=pts[m["ni_port"]],pts[m["nj_port"]];A=ids[m["ni_port"]];B=ids[m["nj_port"]]
        lds=[ld for ld in model["interface_loads"] if ld["target_type"]=="member" and ld["target_id"]==m["id"]]
        axes=axes_independent(a,b,m["rotation_deg"])
        if any(m["releases_j"]):
            assert m["id"]=="BC" and np.allclose(axes,np.eye(3))
            ops.node(nextnode,*b);ops.equalDOF(B,nextnode,1,2,3,4,5);B=nextnode;nextnode+=1
        stations=sorted({0.,1.,*[ld["station_ratio"] for ld in lds]});node_by={0.:A,1.:B}
        for t in stations[1:-1]:
            ops.node(nextnode,*((1-t)*a+t*b));node_by[t]=nextnode;nextnode+=1
        for ld in lds:points[ld["id"]]=node_by[ld["station_ratio"]]
        Iy,Iz,ay,az=(SEC.Ixx,SEC.Iyy,AZ,AY) if m["rotated_90"] else (SEC.Iyy,SEC.Ixx,AY,AZ)
        ops.geomTransf("Linear",trans,*axes[2]);eids=[]
        for t,u in zip(stations,stations[1:]):
            ops.element("ElasticTimoshenkoBeam",nextel,node_by[t],node_by[u],E,G,SEC.A,SEC.J,Iy,Iz,ay,az,trans)
            eids.append(nextel);nextel+=1
        maps[m["id"]]=eids;trans+=1
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1)
    for ld in model["interface_loads"]:
        node=ids[ld["target_id"]] if ld["target_type"]=="port" else points[ld["id"]]
        v=ld["actions_by_case"]["D"];ops.load(node,*[v.get(k,0.) for k in ("FX","FY","FZ","MX","MY","MZ")])
    ops.constraints("Transformation");ops.numberer("RCM");ops.system("BandGeneral");ops.algorithm("Linear");ops.integrator("LoadControl",1.);ops.analysis("Static")
    if ops.analyze(1)!=0:raise RuntimeError("OpenSees independent solve failed")
    ops.reactions()
    result={"version":ops.version(),"nodes":{n:ops.nodeDisp(i) for n,i in ids.items()},"reactions":{s["id"]:ops.nodeReaction(ids[s["port_id"]]) for s in model["supports"]},
        "member_actions":{name:[*ops.eleResponse(v[0],"localForce")[:6],*ops.eleResponse(v[-1],"localForce")[6:]] for name,v in maps.items()}}
    ops.wipe();return result

def run_deck(std):
    """Parse the actual emitted single-case STD and run its spatial model in
    OpenSees. This fixture has fixed bases and one aligned MZ release;
    refuse rather than silently approximating unsupported command cases."""
    import openseespy.opensees as ops
    from test_workbench_shear_3d import parse_deck
    nodes,members,props,refs,rels,loads=parse_deck(std)
    assert "PERFORM ANALYSIS" in std and "PDELTA" not in std
    ops.wipe();ops.model("basic","-ndm",3,"-ndf",6)
    for n,p in nodes.items():ops.node(n,*p)
    fixed=[];state=False
    for line in std.splitlines():
        if line=="SUPPORTS":state=True;continue
        if line.startswith("LOAD "):state=False
        if state:
            v=line.split();assert v[1:]==["FIXED"]
            n=int(v[0]);fixed.append(n);ops.fix(n,1,1,1,1,1,1)
    material_E=float(next(l.split()[1] for l in std.splitlines() if l.startswith("E ")))
    material_nu=float(next(l.split()[1] for l in std.splitlines() if l.startswith("POISSON ")))
    material_G=material_E/(2*(1+material_nu))
    nextnode=max(nodes)+1;nextel=1;mapping={};loadnodes=[]
    for i,(na,nb) in members.items():
        a,b=nodes[na],nodes[nb];d=b-a;L=np.linalg.norm(d);x=d/L
        y=refs[i]-a;y-=x*(y@x);y/=np.linalg.norm(y);z=np.cross(x,y)
        local_load=[w for sec,w in loads if sec=="MEMBER LOAD" and int(w[0])==i]
        stations=sorted({0.,1.,*[float(w[4])/L for w in local_load]})
        assert all(w[1] in ("CON","CMOM") for w in local_load)
        end=nb
        if (i,"END") in rels:
            assert rels[i,"END"]==["MZ"] and np.allclose([x,y,z],np.eye(3))
            ops.node(nextnode,*b);ops.equalDOF(nb,nextnode,1,2,3,4,5);end=nextnode;nextnode+=1
        assert (i,"START") not in rels
        station_nodes={0.:na,1.:end}
        for t in stations[1:-1]:
            ops.node(nextnode,*(a+t*d));station_nodes[t]=nextnode;nextnode+=1
        pp=props[i];ops.geomTransf("Linear",i,*z);tags=[]
        for t,u in zip(stations,stations[1:]):
            ops.element("ElasticTimoshenkoBeam",nextel,station_nodes[t],station_nodes[u],material_E,material_G,pp["AX"],pp["IX"],pp["IY"],pp["IZ"],pp["AY"],pp["AZ"],i)
            tags.append(nextel);nextel+=1
        mapping[i]=tags
        for w in local_load:
            v=np.zeros(6);v["XYZ".index(w[2][-1])+(3 if w[1]=="CMOM" else 0)]=float(w[3])
            loadnodes.append((station_nodes[float(w[4])/L],v))
    for sec,w in loads:
        if sec=="JOINT LOAD":
            v=np.zeros(6);v[("FX","FY","FZ","MX","MY","MZ").index(w[1])]=float(w[2]);loadnodes.append((int(w[0]),v))
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1)
    for i,v in loadnodes:ops.load(i,*v)
    ops.constraints("Transformation");ops.numberer("RCM");ops.system("BandGeneral");ops.algorithm("Linear");ops.integrator("LoadControl",1.);ops.analysis("Static")
    assert ops.analyze(1)==0
    ops.reactions()
    answer={"nodes":{i:ops.nodeDisp(i) for i in nodes},"reactions":{i:ops.nodeReaction(i) for i in fixed},"member_actions":{i:[*ops.eleResponse(v[0],"localForce")[:6],*ops.eleResponse(v[-1],"localForce")[6:]] for i,v in mapping.items()}}
    ops.wipe();return answer

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--fixture",type=Path);a=p.parse_args()
    model,options=fixture();ref=run(model)
    from core.workbench_shear_3d import solve_spatial_shear
    candidate=solve_spatial_shear(model,options)
    receipt={}
    for key,field in (("nodes","node_displacements_m_rad"),("reactions","support_reactions_kn_knm"),("member_actions","member_actions")):
        actual=candidate[field]
        if key=="member_actions":actual={n:v["local_end_actions"] for n,v in actual.items()}
        err=max(abs(x-y) for n,v in ref[key].items() for x,y in zip(v,actual[n]))
        receipt[key+"_max_abs_error"]=err
        assert err<1e-7,(key,err)
    ex=candidate["staad_comparison"];mp=ex["mapping"]
    deck=run_deck(ex["std_text"])
    for k,records,identifier in (("nodes",mp["nodes"],"staad_id"),("reactions",mp["supports"],"staad_node"),("member_actions",mp["members"],"staad_id")):
        err=max(abs(x-y) for row in records for x,y in zip(deck[k][row[identifier]],ref[k][row["source_id"]]))
        receipt["parsed_std_"+k+"_max_abs_error"]=err
        assert err<1e-7,(k,err)
    (a.out).mkdir(parents=True,exist_ok=True)
    (a.out/"opensees-from-std.json").write_text(json.dumps(deck,indent=2))
    receipt.update(opensees_version=ref["version"],equilibrium=candidate["equilibrium"],release_recovery=candidate["member_actions"]["BC"]["released_force_residual_max"],licensed_staad_run=False)
    a.out.mkdir(parents=True,exist_ok=True)
    for name,data in [("model.json",model),("options.json",options),("opensees.json",ref),("candidate.json",candidate),("receipt.json",receipt)]:(a.out/name).write_text(json.dumps(data,indent=2)+"\n")
    ex=candidate["staad_comparison"];(a.out/"spatial-comparison.std").write_bytes(ex["std_text"].encode("ascii"));(a.out/"spatial-mapping.json").write_text(json.dumps(ex["mapping"],indent=2))
    if a.fixture:a.fixture.write_text(json.dumps({"model":model,"options":options,"reference":ref,"receipt":receipt},indent=2)+"\n")
    print(json.dumps(receipt,indent=2))
