"""Independent geometry-based signed environmental and self-weight resultants."""
import json,math,subprocess,time,resource,os
from pathlib import Path
from ir05_connected_racks import connected_rack
ROOT=Path(__file__).resolve().parents[1]
def make_base(frames):
    m=connected_rack(frames)
    m["project_id"]=f"SYNTHETIC-ENVIRONMENTAL-CONNECTED-{frames}"
    m["metadata"]={"include_self_weight":True,"synthetic_benchmark_only":True}
    m["interface_loads"]=[];m["load_combinations"]={"ULS":{"U0":{"D":1}},"SLS":{"S0":{"D":1}}}
    for i,q in enumerate(m["members"]):
        if i%5==0:q["rotated_90"]=True
        if i%7==0:q["rotation_deg"]=90.
        if q["role"]=="beam":
            xyz=[(q[k+"i_m"]+q[k+"j_m"])/2 for k in "xyz"]
            # Known attached equipment weight, independently specified physical
            # source and eccentric target, distinct from its static inertia case.
            m["interface_loads"].append({"id":"D_"+q["id"],"label":"Synthetic equipment gravity","target_type":"member","target_id":q["id"],"xyz_m":xyz,"station_ratio":.5,"interface_kind":"anchor","action_reference":"interface","eccentricity_xyz_m":[.1,.08,.05],"actions_by_case":{"D":{"FX":0,"FY":-120*9.81/1000,"FZ":0,"MX":0,"MY":0,"MZ":0}}})
    return m
def generate(frames,dest):
    dest.mkdir(parents=True,exist_ok=True);base=make_base(frames);p=dest/"base.json";p.write_text(json.dumps(base))
    out=dest/"environmental-model.json";meta=json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/environmental-connected-ws06.mjs"),str(p),str(out)],cwd=ROOT,text=True))
    model=json.loads(out.read_text());meta["model_bytes"]=out.stat().st_size;return model,meta
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def add(a,b):return [x+y for x,y in zip(a,b)]
def mul(a,k):return [x*k for x in a]
def near(a,b,tol=1e-7,abs_tol=2e-4):return all(math.isclose(x,y,rel_tol=tol,abs_tol=abs_tol) for x,y in zip(a,b))
def expected_independent(model):
    from core.bs_sections import BS_SECTIONS
    # Independent hand formulas for this known axis-aligned fixture only.
    # No generated action rows or receipt magnitudes used to derive resultants.
    forces={k:[] for k in ("D","ENVW_IND_W","ENVS_IND_Q")};moments={k:[] for k in forces};mass=0.
    def push(case,f,r):
        forces[case].append(f);moments[case].append(cross(r,f))
    for q in model["members"]:
        a=[q[k+"i_m"] for k in "xyz"];b=[q[k+"j_m"] for k in "xyz"];diff=[y-x for x,y in zip(a,b)];L=math.hypot(*diff);center=mul(add(a,b),.5)
        assert sum(abs(v)>0 for v in diff)==1
        sec=BS_SECTIONS[q["section"]];kg=sec.mass_kg_m*L;mass+=kg
        push("D",[0,-kg*9.81/1000,0],center);push("ENVS_IND_Q",[0,0,kg*1.8/1000],center)
        swapped=bool(q["rotated_90"])^(q["rotation_deg"]==90)
        if diff[0]:breadth=0.
        elif diff[1]:breadth=sec.D if swapped else sec.B
        else:breadth=sec.B if swapped else sec.D
        exposure=1.15 if center[1]>=4.5 else 1.
        push("ENVW_IND_W",[1.15*1.1*exposure*breadth*L,0,0],center)
        if q["role"]=="beam":
            mass+=120.;point=add(center,[.1,.08,.05])
            push("D",[0,-120*9.81/1000,0],point);push("ENVS_IND_Q",[0,0,120*1.8/1000],point)
    return {k:{"force": [math.fsum(x[i] for x in forces[k]) for i in range(3)],"moment":[math.fsum(x[i] for x in moments[k]) for i in range(3)]} for k in forces},mass
def verify(model,payload):
    r=payload["result"];expected,mass=expected_independent(model)
    assert math.isclose(model["metadata"]["environmental_seismic_receipts"][0]["mass_register"]["total_mass_kg"],mass,rel_tol=1e-10)
    for case,key in [("ENVW_IND_W","environmental_wind_receipts"),("ENVS_IND_Q","environmental_seismic_receipts")]:
        z=model["metadata"][key][0]
        assert near(z["total_force_kN"],expected[case]["force"]) and near(z["total_moment_origin_kNm"],expected[case]["moment"])
    ports={p["id"]:p["xyz_m"] for p in model["joint_ports"]};adj={p:set() for p in ports}
    for q in model["members"]:adj[q["ni_port"]].add(q["nj_port"]);adj[q["nj_port"]].add(q["ni_port"])
    seen=set();stack=[next(iter(ports))]
    while stack:
        x=stack.pop()
        if x not in seen:seen.add(x);stack.extend(adj[x]-seen)
    assert len(seen)==len(ports)
    checks=[]
    for group,cases in model["load_combinations"].items():
        for c,factors in cases.items():
            F=[-math.fsum(expected[k]["force"][i]*v for k,v in factors.items()) for i in range(3)];M=[-math.fsum(expected[k]["moment"][i]*v for k,v in factors.items()) for i in range(3)]
            rr=[];mm=[]
            for p,row in r["reactions"].items():
                v=row[group+"_combos"][c];f=[v[k] for k in ("Fx_kn","Fy_kn","Fz_kn")];m=[v[k] for k in ("Mx_knm","My_knm","Mz_knm")];rr.append(f);mm.append(add(m,cross(ports[p],f)))
            af=[math.fsum(v[i] for v in rr) for i in range(3)];am=[math.fsum(v[i] for v in mm) for i in range(3)]
            assert near(F,af,abs_tol=5e-5) and near(M,am,abs_tol=5e-4),(c,F,af,M,am)
            assert r["equilibrium_by_combo"][c]["status"]=="PASS"
            assert r["environmental_factor_reviews"][group+"|"+c]["status"]=="REVIEWED_PROJECT_FACTORS"
            checks.append({"case":c,"expected_F":F,"actual_F":af,"expected_M":M,"actual_M":am,"equilibrium":r["equilibrium_by_combo"][c]})
    assert len(r["members"])==len(model["members"]) and len(r["reactions"])==len(model["supports"]) and r["analysis_status"]!="PASS"
    return {"nodes":len(ports),"members":len(model["members"]),"supports":len(model["supports"]),"connected_graphs":1,"independent_mass_kg":mass,"checks":checks,"status":r["analysis_status"],"input_sha256":payload["input_sha256"],"qualification":"SYNTHETIC_PROJECT_INPUT_STATIC_ONLY"}
