"""Validate the original workbench-v2 wire model before parser coercion.

Typed dataclasses and visible starter/template construction remain unchanged.
A raw project must explicitly declare the critical engineering basis, restraint
and actions. No automatic migration or default insertion for an imported model.
"""
from __future__ import annotations
import json
import math
import re

SCHEMA="steel-sections/workbench-v2"
AXES={"X":"transverse","Y":"vertical","Z":"longitudinal"}
CODES={"BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992","AISC360_ACI318_GULF","AISC360_ASCE7_ACI318"}
CASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+.-]{0,31}")
CASE_TYPES = {"gravity", "pipe", "operating", "thermal", "wind", "seismic", "other"}


def _number(value):
    try:
        return type(value) in (int,float) and math.isfinite(value)
    except OverflowError:
        return False


def raw_contract_errors(raw):
    errors=[]
    def error(path,msg):
        errors.append((path,msg))
    def obj(v,p):
        if not isinstance(v,dict):
            error(p,"must be a JSON object")
            return {}
        return v
    def number(v,p,nullable=False):
        if nullable and v is None:
            return
        if not _number(v):
            error(p,"must be a finite JSON number; no Boolean, blank or numeric string")
    def text(v,p):
        if not isinstance(v,str) or not v.strip() or v!=v.strip():
            error(p,"must be explicitly supplied as nonempty text")
    def vector(v,p,n=None,flags=False):
        if not isinstance(v,(list,tuple)) or (n is not None and len(v)!=n):
            error(p,f"must be an explicit {n if n is not None else ''}-element vector")
            return
        if flags:
            if not all(type(x) is bool for x in v):
                error(p,"must contain exactly six JSON Boolean DOFs")
        else:
            for i,x in enumerate(v):number(x,f"{p}/{i}")
    def fields(row,p,required=(),optional=(),nullable=()):
        for k in required:number(row.get(k),f"{p}/{k}")
        for k in optional:
            if k in row:number(row[k],f"{p}/{k}")
        for k in nullable:
            if k in row:number(row[k],f"{p}/{k}",nullable=True)
    def flags_if(row,p,keys):
        for k in keys:
            if k in row:vector(row[k],f"{p}/{k}",6,True)
    def booleans(row,p,keys):
        for k in keys:
            if k in row and type(row[k]) is not bool:error(f"{p}/{k}","must be a JSON Boolean")
    def numeric_map(v,p):
        if v is not None:
            for k,x in obj(v,p).items():number(x,f"{p}/{k}")
    def combos(v,p):
        if v is None:return  # explicitly selected legacy named combination basis
        for g,rows in obj(v,p).items():
            for name,factors in obj(rows,f"{p}/{g}").items():
                for case,val in obj(factors,f"{p}/{g}/{name}").items():
                    number(val,f"{p}/{g}/{name}/{case}")
    raw=obj(raw,"$")
    if raw.get("schema")!=SCHEMA:error("$/schema","explicit supported workbench-v2 schema required")
    if raw.get("units")!="kN-m-deg":error("$/units","explicit kN-m-deg required; no inferred conversion")
    if raw.get("axes")!=AXES:error("$/axes","explicit global axis convention required")
    code,grade=raw.get("code_basis"),raw.get("grade")
    if not isinstance(code,str) or code not in CODES:error("$/code_basis","explicit supported code basis required")
    text(grade,"$/grade")
    if isinstance(code,str) and code in CODES and isinstance(grade,str) and grade:
        from core.engineering_db import MATERIALS_CATALOG
        grades=MATERIALS_CATALOG["bases"].get(code,{}).get("steel_grades",{})
        if grades and grade not in grades:error("$/grade","grade must belong to the declared code basis catalogue")
        from core.us_code_basis import US_CODE, GRADES
        if code==US_CODE and grade not in GRADES:error("$/grade","grade must be an explicit US material designation or PROJECT_UNVERIFIED")
    if "load_combinations" not in raw:error("$/load_combinations","explicit combination basis required (null selects visible legacy named cases)")
    else:combos(raw["load_combinations"],"$/load_combinations")
    declarations = obj(raw.get("load_cases", {}), "$/load_cases")
    for case, data in declarations.items():
        p = f"$/load_cases/{case}"
        if (not isinstance(case, str) or not CASE_ID.fullmatch(case)
                or case.startswith(("PCD_", "PCD-", "ENVW_", "ENVS_", "ENVR_")) or case in {"constructor", "prototype"}):
            error(p, "use an unreserved case ID of up to 32 letters, digits, +, -, . or _")
        data = obj(data, p)
        if data.keys() != {"name", "category", "zero"}:
            error(p, "declare a name, category and explicit zero-load flag")
        text(data.get("name"), p + "/name")
        category = data.get("category")
        if not isinstance(category, str) or category not in CASE_TYPES:
            error(p + "/category", "select a supported load case category")
        if type(data.get("zero")) is not bool:
            error(p + "/zero", "must be an explicit JSON Boolean")
    fields(raw,"$",optional=("weld_leg_mm","revision"))
    analysis=obj(raw["analysis"],"$/analysis") if "analysis" in raw else {}
    fields(analysis,"$/analysis",optional=("elastic_modulus_mpa","poisson_ratio","gravity_m_s2","seismic_z_ratio","cantilever_deflection_ratio","portal_deflection_ratio"))
    legacy=analysis.get("combinations_json")
    if legacy:
        if not isinstance(legacy,str):error("$/analysis/combinations_json","must be JSON text")
        else:
            try:combos(json.loads(legacy),"$/analysis/combinations_json")
            except (ValueError,TypeError):error("$/analysis/combinations_json","invalid explicit legacy factor JSON")
    grid=obj(raw["grid"],"$/grid") if "grid" in raw else {}
    for k in ("x_stations_m","y_elevations_m","z_stations_m"):
        if k in grid:vector(grid[k],f"$/grid/{k}")
    def rows(collection):
        seq=raw.get(collection,[])
        if not isinstance(seq,(list,tuple)):
            error(f"$/{collection}","must be a list of explicit records")
            return
        for i,row in enumerate(seq):
            p=f"$/{collection}/{i}"
            row=obj(row,p)
            text(row.get("id"),p+"/id")
            yield row,p
    for row,p in rows("array_instances"):
        text(row.get("array_def_id"),p+"/array_def_id")
        if "station_xyz_m" in row:vector(row["station_xyz_m"],p+"/station_xyz_m",3)
        booleans(row,p,("detached",))
    for row,p in rows("joint_ports"):
        vector(row.get("xyz_m"),p+"/xyz_m",3)
        if "eccentric_offset_xyz_m" in row:vector(row["eccentric_offset_xyz_m"],p+"/eccentric_offset_xyz_m",3)
        flags_if(row,p,("releases_6dof",))
        numeric_map(row.get("stiffness_6dof"),p+"/stiffness_6dof")
    for row,p in rows("members"):
        for k in ("ni_port","nj_port","section","role"):text(row.get(k),p+"/"+k)
        fields(row,p,required=("xi_m","yi_m","zi_m","xj_m","yj_m","zj_m"),optional=("rotation_deg",),nullable=("Le_x_m","Le_y_m","L_ltb_m"))
        booleans(row,p,("rotated_90","is_cantilever","pinned"))
        flags_if(row,p,("releases_i","releases_j"))
        for k,v in obj(row.get("restraint_directions",{}),p+"/restraint_directions").items():
            if type(v) is not bool:error(p+"/restraint_directions/"+k,"must be a JSON Boolean")
    for row,p in rows("supports"):
        text(row.get("port_id"),p+"/port_id")
        vector(row.get("xyz_m"),p+"/xyz_m",3)
        vector(row.get("restraint_6dof"),p+"/restraint_6dof",6,True)
        numeric_map(row.get("spring_stiffness_6dof"),p+"/spring_stiffness_6dof")
    for row,p in rows("interface_loads"):
        text(row.get("target_type"),p+"/target_type")
        text(row.get("target_id"),p+"/target_id")
        vector(row.get("xyz_m"),p+"/xyz_m",3)
        vector(row.get("eccentricity_xyz_m"),p+"/eccentricity_xyz_m",3)
        fields(row,p,nullable=("station_ratio","friction_mu"))
        if row.get("target_type") in ("sleeper","member"):number(row.get("station_ratio"),p+"/station_ratio")
        ref=row.get("action_reference")
        offset=row.get("eccentricity_xyz_m")
        if "action_reference" not in row or ref not in (None,"target","interface") or ref is None and (not isinstance(offset,(list,tuple)) or len(offset)!=3 or any(x!=0 for x in offset)):
            error(p+"/action_reference","explicit target/interface datum required; a declared null is only unambiguous at zero offset")
        actions=obj(row.get("actions_by_case"),p+"/actions_by_case")
        for case,cs in actions.items():
            text(case,p+"/actions_by_case")
            for k,v in obj(cs,p+"/actions_by_case/"+case).items():number(v,p+"/actions_by_case/"+case+"/"+k)
    for row,p in rows("member_line_loads"):
        try:
            from core.member_line_load import MemberLineLoad
            MemberLineLoad.from_dict(row)
        except (TypeError,ValueError,OverflowError) as exc:
            error(p,str(exc))
    for row,p in rows("foundations"):
        if "center_xz_m" in row:vector(row["center_xz_m"],p+"/center_xz_m",2)
        if "column_offsets_xz_m" in row:
            offsets=row["column_offsets_xz_m"]
            if not isinstance(offsets,(list,tuple)):error(p+"/column_offsets_xz_m","must be an array")
            else:
                for i,x in enumerate(offsets):vector(x,f"{p}/column_offsets_xz_m/{i}",2)
        fields(row,p,optional=("B_m","L_m","h_m","pedestal_m","pedestal_h_m","overburden_m","soil_gamma_kn_m3","fcu_mpa","fy_mpa","cover_mm"),nullable=("q_allow_kpa","soil_k_kn_m3","soil_gamma_sat_kn_m3","mu_soil","gwt_depth_m","uls_dead_factor","uls_water_factor"))
    for row,p in rows("sleepers"):
        vector(row.get("p1_xyz_m"),p+"/p1_xyz_m",3);vector(row.get("p2_xyz_m"),p+"/p2_xyz_m",3)
        if "pedestal_stations_m" in row:vector(row["pedestal_stations_m"],p+"/pedestal_stations_m")
        fields(row,p,optional=("width_m","depth_m","fcu_mpa","fy_mpa","cover_mm"),nullable=("soil_k_kn_m3","q_allow_kpa","mu_soil","concrete_E_mpa","unit_weight_kn_m3"))
    meta=obj(raw.get("metadata",{}),"$/metadata")
    booleans(meta,"$/metadata",("include_self_weight","skip_steel_design","bypass_stiffness_cache"))
    fields(meta,"$/metadata",optional=("large_translation_warning_ratio","defl_ref_m","p_delta_max_iter"))
    if "uniform_member_loads" in meta:
        error("$/metadata/uniform_member_loads","Obsolete draft UDL record: explicitly convert to canonical member_line_loads; dual representations are not allowed")
    if not errors:
        from core.workbench_banded_wind import banded_wind_errors
        errors.extend(("$/metadata/banded_wind_receipts",msg) for msg in banded_wind_errors(raw,require_combinations=False))
        from core.environmental_wind_contract import environmental_wind_errors
        errors.extend(("$/metadata/environmental_wind_receipts",msg) for msg in environmental_wind_errors(raw,require_combinations=False))
        from core.environmental_seismic_contract import environmental_seismic_errors
        errors.extend(("$/metadata/environmental_seismic_receipts",msg) for msg in environmental_seismic_errors(raw,require_combinations=False))
        from core.environmental_external_contract import external_action_errors
        errors.extend(("$/metadata/environmental_external_receipts",msg) for msg in external_action_errors(raw,require_combinations=False))
    return errors
