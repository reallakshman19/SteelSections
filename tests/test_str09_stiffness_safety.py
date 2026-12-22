import json
import numpy as np
import pytest
from scipy.sparse import csr_matrix, block_diag, diags
from scipy.sparse.linalg import eigsh, splu, LinearOperator

from core import frame_stability as fs
from core.frame_solver import SupportInput, build_and_solve
from core.template_converter import support_input_to_workbench_v2, solve_workbench_v2

def stiffness(coupling, size):
    pair=csr_matrix([[1.,coupling],[coupling,1.]])
    return pair if size==2 else block_diag((pair,diags(np.ones(size-2))),format="csr")

@pytest.mark.parametrize("size",[2,322])
@pytest.mark.parametrize("coupling,status",[(.8,"OK"),(1.2,"FAIL"),(1.,"ERROR"),(1.-1e-12,"ERROR")])
def test_analytic_smallest_stiffness_direction(size,coupling,status):
    K=stiffness(coupling,size)
    if status=="OK":
        assert fs._largest_factor(K,K*.1)==pytest.approx(10.,rel=1e-9)
    else:
        # A zero geometric load is not permission to skip a stiffness failure.
        with pytest.raises(fs._StiffnessGateError) as exc:
            fs._largest_factor(K,csr_matrix(K.shape))
        assert exc.value.status==status

def test_negative_mode_hidden_behind_small_positive_nearest_zero():
    K=block_diag((stiffness(1.5,2),stiffness(.999,2),diags(np.ones(320))),format="csr")
    lu=splu(K.tocsc()); op=LinearOperator(K.shape,matvec=lu.solve,dtype=float)
    assert eigsh(K,k=1,sigma=0,OPinv=op,which="LM",return_eigenvectors=False)[0]==pytest.approx(.001)
    with pytest.raises(fs._StiffnessGateError,match="Negative elastic stiffness confirmed") as exc:
        fs._largest_factor(K,K*.1)
    assert exc.value.status=="FAIL"

@pytest.mark.parametrize("matrix",[np.array([[1.,.2],[.3,1.]]),np.array([[1.,float("nan")],[float("nan"),1.]])])
def test_malformed_stiffness_cannot_be_verified(matrix):
    with pytest.raises(fs._StiffnessGateError) as exc:
        fs._verify_stiffness(csr_matrix(matrix))
    assert exc.value.status=="ERROR"

def test_bad_factor_residual_does_not_certify(monkeypatch):
    wrong=splu((diags(np.ones(322))*0.5).tocsc())
    monkeypatch.setattr(fs,"splu",lambda *args,**kwargs:wrong)
    with pytest.raises(fs._StiffnessGateError,match="residual") as exc:
        fs._verify_stiffness(diags(np.ones(322)).tocsr())
    assert exc.value.status=="ERROR"

@pytest.mark.parametrize("refinement", [2,4])
@pytest.mark.parametrize("coupling,status,expected",[ (1.2,"FAIL","NEGATIVE"),(1.-1e-12,"ERROR","NOT_VERIFIED") ])
def test_compiled_frame_never_reports_factor_if_a_mesh_cannot_qualify(monkeypatch,refinement,coupling,status,expected):
    original=fs._build_template
    def builder(*args):
        if args[-1]==refinement:
            with pytest.raises(fs._StiffnessGateError) as err:
                fs._verify_stiffness(stiffness(coupling,322))
            return {"error":err.value}
        return original(*args)
    monkeypatch.setattr(fs,"_build_template",builder)
    fs._TEMPLATE_CACHE.clear()
    inp=SupportInput("Goalpost",2.5,3.0,"UC 152x152x30","UB 203x133x25",7,.5,.4)
    old=build_and_solve(inp)
    new=solve_workbench_v2(support_input_to_workbench_v2(inp))
    for record,warning_key in [(old,"warnings"),(new,"analysis_warnings")]:
        st=record["elastic_stability"]
        assert (st["status"],st["stiffness_status"],st["alpha_cr"],st["coverage_complete"])==(status,expected,None,False)
        assert st["message"] and any(st["message"] in x for x in record[warning_key])
        assert all(x["status"]==status and x["alpha_cr"] is None for x in st["cases"].values())
        json.dumps(st,allow_nan=False)
    if status=="FAIL":
        assert new["analysis_status"]=="FAIL"
