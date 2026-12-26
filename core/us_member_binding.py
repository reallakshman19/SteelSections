"""Additional independent source-declared AISC member checks; no overall design.

G6 minor shear, E3 flexural compression, F2,F3,F6 scoped flexure, and
E4 axial WT compression. No general Chapter C or combined-design qualification.
All bind exact actual FE section and case.
"""
import math
from core.workbench_schema import validate_solve_ready
from core.us_binding_basis import member_basis_sha
from core.published_supplement import is_elastic_reference
from core.us_member_eg import positive,g21_g6_yielding_shear,e3_flexural_compression

KINDS=("WCOMP","WCOMP16","G6","G5","E3","F2Y","F2LTB","F2LTB16","F3","F6","E4","H3T","H3C","H1B16")
FIELDS={"WCOMP16":("bf_mm","tf_mm","d_mm","tw_mm","ag_mm2","rx_mm","ry_mm","ix_mm4","iy_mm4","j_mm4"),"WCOMP":("bf_mm","tf_mm","d_mm","tw_mm","ag_mm2","rx_mm","ry_mm","ix_mm4","iy_mm4","j_mm4"),"G6":("bf_mm","tf_mm"),"E3":("bf_mm","tf_mm","d_mm","tw_mm","ag_mm2","rx_mm","ry_mm"),"F2Y":("bf_mm","tf_mm","d_mm","tw_mm","ry_mm","zx_mm3"),"F2LTB":("bf_mm","tf_mm","d_mm","tw_mm","ry_mm","zx_mm3","sx_mm3","j_mm4"),"F3":("bf_mm","tf_mm","d_mm","tw_mm","zx_mm3","sx_mm3"),"F6":("bf_mm","tf_mm","sy_mm3","zy_mm3"),"E4":("bf_mm","tf_mm","d_mm","tw_mm","ag_mm2","rx_mm","ry_mm","ix_mm4","iy_mm4","j_mm4"),"H3T":("d_mm","tw_mm","bf_mm","tf_mm","ix_mm4","iy_mm4","j_mm4"),"H3C":("d_mm","tw_mm","bf_mm","tf_mm","ix_mm4","iy_mm4","j_mm4")}
FIELDS["G5"]=("d_mm","tw_mm","ag_mm2")
FIELDS["F2LTB16"]=FIELDS["F2LTB"]
from core.us_h1b16 import GEOMETRY as H1B16_GEOMETRY
FIELDS["H1B16"]=H1B16_GEOMETRY
LEGACY_2016={"WCOMP16","F2LTB16","H1B16"}
LTB_KINDS={"F2LTB","F2LTB16"}
SCHEMA="steel-sections/us-member-binding/1"

def actual_geometry(sec):
    return {"bf_mm":sec.B*1000,"tf_mm":sec.T*1000,"d_mm":sec.D*1000,"tw_mm":sec.t*1000,"ag_mm2":sec.A*1e6,
            "rx_mm":sec.rxx*1000,"ry_mm":sec.ryy*1000,"zx_mm3":sec.Sxx*1e9 if sec.Sxx is not None else None,"sx_mm3":sec.Zxx*1e9,"j_mm4":sec.J*1e12,"ix_mm4":sec.Ixx*1e12,"iy_mm4":sec.Iyy*1e12,"sy_mm3":sec.Zyy*1e9,"zy_mm3":sec.Syy*1e9 if sec.Syy is not None else None}

def _reference(s):return isinstance(s,str) and bool(s.strip())

