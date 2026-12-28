"""Independent raw/typed validator for the bounded project-input side wind representation.
No numerical solver changes; reject stale/unreconciled environmental actions before solve.
"""
from __future__ import annotations
import math,re
from core.bs_sections import BS_SECTIONS
from core.environmental_external_contract import external_pair_permits

META="environmental_wind_receipts"
SCHEMA="steel-sections/project-wind-side-action/v1"
BASIS="steel-sections/environmental-load-basis/v1"
ACTIONS=("FX","FY","FZ","MX","MY","MZ")

def num(x):return type(x) in (int,float) and math.isfinite(x)
def text(x):return isinstance(x,str) and bool(x.strip())
def vector(v):return isinstance(v,(tuple,list)) and len(v)==3 and all(num(x) for x in v)
def sub(a,b):return [x-y for x,y in zip(a,b)]
def add(a,b):return [x+y for x,y in zip(a,b)]
def mul(a,k):return [x*k for x in a]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def norm(v):return math.hypot(*v)
def unit(v):
    n=norm(v)
    if n<=1e-12:raise ValueError("unverified section axes")
    return mul(v,1/n)
def close(a,b):return num(a) and num(b) and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-10)
def closev(a,b):return vector(a) and vector(b) and all(close(x,y) for x,y in zip(a,b))
def equal(a,b):
    if isinstance(a,dict) or isinstance(b,dict):
        return isinstance(a,dict) and isinstance(b,dict) and set(a)==set(b) and all(equal(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)) or isinstance(b,(list,tuple)):
        return isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)) and len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
    if isinstance(a,bool) or isinstance(b,bool):return type(a) is type(b) and a==b
    return a==b
def member_snapshot(m):
    return {"id":m["id"],"ni_port":m["ni_port"],"nj_port":m["nj_port"],"section":m["section"],"role":m["role"],"physical_span_id":m.get("physical_span_id"),
            "a":[m[k+"i_m"] for k in "xyz"],"b":[m[k+"j_m"] for k in "xyz"],"rotation_deg":m["rotation_deg"],"rotated_90":m["rotated_90"]}
def projection(s,section,direction,envelope,*,banded=False):
    a,b=s["a"],s["b"]
    if not vector(a) or not vector(b) or not num(s["rotation_deg"]) or type(s["rotated_90"]) is not bool:raise ValueError("unverified geometry/rotation")
    d=sub(b,a);L=norm(d);x=unit(d)
    # Hold near-vertical or near-horizontal ambiguity as the browser axis
    # guard does; no guessed physical orientation.
    vertical=math.isclose(a[0],b[0],rel_tol=1e-9,abs_tol=0) and math.isclose(a[2],b[2],rel_tol=1e-9,abs_tol=0)
    horizontal=math.isclose(a[1],b[1],rel_tol=1e-9,abs_tol=0)
    if (vertical and (d[0]!=0 or d[2]!=0)) or (not vertical and horizontal and d[1]!=0) or (not vertical and math.hypot(d[0],d[2])/L<=1e-12):raise ValueError("ambiguous section axes")
    h=math.hypot(x[0],x[2])
    if h<=1e-12:
        z=unit(sub([0,0,1],mul(x,x[2])))
    else:z=[-x[2]/h,0,x[0]/h]
    y0=unit(cross(z,x));z0=cross(x,y0)
    rad=math.radians(s["rotation_deg"]);y=add(mul(y0,math.cos(rad)),mul(z0,math.sin(rad)));z=add(mul(y0,-math.sin(rad)),mul(z0,math.cos(rad)))
    side=cross(x,direction);sine=norm(side);w=0
    if section.section_type=="CHS":method="CIRCULAR_OUTER_SIDE";w=section.D
    else:
        if section.section_type in ("SHS","RHS"):method="RECTANGULAR_OUTER_SIDE"
        elif (section.section_type in ("UB","UC") or banded and section.section_type=="PFC") and envelope is True:method="REVIEWED_BOUNDING_ENVELOPE_SIDE"
        elif banded and section.section_type=="EA":method="ANGLE_OUTER_SIDE"
        else:raise ValueError("unsupported section projection")
        depth,width=(section.B,section.D) if s["rotated_90"] else (section.D,section.B)
        if sine>1e-12:
            n=mul(side,1/sine);ny,nz=dot(n,y),dot(n,z)
            if method == "ANGLE_OUTER_SIDE":
                if s["rotated_90"]:
                    ny,nz=nz,-ny
                t=section.t
                offsets=[(ny*(u+v)+nz*(v-u))/math.sqrt(2) for u,v in ((0,0),(depth,0),(depth,t),(t,t),(t,width),(0,width))]
                w=max(offsets)-min(offsets)
            else:
                w=depth*abs(ny)+width*abs(nz)
    area=0 if sine<=1e-12 else L*sine*w
    return L,sine,w,area,method

