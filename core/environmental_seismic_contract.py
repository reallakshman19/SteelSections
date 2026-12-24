"""Independent custody and physical reconciliation of project-input static inertia.
No hazard, dynamic/modal, code combination or solver method implemented here.
"""
from __future__ import annotations
import re,math
from core.bs_sections import BS_SECTIONS
from core.environmental_external_contract import external_pair_permits
from core.environmental_wind_contract import num,text,vector,sub,add,mul,cross,norm,close,closev,equal,member_snapshot,ACTIONS,BASIS

META="environmental_seismic_receipts"
SCHEMA="steel-sections/project-static-inertia/v1"
MASS_SCHEMA="steel-sections/seismic-mass-register/v1"
DIRECTIONS={"+X":[1,0,0],"-X":[-1,0,0],"+Y":[0,1,0],"-Y":[0,-1,0],"+Z":[0,0,1],"-Z":[0,0,-1]}
POINTS={"PIPE_DRY","PIPE_CONTENTS","INSULATION","EQUIPMENT","OTHER_ATTACHED"}


def check(ok,msg):
    if not ok:raise ValueError(msg)


def mass_sources(raw,register):
    check(isinstance(register,dict) and register.get("schema")==MASS_SCHEMA and text(register.get("operating_state")) and text(register.get("review_note")) and register.get("exclusions_reviewed") is True,"unreviewed physical mass register/state/exclusions")
    members={m["id"]:m for m in raw.get("members",[])}
    ports={p["id"]:p for p in raw.get("joint_ports",[])}
    check(len(members)==len(raw.get("members",[])) and len(ports)==len(raw.get("joint_ports",[])),"ambiguous model member or port IDs")
    custom={s.get("name") for s in raw.get("custom_sections",[]) if isinstance(s,dict)}
    published=(raw.get("metadata") or {}).get("published_section_bindings") or {}
    sources=register.get("sources")
    check(isinstance(sources,(list,tuple)) and sources,"no mass sources")
    total=0.;ids=set();steel_ids=set();values=[]
    for s in sources:
        sid=s["source_id"];cat=s["category"];typ=s["target_type"];tid=s["target_id"]
        check(text(sid) and sid not in ids,"duplicate/invalid physical mass source")
        ids.add(sid)
        if cat=="STEEL_CATALOGUE":
            check(typ=="member" and tid in members and sid=="STEEL:"+tid and tid not in steel_ids,"duplicate/invalid steel mass")
            steel_ids.add(tid);m=members[tid];snap=member_snapshot(m);name=m["section"]
            check(m.get("role")!="sleeper" and equal(s["snapshot"],snap) and name in BS_SECTIONS and name not in custom and name not in published,"stale or unsupported steel mass geometry/catalogue")
            sec=BS_SECTIONS[name];L=norm(sub(snap["b"],snap["a"]));mass=sec.mass_kg_m*L
            check(L>0 and mass>0 and close(s["length_m"],L) and equal(s["section"].get("name"),name) and s["section"].get("source")==sec.source and close(s["section"].get("mass_kg_m"),sec.mass_kg_m),"steel mass catalogue or length mismatch")
            xyz=mul(add(snap["a"],snap["b"]),.5);offset=[0,0,0];station=None
        else:
            check(re.fullmatch(r"ATT:[A-Za-z0-9_.:-]{1,80}",sid) is not None and cat in POINTS and text(s.get("source_ref")) and vector(s.get("offset_xyz_m")),"invalid attached mass source/reference/offset")
            original=s["original_mass"];unit=s["original_unit"];station=s["station_ratio"]
            check(num(original) and original>0 and unit in ("kg","t"),"invalid original mass/unit")
            mass=original*(1000 if unit=="t" else 1);offset=s["offset_xyz_m"]
            if typ=="member":
                check(tid in members and members[tid].get("role")!="sleeper" and num(station) and 0<=station<=1,"invalid attached mass member/station")
                snap=member_snapshot(members[tid]);check(norm(sub(snap["b"],snap["a"]))>0,"zero attachment member length")
                xyz=add(snap["a"],mul(sub(snap["b"],snap["a"]),station))
            elif typ=="port":
                check(tid in ports and station is None and vector(ports[tid]["xyz_m"]),"invalid attached mass port")
                xyz=ports[tid]["xyz_m"];snap={"id":tid,"xyz_m":xyz}
            else:raise ValueError("unsupported mass target")
            check(equal(s["target_snapshot"],snap) and closev(s["target_xyz_m"],xyz),"stale attached mass datum")
        check(num(mass) and mass>0 and close(s["mass_kg"],mass),"mass does not reconcile with physical source")
        total+=mass;values.append((s,mass,xyz,offset,station))
    check(equal(register.get("excluded_member_ids"),sorted(set(members)-steel_ids)) and close(register.get("total_mass_kg"),total) and total>0,"mass census/exclusions/total differ")
    return values


