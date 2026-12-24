"""Synthetic industrial structural benchmarks with real external OpenSees.
Explicit engineering test vectors, not plant or design cases.
"""
import argparse,json,math
from pathlib import Path
import numpy as np
from core.workbench_schema import ProjectModel,JointPort,PhysicalMember,SupportAssembly,InterfaceLoad
from core.bs_sections import BS_SECTIONS
from shear_3d_external_reference import axes_independent

SEC=BS_SECTIONS["UB 254x146x31"];E=205e6;G=E/2.6;AY=.4*SEC.A;AZ=.55*SEC.A

def make(name,coords,edges,bases,loads):
    ports=tuple(JointPort(n,xyz) for n,xyz in coords.items())
    members=[]
    for i,(a,b,role,beta,release) in enumerate(edges,1):
        members.append(PhysicalMember(f"M{i}",a,b,*coords[a],*coords[b],SEC.name,role,rotation_deg=beta,
          releases_j=(False,False,False,False,False,True) if release else (False,)*6))
    supports=tuple(SupportAssembly("S"+n,n,coords[n]) for n in bases)
    lds=[]
    for i,(n,actions) in enumerate(loads,1):
        lds.append(InterfaceLoad(f"L{i}","synthetic reviewed concurrent","port",n,coords[n],action_reference="target",actions_by_case=actions))
    # Actual eccentric station force+moment on the first horizontal beam.
    mem=next(m for m in members if m.role=="beam");t=.37
    pos=tuple((1-t)*a+t*b for a,b in zip(coords[mem.ni_port],coords[mem.nj_port]))
    lds.append(InterfaceLoad("ECC","equipment interface force/couple","member",mem.id,pos,station_ratio=t,action_reference="target",
      actions_by_case={"D":{"FY":-12.,"MX":.6,"MZ":-1.2},"W":{"FZ":2.,"MY":.4}}))
    model=ProjectModel(project_id=name,joint_ports=ports,members=tuple(members),supports=supports,interface_loads=tuple(lds),
      metadata={"include_self_weight":False,"analysis_method":"linear"},load_combinations={"ULS":{"C":{"D":1.2,"W":1.,"E":.8}},"SLS":{"S":{"D":1.,"W":1.}}}).to_dict()
    opt={"method":"linear_shear_3d","combination":"C","subdivisions":1,"shear_areas":{SEC.name:{"major_mm2":AY*1e6,"minor_mm2":AZ*1e6,"source":"Synthetic reviewed benchmark areas, not design catalogue claims"}}}
    return model,opt

def industrial_cases():
    # 3x2 grid, 2 structural tiers. Actual load register applies review-only
    # static wind/seismic actions, not generated code coefficients.
    xyz={f"{i}-{j}-{k}":(i*4.,k*3.,j*3.) for i in range(3) for j in range(2) for k in range(3)}
    ed=[]
    for i in range(3):
      for j in range(2):
        for k in range(2):ed.append((f"{i}-{j}-{k}",f"{i}-{j}-{k+1}","column",0.,False))
    for k in (1,2):
      for j in range(2):
        for i in range(2):ed.append((f"{i}-{j}-{k}",f"{i+1}-{j}-{k}","beam",0.,False))
      for i in range(3):ed.append((f"{i}-0-{k}",f"{i}-1-{k}","beam",90.,False))
    bases=[n for n in xyz if n.endswith("-0")];loads=[(n,{"D":{"FY":-35.},"W":{"FX":4.,"FZ":2.},"E":{"FX":3.,"FZ":-2.}}) for n in xyz if not n.endswith("-0")]
    rack=make("SYNTHETIC-2TIER-PIPE-RACK",xyz,ed,bases,loads)

    # braced frame with explicit MZ release at one aligned beam end; brace
    # geometry actually connected and all three dimensional reactions retained.
    xyz={"A":(0.,0.,0.),"B":(4.,0.,0.),"C":(0.,3.,0.),"D":(4.,3.,0.),"E":(0.,0.,3.),"F":(4.,0.,3.),"G":(0.,3.,3.),"H":(4.,3.,3.)}
    ed=[("A","C","column",0,False),("B","D","column",0,False),("E","G","column",0,False),("F","H","column",0,False),
        ("C","D","beam",0,True),("G","H","beam",0,False),("C","G","beam",0,False),("D","H","beam",0,False),
        ("A","D","brace",0,False),("E","H","brace",0,False),("A","G","brace",0,False)]
    loads=[(n,{"D":{"FY":-20.},"W":{"FZ":8.},"E":{"FX":3.,"MY":.2}}) for n in ["C","D","G","H"]]
    brace=make("SYNTHETIC-SPATIAL-BRACED-RACK",xyz,ed,["A","B","E","F"],loads)

    xyz={"A":(0.,0.,0.),"B":(3.,0.,0.),"C":(0.,0.,2.5),"D":(3.,0.,2.5),"E":(0.,2.,0.),"F":(3.,2.,0.),"G":(0.,2.,2.5),"H":(3.,2.,2.5),"J":(1.5,2.,1.25)}
    ed=[("A","E","column",0,False),("B","F","column",0,False),("C","G","column",0,False),("D","H","column",0,False),("E","F","beam",0,False),("G","H","beam",0,False),("E","G","beam",90,False),("F","H","beam",90,False),("E","J","beam",20,False),("J","H","beam",-10,False),("F","J","beam",15,False),("J","G","beam",-20,False)]
    loads=[("J",{"D":{"FY":-60.,"MX":2.,"MZ":-1.},"W":{"FX":8.,"FZ":10.},"E":{"FX":4.,"FZ":-5.,"MY":1.}})]
    equip=make("SYNTHETIC-EQUIPMENT-PLATFORM",xyz,ed,["A","B","C","D"],loads)
    return [rack,brace,equip]

