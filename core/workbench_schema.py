"""Canonical shared global 3D XYZ workbench schema (workbench-v2) and hash custody."""
from __future__ import annotations
from core.member_line_load import MemberLineLoad

from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
from typing import Any

from core.analysis_settings import AnalysisSettings
from core.bs_sections import BS_SECTIONS
from core.published_supplement import with_selected, workbench_names, bindings, verify_declared
from core.engineering_db import catalog_sha256_bundle, validate_custom_section
from core.solve_api import _numeric_canonical

WORKBENCH_SCHEMA_V2 = "steel-sections/workbench-v2"
VALID_CODE_BASES = {"BS5950_BS8110_LEGACY", "EUROCODE_EN1993_EN1992", "AISC360_ACI318_GULF", "AISC360_ASCE7_ACI318"}
VALID_PLANES = {"XY", "YZ", "XZ"}
VALID_MEMBER_ROLES = {"column", "post", "hanger", "beam", "girder", "brace", "sleeper", "tie"}
VALID_FOUNDATION_TYPES = {"isolated", "eccentric", "n_column_combined", "continuous_strip"}
VALID_SLEEPER_TYPES = {"ground_winkler_rc", "pedestal_rc", "pedestal_steel"}
VALID_INTERFACE_KINDS = {"shoe", "guide", "stop", "anchor", "environmental", "environmental_seismic", "environmental_external"}


def _f3(vals: Any, label: str) -> tuple[float, float, float]:
    if not isinstance(vals, (list, tuple)) or len(vals) != 3:
        raise ValueError(f"{label} must be a 3-element [x, y, z] vector")
    out = tuple(float(v) for v in vals)
    if not all(math.isfinite(v) for v in out):
        raise ValueError(f"{label} contains non-finite coordinate")
    return out  # type: ignore[return-value]


def _f2(vals: Any, label: str) -> tuple[float, float]:
    if not isinstance(vals, (list, tuple)) or len(vals) != 2:
        raise ValueError(f"{label} must be a 2-element [x, z] pair")
    out = tuple(float(v) for v in vals)
    if not all(math.isfinite(v) for v in out):
        raise ValueError(f"{label} contains non-finite coordinate")
    return out  # type: ignore[return-value]


def _b6(vals: Any, default: tuple[bool, ...] = (False,) * 6) -> tuple[bool, bool, bool, bool, bool, bool]:
    if vals is None:
        return default  # type: ignore[return-value]
    if not isinstance(vals, (list, tuple)) or len(vals) != 6:
        raise ValueError("6-DOF flag tuple must have 6 booleans")
    if not all(type(x) is bool for x in vals):
        raise ValueError("6-DOF flags must be JSON booleans")
    return tuple(vals)  # type: ignore[return-value]


@dataclass(frozen=True)
class GridSpec:
    x_stations_m: tuple[float, ...] = (0.0,)
    y_elevations_m: tuple[float, ...] = (0.0,)
    z_stations_m: tuple[float, ...] = (0.0,)

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> GridSpec:
        raw = raw or {}
        return cls(
            x_stations_m=tuple(float(v) for v in raw.get("x_stations_m", (0.0,))),
            y_elevations_m=tuple(float(v) for v in raw.get("y_elevations_m", (0.0,))),
            z_stations_m=tuple(float(v) for v in raw.get("z_stations_m", (0.0,))),
        )


@dataclass(frozen=True)
class ArrayDef:
    id: str
    template_id: str
    plane: str = "XY"
    parameters: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ArrayDef:
        plane = str(raw.get("plane", "XY")).upper()
        if plane not in VALID_PLANES:
            raise ValueError(f"Unsupported array plane: {plane}")
        return cls(
            id=str(raw["id"]),
            template_id=str(raw.get("template_id", "Custom")),
            plane=plane,
            parameters=dict(raw.get("parameters", {})),
        )


@dataclass(frozen=True)
class ArrayInstance:
    id: str
    array_def_id: str
    station_xyz_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    override_ownership: dict[str, str] = field(default_factory=dict)
    detached: bool = False

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ArrayInstance:
        return cls(
            id=str(raw["id"]),
            array_def_id=str(raw["array_def_id"]),
            station_xyz_m=_f3(raw.get("station_xyz_m", (0.0, 0.0, 0.0)), "station_xyz_m"),
            override_ownership={str(k): str(v) for k, v in (raw.get("override_ownership") or {}).items()},
            detached=bool(raw.get("detached", False)),
        )


