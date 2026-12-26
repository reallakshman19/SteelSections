"""Opt-in US-code development boundary. No legacy factors or capacities are substituted."""
from __future__ import annotations
import math

US_CODE = "AISC360_ASCE7_ACI318"
PROFILE = {"aisc":"360-22", "asce":"7-22", "aci":"318-19", "reference":"2024 IBC coordinated reference editions"}
GRADES = ("ASTM A36", "ASTM A992", "ASTM A572 Gr.50", "ASTM A500 Gr.C", "PROJECT_UNVERIFIED")
SOURCE = "https://www.aisc.org/university-programs/teaching-aids-library/steel-construction-manual-design-examples-v160/"

ADOPTION_CHOICES=("","PROJECT_SPECIFIED","IBC_2024_REFERENCE","OMAN_BUILDING_CODE_2025")
OMAN_REFERENCE={
    "aisc":"360-16","asce":"7-16 with Supplement 1","aci":"318-19",
    "source":"https://mohup.gov.om/pdf/open-data/codes/buildings.pdf",
    "source_pdf_sha256":"2687cc9d9301b40a719cf57e1e130a76175eecd3eab9b94378ac1bc8718a6460",
    "pdf_pages":{"aisc":795,"asce":798,"aci":794},
}
def jurisdiction_applicability(model):
    """Explicit, review-only declared adoption. Never infer from free text or location."""
    basis=model.design_opts.get("us_code_basis",{})
    adoption=basis.get("adoption_reference","") if isinstance(basis,dict) else ""
    if adoption=="OMAN_BUILDING_CODE_2025":
        return {"declared_adoption":adoption,"status":"EDITION_MISMATCH","references":OMAN_REFERENCE,
                "reason":"Declared 2025 Oman Building Code references AISC 360-16 / ASCE 7-16 with Supplement 1 / ACI 318-19; the current 360-22 / 7-22 development profile cannot evaluate Oman resistance or code compliance. Explicit project loads may still be analyzed."}
    return {"declared_adoption":adoption or None,"status":"REVIEW_REQUIRED",
            "reason":"Reference edition choice is not independently verified project adoption or engineering compliance."}

def _positive(x):
    return type(x) in (int,float) and math.isfinite(x) and x>0

