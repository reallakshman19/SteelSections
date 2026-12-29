"""Case- and source-bound foundation resistance screens, not geotechnical design.

Vertical contact comes ONLY from the qualified native coupled or shell result.
The user declares allowable/factored ground resistance and actual load level;
a soil modulus does not imply capacity. Sliding uses a separately reviewed
ground-plane horizontal action, not automatically reassigned frame restraints.
Tension-only seat capacity uses actual signed concurrent seat force and exact
source-specific resistance, not a nominal anchor area or guessed foundation.
"""
from __future__ import annotations
import hashlib
import json
import math
from core.workbench_sleeper_transfer import _equal

SCHEMA="steel-sections/foundation-resistance-review/v1"
ACI_SHA="306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e"
SOURCE_NOTE="ACI 318M-19 §13.2.6.1 (PDF p196, printed p194) delegates foundation bearing, sliding and overturning proportioning to the governing building code; no universal soil resistance follows from ACI."
DEADBAND_KN=.001

def _num(v,name,minimum=0,strict=False):
    if type(v) not in (float,int) or not math.isfinite(v) or v<minimum or (strict and v==minimum):
        raise ValueError(f"Explicit finite {name} required")
    return float(v)

def _ref(v,name):
    if not isinstance(v,str) or not v.strip() or len(v)>2000:raise ValueError(f"Explicit {name} source reference required")
    return v.strip()

def _signed(v,name):
    if type(v) not in (int,float) or not math.isfinite(v):raise ValueError(f"Explicit finite signed {name} required")
    return float(v)

def _hold(reason):return {"status":"NOT_EVALUATED","reason":reason,"ur":None,"engineering_qualified":False}

def _ratio(demand,capacity,unit,extra):
    if capacity<0 or demand<0:raise ValueError("Negative resistance or scalar magnitude")
    if capacity==0 and demand==0:status="REVIEW_ZERO_ACTION";ur=None
    elif capacity==0:status="FAIL_NO_RESISTANCE";ur=None
    else:ur=demand/capacity;status="FAIL_SCREEN" if ur>1 else "REVIEW_SCREEN"
    return {"status":status,"demand":demand,"resistance":capacity,"unit":unit,"ur":ur,"engineering_qualified":False,**extra}

def _attempt(fn):
    try:return fn()
    except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError) as exc:return _hold(str(exc))

def _rollup(rows):
    states=[r.get("status","NOT_EVALUATED") for r in rows]
    if any(s.startswith("FAIL") for s in states):return "FAIL_BOUNDED_SCREEN"
    if any(s in ("NOT_EVALUATED","REVIEW_INCOMPLETE","DIAGNOSTIC_LOAD_BASIS_UNQUALIFIED") for s in states):return "REVIEW_INCOMPLETE"
    return "REVIEW_ONLY"

def _contact_vectors(pressures,ground,settlement):
    if not (isinstance(pressures,list) and isinstance(ground,list) and isinstance(settlement,list) and len(pressures)==len(ground)==len(settlement)>0):
        raise ValueError("Complete aligned native contact pressure, reaction and settlement required")
    p=[_num(v,"contact pressure") for v in pressures]; N=[_num(v,"ground reaction") for v in ground];u=[_signed(v,"settlement") for v in settlement]
    return max(p),sum(N),1000*max(0.,max(u))

