"""Independent OpenSees nonlinear comparisons, explicitly bounded.

Primary APIs: equalDOF, Corotational transformation, elasticBeamColumn,
zeroLength + Elastic uniaxialMaterial. A coincident duplicate joint with
shared translations and two retained global rotations is EXACT only for
the aligned planar one-axis movement. The spatial rack case is a
small-motion consistency check (not finite objective hinge equivalence).
Compare signed global end wrenches, original node motion, spring reaction,
and candidate current-axis released moment. No calibration.
"""
import argparse,json,math,time,copy
from pathlib import Path
import numpy as np
from core.workbench_corot_joints_3d import solve_corotational_joints_3d,METHOD
from test_corotational_joints_3d import opt,plain,propped_beam,torque_spring,SEC,E,G,support_at
from shear_3d_external_reference import axes_independent
from spatial_eb_external import properties,discrepancy
from roadmap_industrial_reference import industrial_cases

def cases():
    # Real finite deflection in the exact plane; the end hinge spin is
    # unobservable at the unloaded joint and fixed as a chart convention.
    p=.25*E*SEC.Ixx/4**2
    yield "PROPPED-PLANAR-HINGE",propped_beam(p),4,8,"aligned planar exact hinge"
    p=.18*E*SEC.Ixx/4**2
    yield "DOUBLE-HINGE-PLANAR",propped_beam(p,two_hinges=True),4,8,"aligned planar exact hinge"
    m,_=torque_spring(.20,2.,45.)
    yield "FINITE-TORSION-ROTATIONAL-SPRING",m,2,4,"single-axis finite rotation spring exact"
    # Separate directly loaded spring at the same hinged joint. An actual
    # finite member angle and a distinct joint angle coexist.
    m=propped_beam(4.,tip_spring={"RZ":20.})
    ld=copy.deepcopy(m["interface_loads"][0]);ld.update(id="JOINT-MZ",target_type="port",target_id="B",station_ratio=None,xyz_m=[4,0,0],actions_by_case={"D":{"MZ":2.}})
    m["interface_loads"].append(ld)
    yield "PLANAR-HINGE-AND-SPRING",m,4,8,"aligned planar exact hinge plus exact single-axis spring"
    # Existing source-defined synthetic 11-member braced rack, one
    # explicit MZ beam-end release + bilateral base rotation stiffness.
    # Scale reviewed physical loads to a prescribed small-motion regime
    # before reference solve; no calibration. No claim of a full finite
    # joint equivalence from this linear MPC oracle.
    _,brace,_=industrial_cases();m=plain(brace[0])
    for p in m["interface_loads"]:
        for v in p["actions_by_case"].values():
            for k in v:v[k]*=.2
    s=m["supports"][0];s["restraint_6dof"][5]=False;s["spring_stiffness_6dof"]={"RZ":500.};s["spring_directions"]={}
    m["project_id"]="SPATIAL-RACK-RELEASED-SPRING"
    yield m["project_id"],m,2,4,"small-motion spatial aligned global MPC; not exact finite hinge/spring law"