def prepare_member_binding(model,member_id,case_id,*,kind,fy_mpa,e_mpa,geometry,section_reference,material_reference,clear_web_ratio=None,clear_web_reference=None,lx_eff_mm=None,ly_eff_mm=None,lb_mm=None,restraint_reference=None,brace_stations_m=None,rts_mm=None,ho_mm=None,brace_station_coverage=None,continuous_brace_coverage=None,g_mpa=None,cw_mm6=None,y0_mm=None,lz_eff_mm=None,tee_property_reference=None,w_property_reference=None,w_scope_reference=None, h3_capacity_reference=None,chapter_c_reference=None,axial_compression_kn=None,axial_tension_kn=None,major_available_knm=None,minor_available_knm=None,major_shear_available_kn=None,minor_shear_available_kn=None,declared_cb=None,declared_cb_reference=None,asd_case_id=None,confirmed,sections=None,basis=None):
    from core.us_code_basis import jurisdiction_applicability
    if model.code_basis!="AISC360_ASCE7_ACI318" or model.grade not in (("ASTM A500 Gr.C",) if kind in ("H3T","H3C","G5") else ("ASTM A36","ASTM A992","ASTM A572 Gr.50","PROJECT_UNVERIFIED") if kind=="WCOMP" else ("ASTM A36","ASTM A992","ASTM A572 Gr.50")):
        raise ValueError("Explicit US rolled W/WT project grade and profile required")
    if jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":
        raise ValueError("Declared adoption editions do not match this development profile")
    if confirmed is not True or not all(_reference(x) for x in (section_reference,material_reference)) or kind not in KINDS:
        raise ValueError("Explicit source and scoped rolled W/WT applicability confirmation required")
    if kind=="G5" and model.design_opts.get("us_code_basis",{}).get("aisc")!="360-22":raise ValueError("Exact AISC 360-22 profile required")
    if case_id not in model.load_combinations.get("ULS",{}):raise ValueError("Select an exact current ULS")
    # Isolate reference editions instead of aggregating 2016 with 2022 steel capacities.
    groups=model.design_opts.get("us_member_bindings",{})
    kinds={k for member in groups.values() if isinstance(member,dict) for case in member.values() if isinstance(case,dict) for k in case} if isinstance(groups,dict) else set()
    if kind in LEGACY_2016:
        if kinds-{kind} or any(model.design_opts.get(k) for k in ("us_h_bindings","us_g2_bindings","us_tension_bindings")):
            raise ValueError("AISC 360-16 isolated comparison cannot mix with 360-22 steel bindings; use a separate scenario")
        if model.grade!="ASTM A992" or not positive(fy_mpa) or not math.isclose(fy_mpa,50*6.894757293168361,rel_tol=.001):
            raise ValueError("AISC 360-16 bounded W comparison requires source-declared ASTM A992 Fy=50 ksi")
        if str(model.metadata.get("analysis_method","linear")).lower() not in ("linear","linear_elastic"):
            raise ValueError("AISC 360-16 benchmark comparison requires actual linear elastic first-order analysis")
    elif LEGACY_2016.intersection(kinds):
        raise ValueError("Remove the isolated AISC 360-16 comparison or use a separate 360-22 scenario")
    mem=next((m for m in model.members if m.id==member_id),None)
    if mem is None:raise ValueError("Select exact current member")
    if is_elastic_reference(mem.section) or not any(c.get("name")==mem.section for c in model.custom_sections):
        raise ValueError("Use explicitly source-declared project custom W/WT section; no elastic-reference or catalogue aliases")
    sec=(sections if sections is not None else validate_solve_ready(model)["sections"])[mem.section]
    if sec.section_type not in (("WT",) if kind=="E4" else ("CHS",) if kind in ("H3T","H3C","G5") else ("UB","UC")) or not positive(fy_mpa,e_mpa) or e_mpa<=fy_mpa:raise ValueError("Explicit matching rolled W or WT material and family required")
    if not math.isclose(e_mpa,model.analysis.elastic_modulus_mpa,rel_tol=1e-9):raise ValueError("Source E differs from solved analysis E")
    g=actual_geometry(sec)
    if not isinstance(geometry,dict) or set(geometry)!=set(FIELDS[kind]):raise ValueError("Exact required source section properties missing or ambiguous")
    if any(not positive(geometry[k],g[k]) or not math.isclose(geometry[k],g[k],rel_tol=.001,abs_tol=1e-6) for k in FIELDS[kind]):
        raise ValueError("Source section properties disagree with actual solved geometry")
    r={"schema":SCHEMA,"model_basis_sha256":basis or member_basis_sha(model),"member_id":member_id,"case_id":case_id,"section":mem.section,"grade":model.grade,"method":"LRFD","kind":kind,"fy_mpa":fy_mpa,"e_mpa":e_mpa,"geometry":geometry,
       "section_reference":section_reference,"material_reference":material_reference,"clear_web_ratio":clear_web_ratio,"clear_web_reference":clear_web_reference,"lx_eff_mm":lx_eff_mm,"ly_eff_mm":ly_eff_mm,"lb_mm":lb_mm,
       "restraint_reference":restraint_reference,"confirmed":True,"source_class":"PROJECT_DECLARED_NOT_INDEPENDENTLY_VERIFIED"}
    if kind=="H1B16":
        from core.us_h1b16 import validate_scope,resistance
        validate_scope(model,mem)
        length=math.dist((mem.xi_m,mem.yi_m,mem.zi_m),(mem.xj_m,mem.yj_m,mem.zj_m))
        if (len(model.load_combinations.get("ULS",{}))!=1 or len(model.load_combinations.get("SLS",{}))!=1 or asd_case_id not in model.load_combinations.get("SLS",{}) or
            not positive(g_mpa,cw_mm6,lz_eff_mm,lx_eff_mm,ly_eff_mm,lb_mm,clear_web_ratio)
            or not all(_reference(x) for x in (w_property_reference,w_scope_reference,restraint_reference,clear_web_reference,declared_cb_reference))
            or declared_cb!=1 or any(v is not None for v in (rts_mm,ho_mm,brace_stations_m,brace_station_coverage,continuous_brace_coverage,y0_mm,tee_property_reference,h3_capacity_reference,chapter_c_reference,axial_compression_kn,axial_tension_kn,major_available_knm,minor_available_knm,major_shear_available_kn,minor_shear_available_kn))
            or not math.isclose(lb_mm,length*1000,rel_tol=1e-8)
            or not math.isclose(g_mpa,e_mpa/(2*(1+model.analysis.poisson_ratio)),rel_tol=.001)):
            raise ValueError("H1.B needs explicit independent ASD combination, source G/Cw, clear web, full unbraced length, three effective lengths and source Cb=1.0; no unrelated scope inputs")
        r.update(g_mpa=g_mpa,cw_mm6=cw_mm6,lz_eff_mm=lz_eff_mm,w_property_reference=w_property_reference,
                 w_scope_reference=w_scope_reference,physical_length_mm=length*1000,declared_cb=1.,declared_cb_reference=declared_cb_reference,
                 asd_case_id=asd_case_id,resistance_edition="360-16")
        resistance(r,"LRFD",1.)
        return r
    if asd_case_id is not None:raise ValueError("Separate ASD case belongs only to H1.B 2016")
    if kind in ("H3T","H3C","G5"):
        custom=next(c for c in model.custom_sections if c.get("name")==mem.section)
        length=math.dist((mem.xi_m,mem.yi_m,mem.zi_m),(mem.xj_m,mem.yj_m,mem.zj_m))
        if (custom.get("us_hss_wall_basis")!="ASTM_A500_B4_2_DESIGN_WALL" or not _reference(custom.get("wall_thickness_reference"))
            or sum(1 for m in model.members if (m.physical_span_id or m.id)==(mem.physical_span_id or mem.id))!=1
            or not math.isclose(float(mem.provenance.get("physical_span_m",length)),length,rel_tol=1e-8)):
            raise ValueError("Source A500 design wall and complete unsplit physical member length required")
        r.update(nominal_wall_mm=custom["nominal_wall_m"]*1000,wall_thickness_reference=custom["wall_thickness_reference"],length_mm=length*1000)
    h3_caps={"axial_compression_kn":axial_compression_kn,"axial_tension_kn":axial_tension_kn,"major_available_knm":major_available_knm,"minor_available_knm":minor_available_knm,"major_shear_available_kn":major_shear_available_kn,"minor_shear_available_kn":minor_shear_available_kn}
    if kind=="H3C":
        if str(model.metadata.get("analysis_method","linear")).lower() not in ("p_delta","p_delta_second_order","p-delta") or not positive(*h3_caps.values()) or not all(_reference(x) for x in (h3_capacity_reference,chapter_c_reference)):
            raise ValueError("H3.2 requires actual P-Delta case, declared source capacities and Chapter C basis reference")
        from core.us_h3_round import round_hss_torsion
        tc=round_hss_torsion(fy_mpa=fy_mpa,e_mpa=e_mpa,od_mm=g["d_mm"],wall_mm=g["tw_mm"],length_mm=r["length_mm"],demand_knm=0.,method="LRFD",confirmed=True)
        r.update(h3_caps,h3_capacity_reference=h3_capacity_reference,chapter_c_reference=chapter_c_reference,torsion_available_knm=tc["available_knm"])
    elif any(v is not None for v in (*h3_caps.values(),h3_capacity_reference,chapter_c_reference)):
        raise ValueError("Declared combined capacities only belong to H3.2")
    if kind in ("WCOMP","WCOMP16"):
        length=math.dist((mem.xi_m,mem.yi_m,mem.zi_m),(mem.xj_m,mem.yj_m,mem.zj_m))
        if (not positive(g_mpa,cw_mm6,lz_eff_mm,lx_eff_mm,ly_eff_mm,clear_web_ratio)
            or not all(_reference(x) for x in (w_property_reference,w_scope_reference,restraint_reference,clear_web_reference))
            or lb_mm is not None or y0_mm is not None or tee_property_reference is not None
            or sum(1 for m in model.members if (m.physical_span_id or m.id)==(mem.physical_span_id or mem.id))!=1
            or not math.isclose(float(mem.provenance.get("physical_span_m",length)),length,rel_tol=1e-8)):
            raise ValueError("W compression requires complete unsplit rolled W, explicit centered-restraint scope, source G/Cw, clear h/tw and three effective lengths")
        r.update(g_mpa=g_mpa,cw_mm6=cw_mm6,lz_eff_mm=lz_eff_mm,w_property_reference=w_property_reference,w_scope_reference=w_scope_reference,
                 analysis_g_mpa=model.analysis.elastic_modulus_mpa/(2*(1+model.analysis.poisson_ratio)))
        if kind=="WCOMP16":r.update(resistance_edition="360-16",physical_length_mm=length*1000)
    elif w_property_reference is not None or w_scope_reference is not None:
        raise ValueError("W source declarations only belong to W compression")
    if kind=="E4":
        custom=next(c for c in model.custom_sections if c.get("name")==mem.section)
        g_model=model.analysis.elastic_modulus_mpa/(2*(1+model.analysis.poisson_ratio))
        if (not positive(g_mpa,cw_mm6,lz_eff_mm) or type(y0_mm) not in (float,int) or not math.isfinite(y0_mm)
            or not math.isclose(g_model,g_mpa,rel_tol=1e-9)
            or not math.isclose(cw_mm6,custom["cw_m6"]*1e18,rel_tol=.001)
            or not math.isclose(y0_mm,custom["shear_center_y0_m"]*1000,abs_tol=1e-6,rel_tol=.001)
            or not _reference(tee_property_reference) or tee_property_reference!=custom["tee_property_reference"]):
            raise ValueError("Exact source WT shear center, warping constant/reference and solved G required")
        r.update(g_mpa=g_mpa,cw_mm6=cw_mm6,y0_mm=y0_mm,lz_eff_mm=lz_eff_mm,tee_property_reference=tee_property_reference)
    elif kind not in ("WCOMP","WCOMP16") and any(x is not None for x in (g_mpa,cw_mm6,y0_mm,lz_eff_mm,tee_property_reference)):
        raise ValueError("Tee warping and torsional effective length inputs only belong to E4")
    if kind in ("F2Y","F2LTB","F2LTB16","F3"):
        others={"F2Y","F2LTB","F2LTB16","F3"}-{kind}
        group=model.design_opts.get("us_member_bindings",{})
        member_records=group.get(member_id,{}) if isinstance(group,dict) else {}
        existing=member_records.get(case_id,{}) if isinstance(member_records,dict) else {}
        if isinstance(existing,dict) and others.intersection(existing):raise ValueError("Remove conflicting major-axis F2/F3 declarations for this member/case")
    if kind=="F3":
        if continuous_brace_coverage not in ("BOTH_FLANGES_AND_END_TWIST","CONTINUOUS_TWIST_AND_END_TWIST") or not _reference(restraint_reference):
            raise ValueError("F3 requires explicit continuous both-flange or twist restraint and end twist restraint source")
        r["continuous_brace_coverage"]=continuous_brace_coverage
    elif continuous_brace_coverage is not None:
        raise ValueError("Continuous bracing declaration only belongs to F3")
    if kind in LTB_KINDS:
        if str(model.metadata.get("analysis_method","linear")).lower() not in ("linear","linear_elastic") or mem.is_cantilever:
            raise ValueError("LTB segment envelope currently limited to explicitly braced non-cantilever linear members")
        length=math.dist((mem.xi_m,mem.yi_m,mem.zi_m),(mem.xj_m,mem.yj_m,mem.zj_m))
        if not isinstance(brace_stations_m,list) or not 2<=len(brace_stations_m)<=101 or any(type(x) not in (int,float) or not math.isfinite(x) for x in brace_stations_m) or brace_stations_m[0]!=0 or not math.isclose(brace_stations_m[-1],length,abs_tol=1e-8) or any(y-x<=1e-8 for x,y in zip(brace_stations_m,brace_stations_m[1:])):
            raise ValueError("Explicit ordered reviewed brace stations must cover the exact member from 0 to L")
        if not positive(rts_mm,ho_mm) or ho_mm>g["d_mm"] or lx_eff_mm is not None or ly_eff_mm is not None or lb_mm is not None:
            raise ValueError("Explicit source rts/ho and brace intervals; do not mix yielding-only Lb or E3 lengths")
        r.update(brace_stations_m=brace_stations_m,rts_mm=rts_mm,ho_mm=ho_mm)
        if kind=="F2LTB16":
            if not positive(clear_web_ratio) or not _reference(clear_web_reference) or brace_station_coverage is None:
                raise ValueError("360-16 F2 requires source clear web ratio and typed restraint coverage")
            if sum(1 for m in model.members if (m.physical_span_id or m.id)==(mem.physical_span_id or mem.id))!=1 or not math.isclose(float(mem.provenance.get("physical_span_m",length)),length,rel_tol=1e-8):
                raise ValueError("360-16 F2 requires complete unsplit member")
            if (declared_cb is not None and (not positive(declared_cb) or not _reference(declared_cb_reference))) or (declared_cb is None and declared_cb_reference is not None):
                raise ValueError("Declared Cb comparison needs positive value and explicit reference")
            r.update(resistance_edition="360-16",declared_cb=declared_cb,declared_cb_reference=declared_cb_reference,physical_length_mm=length*1000)
        elif declared_cb is not None or declared_cb_reference is not None:
            raise ValueError("Declared Cb comparison is isolated to explicit 360-16 F2")
        if brace_station_coverage is not None:
            allowed={"SECTION_PLUS_Y","SECTION_MINUS_Y","BOTH_FLANGES","TWIST_RESTRAINT"}
            if not isinstance(brace_station_coverage,list) or len(brace_station_coverage)!=len(brace_stations_m) or any(not isinstance(v,str) or v not in allowed for v in brace_station_coverage):
                raise ValueError("Select explicit local-section flange or twist coverage for every brace station")
            if brace_station_coverage[0]!="TWIST_RESTRAINT" or brace_station_coverage[-1]!="TWIST_RESTRAINT":
                raise ValueError("F1 support longitudinal twist restraint must be explicitly confirmed at both member ends")
            r["brace_station_coverage"]=brace_station_coverage
        _evaluate(r,g,0.0,0.0,segment={"start_m":0,"end_m":brace_stations_m[1],"peak":{"moment_knm":0},"quarters":[{"moment_knm":0}]*3})
    else:
        if declared_cb is not None or declared_cb_reference is not None:raise ValueError("Declared Cb comparison only belongs to F2LTB16")
        if any(x is not None for x in (brace_stations_m,rts_mm,ho_mm,brace_station_coverage)):raise ValueError("Explicit LTB segment inputs only belong to F2LTB")
        _evaluate(r,g,0.0,0.0)
    return r

