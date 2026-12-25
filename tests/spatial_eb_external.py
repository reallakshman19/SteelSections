"""Independent spatial EB / OpenSees 3.7.1 elasticBeamColumn comparison.

References (public primary documentation):
https://opensees.github.io/OpenSeesDocumentation/user/manual/model/geomTransf/Corotational.html
https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/elasticBeamColumn.html
https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/zeroLength.html

Predeclared comparison: 1% maximum translation, 2% rotation with absolute
0.001 rad cap, 0.5% signed support force/couple block, 1% signed current global member end force/couple blocks; maximum normalized by
the largest reference norm in each group (not individual near-zero terms).
Mesh refinement changes <1% of final translation. Six-component current
position equilibrium must independently pass. Do not calibrate properties,
loads, tolerances, or orientation to the candidate. Public synthetic data.
"""
import argparse,copy,json,math,time
from pathlib import Path
import numpy as np
from core.bs_sections import BS_SECTIONS
from core.workbench_corot_3d import solve_corotational_3d
from b5_public_benchmark import public_b5_model
from shear_3d_external_reference import axes_independent
from roadmap_industrial_reference import industrial_cases
from test_workbench_shear_3d import setup,SEC,E,G

def plain(m):return json.loads(json.dumps(m))

def option(n,combo):
    return {"method":"corotational_eb_3d","combination":combo,"subdivisions":n,"shear_areas":{},"use_aisc_gross_web":False}

def cases():
    # Bentley B5 public independently constructed synthetic area hypothesis.
    yield "B5-COLUMN",public_b5_model(),8,16,"B5-01"
    # Slender oblique cantilever: both principal directions, axial compression
    # and St Venant twist, all expressed in global axes independently.
    L=10.;axis=np.array([.6,.8,0.]);tip=axis*L;beta=23.
    pcr=math.pi**2*E*min(SEC.Ixx,SEC.Iyy)/(4*L**2)
    fx=-.25*pcr;fy=.018*E*SEC.Ixx/L**2;fz=.015*E*SEC.Iyy/L**2
    mx=.015*G*SEC.J/L;my=.0015*E*SEC.Iyy/L;mz=.001*E*SEC.Ixx/L
    m=plain(setup(tuple(map(float,tip)),rotation=beta,load=(0,0,0,0,0,0)))
    A=axes_independent(np.zeros(3),tip,beta)
    F=np.r_[A.T@np.array([fx,fy,fz]),A.T@np.array([mx,my,mz])]
    m["interface_loads"][0]["actions_by_case"]={"D":dict(zip(("FX","FY","FZ","MX","MY","MZ"),map(float,F)))}
    m["project_id"]="OBLIQUE-BIAXIAL-TORSION"
    yield m["project_id"],m,4,8,"C"
    rack,_,equipment=industrial_cases()
    for m,_ in (rack,equipment):
        m=plain(m);m["metadata"]["include_self_weight"]=True
        # Explicit dead gravity, signed reviewed project W/E and concurrent
        # fixed target-wrench at a non-grid interior station.
        if m["project_id"].endswith("PLATFORM"):
            site=m["joint_ports"][-1]
            m["supports"].append({"id":"SPRING-J","port_id":site["id"],"xyz_m":site["xyz_m"],"restraint_6dof":[False]*6,
                "spring_stiffness_6dof":{"DX":450.,"DZ":620.},"spring_directions":{},"baseplate":{},
                "orientation":"floor_post","foundation_id":None,"sleeper_id":None})
        yield m["project_id"],m,2,4,"C"

def properties(m,member):
    custom=next((x for x in m.get("custom_sections",[]) if x["name"]==member["section"]),None)
    if custom:
        area,j,iy,iz,mass=(custom[k] for k in ("A","J","Iyy","Ixx","mass_kg_m"))
    else:
        sec=BS_SECTIONS[member["section"]]
        area,j,iy,iz,mass=sec.A,sec.J,sec.Iyy,sec.Ixx,sec.mass_kg_m
    if member.get("rotated_90"):iy,iz=iz,iy
    return area,j,iy,iz,mass

