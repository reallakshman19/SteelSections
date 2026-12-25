"""Independent actual OpenSees ENT and elasticBeamColumn comparison.

Source command semantics (not project soil data):
https://opensees.berkeley.edu/OpenSees/manuals/usermanual/169.htm
https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/elasticBeamColumn.html
https://opensees.github.io/OpenSeesDocumentation/user/manual/model/mp_constraint/equalDOF.html
"""
import argparse,json,math
from pathlib import Path
import numpy as np
import openseespy.opensees as ops
from core.bs_sections import BS_SECTIONS
from core.solve_api import solve_json
from shear_3d_external_reference import axes_independent

def analyze():
    ops.constraints("Transformation");ops.numberer("RCM");ops.system("BandGeneral")
    ops.test("NormDispIncr",1e-10,100);ops.algorithm("Newton")
    ops.integrator("LoadControl",1.);ops.analysis("Static")
    if ops.analyze(1)!=0:raise RuntimeError("OpenSees contact solve failed")

def two_seat(p):
    ops.wipe();ops.model("basic","-ndm",1,"-ndf",1)
    for i in (1,2):ops.node(i,float(i));ops.node(i+2,float(i));ops.fix(i+2,1)
    ops.uniaxialMaterial("Elastic",1,500.);ops.uniaxialMaterial("ENT",2,1000.)
    # Two independently represented differential springs (frame and sleeper).
    ops.element("truss",1,1,2,1.,1);ops.element("truss",2,1,2,1.,1)
    ops.element("zeroLength",3,3,1,"-mat",2,"-dir",1);ops.element("zeroLength",4,4,2,"-mat",2,"-dir",1)
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1)
    for i,v in enumerate(p,1):ops.load(i,-v)
    analyze();ops.reactions()
    u=-np.array([ops.nodeDisp(i,1) for i in (1,2)])
    R=np.array([ops.nodeReaction(i,1) for i in (3,4)])
    Q=np.asarray(p)-500*np.array([u[0]-u[1],u[1]-u[0]])
    return u,R,Q

def portal(raw,case,mesh_divisions=128):
    ops.wipe();ops.model("basic","-ndm",3,"-ndf",6)
    coords={p["id"]:p["xyz_m"] for p in raw["joint_ports"]};ids={n:i for i,n in enumerate(coords,1)}
    for n,xyz in coords.items():ops.node(ids[n],*xyz)
    for s in raw["supports"]:ops.fix(ids[s["port_id"]],1,0,1,1,1,1)
    E=raw["analysis"]["elastic_modulus_mpa"]*1000;G=E/(2*(1+raw["analysis"]["poisson_ratio"]))
    for i,m in enumerate(raw["members"],1):
        # Independent geometry axes from existing external witness; no app
        # stiffness or displacement is used to assemble this OpenSees model.
        a,b=m["ni_port"],m["nj_port"];z=axes_independent(coords[a],coords[b],m.get("rotation_deg",0))[2]
        s=BS_SECTIONS[m["section"]];ops.geomTransf("Linear",i,*map(float,z))
        ops.element("elasticBeamColumn",i,ids[a],ids[b],s.A,E,G,s.J,s.Iyy,s.Ixx,i)
    # Independently construct a station-aligned sleeper mesh, using only inputs.
    sl=raw["sleepers"][0];left=sl["p1_xyz_m"][0];L=sl["p2_xyz_m"][0]-left
    stations=sorted({0.,L,*(coords[s["port_id"]][0]-left for s in raw["supports"])})
    xs=np.concatenate([np.linspace(a,b,math.ceil((b-a)/L*mesh_divisions)+1)[:-1] for a,b in zip(stations,stations[1:])]+[np.array([L])])
    t=np.r_[np.diff(xs)[0]/2,(np.diff(xs)[:-1]+np.diff(xs)[1:])/2,np.diff(xs)[-1]/2]
    width,depth=sl["width_m"],sl["depth_m"];Ec=sl["concrete_E_mpa"]*1000;I=width*depth**3/12
    ops.geomTransf("Linear",99,0.,0.,1.)
    for i,x in enumerate(xs):
        tag=1000+i;ground=2000+i;ops.node(tag,left+x,0.,0.);ops.fix(tag,1,0,1,1,1,0)
        ops.node(ground,left+x,0.,0.);ops.fix(ground,1,1,1,1,1,1)
        ops.uniaxialMaterial("ENT",1000+i,sl["soil_k_kn_m3"]*width*t[i])
        ops.element("zeroLength",3000+i,ground,tag,"-mat",1000+i,"-dir",2)
        if i:ops.element("elasticBeamColumn",4000+i,tag-1,tag,width*depth,Ec,Ec/2.4,I,I,I,99)
    seats=[]
    for s in sorted(raw["supports"],key=lambda x:x["id"]):
        n=s["port_id"];i=int(np.argmin(abs(xs-(coords[n][0]-left))));seats.append(i)
        ops.equalDOF(1000+i,ids[n],2)
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1)
    factors=raw["load_combinations"]["SLS" if case=="S" else "ULS"][case]
    for l in raw["interface_loads"]:
        a={k:sum(f*l["actions_by_case"].get(c,{}).get(k,0.) for c,f in factors.items()) for k in ("FX","FY","FZ","MX","MY","MZ")}
        ops.load(ids[l["target_id"]],*a.values())
    analyze();ops.reactions()
    u=-np.array([ops.nodeDisp(1000+i,2) for i in range(len(xs))]);R=np.array([ops.nodeReaction(2000+i,2) for i in range(len(xs))])
    Q=[]
    for s in sorted(raw["supports"],key=lambda x:x["id"]):
        n=s["port_id"];force=0.
        for i,m in enumerate(raw["members"],1):
            ef=ops.eleForce(i)
            if m["ni_port"]==n:force+=ef[1]
            if m["nj_port"]==n:force+=ef[7]
        Q.append(force)
    return xs,u,R,np.asarray(Q),{n:ops.nodeDisp(i) for n,i in ids.items()},{m["id"]:ops.eleResponse(i,"localForce") for i,m in enumerate(raw["members"],1)}

