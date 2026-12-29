"""Explicit one-way transfer of current solved frame support actions to an independent sleeper.

Do not infer a shared FE node or feed soil stiffness back to the frame. Named
concurrent reactions are already factored; action reversal and datum transport
occur exactly once. A stale/ambiguous physical link is withheld, not guessed.
"""
from __future__ import annotations
from dataclasses import asdict
import math
import numpy as np
from core.workbench_sleeper import sleeper_screen
from core.workbench_schema import InterfaceLoad
from core.analysis_settings import action_case_coverage

SCHEMA="steel-sections/sleeper-reaction-transfer/v2"
KEYS=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
ACTIONS=("FX","FY","FZ","MX","MY","MZ")

def _vec(v):
    if not isinstance(v,(list,tuple)) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v):raise ValueError("Invalid explicit XYZ datum")
    return [float(x) for x in v]

def geometry_snapshot(model,s):
    if s.sleeper_type!="ground_winkler_rc" or s.coupled_tie_ids or s.foundation_ids:
        raise ValueError("Only separately seated ground Winkler RC sleeper is within this one-way review; coupled ties/other foundations withheld")
    a,b=np.array(_vec(s.p1_xyz_m)),np.array(_vec(s.p2_xyz_m));d=b-a;L=float(np.linalg.norm(d))
    if not L>0 or abs(d[1])>1e-6 or not math.isfinite(s.width_m) or not math.isfinite(s.depth_m) or s.width_m<=0 or s.depth_m<=0:raise ValueError("Explicit horizontal sleeper geometry required")
    linked=sorted((sp for sp in model.supports if sp.sleeper_id==s.id),key=lambda sp:sp.id)
    if not linked:raise ValueError("No exact support ID linked to this sleeper")
    rows=[]
    for sp in linked:
        if sp.foundation_id is not None or sp.orientation!="floor_post":raise ValueError("Competing foundation or non-floor support path unqualified")
        if sum(x.port_id==sp.port_id for x in model.supports)!=1:raise ValueError("Support port has ambiguous aggregated frame reaction")
        pts=[p for p in model.joint_ports if p.id==sp.port_id]
        xyz=np.array(_vec(sp.xyz_m))
        if len(pts)!=1 or np.linalg.norm(xyz-np.array(_vec(pts[0].xyz_m)))>1e-6:raise ValueError("Support and exact frame port datums differ")
        t=float((xyz-a)@d/(L*L));seat=a+t*d;offset=xyz-seat
        if not 0<=t<=1 or math.hypot(offset[0],offset[2])>s.width_m/2+1e-6 or abs(offset[1])>s.depth_m+1e-6:raise ValueError(f"Support {sp.id} is outside the declared physical sleeper seat envelope")
        rows.append({"support_id":sp.id,"port_id":sp.port_id,"source_xyz_m":xyz.tolist(),"station_ratio":t,"target_xyz_m":seat.tolist(),"offset_xyz_m":offset.tolist(),"restraint_6dof":list(sp.restraint_6dof),"spring_stiffness_6dof":sp.spring_stiffness_6dof or None})
    return {"sleeper_id":s.id,"p1_xyz_m":a.tolist(),"p2_xyz_m":b.tolist(),"width_m":s.width_m,"depth_m":s.depth_m,"supports":rows}

def direct_load_snapshot(model,s):
    rows=[]
    for l in sorted((l for l in model.interface_loads if l.target_type=="sleeper" and l.target_id==s.id),key=lambda l:l.id):
        row=asdict(l);row["xyz_m"]=list(row["xyz_m"]);row["eccentricity_xyz_m"]=list(row["eccentricity_xyz_m"]);rows.append(row)
    if len({r["id"] for r in rows})!=len(rows):raise ValueError("Ambiguous direct sleeper load IDs")
    return rows


def transfer_review_snapshot(model,s):
    return {**geometry_snapshot(model,s),"direct_loads":direct_load_snapshot(model,s)}


def _equal(x,y):
    if isinstance(x,bool) or isinstance(y,bool):return type(x)==type(y) and x==y
    if isinstance(x,(int,float)) and isinstance(y,(int,float)):return math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-10)
    if isinstance(x,dict) and isinstance(y,dict):return x.keys()==y.keys() and all(_equal(x[k],y[k]) for k in x)
    if isinstance(x,(list,tuple)) and isinstance(y,(list,tuple)):return len(x)==len(y) and all(_equal(a,b) for a,b in zip(x,y))
    return x==y

