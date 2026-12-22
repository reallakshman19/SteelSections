"""STR-06: converged P-Delta solve and independent statics."""
from dataclasses import replace
import numpy as np
import pytest
from core.workbench_solver import solve_workbench_v2
from core.workbench_schema import SupportAssembly, InterfaceLoad
from test_str03_falsifiers import _cantilever_column_model


def test_zero_axial_second_order_reduces_to_linear():
    m = _cantilever_column_model(axial_kn=0, lateral_kn=5)
    linear = solve_workbench_v2(m, analysis_method="linear")
    pd = solve_workbench_v2(m, analysis_method="p_delta")
    for c in ("U1","S1"):
        assert np.allclose(linear["node_displacements_all"][c]["TOP"],
                           pd["node_displacements_all"][c]["TOP"], rtol=1e-9, atol=1e-10)
        assert pd["equilibrium_by_combo"][c]["status"] == "PASS"
        assert pd["p_delta_convergence_by_combo"][c]["status"] == "CONVERGED"


def test_cantilever_deformed_moment_not_undeformed_or_suppressed():
    m = _cantilever_column_model(axial_kn=80, lateral_kn=5)
    result = solve_workbench_v2(m, analysis_method="p_delta")
    eq = result["equilibrium_by_combo"]["U1"]
    disp = np.array(result["node_displacements_all"]["U1"]["TOP"][:3])
    rx = result["reactions"]["BASE"]["ULS_combos"]["U1"]
    expected = np.cross(np.array([0.,4.,0.])+disp,[5.,-80.,0.])+np.array(
        [rx["Mx_knm"],rx["My_knm"],rx["Mz_knm"]])
    assert np.allclose(eq["moment_residual_knm"],expected,rtol=1e-9,atol=1e-9)
    assert abs(eq["reference_moment_residual_knm"][2]) > .01
    assert (eq["status"]=="PASS") == (np.linalg.norm(expected)<=eq["moment_tolerance_knm"])
    assert eq["force_norm_kn"] < 1e-7


def test_unilateral_reversal_reactions_isolated_by_combo():
    m = _cantilever_column_model(axial_kn=80,lateral_kn=5)
    spring = SupportAssembly("TOPSPR","TOP",(0.,4.,0.),
        restraint_6dof=(False,)*6,spring_stiffness_6dof={"DX":200.},
        spring_directions={"DX":"+"})
    load=replace(m.interface_loads[0], actions_by_case={"D":{"FY":-80.},"H":{"FX":5.}})
    combos={"pos":{"D":1.,"H":1.},"neg":{"D":1.,"H":-1.}}
    m=replace(m,supports=(*m.supports,spring),interface_loads=(load,),
        load_combinations={"ULS":combos,"SLS":{"S1":combos["pos"]}})
    a=solve_workbench_v2(m,analysis_method="p_delta")
    b=solve_workbench_v2(replace(m,load_combinations={"ULS":dict(reversed(list(combos.items()))),
                    "SLS":{"S1":combos["pos"]}}),analysis_method="p_delta")
    for r in (a,b):
        assert r["p_delta_convergence_by_combo"]["pos"]["active_directional_springs"]==1
        assert r["p_delta_convergence_by_combo"]["neg"]["active_directional_springs"]==0
        dx=r["node_displacements_all"]["pos"]["TOP"][0]
        assert dx>0.
        assert r["reactions"]["TOP"]["ULS_combos"]["pos"]["Fx_kn"]==pytest.approx(-200*dx)
        assert r["reactions"]["TOP"]["ULS_combos"]["neg"]["Fx_kn"]==pytest.approx(0.)
        assert max(x["force_norm_kn"] for x in r["equilibrium_by_combo"].values())<1e-6
    for c in combos:
        assert np.allclose(a["node_displacements_all"][c]["TOP"],b["node_displacements_all"][c]["TOP"],rtol=1e-8,atol=1e-9)


def test_iteration_limit_fails_without_publishing_results():
    m=_cantilever_column_model(axial_kn=80,lateral_kn=5)
    m=replace(m,metadata={**m.metadata,"p_delta_max_iter":1})
    with pytest.raises(ValueError,match="P_DELTA_NONCONVERGENCE"):
        solve_workbench_v2(m,analysis_method="p_delta")


def test_member_point_load_and_selfweight_displaced_audit_runs():
    m=_cantilever_column_model(axial_kn=0,lateral_kn=0)
    ports=(replace(m.joint_ports[0],xyz_m=(0.,0.,0.)),
           replace(m.joint_ports[1],xyz_m=(4.,0.,0.)))
    member=replace(m.members[0],xi_m=0.,yi_m=0.,zi_m=0.,xj_m=4.,yj_m=0.,zj_m=0.)
    load=InterfaceLoad("LP","midpoint","member",member.id,(2.,0.,0.),
        station_ratio=.5,action_reference="target",actions_by_case={"D":{"FY":-5.}})
    m=replace(m,joint_ports=ports,members=(member,),interface_loads=(load,),
              metadata={**m.metadata,"include_self_weight":True})
    r=solve_workbench_v2(m,analysis_method="p_delta")
    assert r["equilibrium_by_combo"]["U1"]["force_norm_kn"]<1e-6
    assert r["equilibrium_by_combo"]["U1"]["equilibrium_basis"]=="displaced_geometry_dead_loads_small_rotation"