@dataclass(frozen=True)
class JointPort:
    id: str
    xyz_m: tuple[float, float, float]
    connection_kind: str = "welded_moment"
    releases_6dof: tuple[bool, bool, bool, bool, bool, bool] = (False, False, False, False, False, False)
    stiffness_6dof: dict[str, float] | None = None
    eccentric_offset_xyz_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    spec: str = ""
    provenance: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> JointPort:
        stiff = raw.get("stiffness_6dof")
        return cls(
            id=str(raw["id"]),
            xyz_m=_f3(raw["xyz_m"], f"JointPort {raw.get('id')}"),
            connection_kind=str(raw.get("connection_kind", "welded_moment")),
            releases_6dof=_b6(raw.get("releases_6dof")),
            stiffness_6dof={str(k): float(v) for k, v in stiff.items()} if stiff else None,
            eccentric_offset_xyz_m=_f3(raw.get("eccentric_offset_xyz_m", (0.0, 0.0, 0.0)), "eccentric_offset_xyz_m"),
            spec=str(raw.get("spec", "")),
            provenance=dict(raw.get("provenance", {})),
        )


@dataclass(frozen=True)
class PhysicalMember:
    id: str
    ni_port: str
    nj_port: str
    xi_m: float
    yi_m: float
    zi_m: float
    xj_m: float
    yj_m: float
    zj_m: float
    section: str
    role: str
    rotation_deg: float = 0.0
    rotated_90: bool = False
    physical_span_id: str = ""
    Le_x_m: float | None = None
    Le_y_m: float | None = None
    L_ltb_m: float | None = None
    restraint_directions: dict[str, bool] = field(default_factory=dict)
    releases_i: tuple[bool, bool, bool, bool, bool, bool] = (False, False, False, False, False, False)
    releases_j: tuple[bool, bool, bool, bool, bool, bool] = (False, False, False, False, False, False)
    is_cantilever: bool = False
    pinned: bool = False
    provenance: dict[str, Any] = field(default_factory=dict)

    @property
    def length_m(self) -> float:
        return math.dist((self.xi_m, self.yi_m, self.zi_m), (self.xj_m, self.yj_m, self.zj_m))

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PhysicalMember:
        role = str(raw["role"]).lower()
        if role not in VALID_MEMBER_ROLES:
            raise ValueError(f"Invalid member role: {role}")
        return cls(
            id=str(raw["id"]),
            ni_port=str(raw["ni_port"]),
            nj_port=str(raw["nj_port"]),
            xi_m=float(raw["xi_m"]),
            yi_m=float(raw["yi_m"]),
            zi_m=float(raw["zi_m"]),
            xj_m=float(raw["xj_m"]),
            yj_m=float(raw["yj_m"]),
            zj_m=float(raw["zj_m"]),
            section=str(raw["section"]),
            role=role,
            rotation_deg=float(raw.get("rotation_deg", 0.0)),
            rotated_90=bool(raw.get("rotated_90", False)),
            physical_span_id=str(raw.get("physical_span_id", raw["id"])),
            Le_x_m=float(raw["Le_x_m"]) if raw.get("Le_x_m") is not None else None,
            Le_y_m=float(raw["Le_y_m"]) if raw.get("Le_y_m") is not None else None,
            L_ltb_m=float(raw["L_ltb_m"]) if raw.get("L_ltb_m") is not None else None,
            restraint_directions={str(k): bool(v) for k, v in (raw.get("restraint_directions") or {}).items()},
            releases_i=_b6(raw.get("releases_i")),
            releases_j=_b6(raw.get("releases_j")),
            is_cantilever=bool(raw.get("is_cantilever", False)),
            pinned=bool(raw.get("pinned", False)),
            provenance=dict(raw.get("provenance", {})),
        )


