"""Explicit immutable published-property supplement; locked 89 remain untouched."""
from dataclasses import fields
from functools import lru_cache
import hashlib,json,math,re
from pathlib import Path
from core.bs_sections import BS_SECTIONS, BSSection, NONAPPLICABLE_FIELDS

SHA256_R01="7a3a97fac2078080d7d0fd007b7827c469b7e30b8cc78fa34b48b0911ff79605"
PREFIX="SUP-R01 | "
SHA256_R02="e1d91999b3bc637bff665b56f11d29e79edbc4e8a9b03f0f2dd99f84b23ec6a2"
ELASTIC_KEYS=frozenset(("SUP-R02 | HEA 160 | AM (elastic reference)","SUP-R02 | UPN 100 | AM (elastic reference)"))
R02_TYPES={"SUP-R02 | EA 80x80x10 | AM/SCI": ("EA", "EA 80x80x10", "BS EN 10056-1", "principal u-u major, v-v minor"),
           "SUP-R02 | HEA 160 | AM (elastic reference)": ("UC", "HEA 160", "EN 10365", "centroidal y-y major, z-z minor"),
           "SUP-R02 | UPN 100 | AM (elastic reference)": ("PFC", "UPN 100", "EN 10365", "centroidal y-y major, z-z minor")}
US_PREFIX="SUP-US01 | "
SHA256_US01="01363d8ae5a937aa803eaed88758c331c0a36ecffd8386e3973d7e34aac9d753"
US_NAMES=frozenset(US_PREFIX+n+" | Nucor Skyline (elastic reference)" for n in (
    "W24x62","W21x48","W18x50","W14x132","W14x90","W14x82","W12x58","W10x33"))
def is_us_reference(name): return name in US_NAMES
def is_elastic_reference(name):
    from core.aisc_benchmark_sections import is_aisc_reference
    return name in ELASTIC_KEYS or is_us_reference(name) or is_aisc_reference(name)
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

def validate_registry_r02(doc,locked=BS_SECTIONS):
    if doc.get("schema")!="steel-sections/published-supplement-v1" or doc.get("revision")!="R02" or not isinstance(doc.get("records"),list):
        raise ValueError("Invalid R02 published catalogue")
    result={}; keys={f.name for f in fields(BSSection)}
    used={nominal(n) for n in locked}
    for r in doc["records"]:
        name=r.get("name"); spec=R02_TYPES.get(name)
        if not spec or name in result or nominal(r.get("nominal_designation", "")) in used or tuple(r.get(k) for k in ("section_type","nominal_designation","product_standard","axis_convention"))!=spec:
            raise ValueError("Unknown/duplicate R02 section identity or basis")
        if r.get("elastic_reference_only") is not is_elastic_reference(name) or r.get("forming_process")!="hot-rolled" or not all(r.get(k) for k in ("source","source_line","source_urls","grade_scope","source_unit_values")):
            raise ValueError("Missing R02 provenance or applicability")
        if not keys<=r.keys() or r["root_radius_m"] is not None or r["root_radius_source"] or r["u"] is not None or r["x"] is not None:
            raise ValueError("R02 must not supply inferred buckling or fillet properties")
        vals={k:r[k] for k in keys}
        for k in keys-{"name","section_type","source","source_line","root_radius_m","root_radius_source","u","x"}:
            v=vals[k]
            if v is None and spec[0]=="EA" and k in {"Sxx","Syy"}:continue
            if type(v) not in (int,float) or not math.isfinite(v) or v<=0:raise ValueError("Invalid R02 property: "+k)
        sec=BSSection(**vals)
        if not math.isclose(sec.mass_kg_m,7850*sec.A,rel_tol=.02) or any(not math.isclose(a,math.sqrt(b/sec.A),rel_tol=.02) for a,b in ((sec.rxx,sec.Ixx),(sec.ryy,sec.Iyy))):raise ValueError("R02 inconsistent rounded mass/radius")
        result[name]=sec;used.add(nominal(spec[1]))
    if set(result)!=set(R02_TYPES):raise ValueError("Incomplete R02 batch")
    return result

@lru_cache(maxsize=1)
def registry_r02():
    raw=FILE.with_name("published_supplement_r02.json").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA256_R02:raise ValueError("Published R02 hash mismatch")
    return validate_registry_r02(json.loads(raw))