def oracle(model,n,combo="C",*,pin_scope=False,axial_legacy=False):
    import openseespy.opensees as ops
    ops.wipe();ops.model("basic","-ndm",3,"-ndf",6)
    ids={p["id"]:i+1 for i,p in enumerate(model["joint_ports"])}
    pts={p["id"]:np.array(p["xyz_m"],float) for p in model["joint_ports"]}
    for k,i in ids.items():ops.node(i,*pts[k])
    nn=len(ids)+1;ne=1;mat=1;supports={};loads={};coordinates={i:pts[k] for k,i in ids.items()}
    factor=next(f[combo] for f in model["load_combinations"].values() if combo in f)
    # These specific public reference cases have only MZ releases with
    # the unreleased member axis aligned with reference global Z.
    # Determine a free unloaded common spin from declared inputs.
    def release(m,side):
        if pin_scope and m.get("pinned"):
            return [False]*3+[True]*3 if side=="i" else [False]*4+[True]*2
        return list(m["releases_"+side])
    inc={k:[] for k in ids}
    for m in model["members"]:
        for node,side in ((m["ni_port"],"i"),(m["nj_port"],"j")):
            rel=release(m,side)
            inc[node].append(rel)
    gauge={k for k,rel in inc.items() if rel and all(x==[False,False,False,False,False,True] for x in rel)}
    for s in model["supports"]:
        i=ids[s["port_id"]];fix=list(s["restraint_6dof"]);ground=None
        spring=s.get("spring_stiffness_6dof") or {}
        if s["port_id"] in gauge and not spring.get("RZ") and not any(l["target_type"]=="port" and l["target_id"]==s["port_id"] and any(v.get("MZ",0) for v in l["actions_by_case"].values()) for l in model["interface_loads"]):
            fix[5]=True # unloaded arbitrary gauge, not a physical reaction
        if pin_scope and inc[s["port_id"]] and all(x==[False]*3+[True]*3 for x in inc[s["port_id"]]) and not spring:
            # Spherical-end joint has no rotational connection. The test
            # case explicitly has no joint rotation load or offset.
            assert not any(l["target_type"]=="port" and l["target_id"]==s["port_id"] and any(any(v.get(k,0) for k in ("MX","MY","MZ")) for v in l["actions_by_case"].values()) for l in model["interface_loads"])
            fix[3:]=[True]*3
        ops.fix(i,*map(int,fix))
        if spring:
            ground=nn;nn+=1;ops.node(ground,*pts[s["port_id"]]);ops.fix(ground,1,1,1,1,1,1)
            tags=[];directions=[]
            for k,v in spring.items():
                ops.uniaxialMaterial("Elastic",mat,v);tags.append(mat);mat+=1;directions.append(("DX","DY","DZ","RX","RY","RZ").index(k)+1)
            ops.element("zeroLength",ne,ground,i,"-mat",*tags,"-dir",*directions);ne+=1
        supports[s["id"]]=(i,ground)
    def add(i,v):loads[i]=loads.get(i,np.zeros(6))+np.asarray(v,float)
    active={c for ld in model["interface_loads"] for c in ld["actions_by_case"]}
    gravity_factor=(factor.get("D",0.)+(factor.get("H",0.) if "H" in active else 0.)) if model["metadata"].get("include_self_weight",True) else 0.
    E0=model["analysis"]["elastic_modulus_mpa"]*1000;G0=E0/(2*(1+model["analysis"]["poisson_ratio"]))
    maps={};positions={};released={};stations_map={};beam_ends={};truss_maps={}
    for tr,m in enumerate(model["members"],1):
        a,b=pts[m["ni_port"]],pts[m["nj_port"]];ia,ib=ids[m["ni_port"]],ids[m["nj_port"]];L=np.linalg.norm(b-a)
        axes=axes_independent(a,b,m["rotation_deg"])
        if axial_legacy and m.get("pinned"):
            # Separate independent axial-only idealization only when no
            # member loads or self-weight. Original candidate still uses
            # the released elastic beam; compare centerline actions only.
            assert gravity_factor==0 and not any(l["target_type"]=="member" and l["target_id"]==m["id"] for l in model["interface_loads"])
            area,*_=properties(model,m)
            ops.uniaxialMaterial("Elastic",mat,E0)
            ops.element("corotTruss",ne,ia,ib,area,mat)
            mat+=1;beam_ends[ne]=(ia,ib);maps[m["id"]]=[ne];ne+=1
            truss_maps[m["id"]]=(ia,ib)
            continue
        for end,i,pos,rel in (("i",ia,a,release(m,"i")),("j",ib,b,release(m,"j"))):
            if not any(rel):continue
            if pin_scope and rel==[False]*3+[True]*3:
                tied=[1,2,3]
            elif pin_scope and rel==[False]*4+[True]*2:
                k=int(np.argmax(abs(axes[0])))
                assert np.allclose(abs(axes[0]),np.eye(3)[k])
                tied=[1,2,3,4+k]
            else:
                assert rel==[False,False,False,False,False,True] and np.allclose(abs(axes[2]),[0,0,1])
                tied=[1,2,3,4,5]
            ops.node(nn,*pos);coordinates[nn]=pos;ops.equalDOF(i,nn,*tied)
            released[m["id"]+":"+end]=(i,nn)
            if end=="i":ia=nn
            else:ib=nn
            nn+=1
        lds=[l for l in model["interface_loads"] if l["target_type"]=="member" and l["target_id"]==m["id"]]
        stations=sorted({*(i/n for i in range(n+1)),*(float(l["station_ratio"]) for l in lds)})
        by={0.:ia,1.:ib}
        for t in stations[1:-1]:
            by[t]=nn;pos=(1-t)*a+t*b;ops.node(nn,*pos);coordinates[nn]=pos;nn+=1
        stations_map[m["id"]]=by
        for l in lds:positions[l["id"]]=by[float(l["station_ratio"])]
        ops.geomTransf("Corotational",tr,*axes[2]);area,j,iy,iz,mass=properties(model,m);tags=[]
        for t,v in zip(stations,stations[1:]):
            i,jnode=by[t],by[v];ops.element("elasticBeamColumn",ne,i,jnode,area,E0,G0,j,iy,iz,tr)
            beam_ends[ne]=(i,jnode);tags.append(ne);ne+=1
            q=mass*model["analysis"]["gravity_m_s2"]*gravity_factor/1000
            f=[0.,-q*L*(v-t)/2,0.,0.,0.,0.];add(i,f);add(jnode,f)
        maps[m["id"]]=tags
    for l in model["interface_loads"]:
        assert l["action_reference"]=="target" or not any(l["eccentricity_xyz_m"])
        i=ids[l["target_id"]] if l["target_type"]=="port" else positions[l["id"]]
        f=[sum(factor.get(c,0)*v.get(k,0) for c,v in l["actions_by_case"].items()) for k in ("FX","FY","FZ","MX","MY","MZ")]
        add(i,f)
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1)
    for i,v in loads.items():ops.load(i,*v)
    ops.constraints("Transformation");ops.numberer("RCM");ops.system("BandGeneral")
    ops.test("NormUnbalance",1e-7,60);ops.algorithm("Newton");ops.integrator("LoadControl",1/40);ops.analysis("Static")
    rc=ops.analyze(40)
    if rc!=0:raise RuntimeError(f"OpenSees reference solve failed {rc}")
    ops.reactions();reac={};reaction_api={};internal_forces={}
    # Independent free-body sum of *external solver* element resisting
    # wrenches at the coincident support cluster, excluding zeroLength
    # ground-spring elements, minus independently applied member/joint
    # actions. This avoids relying on how the MPC handler partitions
    # constraint residuals between retained and constrained nodes.
    for tag,(i,j) in beam_ends.items():
        f=np.asarray(ops.eleForce(tag),float)
        for node,value in ((i,f[:6]),(j,f[6:])):internal_forces[node]=internal_forces.get(node,np.zeros(6))+value
    for k,(i,ground) in supports.items():
        cluster=[i,*[slave for master,slave in released.values() if master==i]]
        r=sum((internal_forces.get(j,np.zeros(6))-loads.get(j,np.zeros(6)) for j in cluster),np.zeros(6))
        reac[k]=r.tolist()
        raw=sum((np.array(ops.nodeReaction(j)) for j in cluster),np.zeros(6))
        if ground is not None:raw+=np.array(ops.nodeReaction(ground))
        reaction_api[k]=raw.tolist()
    res={"version":ops.version(),"nodes":{k:ops.nodeDisp(i) for k,i in ids.items()},"reactions":reac,
        "released_rotations":{k:(np.array(ops.nodeDisp(j)[3:])-ops.nodeDisp(i)[3:]).tolist() for k,(i,j) in released.items()},
        "mesh_member_stations":{mid:[{"station_ratio":float(t),"translation_m":ops.nodeDisp(i)[:3],"member_rotation_vector_rad":ops.nodeDisp(i)[3:]} for t,i in sorted(by.items())] for mid,by in stations_map.items()},
        "member_global_end_actions":{k:[*ops.eleForce(v[0])[:6],*ops.eleForce(v[-1])[6:]] for k,v in maps.items()},"raw_opensees_reaction_api_cluster_sum":reaction_api,"reaction_basis":"external solver global element-end resisting wrench sum minus applied load at coincident joint cluster; raw OpenSees API retained separately"}
    for mid,(ia,ib) in truss_maps.items():
        # An independent truss has no section rotations. Retain only
        # physical centerline motion for interpolation/station checks.
        ua,ub=np.asarray(ops.nodeDisp(ia)[:3]),np.asarray(ops.nodeDisp(ib)[:3])
        res["mesh_member_stations"][mid]=[{"station_ratio":k/n,"translation_m":((1-k/n)*ua+(k/n)*ub).tolist(),"member_rotation_vector_rad":None} for k in range(n+1)]
    res["axial_only_reference_members"]=list(truss_maps)
    origin=coordinates[1];terms=[]
    for i,f in loads.items():
        pos=coordinates[i]+np.array(ops.nodeDisp(i)[:3]);terms.append(np.r_[f[:3],f[3:]+np.cross(pos-origin,f[:3])])
    for k,(i,_) in supports.items():
        f=np.array(reac[k]);pos=coordinates[i]+np.array(ops.nodeDisp(i)[:3]);terms.append(np.r_[f[:3],f[3:]+np.cross(pos-origin,f[:3])])
    terms=np.asarray(terms)
    res["external_independent_deformed_statics"]=terms.sum(axis=0).tolist()
    res["external_independent_deformed_statics_tolerance"]=np.maximum(1e-7,1e-8*abs(terms).sum(axis=0)).tolist()
    ops.wipe();return res

