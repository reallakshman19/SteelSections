import json

import pytest

from core.analysis_settings import AnalysisSettings
from core.frame_solver import SupportInput, build_and_solve
from core.template_converter import support_input_to_workbench_v2, solve_workbench_v2
from core.workbench_schema import ProjectModel


@pytest.mark.parametrize("typology", ["Goalpost", "Inverted Goalpost"])
@pytest.mark.parametrize("left,right", [
    ("major_pin", "biaxial_pin"), ("biaxial_pin", "rigid"), ("rigid", "major_pin"),
])
def test_portal_conversion_preserves_real_beam_end_releases(typology, left, right):
    inp = SupportInput(typology, 2.5, 3.0, "UC 152x152x30", "UB 203x133x25",
                       7.0, 0.5, 0.4, load_offset_ratio=0.375,
                       analysis=AnalysisSettings(portal_joint_json=json.dumps({"left": left, "right": right})))
    m = ProjectModel.from_dict(support_input_to_workbench_v2(inp).to_dict())
    ports = {p.id: p for p in m.joint_ports}
    port_ids = ("N_T1", "N_T2") if typology == "Goalpost" else ("N_B1", "N_B2")
    expected = {
        "major_pin": (False, False, False, False, False, True),
        "biaxial_pin": (False, False, False, False, True, True),
        "rigid": (False,) * 6,
    }
    for port_id, mode in zip(port_ids, (left, right)):
        p = ports[port_id]
        assert p.connection_kind == (mode if mode != "rigid" else "welded_moment")
        assert p.provenance.get("template_connection_kind") == (None if mode == "rigid" else "bolted_pinned_cleat")
        beam_ends = [b.releases_i if b.ni_port == port_id else b.releases_j
                     for b in m.members if b.role == "beam" and port_id in (b.ni_port,b.nj_port)]
        assert beam_ends == [expected[mode]]
        assert not any(p.releases_6dof)
    actual = solve_workbench_v2(m)
    legacy = build_and_solve(inp)
    assert actual["max_defl_mm"] == pytest.approx(legacy["max_defl_mm"], abs=1e-7)
    assert all(e["status"] == "PASS" for e in actual["equilibrium_by_combo"].values())
