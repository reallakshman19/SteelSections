"""Elastic reference properties for the supported STAAD European table subset.

Area and bending inertias use the matching Pipe Support native section output
where available. The remaining section geometry and torsion constants use
ArcelorMittal EN 10365 tables or the cited equal-angle reference. These rows
do not infer a material grade or confer EC3 design eligibility.
"""
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
import math

from core.bs_sections import BSSection


PUBLISHED_HE = "https://orangebook.arcelormittal.com/index.php/node/16"
PUBLISHED_SECTIONS = "https://sections.arcelormittal.com/repository2/Sections/Sections_MB_ArcelorMittal_FR_EN_DE_V2026-1.pdf"
PUBLISHED_UPN = "https://orangebook.arcelormittal.com/index.php/node/265"
PUBLISHED_ANGLE = "https://steel.cnacss.com/en/bs/le/l-90x90x8/"
PUBLISHED_ANGLE_SCI = "SCI P363 Blue Book B-47, EA 100x100x10 (principal axes)"
REFERENCE_PREFIX = "STAAD European "


@dataclass(frozen=True)
class Profile:
    depth_mm: float
    width_mm: float
    web_mm: float
    flange_mm: float
    area_cm2: float
    iz_cm4: float
    iy_cm4: float
    torsion_cm4: float
    source: str
    family: str = "I"
    root_mm: float | None = None


PROFILES = {
    "HE140A": Profile(133, 140, 5.5, 8.5, 31.4, 1033, 389, 8.10, PUBLISHED_HE, root_mm=12),
    "HE160A": Profile(152, 160, 6, 9, 38.8, 1673, 616, 12.1, PUBLISHED_HE, root_mm=15),
    "HE180A": Profile(171, 180, 6, 9.5, 45.3, 2510, 925, 14.9, PUBLISHED_HE, root_mm=15),
    "HE200A": Profile(190, 200, 6.5, 10, 53.8, 3692, 1336, 21.0, PUBLISHED_HE, root_mm=18),
    "HE220A": Profile(210, 220, 7, 11, 64.3, 5410, 1960, 28.6, PUBLISHED_HE, root_mm=18),
    "HE240A": Profile(230, 240, 7.5, 12, 76.8, 7763, 2769, 42.1, PUBLISHED_HE, root_mm=21),
    "HE260A": Profile(250, 260, 7.5, 12.5, 86.8, 10450, 3668, 54.2, PUBLISHED_HE, root_mm=24),
    "HE280A": Profile(270, 280, 8, 13, 97.3, 13670, 4763, 63.5, PUBLISHED_HE, root_mm=24),
    "HE300A": Profile(290, 300, 8.5, 14, 113, 18260, 6310, 87.8, PUBLISHED_HE, root_mm=27),
    "HE320A": Profile(310, 300, 9, 15.5, 124.4, 22920, 6985, 111.8, PUBLISHED_SECTIONS, root_mm=27),
    "HE340B": Profile(340, 300, 12, 21.5, 171, 36660, 9690, 263, PUBLISHED_HE, root_mm=27),
    "HE360A": Profile(350, 300, 10, 17.5, 142.8, 33080, 7886, 153.3, PUBLISHED_SECTIONS, root_mm=27),
    "IPE180": Profile(180, 91, 5.3, 8, 23.9, 1317, 101, 4.726, PUBLISHED_SECTIONS, root_mm=9),
    "IPE200": Profile(200, 100, 5.6, 8.5, 28.5, 1943, 142.3, 6.915, PUBLISHED_SECTIONS, root_mm=12),
    "UPN140": Profile(140, 60, 7, 10, 20.4, 605, 62.7, 5.68, PUBLISHED_UPN, family="CHANNEL", root_mm=10),
    "UPN180": Profile(180, 70, 8, 11, 28, 1350, 114, 9.55, PUBLISHED_UPN, family="CHANNEL", root_mm=11),
    "L90X90X8": Profile(90, 90, 8, 8, 13.9, 43.057, 170.264, 3.28, PUBLISHED_ANGLE, family="ANGLE"),
    "L100X100X10": Profile(100, 100, 10, 10, 19.2, 73.0, 280.0, 6.97, PUBLISHED_ANGLE_SCI, family="ANGLE"),
    "88.9X3.2CHS": Profile(88.9, 88.9, 3.2, 3.2, 8.62, 79.2, 79.2, 158.4,
                           "Pipe Support RMS Rev03 native section properties", family="CIRCULAR"),
}