def spatial_rack(raw,case):
    ops.wipe();ops.model("basic","-ndm",3,"-ndf",6)
    coords={p["id"]:p["xyz_m"] for p in raw["joint_ports"]};ids={n:i for i,n in enumerate(coords,1)}
    for n,xyz in coords.items():ops.node(ids[n],*xyz)
    for s in raw["supports"]:ops.fix(ids[s["port_id"]],1,0,1,1,1,1)
    E=raw["analysis"]["elastic_modulus_mpa"]*1000;G=E/(2*(1+raw["analysis"]["poisson_ratio"]))
    for i,m in enumerate(raw["members"],1):
        a,b=m["ni_port"],m["nj_port"];z=axes_independent(coords[a],coords[b],m.get("rotation_deg",0))[2];s=BS_SECTIONS[m["section"]]
        ops.geomTransf("Linear",i,*map(float,z));ops.element("elasticBeamColumn",i,ids[a],ids[b],s.A,E,G,s.J,s.Iyy,s.Ixx,i)
    ops.geomTransf("Linear",99,0.,0.,1.);records={}
    for j,sl in enumerate(sorted(raw["sleepers"],key=lambda x:x["id"])):
        m0=10000*j;left=sl["p1_xyz_m"][0];L=sl["p2_xyz_m"][0]-left;z=sl["p1_xyz_m"][2]
        supports=sorted([s for s in raw["supports"] if s["sleeper_id"]==sl["id"]],key=lambda x:x["id"])
        stations=sorted({0.,L,*(coords[s["port_id"]][0]-left for s in supports)})
        xs=np.concatenate([np.linspace(a,b,math.ceil((b-a)/L*128)+1)[:-1] for a,b in zip(stations,stations[1:])]+[np.array([L])])
        t=np.r_[np.diff(xs)[0]/2,(np.diff(xs)[:-1]+np.diff(xs)[1:])/2,np.diff(xs)[-1]/2]
        width,depth=sl["width_m"],sl["depth_m"];Ec=sl["concrete_E_mpa"]*1000;I=width*depth**3/12
        for i,x in enumerate(xs):
            tag=m0+1000+i;ground=m0+2000+i;ops.node(tag,left+x,0.,z);ops.fix(tag,1,0,1,1,1,0)
            ops.node(ground,left+x,0.,z);ops.fix(ground,1,1,1,1,1,1)
            ops.uniaxialMaterial("ENT",m0+1000+i,sl["soil_k_kn_m3"]*width*t[i])
            ops.element("zeroLength",m0+3000+i,ground,tag,"-mat",m0+1000+i,"-dir",2)
            if i:ops.element("elasticBeamColumn",m0+4000+i,tag-1,tag,width*depth,Ec,Ec/2.4,I,I,I,99)
        for s in supports:
            n=s["port_id"];i=int(np.argmin(abs(xs-(coords[n][0]-left))));ops.equalDOF(m0+1000+i,ids[n],2)
        records[sl["id"]]=(m0,xs,supports)
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1)
    factors=raw["load_combinations"]["SLS" if case=="S" else "ULS"][case]
    for l in raw["interface_loads"]:
        a={k:sum(f*l["actions_by_case"].get(c,{}).get(k,0.) for c,f in factors.items()) for k in ("FX","FY","FZ","MX","MY","MZ")};ops.load(ids[l["target_id"]],*a.values())
    analyze();ops.reactions();out={}
    for sid,(m0,xs,supports) in records.items():
        u=-np.array([ops.nodeDisp(m0+1000+i,2) for i in range(len(xs))]);R=np.array([ops.nodeReaction(m0+2000+i,2) for i in range(len(xs))]);Q=[]
        for s in supports:
            n=s["port_id"];force=0.
            for i,m in enumerate(raw["members"],1):
                ef=ops.eleForce(i)
                if m["ni_port"]==n:force+=ef[1]
                if m["nj_port"]==n:force+=ef[7]
            Q.append(force)
        out[sid]=(xs,u,R,np.asarray(Q))
    return out,{n:ops.nodeDisp(i) for n,i in ids.items()},{m["id"]:ops.eleResponse(i,"localForce") for i,m in enumerate(raw["members"],1)}


