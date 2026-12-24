"""Explicit project-supplied H1 capacity custody, actual signed sampled stations.

H1 records bind the entire semantic input except H1 capacity records themselves.
This is a review screen, not a source-verified AISC product database or complete
member design. No interpolation or peak concurrence inference.
"""
from core.us_binding_basis import member_basis_sha as model_basis_sha
from core.us_interaction import h1_interaction
import math

def _prepare_h_binding(model,member_id,case_id,basis,*,axial_compression_kn,axial_tension_kn,major_available_knm,minor_available_knm,section_reference,capacity_reference,chapter_c_reference,confirmed):
    if model.code_basis!="AISC360_ASCE7_ACI318" or model.grade=="PROJECT_UNVERIFIED":
        raise ValueError("Declare US profile and verified project material first")
    from core.us_code_basis import jurisdiction_applicability
    if jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":
        raise ValueError("Declared adoption editions do not match this H1 development profile")
    if str(model.metadata.get("analysis_method","linear")).lower() not in ("p_delta","p_delta_second_order","p-delta"):
        raise ValueError("H1 model review requires actual second-order analysis mode; Chapter C remains project-referenced")
    if confirmed is not True or any(not isinstance(v,str) or not v.strip() for v in (section_reference,capacity_reference,chapter_c_reference)):
        raise ValueError("Explicit project engineer-reviewed section/material, available strengths and Chapter C basis references required")
    if case_id not in model.load_combinations.get("ULS",{}):
        raise ValueError("Select an exact current LRFD ULS combination")
    mem=next((m for m in model.members if m.id==member_id),None)
    if mem is None:raise ValueError("Select exact model member")
    from core.published_supplement import is_elastic_reference
    if is_elastic_reference(mem.section):raise ValueError("Elastic-reference carrier cannot be used as design product")
    values=[axial_compression_kn,axial_tension_kn,major_available_knm,minor_available_knm]
    if any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in values):
        raise ValueError("Supply positive method-matched available strengths for compression, tension, major and minor bending")
    return {"schema":"steel-sections/us-h-binding/1","model_basis_sha256":basis,"member_id":member_id,"case_id":case_id,"section":mem.section,
            "grade":model.grade,"method":"LRFD","section_reference":section_reference,"capacity_reference":capacity_reference,"chapter_c_reference":chapter_c_reference,
            "confirmed":True,"source_class":"PROJECT_DECLARED_NOT_INDEPENDENTLY_VERIFIED","axial_compression_kn":axial_compression_kn,"axial_tension_kn":axial_tension_kn,"major_available_knm":major_available_knm,"minor_available_knm":minor_available_knm}

def prepare_h_binding(model,member_id,case_id,**kwargs):
    return _prepare_h_binding(model,member_id,case_id,model_basis_sha(model),**kwargs)

