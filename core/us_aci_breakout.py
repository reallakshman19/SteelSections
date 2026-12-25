"""Bounded SI static two-anchor concrete breakout diagnostic (ACI 318M-19).
Source: licensed first printing, Sections 17.6.2/17.7.2; outstanding SI errata.
No product qualification, installation verification, steel, pullout, pryout,
eccentric, seismic, splitting or interaction check; never a whole-anchor result.
"""
import math
from core.us_member_eg import positive
SOURCE="https://cdn-v2.icc-es.org/wp-content/uploads/report-directory/ESR-2691.pdf"
SOURCE_SHA="f9bcd0f566a1ef153925d8edf60997fbc70d3939ca3bbb3db08123a61e3c9f55"

def two_anchor_static_breakout(*,mode,fc_mpa,hef_mm,spacing_mm,edge_mm,thickness_mm,side_edge_mm,
                               phi,lambda_a,source_reference,confirmed,da_mm=None,le_mm=None):
    if confirmed is not True or not isinstance(source_reference,str) or not source_reference.strip():
        raise ValueError("Confirm two equal post-installed anchors, static concentric action, cracked normal-weight concrete, no supplementary reinforcement, remote other edges and source-specific factors")
    if not positive(fc_mpa,hef_mm,spacing_mm,edge_mm,thickness_mm,side_edge_mm,phi,lambda_a) or phi>1 or lambda_a!=1:
        raise ValueError("Explicit positive SI data, normal-weight concrete and 0 < phi <= 1 required")
    if not 17.2<=fc_mpa<=55.2 or thickness_mm<hef_mm:
        raise ValueError("Outside report concrete-strength or physical thickness scope")
    if mode=="TENSION":
        if da_mm is not None or le_mm is not None:
            raise ValueError("Shear bearing dimensions do not belong to tension calculation")
        if spacing_mm>=3*hef_mm or side_edge_mm<1.5*hef_mm or edge_mm>=1.5*hef_mm:
            raise ValueError("Outside overlapping two-anchor tension projection with one clipped edge and other remote edges")
        ratio_edge=.7+.3*edge_mm/(1.5*hef_mm)
        area0=9*hef_mm**2;area=(1.5*hef_mm+edge_mm)*(3*hef_mm+spacing_mm)
        basic=7*lambda_a*math.sqrt(fc_mpa)*hef_mm**1.5/1000
        geometric=(area/area0)*ratio_edge
        nominal=geometric*basic
        steps={"projected_area_mm2":area,"single_projected_area_mm2":area0,"area_ratio":area/area0,
               "eccentricity_factor":1.0,"edge_factor":ratio_edge,"crack_factor":1.0,"splitting_factor":1.0,
               "basic_kn":basic,"nominal_kn":nominal,"phi":phi,"factored_kn":phi*nominal}
        clause="17.6.2.1b / 17.6.2.2.1 / 17.6.2.4.1b"
    elif mode=="SHEAR":
        if not positive(da_mm,le_mm) or le_mm!=2*da_mm or le_mm>hef_mm:
            raise ValueError("Scope only separated-sleeve expansion anchor with explicitly declared le=2da and le<=hef")
        if spacing_mm>=3*edge_mm or thickness_mm<1.5*edge_mm or side_edge_mm<1.5*edge_mm:
            raise ValueError("Outside overlapping two-anchor shear projection with adequate thickness and remote side edges")
        area0=4.5*edge_mm**2;area=1.5*edge_mm*(3*edge_mm+spacing_mm)
        base=math.sqrt(fc_mpa)*edge_mm**1.5*lambda_a/1000
        va=.6*(le_mm/da_mm)**.2*math.sqrt(da_mm)*base
        vb=3.7*base
        basic=min(va,vb);nominal=area/area0*basic
        steps={"projected_area_mm2":area,"single_projected_area_mm2":area0,"area_ratio":area/area0,
               "eccentricity_factor":1.0,"edge_factor":1.0,"crack_factor":1.0,"thickness_factor":1.0,
               "basic_a_kn":va,"basic_b_kn":vb,"basic_kn":basic,"nominal_kn":nominal,"phi":phi,"factored_kn":phi*nominal}
        clause="17.7.2.1b / 17.7.2.2.1a,b / 17.7.2.1.3"
    else:raise ValueError("Only separate static tension or perpendicular shear breakout diagnostic available")
    if area>2*area0:raise ValueError("Invalid projected group area for scoped two-anchor model")
    if any(not math.isfinite(v) for v in steps.values()):raise ValueError("Nonfinite diagnostic result")
    return {"code":"ACI 318M-19 SI first printing","clause":clause,"method":"CODE_FORMULA_DIAGNOSTIC",
            "mode":mode,"steps":steps,"source_reference":source_reference,"reference":SOURCE,
            "source_correction_status":"ACI_318M_19_SI_ERRATA_NOT_RECEIVED",
            "status":"REVIEW_REFERENCE_ONLY","engineering_qualified":False,"overall_anchor_status":"NOT_EVALUATED",
            "coefficient_basis":"SI worked-example arithmetic (7.0 cracked tension coefficient); exact product table capacity is separate R18 source group. No substitution.",
            "scope":"Two-anchor static, concentric, cracked normal-weight concrete breakout only. Project adoption, product eligibility, installation, steel, pullout, pryout, seismic, splitting, and interaction are not evaluated."}