# Major and minor elastic and plastic moduli in cm³.
DESIGN_MODULI = {
    "HE140A": (155.338, 55.571, 173, 85),
    "HE160A": (220.132, 77, 245, 118),
    "HE180A": (293.567, 102.778, 325, 156),
    "HE200A": (388.632, 133.6, 429, 204),
    "HE220A": (515, 178, 568, 271),
    "HE240A": (675.044, 230.750, 745, 352),
    "HE260A": (836, 282.154, 920, 430),
    "HE280A": (1012.593, 340.214, 1112, 518),
    "HE300A": (1259.310, 420.667, 1383, 641),
    "HE320A": (1479, 465.6, 1628, 709.7),
    "HE340B": (2156.471, 646, 2408, 986),
    "HE360A": (1890, 525.7, 2088, 802.2),
    "IPE180": (146.333, 22.198, 166, 35),
    "IPE200": (194.3, 28.47, 220.6, 44.61),
    "UPN140": (86.429, 14.929, 103.2, 26.2),
    "UPN180": (150, 22.353, 180.1, 43),
    "L90X90X8": (26.754, 12.083, 48.158, 21.749),
    "L100X100X10": (39.6, 18.3, None, None),
    "88.9X3.2CHS": (17.818, 17.818, 23.5, 23.5),
}


def european_table_section(record):
    tokens = record.get("tokens", ())
    if record.get("kind") != "TABLE" or record.get("table_region") != "EUROPEAN":
        return None
    if len(tokens) != 2 or tokens[0].upper() != "ST":
        return None
    designation = tokens[1].upper()
    profile = PROFILES.get(designation)
    if profile is None:
        return None
    depth, width = profile.depth_mm / 1000, profile.width_mm / 1000
    web, flange = profile.web_mm / 1000, profile.flange_mm / 1000
    area = profile.area_cm2 / 1e4
    if profile.family == "CIRCULAR":
        shear_areas = {"AY": 5.488e-4, "AZ": 5.488e-4}
    elif designation == "L90X90X8":
        shear_areas = {"AY": 4.8e-4, "AZ": 4.8e-4}
    elif profile.family == "ANGLE":
        # Published resistance properties do not give the native stiffness areas.
        shear_areas = {}
    else:
        shear_areas = {"AY": depth * web, "AZ": 4 / 3 * width * flange}
    return {
        "designation": designation, "family": profile.family, "source": profile.source,
        "web_m": web, "flange_m": flange,
        "root_radius_m": None if profile.root_mm is None else profile.root_mm / 1000,
        "properties_si": {
            "AX": area, "IX": profile.torsion_cm4 / 1e8,
            "IY": profile.iy_cm4 / 1e8, "IZ": profile.iz_cm4 / 1e8,
            "YD": depth, "ZD": width, **shear_areas,
        },
    }


