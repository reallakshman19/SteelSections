"""STR-IR-F03: constrained stiffness, not the applied load, decides stability."""
from dataclasses import asdict, replace
import math

import pytest
from Pynite import Analysis, FEModel3D

from core.analysis_settings import AnalysisSettings
from core.bs_sections import BSSection
from core.workbench_p_delta import solve_consistent_p_delta
from core.workbench_schema import InterfaceLoad, JointPort, PhysicalMember, ProjectModel, SupportAssembly
from core.workbench_solver import solve_workbench_v2


def _portal(restraints, orthogonal_force):
    # The members form an XY portal, but spherical pins leave the *3D* frame
    # free to rotate about the line of its supports. FZ=0 excites no such mode.
    xyz = ((0., 0., 0.), (0., 3., 0.), (4., 3., 0.), (4., 0., 0.))
    ports = tuple(JointPort(f"P{i}", p) for i, p in enumerate(xyz))
    members = tuple(
        PhysicalMember(f"M{i}", f"P{i}", f"P{i+1}", *xyz[i], *xyz[i+1],
                       "UC 152x152x30", "beam" if i == 1 else "column")
        for i in range(3)
    )
    return ProjectModel(
        project_id="STR-IR-F03-PORTAL",
        joint_ports=ports,
        members=members,
        supports=tuple(SupportAssembly(f"S{i}", f"P{i}", xyz[i], restraint_6dof=restraints)
                       for i in (0, 3)),
        interface_loads=(InterfaceLoad("L1", "top", "port", "P1", xyz[1],
                          action_reference="target", actions_by_case={"D":{"FX":10., "FZ":orthogonal_force}}),),
        load_combinations={"ULS":{"U1":{"D":1.}}, "SLS":{"S1":{"D":1.}}},
        metadata={"include_self_weight":False, "skip_steel_design":True},
    )


@pytest.mark.parametrize("fz", [0., .01])
@pytest.mark.parametrize("method, error", [
    ("linear", "Global mechanism"),
    ("p_delta", "P_DELTA_ELASTIC_STIFFNESS"),
])
def test_spherical_pin_portal_mechanism_is_independent_of_load(fz, method, error):
    with pytest.raises(ValueError, match=error):
        solve_workbench_v2(_portal((True,True,True,False,False,False), fz), analysis_method=method)


@pytest.mark.parametrize("restraints", [
    (True,True,True,True,True,False), # explicit planar pin: no out-of-plane rigid spin
    (True,True,True,True,True,True),  # fixed 3D frame
])
def test_stable_portal_controls_remain_solvable(restraints):
    result = solve_workbench_v2(_portal(restraints, 0.))
    assert result["elastic_stability"]["stiffness_status"] == "VERIFIED_POSITIVE"
    assert {x["status"] for x in result["equilibrium_by_combo"].values()} == {"PASS"}
    assert result["node_displacements_all"]["U1"]["P1"][0] > 0.


INCH = .0254
KIP = 4.4482216152605
E = 29000. * 6.89475729316836
L = 336. * INCH
IX = 484. * INCH**4
IY = 51.4 * INCH**4