def _evaluate(b,g,demand,torsion,segment=None):
    kind=b["kind"];fy=b["fy_mpa"];e=b["e_mpa"];ref=b["clear_web_reference"];ratio=b["clear_web_ratio"]
    lx,ly,lb=b["lx_eff_mm"],b["ly_eff_mm"],b["lb_mm"]
    if kind in ("WCOMP","WCOMP16"):
        from core.us_member_eg import w_axial_compression
        if abs(torsion)>1e-6:raise ValueError("W axial-only scope excludes applied torsion")
        result=w_axial_compression(fy_mpa=fy,e_mpa=e,g_mpa=b["g_mpa"],geometry=g,
            clear_web_ratio=ratio,cw_mm6=b["cw_mm6"],lx_eff_mm=lx,ly_eff_mm=ly,lz_eff_mm=b["lz_eff_mm"],
            demand_kn=demand,method="LRFD",confirmed=True,edition="360-16" if kind=="WCOMP16" else "360-22")
        if kind=="WCOMP16":result.update(resistance_edition="360-16",physical_length_mm=b["physical_length_mm"],declared_effective_lengths_mm={"x":lx,"y":ly,"z":b["lz_eff_mm"]})
        result.update(analysis_g_mpa=b["analysis_g_mpa"],code_calculation_g_mpa=b["g_mpa"],
                      material_status="FY_ONLY_GRADE_UNVERIFIED" if b["grade"]=="PROJECT_UNVERIFIED" else "PROJECT_DECLARED_NOT_INDEPENDENTLY_VERIFIED")
        result["scope"]+=" Material: "+result["material_status"]+". Code calculation G = "+format(b["g_mpa"],".6g")+" MPa; FEA G = "+format(b["analysis_g_mpa"],".6g")+" MPa (separate)."
        return result
    if kind=="G5":
        if any(x is not None for x in (ratio,ref,lx,ly,lb,b["restraint_reference"])) or abs(torsion)>1e-6:raise ValueError("G5 yielding-only uniaxial source scope excludes torsion and unrelated restraint lengths")
        from core.us_shear_extended import isolated_shear
        return isolated_shear(kind="G5",fy_mpa=fy,e_mpa=e,depth_mm=g["d_mm"],thickness_mm=g["tw_mm"],area_mm2=g["ag_mm2"],demand_kn=demand,method="LRFD",confirmed=True)
    if kind=="G6":
        if any(x is not None for x in (ratio,ref,lx,ly,lb,b["restraint_reference"])):raise ValueError("G6 excludes web slenderness and bracing inputs")
        if abs(torsion)>1e-6:raise ValueError("G6 minor-axis shear excludes torsion; combined forces outside scope")
        return g21_g6_yielding_shear(fy_mpa=fy,e_mpa=e,depth_or_flange_width_mm=g["bf_mm"],thickness_mm=g["tf_mm"],mode="W_MINOR_G6",demand_kn=demand,method="LRFD",confirmed=True)
    if kind in ("H3T","H3C"):
        if any(x is not None for x in (ratio,ref,lx,ly,lb,b["restraint_reference"])):raise ValueError("H3.1 isolated round HSS uses complete actual member length, no unrelated restraints")
        from core.us_h3_round import round_hss_torsion
        return round_hss_torsion(fy_mpa=fy,e_mpa=e,od_mm=g["d_mm"],wall_mm=g["tw_mm"],length_mm=b["length_mm"],demand_knm=demand,method="LRFD",confirmed=True)
    if kind=="E4":
        if any(x is not None for x in (ratio,ref,lb)) or not positive(lx,ly) or not _reference(b["restraint_reference"]):
            raise ValueError("E4 requires three explicit source effective lengths; use actual WT depth/stem thickness")
        if abs(torsion)>1e-6:raise ValueError("E4 axial-only scope excludes applied torsion")
        from core.us_flexure_torsion import e4_nonslender_tee
        flange=g["bf_mm"]/(2*g["tf_mm"]);stem=g["d_mm"]/g["tw_mm"];root=math.sqrt(e/fy)
        result=e4_nonslender_tee(fy_mpa=fy,e_mpa=e,g_mpa=b["g_mpa"],ag_mm2=g["ag_mm2"],ix_mm4=g["ix_mm4"],iy_mm4=g["iy_mm4"],rx_mm=g["rx_mm"],ry_mm=g["ry_mm"],j_mm4=g["j_mm4"],cw_mm6=b["cw_mm6"],y0_mm=b["y0_mm"],lx_mm=lx,ly_mm=ly,lz_mm=b["lz_eff_mm"],flange_ratio=flange,stem_ratio=stem,demand_kn=demand,method="LRFD",confirmed=True)
        return {**result,"phi":.9,"flange_ratio":flange,"stem_ratio":stem,"flange_limit":.56*root,"stem_limit":.75*root,"scope":result["scope"]+" Centroidal axial demand only; actual frame stiffness uses source centroidal Ix/Iy, not a W alias. Warping and torsional buckling are code-formula, not 3D warping FEA."}
    if kind=="F6":
        if any(x is not None for x in (ratio,ref,lx,ly,lb,b["restraint_reference"])):raise ValueError("F6 compact minor yielding does not accept unrelated geometry or restraint inputs")
        if abs(torsion)>1e-6:raise ValueError("F6 compact minor-axis yielding excludes torsion; combined limit states outside scope")
        flange=g["bf_mm"]/(2*g["tf_mm"]);limit=.38*math.sqrt(e/fy)
        if flange>limit:raise ValueError("F6-1 compact flange scope not established; F6-2/3 not evaluated")
        from core.us_flexure_torsion import f6_compact_minor
        result=f6_compact_minor(fy_mpa=fy,sy_mm3=g["sy_mm3"],zy_mm3=g["zy_mm3"],demand_knm=demand,method="LRFD",confirmed=True)
        return {**result,"phi":.9,"flange_ratio":flange,"flange_limit":limit}
    gross=g["d_mm"]/g["tw_mm"]
    if ratio is None:
        if ref is not None:raise ValueError("Clear-web reference requires a ratio")
        ratio=gross;ratio_basis="CONSERVATIVE_GROSS_DEPTH_UPPER_BOUND"
    elif not positive(ratio) or not _reference(ref) or ratio>gross:raise ValueError("Clear web ratio must be source-linked and no greater than gross depth ratio")
    else:ratio_basis="EXPLICIT_SOURCE_LINKED_CLEAR_WEB_RATIO"
    flange=g["bf_mm"]/(2*g["tf_mm"])
    if not _reference(b["restraint_reference"]):raise ValueError("Explicit effective-length or bracing source required")
    if kind=="E3":
        if not positive(lx,ly) or lb is not None:raise ValueError("Explicit two effective lengths; no F2 bracing input")
        result=e3_flexural_compression(fy_mpa=fy,e_mpa=e,ag_mm2=g["ag_mm2"],rx_mm=g["rx_mm"],ry_mm=g["ry_mm"],lx_eff_mm=lx,ly_eff_mm=ly,flange_ratio=flange,web_ratio=ratio,demand_kn=demand,method="LRFD",confirmed=True)
    elif kind=="F3":
        root=math.sqrt(e/fy);flimit=.38*root;wlimit=3.76*root
        if any(x is not None for x in (lx,ly,lb)) or ratio>wlimit:
            raise ValueError("F3-1 scope requires compact web and continuous bracing, not effective/unbraced length")
        if abs(torsion)>1e-6:raise ValueError("F3 excludes torsion; combined limit states outside scope")
        from core.us_flexure_torsion import f3_continuously_braced_noncompact
        result=f3_continuously_braced_noncompact(fy_mpa=fy,e_mpa=e,sx_mm3=g["sx_mm3"],zx_mm3=g["zx_mm3"],flange_ratio=flange,demand_knm=demand,method="LRFD",confirmed=True)
        result.update(phi=.9,flange_limit=flimit,web_limit=wlimit,scope=result["scope"]+" Continuous restraint of both flange directions and end twist is explicitly project-declared, not a physical brace verification.")
    elif kind in ("F2Y","F2LTB","F2LTB16"):
        if kind=="F2Y" and (lx is not None or ly is not None or type(lb) not in (int,float) or not math.isfinite(lb) or lb<0):raise ValueError("Explicit reviewed maximum unbraced length; no E3 lengths")
        root=math.sqrt(e/fy);flimit=.38*root;wlimit=3.76*root;lp=1.76*g["ry_mm"]*root
        if flange>flimit or ratio>wlimit:raise ValueError("Compact width-to-thickness limits not established")
        if kind in LTB_KINDS:
            from core.us_flexure import compact_i_major_flexure
            if not isinstance(segment,dict):raise ValueError("No actual recovered unbraced-segment moment")
            peak=abs(segment["peak"]["moment_knm"]);ratios=[abs(q["moment_knm"])/peak if peak>0 else 1.0 for q in segment["quarters"]]
            if max(ratios)>1+1e-8:raise ValueError("Exact quarter moments disagree with native segment maximum")
            ratios=[min(x,1.0) for x in ratios]
            lb=(segment["end_m"]-segment["start_m"])*1000
            kwargs=dict(fy_mpa=fy,e_mpa=e,ry_mm=g["ry_mm"],sx_mm3=g["sx_mm3"],zx_mm3=g["zx_mm3"],j_mm4=g["j_mm4"],rts_mm=b["rts_mm"],ho_mm=b["ho_mm"],lb_mm=lb,ma_ratio=ratios[0],mb_ratio=ratios[1],mc_ratio=ratios[2],demand_knm=peak,compact_doubly_symmetric_verified=True,edition="360-16" if kind=="F2LTB16" else "360-22")
            result=compact_i_major_flexure(**kwargs,method="LRFD")
            if kind=="F2LTB16":
                result.update(resistance_edition="360-16",actual_cb_asd_available_knm=compact_i_major_flexure(**kwargs,method="ASD")["available_knm"])
                if b.get("declared_cb") is not None:
                    result["declared_cb_comparison"]={"cb":b["declared_cb"],"reference":b["declared_cb_reference"],"lrfd":compact_i_major_flexure(**kwargs,method="LRFD",declared_cb=b["declared_cb"]),"asd_available_knm":compact_i_major_flexure(**kwargs,method="ASD",declared_cb=b["declared_cb"])["available_knm"],"status":"COMPARISON_ONLY_NOT_GOVERNING"}
            return {**result,"phi":.9,"flange_limit":flimit,"web_limit":wlimit,"flange_ratio":flange,"web_ratio":ratio,"web_ratio_basis":ratio_basis,"quarter_ratios":ratios,"scope":"Linear native exact moment per explicit reviewed unbraced interval; section and endpoint bracing project-declared, no brace strength, combined or overall qualification."}
        if lb>lp:raise ValueError("Lb exceeds Lp; F2 lateral-torsional buckling requires separate segment-specific evaluation")
        nominal=fy*g["zx_mm3"]/1e6;available=.9*nominal
        result={"code":"AISC 360-22","method":"LRFD","clauses":["B4.1b","F2-1","F2-5"],"scope":"Compact doubly symmetric major-axis yielding only, independently reviewed Lb<=Lp; no lateral-torsional buckling, secondary bending, interaction or whole design.","engineering_qualified":False,
                "flange_limit":flimit,"web_limit":wlimit,"lp_mm":lp,"lb_mm":lb,"phi":.9,"nominal_knm":nominal,"available_knm":available,"demand_knm":demand,"ur":demand/available,"status":"FAIL" if demand>available else "REVIEW"}
    else:raise ValueError("Unsupported scoped check")
    return {**result,"flange_ratio":flange,"web_ratio":ratio,"web_ratio_basis":ratio_basis}

