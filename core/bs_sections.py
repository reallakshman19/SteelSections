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
    Sxx: float         # Major plastic modulus (m^3)
    Syy: float         # Minor plastic modulus (m^3)
    rxx: float         # Major radius of gyration (m)
    ryy: float         # Minor radius of gyration (m)
    J: float           # Torsional constant It (m^4)
    u: float           # Buckling parameter u
    x: float           # Torsional index x
    source: str = "User-supplied section properties"
    source_line: str = ""
    root_radius_m: float | None = None  # Rolled root fillet, not a gyration radius
    root_radius_source: str = ""


def load_sections_from_csv(csv_path: str | Path) -> dict[str, BSSection]:
    """Load BS / EN steel section properties from a CSV catalog."""
    sections: dict[str, BSSection] = {}
    with open(csv_path, mode="r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            name = row["name"].strip()
            if not name or name in sections: raise ValueError(f"Duplicate or blank section: {name}")
            sections[name] = BSSection(
                name=name,
                section_type=row["section_type"].strip().upper(),
                mass_kg_m=float(row["mass_kg_m"]),
                D=float(row["D"]),
                B=float(row["B"]),
                t=float(row["t"]),
                T=float(row["T"]),
                A=float(row["A"]),
                Ixx=float(row["Ixx"]),
                Iyy=float(row["Iyy"]),
                Zxx=float(row["Zxx"]),
                Zyy=float(row["Zyy"]),
                Sxx=float(row["Sxx"]),
                Syy=float(row["Syy"]),
                rxx=float(row["rxx"]),
                ryy=float(row["ryy"]),
                J=float(row["J"]),
                u=float(row["u"]),
                x=float(row["x"]),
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
            if (sec.root_radius_m is None) != (not sec.root_radius_source):
                raise ValueError(f"Root radius and provenance must be provided together: {name}")
            if sec.root_radius_m is not None and (
                sec.section_type not in {"UB", "UC"}
                or 2 * sec.root_radius_m >= min(sec.B - sec.t, sec.D - 2 * sec.T)
            ):
                raise ValueError(f"Invalid rolled root radius for section geometry: {name}")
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
