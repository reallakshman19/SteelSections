"""ASCE 7-22 §2.3.1 basic LRFD factor generation, explicit action patterns.
Source: owner-supplied compressed 2022 base copy, printed p.7 (PDF p.69).
Supplements and errata reviewed for this bounded clause, not project adoption.
No wind/seismic magnitude calculation, no automatic project/default change.
"""
from itertools import product
import hashlib,json

SOURCE_SHA="522d341d8ab21eb254c8af2d853910633233285eb3704933729e0aeefdc88eb0"
TYPES=("D","F","L","Lr","S","R","W","WT")
SPECIAL=("H","Fa","Di","Wi","T","E","N","other_special")
def _stable(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()

def generate_basic_strength(*,active_case_ids,patterns,absent_types,special_absent,confirmed,project_reference):
    if confirmed is not True or not isinstance(project_reference,str) or not project_reference.strip():
        raise ValueError("Explicit project reference and basic-only scope confirmation required")
    if (not isinstance(active_case_ids,list) or not active_case_ids or
        any(not isinstance(x,str) or not x.strip() or x!=x.strip() for x in active_case_ids) or
        len(set(active_case_ids))!=len(active_case_ids)):
        raise ValueError("Unique existing signed action case IDs required")
    if not isinstance(patterns,dict) or set(patterns)!=set(TYPES):
        raise ValueError("Classify every basic action type; use empty patterns for explicitly absent types")
    if not isinstance(absent_types,list) or len(set(absent_types))!=len(absent_types) or set(absent_types)!={k for k in TYPES if patterns[k]==[]}:
        raise ValueError("Every unmapped basic action type must be explicitly absent")
    if not isinstance(special_absent,list) or len(set(special_absent))!=len(special_absent) or set(special_absent)!=set(SPECIAL):
        raise ValueError("Special load applicability unresolved: H/flood/ice/temperature/seismic/integrity/other")
    seen=[]
    for typ,groups in patterns.items():
        if not isinstance(groups,list) or len(groups)>12 or (typ in ("D","F") and len(groups)>1):
            raise ValueError("Permanent D/F act concurrently; max 12 explicitly grouped variable patterns per type")
        for group in groups:
            if not isinstance(group,list) or not group or any(not isinstance(x,str) or x not in active_case_ids for x in group) or len(group)!=len(set(group)):
                raise ValueError("Each pattern must contain unique existing action case IDs")
            seen.extend(group)
    if len(seen)!=len(set(seen)) or set(seen)!=set(active_case_ids):
        raise ValueError("Every active case must appear exactly once; no duplicate or unmapped signed actions")
    def permanent(d,fluid):
        return {case:d for k in ("D","F") if k=="D" or fluid for pat in patterns[k] for case in pat}
    def alternatives(spec):
        # Each listed type alternative has independently reviewed simultaneous
        # case patterns. The null option preserves non-acting variable effects.
        return [({}, "ABSENT"),*[
            ({case:factor for case in pat},typ+":"+str(i+1))
            for typ,factor in spec for i,pat in enumerate(patterns[typ])
        ]]
    unique={}
    def add(clause,d,fluid,*variable_specs):
        options=[alternatives(spec) for spec in variable_specs]
        for variants in product(*options):
            combined=permanent(d,fluid)
            for factors,_ in variants:combined.update(factors)
            if not combined:continue
            key=tuple(sorted(combined.items()))
            origin={"clause":clause,"variable_choices":[name for _,name in variants]}
            if key not in unique: unique[key]={"factors":dict(key),"origins":[]}
            unique[key]["origins"].append(origin)
            if len(unique)>512:raise ValueError("More than 512 distinct combinations; review model action pattern grouping")
    roof_comp=[("Lr",.5),("S",.3),("R",.5)]
    add("2.3.1-1a",1.4,True)
    add("2.3.1-2a",1.2,True,[("L",1.6)],roof_comp)
    add("2.3.1-3a",1.2,True,[("Lr",1.6),("S",1.0),("R",1.6)],[("L",1.0),("W",.5)])
    add("2.3.1-4a",1.2,True,[("W",1.0),("WT",1.0)],[("L",1.0)],roof_comp)
    add("2.3.1-5a",.9,False,[("W",1.0),("WT",1.0)])
    if not unique:raise ValueError("No nonzero combination generated in the declared basic scope")
    rows=[{"case_id":f"ASCE22-ULS-{i:03d}",**v} for i,v in enumerate(unique.values(),1)]
    combos={r["case_id"]:r["factors"] for r in rows}
    if set(k for factors in combos.values() for k in factors)!=set(active_case_ids):
        raise ValueError("Generated cases do not cover all declared actions")
    return {"schema":"steel-sections/asce-basic-lrfd/1","source_id":"ASCE_7_22","source_pdf_sha256":SOURCE_SHA,
            "source_locator":"ASCE/SEI 7-22 §2.3.1; owner PDF p.69 / printed p.7",
            "source_reference":"https://www.asce.org/publications-and-news/asce-7/",
            "method":"CODE_FORMULA_LRFD_BASIC","project_reference":project_reference,
            "scope":"Basic LRFD §2.3.1 only. No reduced live load exceptions, hazard generation, flood, ice, earth pressure, thermal, seismic, integrity or service combinations; no inferred action sign or project adoption.",
            "engineering_qualified":False,"status":"REVIEW","combinations":combos,"rows":rows,
            "input":{"active_case_ids":active_case_ids,"patterns":patterns,"absent_types":absent_types,"special_absent":special_absent,"confirmed":confirmed,"project_reference":project_reference},
            "factors_sha256":_stable(combos)}

def assess_applied_basic(model):
    declaration=model.design_opts.get("us_asce_basic_receipt")
    if not isinstance(declaration,dict):return None
    try:
        result=generate_basic_strength(**declaration["input"])
        active={c for l in (*model.interface_loads,*model.member_line_loads) for c in l.actions_by_case}
        if model.metadata.get("include_self_weight",True):active.add("D")
        if set(result["input"]["active_case_ids"])!=active or result["factors_sha256"]!=declaration.get("factors_sha256") or result["combinations"]!=model.load_combinations.get("ULS"):
            raise ValueError("Model combinations or active action list changed")
        return {"status":"EXACT_BASIC_LRFD_FACTOR_REPLAY","source_pdf_sha256":SOURCE_SHA,
                "source_locator":result["source_locator"],"factors_sha256":result["factors_sha256"],"rows":result["rows"],
                "engineering_qualified":False,"scope":result["scope"]}
    except (KeyError,TypeError,ValueError,AttributeError):
        return {"status":"STALE_ASCE_FACTOR_REFERENCE","engineering_qualified":False,
                "reason":"Use the actual explicit project combinations; prior ASCE factor receipt no longer matches."}