def oracle(model,n,combo):
    import openseespy.opensees as ops
    ops.wipe();ops.model("basic","-ndm",3,"-ndf",6)
    ids={p["id"]:i+1 for i,p in enumerate(model["joint_ports"])}
    pts={p["id"]:np.array(p["xyz_m"],float) for p in model["joint_ports"]}
    for k,i in ids.items():ops.node(i,*pts[k])
    nn=len(ids)+1;ne=1;mat=1;supports={};loads={};coordinates={i:pts[k] for k,i in ids.items()}
    factor=next(f[combo] for f in model["load_combinations"].values() if combo in f)
    for s in model["supports"]:
        i=ids[s["port_id"]];ops.fix(i,*map(int,s["restraint_6dof"]));ground=None
        spring=s.get("spring_stiffness_6dof") or {}
        if spring:
            ground=nn;nn+=1;ops.node(ground,*pts[s["port_id"]]);ops.fix(ground,1,1,1,1,1,1)
            tags=[];directions=[]
            for k,v in spring.items():
                assert k in ("DX","DY","DZ")
                ops.uniaxialMaterial("Elastic",mat,v);tags.append(mat);mat+=1;directions.append(("DX","DY","DZ").index(k)+1)
            ops.element("zeroLength",ne,ground,i,"-mat",*tags,"-dir",*directions);ne+=1
        supports[s["id"]]=(i,ground)
    def add(i,v):loads[i]=loads.get(i,np.zeros(6))+np.asarray(v,float)
    active={c for ld in model["interface_loads"] for c in ld["actions_by_case"]}
    gravity_factor=(factor.get("D",0.)+(factor.get("H",0.) if "H" in active else 0.)) if model["metadata"].get("include_self_weight",True) else 0.
    e=model["analysis"]["elastic_modulus_mpa"]*1000;g=e/(2*(1+model["analysis"]["poisson_ratio"]))
    maps={};positions={}
    for tr,m in enumerate(model["members"],1):
        assert not any(m["releases_i"]) and not any(m["releases_j"]) and not m.get("pinned")
        a,b=pts[m["ni_port"]],pts[m["nj_port"]];ia,ib=ids[m["ni_port"]],ids[m["nj_port"]];L=np.linalg.norm(b-a)
        lds=[l for l in model["interface_loads"] if l["target_type"]=="member" and l["target_id"]==m["id"]]
        stations=sorted({*(i/n for i in range(n+1)),*(float(l["station_ratio"]) for l in lds)})
        station_nodes={0.:ia,1.:ib}
        for t in stations[1:-1]:
            station_nodes[t]=nn;pos=(1-t)*a+t*b;ops.node(nn,*pos);coordinates[nn]=pos;nn+=1
        for l in lds:positions[l["id"]]=station_nodes[float(l["station_ratio"])]
        axes=axes_independent(a,b,m["rotation_deg"])
        ops.geomTransf("Corotational",tr,*axes[2])
        area,j,iy,iz,mass=properties(model,m);tags=[]
        for t,v in zip(stations,stations[1:]):
            i,jnode=station_nodes[t],station_nodes[v];ops.element("elasticBeamColumn",ne,i,jnode,area,e,g,j,iy,iz,tr)
            tags.append(ne);ne+=1
            # Explicit reference-length gravity lumped to the same physical
            # mesh nodes; this is not candidate stiffness/action assembly.
            q=mass*model["analysis"]["gravity_m_s2"]*gravity_factor/1000
            force=[0.,-q*L*(v-t)/2,0.,0.,0.,0.];add(i,force);add(jnode,force)
        maps[m["id"]]=tags
    for l in model["interface_loads"]:
        if l["action_reference"]=="interface" and any(l["eccentricity_xyz_m"]):raise ValueError("Rotating loaded arm independently checked by analytical torque test, not this oracle")
        i=ids[l["target_id"]] if l["target_type"]=="port" else positions[l["id"]]
        f=[sum(factor.get(c,0)*v.get(k,0) for c,v in l["actions_by_case"].items()) for k in ("FX","FY","FZ","MX","MY","MZ")]
        add(i,f)
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1)
    for i,v in loads.items():ops.load(i,*v)
    ops.constraints("Transformation");ops.numberer("RCM");ops.system("BandGeneral")
    ops.test("NormUnbalance",1e-7,60);ops.algorithm("Newton");ops.integrator("LoadControl",1/40);ops.analysis("Static")
    status=ops.analyze(40)
    if status!=0:raise RuntimeError(f"OpenSees nonlinear analysis failed code {status}")
    ops.reactions()
    reac={}
    for k,(i,ground) in supports.items():
        r=np.array(ops.nodeReaction(i))
        if ground is not None:r+=np.array(ops.nodeReaction(ground))
        reac[k]=r.tolist()
    res={"version":ops.version(),"nodes":{k:ops.nodeDisp(i) for k,i in ids.items()},"reactions":reac,
         "member_local_end_actions":{k:[*ops.eleResponse(v[0],"localForce")[:6],*ops.eleResponse(v[-1],"localForce")[6:]] for k,v in maps.items()},
         "member_global_end_actions":{k:[*ops.eleForce(v[0])[:6],*ops.eleForce(v[-1])[6:]] for k,v in maps.items()}}
    origin=coordinates[1];terms=[]
    for i,f in loads.items():
        pos=coordinates[i]+np.array(ops.nodeDisp(i)[:3]);terms.append(np.r_[f[:3],f[3:]+np.cross(pos-origin,f[:3])])
    for k,(i,_) in supports.items():
        f=np.array(reac[k]);pos=coordinates[i]+np.array(ops.nodeDisp(i)[:3]);terms.append(np.r_[f[:3],f[3:]+np.cross(pos-origin,f[:3])])
    res["independent_deformed_statics"]=(np.asarray(terms).sum(axis=0)).tolist()
    ops.wipe();return res

