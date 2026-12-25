"""Versioned project-specific analysis assumptions. Legacy factors remain visible/configurable."""
from dataclasses import asdict, dataclass
import json
import math

@dataclass(frozen=True)
class AnalysisSettings:
    elastic_modulus_mpa: float = 205000.0
    poisson_ratio: float = 0.30
    gravity_m_s2: float = 9.81
    seismic_z_ratio: float = 0.30
    hydrotest_basis: str = "total"
    cantilever_deflection_ratio: float = 150.0
    portal_deflection_ratio: float = 200.0
    # Empty preserves the legacy named combinations. JSON keys ULS/SLS; signed factors permitted.
    combinations_json: str = ""
    # Empty means unverified screening lengths. Optional role-level values in section axes.
    restraint_lengths_json: str = ""
    ltb_profiles_json: str = ""
    section_rotation_json: str = ""
    portal_joint_json: str = ""

    def validate(self):
        vals=(self.elastic_modulus_mpa,self.poisson_ratio,self.gravity_m_s2,self.seismic_z_ratio,
              self.cantilever_deflection_ratio,self.portal_deflection_ratio)
        if not all(math.isfinite(v) for v in vals) or self.elastic_modulus_mpa <= 0 or not -1 < self.poisson_ratio < .5 or self.gravity_m_s2 <= 0 or min(vals[-2:]) <= 0:
            raise ValueError("Invalid analysis settings")
        if self.hydrotest_basis not in {"total","incremental"}:
            raise ValueError("Hydrotest basis must be total or incremental")
    def to_dict(self):
        return asdict(self)

def load_combinations(cfg, hydro, seismic):
    uls={"ULS1: 1.4D + 1.2T":{"D":1.4,"T":1.2},
         "ULS2: 1.2D + 1.2T + 1.2W":{"D":1.2,"T":1.2,"W":1.2},
         "ULS3: 1.0D + 1.4W":{"D":1.0,"W":1.4}}
    sls={"SLS1: 1.0D + 1.0T + 1.0W":{"D":1.0,"T":1.0,"W":1.0}}
    if hydro:
        uls["ULS4: 1.2H + 1.0W (Hydro)"]={"H":1.2,"W":1.0}
        sls["SLS2: 1.0H (Hydro)"]={"H":1.0}
    if seismic:
        uls["ULS5: 1.2D + 1.0T + 1.0E (Seismic)"]={"D":1.2,"T":1.0,"E":1.0}
        sls["SLS3: 1.0D + 0.7E"]={"D":1.0,"E":.7}
    if not cfg.combinations_json.strip():
        return uls,sls
    obj=json.loads(cfg.combinations_json)
    if not isinstance(obj,dict) or set(obj)!={"ULS","SLS"}:
        raise ValueError("Combination JSON requires ULS and SLS objects")
    active={"D","T","W"} | ({"H"} if hydro else set()) | ({"E"} if seismic else set())
    for group in obj.values():
        if not isinstance(group,dict) or not group:
            raise ValueError("Each combination class requires at least one named combination")
        for name, factors in group.items():
            if not name or not isinstance(factors,dict) or not factors or not set(factors)<=active or not all(isinstance(x,(int,float)) and math.isfinite(x) for x in factors.values()):
                raise ValueError(f"Invalid or inactive load combination: {name}")
    if set(obj["ULS"]) & set(obj["SLS"]):
        raise ValueError("ULS/SLS combination names must be distinct")
    return obj["ULS"],obj["SLS"]

def physical_span_metadata(inp,nodes,members):
    """Node splitting is not physical restraint; preserve full span assignment on every segment."""
    inp.analysis.validate()
    overrides=json.loads(inp.analysis.restraint_lengths_json or "{}")
    if not isinstance(overrides,dict) or not set(overrides)<= {"beam","post","hanger","brace"}:
        raise ValueError("Restraint override keys must be beam, post, hanger or brace")
    for role, vals in overrides.items():
        if not isinstance(vals,list) or len(vals)!=3 or not all(isinstance(x,(int,float)) and math.isfinite(x) and x>0 for x in vals):
            raise ValueError(f"Restraint lengths for {role} must be [major,minor,LTB] positive metres")
    for name,meta in members.items():
        role=meta["role"]; a,b=nodes[meta["ni"]],nodes[meta["nj"]]
        if role=="brace":
            span=name; length=math.dist(a,b)
        elif role in {"post","hanger"}:
            span=name.rsplit("_",1)[0]; length=inp.height_m
        elif inp.support_type=="T-Post":
            span="Arm_L" if (a[0]+b[0])/2<0 else "Arm_R";length=inp.width_m/2
        else:
            span="Arm" if meta["is_cantilever"] else "Beam";length=inp.width_m
        meta.update(physical_span_id=span,physical_span_m=length,
                    restraint_basis="unverified_screening_no_brace_credit",
                    restraint_verified=False, moment_gradient_qualified=False)
        if role in overrides:
            meta["Le_x_m"],meta["Le_y_m"],meta["L_ltb_m"]=overrides[role]
            meta["restraint_basis"]="project_input_section_axes_unverified"



