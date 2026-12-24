"""ASCE 7-22 bounded, source-declared velocity pressure / rooftop load preview.

No site hazard, exposure selection, automatic coefficient selection, enclosure,
industrial pipe-rack applicability, load combinations or design qualification.
"""
import math

SOURCE="https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=935883"
SOURCE_SHA="35bbd22e30df2e7ce62e2e11e5e804e787aeb2d3811f689bc7385e3d88184684"


def wind_pressure(*,hazard,units,purpose,speed,kz,ke,kzt,kd,gc,kvt,area,source_reference,confirmed):
    def positive(x):
        return type(x) in (float,int) and math.isfinite(x) and x>0
    if confirmed is not True or not isinstance(source_reference,str) or not source_reference.strip():
        raise ValueError("Confirm source and applicability; explicit speed and coefficients only")
    if hazard not in ("WIND","TORNADO") or units not in ("US","SI") or purpose not in ("VELOCITY","ROOFTOP_HORIZONTAL","ROOFTOP_UPLIFT"):
        raise ValueError("Unknown hazard, units or pressure purpose")
    if not all(positive(x) for x in (speed,kz,ke)):
        raise ValueError("Positive finite source-declared speed and exposure/elevation factors required")
    if hazard=="WIND":
        if not positive(kzt) or kzt<1:raise ValueError("Explicit wind topographic factor Kzt >= 1 required")
        if kvt is not None:raise ValueError("No tornado vertical factor in ordinary wind")
    elif kzt is not None:raise ValueError("Tornado velocity pressure excludes topographic factor")
    try:q=(.00256 if units=="US" else .613)*kz*ke*speed**2*(kzt if hazard=="WIND" else 1)
    except OverflowError:raise ValueError("Nonfinite velocity pressure") from None
    steps={"velocity_pressure":q}
    clause=["26.10-1" if hazard=="WIND" else "32.10-1"]
    direction=None
    if purpose=="VELOCITY":
        if any(x is not None for x in (kd,gc,kvt,area)):raise ValueError("Velocity-only excludes directional, pressure, area and vertical factors")
    else:
        if not positive(kd) or kd>1 or not positive(gc):
            raise ValueError("Explicit 0 < Kd <= 1 and positive combined coefficient GC required")
        uplift=purpose=="ROOFTOP_UPLIFT"
        if hazard=="TORNADO" and uplift:
            if not positive(kvt):raise ValueError("Explicit tornado vertical factor required")
        elif kvt is not None:raise ValueError("Vertical tornado factor only applies to tornado uplift")
        p=q*kd*gc*(kvt if hazard=="TORNADO" and uplift else 1)
        steps["reference_pressure"]=p
        if area is not None:
            if not positive(area):raise ValueError("Positive source-declared area required")
            steps["force_magnitude"]=p*area
        direction="UPLIFT" if uplift else "HORIZONTAL_DECLARED_DIRECTION_REQUIRED"
        clause.append(("29.4-3" if uplift else "29.4-2") if hazard=="WIND" else ("32.16-4" if uplift else "32.16-3"))
    if not all(math.isfinite(x) for x in steps.values()):raise ValueError("Nonfinite pressure/force")
    return {"code":"ASCE/SEI 7-22","method":"CODE_FORMULA_DIAGNOSTIC","clauses":clause,
        "hazard":hazard,"purpose":purpose,"units":{"speed":"mph" if units=="US" else "m/s","pressure":"psf" if units=="US" else "Pa","area":"ft²" if units=="US" else "m²","force":"lbf" if units=="US" else "N"},
        "direction":direction,"steps":steps,"source_reference":source_reference,"engineering_qualified":False,
        "status":"REVIEW_REFERENCE_ONLY","project_load_status":"NOT_EVALUATED",
        "scope":"Source-declared rooftop diagnostic only; no site hazard, automatic coefficient selection, industrial pipe-rack force, load transfer, combination or design qualification."}