def us_basis_gaps(model):
    if model.code_basis != US_CODE:
        return []
    p=model.design_opts.get("us_code_basis")
    gaps=[]
    if not isinstance(p,dict):
        p={}
    if any(p.get(k)!=PROFILE[k] for k in ("aisc","asce","aci")):
        gaps.append("US_CODE_EDITION: declare coordinated AISC 360-22 / ASCE 7-22 / ACI 318-19 (ACI 318-25 is a separate future profile)")
    if p.get("adoption_reference","") not in ADOPTION_CHOICES:
        gaps.append("US_ADOPTION_REFERENCE: invalid explicit adoption reference")
    if p.get("method")!="LRFD":
        gaps.append("US_DESIGN_METHOD: first workbench path is LRFD; ASD capacity controls do not authorize ASD frame combinations")
    for k in ("jurisdiction","combination_reference"):
        if not isinstance(p.get(k),str) or not p[k].strip():
            gaps.append(f"US_CODE_BASIS: explicit {k} required")
    if model.grade not in GRADES:
        gaps.append("US_MATERIAL: select a declared US material grade or PROJECT_UNVERIFIED")
    if not model.load_combinations or set(model.load_combinations)!={"ULS","SLS"} or not all(model.load_combinations.values()):
        gaps.append("US_LOAD_COMBINATIONS: explicit LRFD ULS and separate service combinations required; legacy generated factors forbidden")
    else:
        active={c for l in (*model.interface_loads,*model.member_line_loads) for c in l.actions_by_case}
        if model.metadata.get("include_self_weight",True): active.add("D")
        # Source-supplied independent alternative action sets are not ordinary
        # combinations of common basic cases. Require explicit complete partition,
        # unity factors and a source reference; never infer or silently omit cases.
        groups={group:{c for fs in model.load_combinations[group].values() for c,v in fs.items() if v!=0} for group in ("ULS","SLS")}
        alternative=p.get("independent_action_sets_reference")
        if alternative is not None:
            active.update(c for l in model.member_line_loads for c in l.actions_by_case)
            bindings=model.design_opts.get("us_member_bindings",{})
            if (not isinstance(bindings,dict) or not isinstance(alternative,str) or not alternative.strip()
                or model.metadata.get("include_self_weight",True)
                or str(model.metadata.get("analysis_method","linear")).lower() not in ("linear","linear_elastic")
                or groups["ULS"] & groups["SLS"] or groups["ULS"] | groups["SLS"] != active
                or any(len(fs)!=1 or next(iter(fs.values()))!=1 for cases in model.load_combinations.values() for fs in cases.values())
                or any(model.design_opts.get(k) for k in ("us_asce_basic_receipt","us_asce_seismic_receipt","us_h_bindings","us_g2_bindings","us_tension_bindings"))
                or any(k!="H1B16" for member in bindings.values() if isinstance(member,dict) for rec in member.values() if isinstance(rec,dict) for k in rec)):
                gaps.append("US_ALTERNATIVE_ACTION_SETS: each explicit independent source case must be covered exactly by its own unity-factor group, with no self-weight, generated ASCE factors or mixed method.")
        else:
            # Source-level receipt contracts can legitimately require one group only.
            # Never exempt a case using its name or an unverified level on imported metadata.
            # The native environmental contract separately enforces the exact required group,
            # source reconciliation, unity strength factor, and forbidden opposite group.
            required={case:{"ULS","SLS"} for case in active}
            directional=model.design_opts.get("us_asce_seismic_receipt")
            if isinstance(directional,dict) and directional.get("schema")=="steel-sections/asce-orthogonal-lrfd/1":
                from core.us_asce_directional import assess_applied_directional
                assessment=assess_applied_directional(model,directional)
                if assessment.get("directional_status")=="EXACT_SOURCE_BOUND_ORTHOGONAL_FACTOR_REPLAY":
                    for case in assessment["service_review"]["strength_only_cases"]:
                        if case in required:required[case]={"ULS"}
                else:gaps.append("US_R23_DIRECTIONAL_STALE: review exact source, action geometry, factors and separate service register again; "+assessment.get("reason","unqualified"))
            if any(model.metadata.get(k) for k in ("environmental_wind_receipts","environmental_seismic_receipts","environmental_external_receipts")):
                from dataclasses import asdict
                from core.environmental_wind_contract import environmental_wind_errors
                from core.environmental_seismic_contract import environmental_seismic_errors
                from core.environmental_external_contract import external_action_errors
                from core.environmental_factor_review import actual_scenarios, levels
                raw=asdict(model)
                if not (environmental_wind_errors(raw,require_combinations=False) or environmental_seismic_errors(raw,require_combinations=False) or external_action_errors(raw,require_combinations=False)):
                    try:
                        for scenario in actual_scenarios(raw).values():
                            for case in (scenario["direct_case"],scenario["external_case"]):
                                if case in required:required[case]=set(levels(scenario["load_level"]))
                    except (ValueError,TypeError,KeyError,AttributeError):
                        required={case:{"ULS","SLS"} for case in active}
            for group,mapped in groups.items():
                missing={case for case in active if group in required[case] and case not in mapped}
                prohibited={case for case in mapped if case in required and group not in required[case]}
                if missing:gaps.append(f"US_LOAD_COVERAGE: {group} omits declared action cases {', '.join(sorted(missing))}")
                if prohibited:gaps.append(f"US_LOAD_LEVEL: {group} cannot use reviewed source level cases {', '.join(sorted(prohibited))}")
    if model.analysis.combinations_json.strip():
        gaps.append("US_LOAD_COMBINATIONS: remove conflicting legacy analysis.combinations_json; explicit workbench register is authoritative")
    return gaps

