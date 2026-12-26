"""ASCE 7-22 §2.3.6, §12.4.2/3 source-bound factor preview, not hazard design.

Owner compressed source pp.70 and 183–184. Basic §2.3.1 included separately.
Raw QE, already-factored Eh/Emh/Ecl, and downward Ev are distinct inputs.
Capacity-limited/overstrength previews never overwrite ordinary project ULS.
"""
from itertools import product
import math
from core.us_asce_combinations import TYPES,SPECIAL,SOURCE_SHA,_stable,generate_basic_strength
HORIZONTAL_BASES=("RAW_QE_ORDINARY","FACTORED_EH","RAW_QE_OVERSTRENGTH","FACTORED_EMH","CAPACITY_LIMITED_ECL")
VERTICAL_BASES=("DERIVED_SDS_D","EXPLICIT_DOWNWARD_EV","DERIVED_SAV_D","SDC_B_ZERO")
EXCLUDED=tuple(x for x in SPECIAL if x!="E")
def _finite(v):return type(v) in (int,float) and math.isfinite(v)
def _groups(groups,active,*,required=False):
    if not isinstance(groups,list) or (required and not groups) or len(groups)>12:raise ValueError("Supply explicit existing signed horizontal patterns, max 12")
    seen=[]
    for p in groups:
        if not isinstance(p,list) or not p or any(not isinstance(x,str) or x not in active for x in p) or len(p)!=len(set(p)):
            raise ValueError("Invalid signed action pattern or repeated case ID")
        seen.extend(p)
    if len(seen)!=len(set(seen)):raise ValueError("Repeated action across seismic patterns")
    return seen