def environmental_seismic_errors(raw,*,require_combinations=True):
    if not isinstance(raw,dict):return []
    meta=raw.get("metadata") or {};loads=raw.get("interface_loads") or []
    if not isinstance(meta,dict) or not isinstance(loads,(list,tuple)):return ["Environmental seismic HOLD: malformed metadata/actions"]
    receipts=meta.get(META,[])
    active=[l for l in loads if isinstance(l,dict) and (l.get("interface_kind")=="environmental_seismic" or str(l.get("id","")).startswith("ENVS_") or any(str(k).startswith("ENVS_") for k in (l.get("actions_by_case") if isinstance(l.get("actions_by_case"),dict) else {})))]
    if not receipts and not active:return [] if isinstance(receipts,(list,tuple)) else ["Environmental seismic HOLD: malformed receipt ledger"]
    try:
        check(isinstance(receipts,(list,tuple)) and receipts,"missing reviewed receipt ledger")
        check(meta.get("analysis_method","linear")=="linear","project static inertia witness is linear only")
        by_id={l["id"]:l for l in loads if isinstance(l,dict) and "id" in l};check(len(by_id)==len(loads),"ambiguous action IDs")
        basis=meta.get("environmental_load_basis");check(isinstance(basis,dict) and basis.get("schema")==BASIS and basis.get("registry_revision")=="WS01-R1" and basis.get("profile_id")=="PROJECT_INPUT","missing/unqualified acceleration basis")
        check(basis.get("project_id")==raw.get("project_id") and basis.get("resistance_basis")==raw.get("code_basis") and basis.get("structure_class") in ("SELF_FOUNDED_RACK","BUILDING_SUPPORTED","EQUIPMENT_FRAME"),"stale basis or classification")
        check(all(text(basis.get(k)) for k in ("edition","jurisdiction","amendments","authority_ref")) and (basis.get("review") or {}).get("confirmed") is True and text((basis.get("review") or {}).get("note")),"unreviewed authority")
        hazard=basis.get("seismic") or {};level=hazard.get("load_level");check(hazard.get("mode")=="APPROVED_INPUT" and num(hazard.get("value")) and hazard["value"]>=0 and hazard.get("unit") in ("g","m/s²") and level in ("SERVICE","STRENGTH","CHARACTERISTIC","PROJECT_DEFINED") and text(hazard.get("source_ref")),"invalid reviewed acceleration/source")
        gravity=(raw.get("analysis") or {}).get("gravity_m_s2") if hazard["unit"]=="g" else None
        check(gravity is None and hazard["unit"]=="m/s²" or num(gravity) and gravity>0,"unreviewed gravity conversion")
        accel=hazard["value"]*(gravity if gravity is not None else 1);check(num(accel) and (accel!=0 or hazard["value"]==0),"unrepresentable acceleration")
        retired=meta.get("environmental_seismic_removals",[]);check(isinstance(retired,(list,tuple)) and all(isinstance(r,dict) and text(r.get("batch_id")) and text(r.get("reason")) for r in retired),"malformed retired ledger")
        retired_ids={r["batch_id"] for r in retired};batches=set();directions=set();covered=set();cases={};common=None
        for r in receipts:
            batch=r.get("batch_id");check(r.get("schema")==SCHEMA and isinstance(batch,str) and re.fullmatch(r"[A-Za-z0-9_]{1,32}",batch) is not None and batch not in batches and batch not in retired_ids,"invalid/duplicate/reused seismic batch");batches.add(batch)
            case="ENVS_"+batch;check(r.get("case_name")==case and equal(r.get("basis_snapshot"),basis),"stale case/basis")
            i=r["inputs"];d=i["direction"];n=i["panel_count"];check(d in DIRECTIONS and d not in directions and text(i.get("axis_source")) and text(i.get("review_note")) and i.get("confirmed_static") is True and type(n) is int and 1<=n<=8,"missing explicit direction/authority/linear scope or duplicate direction");directions.add(d)
            check(close(i["acceleration_m_s2"],accel) and (i["gravity_conversion_m_s2"] is None if gravity is None else close(i["gravity_conversion_m_s2"],gravity)),"acceleration or gravity conversion differs")
            register=r["mass_register"];check(common is None or equal(common,register),"directional mass registers/operating state differ");common=register
            mass_rows=mass_sources(raw,register);rows=r["generated_rows"];alloc=r["allocations"]
            check(isinstance(rows,(list,tuple)) and 0<len(rows)<=10000 and isinstance(alloc,(list,tuple)) and len(alloc)==len(mass_rows),"invalid or incomplete generated action rows")
            F=[0.,0.,0.];M=[0.,0.,0.];idx=0
            for k,(s,mass,xyz,offset,station) in enumerate(mass_rows,1):
                force=mul(DIRECTIONS[d],mass*accel/1000);moment=cross(offset,force);moment0=cross(add(xyz,offset),force)
                check(vector(force) and vector(moment) and vector(moment0) and (accel==0 or any(force)),"unrepresentable static inertia resultant")
                a=alloc[k-1];check(a.get("source_id")==s["source_id"] and closev(a.get("force_kN"),force) and closev(a.get("moment_at_target_kNm"),moment) and closev(a.get("moment_origin_kNm"),moment0),"signed source inertia resultant differs")
                F=add(F,force);M=add(M,moment0);ids=[]
                steel=s["category"]=="STEEL_CATALOGUE";stations=[((p+.5+q/2)/n,1/(2*n)) for p in range(n) for q in (-1/math.sqrt(3),1/math.sqrt(3))] if steel else [(station,1.)]
                for j,(t,weight) in enumerate(stations,1):
                    rr=rows[idx];idx+=1;lid=case+"_"+str(k)+"_"+str(j);ids.append(lid)
                    check(lid not in covered and rr.get("id")==lid and lid in by_id and equal(rr,by_id[lid]),"missing, duplicated or edited action");covered.add(lid)
                    pos=add(s["snapshot"]["a"],mul(sub(s["snapshot"]["b"],s["snapshot"]["a"]),t)) if steel else xyz
                    check(rr.get("interface_kind")=="environmental_seismic" and rr.get("target_type")==s["target_type"] and rr.get("target_id")==s["target_id"] and rr.get("action_reference")=="target" and rr.get("friction_mu") is None and closev(rr.get("eccentricity_xyz_m"),[0,0,0]) and closev(rr.get("xyz_m"),pos) and (rr.get("station_ratio") is None if t is None else close(rr.get("station_ratio"),t)),"static mass action/target/transport mismatch")
                    ac=rr["actions_by_case"];want=mul(force,weight)+mul(moment,weight)
                    check(set(ac)=={case} and set(ac[case])==set(ACTIONS) and all(close(ac[case][c],v) for c,v in zip(ACTIONS,want)),"generated six-component inertia action differs")
                check(equal(a["load_ids"],ids),"mass load ID register differs")
            check(idx==len(rows) and closev(r["total_force_kN"],F) and closev(r["total_moment_origin_kNm"],M),"static inertia batch total differs")
            check(r.get("analysis_scope")=="PROJECT_INPUT_EQUIVALENT_STATIC_INERTIA_ONLY" and r.get("qualification")=="NOT_CODE_QUALIFIED","invalid qualification/scope claim")
            cases[case]=level
        check({l["id"] for l in active}==covered,"unreviewed/copy seismic action")
        if require_combinations:
            combos=raw.get("load_combinations");check(isinstance(combos,dict) and set(combos)=={"ULS","SLS"} and all(bool(g) for g in combos.values()),"review explicit combinations for every inertia case")
            coverage={k:set() for k in cases}
            for group,by in combos.items():
                for factors in by.values():
                    selected=[k for k in cases if num(factors.get(k)) and factors[k]!=0]
                    check(len(selected)<=1,"directional seismic combination method not qualified")
                    if selected:
                        c=selected[0];factor=factors[c];check(factor>0,"direction already signed; use positive reviewed factor")
                        check(not any(str(k).startswith(("PCD_","ENVW_")) and num(v) and v!=0 for k,v in factors.items()),"pipe transfer or wind-plus-seismic requires separate reviewed combination gate")
                        check(not any(str(k).startswith("ENVR_") and num(v) and v!=0 and not external_pair_permits(raw,k,c,factors) for k,v in factors.items()),"external support actions plus steel inertia require reviewed exact pairing")
                        check(cases[c]!="SERVICE" or group=="SLS","service input cannot be ULS")
                        check(cases[c]!="STRENGTH" or group=="ULS" and factor==1,"strength input requires unity ULS, no SLS")
                        coverage[c].add(group)
            for c,lev in cases.items():
                needed={"SLS"} if lev=="SERVICE" else {"ULS"} if lev=="STRENGTH" else {"ULS","SLS"}
                check(needed<=coverage[c],"generated inertia case omitted from combinations")
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,ZeroDivisionError) as exc:
        return ["Environmental seismic HOLD: "+str(exc)]
    return []
