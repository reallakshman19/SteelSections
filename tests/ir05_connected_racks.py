"""Deterministic connected multi-station pipe rack qualification specimen.

Synthetic geometry and load factors are test-only, not a design or project
basis. Three sizes use exact shared port identity and explicit six-DOF bases.
"""
import json, math, sys, time
from pathlib import Path

def connected_rack(frames):
    # 6 ports/frame, 2 bases/frame, two tiers at 3 and 6 m.
    ports=[];members=[];supports=[];loads=[]
    code="BS5950_BS8110_LEGACY"
    def pid(s,x,y):return f"R{s:03d}_{x}_{y}"
    def pos(s,x,y):return [float(x*3),float(y*3),float(s*4)]
    def member(mid,a,b,role):
        ap,bp=portpos[a],portpos[b]
        rec={"id":mid,"ni_port":a,"nj_port":b,"section":"UC 203x203x46" if role=="column" else "UB 254x146x37","role":role,"physical_span_id":mid,"rotation_deg":0.0,"rotated_90":False,"releases_i":[False]*6,"releases_j":[False]*6,"pinned":False,"is_cantilever":False}
        rec.update(dict(zip(("xi_m","yi_m","zi_m","xj_m","yj_m","zj_m"),ap+bp)))
        members.append(rec)
        return mid
    portpos={}
    for s in range(frames):
        for x in range(2):
            for y in range(3):
                p=pid(s,x,y);q=pos(s,x,y);portpos[p]=q
                ports.append({"id":p,"xyz_m":q,"connection_kind":"rigid","releases_6dof":[False]*6,"eccentric_offset_xyz_m":[0,0,0]})
                if y==0:supports.append({"id":"SUP_"+p,"port_id":p,"xyz_m":q,"orientation":"floor_post","restraint_6dof":[True]*6})
    for s in range(frames):
        for x in range(2):
            for y in range(2):member(f"C{s:03d}_{x}_{y}",pid(s,x,y),pid(s,x,y+1),"column")
        for y in (1,2):
            mid=member(f"B{s:03d}_{y}",pid(s,0,y),pid(s,1,y),"beam")
            # Explicit signed whole vectors, named synthetic cases and origin.
            q=[1.5,float(y*3),float(s*4)];ecc=[0.12,0.16,-0.08]
            acts={"D":{"FX":0.25,"FY":-(7.0+0.2*(s%5)+(y-1)),"FZ":-0.15,"MX":0.04,"MY":0.02,"MZ":-0.08},
                  "W":{"FX":0.9 if s%2==0 else -0.8,"FY":-0.25,"FZ":0.12,"MX":-0.03,"MY":0.07,"MZ":0.10},
                  "E":{"FX":-0.55,"FY":0.10,"FZ":0.45,"MX":0.05,"MY":-0.02,"MZ":0.07}}
            loads.append({"id":"L_"+mid,"label":"Synthetic pipe support test","target_type":"member","target_id":mid,"xyz_m":q,"station_ratio":0.5,"interface_kind":"anchor","action_reference":"interface","eccentricity_xyz_m":ecc,"actions_by_case":acts})
        if s<frames-1:
            for x in range(2):
                for y in (1,2):member(f"T{s:03d}_{x}_{y}",pid(s,x,y),pid(s+1,x,y),"tie")
    return {"schema":"steel-sections/workbench-v2","project_id":f"SYNTHETIC-CONNECTED-RACK-{frames}","units":"kN-m-deg","axes":{"X":"transverse","Y":"vertical","Z":"longitudinal"},"code_basis":code,"grade":"S275","revision":1,"weld_leg_mm":8.0,"analysis":{"elastic_modulus_mpa":205000.0,"poisson_ratio":0.3,"gravity_m_s2":9.81,"seismic_z_ratio":0.3,"hydrotest_basis":"total","cantilever_deflection_ratio":150.0,"portal_deflection_ratio":200.0,"combinations_json":"","restraint_lengths_json":"","ltb_profiles_json":"","section_rotation_json":"","portal_joint_json":""},"grid":{"x_stations_m":[0,3],"y_elevations_m":[0,3,6],"z_stations_m":[s*4 for s in range(frames)]},
            "joint_ports":ports,"members":members,"supports":supports,"interface_loads":loads,"array_defs":[],"array_instances":[],"foundations":[],"sleepers":[],"custom_sections":[],"design_opts":{},"load_combinations":{"ULS":{"U_TEST_W":{"D":1.2,"W":1.4},"U_TEST_E":{"D":1.0,"E":1.0}},"SLS":{"S_TEST_W":{"D":1.0,"W":1.0},"S_TEST_E":{"D":1.0,"E":1.0}}},"metadata":{"include_self_weight":False,"synthetic_benchmark_only":True}}
def cross(r,f):
    x,y,z=r;u,v,w=f;return [y*w-z*v,z*u-x*w,x*v-y*u]