def assess_linked_sleeper(model,s,reactions,uls,sls,sections,equilibrium, *, soil_solve=None):
    """Return one-way current case receipt + bounded independent component screen."""
    def held(reason,rows=None):return {"status":"NOT_EVALUATED","code_basis":model.code_basis,"reason":reason,"reaction_transfer":{"status":"HOLD","scope":"ONE_WAY_NO_FRAME_FEEDBACK","cases":rows or []},"cases":{}}
    records=model.metadata.get("sleeper_reaction_transfer_reviews",{})
    rec=records.get(s.id) if isinstance(records,dict) else None
    if not isinstance(rec,dict) or rec.get("schema")!=SCHEMA or rec.get("confirmed") is not True or rec.get("direct_loads_distinct") is not True or not isinstance(rec.get("source"),str) or not rec["source"].strip():return held("Explicit support-to-sleeper datum/reaction transfer review required; linked frame reactions not transferred")
    try:snapshot=transfer_review_snapshot(model,s)
    except ValueError as e:return held(str(e))
    recorded=rec.get("snapshot")
    if not isinstance(recorded,dict) or snapshot["direct_loads"]!=recorded.get("direct_loads"):return held("Direct sleeper load register changed; review that these loads are distinct from frame reactions again")
    if not _equal(snapshot,recorded):return held("Sleeper/support geometry or restraint changed; review transfer again")
    if model.code_basis not in ("BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992"):return held("Current linked sleeper screen qualified only as bounded BS/EN review; no US concrete check or soil coupling inferred")
    direct=[l for l in model.interface_loads if l.target_type=="sleeper" and l.target_id==s.id]
    original_cases={c for l in (*model.interface_loads,*model.member_line_loads) for c in l.actions_by_case}|{c for group in (uls,sls) for by in group.values() for c in by}
    group_copy={"ULS":{n:dict(v) for n,v in uls.items()},"SLS":{n:dict(v) for n,v in sls.items()}}
    cases=[];by_support={r["support_id"]:{} for r in snapshot["supports"]};names=set();counter=0
    try:
        for group,by in group_copy.items():
            for combo,factors in by.items():
                if combo in names:raise ValueError("Ambiguous duplicate named solved combination")
                names.add(combo);eq=(equilibrium or {}).get(combo,{})
                if eq.get("status")!="PASS":raise ValueError(f"Frame equilibrium not PASS for named case {combo}")
                while True:
                    counter+=1;token=f"__SLEEPER_TRANSFER_{counter}__"
                    if token not in original_cases and token not in factors:break
                factors[token]=1.0
                for r in snapshot["supports"]:
                    source=reactions.get(r["port_id"],{});act=source.get(group+"_combos",{}).get(combo,{})
                    if source.get("action_basis")!="support_on_structure" or any(type(act.get(k)) not in (int,float) or not math.isfinite(act[k]) for k in KEYS):raise ValueError(f"Current complete concurrent frame action unavailable: {r['support_id']} / {combo}")
                    w=-np.array([act[k] for k in KEYS],float);F=w[:3];M=w[3:]+np.cross(np.array(r["offset_xyz_m"]),F);target=np.r_[F,M];a=dict(zip(ACTIONS,target.tolist()));by_support[r["support_id"]][token]=a
                    origin_old=w[3:]+np.cross(np.array(r["source_xyz_m"]),F);origin_new=M+np.cross(np.array(r["target_xyz_m"]),F)
                    residual=float(np.max(abs(origin_old-origin_new)))
                    if residual>1e-8*max(1.,float(np.max(abs(origin_old)))):raise ValueError("Transferred moment about common datum did not close")
                    cases.append({"group":group,"combo_id":combo,"support_id":r["support_id"],"port_id":r["port_id"],"source_support_on_structure":{k:act[k] for k in KEYS},"structure_on_support_at_source":dict(zip(ACTIONS,w.tolist())),"sleeper_action_at_target":a,"source_xyz_m":r["source_xyz_m"],"target_xyz_m":r["target_xyz_m"],"offset_xyz_m":r["offset_xyz_m"],"station_ratio":r["station_ratio"],"moment_transport_residual_knm":residual,"equilibrium_status":"PASS","already_factored_unity_internal":True})
    except (ValueError,TypeError,KeyError,AttributeError) as e:return held(str(e),cases)
    # The existing sleeper function consumes original direct loads plus per-case
    # transfer tokens at unity. Original D/H factors for sleeper self-weight stay intact.
    synthetic=[InterfaceLoad(id="_XFER_"+r["support_id"],label="Reviewed current frame support transfer",target_type="sleeper",target_id=s.id,xyz_m=tuple(r["target_xyz_m"]),station_ratio=r["station_ratio"],interface_kind="anchor",actions_by_case=by_support[r["support_id"]],action_reference="target") for r in snapshot["supports"]]
    result=sleeper_screen(s,direct+synthetic,group_copy["ULS"],group_copy["SLS"],sections,model.analysis,coupled=False,include_self_weight=model.metadata.get("include_self_weight",True),code_basis=model.code_basis,grade=model.grade,soil_solve=soil_solve)
    coverage=action_case_coverage(model,uls,sls)
    diagnostic=coverage.get("design_basis_status","").startswith("HOLD_")
    result["reaction_transfer"]={"status":"REPORTED_DIAGNOSTIC_LOAD_BASIS" if diagnostic else "REPORTED_ONE_WAY_REVIEW_ONLY","scope":"ONE_WAY_NO_FRAME_FEEDBACK","source":rec["source"],"snapshot":snapshot,"cases":cases,"direct_load_count":len(direct),"load_basis_status":coverage["design_basis_status"],"warning":"Current support-on-structure reaction reversed and transported to exact sleeper datum; already factored named vectors, no soil flexibility feedback, no concurrent envelope substitution. Lateral/torsion/physical anchorage are separately held."}
    result["basis"]="Explicit one-way linked frame reaction transfer, independent sleeper soil/contact screen; no coupled frame stiffness or construction approval. "+result.get("basis","")
    if diagnostic and result.get("status")!="FAIL":result["status"]="NOT_EVALUATED"
    return result
