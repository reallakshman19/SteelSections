"""ACI 318M-19 isolated shallow footing and nonprestressed rectangular RC sections.

No inference from legacy cube strength, reinforcement or default load factors.
Conservative size-effect lambda_s retained (also permissible for shallow footing).
Only tension-controlled singly-reinforced Grade 420 rectangular section.
"""
import math

def _pos(v):
    if type(v) not in (int,float) or not math.isfinite(v) or v<=0:raise ValueError("Explicit positive finite geometry and material required")
    return float(v)

def _nonneg(v):
    if type(v) not in (int,float) or not math.isfinite(v) or v<0:raise ValueError("Explicit finite nonnegative action required")
    return float(v)

def _row(clause,demand,capacity,unit,steps):
    return {"clause":clause,"demand":demand,"resistance":capacity,"unit":unit,"ur":demand/capacity,
            "status":"FAIL" if demand>capacity else "REVIEW","steps":steps,"engineering_qualified":False}

def aci_beta1_metric(fc_mpa):
    """ACI 318M-19 Table 22.2.2.4.3; exact metric branch at 55 MPa."""
    fc=_pos(fc_mpa)
    if fc<17:raise ValueError("ACI metric concrete strength below table scope")
    return .85 if fc<=28 else .65 if fc>=55 else .85-.05*(fc-28)/7

def rc_strip(*,width_mm,depth_mm,effective_depth_mm,steel_area_mm2,fc_mpa,fy_mpa,mu_knm,vu_kn,confirmed,member_kind="PAD"):
    if confirmed is not True:raise ValueError("Explicit actual tension reinforcement, anchorage, reinforced normal-weight concrete, no shear reinforcement or axial action required")
    b,h,d,As,fc,fy=map(_pos,(width_mm,depth_mm,effective_depth_mm,steel_area_mm2,fc_mpa,fy_mpa))
    if member_kind not in ("PAD","BEAM"):raise ValueError("Explicit section family required")
    minimum=.0018*b*h if member_kind=="PAD" else max(.25*math.sqrt(fc),1.4)*b*d/fy
    if not 17<=fc<=55 or fy!=420 or not 0<d<h or As>=b*d or As<minimum:
        raise ValueError("Bounded Grade 420, normal-weight concrete 17–55 MPa, actual depth and minimum strip reinforcement required")
    mu,vu=map(_nonneg,(mu_knm,vu_kn))
    beta=aci_beta1_metric(fc)
    a=As*fy/(.85*fc*b);c=a/beta;strain=.003*(d/c-1)
    if strain<.005 or a>=d:raise ValueError("Section not in reviewed tension-controlled flexural scope")
    Mn=As*fy*(d-a/2)/1e6
    rho=As/(b*d);ls=min(1.,math.sqrt(2/(1+.004*d)))
    Vc=min(.66*ls*rho**(1/3)*math.sqrt(fc)*b*d,.42*math.sqrt(fc)*b*d)/1000
    if member_kind=="BEAM" and h>250 and vu>.083*.75*math.sqrt(fc)*b*d/1000:
        raise ValueError("ACI 9.6.3.1 requires minimum shear reinforcement; no-stirrup beam outside scope")
    return {"flexure":_row("22.2.2.4 / 22.3 / 21.2.2",mu,.9*Mn,"kNm",{"beta1":beta,"a_mm":a,"c_mm":c,"tension_strain":strain,"nominal_knm":Mn,"phi":.9}),
            "shear":_row("Table 22.5.5.1(c) / 22.5.5.1.1 / 22.5.5.1.3",vu,.75*Vc,"kN",{"rho":rho,"lambda_s":ls,"nominal_kn":Vc,"phi":.75})}

def isolated_square_pad(*,side_m,thickness_m,pedestal_side_m,pedestal_height_m,dx_mm,dz_mm,asx_mm2_m,asz_mm2_m,fc_mpa,fy_mpa,
                       concrete_gamma_kn_m3,uls_reaction_kn,sls_reaction_kn,dead_factor,allowable_gross_kpa,confirmed):
    if confirmed is not True:raise ValueError("Explicit concentric square pad, uniform gross soil pressure, no overburden/water, actual reinforcement source required")
    B,h,p,hp,g,gd,qallow=map(_pos,(side_m,thickness_m,pedestal_side_m,pedestal_height_m,concrete_gamma_kn_m3,dead_factor,allowable_gross_kpa))
    Pu,Ps=map(_pos,(uls_reaction_kn,sls_reaction_kn))
    if not 0<p<B:raise ValueError("Pedestal must lie entirely within isolated pad")
    dx,dz=map(_pos,(dx_mm,dz_mm));davg=(dx+dz)/2
    if max(dx,dz)/1000>h or p+davg/1000>=B:raise ValueError("Reviewed interior punching perimeter unavailable")
    A=B*B;wpad=g*A*h;wped=g*p*p*hp
    gross_uls=(Pu+gd*(wpad+wped))/A;gross_sls=(Ps+wpad+wped)/A
    # Uniform distributed factored pad weight cancels from section actions.
    qnet=gross_uls-gd*wpad/A
    arm=(B-p)/2;mu=qnet*arm*arm/2
    rows={}
    for axis,d,As in (("x",dx,asx_mm2_m),("z",dz,asz_mm2_m)):
        shear=qnet*max(0.,arm-d/1000)
        r=rc_strip(width_mm=1000,depth_mm=h*1000,effective_depth_mm=d,steel_area_mm2=As,fc_mpa=fc_mpa,fy_mpa=fy_mpa,mu_knm=mu,vu_kn=shear,confirmed=True)
        for k,v in r.items():rows[k+"_"+axis]=v
    fc=_pos(fc_mpa);bo=4*(p*1000+davg);ls=min(1.,math.sqrt(2/(1+.004*davg)))
    vc=ls*math.sqrt(fc)*min(.33,.17+.33,.17+.083*40*davg/bo)
    cap=.75*vc*bo*davg/1000
    demand=qnet*(A-(p+davg/1000)**2)
    rows["punching"]=_row("22.6.5.2 / 22.6.4.1 / 21.2.1",demand,cap,"kN",{"bo_mm":bo,"d_mm":davg,"lambda_s":ls,"vc_mpa":vc,"phi":.75})
    rows["bearing_sls"]=_row("13.2.6.1 / project gross allowable",gross_sls,qallow,"kPa",{"gross_sls_kpa":gross_sls})
    return {"checks":rows,"gross_uls_kpa":gross_uls,"gross_sls_kpa":gross_sls,"net_structural_kpa":qnet,"pad_self_weight_kn":wpad,"pedestal_self_weight_kn":wped,
            "scope":"Isolated square concentric shallow pad, source-declared full-contact uniform soil stress, two orthogonal bottom reinforcement strips, no shear reinforcement; excludes settlement, horizontal stability, eccentric contact, detailing and full footing approval.","engineering_qualified":False}