def add(a,b):return [x+y for x,y in zip(a,b)]
def expected_resultant(model,factors):
    fsum=[0.,0.,0.];msum=[0.,0.,0.]
    for row in model["interface_loads"]:
        f=[0.,0.,0.];m=[0.,0.,0.]
        for c,k in factors.items():
            vec=row["actions_by_case"].get(c,{})
            f=add(f,[k*vec.get(t,0) for t in ("FX","FY","FZ")]);m=add(m,[k*vec.get(t,0) for t in ("MX","MY","MZ")])
        fsum=add(fsum,f);msum=add(msum,add(m,cross(add(row["xyz_m"],row["eccentricity_xyz_m"]),f)))
    return [-x for x in fsum],[-x for x in msum]
def verify(model,result):
    ports={p["id"]:p["xyz_m"] for p in model["joint_ports"]};adj={p:set() for p in ports}
    for m in model["members"]:adj[m["ni_port"]].add(m["nj_port"]);adj[m["nj_port"]].add(m["ni_port"])
    seen=set();stack=[next(iter(ports))]
    while stack:
        p=stack.pop()
        if p in seen:continue
        seen.add(p);stack.extend(adj[p]-seen)
    assert len(seen)==len(ports),(len(seen),len(ports))
    rows=[]
    for group,combos in model["load_combinations"].items():
        for name,factors in combos.items():
            expectedF,expectedM=expected_resultant(model,factors);f=[0.,0.,0.];m=[0.,0.,0.]
            for port,rec in result["reactions"].items():
                row=rec[group+"_combos"][name];v=[row[k] for k in ("Fx_kn","Fy_kn","Fz_kn")];t=[row[k] for k in ("Mx_knm","My_knm","Mz_knm")]
                f=add(f,v);m=add(m,add(t,cross(ports[port],v)))
            assert all(math.isclose(x,y,rel_tol=1e-7,abs_tol=2e-5) for x,y in zip(f,expectedF)),(name,f,expectedF)
            assert all(math.isclose(x,y,rel_tol=1e-7,abs_tol=2e-4) for x,y in zip(m,expectedM)),(name,m,expectedM)
            eq=result["equilibrium_by_combo"][name];assert eq["status"]=="PASS",eq
            rows.append({"case":name,"force_expected":expectedF,"force_actual":f,"moment_expected":expectedM,"moment_actual":m,"solver_equilibrium":eq})
    return {"nodes":len(ports),"members":len(model["members"]),"supports":len(model["supports"]),"connected_graphs":1,"checks":rows,"status":result["analysis_status"]}
if __name__=="__main__":
    from core.solve_api import solve_json
    n=int(sys.argv[1]);dest=Path(sys.argv[2]);dest.mkdir(parents=True,exist_ok=True);model=connected_rack(n)
    (dest/"model.json").write_text(json.dumps(model))
    t=time.monotonic();out=json.loads(solve_json(json.dumps(model)));elapsed=time.monotonic()-t
    receipt=verify(model,out["result"]);receipt["elapsed_seconds_single_sample"]=elapsed;receipt["input_sha256"]=out["input_sha256"]
    (dest/"result.json").write_text(json.dumps(out));(dest/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps({k:v for k,v in receipt.items() if k!="checks"}))

def connected_axial_reference():
    """Two exact connected 3 m segments, linear elastic axial compression.
    Reference E=205 GPa and catalog area A=0.005870 m²; no self weight.
    This isolated mechanics witness is not an independent design/code check.
    """
    raw=connected_rack(1)
    ids={"R000_0_0","R000_0_1","R000_0_2"}
    raw["project_id"]="SYNTHETIC-CONNECTED-AXIAL-REFERENCE"
    raw["joint_ports"]=[p for p in raw["joint_ports"] if p["id"] in ids]
    raw["members"]=[m for m in raw["members"] if m["ni_port"] in ids and m["nj_port"] in ids]
    raw["supports"]=[s for s in raw["supports"] if s["port_id"] in ids]
    raw["interface_loads"]=[{"id":"L_AXIAL","label":"Synthetic 50 kN axial reference","target_type":"port","target_id":"R000_0_2","xyz_m":[0.,6.,0.],"interface_kind":"anchor","action_reference":"target","eccentricity_xyz_m":[0.,0.,0.],"actions_by_case":{"D":{"FX":0.,"FY":-50.,"FZ":0.,"MX":0.,"MY":0.,"MZ":0.}}}]
    raw["load_combinations"]={"ULS":{"U_AXIAL":{"D":1.}},"SLS":{"S_AXIAL":{"D":1.}}}
    return raw

def verify_axial_reference(raw,result):
    receipt=verify(raw,result)
    reference=[]
    for case in ("U_AXIAL","S_AXIAL"):
        for node,L in (("R000_0_1",3.),("R000_0_2",6.)):
            expected=-50.*L/(205e6*0.005870) # kN, m, E in kN/m²
            actual=result["node_displacements_all"][case][node][1]
            assert math.isclose(expected,actual,rel_tol=1e-7,abs_tol=1e-10),(case,node,expected,actual)
            reference.append({"case":case,"node":node,"expected_dy_m":expected,"actual_dy_m":actual})
    receipt["closed_form_axial"]=reference
    receipt["reference_basis"]="PL/EA with declared E, A and no self weight; synthetic mechanics witness only."
    return receipt