def generate_seismic_strength(*,active_case_ids,basic_patterns,absent_types,special_absent,confirmed,project_reference,
                              horizontal_basis,horizontal_patterns,horizontal_reference,vertical_basis,vertical_cases,vertical_reference,
                              sdc,rho=None,omega0=None,sds=None,sav=None,live_reduction=None,live_lo_psf=None,
                              garage_or_public_assembly=None,live_reference=None,capacity_limited_required=None):
    if confirmed is not True or not isinstance(project_reference,str) or not project_reference.strip():
        raise ValueError("Explicit project reference and limited seismic scope confirmation required")
    if (not isinstance(active_case_ids,list) or not active_case_ids or any(not isinstance(k,str) or not k.strip() for k in active_case_ids)
        or len(active_case_ids)!=len(set(active_case_ids))):raise ValueError("Unique actual action IDs required")
    if horizontal_basis not in HORIZONTAL_BASES or vertical_basis not in VERTICAL_BASES or sdc not in ("B","C","D","E","F"):
        raise ValueError("Select explicit horizontal/vertical effect basis and SDC B–F")
    if not isinstance(horizontal_reference,str) or not horizontal_reference.strip() or not isinstance(vertical_reference,str) or not vertical_reference.strip():
        raise ValueError("Separate source references required for horizontal and downward vertical action bases")
    if not isinstance(special_absent,list) or len(special_absent)!=len(EXCLUDED) or set(special_absent)!=set(EXCLUDED):
        raise ValueError("Other special action applicability must be explicitly absent in this preview")
    horiz=_groups(horizontal_patterns,set(active_case_ids),required=True)
    if not isinstance(vertical_cases,list) or any(not isinstance(k,str) or k not in active_case_ids for k in vertical_cases) or len(vertical_cases)!=len(set(vertical_cases)):
        raise ValueError("Vertical effect case IDs must be unique and actual")
    if vertical_basis=="EXPLICIT_DOWNWARD_EV":
        if not vertical_cases or sds is not None or sav is not None:raise ValueError("Choose explicit downward Ev or derive from D, never both")
        dmult=None
    else:
        if vertical_cases:raise ValueError("Do not supply explicit Ev with a D-derived or zero vertical effect")
        if vertical_basis=="DERIVED_SDS_D":
            if not _finite(sds) or sds<=0 or sav is not None:raise ValueError("Supply positive source-qualified SDS for the ordinary vertical effect")
            dmult=.2*sds
        elif vertical_basis=="DERIVED_SAV_D":
            if not _finite(sav) or sav<=0 or sds is not None:raise ValueError("Supply positive source-qualified Sav when vertical-spectrum option is applicable")
            dmult=.3*sav
        else:
            if sdc!="B" or sds is not None or sav is not None:raise ValueError("Zero-Ev option restricted to explicit SDC B; soil-interface exception not evaluated")
            dmult=0.
    if horizontal_basis=="RAW_QE_ORDINARY":
        if rho not in (1.0,1.3) or type(rho) not in (int,float) or omega0 is not None or capacity_limited_required is not None:
            raise ValueError("Raw ordinary QE requires explicit rho=1.0 or 1.3; no Omega0 or capacity-limited factor")
        hmult=float(rho);ordinary=True
    elif horizontal_basis=="FACTORED_EH":
        if rho is not None or omega0 is not None or capacity_limited_required is not None:
            raise ValueError("Already-factored Eh must not be factored again")
        hmult=1.;ordinary=True
    elif horizontal_basis=="RAW_QE_OVERSTRENGTH":
        if not _finite(omega0) or omega0<1 or rho is not None or capacity_limited_required is not False:
            raise ValueError("Raw overstrength QE requires explicit Omega0, no rho and confirmed capacity-limited requirement absent")
        hmult=float(omega0);ordinary=False
    elif horizontal_basis=="FACTORED_EMH":
        if rho is not None or omega0 is not None or capacity_limited_required is not False:
            raise ValueError("Already-factored Emh requires no rho/Omega0 and confirmed capacity-limited requirement absent")
        hmult=1.;ordinary=False
    else:
        if rho is not None or omega0 is not None or capacity_limited_required is not True:
            raise ValueError("Ecl must be explicit capacity-limited effect, never factored by rho or Omega0")
        hmult=1.;ordinary=False
    if live_reduction is False:
        if any(v is not None for v in (live_lo_psf,garage_or_public_assembly,live_reference)):raise ValueError("No occupancy exception data when full live factor selected")
        lf=1.
    elif live_reduction is True:
        if not _finite(live_lo_psf) or live_lo_psf<=0 or live_lo_psf>100 or garage_or_public_assembly is not False or not isinstance(live_reference,str) or not live_reference.strip():
            raise ValueError("Reduced L requires explicit Lo <= 100 psf, non-garage/non-public-assembly occupancy and source")
        lf=.5
    else:raise ValueError("Choose full live factor or explicitly qualified reduced live factor")
    if set(horiz)&set(vertical_cases):raise ValueError("Same case cannot be both horizontal and vertical")
    basic_ids=[k for k in active_case_ids if k not in set(horiz+vertical_cases)]
    if not isinstance(basic_patterns,dict) or not basic_patterns.get("D"):
        raise ValueError("Limited seismic preview requires explicit permanent dead action pattern")
    basic=generate_basic_strength(active_case_ids=basic_ids,patterns=basic_patterns,absent_types=absent_types,
            special_absent=list(SPECIAL),confirmed=True,project_reference=project_reference)
    combos=dict(basic["combinations"]);rows=[dict(row,stage="BASIC_NON_SEISMIC") for row in basic["rows"]]
    unique={}
    L=[([], "L absent"),*((p,"L:"+str(i+1)) for i,p in enumerate(basic_patterns["L"]))]
    S=[([], "S absent"),*((p,"S:"+str(i+1)) for i,p in enumerate(basic_patterns["S"]))]
    dq=[case for p in basic_patterns["D"] for case in p]
    fq=[case for p in basic_patterns["F"] for case in p]
    for i,h in enumerate(horizontal_patterns):
        for combo,d0,vs in (("6",1.2,1),("7",.9,-1)):
            optional=product(L,S) if combo=="6" else [(([],"L absent"),([],"S absent"))]
            for (ls,lname),(ss,sname) in optional:
                factors={k:d0+vs*dmult if dmult is not None else d0 for k in dq}
                factors.update({k:d0 for k in fq})
                if dmult is None:factors.update({k:float(vs) for k in vertical_cases})
                factors.update({k:hmult for k in h})
                factors.update({k:lf for k in ls});factors.update({k:.15 for k in ss})
                factors={k:round(v,12) for k,v in sorted(factors.items()) if v!=0}
                key=tuple(factors.items());origin={"clause":"2.3.6-"+combo,"horizontal_pattern":i+1,"vertical_direction":"DOWNWARD" if vs>0 else "UPWARD_REVERSAL","variable_choices":[lname,sname]}
                if key not in unique:unique[key]={"factors":factors,"origins":[]}
                unique[key]["origins"].append(origin)
                if len(combos)+len(unique)>512:raise ValueError("More than 512 combinations; review pattern grouping")
    for i,v in enumerate(unique.values(),1):
        cid=f"ASCE22-{('EQ' if ordinary else 'EM')}-{i:03d}";rows.append({"case_id":cid,**v,"stage":"ORDINARY_SEISMIC" if ordinary else "OVERSTRENGTH_OR_CAPACITY_LIMITED"});combos[cid]=v["factors"]
    if set(x for f in combos.values() for x in f)!=set(active_case_ids):raise ValueError("Active action lost in generation")
    warnings=["Horizontal directions, accidental torsion, response-spectrum/static hazard magnitudes, and Chapter 12 applicability are project inputs, not generated.",
              "§12.4.4 horizontal cantilever supplemental upward force must be checked separately for SDC D–F." if sdc in ("D","E","F") else "Other project-specific seismic requirements remain outside this factor preview.",
              "Overstrength and capacity-limited sets are preview/export only: assign them to the components that require them." if not ordinary else "Ordinary set does not qualify elements requiring separate overstrength or capacity-limited effects."]
    inp={k:v for k,v in locals().copy().items() if k in ("active_case_ids","basic_patterns","absent_types","special_absent","confirmed","project_reference","horizontal_basis","horizontal_patterns","horizontal_reference","vertical_basis","vertical_cases","vertical_reference","sdc","rho","omega0","sds","sav","live_reduction","live_lo_psf","garage_or_public_assembly","live_reference","capacity_limited_required")}
    return {"schema":"steel-sections/asce-seismic-lrfd/1","source_id":"ASCE_7_22","source_pdf_sha256":SOURCE_SHA,
            "source_locator":"ASCE 7-22 §2.3.1/§2.3.6/§12.4.2–12.4.3; owner PDF pp.69–70,183–184",
            "method":"CODE_FORMULA_LRFD_SEISMIC_FACTORS","project_reference":project_reference,"status":"REVIEW",
            "engineering_qualified":False,"ordinary_apply_eligible":ordinary,"horizontal_basis":horizontal_basis,
            "horizontal_multiplier":hmult,"vertical_basis":vertical_basis,"vertical_D_multiplier":dmult,"live_factor_6":lf,
            "warnings":warnings,"scope":"Basic plus source-declared seismic factor combinations only; no hazard generation or whole-code approval.",
            "input":inp,"combinations":combos,"rows":rows,"factors_sha256":_stable(combos)}
