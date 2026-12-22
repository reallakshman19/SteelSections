from dataclasses import replace
import pytest
from core.bs_sections import BS_SECTIONS
from core.workbench_foundation import assess_support_components, _connection_screen
from core.workbench_schema import ArrayDef, FoundationSpec, JointPort, PhysicalMember, ProjectModel, SupportAssembly

BS="BS5950_BS8110_LEGACY"
EC="EUROCODE_EN1993_EN1992"
F={"Fx_kn":0.,"Fy_kn":-100.,"Fz_kn":0.,"Mx_knm":0.,"My_knm":0.,"Mz_knm":0.}
BP={"plate_B_mm":460.,"plate_L_mm":460.,"plate_t_mm":25.,"bolt_dia":"M24","plate2d_mode":"analytical"}


@pytest.mark.parametrize("code",[BS,EC])
def test_stored_ceiling_alias_dispatches_as_overhead_without_rewriting(code):
    sp=SupportAssembly("S","A",(0.,0.,0.),orientation="ceiling_hanger",baseplate=BP)
    m=PhysicalMember("M","A","B",0.,0.,0.,0.,-3.,0.,"UC 203x203x46","hanger")
    r={"ULS_combos":{"U":F}}
    historical=_connection_screen(sp,m,r,BS_SECTIONS,code,"S275",8.)
    canonical=_connection_screen(replace(sp,orientation="overhead_hanger"),m,r,BS_SECTIONS,code,"S275",8.)
    assert historical==canonical
    assert sp.orientation=="ceiling_hanger"
    if code==BS:
        assert historical["status"] in {"REVIEW","FAIL"}
    else:
        assert historical["status"]=="NOT_EVALUATED"
        assert "floor posts only" in historical["reason"]


def test_historical_xz_provenance_preserves_geometry_but_holds_anchor_and_footing_screen():
    a=JointPort("A",(0.,0.,0.),provenance={"array_def_id":"AD"})
    b=JointPort("B",(3.,0.,0.),provenance={"array_def_id":"AD"})
    sp=SupportAssembly("S","A",(0.,0.,0.),baseplate=BP,foundation_id="FG")
    f=FoundationSpec("FG","isolated",("S",))
    m=PhysicalMember("M","A","B",0.,0.,0.,3.,0.,0.,"UC 203x203x46","column")
    pm=ProjectModel(array_defs=(ArrayDef("AD","T-Post","XZ"),),joint_ports=(a,b),supports=(sp,),foundations=(f,),members=(m,),code_basis=BS)
    before=pm.to_json()
    result=assess_support_components(pm,{"A":{"ULS_combos":{"U":F},"SLS_combos":{"S":F}}},{"U":{}},{"S":{}},BS_SECTIONS)
    assert pm.to_json()==before
    for k,id in (("connections","S"),("foundations","FG")):
        assert result[k][id]["status"]=="NOT_EVALUATED"
        assert "Historical XZ" in result[k][id]["reason"]
