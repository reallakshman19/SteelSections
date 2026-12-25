"""Independent OpenSees finite-pin qualification.

Ball joint MPC ties translations only (exact). Aligned single-plane
universal joint MPC ties the retained global rotation (exact for this
planar movement); biaxial nonplanar MPC is small-motion consistency only.
On a separate no-member-load rack, independent corotTruss brace reference
checks whether legacy pinned beams transfer centerline axial forces.
"""
import argparse,json,time,copy
from pathlib import Path
import numpy as np
from test_corotational_pins_3d import biax_beam,ball_spring,pinopt,BALL,BIAX,SEC,E,plain,setup
from corotational_joints_external import oracle,station_discrepancy
from spatial_eb_external import discrepancy
from roadmap_industrial_reference import industrial_cases
from core.workbench_corot_joints_3d import solve_corotational_joints_3d

def cases():
    p=.18*E*SEC.Ixx/4**2
    yield "FINITE-PLANAR-UNIVERSAL",biax_beam(p,0),4,8,"aligned planar universal exact",False
    yield "SPHERICAL-INDEPENDENT-SPRING",ball_spring(),2,4,"spherical exact translations-only MPC; independent single-axis spring",False
    yield "LEGACY-BIAXIAL-POINT-FORCE",biax_beam(.08,.03,True),4,8,"small-motion biaxial legacy beam, not axial-only idealization",False
    yield "TWO-PLANE-PROPPED",biax_beam(.08,.03),4,8,"small-motion ordered biaxial pin; global MPC is not finite noncommuting law",False
    # 10 mrad nominal bending in each plane, with free joint director
    # chart. Independently the force-only tip is exactly a cantilever
    # free end: no rotational restraint/torque exists at that joint.
    L=3.;m=plain(setup((L,0.,0.),load=(0.,.01*2*E*SEC.Ixx/L**2,.01*2*E*SEC.Iyy/L**2,0,0,0)))
    m["members"][0]["releases_j"]=BIAX.copy()
    yield "FINITE-TWO-PLANE-FREE-PIN",m,4,8,"finite noncommuting angles, independently free cantilever tip with no applied couple; compare actual director, not gauge joint",False
    _,brace,_=industrial_cases();m=brace[0];m["project_id"]="LEGACY-PIN-SPATIAL-RACK"
    for member in m["members"]:
        if member["role"]=="brace":member["pinned"]=True
    for l in m["interface_loads"]:
        for d in l["actions_by_case"].values():
            for k in d:d[k]*=.2
    yield m["project_id"],m,2,4,"legacy sphere/universal braces without member loads, independent corotTruss axial centerline comparison",True

def filtered_stations(rows,exclude):
    return {k:v for k,v in rows.items() if k not in exclude}

def centerline_stations(rows):
    return {(k,round(v["station_ratio"],14)):v["translation_m"] for k,vs in rows.items() for v in vs}

