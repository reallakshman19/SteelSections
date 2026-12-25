"""Mass-station mechanics and source-custody tests, no inferred mass."""
import copy,math,json
import pytest
import numpy as np
from core.workbench_modal_3d import solve_modal_3d
from test_workbench_modal_3d import config
from test_workbench_shear_3d import setup,SEC,E
from industrial_source_preflight import ROOT,SOURCES,projection
from core.bs_sections import BS_SECTIONS

def station(i,member,t,mass,source="Independent analytical mass"):
    return {"id":i,"member_id":member,"station_ratio":t,"mass_kg":mass,"source":source}

def eb_options(rows,**kw):
    o=config(formulation="euler_bernoulli",member_station_masses=rows,additional_masses={},spectra={},**kw)
    o["shear_areas"]={};o["use_aisc_gross_web"]=False
    return o

def test_unmeshed_interior_mass_exact_eb_cantilever():
    m=setup(load=(0,0,0,0,0,0));before=copy.deepcopy(m)
    mid=m["members"][0]["id"];a=.37*2
    o=eb_options([station("MASS",mid,.37,1000.)])
    r=solve_modal_3d(m,o)
    expected=sorted([math.sqrt(3*E*SEC.Ixx/a**3),math.sqrt(3*E*SEC.Iyy/a**3),math.sqrt(E*SEC.A/a)])
    assert [v["frequency_hz"] for v in r["modes"]]==pytest.approx(np.array(expected)/(2*math.pi),rel=1e-9)
    mass=r["mass"];assert mass["total_kg"]==1000 and mass["mesh_nodes"]==3 and mass["ledger_residual_kg"]==0
    assert mass["station_mass_records"][0]["target_xyz_m"]==pytest.approx([a,0.,0.])
    assert mass["original_joint_mass_kg"]["B"]==0
    assert all(x["cumulative_fraction"]==pytest.approx(1.) for x in r["participation"].values())
    assert m==before
    o["modal"]["member_station_masses"][0]["mass_kg"]=2000
    r2=solve_modal_3d(m,o)
    assert r2["input_sha256"]==r["input_sha256"] and r2["analysis_input_sha256"]!=r["analysis_input_sha256"]
    assert r2["modes"][0]["frequency_hz"]==pytest.approx(r["modes"][0]["frequency_hz"]/math.sqrt(2))

def test_endpoint_mass_combined_with_nodal_and_reject_bad_records():
    m=setup(load=(0,0,0,0,0,0));mid=m["members"][0]["id"]
    o=eb_options([station("S1",mid,1,250),station("S2",mid,1,100)])
    o["modal"]["additional_masses"]={"B":50};r=solve_modal_3d(m,o)
    assert r["mass"]["original_joint_mass_kg"]["B"]==400 and r["mass"]["mesh_nodes"]==2
    assert r["mass"]["additional_member_station_mass_kg"]==350
    for rows in ([station("S","bogus",.3,10)],[station("S",mid,1.1,10)],[station("S",mid,.3,-1)],[station("S",mid,.5,10,"")],
                 [station("S",mid,.3,10),station("S",mid,.7,30)]):
        with pytest.raises(ValueError):solve_modal_3d(m,eb_options(rows))

def source_station_rows(model):
    g=model["analysis"]["gravity_m_s2"]
    return [station(ld["id"],ld["target_id"],ld["station_ratio"],-ld["actions_by_case"]["D"]["FY"]*1000/g,
                    "Explicit sensitivity: source D vertical force divided by model gravity, not a reviewed actual mass schedule")
            for ld in model["interface_loads"]]

@pytest.mark.parametrize("fn",SOURCES)
def test_source_frame_station_mass_ledger(fn):
    m,_=projection(json.loads((ROOT/"data/examples"/fn).read_bytes()));before=copy.deepcopy(m)
    rows=source_station_rows(m);o=eb_options(rows,include_steel_mass=True,mode_count=60)
    o["combination"]="U1";o["subdivisions"]=2
    r=solve_modal_3d(m,o)
    ports={x["id"]:np.asarray(x["xyz_m"]) for x in m["joint_ports"]}
    steel=sum(BS_SECTIONS[x["section"]].mass_kg_m*np.linalg.norm(ports[x["nj_port"]]-ports[x["ni_port"]]) for x in m["members"])
    seats=sum(row["mass_kg"] for row in rows)
    assert r["mass"]["steel_mass_kg"]==pytest.approx(steel)
    assert r["mass"]["additional_member_station_mass_kg"]==pytest.approx(seats)
    assert r["mass"]["total_kg"]==pytest.approx(steel+seats)
    assert r["mass"]["ledger_residual_kg"]==pytest.approx(0,abs=1e-8)
    assert len(r["mass"]["station_mass_records"])==len(rows)
    assert r["mass_orthogonality_max_error"]<1e-7
    assert m==before

def test_real_source_spectrum_closure_and_insufficient_participation():
    m,_=projection(json.loads((ROOT/"data/examples"/SOURCES[0]).read_bytes()))
    for rows,status in (([],"HOLD_INSUFFICIENT_PARTICIPATION"),(source_station_rows(m),"REVIEW_ONLY")):
        o=eb_options(rows,include_steel_mass=True,mode_count=60)
        o.update(combination="U1",subdivisions=4)
        o["modal"].update(spectra={a:[[0.,v],[100.,v]] for a,v in zip("XYZ",(1.,2.,3.))},modal_combination="CQC",
                          directional_combination="100/30",damping_ratio=.05)
        r=solve_modal_3d(m,o);assert r["spectrum_qualification"]==status
        assert r["eigensolver_driver"]=="generalized symmetric QR (gv)"
        assert all(d["modal_force_balance_max_kn"]<1e-7 and d["modal_moment_balance_max_knm"]<1e-7 for d in r["spectrum_directions"].values())