@dataclass(frozen=True)
class SupportAssembly:
    id: str
    port_id: str
    xyz_m: tuple[float, float, float]
    orientation: str = "floor_post"
    restraint_6dof: tuple[bool, bool, bool, bool, bool, bool] = (True, True, True, True, True, True)
    spring_stiffness_6dof: dict[str, float] | None = None
    spring_directions: dict[str, str | None] = field(default_factory=dict)
    baseplate: dict[str, Any] = field(default_factory=dict)
    foundation_id: str | None = None
    sleeper_id: str | None = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SupportAssembly:
        if raw.get("restraint_6dof") is None:
            raise ValueError("Support restraint_6dof requires six explicit Booleans; neither fixed nor free is inferred")
        stiff = raw.get("spring_stiffness_6dof")
        return cls(
            id=str(raw["id"]),
            port_id=str(raw["port_id"]),
            xyz_m=_f3(raw["xyz_m"], f"SupportAssembly {raw.get('id')}"),
            orientation=str(raw.get("orientation", "floor_post")),
            restraint_6dof=_b6(raw["restraint_6dof"]),
            spring_stiffness_6dof={str(k): float(v) for k, v in stiff.items()} if stiff else None,
            spring_directions={str(k): (str(v) if v is not None else None) for k, v in (raw.get("spring_directions") or {}).items()},
            baseplate=dict(raw.get("baseplate", {})),
            foundation_id=str(raw["foundation_id"]) if raw.get("foundation_id") is not None else None,
            sleeper_id=str(raw["sleeper_id"]) if raw.get("sleeper_id") is not None else None,
        )


@dataclass(frozen=True)
class FoundationSpec:
    id: str
    foundation_type: str
    support_ids: tuple[str, ...]
    center_xz_m: tuple[float, float] = (0.0, 0.0)
    B_m: float = 1.8
    L_m: float = 1.8
    h_m: float = 0.45
    pedestal_m: float = 0.45
    pedestal_h_m: float = 0.50
    column_offsets_xz_m: tuple[tuple[float, float], ...] = ()
    overburden_m: float = 0.30
    q_allow_kpa: float | None = None
    soil_k_kn_m3: float | None = None
    soil_gamma_kn_m3: float = 18.0
    soil_gamma_sat_kn_m3: float | None = None
    mu_soil: float | None = None
    gwt_depth_m: float | None = None
    fcu_mpa: float = 35.0
    fy_mpa: float = 460.0
    cover_mm: float = 50.0
    rebar_layout: dict[str, Any] | None = None
    uls_dead_factor: float | None = None
    uls_water_factor: float | None = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> FoundationSpec:
        ft = str(raw["foundation_type"]).lower()
        if ft not in VALID_FOUNDATION_TYPES:
            raise ValueError(f"Unsupported foundation_type: {ft}")
        return cls(
            id=str(raw["id"]),
            foundation_type=ft,
            support_ids=tuple(str(s) for s in raw.get("support_ids", ())),
            center_xz_m=_f2(raw.get("center_xz_m", (0.0, 0.0)), "center_xz_m"),
            B_m=float(raw.get("B_m", 1.8)),
            L_m=float(raw.get("L_m", 1.8)),
            h_m=float(raw.get("h_m", 0.45)),
            pedestal_m=float(raw.get("pedestal_m", 0.45)),
            pedestal_h_m=float(raw.get("pedestal_h_m", 0.50)),
            column_offsets_xz_m=tuple(_f2(pt, "column_offset") for pt in raw.get("column_offsets_xz_m", ())),
            overburden_m=float(raw.get("overburden_m", 0.30)),
            q_allow_kpa=float(raw["q_allow_kpa"]) if raw.get("q_allow_kpa") is not None else None,
            soil_k_kn_m3=float(raw["soil_k_kn_m3"]) if raw.get("soil_k_kn_m3") is not None else None,
            soil_gamma_kn_m3=float(raw.get("soil_gamma_kn_m3", 18.0)),
            soil_gamma_sat_kn_m3=float(raw["soil_gamma_sat_kn_m3"]) if raw.get("soil_gamma_sat_kn_m3") is not None else None,
            mu_soil=float(raw["mu_soil"]) if raw.get("mu_soil") is not None else None,
            gwt_depth_m=float(raw["gwt_depth_m"]) if raw.get("gwt_depth_m") is not None else None,
            fcu_mpa=float(raw.get("fcu_mpa", 35.0)),
            fy_mpa=float(raw.get("fy_mpa", 460.0)),
            cover_mm=float(raw.get("cover_mm", 50.0)),
            rebar_layout=dict(raw["rebar_layout"]) if raw.get("rebar_layout") is not None else None,
            uls_dead_factor=float(raw["uls_dead_factor"]) if raw.get("uls_dead_factor") is not None else None,
            uls_water_factor=float(raw["uls_water_factor"]) if raw.get("uls_water_factor") is not None else None,
        )


