import json,subprocess,math
from pathlib import Path
from core.solve_api import solve_json

def test_created_pad_and_linked_sleeper_actual_native_coverage_and_reactions():
    script="""
    import fs from 'node:fs';import {stageIsolatedPads,stageLinkedGroundSleeper} from './web/workbench-site-detail.mjs';
    const m=JSON.parse(fs.readFileSync('tests/fixtures/shear-frame-cantilever.json')).model; const s=m.supports[0].id;
    const p=stageIsolatedPads(m,{supportIds:[s],input:{B_m:1.5,L_m:1.5,h_m:.4,pedestal_m:.4,pedestal_h_m:.4,overburden_m:0,soil_gamma_kn_m3:18,fcu_mpa:35,fy_mpa:460,cover_mm:50,q_allow_kpa:150,reference:'Native source witness'}}).model;
    const sl=stageLinkedGroundSleeper(m,{supportId:s,input:{length_m:2,width_m:.4,depth_m:.35,below_support_m:.175,axis:'X',fcu_mpa:35,fy_mpa:460,cover_mm:40,reference:'Native source witness'}}).model;
    console.log(JSON.stringify([m,p,sl]));"""
    models=json.loads(subprocess.check_output(["node","--input-type=module","-e",script],text=True,cwd=Path(__file__).resolve().parents[1]))
    results=[json.loads(solve_json(json.dumps(m)))["result"] for m in models]
    for r in results:
        assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
        assert r["reactions"]==results[0]["reactions"]
    pad=results[1]["component_design"]["foundations"][models[1]["foundations"][-1]["id"]]
    assert pad["status"]!="PASS"
    sleeper=results[2]["component_design"]["sleepers"][models[2]["sleepers"][-1]["id"]]
    assert sleeper["status"]=="NOT_EVALUATED" and "coupl" in str(sleeper).lower()


def test_two_pad_conflict_recomputed_after_serialization_without_withholding_other_reactions():
    # Three independent stable cantilevers, exact public fixture geometry and
    # loads, shifted only in global Z. Third pad is a genuine clear control.
    script="""
    import fs from 'node:fs';import {stageIsolatedPads,foundationFootprintConflicts} from './web/workbench-site-detail.mjs';
    const seed=JSON.parse(fs.readFileSync('tests/fixtures/shear-frame-cantilever.json')).model;
    const pad={B_m:1.5,L_m:1.5,h_m:.4,pedestal_m:.4,pedestal_h_m:.4,overburden_m:0,soil_gamma_kn_m3:18,fcu_mpa:35,fy_mpa:460,cover_mm:50,q_allow_kpa:150,mu_soil:.4,reference:'Independent paired pad geometry'};
    function stage(spacing){const m=structuredClone(seed);
      for(const [suffix,z] of [['2',spacing],['3',5]]){
        const shifted=p=>[p[0],p[1],p[2]+z];
        m.joint_ports.push(...seed.joint_ports.map(p=>({...structuredClone(p),id:p.id+suffix,xyz_m:shifted(p.xyz_m)})));
        m.members.push(...seed.members.map(p=>({...structuredClone(p),id:p.id+suffix,ni_port:p.ni_port+suffix,nj_port:p.nj_port+suffix,zi_m:p.zi_m+z,zj_m:p.zj_m+z})));
        m.supports.push(...seed.supports.map(p=>({...structuredClone(p),id:p.id+suffix,port_id:p.port_id+suffix,xyz_m:shifted(p.xyz_m)})));
        m.interface_loads.push(...seed.interface_loads.map(p=>({...structuredClone(p),id:p.id+suffix,target_id:p.target_id+suffix,xyz_m:shifted(p.xyz_m)})));
      }
      const result=stageIsolatedPads(m,{supportIds:m.supports.map(s=>s.id),input:pad});
      for(const f of result.model.foundations){f.uls_dead_factor=1.35;f.uls_water_factor=1;}
      const reopened=JSON.parse(JSON.stringify(result.model));return {baseline:m,model:reopened,warnings:result.warnings,conflicts:[...foundationFootprintConflicts(reopened)]};
    }
    console.log(JSON.stringify([stage(1),stage(1.5),stage(1.6)]));"""
    evidence=json.loads(subprocess.check_output(["node","--input-type=module","-e",script],text=True,cwd=Path(__file__).resolve().parents[1]))
    clear_ref=None
    for i,e in enumerate(evidence):
        baseline,solved=[json.loads(solve_json(json.dumps(m)))["result"] for m in (e["baseline"],e["model"])]
        assert solved["reactions"]==baseline["reactions"]
        assert all(x["status"]=="PASS" for x in solved["equilibrium_by_combo"].values())
        f=solved["component_design"]["foundations"]
        ids=[x["id"] for x in e["model"]["foundations"]]
        clear=f[ids[2]]
        assert clear["cases"] and "foundation_footprint_conflicts" not in clear
        if clear_ref is None:clear_ref=clear
        else:assert clear==clear_ref
        if i==0:
            assert len(e["conflicts"])==2 and any("Overlapping pad footprint" in w for w in e["warnings"])
            for self_id,other_id in ((ids[0],ids[1]),(ids[1],ids[0])):
                item=f[self_id];assert item["status"]=="NOT_EVALUATED" and item["geometry_status"]=="CONFLICT" and item["gov_ur"] is None and item["cases"]=={}
                q=item["foundation_footprint_conflicts"][0]
                assert q["other_foundation_id"]==other_id and q["kind"]=="PAD_VOLUME_OVERLAP"
                assert math.isclose(q["plan_overlap_m2"],.75) and math.isclose(q["vertical_overlap_m"],.4)
        else:
            assert not e["conflicts"] and not any("Overlapping pad footprint" in w for w in e["warnings"])
            assert all(f[x]["cases"] and "foundation_footprint_conflicts" not in f[x] for x in ids)


def test_pad_conflict_geometry_containment_and_elevation_boundaries():
    from types import SimpleNamespace as S
    from core.workbench_foundation import foundation_footprint_conflicts
    def pad(id,x,z,B,L,Y):
        support=S(id=id,orientation='floor_post',xyz_m=(x,Y,z))
        return S(id=id,center_xz_m=(x,z),B_m=B,L_m=L,h_m=.4,pedestal_h_m=.4,support_ids=(id,)),support
    a,sa=pad('a',0,0,3,3,0);b,sb=pad('b',0,0,1,1,0)
    assert foundation_footprint_conflicts([a,b],{'a':sa,'b':sb})['a'][0]['plan_overlap_m2']==1
    sb.xyz_m=(0,.4,0)  # touching in vertical direction, not positive body intersection
    assert foundation_footprint_conflicts([a,b],{'a':sa,'b':sb})=={}
    sb.xyz_m=(0,.5,0)
    assert foundation_footprint_conflicts([a,b],{'a':sa,'b':sb})=={}
    sb.orientation='wall'
    assert foundation_footprint_conflicts([a,b],{'a':sa,'b':sb})['b'][0]['kind']=='PLAN_OVERLAP_DATUM_UNVERIFIED'