def validate_us_reference(doc,locked=BS_SECTIONS):
    """Manufacturer source geometry only, independent of US code resistance."""
    if doc.get("schema")!="steel-sections/published-supplement-v1" or doc.get("revision")!="US01":
        raise ValueError("Invalid US reference catalogue")
    out={}; keys={f.name for f in fields(BSSection)}
    published_units={"mass_kg_m":("weight_lb_ft",.45359237/.3048,"weight_kg_m",1),
        "D":("d_in",.0254,"d_mm",1e-3),"B":("bf_in",.0254,"bf_mm",1e-3),
        "t":("tw_in",.0254,"tw_mm",1e-3),"T":("tf_in",.0254,"tf_mm",1e-3),
        "A":("A_in2",.0254**2,"A_mm2",1e-6),
        "Ixx":("Ix_in4",.0254**4,"Ix_million_mm4",1e-6),
        "Iyy":("Iy_in4",.0254**4,"Iy_million_mm4",1e-6),
        "Zxx":("Sx_in3",.0254**3,"Sx_thousand_mm3",1e-6),
        "Zyy":("Sy_in3",.0254**3,"Sy_thousand_mm3",1e-6),
        "Sxx":("Zx_in3",.0254**3,"Zx_thousand_mm3",1e-6),
        "Syy":("Zy_in3",.0254**3,"Zy_thousand_mm3",1e-6),
        "rxx":("rx_in",.0254,"rx_mm",1e-3),"ryy":("ry_in",.0254,"ry_mm",1e-3),
        "J":("J_in4",.0254**4,"J_thousand_mm4",1e-9)}
    rows=doc.get("records")
    if not isinstance(rows,list):raise ValueError("Missing US reference records")
    def positive(v):return type(v) in (int,float) and math.isfinite(v) and v>0
    for r in rows:
        name=r.get("name")
        if (name not in US_NAMES or name in out or name in locked or
            name!=US_PREFIX+r.get("nominal_designation","")+" | Nucor Skyline (elastic reference)" or
            r.get("section_type")!="UB" or r.get("elastic_reference_only") is not True or
            r.get("forming_process")!="hot-rolled" or r.get("axis_convention")!="centroidal x-x major, y-y minor" or
            r.get("u") is not None or r.get("x") is not None or
            r.get("root_radius_m") is not None or r.get("root_radius_source") or
            not all(r.get(k) for k in ("source","source_line","source_urls","source_pdf_sha256","grade_scope","product_standard")) or
            not keys<=r.keys()):raise ValueError("US geometry identity, source or qualification invalid")
        iu=r["source_unit_values"]["imperial"];mu=r["source_unit_values"]["metric_printed"]
        for key,(ik,ikf,mk,mkf) in published_units.items():
            v=r[key]
            if not all(positive(q) for q in (v,iu[ik],mu[mk])) or not math.isclose(v,iu[ik]*ikf,rel_tol=1e-12) or not math.isclose(v,mu[mk]*mkf,rel_tol=.02):
                raise ValueError("US source unit/property mismatch: "+key)
        sec=BSSection(**{k:r[k] for k in keys})
        if not math.isclose(sec.mass_kg_m,7850*sec.A,rel_tol=.02) or any(not math.isclose(q,math.sqrt(i/sec.A),rel_tol=.02) for q,i in ((sec.rxx,sec.Ixx),(sec.ryy,sec.Iyy))):
            raise ValueError("US source mass/radius inconsistency")
        if not math.isclose(sec.Zxx,2*sec.Ixx/sec.D,rel_tol=.02) or not math.isclose(sec.Zyy,2*sec.Iyy/sec.B,rel_tol=.02):
            raise ValueError("US source major/minor elastic modulus inconsistency")
        out[name]=sec
    if set(out)!=US_NAMES:raise ValueError("Incomplete US reference catalogue")
    return out

@lru_cache(maxsize=1)
def registry_us01():
    raw=FILE.with_name("published_us_reference_r01.json").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA256_US01:raise ValueError("US reference hash mismatch")
    return validate_us_reference(json.loads(raw))

def section_registry(name):
    if name.startswith(US_PREFIX): return registry_us01(),SHA256_US01
    return (registry_r02(),SHA256_R02) if name.startswith("SUP-R02 | ") else (registry(),SHA256_R01)

def support_names(inp):
    return (inp.post_section,inp.beam_section,inp.brace_section)

def workbench_names(model):
    return tuple(m.section for m in model.members)+tuple(s.section for s in model.sleepers if s.section)

def bindings(names):
    selected=sorted(set(n for n in names if is_reserved(n)))
    if not selected:return {}
    result={}
    for n in selected:
        db,digest=section_registry(n)
        if n not in db:raise ValueError("Unknown published section version/key: "+n)
        result[n]=digest
    return result

def verify_declared(expected, declared):
    if declared is not None and declared != expected:
        raise ValueError("Published section binding mismatch; review versioned catalogue selection")
    return expected

def with_selected(base,names):
    selected=bindings(names)
    if not selected:return base
    result=dict(base)
    for name in selected:
        db,_=section_registry(name)
        if name in result and result[name]!=db[name]:raise ValueError("Published section collision: "+name)
        result[name]=db[name]
    return result
