"""Independent thermal expansion, curvature and restrained-force checks."""

import pytest

from core.staad_import import parse_staad
from core.staad_import_actions import map_actions
from core.staad_import_solver import solve_source


SOURCE = """STAAD SPACE
UNIT METER KN
JOINT COORDINATES
1 0 0 0; 2 4 0 0
MEMBER INCIDENCES
1 1 2
MEMBER PROPERTY
1 PRIS AX 0.005 IX 0.00001 IY 0.00002 IZ 0.00008 AY 0.003 AZ 0.003 YD 0.2 ZD 0.1
CONSTANTS
E 200000000 ALL
POISSON 0.3 ALL
ALPHA 0.000012 ALL
SUPPORTS
1 FIXED
LOAD 1 TEMPERATURE
TEMPERATURE LOAD
1 TEMP 50 20 -10
LOAD COMB 100 FACTORED TEMPERATURE
1 1.5
PERFORM ANALYSIS
FINISH
"""


@pytest.mark.parametrize("restrained", [False, True])
def test_member_thermal_strain_uses_exact_signed_stresses_and_combination_factors(restrained):
    text = SOURCE.replace("1 FIXED", "1 FIXED; 2 FIXED") if restrained else SOURCE
    source = parse_staad(text)
    assert not source["issues"], source["issues"]
    results = solve_source(source)["results"]
    axial_strain = 12e-6 * 50
    curvature_y = 12e-6 * -10 / 0.1
    curvature_z = -12e-6 * 20 / 0.2
    for case, factor in (("1", 1), ("100", 1.5)):
        result = results[case]
        root, tip = result["nodes"]["1"], result["nodes"]["2"]
        assert result["equilibrium"]["status"] == "PASS"
        assert result["applied_kn_knm"] == pytest.approx([0] * 6)
        if restrained:
            expected = [200e6 * 0.005 * axial_strain, 0, 0, 0,
                        200e6 * 0.00002 * curvature_y, 200e6 * 0.00008 * curvature_z]
            assert root["reactions_kn_knm"] == pytest.approx([factor * value for value in expected])
            assert result["member_local_end_actions"]["1"][:6] == pytest.approx(root["reactions_kn_knm"])
        else:
            assert root["reactions_kn_knm"] == pytest.approx([0] * 6)
            assert tip["displacements_m_rad"] == pytest.approx(
                [factor * value for value in (4 * axial_strain, 8 * curvature_z, -8 * curvature_y,
                                              0, 4 * curvature_y, 4 * curvature_z)]
            )


def test_member_temperature_holds_missing_expansion_coefficient():
    source = parse_staad(SOURCE.replace("ALPHA 0.000012 ALL\n", ""))
    mapped = map_actions(source)
    assert not mapped["source_elastic_ready"]
    assert any("positive material ALPHA" in row["reason"] for row in mapped["holds"])