def _bm2(p_kip, *, planar=False, lateral_kip=1.):
    # Nelson BM2 / IR F05. Major-axis critical load 306.76 kip; 3D weak
    # axis critical load 32.58 kip. Planar comparison requires explicit
    # constraints, not opportunistically ignoring zero orthogonal force.
    a, d = 14.1 * INCH**2, 13.8 * INCH
    s = BSSection("IR W14X48", "UB", 7850.*a, d, d, .01, .01, a, IX, IY,
                  IX/(d*.5), IY/(d*.5), 1.15*IX/(d*.5), 1.15*IY/(d*.5),
                  math.sqrt(IX/a), math.sqrt(IY/a), 1.45*INCH**4, 1., 20.,
                  "Nelson BM2 mechanics fixture; no cross-section design claims")
    xyz = tuple((0., L*i/16, 0.) for i in range(17))
    ports = tuple(JointPort(f"N{i}", p) for i, p in enumerate(xyz))
    members = tuple(
        PhysicalMember(f"M{i}", f"N{i}", f"N{i+1}", *xyz[i], *xyz[i+1], s.name, "column",
                       physical_span_id="COL")
        for i in range(16)
    )
    supports = [SupportAssembly("S0", "N0", xyz[0], restraint_6dof=(True,)*6)]
    if planar:
        supports.extend(SupportAssembly(f"S{i}", f"N{i}", xyz[i],
                        restraint_6dof=(False, False, True, True, True, False)) for i in range(1, 17))
    return ProjectModel(
        project_id="STR-IR-F05-BM2",
        analysis=AnalysisSettings(elastic_modulus_mpa=E, poisson_ratio=.3),
        joint_ports=ports, members=members, supports=tuple(supports),
        interface_loads=(InterfaceLoad("TOP", "top", "port", "N16", xyz[-1], action_reference="target",
            actions_by_case={"D":{"FX":lateral_kip*KIP, "FY":-p_kip*KIP}}),),
        custom_sections=(asdict(s),),
        load_combinations={"ULS":{"U1":{"D":1.}}, "SLS":{"S1":{"D":1.}}},
        metadata={"include_self_weight":False,"skip_steel_design":True},
    )


@pytest.mark.parametrize("p, planar, lateral", [
    (200., False, 1.), # weak-axis instability before the major-axis critical load
    (320., False, 1.),
    (320., True, 1.),
    (320., True, 0.),  # algebraic residual vanishes on the straight unstable branch
])
def test_p_delta_withholds_convergence_over_critical_load(p, planar, lateral):
    with pytest.raises(ValueError, match="P_DELTA_TANGENT_STIFFNESS.*Negative"):
        solve_workbench_v2(_bm2(p, planar=planar, lateral_kip=lateral), analysis_method="p_delta")


@pytest.mark.parametrize("p, planar", [(20., False), (200., True), (-150., False)])
def test_p_delta_stable_controls_match_beam_column_ode(p, planar):
    result = solve_workbench_v2(_bm2(p, planar=planar), analysis_method="p_delta")
    t = math.sqrt(abs(p)*KIP/(E*1000.*IX))
    reference = ((math.tan(t*L) if p > 0 else math.tanh(t*L)) - t*L)/(t*p)
    assert result["node_displacements_all"]["U1"]["N16"][0] == pytest.approx(reference, rel=.01)
    assert result["p_delta_convergence_by_combo"]["U1"]["tangent_stiffness_status"] == "VERIFIED_POSITIVE"


def test_direct_p_delta_entry_point_rejects_indefinite_tangent():
    # Direct solver (no workbench elastic-stability roll-up), compact 3D
    # control. For this 4 m cantilever with EI_min=2000 kN m^2, Euler's
    # bound is ~308.43 kN and the one-element tangent threshold ~310.75 kN.
    fe = FEModel3D()
    fe.add_material("m", E=2e8, G=8e7, nu=.25, rho=77.)
    fe.add_section("s", A=.02, Iy=1e-5, Iz=1e-5, J=1e-5)
    fe.add_node("BASE", 0.,0.,0.)
    fe.add_node("TOP", 0.,4.,0.)
    fe.add_member("M", "BASE", "TOP", "m", section_name="s")
    fe.def_support("BASE", True,True,True,True,True,True)
    fe.add_load_combo("A", {"D":1.})
    fe.add_node_load("TOP", "FY", -330., "D")
    Analysis._prepare_model(fe)
    with pytest.raises(ValueError, match="P_DELTA_TANGENT_STIFFNESS.*Negative"):
        solve_consistent_p_delta(fe, 30)



