"""Source-bound AISC W-section geometry for benchmark elastic analysis only.

No AISC data table is distributed: a caller supplies the pinned source CSV.
A source row is embedded in the canonical project, validated against its
immutable fingerprint and converted from US customary units, including mass.
No implied ASTM grade, BS buckling parameters, resistance or code compliance.
"""
from __future__ import annotations
import csv, hashlib, io, json, math
from pathlib import Path
from functools import lru_cache
from core.bs_sections import BSSection

PREFIX = "AISC-V16 | "
SOURCE = "AISC v16.0; structural-shapes pinned extract (elastic reference only)"
INCH = .0254
LB_FT = .45359237/.3048

@lru_cache(maxsize=1)
def manifest():
    return json.loads((Path(__file__).resolve().parents[1]/"data/aisc_benchmark_manifest.json").read_text())

def is_aisc_reference(name):
    return isinstance(name,str) and name.startswith(PREFIX)

def from_source_values(values):
    m = manifest()
    if not isinstance(values,list) or len(values)!=len(m["source_fields"]) or not all(type(v) is str for v in values):
        raise ValueError("Invalid AISC source row")
    raw=dict(zip(m["source_fields"],values))
    n=raw["AISC_Manual_Label"]
    digest=hashlib.sha256(json.dumps(values,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
    if raw["Type"]!="W" or raw["EDI_Std_Nomenclature"]!=n or m["row_sha256"].get(n)!=digest:
        raise ValueError("AISC benchmark source row missing, altered or outside qualified W-profile subset")
    v={k:float(raw[k]) for k in m["source_fields"][3:]}
    if not all(math.isfinite(x) and x>0 for x in v.values()):
        raise ValueError("Missing/invalid source value")
    # UB is a centreline/rendering carrier only; actual identity remains W.
    return dict(name=PREFIX+n, section_type="UB", nominal_designation=n,
                source=SOURCE, source_line=f"AISC v16.0 | {n} | {digest}",
                source_csv_sha256=m["source_csv_sha256"], source_row_sha256=digest,
                source_values=values, source_edition="AISC Shapes Database v16.0",
                product_standard="AISC W (geometry only)", elastic_reference_only=True,
                mass_kg_m=v["W"]*LB_FT,D=v["d"]*INCH,B=v["bf"]*INCH,t=v["tw"]*INCH,T=v["tf"]*INCH,
                A=v["A"]*INCH**2,Ixx=v["Ix"]*INCH**4,Iyy=v["Iy"]*INCH**4,J=v["J"]*INCH**4,
                Zxx=v["Sx"]*INCH**3,Zyy=v["Sy"]*INCH**3,Sxx=v["Zx"]*INCH**3,Syy=v["Zy"]*INCH**3,
                rxx=v["rx"]*INCH,ryy=v["ry"]*INCH,Cw_m6=v["Cw"]*INCH**6,
                rts_m=v["rts"]*INCH,ho_m=v["ho"]*INCH,u=None,x=None)

def read_benchmark_csv(data: bytes):
    m=manifest()
    if hashlib.sha256(data).hexdigest()!=m["source_csv_sha256"]:
        raise ValueError("AISC CSV hash mismatch; use the pinned third-party extract")
    reader=csv.DictReader(io.StringIO(data.decode("utf-8")))
    results={}
    for raw in reader:
        n=raw["AISC_Manual_Label"]
        if n in m["row_sha256"]:
            if n in results: raise ValueError("Duplicate benchmark W-profile")
            results[n]=from_source_values([raw[k] for k in m["source_fields"]])
    if set(results)!=set(m["row_sha256"]): raise ValueError("Incomplete source profile coverage")
    return [results[n] for n in sorted(results)]

def validate_aisc_reference(raw):
    expected=from_source_values(raw.get("source_values"))
    # All displayed/solver properties must agree with the canonical source;
    # tolerate only last-bit Python/JS exponentiation differences.
    if set(raw)!=set(expected):
        raise ValueError("AISC embedded source fields do not match the source-bound schema")
    for k,val in expected.items():
        supplied=raw[k]
        if isinstance(val,float):
            if type(supplied) not in (int,float) or not math.isclose(supplied,val,rel_tol=2e-14,abs_tol=0):
                raise ValueError(f"AISC source property mismatch: {k}")
        elif supplied!=val:
            raise ValueError(f"AISC source identity mismatch: {k}")
    keys=("name","section_type","mass_kg_m","D","B","t","T","A","Ixx","Iyy","Zxx","Zyy","Sxx","Syy","rxx","ryy","J","u","x","source","source_line")
    return BSSection(**{k:expected[k] for k in keys})