def action_case_coverage(model, uls, sls):
    """Transport coverage, not proof of code-required combination completeness."""
    active={case for ld in model.interface_loads for case,values in ld.actions_by_case.items()
            if any(v!=0.0 for v in values.values())}
    active.update(c for l in model.member_line_loads for c,v in l.actions_by_case.items() if any(v["start_kn_m"]) or any(v["end_kn_m"]))
    if model.metadata.get("include_self_weight",True) and model.members:
        active.add("D")
    by_group={}
    for group,combinations in (("ULS",uls),("SLS",sls)):
        by_group[group]={case:sorted(name for name,f in combinations.items() if f.get(case,0.)!=0.) for case in sorted(active)}
    omitted=sorted(case for case in active if not any(by_group[g][case] for g in by_group))
    absent={group:sorted(case for case,names in mapping.items() if not names) for group,mapping in by_group.items()}
    explicit=bool(model.load_combinations) or bool(model.analysis.combinations_json.strip())
    status="NOT_EVALUATED" if omitted else "REVIEW" if any(absent.values()) or not explicit else "PASS"
    gravity=model.metadata.get("reviewed_gravity_pair")
    # Only a matching pair is source-labelled. The entire project basis remains review-only.
    gravity_record=None
    if isinstance(gravity,dict):
        rows=gravity.get("rows",[]);groups={"ULS":uls,"SLS":sls}
        try:
            actual={}
            for row in rows: actual.setdefault((row["group"],row["name"]),{})[row["caseName"]]=row["factor"]
            pinned={"BS5950_BS8110_LEGACY":("BS5950_GRAVITY_DL",1.4,1.6,"https://steelconstruction.info/upload/Wiki-Files/f/fc/SCI_P287.pdf#page=13"),
                    "EUROCODE_EN1993_EN1992":("EN1990_EQ610_GRAVITY_DL",1.35,1.5,"https://eurocodes.jrc.ec.europa.eu/sites/default/files/2021-12/handbook3.pdf#page=112")}
            profile=pinned.get(model.code_basis)
            expected={("ULS",profile[0]+"_ULS"):{"D":profile[1],"L":profile[2]},("SLS",profile[0]+"_SLS"):{"D":1,"L":1}} if profile else {}
            match=bool(profile and gravity.get("schema")=="steel-sections/reviewed-gravity-pair/v1" and gravity.get("code_basis")==model.code_basis and gravity.get("source_url")==profile[3] and len(rows)==4 and actual==expected and all(groups[g].get(n)==f for (g,n),f in expected.items()) and {"D","L"}<=active)
            gravity_record={"status":"MATCHED_DECLARED_GRAVITY_PAIR" if match else "STALE_OR_UNVERIFIED_GRAVITY_PAIR","receipt":gravity}
        except (TypeError,KeyError,AttributeError):gravity_record={"status":"STALE_OR_UNVERIFIED_GRAVITY_PAIR"}
    return {"status":status,"actual_nonzero_cases":sorted(active),"combination_membership":by_group,
            "design_basis_status":"HOLD_INCOMPLETE_ACTION_COVERAGE" if omitted else "HOLD_LEGACY_FACTORS_NOT_CODE_QUALIFIED" if not explicit else "REVIEW_EXPLICIT_PROJECT_FACTORS",
            **({"gravity_pair":gravity_record} if gravity_record else {}),
            "omitted_from_all":omitted,"absent_by_group":absent,
            "policy":"EXPLICIT_PROJECT_REGISTER" if explicit else "LEGACY_GENERATED_POLICY",
            "code_basis":model.code_basis,
            "basis":"Nonzero actual case transport only. Does not establish normative combination completeness, leading/accompanying actions, simultaneity or jurisdiction."}
