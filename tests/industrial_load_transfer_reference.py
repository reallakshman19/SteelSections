"""Actual source-frame fixed-wrench sensitivity: bounded OpenSees comparison.

The source record declares transport, not material-arm kinematics. Do not
interpret a converged alternative hypothesis as source qualification. Global
axis-aligned universal MPC is only a small-motion consistency test. Oblique
pins on T3 are not independently represented by the existing global MPC.
"""
import argparse,json
from pathlib import Path
import numpy as np
from industrial_source_preflight import ROOT,SOURCES,projection
from test_industrial_load_transfer_laws import independent_fixed_target_model,F
from core.workbench_corot_joints_3d import PIN_METHOD,solve_corotational_joints_3d
from corotational_joints_external import oracle
from spatial_eb_external import discrepancy

def signed_local_gate(candidate,reference,sl,rel,floor):
    """A signed component and exact-key gate; aggregate norm is separate."""
    ca,ref=set(candidate),set(reference)
    failures=[];checked=0
    for k in sorted(ca&ref,key=str):
        a=np.asarray(candidate[k][sl],float);b=np.asarray(reference[k][sl],float)
        if a.shape!=b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
            failures.append({"key":str(k),"reason":"invalid component shape/value"});continue
        for j,(x,y) in enumerate(zip(a,b)):
            checked+=1;tol=max(floor,rel*abs(float(y)))
            if abs(x-y)>tol:
                failures.append({"key":str(k),"component":j,"candidate":float(x),"reference":float(y),"difference":float(x-y),"tolerance":tol})
    missing=sorted(map(str,ref-ca));extra=sorted(map(str,ca-ref))
    return {"status":"MATCH" if checked and not failures and not missing and not extra else "HOLD","checked_components":checked,
            "missing_keys":missing,"extra_keys":extra,"failure_count":len(failures),"failures":failures}

def exact_aggregate(a,b,sl):
    if not a or set(a)!=set(b):return (None,None)
    return discrepancy(a,b,sl)

def external_closure_gate(ref):
    r=np.asarray(ref["external_independent_deformed_statics"],float)
    t=np.asarray(ref["external_independent_deformed_statics_tolerance"],float)
    return bool(r.shape==t.shape==(6,) and np.isfinite(r).all() and np.isfinite(t).all() and np.all(t>0) and np.all(abs(r)<=t))

