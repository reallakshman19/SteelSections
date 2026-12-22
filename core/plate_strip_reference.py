"""Explicit elastic cantilever strip sensitivity; not flexible plate contact/prying."""
import math
def plate_strip_reference(spec,t,py,bolt_tension_kn,anchor_k_kn_m):
    keys=("strip_width_mm","cantilever_mm","elastic_modulus_mpa")
    if not isinstance(spec,dict) or set(spec)!=set(keys) or not all(isinstance(spec[k],(int,float)) and math.isfinite(spec[k]) and spec[k]>0 for k in keys):
        raise ValueError("Plate strip reference requires actual width, lever length and elastic modulus")
    b,L,E=(spec[k] for k in keys)
    I=b*t**3/12;F=bolt_tension_kn*1000
    k=3*E*I/L**3 # N/mm = kN/m
    sigma=6*F*L/(b*t**2)
    return {"strip_k_kn_m":k,"strip_tip_mm":F/k,"elastic_bending_mpa":sigma,
        "elastic_bending_ur":sigma/py,"plate_to_anchor_compliance_ratio":anchor_k_kn_m/k if anchor_k_kn_m is not None else None,
        "basis":"Explicit one-way cantilever reference, no prying or contact redistribution. Does not modify recovered anchor forces."}