def contact_checks(*, fine, coarse, declaration, level, actual_horizontal=None):
    """Independent ground screens; conservative coarse/fine peak/min envelope
    for each scalar, no fabricated simultaneous force vectors.
    """
    if level not in ("SLS","ULS"):raise ValueError("Explicit SLS or ULS named combination basis required")
    if not isinstance(declaration,dict):raise ValueError("Project geotechnical declaration required")
    peak,N,settle=_contact_vectors(fine["pressure_kpa"],fine["ground_reaction_kn"],fine["settlement_m"])
    cpeak,cN,csettle=_contact_vectors(coarse["pressure_kpa"],coarse["ground_reaction_kn"],coarse["settlement_m"])
    src=_ref(declaration.get("source"),"project soil resistance")
    result={"fine_peak_gross_kpa":peak,"coarse_peak_gross_kpa":cpeak,"fine_compression_kn":N,"coarse_compression_kn":cN,
            "fine_max_settlement_mm":settle,"coarse_max_settlement_mm":csettle,"level":level,"source":src,
            "bearing":_hold("No bearing limit declared for this named level"),
            "settlement":_hold("No settlement criterion declared for this named service case"),
            "sliding":_hold("No explicitly reviewed same-case horizontal demand and project friction resistance")}
    if declaration.get("vertical_basis_confirmed") is not True:
        result["reason"]="Confirm actual total vertical contact pressures include the applicable gravity, groundwater and surcharge basis; no capacity comparison."
        result["status"]="REVIEW_INCOMPLETE";return result
    def bearing():
        b=declaration.get("bearing") or {}
        limit=_num(b.get("capacity_kpa"),"named level soil bearing resistance",strict=True)
        mode=b.get("pressure_basis")
        source=_ref(b.get("source"),"gross/net bearing limit and load level")
        if mode=="GROSS":offset=0.
        elif mode=="NET_ADDITIONAL":offset=_num(b.get("removed_overburden_kpa"),"project removed-overburden reference")
        else:raise ValueError("Select gross bearing or net-additional bearing with explicit offset")
        if (level=="SLS" and b.get("resistance_level")!="ALLOWABLE_SERVICE") or (level=="ULS" and b.get("resistance_level")!="FACTORED_STRENGTH"):
            raise ValueError("Bearing capacity basis does not match named service/strength actions")
        demand_signed=max(peak,cpeak)-offset
        return _ratio(max(0.,demand_signed),limit,"kPa",{"gross_peaks_kpa":[cpeak,peak],"removed_overburden_kpa":offset,"signed_net_or_gross_kpa":demand_signed,
            "pressure_basis":mode,"resistance_level":b["resistance_level"],"source":source,"method":"PROJECT_LIMIT_VS_MAX_NATIVE_COMPRESSION_NODE; DISCRETE_WINKLER_NOT_CONTINUUM"})
    if declaration.get("bearing") is not None:result["bearing"]=_attempt(bearing)
    def settlement():
        z=declaration.get("settlement") or {}
        if level!="SLS":raise ValueError("Settlement service criterion cannot be compared to a strength combination")
        return _ratio(max(settle,csettle),_num(z.get("limit_mm"),"maximum service settlement limit",strict=True),"mm",
                      {"source":_ref(z.get("source"),"settlement limit"),"method":"MAX_DOWNWARD_NATIVE_NODAL_DISPLACEMENT","uplift_not_a_settlement_pass":True})
    if declaration.get("settlement") is not None:result["settlement"]=_attempt(settlement)
    def sliding():
        s=declaration.get("sliding") or {}
        if s.get("ground_plane_path_confirmed") is not True:raise ValueError("Explicit independent ground-plane action path and no omitted overturning/torsion required")
        coeff=_num(s.get("mu"),"project friction coefficient",strict=True)
        if coeff>1:raise ValueError("Friction coefficient outside this conservative 0<mu<=1 scope")
        friction_source=_ref(s.get("source"),"friction coefficient and factor")
        if actual_horizontal is None:
            if s.get("action_basis")!="EXTERNAL_GROUND_PLANE_ONLY_NO_FRAME_REALLOCATION":
                raise ValueError("Horizontal loads from the independent frame restraints must not be transferred to soil automatically")
            Hx,Hz,My=(_signed(s.get(k),k) for k in ("Fx_kn","Fz_kn","My_knm"))
            action_ref=_ref(s.get("action_reference"),"distinct same-case horizontal action at ground plane")
            basis="DECLARED_GROUND_PLANE_ACTION_NOT_FEA"
        else:
            if s.get("action_basis")!="SHELL_REFERENCE_ANCHOR_REPLACEMENT_REVIEW":
                raise ValueError("Confirm the idealized shell in-plane reactions are assessed as a net resultant replacement screen")
            Hx,Hz,My=(actual_horizontal[k] for k in ("Fx_kn","Fz_kn","My_knm"))
            action_ref=actual_horizontal["reference"];basis="ACTUAL_SHELL_APPLIED_RESULTANT_ABOUT_BASE_CENTROID"
        H=math.hypot(Hx,Hz)
        if abs(My)>1e-6:raise ValueError("Vertical-axis torsion is nonzero; translational friction screen cannot qualify combined sliding/torsion")
        if level=="SLS":
            fs=_num(s.get("factor"),"service sliding safety factor",minimum=1)
            if s.get("resistance_level")!="ALLOWABLE_SERVICE":raise ValueError("Service sliding requires allowable/safety-factor basis")
            mult=1/fs
        else:
            mult=_num(s.get("factor"),"strength sliding resistance factor",strict=True)
            if mult>1 or s.get("resistance_level")!="FACTORED_STRENGTH":raise ValueError("Strength sliding requires explicit 0<phi<=1 strength resistance basis")
        normal=min(N,cN)
        return _ratio(H,coeff*normal*mult,"kN",{"Fx_kn":Hx,"Fz_kn":Hz,"My_knm":My,"normal_kn":normal,"mu":coeff,"factor":s["factor"],
              "source":friction_source,"action_reference":action_ref,"action_basis":basis,"method":"FRICTION_ONLY_RESULTANT_SCREEN_NO_PASSIVE_COHESION_OR_TORSION"})
    if declaration.get("sliding") is not None:result["sliding"]=_attempt(sliding)
    result["status"]=_rollup([result[k] for k in ("bearing","settlement","sliding")])
    return result

