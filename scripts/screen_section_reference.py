"""Assess reference rows against the current native section data contract.

A successful schema check is not a source or design qualification. This script
never writes to data/, activates a section, fills absent engineering values, or
maps a cold-formed shape into the hot-finished design basis.
"""
from pathlib import Path
import csv
import json
import tempfile
from core.bs_sections import load_sections_from_csv, NONAPPLICABLE_FIELDS

RUNTIME_FIELDS=("name","section_type","mass_kg_m","D","B","t","T","A","Ixx","Iyy","Zxx","Zyy","Sxx","Syy","rxx","ryy","J","u","x","source","source_line","root_radius_m","root_radius_source","forming_process")
PRINCIPAL_FIELDS=("Ixx","Iyy","rxx","ryy","Zxx","Zyy","J")

def assess(row):
    if row.get("reference_state")!="REFERENCE_ONLY": raise ValueError("Only reference-only staged rows may be screened")
    core={k:row.get(k) for k in RUNTIME_FIELDS}
    fam=core["section_type"]
    # The supplied root geometry is preserved separately; the runtime rolled
    # fillet slot is explicitly reserved for UB/UC.
    geometry={k:row.get(k) for k in ("root_radius_m","root_radius_source")}
    geometry["extension"]=row.get("candidate_extension")
    if fam not in ("UB","UC"):
        core["root_radius_m"]=None
        core["root_radius_source"]=""
    if fam=="EA":
        principal=row.get("principal_properties")
        supplied=principal if isinstance(principal,dict) else {}
        missing=[f"principal_properties.{k}" for k in PRINCIPAL_FIELDS if supplied.get(k) is None]
        if not supplied.get("source_locator"): missing.append("principal_properties.source_locator")
        if missing:
            return {"name":core["name"],"forming_process":core["forming_process"],"status":"REFERENCE_ONLY","format_result":"REJECTED","reason":"EA principal-axis inertias, radii, elastic moduli and J required","geometry_reference":geometry,"missing_required":missing}
        core.update({k:principal[k] for k in PRINCIPAL_FIELDS})
        core["source_line"]=str(core["source_line"] or "")+"; principal field locator: "+str(principal["source_locator"])
    result={"name":core["name"],"forming_process":core["forming_process"],"status":"REFERENCE_ONLY",
            "source_access":row.get("source_access"),"nominal_match":row.get("nominal_match"),
            "geometry_reference":geometry,"normalized_candidate":core,
            "not_applicable_blank":[f for f in sorted(NONAPPLICABLE_FIELDS.get(fam,())) if core.get(f) is None],
            "missing_required":[f for f in ("J","Sxx","Syy","u","x") if core.get(f) is None and f not in NONAPPLICABLE_FIELDS.get(fam,())]}
    # Avoid accepting an unnamed/unknown forming process as the supported hot
    # basis. Existing locked catalogue is not admitted through this overlay.
    if fam in ("CHS","RHS","SHS") and core.get("forming_process")!="hot-finished":
        result.update(format_result="REJECTED",reason="Non-hot-finished or unspecified process; distinct design basis needed")
        return result
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"candidate.csv"
            with p.open("w",newline="") as f:
                writer=csv.DictWriter(f,fieldnames=RUNTIME_FIELDS);writer.writeheader();writer.writerow(core)
            load_sections_from_csv(p)
    except (TypeError,ValueError,KeyError) as e:
        result.update(format_result="REJECTED",reason=str(e))
    else:
        result.update(format_result="COMPATIBLE",reason="Native data schema only; source and use scope not an activation")
    return result

def screen_overlay(data):
    if data.get("schema")!="steel-sections/reference-overlay-v1" or data.get("disposition")!="REFERENCE_ONLY":
        raise ValueError("Expected reference-only overlay")
    return [assess(s) for s in data["datasets"]["sections"]]

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("overlay",type=Path);p.add_argument("result",type=Path)
    a=p.parse_args(); result=screen_overlay(json.loads(a.overlay.read_text()))
    with a.result.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
