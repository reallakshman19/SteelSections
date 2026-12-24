"""AISC 360-22 narrow source-backed F3/F6 and E4 tee checks.

Explicit scope inputs, no catalogue identity, local geometry inference, or
whole-member code compliance. Source examples F.3B/F.5/H.3/H.4/E.7.
"""
import math
from core.us_code_basis import SOURCE
from core.us_member_eg import positive,demand_ok

def _flex_result(fy,s,z,demand,method,nom,clause,scope,**extra):
    available=nom*.9 if method=="LRFD" else nom/1.67
    return {"code":"AISC 360-22","method":method,"clause":clause,"scope":scope,
            "engineering_qualified":False,"nominal_knm":nom,"available_knm":available,
            "demand_knm":demand,"ur":demand/available,
            "status":"FAIL" if demand>available else "REVIEW","reference":SOURCE,**extra}

def f3_continuously_braced_noncompact(*,fy_mpa,e_mpa,sx_mm3,zx_mm3,flange_ratio,demand_knm,method,confirmed):
    demand_ok(demand_knm,method,confirmed)
    if not positive(fy_mpa,e_mpa,sx_mm3,zx_mm3,flange_ratio) or zx_mm3<sx_mm3 or e_mpa<=fy_mpa:
        raise ValueError("Explicit positive elastic/plastic moduli and flange ratio required")
    root=math.sqrt(e_mpa/fy_mpa);lp=.38*root;lr=root
    if not lp<flange_ratio<=lr:
        raise ValueError("This F3-1 check covers only a NONCOMPACT flange, compact web and continuously braced major axis")
    mp=fy_mpa*zx_mm3/1e6
    m=mp-(mp-.7*fy_mpa*sx_mm3/1e6)*(flange_ratio-lp)/(lr-lp)
    return _flex_result(fy_mpa,sx_mm3,zx_mm3,demand_knm,method,m,"F3-1",
        "Continuously braced rolled doubly symmetric I-shape with compact web and noncompact compression flange. No LTB/slender flange/general member qualification.",
        flange_ratio=flange_ratio,lambda_p=lp,lambda_r=lr,plastic_knm=mp)

def f6_compact_minor(*,fy_mpa,sy_mm3,zy_mm3,demand_knm,method,confirmed):
    demand_ok(demand_knm,method,confirmed)
    if not positive(fy_mpa,sy_mm3,zy_mm3) or zy_mm3<sy_mm3:
        raise ValueError("Explicit positive minor-axis moduli; plastic modulus must not be smaller than elastic")
    mp=fy_mpa*zy_mm3/1e6;cap=1.6*fy_mpa*sy_mm3/1e6
    return _flex_result(fy_mpa,sy_mm3,zy_mm3,demand_knm,method,min(mp,cap),"F6-1",
        "Minor-axis yielding only, verified compact flange I-shape or channel; no local buckling of noncompact/slender flanges, other limit states or overall approval.",
        plastic_knm=mp,elastic_cap_knm=cap)

def e4_nonslender_tee(*,fy_mpa,e_mpa,g_mpa,ag_mm2,ix_mm4,iy_mm4,rx_mm,ry_mm,j_mm4,cw_mm6,y0_mm,lx_mm,ly_mm,lz_mm,flange_ratio,stem_ratio,demand_kn,method,confirmed):
    demand_ok(demand_kn,method,confirmed)
    if not positive(fy_mpa,e_mpa,g_mpa,ag_mm2,ix_mm4,iy_mm4,rx_mm,ry_mm,j_mm4,lx_mm,ly_mm,lz_mm,flange_ratio,stem_ratio) or type(cw_mm6) not in (int,float) or not math.isfinite(cw_mm6) or cw_mm6<0 or type(y0_mm) not in (int,float) or not math.isfinite(y0_mm) or not e_mpa>max(fy_mpa,g_mpa):
        raise ValueError("Explicit physical section, shear-center offset, warping and effective buckling lengths required")
    if abs(rx_mm/math.sqrt(ix_mm4/ag_mm2)-1)>.01 or abs(ry_mm/math.sqrt(iy_mm4/ag_mm2)-1)>.01:
        raise ValueError("Radii do not match the explicitly supplied area/inertias")
    root=math.sqrt(e_mpa/fy_mpa)
    if flange_ratio>.56*root or stem_ratio>.75*root:
        raise ValueError("Slender tee elements require other limit states outside this E4 source scope")
    r0_sq=(ix_mm4+iy_mm4)/ag_mm2+y0_mm*y0_mm
    h=1-y0_mm*y0_mm/r0_sq
    fex=math.pi**2*e_mpa/(lx_mm/rx_mm)**2
    fey=math.pi**2*e_mpa/(ly_mm/ry_mm)**2
    fez=(math.pi**2*e_mpa*cw_mm6/lz_mm**2+g_mpa*j_mm4)/(ag_mm2*r0_sq)
    # Rationalized E4-3 low root: avoids subtractive cancellation for large Fez/Fey.
    s=fey+fez
    discriminant=max(0.,s*s-4*fey*fez*h)
    fe_coupled=2*fey*fez/(s+math.sqrt(discriminant))
    modes={"FLEXURAL_X":fex,"FLEXURAL_Y":fey,"FLEXURAL_TORSIONAL_YZ":fe_coupled}
    governing=min(modes,key=modes.get);fe=modes[governing]
    fn=.658**(fy_mpa/fe)*fy_mpa if fy_mpa/fe<=2.25 else .877*fe
    nom=fn*ag_mm2/1000;available=nom*.9 if method=="LRFD" else nom/1.67
    return {"code":"AISC 360-22","method":method,"clause":"E4-3/E4-5 to E4-9; E3-1/2/3","scope":"Nonslender singly symmetric tee, x0=0, shear-center y offset explicit. Project effective lengths; no Chapter C, E7, other section families or interaction qualification.","engineering_qualified":False,
            "governing_mode":governing,"elastic_modes_mpa":modes,"torsional_uncoupled_mpa":fez,"polar_radius_sq_mm2":r0_sq,"H":h,"fn_mpa":fn,
            "nominal_kn":nom,"available_kn":available,"demand_kn":demand_kn,"ur":demand_kn/available,"status":"FAIL" if demand_kn>available else "REVIEW","reference":SOURCE}