def us_receipt(model):
    from core.us_asce_combinations import assess_applied_basic
    from core.us_asce_seismic import assess_applied_seismic
    asce_basic=assess_applied_basic(model)
    asce_seismic=assess_applied_seismic(model)
    return {"code_basis":US_CODE,"editions":dict(PROFILE),"declared_basis":model.design_opts.get("us_code_basis",{}),
            "load_basis":"PROJECT_DECLARED_EXPLICIT_COMBINATIONS_NOT_CODE_CERTIFIED",
            "asce_basic_factor_receipt":asce_basic,
            "asce_seismic_factor_receipt":asce_seismic,
            "jurisdiction_applicability":jurisdiction_applicability(model),
            "scope":"Elastic or existing P-Delta analysis; scoped source-declared member checks and isolated ACI breakout checks only. Complete AISC Chapter C/E/F/G/H/J, ASCE hazard/load adoption, ACI anchorage/foundation strength and detailing remain unqualified.",
            "engineering_qualified":False,"status":"NOT_EVALUATED"}

def tension_strength(ag_mm2, an_mm2, shear_lag, fy_mpa, fu_mpa, demand_kn, method, *, clause_trace=None):
    """AISC 360-22 D2-1 / D2-2 and D3-1. Only axial member tension strength.
    Inputs An and U must be established from the connection; block shear and
    connection strength, load combinations and interaction are NOT evaluated.
    """
    if not all(_positive(v) for v in (ag_mm2,an_mm2,shear_lag,fy_mpa,fu_mpa)) or not (an_mm2<=ag_mm2 and shear_lag<=1 and fy_mpa<=fu_mpa):
        raise ValueError("Require explicit positive Ag, An <= Ag, 0 < U <= 1, Fy <= Fu")
    if type(demand_kn) not in (int,float) or not math.isfinite(demand_kn) or demand_kn<0:
        raise ValueError("Tension demand must be finite and nonnegative")
    if method not in ("LRFD","ASD"):raise ValueError("Choose LRFD or ASD explicitly")
    ae=an_mm2*shear_lag
    nominal_y=fy_mpa*ag_mm2/1000
    nominal_r=fu_mpa*ae/1000
    y=nominal_y*.90 if method=="LRFD" else nominal_y/1.67
    r=nominal_r*.75 if method=="LRFD" else nominal_r/2.0
    cap=min(y,r)
    result={"code":"AISC 360-22","method":method,"clauses":["D2-1","D2-2","D3-1"],"Ag_mm2":ag_mm2,"An_mm2":an_mm2,"U":shear_lag,"Ae_mm2":ae,
            "Fy_mpa":fy_mpa,"Fu_mpa":fu_mpa,"demand_kn":demand_kn,"yielding_nominal_kn":nominal_y,"rupture_nominal_kn":nominal_r,
            "yielding_available_kn":y,"rupture_available_kn":r,"available_kn":cap,"governing":"gross_yielding" if y<=r else "net_rupture",
            "ur":demand_kn/cap,"status":"FAIL" if demand_kn>cap else "REVIEW",
            "engineering_qualified":False,"scope":"Axial tensile member capacity only; connection, block shear and non-tension interaction not evaluated","reference":SOURCE}

    if clause_trace is not None:
        # Exact per-limit-state ratios evaluated here, not invented by the UI.
        # Preserve the pre-existing governing result contract unchanged.
        uy,ur=demand_kn/y,demand_kn/r
        clause_trace.update({**result,"yielding_factor":.90 if method=="LRFD" else 1/1.67,
                             "rupture_factor":.75 if method=="LRFD" else .5,
                             "yielding_ur":uy,"rupture_ur":ur,
                             "yielding_status":"FAIL" if uy>1 else "REVIEW",
                             "rupture_status":"FAIL" if ur>1 else "REVIEW"})
    return result