def run(out,candidate_only=False):
    out.mkdir(parents=True,exist_ok=True);rows=[]
    for name,m,coarse,fine,scope,axial in cases():
        f=out/name;f.mkdir(exist_ok=True)
        begin=time.perf_counter()
        a=solve_corotational_joints_3d(m,pinopt(coarse));b=solve_corotational_joints_3d(m,pinopt(fine))
        for k,v in [("model",m),("options",pinopt(fine)),("coarse",a),("candidate",b)]:(f/(k+".json")).write_text(json.dumps(v,indent=2))
        ast=a["convergence"]["mesh_member_stations"];bst=b["convergence"]["mesh_member_stations"]
        (da,dt),(ra,rt)=station_discrepancy(ast,bst)
        assert dt<.01 or da<1e-8,(name,"mesh translation",da,dt)
        assert (rt<.02 or ra<1e-8) and ra<.001,(name,"mesh rotation",ra,rt)
        hs=b["convergence"]["hinge_witness"]
        assert hs and all(h["status"]=="PASS" for h in hs)
        assert a["equilibrium"]["status"]==b["equilibrium"]["status"]=="PASS"
        row={"case":name,"scope":scope,"mesh_elements":b["convergence"]["mesh_elements"],"released_rotation_coordinates":len(hs),
             "mesh_translation_abs_relative":(da,dt),"mesh_rotation_abs_relative":(ra,rt),
             "max_released_axis_moment_knm":max(abs(h["released_axis_moment_knm"]) for h in hs),
             "max_kinematic_residual_rad":max(h["kinematic_residual_rad"] for h in hs),"physical_equilibrium":b["equilibrium"],
             "native_seconds":time.perf_counter()-begin}
        if not candidate_only:
            ref_model=copy.deepcopy(m)
            chart_only={"B"} if name=="FINITE-TWO-PLANE-FREE-PIN" else set()
            if chart_only:
                ref_model["members"][0]["releases_j"]=[False]*6
                assert b["node_rotation_status"]["B"]["status"]=="CHART_ONLY"
                assert min(abs(h["coordinate_rad"]) for h in hs)>.005
            (f/"reference-model.json").write_text(json.dumps(ref_model,indent=2))
            ref=oracle(ref_model,fine,pin_scope=True,axial_legacy=axial)
            (f/"opensees.json").write_text(json.dumps(ref,indent=2))
            rst=ref["mesh_member_stations"];exc=set(ref["axial_only_reference_members"])
            ca={k:v["global_end_actions_current"] for k,v in b["member_actions"].items()};rr=ref["member_global_end_actions"]
            ends=lambda v:{(n,i):x[6*i:6*i+6] for n,x in v.items() for i in (0,1)}
            tr=discrepancy(b["node_displacements_m_rad"],ref["nodes"],slice(0,3))
            rot=discrepancy(b["node_displacements_m_rad"],{k:v for k,v in ref["nodes"].items() if k not in chart_only},slice(3,6))
            st=discrepancy(centerline_stations(bst),centerline_stations(rst),slice(0,3))
            _,strot=station_discrepancy(filtered_stations(bst,exc),filtered_stations(rst,exc))
            force=discrepancy(b["support_reactions_kn_knm"],ref["reactions"],slice(0,3))
            moment=discrepancy(b["support_reactions_kn_knm"],ref["reactions"],slice(3,6))
            ef=discrepancy(ends(ca),ends(rr),slice(0,3));em=discrepancy(ends(ca),ends(rr),slice(3,6))
            brace_moment=max((abs(x) for n in exc for x in [*ca[n][3:6],*ca[n][9:12]]),default=0.)
            row.update(opensees_version=ref["version"],translation_max_abs_relative=tr,rotation_max_abs_relative=rot,
                station_translation_max_abs_relative=st,physical_beam_station_rotation_max_abs_relative=strot,
                support_force_max_abs_relative=force,support_couple_max_abs_relative=moment,member_end_force_max_abs_relative=ef,
                member_end_couple_max_abs_relative=em,axial_reference_members=sorted(exc),candidate_brace_max_end_moment_knm=brace_moment,
                external_physical_residual=ref["external_independent_deformed_statics"],excluded_unphysical_joint_rotation=sorted(chart_only))
            (f/"receipt.json").write_text(json.dumps(row,indent=2))
            # Same frozen comparative limits as PR78. Near-zero groups
            # use absolute floors, never inflated percentage tolerances.
            assert tr[1]<.01 or tr[0]<1e-8,(name,"translation",tr)
            assert (rot[1]<.02 or rot[0]<1e-8) and rot[0]<.001,(name,"joint rotation",rot)
            assert st[1]<.01 or st[0]<1e-8,(name,"station",st)
            assert (strot[1]<.02 or strot[0]<1e-8) and strot[0]<.001,(name,"physical beam station rotation",strot)
            assert (force[1]<.005 or force[0]<1e-7) and (moment[1]<.005 or moment[0]<1e-7),(name,"support",force,moment)
            assert (ef[1]<.01 or ef[0]<1e-7) and (em[1]<.01 or em[0]<1e-7),(name,"member-end",ef,em)
            assert brace_moment<1e-7,(name,"unloaded axial reference brace moment",brace_moment)
        (f/"receipt.json").write_text(json.dumps(row,indent=2));rows.append(row);print(json.dumps(row),flush=True)
    (out/"receipt.json").write_text(json.dumps({"candidate_only":candidate_only,"cases":rows,"engineering_qualification":False,"licensed_staad_run":False},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--candidate-only",action="store_true");a=p.parse_args();run(a.out,a.candidate_only)