def station_values(rows):
    return {(mid,round(v["station_ratio"],14)):v["translation_m"]+v["member_rotation_vector_rad"] for mid,stations in rows.items() for v in stations}

def station_discrepancy(a,b):
    a=station_values(a);b=station_values(b)
    assert set(a)<=set(b),"coarse/reference station missing in compared mesh"
    b={k:b[k] for k in a}
    return discrepancy(a,b,slice(0,3)),discrepancy(a,b,slice(3,6))

def run(out,candidate_only=False):
    out.mkdir(parents=True,exist_ok=True);rows=[]
    for name,m,coarse,fine,scope in cases():
        folder=out/name;folder.mkdir(exist_ok=True)
        for k,v in [("model",m),("options",opt(fine))]:(folder/(k+".json")).write_text(json.dumps(v,indent=2))
        begin=time.perf_counter();a=solve_corotational_joints_3d(m,opt(coarse));b=solve_corotational_joints_3d(m,opt(fine))
        for k,v in [("coarse",a),("candidate",b)]:(folder/(k+".json")).write_text(json.dumps(v,indent=2))
        # Mesh criterion: physical original translation, actual hinge and
        # joint rotation. Torque-only cases have no translational response.
        (da,dt),(ra,rt)=station_discrepancy(a["convergence"]["mesh_member_stations"],b["convergence"]["mesh_member_stations"])
        if max(np.linalg.norm(x[:3]) for x in station_values(b["convergence"]["mesh_member_stations"]).values())<1e-8:assert da<1e-8
        else:assert dt<.01,(name,"mesh translation",dt)
        if max(np.linalg.norm(x[3:]) for x in station_values(b["convergence"]["mesh_member_stations"]).values())<1e-8:assert ra<1e-8
        else:assert rt<.02 and ra<.001,(name,"mesh rotation",rt,ra)
        hi=b["convergence"]["hinge_witness"];assert all(h["status"]=="PASS" for h in hi)
        assert b["equilibrium"]["status"]==a["equilibrium"]["status"]=="PASS"
        row={"case":name,"scope":scope,"mesh_elements":b["convergence"]["mesh_elements"],"hinges":len(hi),"springs":len(b["convergence"]["support_spring_witness"]),
            "mesh_relative_translation":dt,"mesh_abs_translation_m":da,"mesh_relative_rotation":rt,"max_released_axis_moment_knm":max((abs(h["released_axis_moment_knm"]) for h in hi),default=0.),
            "physical_equilibrium":b["equilibrium"],"stability":b["convergence"]["linearized_buckling_screen"],"native_seconds":time.perf_counter()-begin}
        if not candidate_only:
            ref=oracle(m,fine);(folder/"opensees.json").write_text(json.dumps(ref,indent=2))
            tr=discrepancy(b["node_displacements_m_rad"],ref["nodes"],slice(0,3))
            rot=discrepancy(b["node_displacements_m_rad"],ref["nodes"],slice(3,6))
            st,strot=station_discrepancy(b["convergence"]["mesh_member_stations"],ref["mesh_member_stations"])
            force=discrepancy(b["support_reactions_kn_knm"],ref["reactions"],slice(0,3))
            moment=discrepancy(b["support_reactions_kn_knm"],ref["reactions"],slice(3,6))
            ca={n:v["global_end_actions_current"] for n,v in b["member_actions"].items()};rr=ref["member_global_end_actions"]
            ends=lambda v:{(n,i):x[6*i:6*i+6] for n,x in v.items() for i in (0,1)}
            ef=discrepancy(ends(ca),ends(rr),slice(0,3));em=discrepancy(ends(ca),ends(rr),slice(3,6))
            rel_diff=max((abs(h["relative_angle_rad"]-ref["released_rotations"][h["member_id"]+":"+h["end"]][2]) for h in hi),default=0.)
            row.update(opensees_version=ref["version"],translation_max_abs_relative=tr,rotation_max_abs_relative=rot,
                station_translation_max_abs_relative=st,station_rotation_max_abs_relative=strot,support_force_max_abs_relative=force,support_couple_max_abs_relative=moment,
                member_end_force_max_abs_relative=ef,member_end_couple_max_abs_relative=em,hinge_angle_abs_difference_rad=rel_diff,
                external_physical_residual=ref["external_independent_deformed_statics"])
            (folder/"receipt.json").write_text(json.dumps(row,indent=2))
            # Mixed small-motion reference and true planar reference both
            # held to the same limits declared before execution; torque-only
            # near-zero force/translation groups checked by absolute floor.
            assert (tr[1]<.01 or tr[0]<1e-8),(name,"translation",tr)
            assert (rot[1]<.02 or rot[0]<1e-8) and rot[0]<.001,(name,"rotation",rot)
            assert (st[1]<.01 or st[0]<1e-8) and (strot[1]<.02 or strot[0]<1e-8) and strot[0]<.001,(name,"physical station",st,strot)
            assert (force[1]<.005 or force[0]<1e-7) and (moment[1]<.005 or moment[0]<1e-7),(name,"support",force,moment)
            assert (ef[1]<.01 or ef[0]<1e-7) and (em[1]<.01 or em[0]<1e-7),(name,"member-end",ef,em)
            assert rel_diff<.0002,(name,"hinge angle",rel_diff)
        (folder/"receipt.json").write_text(json.dumps(row,indent=2));rows.append(row);print(json.dumps(row),flush=True)
    (out/"receipt.json").write_text(json.dumps({"candidate_only":candidate_only,"cases":rows,"licensed_staad_run":False,"engineering_design_qualification":False},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--candidate-only",action="store_true");a=p.parse_args();run(a.out,a.candidate_only)