def evaluate_us_steel(model,member_results,sections,convergence=None,*,clause_trace=None):
    adoption=jurisdiction_applicability(model)
    if model.design_opts.get("us_chapter_c_review") is not None:
        reason="Chapter C reduced-stiffness diagnostic model: nominal material and resistance binding deliberately withheld pending full stability scope."
        return {"status":"NOT_EVALUATED","code_basis":US_CODE,"grade":model.grade,"members":{mid:{"Status":"NOT_EVALUATED","Gov. UR":None,"reason":reason} for mid in member_results},"max_ur":None,"reason":reason}
    if adoption["status"]=="EDITION_MISMATCH":
        reason=adoption["reason"]
        return {"status":"NOT_EVALUATED","code_basis":US_CODE,"grade":model.grade,
                "members":{mid:{"Status":"NOT_EVALUATED","Gov. UR":None,"reason":reason} for mid in member_results},
                "max_ur":None,"reason":reason}
    bindings=model.design_opts.get("us_tension_bindings",{})
    checks={}; urs=[]
    from core.us_h_binding import bound_h_member_review,model_basis_sha
    hb=model.design_opts.get("us_h_bindings",{})
    basis=model_basis_sha(model) if isinstance(hb,dict) and hb else None
    for mid,m in member_results.items():
        h=bound_h_member_review(model,mid,m,convergence or {},basis) if basis else None
        b=bindings.get(mid) if isinstance(bindings,dict) else None
        hold={"Status":"NOT_EVALUATED","Gov. UR":None,"reason":"AISC member resistance not yet evaluated for this geometry, material and action state"}
        from core.published_supplement import is_elastic_reference
        if is_elastic_reference(m["section"]) or not isinstance(b,dict) or b.get("section_product_verified") is not True or model.grade=="PROJECT_UNVERIFIED" or b.get("section")!=m["section"] or b.get("grade")!=model.grade or not all(isinstance(b.get(k),str) and b[k].strip() for k in ("material_reference","section_reference","net_area_reference")):
            checks[mid]=h if h is not None else hold
            if h is not None and b is not None: checks[mid]={**h,"d2_binding_review":hold}
            if checks[mid]["Gov. UR"] is not None: urs.append(checks[mid]["Gov. UR"])
            continue
        sec=sections[m["section"]]
        # User confirms physical product identity and exact section geometry.
        # Explicit source-backed Ag must match actual solver geometry (rounding only).
        if not _positive(b.get("ag_mm2")) or not math.isclose(b["ag_mm2"],sec.A*1e6,rel_tol=.001,abs_tol=1e-6):
            hold={**hold,"reason":"Declared gross area disagrees with solved section; no substitution"}
            checks[mid]={**h,"d2_binding_review":hold} if h is not None else hold
            if checks[mid]["Gov. UR"] is not None: urs.append(checks[mid]["Gov. UR"])
            continue
        cases={}
        for name,forces in m["combo_forces"].items():
            # No classification by peak envelope alone; retain all concurrent cases.
            # Small numerical round-off only -- not an engineering demand threshold.
            if any(abs(forces[k])>1e-6 for k in ("F_comp_kn","Mx_knm","My_knm","Vy_kn","Vz_kn","T_knm")):
                cases[name]={"status":"NOT_EVALUATED","reason":"Compression, shear, torsion or flexure/interaction outside D2-only scope"};continue
            try:
                trace={} if clause_trace is not None else None
                cases[name]=tension_strength(b["ag_mm2"],b.get("an_mm2"),b.get("U"),b.get("fy_mpa"),b.get("fu_mpa"),forces["F_tens_kn"],"LRFD",clause_trace=trace)
                if trace: clause_trace.setdefault(mid,{})[name]=trace
            except (TypeError,ValueError) as exc:
                cases[name]={"status":"NOT_EVALUATED","reason":str(exc)}
        assessed=[(k,v) for k,v in cases.items() if "ur" in v]
        worst=max(assessed,key=lambda kv:kv[1]["ur"],default=(None,None))
        ur=worst[1]["ur"] if worst[1] is not None else None
        status="FAIL" if any(v["status"]=="FAIL" for v in cases.values()) else "NOT_EVALUATED" if len(assessed)!=len(cases) or not assessed else "REVIEW"
        case_checks={k:{"Status":v["status"],"Gov. UR":v.get("ur"),"Gov. Combo":k,"D2 Tension UR":v.get("ur"),"code":"AISC 360-22 D2/D3","scope":v.get("scope",v.get("reason"))} for k,v in cases.items()}
        d={"Status":status,"Gov. UR":ur,"Gov. Combo":worst[0],"code":"AISC 360-22 D2/D3","combo_checks":cases,"case_checks":case_checks,"engineering_qualified":False,
                    "reason":"Bounded member tension review only; all connection limit states and general stability remain unqualified."}
        checks[mid]=_combine_d2_h1(d,h,m) if h is not None else d
        if checks[mid]["Gov. UR"] is not None: urs.append(checks[mid]["Gov. UR"])
    from core.us_g2_binding import bound_g2_member_review
    gb=model.design_opts.get("us_g2_bindings",{})
    if isinstance(gb,dict) and gb:
        gbasis=basis or model_basis_sha(model)
        for mid,m in member_results.items():
            gcases=bound_g2_member_review(model,mid,m,sections,convergence or {},gbasis)
            if gcases is not None:
                checks[mid]=_combine_g2(checks[mid],gcases,m)
        urs=[v["Gov. UR"] for v in checks.values() if v.get("Gov. UR") is not None]
    from core.us_member_binding import review_additional_members,member_basis_sha
    mb=model.design_opts.get("us_member_bindings",{})
    if isinstance(mb,dict) and mb:
        mbasis=member_basis_sha(model)
        for mid,m in member_results.items():
            additional=review_additional_members(model,mid,m,sections,convergence or {},mbasis)
            if additional is not None:checks[mid]=_combine_additional(checks[mid],additional,m)
        urs=[v["Gov. UR"] for v in checks.values() if v.get("Gov. UR") is not None]
    return {"status":"FAIL" if any(v["Status"]=="FAIL" for v in checks.values()) else "NOT_EVALUATED",
            "code_basis":US_CODE,"grade":model.grade,"members":checks,"max_ur":max(urs,default=None),
            "reason":"Bounded case-specific D2, project-declared H1, G2/G6 shear, E3 flexural compression, F2/F3/F6 flexure and scoped E4 WT / W axial compression comparison screens; no overall AISC compliance."}