@dataclass(frozen=True)
class SleeperSpec:
    id: str
    sleeper_type: str
    p1_xyz_m: tuple[float, float, float]
    p2_xyz_m: tuple[float, float, float]
    width_m: float = 0.40
    depth_m: float = 0.35
    section: str | None = None
    pedestal_stations_m: tuple[float, ...] = ()
    soil_k_kn_m3: float | None = None
    q_allow_kpa: float | None = None
    mu_soil: float | None = None
    fcu_mpa: float = 35.0
    fy_mpa: float = 460.0
    cover_mm: float = 40.0
    rebar_layout: dict[str, Any] | None = None
    foundation_ids: tuple[str, ...] = ()
    coupled_tie_ids: tuple[str, ...] = ()
    concrete_E_mpa: float | None = None
    unit_weight_kn_m3: float | None = None
    pedestal_restraints: dict[str, str] | None = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SleeperSpec:
        st = str(raw["sleeper_type"]).lower()
        if st not in VALID_SLEEPER_TYPES:
            raise ValueError(f"Unsupported sleeper_type: {st}")
        return cls(
            id=str(raw["id"]),
            sleeper_type=st,
            p1_xyz_m=_f3(raw["p1_xyz_m"], "p1_xyz_m"),
            p2_xyz_m=_f3(raw["p2_xyz_m"], "p2_xyz_m"),
            width_m=float(raw.get("width_m", 0.40)),
            depth_m=float(raw.get("depth_m", 0.35)),
            section=str(raw["section"]) if raw.get("section") is not None else None,
            pedestal_stations_m=tuple(float(v) for v in raw.get("pedestal_stations_m", ())),
            soil_k_kn_m3=float(raw["soil_k_kn_m3"]) if raw.get("soil_k_kn_m3") is not None else None,
            q_allow_kpa=float(raw["q_allow_kpa"]) if raw.get("q_allow_kpa") is not None else None,
            mu_soil=float(raw["mu_soil"]) if raw.get("mu_soil") is not None else None,
            fcu_mpa=float(raw.get("fcu_mpa", 35.0)),
            fy_mpa=float(raw.get("fy_mpa", 460.0)),
            cover_mm=float(raw.get("cover_mm", 40.0)),
            rebar_layout=dict(raw["rebar_layout"]) if raw.get("rebar_layout") is not None else None,
            foundation_ids=tuple(str(s) for s in raw.get("foundation_ids", ())),
            coupled_tie_ids=tuple(str(s) for s in raw.get("coupled_tie_ids", ())),
            concrete_E_mpa=float(raw["concrete_E_mpa"]) if raw.get("concrete_E_mpa") is not None else None,
            unit_weight_kn_m3=float(raw["unit_weight_kn_m3"]) if raw.get("unit_weight_kn_m3") is not None else None,
            pedestal_restraints=raw.get("pedestal_restraints"),
        )


