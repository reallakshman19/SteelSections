from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BSSection:
    name: str
    section_type: str  # UC, UB, PFC, SHS, RHS, CHS, EA
    mass_kg_m: float
    D: float           # Depth or OD (m)
    B: float           # Width or OD (m)
    t: float           # Web / wall thickness (m)
    T: float           # Flange / wall thickness (m)
    A: float           # Cross-sectional area (m^2)
    Ixx: float         # Major-axis 2nd moment of area (m^4)
    Iyy: float         # Minor-axis 2nd moment of area (m^4)
    Zxx: float         # Major elastic modulus (m^3)
    Zyy: float         # Minor elastic modulus (m^3)
    Sxx: float | None  # Major plastic modulus (m^3)
    Syy: float | None  # Minor plastic modulus (m^3)
    rxx: float         # Major radius of gyration (m)
    ryy: float         # Minor radius of gyration (m)
    J: float           # Torsional constant It (m^4)
    u: float | None    # Buckling parameter u
    x: float | None    # Torsional index x
    source: str = "User-supplied section properties"
    source_line: str = ""
    root_radius_m: float | None = None  # Rolled root fillet, not a gyration radius
    root_radius_source: str = ""


# A blank is meaningful only where neither supported design check consumes the
# property. Both checks intentionally use elastic moduli for EA; CHS/SHS use
# closed-section LTB treatment, RHS/EA use the elastic torsional reference.
NONAPPLICABLE_FIELDS = {
    "CHS": frozenset(("u", "x")), "SHS": frozenset(("u", "x")),
    "RHS": frozenset(("u", "x")), "EA": frozenset(("u", "x", "Sxx", "Syy")), "WT": frozenset(("u", "x")),
}


def parse_section_number(value, field: str, family: str) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if field in NONAPPLICABLE_FIELDS.get(family, ()):
            return None
        raise ValueError(f"Required section property missing: {family}.{field}")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric section property: {family}.{field}") from exc
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"Invalid positive section property: {family}.{field}")
    return result


def reject_unmodelled_process(value):
    # The existing hollow-section buckling treatment does not qualify cold-
    # formed product curves. Do not turn a supplied cold section into a hot one.
    process = str(value or "").strip().lower().replace("-", " ")
    if "cold" in process:
        raise ValueError("Cold-formed section process is reference-only; unsupported design basis")


def validate_root_radius(section: BSSection) -> None:
    radius = section.root_radius_m
    if (radius is None) != (not section.root_radius_source):
        raise ValueError(f"Root radius and provenance must be provided together: {section.name}")
    if radius is not None and (
        section.section_type not in {"UB", "UC"}
        or not math.isfinite(radius)
        or radius <= 0
        or 2 * radius >= min(section.B - section.t, section.D - 2 * section.T)
    ):
        raise ValueError(f"Invalid rolled root radius for section geometry: {section.name}")


def load_sections_from_csv(csv_path: str | Path) -> dict[str, BSSection]:
    """Load BS / EN steel section properties from a CSV catalog."""
    sections: dict[str, BSSection] = {}
    with open(csv_path, mode="r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            name = row["name"].strip()
            if not name or name in sections: raise ValueError(f"Duplicate or blank section: {name}")
            family = row["section_type"].strip().upper()
            reject_unmodelled_process(row.get("forming_process"))
            sections[name] = BSSection(
                name=name,
                section_type=family,
                mass_kg_m=parse_section_number(row.get("mass_kg_m"), "mass_kg_m", family),
                D=parse_section_number(row.get("D"), "D", family),
                B=parse_section_number(row.get("B"), "B", family),
                t=parse_section_number(row.get("t"), "t", family),
                T=parse_section_number(row.get("T"), "T", family),
                A=parse_section_number(row.get("A"), "A", family),
                Ixx=parse_section_number(row.get("Ixx"), "Ixx", family),
                Iyy=parse_section_number(row.get("Iyy"), "Iyy", family),
                Zxx=parse_section_number(row.get("Zxx"), "Zxx", family),
                Zyy=parse_section_number(row.get("Zyy"), "Zyy", family),
                Sxx=parse_section_number(row.get("Sxx"), "Sxx", family),
                Syy=parse_section_number(row.get("Syy"), "Syy", family),
                rxx=parse_section_number(row.get("rxx"), "rxx", family),
                ryy=parse_section_number(row.get("ryy"), "ryy", family),
                J=parse_section_number(row.get("J"), "J", family),
                u=parse_section_number(row.get("u"), "u", family),
                x=parse_section_number(row.get("x"), "x", family),
                source=row.get("source") or "",
                source_line=row.get("source_line", ""),
                root_radius_m=float(row["root_radius_m"]) if row.get("root_radius_m") else None,
                root_radius_source=(row.get("root_radius_source") or "").strip(),
            )
            sec=sections[name]
            if sec.section_type not in {"UC","UB","PFC","SHS","RHS","CHS","EA"}:
                raise ValueError(f"Unknown section family: {name}")
            if any(not math.isfinite(v) or v <= 0 for v in vars(sec).values() if isinstance(v,float)):
                raise ValueError(f"Invalid positive section property: {name}")
            validate_root_radius(sec)
            # Tolerances accommodate published rounded tabulated properties.
            if not sec.source.strip(): raise ValueError(f"Missing section provenance: {name}")
            if sec.source.startswith("SCI") and not sec.source_line.strip():
                raise ValueError(f"Missing published locator: {name}")
            if any(not math.isclose(r,math.sqrt(I/sec.A),rel_tol=.02)
                   for r,I in ((sec.rxx,sec.Ixx),(sec.ryy,sec.Iyy))):
                raise ValueError(f"Section radius/inertia inconsistency: {name}")
            if not math.isclose(sec.mass_kg_m,7850*sec.A,rel_tol=.02):
                raise ValueError(f"Section mass/area inconsistency: {name}")
    return sections


def filter_sections_by_type(
    sections: dict[str, BSSection],
    allowed_types: list[str] | set[str] | None = None,
) -> dict[str, BSSection]:
    """Filter section dictionary by family code (e.g. ['UC', 'SHS', 'CHS'])."""
    if not allowed_types:
        return dict(sections)
    allowed = {t.upper() for t in allowed_types}
    return {k: v for k, v in sections.items() if v.section_type in allowed}


def get_default_sections() -> dict[str, BSSection]:
    """Load default BS catalog from data/bs_sections_catalog.csv."""
    default_csv = Path(__file__).resolve().parent.parent / "data" / "bs_sections_catalog.csv"
    if default_csv.exists():
        return load_sections_from_csv(default_csv)
    raise FileNotFoundError(f"BS section catalog not found at {default_csv}")


BS_SECTIONS: dict[str, BSSection] = get_default_sections()