def anchor_screen(*, seat_id, coarse_kn, fine_kn, mesh_status, level, declaration, sleeper=None, station_ratio=None):
    # Down-positive seat demand. Coarse/fine tension check cannot be hidden by
    # a global norm. Capacity is the factored group tension at this exact seat.
    if mesh_status!="REVIEW_DIRECTION_ONLY":return _hold("Seat direction mesh-sensitive; refine before anchorage assessment")
    demand=max(0.,-coarse_kn,-fine_kn)
    if demand<=DEADBAND_KN:return {"status":"REVIEW_ZERO_OR_NEAR_ZERO_TENSION","demand_kn":demand,"ur":None,"seat_id":seat_id,"engineering_qualified":False,
        "reason":"Numerical 1 N reporting deadband; no anchorage capacity inferred"}
    if level!="ULS":return _hold("Tension anchor strength comparison requires current named strength combination")
    if not isinstance(declaration,dict) or declaration.get("tension_only_path_confirmed") is not True or declaration.get("seat_id")!=seat_id:
        return _hold("Explicit exact seat tension-only anchorage declaration required")
    def calc():
        src=_ref(declaration.get("source"),"actual installed group geometry, tension resistance and remaining load paths")
        method=declaration.get("method")
        if method=="DECLARED_GROUP_DESIGN_RESISTANCE":
            return _ratio(demand,_num(declaration.get("design_tension_kn"),"source-specified factored anchor group tension resistance",strict=True),"kN",
                          {"seat_id":seat_id,"method":method,"source":src,"demand_basis":"COARSE_FINE_MAX_TENSION_ONLY","coarse_seat_down_kn":coarse_kn,"fine_seat_down_kn":fine_kn})
        if method=="ACI_ESR2691_TWO_ANCHOR_DIAGNOSTIC":
            # Exactly the already source-verified product scope; geometry
            # derives from actual reviewed centreline seat and declared
            # symmetric transverse pair. No arbitrary generic anchor table.
            if sleeper is None or station_ratio is None or declaration.get("confirm_equal_centered_transverse_pair") is not True:
                raise ValueError("Confirm actual two equal FH II 12 S M8 anchors straddling the reviewed centreline seat transversely")
            from core.us_aci_esr_group import source_product_screen,PRODUCT
            spacing=_num(declaration.get("spacing_mm"),"actual transverse anchor centre spacing",strict=True)
            fc=_num(declaration.get("fc_mpa"),"actual cracked normal-weight concrete f'c",strict=True)
            phi=_num(declaration.get("concrete_phi"),"source-specific concrete breakout strength factor",strict=True)
            if not math.isclose(phi,.65,abs_tol=1e-12,rel_tol=0):raise ValueError("Only ESR2691 tension source factor .65 is qualified; manual override refused")
            length=math.dist(sleeper.p1_xyz_m,sleeper.p2_xyz_m)*1000
            near=min(station_ratio,1-station_ratio)*length;far=max(station_ratio,1-station_ratio)*length
            if far<90 or spacing>=sleeper.width_m*1000:raise ValueError("Anchor layout outside declared sleeper geometry / remote far edge scope")
            g={"spacing_mm":spacing,"edge_mm":near,"opposite_edge_mm":far,"thickness_mm":sleeper.depth_m*1000,"side_edge_mm":(sleeper.width_m*1000-spacing)/2}
            product=source_product_screen(product_id=PRODUCT,fc_mpa=fc,geometry=g,cracked_state="CRACKED",tension_kn=demand,confirmed_equal_participation=True,confirmed_condition_b=True,source_reference=src)
            rows=product["limit_states"];br=dict(rows["TENSION_BREAKOUT"]);br.update(resistance=br["available_kn"],demand=br["demand_kn"],unit="kN");steel=rows["STEEL_TENSION"]
            out=_ratio(demand,product["tension_available_kn"],"kN",{"seat_id":seat_id,"method":method,"source":src,"geometry":g,"product_id":PRODUCT,"source_correction_status":product["source_correction_status"],"source_discrepancy":product["source_discrepancy"],
                       "limit_states":{"concrete_breakout":br,"steel_tension":steel,"pullout":rows["PULLOUT"],"splitting":rows["SPLITTING"],"combined_shear":_hold("Other seat restraints are not anchor shear demand")}})
            if out["status"]=="REVIEW_SCREEN":out["status"]="REVIEW_INCOMPLETE"
            return out
        raise ValueError("Choose declared factored group resistance or the exact existing ACI ESR2691 product diagnostic")
    return _attempt(calc)

