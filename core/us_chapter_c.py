"""Source-linked Chapter C diagnostic; no general direct-analysis certification.

Checks actual declared one-level gravity/notional load transport and reduced
stiffness on the solved frame, plus actual C2.3(b) tau for nonslender W sections.
No inference from arbitrary load names; no solver default or design resistance
change. Full DAM scope, both directions, installed restraints, E7 and
second-order physical equilibrium remain separately required.
"""
import math
from dataclasses import replace
from core.workbench_schema import compute_model_hashes,validate_solve_ready
from core.workbench_actions import actions_at_target
from core.us_member_eg import positive

KEY="us_chapter_c_review"
def basis(model):
    return compute_model_hashes(replace(model,design_opts={k:v for k,v in model.design_opts.items() if k!=KEY}))["canonical_sha256"]

def notional_force(yi_kn,alpha=1.):
    if type(yi_kn) not in (int,float) or not math.isfinite(yi_kn) or yi_kn<0 or alpha not in (1.,1.6):
        raise ValueError("Explicit nonnegative gravity and LRFD/ASD factor required")
    return .002*alpha*yi_kn

def tau_b(pr_kn,pns_kn,alpha=1.):
    if type(pr_kn) not in (int,float) or not math.isfinite(pr_kn) or pr_kn<0 or not positive(pns_kn) or alpha not in (1.,1.6):
        raise ValueError("Explicit valid compression demand and cross-section strength required")
    ratio=alpha*pr_kn/pns_kn
    if ratio>=1:return {"ratio":ratio,"tau":None,"status":"FAIL","reason":"Cross-section demand reaches/exceeds Pns"}
    tau=1. if ratio<=.5 else 4*ratio*(1-ratio)
    return {"ratio":ratio,"tau":tau,"status":"REVIEW" if tau==1 else "NOT_EVALUATED","reason":"C2.3(b) tau=1 eligible for this scoped member" if tau==1 else "Additional flexural stiffness reduction or applicable C2.3(c) notional load required"}

