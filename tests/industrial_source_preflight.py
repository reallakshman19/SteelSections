"""Source-derived industrial frame preflight, independent rotating-arm Hessian.

Loads and restraint conditions preserved; civil foundation components are
excluded explicitly because the optional finite-rotation frame method refuses
them. These examples are not actual plant validation or a nonlinear solution.
"""
import argparse, copy, hashlib, json
from pathlib import Path
from unittest.mock import patch
import numpy as np
from core.workbench_corot_3d import external
from core.workbench_corot_joints_3d import PIN_METHOD, solve_corotational_joints_3d

ROOT=Path(__file__).resolve().parents[1]
SOURCES=("T1_2Tier_Rack_BS5950.json","T3_Equipment_Combined_Footing_Plate2D_EC3.json")

def projection(source):
    model=copy.deepcopy(source)
    removed=[f["id"] for f in model["foundations"]]
    model["foundations"]=[]
    for support in model["supports"]:support["foundation_id"]=None
    # Verify all mechanically active fields in this bounded projection.
    for k in ("joint_ports","members","interface_loads","load_combinations","metadata"):
        assert model[k]==source[k]
    for a,b in zip(model["supports"],source["supports"]):
        assert {k:v for k,v in a.items() if k!="foundation_id"}=={k:v for k,v in b.items() if k!="foundation_id"}
    return model,removed

def independent_tangent(F,u,needed,offsets=(),*,receipts):
    applied,blocks=external(F,u,needed,offsets)
    assert np.all(u==0) and needed
    # Independent Taylor expansion of F dot Exp(theta) a, not the
    # solver's Jacobian or finite-difference generalized moment.
    expected={}
    for i,a,f in offsets:
        H=.5*(np.outer(f,a)+np.outer(a,f))-float(np.dot(f,a))*np.eye(3)
        expected[i]=expected.get(i,np.zeros((3,3)))+H
    actual={int(idx[0]//6):.5*(K+K.T) for idx,K in blocks}
    errors=[]
    for i in set(expected)|set(actual):
        exp=expected.get(i,np.zeros((3,3)))
        obs=actual.get(i,np.zeros((3,3)))
        err=float(np.linalg.norm(obs-exp));tol=1e-8*max(1.,float(np.linalg.norm(exp)))
        assert err<=tol,(i,err,tol)
        errors.append(err)
    receipts.append({"offsets":len(offsets),"moment_blocks":len(actual),"max_abs_hessian_error_knm":max(errors,default=0.)})
    return applied,blocks

def run(output):
    output.mkdir(parents=True,exist_ok=True)
    cases=[]
    for fn in SOURCES:
        path=ROOT/"data/examples"/fn
        source=json.loads(path.read_bytes());model,removed=projection(source)
        (output/f"{path.stem}-frame-only.json").write_text(json.dumps(model,indent=2)+"\n")
        for group,combinations in source["load_combinations"].items():
            for name in combinations:
                meshes=[]
                for n in (1,2,4):
                    h=[]
                    def witness(F,u,needed,offsets=()):return independent_tangent(F,u,needed,offsets,receipts=h)
                    with patch("core.workbench_corot_joints_3d.external",side_effect=witness):
                        r=solve_corotational_joints_3d(model,{"method":PIN_METHOD,"combination":name,"subdivisions":n},preflight_only=True)
                    assert len(h)==1 and not r["solved"] and not r["engineering_qualified"]
                    assert r["initial_screen"]["relative_eigen_residual"]<1e-6
                    assert r["axial_only_diagnostic"]["relative_eigen_residual"]<1e-6
                    meshes.append({**r,"independent_hessian":h[0]})
                cases.append({"source":fn,"source_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"excluded_foundations":removed,
                              "group":group,"combination":name,"meshes":meshes})
                print(fn,name,[(x["options"]["subdivisions"],round(x["initial_screen"]["elastic_load_factor"],6),round(x["axial_only_diagnostic"]["elastic_load_factor"],6),x["status"]) for x in meshes],flush=True)
    (output/"industrial-source-preflight.json").write_text(json.dumps({"scope":"source example frame-only; not full model or nonlinear qualification","cases":cases},indent=2)+"\n")
    return cases

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);run(p.parse_args().output)
