from core.frame_solver import build_and_solve,SupportInput

def test_large_torsional_rotation_visible_even_when_linear_solver_equilibrates():
    inp=SupportInput("L-Type",2.5,1.8,"UC 152x152x30","UB 203x133x25",35,10.5,8,45,4)
    r=build_and_solve(inp)
    assert r["max_sls_rotation_rad"]>1
    assert r["max_sls_translation_reference_ratio"]>1 and not r["defl_ok"]
    assert any("first-order actions" in w for w in r["warnings"])