def assess_applied_seismic(model):
    declaration=model.design_opts.get("us_asce_seismic_receipt")
    if not isinstance(declaration,dict):return None
    if declaration.get("schema")=="steel-sections/asce-orthogonal-lrfd/1":
        from core.us_asce_directional import assess_applied_directional
        return assess_applied_directional(model,declaration)
    try:
        g=generate_seismic_strength(**declaration["input"])
        active={c for l in (*model.interface_loads,*model.member_line_loads) for c in l.actions_by_case}
        if model.metadata.get("include_self_weight",True):active.add("D")
        if not g["ordinary_apply_eligible"] or set(g["input"]["active_case_ids"])!=active or g["combinations"]!=model.load_combinations.get("ULS") or g["factors_sha256"]!=declaration.get("factors_sha256"):raise ValueError("Factor matrix changed or overstrength cannot apply globally")
        return {"status":"EXACT_ORDINARY_SEISMIC_FACTOR_REPLAY","source_pdf_sha256":SOURCE_SHA,"source_locator":g["source_locator"],"factors_sha256":g["factors_sha256"],"rows":g["rows"],"warnings":g["warnings"],"engineering_qualified":False,"scope":g["scope"]}
    except (KeyError,TypeError,ValueError,AttributeError):
        return {"status":"STALE_ASCE_SEISMIC_FACTOR_REFERENCE","engineering_qualified":False,"reason":"Use actual project explicit combinations; prior seismic factor receipt no longer matches."}
