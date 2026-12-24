"""Independent reporting check of optional project-input factor review receipts.

An old review can become stale; it does not replace native combination/source
validation or claim a structural/environmental code design. No solver changes.
"""
import math
from core.environmental_external_contract import eq,num,text,near,nearv,ck
META="environmental_combination_reviews"
SCHEMA="steel-sections/project-environmental-factor-review/v1"
def levels(level):return ["SLS"] if level=="SERVICE" else ["ULS"] if level=="STRENGTH" else ["ULS","SLS"]
def actual_scenarios(raw):
    meta=raw.get("metadata") or {};scens={}
    basis=meta.get("environmental_load_basis")
    if basis is not None:ck(basis.get("profile_id")=="PROJECT_INPUT","unqualified code profile")
    for r in meta.get("environmental_wind_receipts",[]):
        c=r["case_name"];b=r["basis_snapshot"]["wind"];scens["direct:"+c]={"hazard":"WIND","direct_case":c,"external_case":None,"load_level":b["load_level"],"scope":"DIRECT_STEEL_ONLY","receipt_id":r["batch_id"],"source_ref":b["source_ref"],"direction_kind":"azimuth","direction_value":r["inputs"]["azimuth_deg"],"event_value":r["inputs"]["pressure_kPa"],"unit":"kPa"}
    for r in meta.get("environmental_seismic_receipts",[]):
        c=r["case_name"];b=r["basis_snapshot"]["seismic"];scens["direct:"+c]={"hazard":"SEISMIC","direct_case":c,"external_case":None,"load_level":b["load_level"],"scope":"DIRECT_REVIEWED_MASS_ONLY","receipt_id":r["batch_id"],"source_ref":b["source_ref"],"direction_kind":"axis","direction_value":r["inputs"]["direction"],"event_value":r["inputs"]["acceleration_m_s2"],"unit":"m/s²"}
    for r in meta.get("environmental_external_receipts",[]):
        for c in r["cases"]:
            name=c["name"];scens["external:"+name]={"hazard":c["hazard"],"direct_case":None,"external_case":name,"load_level":c["load_level"],"scope":"EXTERNAL_SUPPORTED_SYSTEM_ONLY","receipt_id":r["original_source"]["sha256"],"source_ref":c["event_ref"],"direction_kind":"vector","direction_value":c["direction_steel_xyz"],"event_value":c["event_magnitude"],"unit":c["event_unit"]}
    for r in meta.get("environmental_external_pairings",[]):
        ext=r["external_case"];direct=r["direct_case"];a=scens["external:"+ext];d=scens["direct:"+direct]
        ck(a["load_level"]==d["load_level"] and a["hazard"]==d["hazard"],"inconsistent paired case")
        scens["pair:"+ext+"+"+direct]={**d,"external_case":ext,"scope":"REVIEWED_DISJOINT_CONCURRENT_PAIR","receipt_id":r["source_sha256"],"source_ref":r["review_note"]}
    return scens
def matching_scenario(s,actual):
    a=actual.get(s.get("id"));ck(a is not None,"missing actual environmental case")
    for k in ("hazard","direct_case","external_case","load_level","scope","receipt_id","source_ref"):ck(eq(s.get(k),a[k]),"source scenario authority changed")
    event=s["event"].rsplit(" ",1);ck(len(event)==2 and event[1]==a["unit"] and near(float(event[0]),a["event_value"]),"event magnitude changed")
    d=s["direction"];kind=a["direction_kind"];v=a["direction_value"]
    if kind=="axis":ck(d==v,"signed axis changed")
    elif kind=="azimuth":ck(d.startswith("Azimuth ") and d.endswith("°") and near(float(d[8:-1]),v),"wind azimuth changed")
    else:ck(nearv([float(x) for x in d.split(",")],v),"signed source direction changed")
def verify(raw,r):
    try:
        meta=raw.get("metadata") or {}
        ck(r.get("schema")==SCHEMA and r.get("project_id")==raw.get("project_id") and r.get("resistance_basis")==raw.get("code_basis") and r.get("scope")=="PROJECT_REVIEWED_FACTORS_NOT_CODE_GENERATED" and text(r.get("review_note")) and eq(r.get("environmental_basis_snapshot"),meta.get("environmental_load_basis")) and r.get("steel_self_weight") is (meta.get("include_self_weight",True) is not False),"project, source basis or self-weight changed")
        actual=actual_scenarios(raw);scenarios=r["scenarios"];ck(isinstance(scenarios,(tuple,list)) and scenarios and len({s["id"] for s in scenarios})==len(scenarios),"empty or duplicate reviewed scenarios")
        expected={}
        for s in scenarios:
            matching_scenario(s,actual);direct=s.get("direct_case");external=s.get("external_case")
            for g in levels(s["load_level"]):
                name=g+"_ENV_REVIEW_"+(external+"_PLUS_"+direct if external and direct else direct or external)
                ck((g,name) not in expected,"duplicate combination identity")
                expected[g,name]=({"D"} if r["steel_self_weight"] else set())|({direct} if direct else set())|({external} if external else set()),s["load_level"]
        rows={}
        for row in r.get("expected_rows",[]):
            key=row["group"],row["name"];want=expected.get(key);case=row["caseName"];f=row["factor"]
            ck(want and case in want[0] and num(f) and f>0 and (case=="D" or want[1] not in ("SERVICE","STRENGTH") or f==1),"invalid reviewed factor, group or case")
            found=rows.setdefault(key,{});ck(case not in found,"duplicate reviewed factor");found[case]=f
        combos=raw.get("load_combinations") or {}
        for (g,n),(want,_) in expected.items():ck(set(rows.get((g,n),{}))==want and eq(rows[(g,n)],combos.get(g,{}).get(n)),"reviewed combination changed or missing")
        return {"status":"REVIEWED_PROJECT_FACTORS","reason":None}
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,IndexError) as e:return {"status":"HOLD_STALE_OR_UNREVIEWED","reason":str(e)}
def report_factor_reviews(raw):
    result={}
    for receipt in (raw.get("metadata") or {}).get(META,[]) or []:
        if not isinstance(receipt,dict):continue
        status=verify(raw,receipt)
        for row in receipt.get("expected_rows",[]) or []:
            if isinstance(row,dict) and text(row.get("group")) and text(row.get("name")):
                result[row["group"]+"|"+row["name"]]={**status,"review_note":receipt.get("review_note")}
    return result
