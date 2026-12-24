"""Published Bentley B2/B3 benchmark scopes; no ASCE code qualification.
B2 exact source building geometry with independent reviewed pressure integration;
current Workbench open-rack pressure generator is NOT equivalent to MWFRS.
B3 load-distribution arithmetic only (actual concrete + rigid diaphragms
not supported by the current Workbench). No substitute steel frame.
"""
from __future__ import annotations
import argparse,json,math,hashlib
from pathlib import Path
from core.aisc_benchmark_sections import read_benchmark_csv
from core.analysis_settings import AnalysisSettings
from core.workbench_schema import ProjectModel,JointPort,PhysicalMember,SupportAssembly,InterfaceLoad,GridSpec
from bentley_b1_reference import FT,KIP,E,_dump
B2_URL="https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2026.0.0/Help/en/topics/Verification/06%20Loading/v-stpst_ASCE_7-22_wind_load_generation_on_building.html"
B3_URL="https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v2024/en/topics/Verification/06%20Loading/v-stpst_IBC2018_STATIC-SEISMIC-T12.html"
# Original Bentley IDs, units ft/kip. Exact W14X873, source explicitly AISC v16.
POINTS=[(0,0,0),(0,10,0),(10,10,0),(10,0,0),(0,0,10),(0,10,10),(10,10,10),(10,0,10),(0,0,20),(0,10,20),(10,10,20),(10,0,20),(0,20,0),(10,20,0),(0,20,10),(10,20,10),(0,20,20),(10,20,20)]
MEMBERS=[(1,2),(2,3),(3,4),(2,6),(3,7),(5,6),(6,7),(7,8),(6,10),(7,11),(9,10),(10,11),(11,12),(2,13),(3,14),(6,15),(7,16),(10,17),(11,18),(13,14),(13,15),(14,16),(15,16),(15,17),(16,18),(17,18)]
OUTPUT={1:.323,2:.646,5:.646,6:1.292,9:.323,10:.646,13:.334,15:.667,17:.334}
PRINTED={1:.32,2:.65,5:.65,6:1.29,9:.32,10:.65,13:.33,15:.67,17:.33}
def qz(z):
    # Source supplied B exposure exponent, limiting height and topographic
    # and elevation factors. This is the stated example, not generalized ASCE.
    kz=2.41*(max(15,z)/3280)**(2/7.5)
    return .00256*kz*math.exp(-.0000362*300)*108**2
def p(z):return .85*(qz(z)*.880*.8+qz(20)*.18)
def p_integral(a,b):
    # Closed-form integral of windward pressure and uniform roof-referenced
    # internal pressure, rather than midpoint rounding from reference table.
    if a<15: return (min(b,15)-a)*p(15)+(p_integral(15,b) if b>15 else 0)
    exponent=2/7.5
    qconst=.00256*2.41*math.exp(-.0000362*300)*108**2/3280**exponent
    return .85*(.880*.8*qconst*(b**(exponent+1)-a**(exponent+1))/(exponent+1)+qz(20)*.18*(b-a))