def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    receipt={"OpenSees":ops.version(),"analytical":[],"portal":[]}
    for P,U,Q,R in [([4,4],[4,4],[4,4],[4,4]),([10,0],[20/3,10/3],[25/3,5/3],[20/3,10/3]),([10,-6],[4,-2],[7,-3],[4,0]),([-6,10],[-2,4],[-3,7],[0,4]),([10,-5],[5,0],[7.5,-2.5],[5,0]),([3,0],[2,1],[2.5,.5],[2,1]),([7,-6],[1,-5],[4,-3],[1,0])]:
        u,r,q=two_seat(P);assert np.allclose(u*1000,U,atol=1e-6);assert np.allclose(r,R,atol=1e-6);assert np.allclose(q,Q,atol=1e-6)
        receipt["analytical"].append({"P":P,"u_mm":(u*1000).tolist(),"ground_kn":r.tolist(),"seat_kn":q.tolist()})
    raw=json.loads((Path(__file__).resolve().parents[1]/"data/examples/R15D_coupled_portal.json").read_text())
    model=solve_json(json.dumps(raw));r=json.loads(model)["result"]["coupled_sleeper_studies"]["SL"]
    for case in ("S","U"):
        f=r["cases"][case]["fine"];xs,u,R,Q,D,ends=portal(raw,case)
        assert np.allclose(xs,f["station_m"],atol=1e-9)
        diff={"settlement_m":float(np.max(abs(u-f["settlement_m"]))),"ground_kn":float(np.max(abs(R-f["ground_reaction_kn"]))),"seat_kn":float(np.max(abs(Q-f["seat_force_down_kn"]))),"frame_m_rad":max(float(np.max(abs(np.asarray(d)-r["cases"][case]["frame_nodes_m_rad"][n]))) for n,d in D.items())}
        diff["member_local_end_kn_knm"]=max(float(np.max(abs(np.asarray(v)-r["cases"][case]["member_local_end_actions"][mid]))) for mid,v in ends.items())
        assert diff["member_local_end_kn_knm"]<1e-4,diff
        assert diff["settlement_m"]<1e-6 and diff["ground_kn"]<1e-5 and diff["seat_kn"]<1e-4 and diff["frame_m_rad"]<1e-6,diff
        receipt["portal"].append({"case":case,"max_absolute_difference":diff,"seat_kn":Q.tolist(),"ground_total_kn":float(sum(R)),"mesh_nodes":len(xs)})
    raw=json.loads((Path(__file__).resolve().parents[1]/"data/examples/R15D_coupled_spatial_rack.json").read_text())
    r=json.loads(solve_json(json.dumps(raw)))["result"]["coupled_sleeper_studies"];receipt["spatial_rack"]=[]
    for case in ("S","U"):
        ref,D,ends=spatial_rack(raw,case)
        for sid,(xs,u,R,Q) in ref.items():
            c=r[sid]["cases"][case];assert "fine" in c,(sid,case,c);f=c["fine"];assert np.allclose(xs,f["station_m"],atol=1e-9)
            diff={"settlement_m":float(np.max(abs(u-f["settlement_m"]))),"ground_kn":float(np.max(abs(R-f["ground_reaction_kn"]))),"seat_kn":float(np.max(abs(Q-f["seat_force_down_kn"]))),"frame_m_rad":max(float(np.max(abs(np.asarray(d)-c["frame_nodes_m_rad"][n]))) for n,d in D.items())}
            diff["member_local_end_kn_knm"]=max(float(np.max(abs(np.asarray(v)-c["member_local_end_actions"][mid]))) for mid,v in ends.items())
            assert diff["member_local_end_kn_knm"]<1e-4,diff
            assert diff["settlement_m"]<1e-6 and diff["ground_kn"]<1e-5 and diff["seat_kn"]<1e-4 and diff["frame_m_rad"]<1e-6,diff
            receipt["spatial_rack"].append({"case":case,"sleeper":sid,"max_absolute_difference":diff,"seat_kn":Q.tolist(),"ground_total_kn":float(sum(R)),"mesh_nodes":len(xs)})

    (a.out/"external.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
