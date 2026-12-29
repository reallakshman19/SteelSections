"""Provenance-bound static engineering databases (sections, materials, anchors)."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from core.bs_sections import BSSection, parse_section_number, reject_unmodelled_process, validate_root_radius

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> dict:
    return json.loads((_DATA_DIR / filename).read_text(encoding="utf-8"))


MATERIALS_CATALOG: dict = _load_json("materials_catalog.json")
_S235_FILE = "materials_ec3_s235.json"
_S235_BASIS = "EUROCODE_EN1993_EN1992"
_s235 = _load_json(_S235_FILE)
if (_s235.get("schema"), _s235.get("code_basis"), _s235.get("grade")) != (
    "steel-sections/material-grade-extension/v1", _S235_BASIS, "S235"
):
    raise ValueError("Invalid Eurocode S235 material extension")
MATERIALS_CATALOG["bases"][_S235_BASIS]["steel_grades"]["S235"] = _s235["properties"]
ANCHORS_CATALOG: dict = _load_json("anchors_eta_catalog.json")


_CATALOG_FILES = {
    "sections_sha256": "bs_sections_catalog.csv",
    "materials_sha256": "materials_catalog.json",
    "anchors_sha256": "anchors_eta_catalog.json",
}


def catalog_sha256_bundle(*, code_basis: str = "", grade: str = "") -> dict[str, str]:
    """Bind a material extension only when its grade is selected."""
    inputs = {key: (_DATA_DIR / name).read_bytes().replace(b"\r\n", b"\n")
              for key, name in _CATALOG_FILES.items()}
    if code_basis == _S235_BASIS and str(grade).upper() == "S235":
        inputs["materials_sha256"] += b"\0" + (_DATA_DIR / _S235_FILE).read_bytes().replace(b"\r\n", b"\n")
    return {key: hashlib.sha256(data).hexdigest() for key, data in inputs.items()}


def catalog_raw_sha256_bundle() -> dict[str, str]:
    """Exact source-byte custody digests, not part of model/cache identity."""
    return {
        key: hashlib.sha256((_DATA_DIR / name).read_bytes()).hexdigest()
        for key, name in _CATALOG_FILES.items()
    }


def section_mechanics(sec: BSSection) -> dict:
    """Return principal, leg-axis, and shear-center mechanics without mutating BS_SECTIONS."""
    st = sec.section_type.upper()
    if st == "EA":
        # Equal angle: catalog Ixx/Iyy are principal moments Iuu/Ivv rotated 45 deg from leg axes.
        i_leg = 0.5 * (sec.Ixx + sec.Iyy)
        i_xy_leg = -0.5 * (sec.Ixx - sec.Iyy)
        d, t = sec.D, sec.t
        c_leg = (d * t * (d / 2.0) + (d - t) * t * (t / 2.0)) / max(2 * d * t - t * t, 1e-12)
        return {
            "section_type": st,
            "Iuu_m4": sec.Ixx,
            "Ivv_m4": sec.Iyy,
            "I_leg_x_m4": i_leg,
            "I_leg_y_m4": i_leg,
            "I_xy_leg_m4": i_xy_leg,
            "principal_angle_deg": 45.0,
            "shear_center_x_from_centroid_m": -(c_leg - t / 2.0),
            "shear_center_y_from_centroid_m": -(c_leg - t / 2.0),
            "Cw_m6": 0.0,
            "basis": "Principal moments Iuu/Ivv from catalog; sharp-corner leg-axis tensor & heel shear center",
        }
    if st in {"UB", "UC", "PFC"}:
        from core.open_section_warping import sectorial_properties
        sp = sectorial_properties(sec) or {}
        return {
            "section_type": st,
            "Iuu_m4": sec.Ixx,
            "Ivv_m4": sec.Iyy,
            "I_xy_leg_m4": 0.0,
            "principal_angle_deg": 0.0,
            "shear_center_x_from_centroid_m": sp.get("shear_center_x_from_centroid_m", 0.0),
            "shear_center_y_from_centroid_m": sp.get("shear_center_y_from_centroid_m", 0.0),
            "Cw_m6": sp.get("Cw_m6", 0.0),
            "basis": sp.get("basis", "Thin-walled open section"),
        }
    return {
        "section_type": st,
        "Iuu_m4": sec.Ixx,
        "Ivv_m4": sec.Iyy,
        "I_xy_leg_m4": 0.0,
        "principal_angle_deg": 0.0,
        "shear_center_x_from_centroid_m": 0.0,
        "shear_center_y_from_centroid_m": 0.0,
        "Cw_m6": 0.0,
        "basis": "Doubly symmetric closed hollow section",
    }


def washer_diameter_m(bolt_dia: str, override_mm: float | None = None) -> tuple[float, str]:
    """Return physical washer/nut bearing diameter (m) and provenance note."""
    if override_mm is not None:
        val = float(override_mm)
        if not math.isfinite(val) or val <= 0:
            raise ValueError("Washer diameter must be positive")
        return val / 1000.0, f"Explicit project washer/nut diameter {val:g} mm"
    row = ANCHORS_CATALOG["generic_metric_bolts"]["diameters_mm"].get(bolt_dia)
    if row is not None:
        w_mm = float(row["washer_d_default_mm"])
        return w_mm / 1000.0, f"Standard ISO washer bearing diameter {w_mm:g} mm for {bolt_dia}"
    if bolt_dia.startswith("M") and bolt_dia[1:].isdigit():
        w_mm = 2.0 * float(bolt_dia[1:])
        return w_mm / 1000.0, f"Fallback washer bearing diameter {w_mm:g} mm (2*d) for {bolt_dia}"
    raise ValueError(f"Unknown bolt diameter: {bolt_dia}")


def validate_custom_section(raw: dict, *, allow_us_wt: bool = False, allow_us_hss: bool = False) -> BSSection:
    """Parse and validate a user-supplied custom section against geometric invariants."""
    name = str(raw.get("name", "")).strip()
    from core.staad_european_sections import author_pipe_section, is_european_reference, validate_european_reference
    if is_european_reference(name):
        return validate_european_reference(raw)
    from core.aisc_benchmark_sections import is_aisc_reference, validate_aisc_reference
    if is_aisc_reference(name):
        return validate_aisc_reference(raw)
    st = str(raw.get("section_type", "")).strip().upper()
    if not name or st not in ({"UC", "UB", "PFC", "SHS", "RHS", "CHS", "EA"}|({"WT"} if allow_us_wt else set())):
        raise ValueError("Custom section requires valid name and family (UC/UB/PFC/SHS/RHS/CHS/EA"+("/WT source-declared US workbench" if allow_us_wt else "")+")")
    if "outside_diameter_m" in raw or "inside_diameter_m" in raw:
        expected = author_pipe_section(name, raw.get("outside_diameter_m"), raw.get("inside_diameter_m"))
        if any(raw.get(key) != value for key, value in expected.items()):
            raise ValueError(f"Parametric pipe properties no longer match the supplied OD and ID: {name}")
    from core.published_supplement import is_reserved
    if is_reserved(name): raise ValueError("Published section keys are immutable; not custom sections")
    if not (allow_us_hss and st=="CHS" and raw.get("us_hss_wall_basis")=="ASTM_A500_B4_2_DESIGN_WALL"):
        reject_unmodelled_process(raw.get("forming_process"))
    radius = raw.get("root_radius_m")
    radius_source = raw.get("root_radius_source")
    if isinstance(radius, bool) or (radius_source is not None and not isinstance(radius_source, str)):
        raise ValueError("Custom section root radius requires a numeric value and text provenance")
    sec = BSSection(
        name=name,
        section_type=st,
        mass_kg_m=float(raw["mass_kg_m"]),
        D=float(raw["D"]),
        B=float(raw["B"]),
        t=float(raw["t"]),
        T=float(raw["T"]),
        A=float(raw["A"]),
        Ixx=float(raw["Ixx"]),
        Iyy=float(raw["Iyy"]),
        Zxx=float(raw["Zxx"]),
        Zyy=float(raw["Zyy"]),
        Sxx=parse_section_number(raw["Sxx"], "Sxx", st),
        Syy=parse_section_number(raw["Syy"], "Syy", st),
        rxx=float(raw["rxx"]),
        ryy=float(raw["ryy"]),
        J=float(raw["J"]),
        u=parse_section_number(raw.get("u", None if st=="WT" else 0.85), "u", st),
        x=parse_section_number(raw.get("x", None if st=="WT" else 15.0), "x", st),
        source="USER_SUPPLIED_UNVERIFIED",
        source_line=str(raw.get("source_line", "local-custom")),
        root_radius_m=None if radius is None or radius == "" else float(radius),
        root_radius_source=(radius_source or "").strip(),
    )
    if any(not math.isfinite(v) or v <= 0 for v in vars(sec).values() if isinstance(v, float)):
        raise ValueError(f"Custom section properties must be finite and positive: {name}")
    validate_root_radius(sec)
    if any(not math.isclose(r, math.sqrt(i / sec.A), rel_tol=0.02) for r, i in ((sec.rxx, sec.Ixx), (sec.ryy, sec.Iyy))):
        raise ValueError(f"Custom section radius/inertia inconsistency (>2%): {name}")
    if raw.get("us_hss_wall_basis") is not None:
        tn=raw.get("nominal_wall_m");ref=raw.get("wall_thickness_reference")
        if (not allow_us_hss or st!="CHS" or raw["us_hss_wall_basis"]!="ASTM_A500_B4_2_DESIGN_WALL"
            or type(tn) not in (float,int) or not math.isfinite(tn) or not 0<2*tn<sec.D
            or not isinstance(ref,str) or not ref.strip() or not math.isclose(sec.t,.93*tn,rel_tol=.005)
            or not math.isclose(sec.B,sec.D,rel_tol=.001) or not math.isclose(sec.T,sec.t,rel_tol=.001)):
            raise ValueError("Explicit A500 nominal and B4.2 design wall source required for US round HSS")
        # Source weight is based on nominal thickness; design A/I/J use tdes.
        # Do not silently discard the source nominal mass or confuse it with A.
        area=math.pi*(sec.D**2-(sec.D-2*sec.t)**2)/4
        inertia=math.pi*(sec.D**4-(sec.D-2*sec.t)**4)/64
        nominal_area=math.pi*(sec.D**2-(sec.D-2*tn)**2)/4
        if not all(math.isclose(a,b,rel_tol=.02) for a,b in ((sec.A,area),(sec.Ixx,inertia),(sec.Iyy,inertia),(sec.J,2*inertia),(sec.mass_kg_m,7850*nominal_area))):
            raise ValueError("Source round HSS design section properties or nominal-wall mass mismatch (>2%)")
    elif not math.isclose(sec.mass_kg_m, 7850.0 * sec.A, rel_tol=0.02):
        raise ValueError(f"Custom section mass/area inconsistency (>2%): {name}")
    if st=="WT":
        cw=raw.get("cw_m6"); y0=raw.get("shear_center_y0_m"); ref=raw.get("tee_property_reference")
        if (not (sec.D>sec.T and sec.B>sec.t) or
            not isinstance(ref,str) or not ref.strip() or
            type(cw) not in (int,float) or not math.isfinite(cw) or cw<=0 or
            type(y0) not in (int,float) or not math.isfinite(y0) or abs(y0)>=sec.D or
            raw.get("tee_axis_basis")!="SOURCE_X_X_Y_Y_CENTROIDAL"):
            raise ValueError("WT requires explicit source centroidal x/y axes, warping constant, shear-center offset/reference and valid tee dimensions")
    return sec