def _combine_d2_h1(d,h,m):
    """Preserve each independent case and method receipt; never suppress a failure.

    D2 and H1 are not independent contributions to be added. Use the maximum
    observed ratio, retaining the full H1 lower-bound and D2 scoped semantics.
    If both evaluate a pure-tension case and their tensile resistances or
    outcomes disagree, require reconciliation; H1-1b may legitimately halve
    the pure axial ratio. No design approval.
    """
    cases={}; conflicts=[]
    for name in m["combo_forces"]:
        dc=d["case_checks"].get(name)
        hc=h["case_checks"].get(name)
        scoped={k:v for k,v in (("D2",dc),("H1",hc)) if v is not None}
        assessed=[v for v in scoped.values() if v.get("Gov. UR") is not None]
        winner=max(assessed,key=lambda v:v["Gov. UR"],default=None)
        item=dict(winner) if winner is not None else {"Status":"NOT_EVALUATED","Gov. UR":None,"Gov. Combo":name}
        if winner is None: item["reason"]="Neither scoped method evaluated this combination; inspect separate method receipts."
        item["method_checks"]=scoped
        if dc is not None: item["D2 Tension UR"]=dc.get("D2 Tension UR")
        if hc is not None: item["H1 Interaction UR"]=hc.get("H1 Interaction UR")
        item["metric_lower_bounds"]={"D2 Tension UR":False,"H1 Interaction UR":bool(hc and hc.get("Gov. UR is lower bound"))}
        if any(v["Status"]=="FAIL" for v in scoped.values()): item["Status"]="FAIL"
        if any(v.get("Gov. UR is lower bound") is True for v in assessed): item["Gov. UR is lower bound"]=True
        # H1-1b and D2 ratios need not be equal even with identical strengths.
        # Compare the actual tensile resistance in the signed H1 samples.
        capacities=[row["check"]["available"]["axial_kn"] for row in (hc or {}).get("station_checks",[])
                    if row["check"]["axial_kind"]=="tension"]
        d2_available=d["combo_checks"].get(name,{}).get("available_kn")
        conflict=len(assessed)==2 and (dc["Status"]!=hc["Status"] or any(
            not math.isclose(c,d2_available,rel_tol=1e-6,abs_tol=1e-8) for c in capacities))
        if conflict:
            warning="D2 and H1 disagree for the same pure-tension case; reconcile the declared tensile capacity and sample basis. Both results retained; known failure governs."
            conflicts.append(name)
            item["Review warnings"]=warning
            item["scope"]=warning
        cases[name]=item
    assessed=[v for v in cases.values() if v.get("Gov. UR") is not None]
    worst=max(assessed,key=lambda v:v["Gov. UR"],default=None)
    status="FAIL" if any(v["Status"]=="FAIL" for v in cases.values()) else "NOT_EVALUATED" if len(assessed)!=len(cases) or not assessed else "REVIEW"
    reason="Bounded case-specific D2 and H1 reviews; no complete design qualification."
    if conflicts: reason+=" D2/H1 capacity or sampled-action conflict: "+", ".join(conflicts)+"."
    return {"Status":status,"Gov. UR":worst["Gov. UR"] if worst else None,
            "Gov. Combo":worst["Gov. Combo"] if worst else None,
            "Gov. UR is lower bound":any(v.get("Gov. UR is lower bound") is True for v in assessed),
            "code":"AISC 360-22 D2/D3 and H1 bounded review","case_checks":cases,
            "combo_checks":d["combo_checks"],"h1_case_checks":h["case_checks"],
            "basis_conflict_cases":conflicts,"engineering_qualified":False,"reason":reason}


