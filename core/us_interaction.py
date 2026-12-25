"""AISC 360-22 H1 interaction of already determined concurrent action/capacity.
No Chapter C or Appendix 8 amplification here: source demands must include it.
"""
import math
from core.us_code_basis import SOURCE

def h1_interaction(*,axial_kn,m_major_knm,m_minor_knm,axial_available_kn,major_available_knm,minor_available_knm,axial_kind,method,confirmed):
    vals=(axial_kn,m_major_knm,m_minor_knm)
    caps=(axial_available_kn,major_available_knm,minor_available_knm)
    if confirmed is not True or axial_kind not in ("compression","tension") or method not in ("LRFD","ASD"):
        raise ValueError("Confirm H1 applicability, correct axial resistance type, concurrent second-order actions and method")
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in vals+caps) or axial_kn<0 or any(v<=0 for v in caps):
        raise ValueError("Nonnegative axial magnitude, finite signed moments and strictly positive available strengths required")
    p=axial_kn/axial_available_kn;mx=abs(m_major_knm)/major_available_knm;my=abs(m_minor_knm)/minor_available_knm
    if p>=.2:
        ur=p+8/9*(mx+my);clause="H1-1a"
    else:
        ur=p/2+mx+my;clause="H1-1b"
    return {"code":"AISC 360-22","method":method,"clause":clause,"axial_kind":axial_kind,
            "scope":"Interaction of explicit method-matched available member strengths and concurrent second-order demands. No Chapter C verification, re-amplification, shear, torsion, local or connection checks.",
            "engineering_qualified":False,"p_ratio":p,"mx_ratio":mx,"my_ratio":my,"ur":ur,
            "signed_demands":{"axial_magnitude_kn":axial_kn,"m_major_knm":m_major_knm,"m_minor_knm":m_minor_knm},
            "available":{"axial_kn":axial_available_kn,"major_knm":major_available_knm,"minor_knm":minor_available_knm},
            "status":"FAIL" if ur>1 else "REVIEW","reference":SOURCE}
