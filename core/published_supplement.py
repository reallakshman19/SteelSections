"""Explicit immutable published-property supplement; locked 89 remain untouched."""
from dataclasses import fields
from functools import lru_cache
import hashlib,json,math,re
from pathlib import Path
from core.bs_sections import BS_SECTIONS, BSSection, NONAPPLICABLE_FIELDS

SHA256_R01="7a3a97fac2078080d7d0fd007b7827c469b7e30b8cc78fa34b48b0911ff79605"
PREFIX="SUP-R01 | "
FILE=Path(__file__).resolve().parents[1]/"data"/"published_supplement_r01.json"
def is_reserved(name): return isinstance(name,str) and name.startswith("SUP-")
def nominal(name): return re.sub(r"(\d+)\.0+(?=x|$)",r"\1",name.casefold().strip().replace("×","x"))
def validate_registry(doc, locked=BS_SECTIONS):
    if doc.get("schema")!="steel-sections/published-supplement-v1" or doc.get("revision")!="R01":
        raise ValueError("Unknown published section catalogue revision")
    rows=doc.get("records")
    if not isinstance(rows,list) or not rows:raise ValueError("Empty published supplement")
    used={nominal(n) for n in locked}; result={}
    keys={f.name for f in fields(BSSection)}
    for r in rows:
        fam=r.get("section_type"); name=r.get("name"); designation=r.get("nominal_designation")
        if not isinstance(name,str) or not name.startswith(PREFIX) or not isinstance(designation,str) or name in locked or name in result or nominal(designation) in used:
            raise ValueError("Duplicate or protected published section identity")
        suffix="SCI" if fam=="EA" else "Celsius 355"
        if name!=PREFIX+designation+" | "+suffix or designation.split(" ")[0]!=fam:
            raise ValueError("Invalid published section key")
        used.add(nominal(designation))
        valid=(fam in {"CHS","RHS","SHS"} and r.get("forming_process")=="hot-finished" and r.get("product_standard")=="EN 10210"
              and r.get("axis_convention")=="symmetric centroidal principal axes; xx major") or (
              fam=="EA" and r.get("forming_process")=="hot-rolled" and r.get("product_standard")=="BS EN 10056-1"
              and r.get("axis_convention")=="principal u-u major, v-v minor")
        if not valid or not r.get("source_line") or not r.get("source") or not r.get("source_urls") or not r.get("grade_scope"):
            raise ValueError("Unestablished published section process, axes or provenance")
        if not keys<=r.keys() or r["root_radius_m"] is not None or r["root_radius_source"]:
            raise ValueError("Invalid published section properties")
        vals={k:r[k] for k in keys}
        for k in keys-{"name","section_type","source","source_line","root_radius_m","root_radius_source"}:
            v=vals[k]
            if v is None and k in NONAPPLICABLE_FIELDS.get(fam,()):continue
            if type(v) not in (float,int) or not math.isfinite(v) or v<=0:raise ValueError(f"Invalid published {k}: {name}")
        sec=BSSection(**vals)
        if not math.isclose(sec.mass_kg_m,7850*sec.A,rel_tol=.02) or any(not math.isclose(a,math.sqrt(b/sec.A),rel_tol=.02) for a,b in ((sec.rxx,sec.Ixx),(sec.ryy,sec.Iyy))):
            raise ValueError("Published rounded mass/radius inconsistency")
        result[name]=sec
    return result

@lru_cache(maxsize=1)
def registry():
    raw=FILE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA256_R01:raise ValueError("Published supplement hash mismatch")
    return validate_registry(json.loads(raw))

def support_names(inp):
    return (inp.post_section,inp.beam_section,inp.brace_section)

def workbench_names(model):
    return tuple(m.section for m in model.members)+tuple(s.section for s in model.sleepers if s.section)

def bindings(names):
    selected=sorted(set(n for n in names if is_reserved(n)))
    if not selected:return {}
    db=registry()
    for n in selected:
        if n not in db:raise ValueError("Unknown published section version/key: "+n)
    return {n:SHA256_R01 for n in selected}

def verify_declared(expected, declared):
    if declared is not None and declared != expected:
        raise ValueError("Published section binding mismatch; review versioned catalogue selection")
    return expected

def with_selected(base,names):
    selected=bindings(names)
    if not selected:return base
    db=registry()
    result=dict(base)
    for name in selected:
        if name in result and result[name]!=db[name]:raise ValueError("Published section collision: "+name)
        result[name]=db[name]
    return result