def b2(csv,out):
    out.mkdir(parents=True,exist_ok=True)
    loads={i:(5 if POINTS[i-1][2] in (0,20) else 10)*p_integral(max(0,POINTS[i-1][1]-5),min(20,POINTS[i-1][1]+5))/1000 for i in OUTPUT}
    assert max(abs(loads[i]-OUTPUT[i])/OUTPUT[i] for i in OUTPUT)<.005
    assert all(abs(loads[i]-PRINTED[i])<=.005 for i in OUTPUT)
    base=sum(loads.values())*KIP;ot=sum(loads[i]*POINTS[i-1][1]*FT*KIP for i in loads)
    reference={"source":B2_URL,"inputs":{"speed_mph":108,"elevation_ft":300,"height_ft":20,"width_ft":20,"depth_ft":10,"Kzt":1,"G":.880,"Cp":.8,"GCpi":-.18,"Kd":.85,"exposure":"B"},
      "warning":"Reference describes enclosed building but later says partially enclosed; exact source coefficient and deck used. Full ASCE profile not qualified.",
      "pressure_psf":{str(z):p(z) for z in (0,15,15.5,16.5,17.5,18.5,19.5,20)},"qz_psf":{str(z):qz(z) for z in (15,20)},
      "published_reference_kip":OUTPUT,"printed_staad_kip":PRINTED,"independent_integrated_kip":loads,
      "base_shear_kN":base,"overturning_kNm":ot,"criteria":{"source_relative":.005,"staad_print_abs_kip":.005,"transfer_relative":1e-7}}
    sha=_dump(out/"b2-frozen-reference.json",reference)
    sec=next(s for s in read_benchmark_csv(csv.read_bytes()) if s["nominal_designation"]=="W14X873")
    ports=tuple(JointPort(str(i+1),tuple(n*FT for n in pos)) for i,pos in enumerate(POINTS))
    ms=tuple(PhysicalMember(str(i+1),str(a),str(b),*ports[a-1].xyz_m,*ports[b-1].xyz_m,sec["name"],"column" if POINTS[a-1][1]!=POINTS[b-1][1] else "beam",physical_span_id=str(i+1)) for i,(a,b) in enumerate(MEMBERS))
    sups=tuple(SupportAssembly("BASE"+str(i),str(i),ports[i-1].xyz_m) for i in (1,4,5,8,9,12))
    lds=tuple(InterfaceLoad("W"+str(i),"Independent integrated windward building pressure","port",str(i),ports[i-1].xyz_m,action_reference="target",actions_by_case={"W":{"FX":f*KIP}}) for i,f in loads.items())
    model=ProjectModel(project_id="BENTLEY-B2",analysis=AnalysisSettings(elastic_modulus_mpa=E/1000,poisson_ratio=.3),grid=GridSpec(x_stations_m=(0,10*FT),y_elevations_m=(0,10*FT,20*FT),z_stations_m=(0,10*FT,20*FT)),
       joint_ports=ports,members=ms,supports=sups,interface_loads=lds,custom_sections=(sec,),
       load_combinations={"ULS":{"B2":{"W":1.}},"SLS":{"B2_service":{"W":1.}}},
       metadata={"include_self_weight":False,"analysis_method":"linear","benchmark_reference_sha256":sha,"benchmark_scope":"Exact B2 geometry and independently integrated reviewed facade loads; not Workbench open-rack wind generator or full ASCE code."}).to_dict()
    _dump(out/"b2-model.json",model)
    from core.solve_api import solve_json
    from core.staad_export import export_staad
    res=json.loads(solve_json(json.dumps(model)));_dump(out/"b2-result.json",res);r=res["result"]
    reactions={i:r["reactions"][str(i)]["ULS_combos"]["B2"] for i in (1,4,5,8,9,12)}
    actual=-sum(x["Fx_kn"] for x in reactions.values())
    actual_ot=sum(x["Mz_knm"]-POINTS[i-1][1]*FT*x["Fx_kn"]+POINTS[i-1][0]*FT*x["Fy_kn"] for i,x in reactions.items())
    # applied wind +X at +Y -> negative Mz; reaction resultant positive Mz
    assert math.isclose(actual,base,rel_tol=1e-7) and math.isclose(actual_ot,ot,rel_tol=1e-7),(actual,base,actual_ot,ot)
    assert r["equilibrium_by_combo"]["B2"]["status"]=="PASS" and r["steel_design"]["status"]=="NOT_EVALUATED"
    ex=export_staad(model,{"precision":"engineering"});(out/"b2.std").write_text(ex["std_text"]);_dump(out/"b2-mapping.json",ex["mapping"])
    receipt={"status":"REVIEWED_LOAD_TRANSFER_PASS_CODE_GENERATOR_NOT_QUALIFIED","reference_sha256":sha,"input_sha256":res["input_sha256"],"nodes":18,"members":26,"source_nodal_forces":9,
       "max_reference_rel":max(abs(loads[i]-OUTPUT[i])/OUTPUT[i] for i in OUTPUT),"base_shear_kN":actual,"overturning_kNm":actual_ot,"equilibrium":r["equilibrium_by_combo"]["B2"],"steel_design":r["steel_design"]["status"]}
    _dump(out/"b2-summary.json",receipt);print(receipt,flush=True)
def b3(out):
    out.mkdir(parents=True,exist_ok=True)
    ss,s1,fa,fv,R,I,T=2.02,.795,1,1.7,3,1,1.2
    sds=2/3*fa*ss;sd1=2/3*fv*s1
    lower=max(.044*sds*I,.01,.5*s1/(R/I));upper=sd1/(T*(R/I))
    cs=max(lower,min(sds/(R/I),upper))
    # The published reference includes an explicit extra 1.5 multiplier
    # without establishing its normative authority. Reproduce as specified.
    V=1.5*cs*1035
    k=1+(T-.5)/2
    hs=[3,6,9];weights=[345]*3;denom=sum(w*h**k for w,h in zip(weights,hs))
    F=[V*w*h**k/denom for w,h in zip(weights,hs)]
    es=[.396,.44,.467];M=[f*e for f,e in zip(F,es)]
    ref_F=[48.839,124.497,215.220];ref_M=[19.312,54.739,100.544]
    assert abs(V-388.56)/388.56<.005
    assert max(abs(f-v)/v for f,v in zip(F,ref_F))<.005
    assert max(abs(f-v)/v for f,v in zip(M,ref_M))<.005
    doc={"source":B3_URL,"scope":"INDEPENDENT_LOAD_ARITHMETIC_ONLY; actual concrete and rigid diaphragms unsupported by SteelSections",
      "source_input":{"Ss":ss,"S1":s1,"Fa":fa,"Fv":fv,"R":R,"I":I,"T":T,"total_W_kN":1035,"floor_weights_kN":weights,"heights_m":hs,"torsion_eccentricities_m":es},
      "source_anomalies":["1.7 × 0.795 = 1.3515, not 1.382","Source 1.5 factor preserved explicitly; normative basis not established","Written 48.84 × 0.396 = 12.893 is incorrect; table 19.340 and actual STAAD 19.312 used"],
      "independent":{"SDS":sds,"SD1":sd1,"Cs_before_explicit_multiplier":cs,"source_explicit_multiplier":1.5,"V_kN":V,"k":k,"F_kN":F,"M_kNm":M,"overturning_kNm":sum(f*h for f,h in zip(F,hs))},
      "published":{"V_kN":388.56,"F_kN":ref_F,"M_kNm":ref_M},"criteria_relative":.005,
      "full_model_status":"HOLD_UNSUPPORTED_CONCRETE_RIGID_DIAPHRAGM; no steel surrogate and no claim of app code generation"}
    _dump(out/"b3-source-arithmetic.json",doc);print(doc["independent"],flush=True)
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--csv",type=Path,required=True);parser.add_argument("--out",type=Path,required=True);a=parser.parse_args()
    b2(a.csv,a.out/"B2");b3(a.out/"B3")