def _combine_g2(previous,gcases,member):
    """Preserve independent D2/H1 failure, lower-bound and trace custody."""
    result=dict(previous)
    prev_cases=previous.get("case_checks",{})
    hcases=previous.get("h1_case_checks",{})
    if not hcases and previous.get("code","").startswith("AISC 360-22 H1"):
        hcases=prev_cases
    cases={}
    for name in member["combo_forces"]:
        old=prev_cases.get(name,{})
        g=gcases.get(name,{})
        evaluated=[v for v in (old,g) if v.get("Gov. UR") is not None]
        winner=max(evaluated,key=lambda v:v["Gov. UR"],default=None)
        row={**old,**(winner or {})}
        row["Gov. Combo"]=name
        row["Gov. UR"]=winner["Gov. UR"] if winner else None
        row["Status"]="FAIL" if any(v.get("Status")=="FAIL" for v in (old,g)) else "REVIEW" if winner else "NOT_EVALUATED"
        methods=dict(old.get("method_checks",{}))
        if not methods and old.get("Gov. UR") is not None:
            key="H1" if "H1 Interaction UR" in old else "D2" if "D2 Tension UR" in old else "PREVIOUS"
            methods[key]=old
        methods["G2"]=g
        row["method_checks"]=methods
        row["G2 Major Shear UR"]=g.get("G2 Major Shear UR")
        lower=dict(old.get("metric_lower_bounds",{}));lower["G2 Major Shear UR"]=False
        if "H1 Interaction UR" in old:lower.setdefault("H1 Interaction UR",True)
        if "D2 Tension UR" in old:lower.setdefault("D2 Tension UR",False)
        row["metric_lower_bounds"]=lower
        row["Gov. UR is lower bound"]=any(v.get("Gov. UR is lower bound") is True for v in evaluated)
        cases[name]=row
    assessed=[v for v in cases.values() if v.get("Gov. UR") is not None]
    gov=max(assessed,key=lambda v:v["Gov. UR"],default=None)
    result.update({"case_checks":cases,"g2_case_checks":gcases,"h1_case_checks":hcases,
                   "Status":"FAIL" if previous["Status"]=="FAIL" or any(v["Status"]=="FAIL" for v in cases.values()) else "REVIEW" if gov else "NOT_EVALUATED",
                   "Gov. UR":gov["Gov. UR"] if gov else None,"Gov. Combo":gov["Gov. Combo"] if gov else None,
                   "Gov. UR is lower bound":any(v.get("Gov. UR is lower bound") is True for v in assessed),
                   "engineering_qualified":False,"reason":"Independent bounded D2/H1/G2 checks; not combined or whole-member design."})
    return result

