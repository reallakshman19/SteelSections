"""Real CPython frame solves for the parametric planner, without changing solver defaults."""
import json, os, subprocess
from pathlib import Path
import numpy as np
from core.workbench_schema import ProjectModel
from core.workbench_solver import solve_workbench_v2

def test_parametric_js_controls():
    r=subprocess.run(["node","--test","tests/test_workbench_parametric_study.mjs","tests/test_support_applicability.mjs","tests/test_workbench_study_panel.mjs","tests/test_support_local_strip.mjs"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
    assert r.returncode==0,r.stdout+r.stderr

def test_parametric_native_54frames():
    rows=json.loads(subprocess.check_output(["node","tests/str_parametric_native_cases.mjs"],cwd=Path(__file__).resolve().parents[1],text=True))
    assert len(rows)==54
    receipt=[]
    for row in rows:
        raw=row["model"]
        result=solve_workbench_v2(ProjectModel.from_dict(raw))
        assert result["equilibrium_by_combo"],row["id"]
        assert all(e["status"]=="PASS" for e in result["equilibrium_by_combo"].values()),(row["id"],result["equilibrium_by_combo"])
        load=raw["interface_loads"][0];a=load["actions_by_case"]["D"]
        force=np.array([a["F"+k] for k in "XYZ"]);moment=np.array([a["M"+k] for k in "XYZ"])+np.cross(load["xyz_m"],force)
        ports={p["id"]:p["xyz_m"] for p in raw["joint_ports"]}
        residuals=[]
        for combo,group in [("U1","ULS"),("S1","SLS")]:
            f=force.copy();m=moment.copy()
            for node,r in result["reactions"].items():
                w=r[group+"_combos"][combo]
                rf=np.array([w["F"+k.lower()+"_kn"] for k in "XYZ"])
                rm=np.array([w["M"+k.lower()+"_knm"] for k in "XYZ"])
                f+=rf;m+=rm+np.cross(ports[node],rf)
            assert np.linalg.norm(f)<1e-7,(row["id"],f)
            assert np.linalg.norm(m)<1e-7,(row["id"],m)
            residuals.append([float(np.linalg.norm(f)),float(np.linalg.norm(m))])
        receipt.append({"id":row["id"],"params":row["params"],"mass_kg":row["mass_kg"],"frame_status":result["frame_analysis_status"],"deflection_mm":result["max_defl_mm"],"independent_signed_residuals":residuals})
    if os.environ.get("STR_PARAMETRIC_RECEIPT"):
        Path(os.environ["STR_PARAMETRIC_RECEIPT"]).write_text(json.dumps(receipt,indent=2))