def source_design_section(mechanics):
    properties = mechanics["properties_si"]
    geometry = mechanics["source_property"]
    reference = mechanics.get("source_elastic_section_reference")
    if reference is not None:
        name = reference["designation"]
        family = {"I": "UC" if name.startswith("HE") else "UB", "CHANNEL": "PFC",
                  "ANGLE": "EA", "CIRCULAR": "CHS"}[reference["family"]]
        web, flange = reference["web_m"], reference["flange_m"]
        root = reference["root_radius_m"]
        provenance = reference["source"]
        elastic_x, elastic_y, plastic_x, plastic_y = (
            value * 1e-6 if value is not None else None for value in DESIGN_MODULI[name]
        )
    elif geometry["kind"] == "PARAMETRIC_PIPE":
        outside, inside = geometry["outer_diameter_m"], geometry["inner_diameter_m"]
        name = f"PIPE OD {outside:g} ID {inside:g}"
        family = "CHS"
        web = flange = (outside - inside) / 2
        root = None
        provenance = "Explicit source pipe diameters"
        elastic_x = elastic_y = 2 * properties["IZ"] / outside
        plastic_x = plastic_y = (outside**3 - inside**3) / 6
    else:
        return None
    major, minor = sorted((properties["IZ"], properties["IY"]), reverse=True)
    area = properties["AX"]
    return BSSection(
        name=name, section_type=family, mass_kg_m=7850 * area,
        D=properties["YD"], B=properties["ZD"], t=web, T=flange, A=area,
        Ixx=major, Iyy=minor, Zxx=elastic_x, Zyy=elastic_y, Sxx=plastic_x, Syy=plastic_y,
        rxx=math.sqrt(major/area), ryy=math.sqrt(minor/area), J=properties["IX"],
        u=None, x=None, source="STAAD European source-design reference", source_line=provenance,
        root_radius_m=root, root_radius_source=provenance if root is not None else "",
    )


def parametric_pipe_property(outside, inside, table_region=None):
    """Exact circular-section properties with the STAAD circular shear-area basis."""
    if (type(outside) not in (int, float) or type(inside) not in (int, float)
            or not all(map(math.isfinite, (outside, inside))) or not 0 <= inside < outside):
        raise ValueError("Parametric pipe requires finite diameters with 0 <= ID < OD")
    area = math.pi / 4 * (outside - inside) * (outside + inside)
    inertia = area * (outside**2 + inside**2) / 16
    return {
        "kind": "PARAMETRIC_PIPE", "table_region": table_region,
        "outer_diameter_m": outside, "inner_diameter_m": inside,
        "shear_area_basis": "CIRCULAR_SECTION_2A_OVER_PI",
        "properties_si": {"AX": area, "IX": 2 * inertia, "IY": inertia, "IZ": inertia,
                          "YD": outside, "ZD": outside, "AY": 2 * area / math.pi, "AZ": 2 * area / math.pi},
    }


def _authoring_record(section, properties):
    return {**asdict(section), "shear_area_y_m2": properties.get("AY"), "shear_area_z_m2": properties.get("AZ")}


def is_european_reference(name):
    return name.strip().casefold().startswith(REFERENCE_PREFIX.casefold())


@lru_cache
def _reference_section(name):
    designation = name.removeprefix(REFERENCE_PREFIX)
    reference = european_table_section({"kind": "TABLE", "table_region": "EUROPEAN", "tokens": ["ST", designation]})
    if name != REFERENCE_PREFIX + designation or designation not in PROFILES or reference is None:
        raise ValueError(f"Unknown European section reference: {name}")
    mechanics = {"properties_si": reference["properties_si"], "source_property": {},
                 "source_elastic_section_reference": reference}
    return replace(source_design_section(mechanics), name=name), reference["properties_si"]


def validate_european_reference(raw):
    section, properties = _reference_section(raw["name"])
    if any(raw.get(key) != value for key, value in _authoring_record(section, properties).items()):
        raise ValueError(f"European reference properties or provenance changed: {section.name}")
    return section


def european_authoring_catalogue():
    return {"sections": [_authoring_record(*_reference_section(REFERENCE_PREFIX + name)) for name in PROFILES]}


def author_pipe_section(name, outside, inside):
    prop = parametric_pipe_property(outside, inside)
    properties = prop["properties_si"]
    section = source_design_section({"properties_si": properties, "source_property": prop})
    section = replace(section, name=name.strip() or section.name, source="USER_SUPPLIED_UNVERIFIED",
                      source_line="Calculated annulus from user-supplied OD and ID")
    return {**_authoring_record(section, properties), "outside_diameter_m": outside, "inside_diameter_m": inside}
