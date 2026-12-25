"""Independent validation of additive A1/A2 receipts in matched legacy replays."""
import math

def same(a,b):
    return math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8)

def member_length(m):
    return math.dist([m[k+"i_m"] for k in "xyz"],[m[k+"j_m"] for k in "xyz"])

def validate_and_remove_audit_receipts(result, model):
    """Only verified additive fields are removed. All original fields still compare."""
    receipt={}
    absolute=result.pop("absolute_translation_screen")
    assert same(absolute["max_mm"],result["max_defl_mm"])
    assert same(absolute["limit_mm"],result["defl_limit_mm"])
    assert absolute["status"]==("FAIL" if absolute["max_mm"]>absolute["limit_mm"] else "PASS")
    spans=result.pop("physical_span_serviceability")
    groups={}
    for m in model["members"]:
        groups.setdefault(m.get("physical_span_id") or m["id"],[]).append(m)
    expected={k:v for k,v in groups.items() if any(m.get("is_cantilever") or m["role"] in {"beam","girder","tie"} for m in v)}
    assert {s["span_id"] for s in spans["spans"]}==set(expected)
    for s in spans["spans"]:
        group=expected[s["span_id"]]
        assert set(s["member_ids"])=={m["id"] for m in group}
        if s["status"]=="NOT_EVALUATED":
            assert s["reason"] and not s["cases"]
            continue
        assert set(s["cases"])==set(result["combination_factors"]["SLS"])
        ratio=model["analysis"]["cantilever_deflection_ratio" if group[0].get("is_cantilever") else "portal_deflection_ratio"]
        assert same(s["span_length_m"],sum(member_length(m) for m in group))
        assert same(s["entered_ratio"],ratio) and same(s["limit_mm"],1000*s["span_length_m"]/ratio)
        for name,c in s["cases"].items():
            assert c["coverage"]=="CONTINUOUS" and not c["withheld_member_ids"],(s["span_id"],name,c)
            assert same(math.hypot(*c["relative_global_mm"]),c["max_mm"])
            assert same(c["ur"],c["max_mm"]/s["limit_mm"])
            assert c["status"]==("FAIL" if c["max_mm"]>s["limit_mm"] else "PASS")
            assert c["diagnostic_ur"] is None
            if c["member_id"] is not None:
                m=next(m for m in group if m["id"]==c["member_id"])
                assert -1e-8<=c["station_m"]<=member_length(m)+1e-8
        assert s["status"]==("FAIL" if any(c["status"]=="FAIL" for c in s["cases"].values()) else "PASS")
    st=[s["status"] for s in spans["spans"]]
    assert spans["status"]==("FAIL" if "FAIL" in st else "REVIEW" if any(v=="NOT_EVALUATED" for v in st) else "PASS" if st else "NOT_EVALUATED")
    ds=result.pop("deflection_status")
    assert ds==("FAIL" if "FAIL" in (absolute["status"],spans["status"]) else "REVIEW" if spans["status"]=="REVIEW" else "PASS")
    assert result["defl_ok"]=={"PASS":True,"FAIL":False}.get(ds)
    receipt["physical_span_count"]=len(st)
    receipt["span_status"]=spans["status"]
    receipt["absolute_status"]=absolute["status"]
    receipt["deflection_status"]=ds
    lc=result.pop("load_case_coverage",None)
    if lc is not None:
        active={case for l in model["interface_loads"] for case,values in l["actions_by_case"].items() if any(values.values())}
        if model["metadata"].get("include_self_weight",True) and model["members"]:active.add("D")
        membership={g:{c:sorted(n for n,f in combos.items() if f.get(c,0)!=0) for c in sorted(active)} for g,combos in result["combination_factors"].items()}
        absent={g:sorted(c for c,names in m.items() if not names) for g,m in membership.items()}
        omitted=sorted(c for c in active if all(c in n for n in absent.values()))
        explicit=bool(model.get("load_combinations")) or bool(model["analysis"].get("combinations_json","").strip())
        assert lc["actual_nonzero_cases"]==sorted(active)
        assert lc["combination_membership"]==membership and lc["absent_by_group"]==absent and lc["omitted_from_all"]==omitted
        assert lc["policy"]==("EXPLICIT_PROJECT_REGISTER" if explicit else "LEGACY_GENERATED_POLICY")
        assert lc["code_basis"]==model["code_basis"] and lc["status"]==("NOT_EVALUATED" if omitted else "REVIEW" if any(absent.values()) or not explicit else "PASS")
        assert not omitted,"Matched legacy journeys changed coverage: explicit reconciliation required"
        receipt["load_case_coverage"]=lc["status"]
    mb=result.pop("material_stiffness_basis",None)
    if mb is not None:
        assert mb["code_basis"]==model["code_basis"] and same(mb["actual_E_mpa"],model["analysis"]["elastic_modulus_mpa"])
        assert mb["declared"]==model["metadata"].get("elastic_modulus_basis")
        ref=mb["reference"]
        if ref is not None:assert mb["matches_reference"]==same(mb["actual_E_mpa"],ref["E_mpa"])
        receipt["stiffness_basis_status"]=mb["status"]
    return receipt