METRIC={"WCOMP16":"AISC 360-16 W E3/E4 Axial Compression UR","WCOMP":"W E3/E4/E7 Axial Compression UR","G6":"G6 Minor Shear UR","E3":"E3 Flexural Compression UR","F2Y":"F2 Major Yielding UR","F2LTB":"F2 Segment Flexure UR","F3":"F3 Major Flange Local Buckling UR","F6":"F6 Minor Yielding UR","E4":"E4 Tee Compression UR","H3T":"H3 Round HSS Torsion UR","H3C":"H3 Combined HSS Interaction UR"}
METRIC["G5"]="G5 Round HSS Shear UR"
METRIC["F2LTB16"]="AISC 360-16 F2 Segment Flexure UR"
METRIC["H1B16"]="AISC 360-16 H1.B LRFD/ASD comparison UR"
DEMAND={"WCOMP16":"F_comp_kn","WCOMP":"F_comp_kn","G6":"Vz_kn","E3":"F_comp_kn","F2Y":"Mx_knm","F2LTB":"Mx_knm","F3":"Mx_knm","F6":"My_knm","E4":"F_comp_kn","H3T":"T_knm","H3C":"T_knm"}
DEMAND["G5"]="Vy_kn"
DEMAND["F2LTB16"]="Mx_knm"
KEYS=("kind","fy_mpa","e_mpa","geometry","section_reference","material_reference","clear_web_ratio","clear_web_reference","lx_eff_mm","ly_eff_mm","lb_mm","restraint_reference","confirmed")

