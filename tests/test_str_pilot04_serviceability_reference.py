import unittest

from core.workbench_schema import ProjectModel
from core.workbench_serviceability import deflection_reference_m


def specimen(xs=(0.0, 2.0, 4.0), *, cut=True):
    ports = [
        {"id": f"P{i}", "xyz_m": [x, 0., 0.], "connection_kind": "rigid",
         "provenance": {"source": "canvas_split", "parent_member_id": "M0"} if cut and 0 < i < len(xs)-1 else {}}
        for i, x in enumerate(xs)
    ]
    members = [
        dict(id=f"M{i}", ni_port=f"P{i}", nj_port=f"P{i+1}",
             xi_m=xs[i], yi_m=0., zi_m=0., xj_m=xs[i+1], yj_m=0., zj_m=0.,
             section="UB 203x102x23", role="beam", physical_span_id="S",
             provenance={"physical_span_m": 999.})
        for i in range(len(xs)-1)
    ]
    return {"schema":"steel-sections/workbench-v2","units":"kN-m-deg","axes":{"X":"transverse","Y":"vertical","Z":"longitudinal"},"code_basis":"BS5950_BS8110_LEGACY","grade":"S275","load_combinations":None,"joint_ports":ports,"members":members}


def ref(raw):
    return deflection_reference_m(ProjectModel.from_dict(raw))


def test_same_physical_span_before_after_and_repeated_canvas_cuts():
    assert ref(specimen((0., 4.))) == 4.
    assert ref(specimen()) == 4.
    data = specimen((0., 1., 2., 3., 4.))
    # A prior split's original ID need not touch its cut after a repeated split.
    data["joint_ports"][3]["provenance"]["parent_member_id"] = "M2"
    assert ref(data) == 4.


def test_true_geometric_edit_longer_member_and_explicit_limit_are_separate():
    assert ref(specimen((0., 2.5, 5.))) == 5.
    data = specimen()
    data["joint_ports"].extend([{"id":"Q0","xyz_m":[0,3,0]}, {"id":"Q1","xyz_m":[6,3,0]}])
    data["members"].append(dict(data["members"][0], id="LONG", ni_port="Q0", nj_port="Q1", yi_m=3., yj_m=3., xj_m=6., physical_span_id="OTHER"))
    assert ref(data) == 6.
    data["metadata"] = {"defl_ref_m": 3.25}
    assert ref(data) == 3.25


def check_does_not_combine_other_or_corrupt_joints(fault):
    raw = specimen()
    cut = raw["joint_ports"][1]
    a, b = raw["members"]
    if fault == "plain":
        cut["provenance"] = {"source": "centreline_attachment", "parent_member_id":"M0"}
    elif fault == "kink":
        raw["joint_ports"][-1]["xyz_m"][1] = b["yj_m"] = 1.
    elif fault == "disconnected":
        raw["joint_ports"].append(dict(cut, id="OTHER_CUT"))
        b["ni_port"] = "OTHER_CUT"
    elif fault == "wrong_parent":
        cut["provenance"]["parent_member_id"] = "M2"
        raw["joint_ports"].extend([{"id":"Q0","xyz_m":[0,3,0]}, {"id":"Q1","xyz_m":[1,3,0]}])
        raw["members"].append(dict(a,id="M2",ni_port="Q0",nj_port="Q1",yi_m=3,yj_m=3,xj_m=1))
    elif fault == "missing_parent":
        cut["provenance"]["parent_member_id"] = ["bad"]
    elif fault == "release":
        b["releases_i"] = [False, False, False, False, True, False]
    else:
        b["physical_span_id"] = "OTHER"
    model = ProjectModel.from_dict(raw)
    assert deflection_reference_m(model) == max(m.length_m for m in model.members)


def test_does_not_combine_other_or_corrupt_joints():
    for fault in ("plain", "kink", "disconnected", "wrong_parent", "missing_parent", "release", "different_span"):
        check_does_not_combine_other_or_corrupt_joints(fault)


if __name__ == "__main__":
    unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(
        unittest.FunctionTestCase(fn) for name, fn in list(globals().items()) if name.startswith("test_")
    ))