def opensees_linear(model,options,*,modal=False):
    import openseespy.opensees as ops
    ops.wipe();ops.model("basic","-ndm",3,"-ndf",6)
    ids={p["id"]:i+1 for i,p in enumerate(model["joint_ports"])};pts={p["id"]:np.array(p["xyz_m"]) for p in model["joint_ports"]}
    for name,node in ids.items():ops.node(node,*pts[name])
    for s in model["supports"]:ops.fix(ids[s["port_id"]],*[int(v) for v in s["restraint_6dof"]])
    nextnode=len(ids)+1;nextel=1;maps={};points={}
    for trans,m in enumerate(model["members"],1):
        a,b=pts[m["ni_port"]],pts[m["nj_port"]];i,j=ids[m["ni_port"]],ids[m["nj_port"]]
        axes=axes_independent(a,b,m["rotation_deg"])
        if any(m["releases_j"]):
            assert np.allclose(axes,np.eye(3)) and m["releases_j"]==[False,False,False,False,False,True] or np.allclose(axes,np.eye(3)) and tuple(m["releases_j"])==(False,False,False,False,False,True)
            ops.node(nextnode,*b);ops.equalDOF(j,nextnode,1,2,3,4,5);j=nextnode;nextnode+=1
        lds=[] if modal else [l for l in model["interface_loads"] if l["target_type"]=="member" and l["target_id"]==m["id"]]
        stations=sorted({0.,1.,*[l["station_ratio"] for l in lds]});node_by={0.:i,1.:j}
        for t in stations[1:-1]:
            ops.node(nextnode,*((1-t)*a+t*b));node_by[t]=nextnode;nextnode+=1
        for l in lds:points[l["id"]]=node_by[l["station_ratio"]]
        ops.geomTransf("Linear",trans,*axes[2]);tags=[]
        for a1,b1 in zip(stations,stations[1:]):
            ops.element("ElasticTimoshenkoBeam",nextel,node_by[a1],node_by[b1],E,G,SEC.A,SEC.J,SEC.Iyy,SEC.Ixx,AY,AZ,trans);tags.append(nextel);nextel+=1
        maps[m["id"]]=tags
    ops.constraints("Transformation");ops.numberer("RCM");ops.system("BandGeneral")
    if modal:
        mass=options["modal"]["additional_masses"]
        for n,v in mass.items():ops.mass(ids[n],v/1000,v/1000,v/1000,0,0,0)
        vals=ops.eigen("-fullGenLapack",min(6,3*len(mass)))
        result=[math.sqrt(v)/(2*math.pi) for v in vals if 0<v<1e20];ops.wipe();return result
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1)
    factors=model["load_combinations"]["ULS"]["C"]
    for ld in model["interface_loads"]:
        i=ids[ld["target_id"]] if ld["target_type"]=="port" else points[ld["id"]]
        f=[sum(factors.get(c,0)*v.get(k,0) for c,v in ld["actions_by_case"].items()) for k in ("FX","FY","FZ","MX","MY","MZ")]
        ops.load(i,*f)
    ops.algorithm("Linear");ops.integrator("LoadControl",1.);ops.analysis("Static")
    assert ops.analyze(1)==0
    ops.reactions()
    out={"nodes":{n:ops.nodeDisp(i) for n,i in ids.items()},"reactions":{s["id"]:ops.nodeReaction(ids[s["port_id"]]) for s in model["supports"]},
         "member_actions":{n:[*ops.eleResponse(t[0],"localForce")[:6],*ops.eleResponse(t[-1],"localForce")[6:]] for n,t in maps.items()},"version":ops.version()}
    ops.wipe();return out