def review_additional_members(model,member_id,actual,sections,convergence,basis):
    records=model.design_opts.get("us_member_bindings",{});records=records.get(member_id) if isinstance(records,dict) else None
    if not isinstance(records,dict):return None
    out={}
    for cname,c in actual.get("combo_forces",{}).items():
        declared=records.get(cname,{})
        if not isinstance(declared,dict):declared={}
        out[cname]={}
        for kind in KINDS:
            b=declared.get(kind);hold={"Status":"NOT_EVALUATED","Gov. UR":None,"Gov. Combo":cname}
            if not isinstance(b,dict):out[cname][kind]={**hold,"reason":"No explicit source-declared "+kind+" case binding"};continue
            try:
                extra={k:b.get(k) for k in ("brace_stations_m","rts_mm","ho_mm","brace_station_coverage")} if kind in LTB_KINDS else {"continuous_brace_coverage":b.get("continuous_brace_coverage")} if kind=="F3" else {k:b.get(k) for k in ("g_mpa","cw_mm6","y0_mm","lz_eff_mm","tee_property_reference")} if kind=="E4" else {k:b.get(k) for k in ("h3_capacity_reference","chapter_c_reference","axial_compression_kn","axial_tension_kn","major_available_knm","minor_available_knm","major_shear_available_kn","minor_shear_available_kn")} if kind=="H3C" else {k:b.get(k) for k in ("g_mpa","cw_mm6","lz_eff_mm","w_property_reference","w_scope_reference")} if kind in ("WCOMP","WCOMP16") else {}
                if kind=="H1B16":extra={k:b.get(k) for k in ("g_mpa","cw_mm6","lz_eff_mm","w_property_reference","w_scope_reference","declared_cb","declared_cb_reference","asd_case_id")}
                if kind=="F2LTB16":extra.update(declared_cb=b.get("declared_cb"),declared_cb_reference=b.get("declared_cb_reference"))
                derived=prepare_member_binding(model,member_id,cname,**{k:b.get(k) for k in KEYS},**extra,sections=sections,basis=basis)
                if b!=derived or b.get("kind")!=kind or b["section"]!=actual.get("section"):raise ValueError("Member source binding stale or invalid")
                if str(model.metadata.get("analysis_method","linear")).lower() in ("p_delta","p_delta_second_order","p-delta") and convergence.get(cname,{}).get("status")!="CONVERGED":raise ValueError("Second-order case has no converged native result")
                if kind=="H1B16":
                    from core.us_h1b16 import evaluate_case,SCOPE
                    a=evaluate_case(b,c,"LRFD")
                    service=c.get("h1b16_asd_actions")
                    if not isinstance(service,dict) or service.get("case_id")!=b["asd_case_id"]:raise ValueError("Exact native ASD action set missing")
                    d=evaluate_case(b,service,"ASD")
                    a["case_id"]=cname;d["case_id"]=b["asd_case_id"]
                    pair={"LRFD":a,"ASD":d};win=max(pair.values(),key=lambda x:x["ur"])
                    out[cname][kind]={"Status":"FAIL" if any(x["status"]=="FAIL" for x in pair.values()) else "REVIEW",
                        "Gov. UR":win["ur"],"Gov. Combo":win["case_id"],"Governing method":win["method"],"Independent governing source case":win["case_id"],
                        METRIC[kind]:win["ur"],"method_comparisons":pair,"source_binding":b,
                        "actual_geometry":b["geometry"],"scope":SCOPE,"source_class":b["source_class"]}
                    continue
                demand=c[DEMAND[kind]];torsion=c["T_knm"]
                if kind=="G5":
                    bounds=c.get("g5_signed_shear_extrema")
                    if not isinstance(bounds,dict) or set(bounds)!={"Vy_kn","Vz_kn"}:raise ValueError("Exact native signed shear bounds unavailable")
                    vals={}
                    for axis,row in bounds.items():
                        lo,hi=row["min"],row["max"]
                        if any(type(x) not in (int,float) or not math.isfinite(x) for x in (lo,hi)) or lo>hi:raise ValueError("Invalid native signed G5 bounds")
                        vals[axis]=max(abs(lo),abs(hi))
                        if not math.isclose(vals[axis],c[axis],rel_tol=1e-8,abs_tol=1e-7):raise ValueError("G5 signed shear extrema disagree with member envelope")
                    if min(vals.values())>1e-6 or torsion>1e-6 or max(c["F_comp_kn"],c["F_tens_kn"])>1e-6:raise ValueError("G5 isolated uniaxial shear: concurrent axial/orthogonal shear/torsion outside scope")
                    demand=max(vals.values());axis=max(vals,key=vals.get)
                if any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in (demand,torsion)):raise ValueError("Invalid native action envelope")
                if kind=="H3T" and any(abs(c[k])>1e-6 for k in ("F_comp_kn","F_tens_kn","Mx_knm","My_knm","Vy_kn","Vz_kn")):
                    raise ValueError("Combined H3.2 requires actual concurrent axial/bending/shear resistance; isolated H3.1 withheld")
                if kind in ("E4","WCOMP","WCOMP16") and any(abs(c[k])>1e-6 for k in ("F_tens_kn","Mx_knm","My_knm","Vy_kn","Vz_kn","T_knm")):
                    raise ValueError("Bound E4/W scope requires centroidal axial compression only; bending, shear, tension and torsion not included")
                if kind=="F2LTB16" and any(abs(c[k])>1e-6 for k in ("F_comp_kn","F_tens_kn","My_knm","Vz_kn","T_knm")):
                    raise ValueError("2016 F2 isolated major flexure excludes axial, minor bending/shear and torsion")
                g=actual_geometry(sections[b["section"]])
                intervals=None
                if kind=="H3C":
                    from core.us_h3_combined import point_h3
                    bound=c.get("h3_continuous_enclosure",{})
                    if bound.get("status") not in ("ENCLOSED","ENCLOSED_WIDE"):raise ValueError(bound.get("reason") or "Native H3 continuous action enclosure unavailable")
                    station=bound["best_actual_station"];check=point_h3(station["section"],b,confirmed=True)
                    if not math.isclose(check["ur"],bound["lower_bound_ur"],rel_tol=1e-10) or check["ur"]>bound["upper_bound_ur"]:raise ValueError("Native H3 bound and actual concurrent station disagree")
                    out[cname][kind]={"Status":check["status"],"Gov. UR":check["ur"],"Gov. Combo":cname,"Gov. UR is lower bound":True,METRIC[kind]:check["ur"],"check":check,"source_binding":b,"actual_geometry":{k:g[k] for k in FIELDS[kind]},"native_action_field":"h3_continuous_enclosure","scope":check["scope"],"source_class":b["source_class"],"enclosure":bound,"station":station,"torsion_check":_evaluate(b,g,0,0)}
                    continue
                if kind in LTB_KINDS:
                    raw=c.get("ltb_unbraced_segments")
                    if not isinstance(raw,list) or len(raw)!=len(b["brace_stations_m"])-1:raise ValueError(c.get("ltb_unbraced_error") or "No complete native moment recovery for declared unbraced intervals")
                    intervals=[]
                    for j,seg in enumerate(raw):
                        if not math.isclose(seg["start_m"],b["brace_stations_m"][j],abs_tol=1e-8) or not math.isclose(seg["end_m"],b["brace_stations_m"][j+1],abs_tol=1e-8):raise ValueError("Recovered unbraced interval mismatch")
                        coverage=b.get("brace_station_coverage")
                        sides=seg["compression_flange_sides"]
                        if coverage is not None:
                            for k in (j,j+1):
                                if coverage[k] not in ("TWIST_RESTRAINT","BOTH_FLANGES") and any(side!=coverage[k] for side in sides):
                                    raise ValueError("F2 brace station "+str(b["brace_stations_m"][k])+" m: declared "+coverage[k]+" does not cover actual interval compression "+", ".join(sides)+"; no compatible unbraced length established")
                        verdict="SOURCE_DECLARED_SIDE_COMPATIBLE" if coverage is not None else "BRACE_SIDE_NOT_EVALUATED"
                        # Scope-only coverage, not physical stiffness/strength qualification.
                        intervals.append({"segment":seg,"check":_evaluate(b,g,0,torsion,segment=seg),"brace_side_status":verdict,
                                          "brace_start_coverage":coverage[j] if coverage is not None else None,
                                          "brace_end_coverage":coverage[j+1] if coverage is not None else None})
                    if not math.isclose(max(x["check"]["demand_knm"] for x in intervals),demand,rel_tol=1e-8,abs_tol=1e-6):raise ValueError("Recovered segment maxima disagree with native member moment envelope")
                    gov=max(intervals,key=lambda x:x["check"]["ur"]);check=gov["check"];demand=check["demand_knm"]
                    check["scope"]+=" "+("Actual signed moment sides compatible with declared per-station coverage; not physical brace resistance verification." if b.get("brace_station_coverage") is not None else "BRACE_SIDE_NOT_EVALUATED: no typed per-station flange coverage.")
                else:check=_evaluate(b,g,demand,torsion)
                out[cname][kind]={"Status":check["status"],"Gov. UR":check["ur"],"Gov. Combo":cname,METRIC[kind]:check["ur"],"check":check,"source_binding":b,
                    "actual_geometry":{k:g[k] for k in FIELDS[kind]},"native_action_field":DEMAND[kind],"native_action_value":demand,"native_torsion_knm":torsion,"scope":check["scope"],"source_class":b["source_class"]}
                if kind=="G5":out[cname][kind].update(native_action_field=axis,native_signed_shear_extrema=bounds)
                if intervals is not None:out[cname][kind].update(interval_checks=intervals,governing_interval=gov["segment"],native_action_field="ltb_unbraced_segments[].peak.moment_knm",native_member_peak_knm=c["Mx_knm"])
            except (TypeError,ValueError,KeyError,ZeroDivisionError) as exc:out[cname][kind]={**hold,"reason":str(exc)}
    return out