def _combine_additional(previous,additional,member):
    """Keep all independent scoped outcomes, exact ratios and known failures."""
    from core.us_member_binding import METRIC
    result=dict(previous);old_cases=previous.get("case_checks",{});hcases=previous.get("h1_case_checks",{})
    if not hcases and previous.get("code","").startswith("AISC 360-22 H1"):hcases=old_cases
    cases={}
    for name in member["combo_forces"]:
        old=old_cases.get(name,{});new=additional.get(name,{})
        evaluated=[v for v in [old,*new.values()] if v.get("Gov. UR") is not None]
        winner=max(evaluated,key=lambda v:v["Gov. UR"],default=None)
        row={**old,**(winner or {})};row["Gov. Combo"]=(winner.get("Independent governing source case") or name) if winner else name;row["Gov. UR"]=winner["Gov. UR"] if winner else None
        row["Status"]="FAIL" if any(v.get("Status")=="FAIL" for v in [old,*new.values()]) else "REVIEW" if winner else "NOT_EVALUATED"
        methods=dict(old.get("method_checks",{}))
        if not methods and old.get("Gov. UR") is not None:
            methods["H1" if "H1 Interaction UR" in old else "D2" if "D2 Tension UR" in old else "PREVIOUS"]=old
        methods.update(new);row["method_checks"]=methods
        lower=dict(old.get("metric_lower_bounds",{}))
        for k,metric in METRIC.items():
            row[metric]=new.get(k,{}).get(metric);lower[metric]=new.get(k,{}).get("Gov. UR is lower bound") is True
        if "H1 Interaction UR" in old:lower.setdefault("H1 Interaction UR",True)
        if "D2 Tension UR" in old:lower.setdefault("D2 Tension UR",False)
        row["metric_lower_bounds"]=lower;row["Gov. UR is lower bound"]=any(v.get("Gov. UR is lower bound") is True for v in evaluated)
        cases[name]=row
        pair=new.get("H1B16",{}).get("method_comparisons")
        if isinstance(pair,dict) and set(pair)=={"LRFD","ASD"}:
            # A paired benchmark must never show the ASD ratio under a named
            # ULS filter. Materialize each actual case separately, and keep the
            # paired comparison receipt anchored to the original ULS binding.
            for method,check in pair.items():
                case_id=check["case_id"]
                exact={**row} if method=="LRFD" else {}
                exact.update({"Status":check["status"],"Gov. UR":check["ur"],"Gov. Combo":case_id,
                    "Gov. UR is lower bound":False,"Independent source check method":method,
                    "Independent governing source case":case_id,"Governing method":method,
                    METRIC["H1B16"]:check["ur"],"scope":check["scope"],
                    "method_checks":{"H1B16":check},"metric_lower_bounds":{METRIC["H1B16"]:False}})
                cases[case_id]=exact
    evaluated=[v for v in cases.values() if v.get("Gov. UR") is not None]
    winner=max(evaluated,key=lambda v:v["Gov. UR"],default=None)
    result.update({"case_checks":cases,"h1_case_checks":hcases,"additional_member_case_checks":additional,
        "Status":"FAIL" if previous["Status"]=="FAIL" or any(v["Status"]=="FAIL" for v in cases.values()) else "REVIEW" if winner else "NOT_EVALUATED",
        "Gov. UR":winner["Gov. UR"] if winner else None,"Gov. Combo":winner["Gov. Combo"] if winner else None,
        "Gov. UR is lower bound":any(v.get("Gov. UR is lower bound") is True for v in evaluated),"engineering_qualified":False,
        "reason":"Independent bounded member checks; not combined or whole-member design."})
    return result