def bound_h_member_review(model,member_id,member_result,convergence,basis=None):
    bindings=model.design_opts.get("us_h_bindings",{})
    records=bindings.get(member_id) if isinstance(bindings,dict) else None
    if not isinstance(records,dict):return None
    basis=basis or model_basis_sha(model);cases={};all_rows=[]
    for cname,c in member_result.get("combo_forces",{}).items():
        b=records.get(cname);hold={"Status":"NOT_EVALUATED","Gov. UR":None,"Gov. Combo":cname}
        reason=None
        if not isinstance(b,dict):reason="No explicit case-specific H1 capacity receipt"
        else:
            try:
                derived=_prepare_h_binding(model,member_id,cname,basis,**{k:b.get(k) for k in ["axial_compression_kn","axial_tension_kn","major_available_knm","minor_available_knm","section_reference","capacity_reference","chapter_c_reference","confirmed"]})
                if b!=derived or b["model_basis_sha256"]!=basis or b["section"]!=member_result["section"]:
                    reason="Model/case/section capacity binding stale or invalid"
                elif convergence.get(cname,{}).get("status")!="CONVERGED":reason="Second-order case has no converged native result"
            except (ValueError,TypeError,KeyError) as exc:reason=str(exc)
        if reason:
            cases[cname]={**hold,"reason":reason};continue
        stations=c.get("h1_concurrent_sample_actions",c.get("signed_station_actions"))
        if not isinstance(stations,list) or not stations:
            cases[cname]={**hold,"reason":"No actual signed station actions"};continue
        enclosure=c.get("h1_continuous_enclosure")
        bounded=isinstance(enclosure,dict) and enclosure.get("status") in ("ENCLOSED","ENCLOSED_WIDE")
        if bounded:
            # Keep the historic exact native sample set unchanged unless the
            # continuous search really discovers a stronger concurrent cut.
            def score(st):
                s=st["section"];n=s["N_compression_kn"]
                return h1_interaction(axial_kn=abs(n),m_major_knm=s["M_major_knm"],m_minor_knm=s["M_minor_knm"],axial_available_kn=b["axial_compression_kn"] if n>=0 else b["axial_tension_kn"],major_available_knm=b["major_available_knm"],minor_available_knm=b["minor_available_knm"],axial_kind="compression" if n>=0 else "tension",method="LRFD",confirmed=True)["ur"]
            try:
                if enclosure["lower_bound_ur"]>max(score(st) for st in stations)+1e-10:stations=[*stations,enclosure["best_actual_station"]]
            except (KeyError,TypeError,ValueError):bounded=False
        rows=[]
        for station in stations:
            try:
                s=station["section"];n=s["N_compression_kn"];axis="compression" if n>=0 else "tension"
                h=h1_interaction(axial_kn=abs(n),m_major_knm=s["M_major_knm"],m_minor_knm=s["M_minor_knm"],
                  axial_available_kn=b["axial_compression_kn"] if n>=0 else b["axial_tension_kn"],major_available_knm=b["major_available_knm"],minor_available_knm=b["minor_available_knm"],axial_kind=axis,method="LRFD",confirmed=True)
                x=station["x_m"]
                if type(x) not in (int,float) or not math.isfinite(x):raise ValueError("Invalid sample location")
                rows.append({"x_m":x,"sample_side":station.get("sample_side","native_quarter"),"actions":s,"check":h})
            except (ValueError,TypeError,KeyError):
                # Retain any demonstrated failure, never use partial rows as a full check.
                continue
        if not rows:cases[cname]={**hold,"reason":"No usable concurrent sample"};continue
        gov=max(rows,key=lambda row:row["check"]["ur"])
        item={"Status":"FAIL" if gov["check"]["ur"]>1 else "REVIEW","Gov. UR":gov["check"]["ur"],"Gov. UR is lower bound":True,"Gov. Combo":cname,
              "Gov. station_m":gov["x_m"],"Gov. station_side":gov["sample_side"],"H1 Interaction UR":gov["check"]["ur"],"code":"AISC 360-22 H1","H1 clause":gov["check"]["clause"],"source_class":b["source_class"],"capacity_reference":b["capacity_reference"],
              "station_count":len(rows),"station_expected":len(stations),"station_checks":rows,"scope":"Sampled H1 checks only: station maximum is a lower bound, not a continuous or full design envelope. Project-declared capacities; Chapter C, E4, shear, torsion, local and connection checks not independently qualified."}
        if bounded:
            high=enclosure["upper_bound_ur"];low=gov["check"]["ur"]
            if high>=low:
                item["continuous_enclosure"]={**enclosure,"lower_bound_ur":low,"absolute_gap":high-low,
                    "threshold_status":"DEMONSTRATED_FAILURE" if low>1 else "BOUNDED_AT_OR_BELOW_UNITY" if high<=1 else "STRADDLES_UNITY"}
                item["scope"]+=" Conservative continuous native-action enclosure retained, with actual station lower bound and upper bound; no general strength approval."
            else:item["continuous_enclosure"]={"status":"NOT_EVALUATED","reason":"Native samples exceed computed upper bound"}
        elif isinstance(enclosure,dict):item["continuous_enclosure"]=enclosure
        cases[cname]=item;all_rows.append(item)
    worst=max(all_rows,key=lambda v:v["Gov. UR"],default=None)
    return {"Status":"FAIL" if worst and worst["Gov. UR"]>1 else "REVIEW" if worst else "NOT_EVALUATED","Gov. UR":worst["Gov. UR"] if worst else None,"Gov. UR is lower bound":bool(worst),"Gov. Combo":worst["Gov. Combo"] if worst else None,"case_checks":cases,"code":"AISC 360-22 H1 project-declared sampled screen","engineering_qualified":False,"reason":"Project-supplied case strengths and signed sampled actions; no general design approval."}
