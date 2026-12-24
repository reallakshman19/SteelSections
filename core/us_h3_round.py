"""AISC 360-22 H3.1(a): isolated round HSS torsion, source walls declared.
No H3.2 combined loading or non-HSS warping resistance.
"""
import math
from core.us_member_eg import positive,demand_ok

def round_hss_torsion(*,fy_mpa,e_mpa,od_mm,wall_mm,length_mm,demand_knm,method,confirmed):
    demand_ok(demand_knm,method,confirmed)
    if not positive(fy_mpa,e_mpa,od_mm,wall_mm,length_mm) or e_mpa<=fy_mpa or 2*wall_mm>=od_mm:
        raise ValueError("Explicit physical circular design-wall geometry and actual length required")
    dt=od_mm/wall_mm;ld=length_mm/od_mm
    a=1.23*e_mpa/(math.sqrt(ld)*dt**1.25);b=.60*e_mpa/dt**1.5;limit=.6*fy_mpa
    fcr=min(max(a,b),limit);c=math.pi*(od_mm-wall_mm)**2*wall_mm/2
    nominal=fcr*c/1e6;avail=.9*nominal if method=="LRFD" else nominal/1.67
    regime="YIELDING_CAP" if limit<=max(a,b) else "H3-2a" if a>=b else "H3-2b"
    return {"code":"AISC 360-22","method":method,"clause":"H3-1 / H3-2a / H3-2b","scope":"Isolated round HSS torsion using design wall and conservative H3 user-note C. No H3.2 axial/shear/bending interaction, rectangular HSS, connections or open-member warping qualification.",
        "engineering_qualified":False,"dt":dt,"ld":ld,"fcr_a_mpa":a,"fcr_b_mpa":b,"yield_cap_mpa":limit,"fcr_mpa":fcr,"C_mm3":c,"regime":regime,
        "nominal_knm":nominal,"available_knm":avail,"demand_knm":demand_knm,"phi":.9,"ur":demand_knm/avail,"status":"FAIL" if demand_knm>avail else "REVIEW"}