@dataclass(frozen=True)
class InterfaceLoad:
    id: str
    label: str
    target_type: str
    target_id: str
    xyz_m: tuple[float, float, float]
    station_ratio: float | None = None
    interface_kind: str = "shoe"
    friction_mu: float | None = None
    eccentricity_xyz_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    actions_by_case: dict[str, dict[str, float]] = field(default_factory=dict)
    action_reference: str | None = None  # target (already transported) or interface (transport r x F)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> InterfaceLoad:
        ik = str(raw.get("interface_kind", "shoe")).lower()
        if ik not in VALID_INTERFACE_KINDS:
            raise ValueError(f"Unsupported interface_kind: {ik}")
        cases: dict[str, dict[str, float]] = {}
        for cname, comps in (raw.get("actions_by_case") or {}).items():
            cases[str(cname)] = {str(k): float(v) for k, v in comps.items()}
        return cls(
            id=str(raw["id"]),
            label=str(raw.get("label", raw["id"])),
            target_type=str(raw.get("target_type", "port")),
            target_id=str(raw["target_id"]),
            xyz_m=_f3(raw["xyz_m"], f"InterfaceLoad {raw.get('id')}"),
            station_ratio=float(raw["station_ratio"]) if raw.get("station_ratio") is not None else None,
            interface_kind=ik,
            friction_mu=float(raw["friction_mu"]) if raw.get("friction_mu") is not None else None,
            eccentricity_xyz_m=_f3(raw.get("eccentricity_xyz_m", (0.0, 0.0, 0.0)), "eccentricity_xyz_m"),
            actions_by_case=cases,
            action_reference=raw.get("action_reference"),
        )


@dataclass(frozen=True)
class ProjectModel:
    schema: str = WORKBENCH_SCHEMA_V2
    project_id: str = "PS-101"
    units: str = "kN-m-deg"
    axes: dict[str, str] = field(default_factory=lambda: {"X": "transverse", "Y": "vertical", "Z": "longitudinal"})
    code_basis: str = "BS5950_BS8110_LEGACY"
    grade: str = "S275"
    weld_leg_mm: float = 8.0
    analysis: AnalysisSettings = field(default_factory=AnalysisSettings)
    grid: GridSpec = field(default_factory=GridSpec)
    array_defs: tuple[ArrayDef, ...] = ()
    array_instances: tuple[ArrayInstance, ...] = ()
    joint_ports: tuple[JointPort, ...] = ()
    members: tuple[PhysicalMember, ...] = ()
    supports: tuple[SupportAssembly, ...] = ()
    foundations: tuple[FoundationSpec, ...] = ()
    sleepers: tuple[SleeperSpec, ...] = ()
    interface_loads: tuple[InterfaceLoad, ...] = ()
    member_line_loads: tuple[MemberLineLoad, ...] = ()
    load_cases: dict[str, dict[str, Any]] = field(default_factory=dict)
    load_combinations: dict[str, dict[str, dict[str, float]]] = field(default_factory=dict)
    custom_sections: tuple[dict[str, Any], ...] = ()
    design_opts: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    revision: int = 1

    def to_dict(self) -> dict[str, Any]:
        record=asdict(self)
        if not self.member_line_loads:record.pop("member_line_loads",None)
        if not self.load_cases:record.pop("load_cases",None)
        for sleeper in record["sleepers"]:
            if sleeper["pedestal_restraints"] is None:
                del sleeper["pedestal_restraints"]
        return record

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, allow_nan=False)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ProjectModel:
        from core.workbench_raw_contract import raw_contract_errors
        errors=raw_contract_errors(raw)
        if errors:
            raise ValueError("Raw workbench input HOLD: " + "; ".join(f"{path}: {msg}" for path,msg in errors))
        schema = str(raw.get("schema", WORKBENCH_SCHEMA_V2))
        if schema != WORKBENCH_SCHEMA_V2:
            raise ValueError(f"Unsupported workbench schema: {schema}")
        combos = {
            cls_name: {str(cn): {str(lc): float(f) for lc, f in facs.items()} for cn, facs in cmap.items()}
            for cls_name, cmap in (raw.get("load_combinations") or {}).items()
        }
        return cls(
            schema=schema,
            project_id=str(raw.get("project_id", "PS-101")),
            units=str(raw.get("units", "kN-m-deg")),
            axes={str(k): str(v) for k, v in (raw.get("axes") or {"X": "transverse", "Y": "vertical", "Z": "longitudinal"}).items()},
            code_basis=str(raw.get("code_basis", "BS5950_BS8110_LEGACY")),
            grade=str(raw.get("grade", "S275")),
            weld_leg_mm=float(raw.get("weld_leg_mm", 8.0)),
            analysis=AnalysisSettings(**(raw.get("analysis") or {})),
            grid=GridSpec.from_dict(raw.get("grid")),
            array_defs=tuple(ArrayDef.from_dict(a) for a in raw.get("array_defs", ())),
            array_instances=tuple(ArrayInstance.from_dict(a) for a in raw.get("array_instances", ())),
            joint_ports=tuple(JointPort.from_dict(j) for j in raw.get("joint_ports", ())),
            members=tuple(PhysicalMember.from_dict(m) for m in raw.get("members", ())),
            supports=tuple(SupportAssembly.from_dict(s) for s in raw.get("supports", ())),
            foundations=tuple(FoundationSpec.from_dict(f) for f in raw.get("foundations", ())),
            sleepers=tuple(SleeperSpec.from_dict(s) for s in raw.get("sleepers", ())),
            interface_loads=tuple(InterfaceLoad.from_dict(l) for l in raw.get("interface_loads", ())),
            member_line_loads=tuple(MemberLineLoad.from_dict(l) for l in raw.get("member_line_loads", ())),
            load_cases={case: dict(data) for case, data in raw.get("load_cases", {}).items()},
            load_combinations=combos,
            custom_sections=tuple(dict(c) for c in raw.get("custom_sections", ())),
            design_opts=dict(raw.get("design_opts", {})),
            metadata=dict(raw.get("metadata", {})),
            revision=int(raw.get("revision", 1)),
        )