def environmental_wind_errors(raw,*,require_combinations=True):
    errors=[]
    def check(ok,msg):
        if not ok:raise ValueError(msg)
    if not isinstance(raw,dict):return errors
    meta=raw.get("metadata") or {};loads=raw.get("interface_loads") or []
    if not isinstance(meta,dict) or not isinstance(loads,(list,tuple)):return ["Environmental wind: malformed metadata/actions"]
    receipts=meta.get(META,[])
    env=[l for l in loads if isinstance(l,dict) and (l.get("interface_kind")=="environmental" or str(l.get("id","")).startswith("ENVW_") or any(str(k).startswith("ENVW_") for k in (l.get("actions_by_case") if isinstance(l.get("actions_by_case"),dict) else {})))]
    if not receipts and not env:return [] if isinstance(receipts,(list,tuple)) else ["Environmental wind: invalid receipt ledger"]
    try:
        check(isinstance(receipts,(list,tuple)) and len(receipts)>0,"missing reviewed receipt ledger")
        check(meta.get("analysis_method","linear")=="linear","P2 wind point-action witness is linear only")
        by_id={l["id"]:l for l in loads if isinstance(l,dict) and "id" in l}
        check(len(by_id)==len(loads),"ambiguous load IDs")
        members={m["id"]:m for m in raw.get("members",[])};check(len(members)==len(raw.get("members",[])),"ambiguous member IDs")
        custom={s.get("name") for s in raw.get("custom_sections",[]) if isinstance(s,dict)}
        covered=set();cases={};batch_ids=set();basis=meta.get("environmental_load_basis")
        retired=meta.get("environmental_wind_removals",[])
        check(isinstance(retired,(list,tuple)) and all(isinstance(r,dict) and text(r.get("batch_id")) and text(r.get("reason")) for r in retired),"malformed retired receipt register")
        retired_ids={x["batch_id"] for x in retired}
        check(isinstance(basis,dict) and basis.get("schema")==BASIS and basis.get("registry_revision")=="WS01-R1" and basis.get("profile_id")=="PROJECT_INPUT","unqualified or missing project wind basis")
        check(basis.get("project_id")==raw.get("project_id") and basis.get("resistance_basis")==raw.get("code_basis"),"stale project/resistance basis")
        check(basis.get("structure_class") in ("SELF_FOUNDED_RACK","BUILDING_SUPPORTED","EQUIPMENT_FRAME"),"unverified structure classification")
        check(all(text(basis.get(k)) for k in ("edition","jurisdiction","amendments","authority_ref")) and (basis.get("review") or {}).get("confirmed") is True and text((basis.get("review") or {}).get("note")),"unreviewed authority record")
        wind=basis.get("wind") or {};level=wind.get("load_level")
        check(wind.get("mode")=="APPROVED_INPUT" and num(wind.get("value")) and wind["value"]>=0 and wind.get("unit") in ("Pa","kPa") and level in ("SERVICE","CHARACTERISTIC","STRENGTH","PROJECT_DEFINED") and text(wind.get("source_ref")),"invalid reviewed pressure/source")
        pressure=wind["value"]/1000 if wind["unit"]=="Pa" else wind["value"]
        check(pressure!=0 or wind["value"]==0,"pressure underflow")
        for r in receipts:
            check(isinstance(r,dict) and r.get("schema")==SCHEMA,"unknown wind receipt version")
            batch=r.get("batch_id");check(isinstance(batch,str) and re.fullmatch(r"[A-Za-z0-9_]{1,32}",batch) and batch not in batch_ids and batch not in retired_ids,"duplicate/reused/invalid generated batch")
            batch_ids.add(batch);case="ENVW_"+batch
            check(r.get("case_name")==case and equal(r.get("basis_snapshot"),basis),"stale basis/case identity")
            i=r["inputs"];az=i["azimuth_deg"];coef=i["force_coefficient"];exp=i["exposure_multiplier"];shield=i["shielding_multiplier"];n=i["panel_count"]
            check(num(az) and 0<=az<360 and num(coef) and coef>0 and num(exp) and exp>=0 and num(shield) and 0<=shield<=1 and type(n) is int and 1<=n<=8,"invalid declared wind inputs")
            check(close(i["pressure_kPa"],pressure) and i["side_only_confirmed"] is True and type(i["open_envelope_reviewed"]) is bool and text(i["review_note"]),"source pressure/side-only review mismatch")
            d=[math.cos(math.radians(az)),0,math.sin(math.radians(az))];d=[0 if abs(v)<1e-15 else v for v in d]
            rows=r["generated_rows"];selected=r["members"];check(isinstance(rows,(list,tuple)) and isinstance(selected,(list,tuple)) and selected and len(rows)==2*n*len(selected),"incomplete generated receipt rows")
            F=[0.,0.,0.];M=[0.,0.,0.];seen_members=set();ri=0
            overrides=i.get("member_exposure_overrides")
            check(isinstance(overrides,dict) and all(isinstance(v,dict) and num(v.get("multiplier")) and v["multiplier"]>=0 and text(v.get("source_ref")) for v in overrides.values()),"invalid pressure-zone override/source")
            for idx,rec in enumerate(selected,1):
                snap=rec["snapshot"];mid=snap["id"];check(mid in members and mid not in seen_members,"invalid/duplicate selected member")
                seen_members.add(mid);m=members[mid];check(equal(snap,member_snapshot(m)) and m.get("role")!="sleeper","member geometry/section stale")
                name=m["section"];check(name in BS_SECTIONS and name not in custom and name not in (meta.get("published_section_bindings") or {}),"section not in exact repository catalogue or overridden")
                sec=BS_SECTIONS[name];sr=rec["section"]
                check(sr.get("name")==name and sr.get("section_type")==sec.section_type and sr.get("source")==sec.source and close(sr.get("D"),sec.D) and close(sr.get("B"),sec.B),"section provenance mismatch")
                L,sine,w,area,method=projection(snap,sec,d,i["open_envelope_reviewed"])
                check(all(close(rec.get(k),z) for k,z in (("length_m",L),("side_sine",sine),("projected_width_m",w),("projected_area_m2",area))) and rec.get("method")==method and rec.get("end_face_excluded") is True and closev(rec.get("direction"),d),"projected area/orientation differs")
                applied_exp=overrides[mid]["multiplier"] if mid in overrides else exp
                check(close(rec.get("applied_exposure_multiplier"),applied_exp) and rec.get("exposure_source")==(overrides[mid]["source_ref"] if mid in overrides else "Batch reviewed multiplier"),"member pressure-zone receipt differs")
                force=mul(d,pressure*coef*applied_exp*shield*area);moment=cross(mul(add(snap["a"],snap["b"]),.5),force)
                check(closev(rec["total_force_kN"],force) and closev(rec["total_moment_origin_kNm"],moment),"reviewed resultant differs")
                ids=[]
                for j in range(n):
                    for q in (-1/math.sqrt(3),1/math.sqrt(3)):
                        t=(j+.5+q/2)/n;rr=rows[ri];ri+=1;load_id="ENVW_"+batch+"_"+str(idx)+"_"+str(len(ids)+1);ids.append(load_id)
                        check(load_id not in covered and rr.get("id")==load_id and load_id in by_id and equal(rr,by_id[load_id]),"missing/duplicate/edited generated load")
                        covered.add(load_id);xyz=add(snap["a"],mul(sub(snap["b"],snap["a"]),t));f=mul(force,1/(2*n))
                        check(rr.get("target_type")=="member" and rr.get("target_id")==mid and rr.get("interface_kind")=="environmental" and rr.get("action_reference")=="target" and rr.get("friction_mu") is None and closev(rr.get("eccentricity_xyz_m"),[0,0,0]) and close(rr.get("station_ratio"),t) and closev(rr.get("xyz_m"),xyz),"generated target/datum differs")
                        actions=rr.get("actions_by_case");check(isinstance(actions,dict) and set(actions)=={case} and set(actions[case])==set(ACTIONS) and all(close(actions[case][k],v) for k,v in zip(ACTIONS,f+[0,0,0])),"generated six-component action differs")
                check(equal(rec.get("load_ids"),ids),"source load ID register differs")
                F=add(F,force);M=add(M,moment)
            check(set(overrides)<=seen_members,"pressure-zone override has no selected member")
            check(closev(r.get("total_force_kN"),F) and closev(r.get("total_moment_origin_kNm"),M),"batch resultant differs")
            cases[case]=level
        check({l["id"] for l in env}==covered,"unreviewed/duplicated environmental action or reserved case")
        if require_combinations:
            combos=raw.get("load_combinations");check(isinstance(combos,dict) and set(combos)=={"ULS","SLS"} and all(bool(g) for g in combos.values()),"review explicit combinations; no generated case may be omitted")
            coverage={k:set() for k in cases}
            for g,by in combos.items():
                for name,factors in by.items():
                    selected=[k for k in cases if num(factors.get(k)) and factors[k]!=0]
                    check(len(selected)<=1,"different wind directions must not be summed")
                    if selected:
                        case=selected[0];factor=factors[case];check(factor>0,"wind direction already signed; use positive reviewed factor")
                        check(not any(str(k).startswith("PCD_") and num(v) and v!=0 for k,v in factors.items()),"pipe reaction plus direct wind requires separate reviewed transfer gate")
                        check(not any(str(k).startswith("ENVR_") and num(v) and v!=0 and not external_pair_permits(raw,k,case,factors) for k,v in factors.items()),"external support actions plus steel wind require reviewed exact pairing")
                        coverage[case].add(g)
                        check(cases[case]!="SERVICE" or g=="SLS","service pressure must not be applied as ULS without approved conversion")
                        check(cases[case]!="STRENGTH" or g=="ULS" and factor==1,"strength pressure requires unity ULS factor, not SLS")
            for case,level in cases.items():
                required={"SLS"} if level=="SERVICE" else {"ULS"} if level=="STRENGTH" else {"ULS","SLS"}
                check(required<=coverage[case],"generated wind case omitted from reviewed combinations")
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,ZeroDivisionError) as exc:
        errors.append("Environmental wind HOLD: "+str(exc))
    return errors