def study_basis_sha(hashes,model,uls,sls):
    source={"geometry":hashes["geometry_sha256"],"stiffness":hashes["stiffness_sha256"],"loads":hashes["load_sha256"],
            "profiles":model.code_basis,"grade":model.grade,"coupled_inputs":model.metadata.get("coupled_sleeper_studies",{}),
            "named_combinations":{"ULS":uls,"SLS":sls},"method":"VERTICAL_COUPLED_FIRST_ORDER"}
    from core.workbench_schema import _numeric_canonical
    return hashlib.sha256(json.dumps(_numeric_canonical(source),sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def assess_coupled(model, studies, hashes, uls, sls, coverage):
    if not studies:return studies
    basis=study_basis_sha(hashes,model,uls,sls)
    reviewed=model.metadata.get("foundation_resistance_reviews",{})
    groups={k:"ULS" for k in uls};groups.update({k:"SLS" for k in sls})
    if set(uls)&set(sls):groups={}
    incomplete=str(coverage.get("design_basis_status","")).startswith("HOLD_")
    for sid,study in studies.items():
        if study.get("backend") == "rust":
            study["foundation_resistance"] = {
                "status": "NOT_EVALUATED", "cases": {},
                "reason": "Rust coupled sleeper response is qualified for soil contact review only",
            }
            continue
        study["resistance_study_basis_sha256"]=basis
        study["resistance_case_groups"]=groups
        record=reviewed.get(sid) if isinstance(reviewed,dict) else None
        if record is None:continue
        if not isinstance(record,dict) or record.get("schema")!=SCHEMA or record.get("study_basis_sha256")!=basis or record.get("confirmed") is not True:
            study["foundation_resistance"]={"status":"NOT_EVALUATED","reason":"Source declaration stale or unconfirmed; solve and review current exact study","cases":{}}
            continue
        cases={};inputs=record.get("cases",{})
        if not isinstance(inputs,dict):inputs={}
        s=next((x for x in model.sleepers if x.id==sid),None)
        geom={x["support_id"]:x for x in study.get("snapshot",{}).get("supports",[])}
        for cid,c in study.get("cases",{}).items():
            d=inputs.get(cid)
            if c.get("status")!="REVIEW_MESH_CONVERGED" or cid not in groups or not isinstance(d,dict):
                cases[cid]={"status":"NOT_EVALUATED","reason":"Current mesh-converged unambiguous named case and explicit source declaration required"};continue
            level=groups[cid]
            if level!=d.get("level"):
                cases[cid]={"status":"NOT_EVALUATED","reason":"Declared load level differs from actual named combination"};continue
            try:
                cc=contact_checks(fine=c["fine"],coarse=c["coarse"],declaration=d,level=level)
                anchors={}
                by_seat=d.get("anchors") or {}
                for i,v in enumerate(c["seat_mesh_direction"]):
                    aid=v["seat_id"];sp=geom.get(aid,{})
                    a=by_seat.get(aid)
                    if a and a.get("method")=="ACI_ESR2691_TWO_ANCHOR_DIAGNOSTIC":
                        from core.us_code_basis import US_CODE,jurisdiction_applicability
                        if model.code_basis!=US_CODE or model.design_opts.get("us_code_basis",{}).get("aci")!="318-19" or model.design_opts.get("us_code_basis",{}).get("method")!="LRFD" or jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":
                            anchors[aid]=_hold("ACI product screen needs explicit consistent ACI 318M-19 project profile");continue
                        from core.us_aci_group_binding import nonseismic_case_provenance
                        try:provenance=nonseismic_case_provenance(model,cid,d.get("manual_nonseismic_roles"),d.get("manual_nonseismic_reference"))
                        except (ValueError,KeyError,TypeError) as exc:anchors[aid]=_hold(str(exc));continue
                    anchors[aid]=anchor_screen(seat_id=aid,coarse_kn=v["coarse_kn"],fine_kn=v["fine_kn"],mesh_status=v["status"],level=level,declaration=a,sleeper=s,station_ratio=sp.get("station_ratio"))
                    if a and a.get("method")=="ACI_ESR2691_TWO_ANCHOR_DIAGNOSTIC" and anchors[aid]["status"]!="NOT_EVALUATED":anchors[aid]["action_provenance"]=provenance
                cc["anchors"]=anchors;cc["status"]=_rollup([cc,*anchors.values()])
                if incomplete:cc["status"]="DIAGNOSTIC_LOAD_BASIS_UNQUALIFIED"
                cases[cid]=cc
            except (ValueError,TypeError,KeyError,AttributeError) as exc:cases[cid]={"status":"NOT_EVALUATED","reason":str(exc)}
        study["foundation_resistance"]={"schema":SCHEMA,"study_basis_sha256":basis,"cases":cases,"status":_rollup(list(cases.values())) if cases else "NOT_EVALUATED",
              "engineering_qualified":False,"warning":"Case-specific independent resistance screens only; no bearing continuum, sliding deformation or anchorage/combined project approval.","code_note":SOURCE_NOTE,"aci_source_sha256":ACI_SHA}
    return studies


def trench_basis_snapshot(geometry,shell):
    keys=("nu","E_factor","base_down_kpa","support_mode","soil_k_kn_m3","horizontal_restraint","mesh_longitudinal","mesh_transverse","mesh_height","source")
    return {"geometry":geometry,"shell_support_basis":{k:shell.get(k) for k in keys}}

def assess_trench_foundation(result,declaration):
    if declaration is None:return None
    if not isinstance(declaration,dict) or declaration.get("confirmed") is not True or not _equal(declaration.get("basis_snapshot"),trench_basis_snapshot(result["inputs"]["geometry"],result["inputs"]["shell"])):
        return {"status":"NOT_EVALUATED","reason":"Shell resistance source binding stale or unconfirmed: rebind exact geometry, support and declared loads","engineering_qualified":False}
    if result["supports"]["mode"]!="WINKLER_COMPRESSION_ONLY" or result["equilibrium"]["status"]!="PASS":
        return {"status":"NOT_EVALUATED","reason":"Actual equilibrium-qualified compression-only soil required","engineering_qualified":False}
    g=result["inputs"]["geometry"];source=result["source"]["geometry_pressure"];f=result["load_basis"];level={"SERVICE":"SLS","STRENGTH":"ULS"}.get(f["level"])
    if level is None:return {"status":"NOT_EVALUATED","reason":"Characteristic/project-defined loads need explicit service or strength case","engineering_qualified":False}
    if declaration.get("level")!=level:return {"status":"NOT_EVALUATED","reason":"Resistance declaration level differs from actual pressure load level","engineering_qualified":False}
    if declaration.get("case_name")!=f["named_case"]:return {"status":"NOT_EVALUATED","reason":"Resistance declaration named case differs from current shell pressure case","engineering_qualified":False}
    contact=result["soil_contact"];vec={"pressure_kpa":[max(0.,c["pressure_kpa"]) for c in contact],"ground_reaction_kn":[max(0.,c["reaction_kn"]) for c in contact],"settlement_m":[c["settlement_m"] for c in contact]}
    F=f["applied_force_kn"];M=f["applied_moment_about_origin_knm"];my=M[1]-g["length_m"]/2*F[0]
    # A single native shell mesh is a numerical review, not a convergence certificate.
    horizontal={"Fx_kn":F[0],"Fz_kn":F[2],"My_knm":my,"reference":source}
    try:r=contact_checks(fine=vec,coarse=vec,declaration=declaration,level=level,actual_horizontal=horizontal)
    except (ValueError,TypeError,KeyError) as exc:return {"status":"NOT_EVALUATED","reason":str(exc),"engineering_qualified":False}
    r["status"]="FAIL_BOUNDED_SCREEN" if r["status"].startswith("FAIL") else "REVIEW_SINGLE_MESH"
    r.update(schema=SCHEMA,engineering_qualified=False,code_note=SOURCE_NOTE,aci_source_sha256=ACI_SHA,
             warning="Single current shell mesh; compare refinement independently. Net horizontal resultant replacement screen does not solve local sliding, torsion, overturning stability, anchor layout or soil continuum.")
    return r
