"""Independent catalogue-identity and rolled-root-radius regression witnesses."""
import csv
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path

import pytest

from core import engineering_db
from core.bs_sections import BS_SECTIONS, load_sections_from_csv
from core.bs5950_check import check_member_bs5950
from core.eurocode_check import check_member_ec3, classify_section_ec3
from core.workbench_schema import ProjectModel, compute_model_hashes

DATA = Path(__file__).resolve().parents[1] / "data"
FORCES = dict(Vy_kn=0., Vz_kn=0., Mx_knm=0., My_knm=0., F_comp_kn=1., F_tens_kn=0.)


@pytest.mark.parametrize("name,root_mm,clear_web_mm,clear_outstand_mm,actual,sharp", [
    # British Steel Sections Product Range 2024, UC/UB dimensions and properties.
    ("UC 203x203x46", 12.7, 155.8, 85.50, "Class 1", "Class 2"),
    ("UB 254x146x37", 7.6, 219.0, 62.45, "Class 2", "Class 3"),
])
def test_s275_rolled_compression_class_uses_verified_root_fillet(
    name, root_mm, clear_web_mm, clear_outstand_mm, actual, sharp
):
    sec = BS_SECTIONS[name]
    assert sec.root_radius_m * 1000 == pytest.approx(root_mm)
    assert "British Steel" in sec.root_radius_source and name in sec.root_radius_source
    assert (sec.D - 2 * (sec.T + sec.root_radius_m)) * 1000 == pytest.approx(clear_web_mm)
    assert ((sec.B - sec.t) / 2 - sec.root_radius_m) * 1000 == pytest.approx(clear_outstand_mm)
    assert classify_section_ec3(sec, 275., compression=True) == actual
    assert check_member_ec3(sec, FORCES)["Class"] == actual
    unsourced = replace(sec, root_radius_m=None, root_radius_source="")
    unverified_radius = replace(sec, root_radius_source="")
    for alt in (unsourced, unverified_radius):
        assert classify_section_ec3(alt, 275., compression=True) == sharp
        assert "root radius unknown; conservative no-radius-credit" in check_member_ec3(alt, FORCES)["Review warnings"]
        assert check_member_bs5950(sec, FORCES) == check_member_bs5950(alt, FORCES)


def test_older_csv_is_accepted_without_manufacturing_no_radius(tmp_path):
    old_fields = list(csv.DictReader(io.StringIO((DATA / "bs_sections_catalog.csv").read_text())).fieldnames[:-2])
    src = BS_SECTIONS["UC 203x203x46"]
    path = tmp_path / "legacy.csv"
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=old_fields)
        writer.writeheader()
        writer.writerow({k: getattr(src, k) for k in old_fields})
    result = load_sections_from_csv(path)[src.name]
    assert result == replace(src, root_radius_m=None, root_radius_source="")


def test_custom_section_preserves_bounded_root_radius_and_provenance():
    original = BS_SECTIONS["UC 203x203x46"]
    raw = vars(original) | {"name": "Sourced custom UC"}
    section = engineering_db.validate_custom_section(raw)
    assert section.root_radius_m == original.root_radius_m
    assert section.root_radius_source == original.root_radius_source
    assert classify_section_ec3(section, 275.0, compression=True) == classify_section_ec3(
        original, 275.0, compression=True
    )
    for invalid in ({"root_radius_source": ""}, {"root_radius_m": section.D}):
        with pytest.raises(ValueError, match="[Rr]oot radius"):
            engineering_db.validate_custom_section(raw | invalid)


def test_staad_basic_torsion_reports_the_equation_6_1_utilization():
    section = BS_SECTIONS["UC 203x203x46"]
    shear_mpa = 50.0
    torque_knm = shear_mpa * 1000 * section.J / max(section.t, section.T)
    forces = FORCES | {"F_comp_kn": 0.0, "T_knm": torque_knm}
    checked = check_member_ec3(
        section, forces, grade="S235", source_design={"torsion": 1, "fy_mpa": 235.0, "fu_mpa": 360.0},
    )
    assert checked["Gov. UR"] == pytest.approx(3 * (shear_mpa / 235.0) ** 2)
    assert checked["Governing clause"] == "EC-6.2.7(5)"


@pytest.mark.parametrize("root,source", [("0.0127", ""), ("", "catalog"), ("0.100", "catalog")])
def test_unpaired_or_impossible_radius_is_rejected(tmp_path, root, source):
    path = tmp_path / "invalid.csv"
    src = BS_SECTIONS["UC 203x203x46"]
    values = vars(src) | {"root_radius_m": root, "root_radius_source": source}
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=values)
        writer.writeheader()
        writer.writerow(values)
    with pytest.raises(ValueError, match="[Rr]oot radius"):
        load_sections_from_csv(path)


def test_catalogue_lf_crlf_semantic_identity_and_exact_custody(monkeypatch, tmp_path):
    names = {
        "sections_sha256": "bs_sections_catalog.csv",
        "materials_sha256": "materials_catalog.json",
        "anchors_sha256": "anchors_eta_catalog.json",
    }
    witnesses = sorted((DATA / "examples").glob("T[123]_*.json"))
    assert len(witnesses) == 3
    models = [ProjectModel.from_dict(json.loads(p.read_text())) for p in witnesses]
    lf = {k: (DATA / name).read_bytes().replace(b"\r\n", b"\n") for k, name in names.items()}
    monkeypatch.setattr(engineering_db, "_DATA_DIR", tmp_path)
    for key, name in names.items():
        (tmp_path / name).write_bytes(lf[key])
    h_lf = [compute_model_hashes(model) for model in models]
    canonical = engineering_db.catalog_sha256_bundle()
    raw_lf = engineering_db.catalog_raw_sha256_bundle()
    assert raw_lf == canonical == {k: hashlib.sha256(data).hexdigest() for k, data in lf.items()}
    for key, name in names.items():
        (tmp_path / name).write_bytes(lf[key].replace(b"\n", b"\r\n"))
    raw_crlf = engineering_db.catalog_raw_sha256_bundle()
    assert all(raw_crlf[k] != raw_lf[k] for k in names)
    assert engineering_db.catalog_sha256_bundle() == canonical
    assert [compute_model_hashes(model) for model in models] == h_lf
    materials = tmp_path / names["materials_sha256"]
    data = json.loads(materials.read_bytes())
    data["bases"]["EUROCODE_EN1993_EN1992"]["default_E_mpa"] += 1
    materials.write_text(json.dumps(data))
    assert engineering_db.catalog_sha256_bundle()["materials_sha256"] != canonical["materials_sha256"]
    assert all(compute_model_hashes(model)["canonical_sha256"] != original["canonical_sha256"]
               for model, original in zip(models, h_lf, strict=True))