def validate_port_intent(model: ProjectModel, tol_m: float = 1e-6) -> None:
    """Enforce explicit JointPort bindings without silent global coordinate merging."""
    ports = {p.id: p for p in model.joint_ports}
    if len(ports) != len(model.joint_ports):
        raise ValueError("Duplicate JointPort id in workbench model")
    for m in model.members:
        if m.ni_port not in ports or m.nj_port not in ports:
            raise ValueError(f"Member {m.id} references undeclared JointPort ({m.ni_port}, {m.nj_port})")
        if m.ni_port == m.nj_port or m.length_m <= tol_m:
            raise ValueError(f"Zero-length or degenerate member {m.id}")
        pi = ports[m.ni_port].xyz_m
        pj = ports[m.nj_port].xyz_m
        if math.dist((m.xi_m, m.yi_m, m.zi_m), pi) > tol_m or math.dist((m.xj_m, m.yj_m, m.zj_m), pj) > tol_m:
            raise ValueError(f"Member {m.id} coordinates do not match declared JointPort coordinates within {tol_m} m")
    for sp in model.supports:
        if sp.port_id not in ports:
            raise ValueError(f"SupportAssembly {sp.id} references undeclared JointPort {sp.port_id}")
        if math.dist(sp.xyz_m, ports[sp.port_id].xyz_m) > tol_m:
            raise ValueError(f"SupportAssembly {sp.id} coordinates mismatch JointPort {sp.port_id}")


def validate_draft(model: ProjectModel) -> list[str]:
    """Allow incomplete save/export while reporting explicit unresolved engineering gaps."""
    gaps: list[str] = []
    if model.metadata.get("staad_import_draft"):
        gaps.append("UNRESOLVED_STAAD_IMPORT: source elastic model only; catalogue identity, materials and design combination roles require explicit review")
    if model.metadata.get("uxml_geometry_draft") or any(p.connection_kind == "uxml_unresolved" for p in model.joint_ports):
        gaps.append("UNRESOLVED_UXML_STRUCTURAL_INTENT: geometry draft only; explicit connection/support and load basis required")
    if model.code_basis not in VALID_CODE_BASES:
        raise ValueError(f"Unsupported code_basis: {model.code_basis}")
    validate_port_intent(model)
    if not model.members and not model.sleepers:
        gaps.append("UNRESOLVED_MODEL_GEOMETRY: no structural members or sleepers defined")
    if not model.supports and not model.sleepers:
        gaps.append("UNRESOLVED_BOUNDARY_SUPPORTS: no supports or sleepers defined")
    for f in model.foundations:
        if f.q_allow_kpa is None:
            gaps.append(f"UNRESOLVED_GEOTECH_BEARING ({f.id}): allowable bearing capacity q_allow_kpa not supplied")
        if f.mu_soil is None:
            gaps.append(f"UNRESOLVED_GEOTECH_SLIDING ({f.id}): soil friction mu_soil not supplied")
    for sl in model.sleepers:
        if sl.sleeper_type == "ground_winkler_rc" and sl.soil_k_kn_m3 is None:
            gaps.append(f"UNRESOLVED_SOIL_STIFFNESS ({sl.id}): explicit Winkler k_s not supplied")
    from core.workbench_validation import validate_contract
    gaps.extend("INVALID_MODEL: " + x for x in validate_contract(model))
    from core.us_code_basis import us_basis_gaps
    gaps.extend(us_basis_gaps(model))
    return gaps