def run(out):
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for fn in SOURCES:
        model,excluded=projection(json.loads((ROOT/"data/examples"/fn).read_bytes()))
        derived=independent_fixed_target_model(model)
        for combo in ("U1","U2"):
            dest=out/(Path(fn).stem+"-"+combo);dest.mkdir(exist_ok=True)
            (dest/"original-frame-only.json").write_text(json.dumps(model,indent=2))
            (dest/"independent-fixed-target-model.json").write_text(json.dumps(derived,indent=2))
            stage={}
            for n in (1,2):
                opt={"method":PIN_METHOD,"combination":combo,"subdivisions":n,"interface_offset_law":F}
                try:r=solve_corotational_joints_3d(model,opt)
                except ValueError as ex:r={"status":"HOLD","reason":str(ex),"options":opt}
                (dest/f"native-n{n}.json").write_text(json.dumps(r,indent=2))
                stage[n]=r
            a,b=stage.values()
            row={"source":fn,"combination":combo,"excluded_foundations":excluded,"load_transfer":"fixed_global_wrench; explicit sensitivity only",
                 "native_statuses":[a["status"],b["status"]],"qualification":"REVIEW_ONLY"}
            if a["status"]==b["status"]=="REVIEW_ONLY":
                assert a["equilibrium"]["status"]==b["equilibrium"]["status"]=="PASS"
                row["mesh_joint_translation_abs_relative"]=discrepancy(a["node_displacements_m_rad"],b["node_displacements_m_rad"],slice(0,3))
                row["native_max_rotation_rad"]=max(np.linalg.norm(v[3:]) for v in b["node_displacements_m_rad"].values())
                row["native_mesh_peak_mm"]=[r["convergence"]["mesh_displacement_peak"]["max_mm"] for r in (a,b)]
                row["mesh_translation_status"]="MATCH" if row["mesh_joint_translation_abs_relative"][1]<.01 else "HOLD_MESH"
                if fn==SOURCES[0]:
                    # T1 Z-aligned universal pin uses global RZ MPC; no
                    # finite noncommuting joint law equivalence claimed.
                    try:
                        ref=oracle(derived,2,combo,pin_scope=True)
                        (dest/"opensees.json").write_text(json.dumps(ref,indent=2))
                        tr=exact_aggregate(b["node_displacements_m_rad"],ref["nodes"],slice(0,3))
                        force=exact_aggregate(b["support_reactions_kn_knm"],ref["reactions"],slice(0,3))
                        moment=exact_aggregate(b["support_reactions_kn_knm"],ref["reactions"],slice(3,6))
                        ends=lambda v:{(k,i):x[6*i:6*i+6] for k,x in v.items() for i in (0,1)}
                        ef=exact_aggregate(ends({k:v["global_end_actions_current"] for k,v in b["member_actions"].items()}),ends(ref["member_global_end_actions"]),slice(0,3))
                        em=exact_aggregate(ends({k:v["global_end_actions_current"] for k,v in b["member_actions"].items()}),ends(ref["member_global_end_actions"]),slice(3,6))
                        limits=[(tr,.01,1e-8),(force,.005,1e-7),(moment,.005,1e-7),(ef,.01,1e-7),(em,.01,1e-7)]
                        candidate_ends=ends({k:v["global_end_actions_current"] for k,v in b["member_actions"].items()});reference_ends=ends(ref["member_global_end_actions"])
                        local={
                            "joint_translation":signed_local_gate(b["node_displacements_m_rad"],ref["nodes"],slice(0,3),.01,1e-8),
                            "support_force":signed_local_gate(b["support_reactions_kn_knm"],ref["reactions"],slice(0,3),.005,1e-7),
                            "support_moment":signed_local_gate(b["support_reactions_kn_knm"],ref["reactions"],slice(3,6),.005,1e-7),
                            "member_end_force":signed_local_gate(candidate_ends,reference_ends,slice(0,3),.01,1e-7),
                            "member_end_moment":signed_local_gate(candidate_ends,reference_ends,slice(3,6),.01,1e-7)}
                        closure=external_closure_gate(ref)
                        aggregate=all(v[0] is not None and (v[1]<lim or v[0]<floor) for v,lim,floor in limits)
                        row.update(opensees_scope="small-motion global RZ MPC approximation; not exact finite universal pin",
                            opensees_version=ref["version"],translation_abs_relative=tr,support_force_abs_relative=force,support_moment_abs_relative=moment,
                            member_end_force_abs_relative=ef,member_end_moment_abs_relative=em,external_physical_residual=ref["external_independent_deformed_statics"],
                            external_physical_tolerance=ref["external_independent_deformed_statics_tolerance"],external_closure_pass=closure,
                            signed_local_comparisons=local,aggregate_comparison_pass=aggregate,
                            external_comparison_status="MATCH_BOUNDED" if aggregate and closure and all(v["status"]=="MATCH" for v in local.values()) else "HOLD_DISCREPANCY")
                    except (AssertionError,RuntimeError,ValueError) as exc:row.update(external_comparison_status="HOLD_REFERENCE",reference_error=str(exc))
                else:row.update(external_comparison_status="NOT_EVALUATED_OBLIQUE_PIN",opensees_scope="global MPC cannot represent oblique universal pin")
            else:row.update(external_comparison_status="NOT_EVALUATED_NATIVE_HOLD")
            rows.append(row);(dest/"receipt.json").write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
    (out/"receipt.json").write_text(json.dumps({"engineering_qualified":False,"cases":rows},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);run(p.parse_args().out)