def run(out):
    from core.workbench_shear_3d import solve_spatial_shear
    from core.workbench_corot_3d import solve_corotational_3d
    from core.workbench_modal_3d import solve_modal_3d
    out.mkdir(parents=True,exist_ok=True);receipts=[]
    for model,opt in industrial_cases():
        name=model["project_id"];folder=out/name;folder.mkdir(exist_ok=True)
        ref=opensees_linear(model,opt);candidate=solve_spatial_shear(model,opt)
        rr={"name":name,"nodes":len(model["joint_ports"]),"members":len(model["members"]),"OpenSees":ref["version"],"equilibrium":candidate["equilibrium"]}
        for k,field in [("nodes","node_displacements_m_rad"),("reactions","support_reactions_kn_knm"),("member_actions","member_actions")]:
            val=candidate[field]
            if k=="member_actions":val={n:v["local_end_actions"] for n,v in val.items()}
            err=max(abs(x-y) for n,v in ref[k].items() for x,y in zip(v,val[n]));assert err<1e-6,(k,err);rr[k+"_max_abs_error"]=err
        for n,d in [("model.json",model),("options.json",opt),("opensees.json",ref),("linear.json",candidate)]:(folder/n).write_text(json.dumps(d,indent=2))
        # Corotational released members not qualified. Run two rigid frame
        # models with explicit combined D/W/E and base balance witness.
        if not any(any(m["releases_j"]) for m in model["members"]):
            cor=solve_corotational_3d(model,{**opt,"method":"corotational_3d","subdivisions":1})
            rr["corotational_equilibrium"]=cor["equilibrium"];rr["corotational_mesh"]=cor["convergence"]["mesh_nodes"]
            (folder/"corotational.json").write_text(json.dumps(cor,indent=2))
        else:rr["corotational_scope"]="HOLD_RELEASED_MEMBER"
        if name.endswith("PLATFORM"):
            # Match independent lumped mass eigenproblem with only reviewed
            # extra point masses, no steel mass and no subdivision.
            o={**opt,"method":"modal_spectrum_3d","modal":{"include_steel_mass":False,"additional_masses":{"E":300.,"F":300.,"G":300.,"H":300.,"J":1500.},"source":"Synthetic reviewed equipment masses","mode_count":6,"damping_ratio":.05,"modal_combination":"CQC","directional_combination":"SRSS","spectra":{"X":[[0,2],[100,2]],"Z":[[0,2],[100,2]]}}}
            refm=opensees_linear(model,o,modal=True);rm=solve_modal_3d(model,o)
            freq=[x["frequency_hz"] for x in rm["modes"]];assert len(refm)==len(freq)
            err=max(abs(x-y)/x for x,y in zip(freq,refm));assert err<1e-6,(freq,refm)
            rr["modal_frequency_max_relative_error"]=err;rr["participation"]=rm["participation"];rr["spectrum_status"]=rm["spectrum_qualification"]
            (folder/"modal.json").write_text(json.dumps(rm,indent=2));(folder/"modal-opensees.json").write_text(json.dumps(refm,indent=2))
        (folder/"receipt.json").write_text(json.dumps(rr,indent=2));receipts.append(rr);print(json.dumps(rr),flush=True)
    (out/"receipt.json").write_text(json.dumps(receipts,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();run(a.out)