def test_unilateral_portal_support_cannot_hide_open_mechanism():
    m = _portal((True, True, True, False, False, False), .01)
    load = replace(m.interface_loads[0], actions_by_case={"D":{"FX":1., "FZ":.01}})
    m = replace(m, interface_loads=(load,))
    spring = SupportAssembly("LATERAL", "P1", m.joint_ports[1].xyz_m,
                             restraint_6dof=(False,)*6, spring_stiffness_6dof={"DZ":1000.},
                             spring_directions={"DZ":"+"})
    supported = replace(m, supports=(*m.supports, spring))
    result = solve_workbench_v2(supported)
    assert result["equilibrium_by_combo"]["U1"]["status"] == "PASS"
    # Active static tangent verified; independent elastic load-factor analysis
    # for unilateral systems remains explicitly not evaluated.
    assert result["elastic_stability"]["status"] == "NOT_EVALUATED"
    assert result["analysis_status"] == "NOT_EVALUATED"
    opened = replace(supported, interface_loads=_portal((True,)*6, -.01).interface_loads)
    with pytest.raises(ValueError, match="[Ss]ingular|[Mm]echanism"):
        solve_workbench_v2(opened)


def test_modal_error_does_not_look_like_normal_review(monkeypatch):
    import core.workbench_solver as solver
    original = solver.elastic_stability
    def failed_modal(*a, **k):
        return {**original(*a, **k), "status":"ERROR", "coverage_complete":False,
                "message":"Synthetic eigensolver error"}
    monkeypatch.setattr(solver, "elastic_stability", failed_modal)
    result = solver.solve_workbench_v2(_portal((True,)*6, 0.))
    assert result["equilibrium_by_combo"]["U1"]["status"] == "PASS"
    assert result["analysis_status"] == "ERROR"


def test_overall_screening_distinguishes_unconfigured_optional_and_incomplete_declared_scope(tmp_path):
    import json
    from core.solve_api import write_workbench_result

    m = _portal((True,)*6, 0.)
    frame = solve_workbench_v2(m)
    assert frame["analysis_status"] == frame["frame_analysis_status"] == "REVIEW"
    assert frame["component_design"]["status"] == "NOT_EVALUATED"
    assert not frame["component_design"]["scope_declared"]

    m = replace(m, design_opts={"joint_connection_checks":[{"member_id":"MISSING","end":"i"}]})
    screened = solve_workbench_v2(m)
    assert screened["frame_analysis_status"] == "REVIEW"
    assert screened["component_design"]["scope_declared"]
    assert screened["component_design"]["joint_connections"]["configured"] == 1
    assert screened["component_design"]["coverage_by_family"]["joint_connections"] == {"NOT_EVALUATED":1}
    assert screened["analysis_status"] == "NOT_EVALUATED"

    path = tmp_path / "export.json"
    result = json.loads(write_workbench_result(json.dumps({"workbench":m.to_dict()}), str(path)))
    summary = result["summary"]["result"]
    assert summary["frame_analysis_status"] == "REVIEW"
    assert summary["analysis_status"] == summary["component_design_status"] == "NOT_EVALUATED"
    assert summary["component_scope_declared"] is True


@pytest.mark.parametrize("method", ["linear", "p_delta"])
def test_unreferenced_draft_port_is_not_an_analytical_mechanism(method):
    base = _portal((True,)*6, 0.)
    marker = JointPort("DRAFT_UNBOUND", (0., 17., 3.))
    draft = replace(base, joint_ports=(*base.joint_ports, marker))
    outcome = solve_workbench_v2(draft, analysis_method=method)
    witness = solve_workbench_v2(base, analysis_method=method)
    assert outcome["inactive_unreferenced_ports"] == [marker.id]
    assert tuple(outcome["node_coords"][marker.id]) == marker.xyz_m
    assert outcome["node_displacements_all"] == witness["node_displacements_all"]
    assert all(marker.id not in case for case in outcome["node_displacements_all"].values())
    # Merely declaring a zero-load analytical target binds the port. Its
    # active unrestrained DOFs are not removed to manufacture a solve.
    load = InterfaceLoad("ZERO", "declared target", "port", marker.id, marker.xyz_m,
                         action_reference="target", actions_by_case={"D":{"FX":0.}})
    bound = replace(draft, interface_loads=(*draft.interface_loads, load))
    with pytest.raises(ValueError, match="[Mm]echanism"):
        solve_workbench_v2(bound, analysis_method=method)