def discrepancy(a,b,sl):
    err=max(np.linalg.norm(np.array(a[k][sl])-np.array(v[sl])) for k,v in b.items())
    scale=max(np.linalg.norm(v[sl]) for v in b.values())
    return float(err),float(err/max(1e-12,scale))

def run(out,candidate_only=False):
    out.mkdir(parents=True,exist_ok=True);receipt=[]
    for name,m,coarse,fine,combo in cases():
        folder=out/name;folder.mkdir(exist_ok=True)
        opt=option(fine,combo);beg=time.perf_counter()
        # Preserve input and each raw output even if acceptance fails.
        for k,v in [("model",m),("options",opt)]:(folder/(k+".json")).write_text(json.dumps(v,indent=2))
        a=solve_corotational_3d(m,option(coarse,combo));b=solve_corotational_3d(m,opt)
        for k,v in [("coarse",a),("candidate",b)]:(folder/(k+".json")).write_text(json.dumps(v,indent=2))
        meshabs,mesh=discrepancy(a["node_displacements_m_rad"],b["node_displacements_m_rad"],slice(0,3))
        row={"case":name,"nodes":len(m["joint_ports"]),"members":len(m["members"]),"coarse_mesh":coarse,"fine_mesh":fine,
            "mesh_relative_translation_change":mesh,"mesh_absolute_translation_change_m":meshabs,"candidate_seconds":time.perf_counter()-beg,
            "candidate_equilibrium":b["equilibrium"],"stability":b["convergence"]["linearized_buckling_screen"],"mesh_elements":b["convergence"]["mesh_elements"]}
        assert mesh<.01,(name,mesh)
        assert a["equilibrium"]["status"]==b["equilibrium"]["status"]=="PASS"
        if not candidate_only:
            ref=oracle(m,fine,combo);(folder/"opensees.json").write_text(json.dumps(ref,indent=2))
            tr=discrepancy(b["node_displacements_m_rad"],ref["nodes"],slice(0,3))
            rot=discrepancy(b["node_displacements_m_rad"],ref["nodes"],slice(3,6))
            force=discrepancy(b["support_reactions_kn_knm"],ref["reactions"],slice(0,3))
            moment=discrepancy(b["support_reactions_kn_knm"],ref["reactions"],slice(3,6))
            ca={n:v["global_end_actions_current"] for n,v in b["member_actions"].items()};ra=ref["member_global_end_actions"]
            # Expand each physical member into two separately signed ends;
            # no magnitude/envelope substitution or local-axis ambiguity.
            ends=lambda v:{(n,i):x[6*i:6*i+6] for n,x in v.items() for i in (0,1)}
            ef=discrepancy(ends(ca),ends(ra),slice(0,3));em=discrepancy(ends(ca),ends(ra),slice(3,6))
            row.update(member_global_end_force_max_abs_relative=ef,member_global_end_couple_max_abs_relative=em,opensees_version=ref["version"],translation_max_abs_relative=tr,rotation_max_abs_relative=rot,
                       reaction_force_max_abs_relative=force,reaction_couple_max_abs_relative=moment,
                       external_independent_physical_residual=ref["independent_deformed_statics"])
            (folder/"receipt.json").write_text(json.dumps(row,indent=2))
            assert tr[1]<.01,(name,"translation",tr)
            assert rot[1]<.02 and rot[0]<.001,(name,"rotation",rot)
            assert force[1]<.005 and moment[1]<.005,(name,"reaction",force,moment)
            assert ef[1]<.01 and em[1]<.01,(name,"member global end",ef,em)
        (folder/"receipt.json").write_text(json.dumps(row,indent=2));receipt.append(row);print(json.dumps(row),flush=True)
    (out/"receipt.json").write_text(json.dumps({"candidate_only":candidate_only,"cases":receipt,"licensed_staad_run":False,"engineering_design_qualification":False},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--candidate-only",action="store_true");args=p.parse_args();run(args.out,args.candidate_only)