def review(model,result):
    raw=model.design_opts.get(KEY)
    if raw is None:return None
    hold={"schema":"steel-sections/chapter-c-scope-review/1","method":"NATIVE_FEA_PLUS_CODE_FORMULA_DIAGNOSTIC","engineering_qualified":False,"status":"NOT_EVALUATED","scope":"One explicitly declared level and a single signed gravity/notional LRFD combination. No automatic design approval."}
    try:
        if (model.code_basis!="AISC360_ASCE7_ACI318" or not isinstance(raw,dict) or raw.get("confirmed") is not True
            or raw.get("model_basis_sha256")!=basis(model) or not isinstance(raw.get("source"),str) or not raw["source"].strip()):
            raise ValueError("Source declaration missing, stale or incompatible")
        if model.metadata.get("include_self_weight",True) or model.foundations or model.sleepers or any(s.spring_stiffness_6dof for s in model.supports):
            raise ValueError("This diagnostic uses explicitly represented gravity, not unallocated self-weight, foundations or springs")
        case=raw["case"];factors=model.load_combinations["ULS"][case];actual_factors=result["combination_factors"]["ULS"][case]
        if actual_factors!=factors:raise ValueError("Native factors disagree with declared exact LRFD row")
        if any(factors.get(c,0)!=0 and (any(v["start_kn_m"]) or any(v["end_kn_m"])) for l in model.member_line_loads for c,v in l.actions_by_case.items()):
            raise ValueError("Chapter C gravity/notional allocation is not qualified for active member line loads")
        nominal=raw["nominal_e_mpa"];fy=raw["fy_mpa"];height=raw["level_y_m"];direction=raw["direction"]
        if not positive(nominal,fy) or nominal<=fy or not math.isfinite(height) or direction not in ("+X","-X","+Z","-Z"):
            raise ValueError("Invalid nominal material or explicit level/direction")
        gset=raw["gravity_load_ids"];nset=raw["notional_load_ids"]
        if not isinstance(gset,list) or not isinstance(nset,list) or len(set(gset+nset))!=len(gset+nset) or not gset or not nset:
            raise ValueError("Explicit distinct actual gravity and notional action IDs required")
        gravity=notional=0.;seen=set();axis="F"+direction[1];sign=1 if direction[0]=="+" else -1
        for ld in model.interface_loads:
            a={k:sum(factors.get(lc,0)*actions_at_target(ld,lc)[k] for lc in ld.actions_by_case) for k in ("FX","FY","FZ","MX","MY","MZ")}
            if not any(v for v in a.values()):
                if ld.id in gset+nset:raise ValueError("Declared action has no nonzero factored load")
                continue
            # Explicit level IDs, all nonzero active actions accounted for, no moments or eccentric load mapping.
            if ld.id not in gset+nset or ld.target_type not in ("port","member") or abs(ld.xyz_m[1]-height)>1e-8:
                raise ValueError("Unallocated actual action or load outside declared level")
            seen.add(ld.id)
            wanted="FY" if ld.id in gset else axis
            if any(abs(v)>1e-8 for k,v in a.items() if k!=wanted):
                raise ValueError("Declared gravity/notional action contains other components")
            v=a[wanted]
            if ld.id in gset:
                if v>=0:raise ValueError("Gravity actions must act downward")
                gravity-=v
            else:
                if sign*v<=0:raise ValueError("Notional actions must match declared signed direction")
                notional+=sign*v
        if seen!=set(gset+nset):raise ValueError("Missing exact declared active load IDs")
        expected=notional_force(gravity);ok=math.isclose(notional,expected,rel_tol=1e-9,abs_tol=1e-8)
        stiff=model.analysis.elastic_modulus_mpa/nominal
        stiff_ok=math.isclose(stiff,.8,rel_tol=1e-9)
        # Nonslender gross geometry is a conservative upper bound on clear-web ratio.
        sections=validate_solve_ready(model)["sections"];rows=[]
        for m in model.members:
            s=sections[m.section];r=result["members"][m.id]["combo_forces"][case];pr=r["F_comp_kn"]
            limit=math.sqrt(nominal/fy);f=s.B/(2*s.T);w=s.D/s.t
            if (not any(x["name"]==m.section for x in model.custom_sections) or s.section_type not in ("UB","UC") or f>.56*limit or w>1.49*limit):
                rows.append({"member_id":m.id,"status":"NOT_EVALUATED","reason":"Nonslender source W cross-section Pns not established by conservative gross-web bound","pr_kn":pr});continue
            pns=fy*s.A*1000
            rows.append({"member_id":m.id,"pr_kn":pr,"pns_kn":pns,"flange_ratio":f,"gross_web_ratio":w,**tau_b(pr,pns)})
        eq=result["equilibrium_by_combo"][case]
        conv=result.get("p_delta_convergence_by_combo",{}).get(case,{})
        comparison=None
        ref=raw.get("reference_comparison")
        if isinstance(ref,dict):
            ports=ref.get("drift_port_ids");refval=ref.get("drift_mm")
            if not isinstance(ports,list) or len(ports)<1 or len(set(ports))!=len(ports) or not positive(refval):raise ValueError("Invalid reference drift declaration")
            k=0 if direction[1]=="X" else 2
            actual=abs(sum(result["node_displacements_all"][case][p][k] for p in ports)/len(ports))*1000
            comparison={"source":raw["source"],"drift_port_ids":ports,"expected_drift_mm":refval,"actual_drift_mm":actual,"error_pct":100*abs(actual/refval-1),"status":"REFERENCE_COMPARISON_ONLY"}
        return {**hold,"source":raw["source"],"case":case,"direction":direction,"level_y_m":height,
                "status":"FAIL" if not ok or not stiff_ok or eq["status"]=="FAIL" or any(r["status"]=="FAIL" for r in rows) else "REVIEW" if eq["status"]=="PASS" and conv.get("status")=="CONVERGED" else "NOT_EVALUATED",
                "gravity_kn":gravity,"notional_expected_kn":expected,"notional_actual_kn":notional,"notional_check":"MATCH" if ok else "MISMATCH",
                "nominal_e_mpa":nominal,"actual_e_mpa":model.analysis.elastic_modulus_mpa,"stiffness_factor":stiff,"stiffness_check":"MATCH" if stiff_ok else "MISMATCH",
                "member_tau":rows,"equilibrium":eq,"p_delta_convergence":conv,"analysis_scope":"SECOND_ORDER_CONVERGED" if conv.get("status")=="CONVERGED" else "FIRST_ORDER_REFERENCE_ONLY","reference_comparison":comparison,
                "reason":"No full Chapter C qualification: system imperfection directions, source Pns for all stability members, independent restraint and P-Delta/P-small-delta effects must be established; exact native equilibrium retained."}
    except (TypeError,ValueError,KeyError,ZeroDivisionError,ArithmeticError) as exc:return {**hold,"reason":str(exc)}
