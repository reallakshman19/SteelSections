"""Build private, read-only DB-01 reference JSON; never install solver data."""
import argparse
import csv
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_FILES = ("sections", "section_extensions", "section_extensions_unequal_angles_candidate",
             "fasteners", "weld_consumables", "concrete_rebar", "design_parameters",
             "sources", "provenance", "issue_register")
JSON_FILES = ("materials_catalog_candidate", "anchors_eta_catalog_candidate", "benchmarks", "support_typologies")
def digest(b): return hashlib.sha256(b).hexdigest()
def rows(b):
    reader = csv.DictReader(io.StringIO(b.decode("utf-8-sig")))
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("Duplicate/missing CSV headers")
    result = list(reader)
    if any(None in r or None in r.values() for r in result):
        raise ValueError("Malformed CSV row")
    return [{k: None if v == "" else v for k,v in r.items()} for r in result]
def nominal(name):
    # Display correspondence only; never accept as product identity.
    return re.sub(r"(\d+)\.0+(?=x|$)", r"\1", name.strip().lower().replace("×","x"))
def stage(archive, baseline):
    raw = archive.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or sum(i.file_size for i in z.infolist()) > 10_000_000:
            raise ValueError("Duplicate member or oversized archive")
        manifest = {}
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            sha, name = line.split(maxsplit=1)
            name = name.strip().lstrip("*")
            if name in manifest or not re.fullmatch("[0-9a-f]{64}", sha):
                raise ValueError("Invalid manifest")
            manifest[name] = sha
        if set(manifest) != set(names)-{"SHA256SUMS.txt"}:
            raise ValueError("Manifest/member mismatch")
        for n, sha in manifest.items():
            if digest(z.read(n)) != sha: raise ValueError("Hash mismatch: "+n)
        datasets = {k: rows(z.read(k+".csv")) for k in CSV_FILES}
        nested = {k: json.loads(z.read(k+".json")) for k in JSON_FILES}
    old = rows(baseline.read_bytes())
    old_by = {}
    for row in old: old_by.setdefault(nominal(row["name"]), []).append(row)
    extensions = {}
    for r in datasets["section_extensions"]:
        if r["name"] in extensions: raise ValueError("Duplicate extension identity")
        extensions[r["name"]] = r
    source_by = {r["source_id"]: r for r in datasets["sources"]}
    if len(source_by) != len(datasets["sources"]): raise ValueError("Duplicate source ID")
    if len({r["name"] for r in datasets["sections"]}) != len(datasets["sections"]):
        raise ValueError("Duplicate candidate display identity")
    sections = []
    for r in datasets["sections"]:
        matches = old_by.get(nominal(r["name"]), [])
        ext = extensions.get(r["name"])
        if not ext: raise ValueError("Missing corresponding section extension")
        src = source_by.get(r["source"])
        if not src or ext["source_id"] not in source_by: raise ValueError("Missing section source")
        sections.append({**r,"reference_state":"REFERENCE_ONLY",
            "nominal_match": "existing nominal" if len(matches)==1 else "ambiguous" if matches else "additional nominal",
            "baseline_names": [m["name"] for m in matches],
            "manufacturer":ext["manufacturer"],"product_standard":ext["product_standard"],
            "forming_process":ext["forming_process"],"axis_convention":ext["axis_convention"],
            "source_access":src["access_status"],"candidate_extension":ext,"baseline_comparison":matches})
    datasets["sections"] = sections
    datasets["protected_baseline_sections"] = old
    m=nested["materials_catalog_candidate"]; a=nested["anchors_eta_catalog_candidate"]; b=nested["benchmarks"]
    datasets["material_bases"]=[{"basis_id":k,**v} for k,v in m["bases"].items()]
    datasets["generic_bolt_reference"]=a["generic_metric_bolts"]
    datasets["anchor_products"]=[{"table_id":k,**{p:q for p,q in v.items() if p!="records"},"product":r.get("product"),"diameter":r.get("diameter"),"material":r.get("material"),"evidence_status":r.get("evidence_status"),"record":r}
        for k,v in a["product_eta_tables"].items() for r in v["records"]]
    datasets["benchmark_references"]=b["closed_form_and_manufacturer_cases"]
    datasets["pending_published_examples"]=b["pending_published_worked_examples"]
    datasets["typologies"]=nested["support_typologies"]["typologies"]
    return {"schema":"steel-sections/reference-overlay-v1","disposition":"REFERENCE_ONLY",
            "archive_name":archive.name,"archive_sha256":digest(raw),"source_manifest":manifest,
            "baseline_sha256":digest(baseline.read_bytes()),"datasets":datasets,
            "source_metadata":{k:v.get("schema_metadata") for k,v in nested.items()}}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--baseline",type=Path,default=ROOT/"data/bs_sections_catalog.csv")
    a=p.parse_args(); data=stage(a.archive,a.baseline)
    if a.output.exists(): raise SystemExit("Choose a new output path; existing files are not overwritten")
    a.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print({k:len(v) for k,v in data["datasets"].items()})
if __name__=="__main__": main()