def validate_solve_ready(model: ProjectModel) -> dict[str, Any]:
    """Fail-closed validation required before launching FEA solver."""
    if model.metadata.get("staad_import_draft"):
        raise ValueError("STAAD imported draft: design admission held; use the separate source elastic analysis or explicitly reconcile project mechanics and design basis.")
    if model.code_basis == "AISC360_ACI318_GULF":
        raise ValueError("Code basis AISC360_ACI318_GULF is NOT_YET_QUALIFIED; select BS5950_BS8110_LEGACY or EUROCODE_EN1993_EN1992.")
    if model.metadata.get("uxml_geometry_draft") or any(p.connection_kind == "uxml_unresolved" for p in model.joint_ports):
        raise ValueError("UXML geometry draft: structural connectivity, releases, supports, loads and material basis require explicit engineering review before analysis.")
    gaps = validate_draft(model)
    from core.us_code_basis import us_basis_gaps
    us_gaps=us_basis_gaps(model)
    if us_gaps: raise ValueError("; ".join(us_gaps))
    model.analysis.validate()
    if not model.members:
        raise ValueError("Cannot solve empty structural member graph")
    if not model.supports:
        raise ValueError("Cannot solve structural model with zero supports")
    from core.workbench_validation import validate_contract
    invalid = validate_contract(model)
    if invalid:
        raise ValueError("Invalid analytical model: " + "; ".join(invalid))
    sec_db = dict(BS_SECTIONS)
    for c in model.custom_sections:
        sec = validate_custom_section(c, allow_us_wt=model.code_basis=="AISC360_ASCE7_ACI318",allow_us_hss=model.code_basis=="AISC360_ASCE7_ACI318")
        from core.aisc_benchmark_sections import is_aisc_reference
        if is_aisc_reference(sec.name) and sec.name in sec_db:
            raise ValueError("Duplicate AISC source identity: "+sec.name)
        sec_db[sec.name] = sec
    verify_declared(bindings(workbench_names(model)),model.metadata.get("published_section_bindings"))
    sec_db=with_selected(sec_db,workbench_names(model))
    for m in model.members:
        if m.section not in sec_db:
            raise ValueError(f"Unknown section {m.section} on member {m.id}")
        for le_val, lbl in ((m.Le_x_m, "Le_x_m"), (m.Le_y_m, "Le_y_m"), (m.L_ltb_m, "L_ltb_m")):
            if le_val is not None and (not math.isfinite(le_val) or le_val <= 0):
                raise ValueError(f"Invalid positive buckling length {lbl} on {m.id}")
    return {"gaps": gaps, "sections": sec_db}


def compute_model_hashes(model: ProjectModel) -> dict[str, str]:
    """Separate geometry, stiffness, and load SHA-256 signatures for cache & provenance custody."""
    cat_bundle = catalog_sha256_bundle(code_basis=model.code_basis, grade=model.grade)
    geom_obj = {
        "grid": asdict(model.grid),
        "array_defs": [asdict(a) for a in model.array_defs],
        "array_instances": [asdict(a) for a in model.array_instances],
        "sections_sha256": cat_bundle["sections_sha256"],
        "section_geometry": [{"id":m.id,"section":m.section,"rotation":m.rotation_deg,"rotated_90":m.rotated_90} for m in model.members],
        "custom_sections": model.custom_sections,
        "joint_ports": [{"id": p.id, "xyz_m": p.xyz_m, "ecc": p.eccentric_offset_xyz_m} for p in model.joint_ports],
        "members": [{"id": m.id, "ni": m.ni_port, "nj": m.nj_port, "xi": m.xi_m, "yi": m.yi_m, "zi": m.zi_m, "xj": m.xj_m, "yj": m.yj_m, "zj": m.zj_m} for m in model.members],
        "supports": [{"id": s.id, "port": s.port_id, "xyz": s.xyz_m, "ori": s.orientation, "baseplate":s.baseplate,"foundation":s.foundation_id,"sleeper":s.sleeper_id} for s in model.supports],
        "foundations": [{"id": f.id, "type": f.foundation_type, "B": f.B_m, "L": f.L_m, "h": f.h_m, "center": f.center_xz_m,"pedestal_m":f.pedestal_m,"pedestal_h_m":f.pedestal_h_m,"column_offsets":f.column_offsets_xz_m} for f in model.foundations],
        "sleepers": [{"id": s.id, "type": s.sleeper_type, "p1": s.p1_xyz_m, "p2": s.p2_xyz_m, "w": s.width_m, "d": s.depth_m,"section":s.section,"pedestal_stations":s.pedestal_stations_m} for s in model.sleepers],
    }
    published=verify_declared(bindings(workbench_names(model)),model.metadata.get("published_section_bindings"))
    if published: geom_obj["published_section_bindings"]=published
    stiff_obj = {
        "geom": geom_obj,
        "E": model.analysis.elastic_modulus_mpa,
        "code_basis": model.code_basis,
        "foundation_soil": [{"id":f.id,"k":f.soil_k_kn_m3} for f in model.foundations],
        "sleeper_soil": [{"id":s.id,"k":s.soil_k_kn_m3, **({"pedestal_restraints":s.pedestal_restraints} if s.pedestal_restraints is not None else {})} for s in model.sleepers],
        "nu": model.analysis.poisson_ratio,
        "sections_sha256": cat_bundle["sections_sha256"],
        "custom_sections": model.custom_sections,
        "member_stiffness": [{"id": m.id, "sec": m.section, "rot": m.rotation_deg, "r90": m.rotated_90, "ri": m.releases_i, "rj": m.releases_j, "pin": m.pinned} for m in model.members],
        "port_stiffness": [{"id": p.id, "rel": p.releases_6dof, "k": p.stiffness_6dof} for p in model.joint_ports],
        "support_restraints": [{"id": s.id, "dof": s.restraint_6dof, "k": s.spring_stiffness_6dof, "dir": s.spring_directions} for s in model.supports],
    }
    load_obj = {
        "interface_loads": [asdict(l) for l in model.interface_loads],
        "load_combinations": model.load_combinations,
        "gravity_m_s2": model.analysis.gravity_m_s2,
        "hydrotest_basis": model.analysis.hydrotest_basis,
        "seismic_z_ratio": model.analysis.seismic_z_ratio,
        "combinations_json": model.analysis.combinations_json,
        "include_self_weight": model.metadata.get("include_self_weight", True),
    }

    if model.member_line_loads:load_obj["member_line_loads"]=[asdict(l) for l in model.member_line_loads]
    if model.load_cases:load_obj["load_cases"]=model.load_cases
    if model.metadata.get("analysis_method") == "timoshenko":
        stiff_obj["analysis_method"] = "timoshenko"
        stiff_obj["timoshenko_shear_areas"] = model.design_opts.get("timoshenko_shear_areas", {})
    truss_ids=[m.id for m in model.members if m.provenance.get("analysis_member_kind")=="TRUSS"]
    if truss_ids:
        load_obj["authored_truss_members"]=truss_ids
        stiff_obj["authored_truss_members"]=truss_ids

    def _digest(o: Any) -> str:
        s = json.dumps(_numeric_canonical(o), sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(s.encode("utf-8")).hexdigest()

    full_obj = {
        "model": model.to_dict(),
        "catalogs": cat_bundle,
    }
    if published: full_obj["published_section_bindings"]=published
    # Ignore transient revision counter in semantic canonical hash so pure undo/redo restores exact digest.
    full_obj["model"]["revision"] = 0
    return {
        "geometry_sha256": _digest(geom_obj),
        "stiffness_sha256": _digest(stiff_obj),
        "load_sha256": _digest(load_obj),
        "canonical_sha256": _digest(full_obj),
    }
