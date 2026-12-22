"""Independent punching control-line mechanics; EC2 first-generation illustrative screens.

Pressure is integrated exactly over the polygonal approximation of the loaded region.
Free slab edges never contribute to the shear line. Affine line shear is a signed
equilibrium diagnostic, not an EC2 beta formula or code acceptance for edge columns.
"""
import math
import numpy as np
from core.contact_polygon import _clip, _gram

def _clip_line(a,b,B,L):
    lo,hi=0.,1.
    for i,lim in enumerate((B/2,L/2)):
        delta=b[i]-a[i]
        if abs(delta)<1e-14:
            if abs(a[i])>=lim-1e-12:return None
            continue
        r,s=sorted(((-lim-a[i])/delta,(lim-a[i])/delta))
        lo,hi=max(lo,r),min(hi,s)
        if hi<=lo:return None
    return tuple(a[i]+lo*(b[i]-a[i]) for i in range(2)),tuple(a[i]+hi*(b[i]-a[i]) for i in range(2))

def _outline(x,z,ped,a,rounded,quadrant=24):
    h=ped/2
    if not rounded or a==0:
        q=h+a
        return [(x-q,z-q),(x+q,z-q),(x+q,z+q),(x-q,z+q)]
    out=[]
    for j,(cx,cz) in enumerate(((x+h,z+h),(x-h,z+h),(x-h,z-h),(x+h,z-h))):
        for i in range(quadrant+1):
            t=(j+i/quadrant)*math.pi/2
            out.append((cx+a*math.cos(t),cz+a*math.sin(t)))
    return out

def control_line(contact,B,L,x,z,ped,d,a,N,Mx,Mz,dead,*,rounded=True):
    """N compression positive, Mx/Mz support-on-structure at pedestal base.
    First moments of downward net force are +Mz and -Mx around pedestal centre.
    """
    if contact.status!="EQUILIBRIUM" or min(B,L,ped,d)<=0 or a<0:
        raise ValueError("Equilibrated pressure and valid control-line geometry required")
    if abs(x)+ped/2>B/2+1e-9 or abs(z)+ped/2>L/2+1e-9:
        raise ValueError("Pedestal outside footing")
    outline=_outline(x,z,ped,a,rounded)
    poly=[(2*u/B,2*v/L) for u,v in outline]
    for plane in ((1,1,0),(1,-1,0),(1,0,1),(1,0,-1)):
        poly=_clip(poly,plane)
    g=_gram(poly)*B*L
    area=float(g[0,0]);ax=float(g[1,0]*B/2);az=float(g[2,0]*L/2)
    p=np.array(contact.pressure_coefficients)
    f=(_gram(_clip(poly,p))@p)*B*L
    inside,px,pz=float(f[0]),float(f[1]*B/2),float(f[2]*L/2)
    V=N+dead*area-inside
    sx=Mz+dead*(ax-x*area)-(px-x*inside)
    sz=-Mx+dead*(az-z*area)-(pz-z*inside)
    segments=[];gram=np.zeros((3,3));pts=[]
    for u,v in zip(outline,outline[1:]+outline[:1]):
        line=_clip_line(u,v,B,L)
        if line is None:continue
        A,C=line;length=math.dist(A,C)
        if length<1e-12:continue
        segments.append((A,C))
        va=np.array([1,A[0]-x,A[1]-z]);vc=np.array([1,C[0]-x,C[1]-z])
        # exact second moments of a line segment
        gram+=length*(2*np.outer(va,va)+2*np.outer(vc,vc)+np.outer(va,vc)+np.outer(vc,va))/6
        pts.extend((va,vc))
    per=float(gram[0,0])
    full=4*ped+(2*math.pi*a if rounded else 8*a)
    clipped=any(abs(u)>B/2+1e-9 or abs(v)>L/2+1e-9 for u,v in outline) or per<full*.999
    residual=None; peak=None; coeff=None
    if per>1e-12:
        # Rank-deficient open lines have no unique 3-resultant affine equilibrium
        if np.linalg.matrix_rank(gram)==3:
            c=np.linalg.solve(gram,np.array([V,sx,sz]))
            residual=(gram@c-np.array([V,sx,sz])).tolist()
            peak=max(abs(float(v@c)) for v in pts)/(1000*d)
            coeff=c.tolist()
    return {"offset_m":a,"effective_depth_m":d,"shape":"rounded" if rounded else "rectangular",
            "inside_area_m2":area,"inside_pressure_kn":inside,"inside_pressure_first_moments_knm":[px,pz],
            "V_kn":V,"net_first_moments_knm":[sx,sz],"perimeter_m":per,"unclipped_reference_m":full,
            "clipped":clipped,"v_mean_mpa":abs(V)/(1000*d*per) if per>1e-12 else None,
            "v_affine_peak_mpa":peak,"affine_residual":residual,"affine_coeff_kn_m":coeff,
            "line_segments_xz_m":segments,"basis":"Net pressure/weight and signed line equilibrium; affine peak is diagnostic, not code beta."}

def ec2_concrete_screen(record,fck,rho,face=False):
    """Screen positive net compression with explicit concrete/reinforcement.
    An eccentric/clipped line can fail on a lower bound on peak shear; the
    reciprocal is not true. Passing the lower bound is not a beta/edge check.
    2004-generation EC2 illustrative JRC factors (not a National Annex selection).
    """
    v=record["v_mean_mpa"];d=record["effective_depth_m"]*1000
    if v is None or fck<=0 or fck>50 or record["V_kn"]<0:
        return {"status":"NOT_EVALUATED","ur":None,"resistance_mpa":None}
    if face:
        vr=.4*.6*(1-fck/250)*(.85*fck/1.5)
    else:
        a=record["offset_m"]*1000
        if rho is None or a<=0:return {"status":"NOT_EVALUATED","ur":None,"resistance_mpa":None}
        k=min(2.,1+math.sqrt(200/d))
        vr=max(.12*k*(100*min(rho,.02)*fck)**(1/3),.035*k**1.5*math.sqrt(fck))*2*d/a
    ur=v/vr
    concentric=math.hypot(*record["net_first_moments_knm"])<=1e-8
    return {"status":"FAIL" if ur>1 else "REVIEW" if concentric and not record["clipped"] else "NOT_EVALUATED",
            "ur":ur,"resistance_mpa":vr,"basis":"JRC EN1992-1-1 first-generation average-stress screen; eccentric beta, edge rules, detailing and NA not qualified",
            "ur_kind":"mean stress lower bound" if not concentric or record["clipped"] else "concentric mean stress"}

def audit_foundation(f,supports,reactions,uls,w,cases,code):
    from core.contact_polygon import Contact
    from core.foundation_detail import reinforcement_pair
    from core.starter_bars import starter_screen
    from core.rc_section import biaxial_screen
    ec=code=="EUROCODE_EN1993_EN1992"
    layout=f.rebar_layout or {}
    bottom=reinforcement_pair(f.h_m,f.cover_mm,tuple(layout.get(k) for k in ("bar_x_mm","bar_z_mm","spacing_x_mm","spacing_z_mm")))
    if bottom:
        d=(bottom["d_x_mm"]+bottom["d_z_mm"])/2000
        rho=math.sqrt(bottom["As_x"]/(1000*bottom["d_x_mm"])*bottom["As_z"]/(1000*bottom["d_z_mm"]))
    else:
        # Geometry reference only. Never produce an EC2 resistance from assumed bars.
        d=(f.h_m*1000-f.cover_mm-24)/1000;rho=None
    if d<=0:return {"status":"NOT_EVALUATED","reason":"Invalid depth"}
    area=f.B_m*f.L_m;pa=len(supports)*f.pedestal_m**2
    gd=f.uls_dead_factor;gw=f.uls_water_factor
    per_ped=gd*w["pedestal_kn"]/len(supports)
    soil=gd*w["soil_kn"]/(area-pa) if area>pa else 0.
    dead=gd*w["pad_kn"]/area+soil-gw*w["water_uplift_kn"]/area
    excl=soil*f.pedestal_m**2
    result={};all_status=[]
    for name in uls:
        c=cases.get(name,{})
        if c.get("soil_contact",{}).get("status")!="EQUILIBRIUM":
            result[name]={"status":"NOT_EVALUATED","reason":"No equilibrated soil contact"};all_status.append("NOT_EVALUATED");continue
        contact=Contact(**c["soil_contact"]);result[name]={}
        for s in supports:
            r=reactions[s.port_id]["ULS_combos"][name]
            x=s.xyz_m[0]-f.center_xz_m[0];z=s.xyz_m[2]-f.center_xz_m[1]
            N=r["Fy_kn"]+per_ped
            Mx=r["Mx_knm"]+r["Fz_kn"]*f.pedestal_h_m
            Mz=r["Mz_knm"]-r["Fx_kn"]*f.pedestal_h_m
            ped={"N_kn":N,"Mx_knm":Mx,"Mz_knm":Mz,"horizontal_kn":math.hypot(r["Fx_kn"],r["Fz_kn"]),
                 "My_knm":r["My_knm"],"status":"NOT_EVALUATED","reason":"Explicit starter layout and code-specific resistance required"}
            starter=layout.get("starter_layout")
            if ec and starter and .8*f.fcu_mpa<=50:
                try:
                    geom=starter_screen(f.pedestal_m*1000,starter,f.fy_mpa,max(-N,0),Mx,Mz)
                    section=biaxial_screen(f.pedestal_m*1000,geom["bar_centres_mm"],starter["diameter_mm"],f.fcu_mpa,f.fy_mpa,N,Mx,Mz,basis="EC2")
                    ped.update(section=section,bar_area_mm2=geom["area_mm2"],
                               status="FAIL" if section["linear_biaxial_ur"]>1 else "REVIEW",
                               reason="EC2 short-section screen, no shear/torsion/links/slenderness/development approval")
                except ValueError as e:ped["reason"]=str(e)
            lines=[]
            offsets=[0.,.25,.5,1.,1.5,2.] if ec else [0.,1.5]
            for mult in offsets:
                a=mult*d
                line=control_line(contact,f.B_m,f.L_m,x,z,f.pedestal_m,d,a,N-excl,Mx,Mz,dead,rounded=ec)
                # Other columns intersecting the control region prevent an isolated punching check.
                overlapping=any(o.id!=s.id and abs(o.xyz_m[0]-s.xyz_m[0])<f.pedestal_m+2*a and
                                abs(o.xyz_m[2]-s.xyz_m[2])<f.pedestal_m+2*a for o in supports)
                line["overlap_reference"]=overlapping
                line["depth_basis"]="mean actual bottom bar depths" if bottom else "provisional depth, no resistance"
                if ec and bottom and not overlapping:
                    line["concrete_screen"]=ec2_concrete_screen(line,.8*f.fcu_mpa,rho,face=mult==0)
                else:
                    line["concrete_screen"]={"status":"NOT_EVALUATED","ur":None,"reason":"Legacy BS resistance kept separate, missing bars or overlapping lines"}
                lines.append(line)
            statuses=[p["concrete_screen"]["status"] for p in lines]+[ped["status"]]
            status="FAIL" if "FAIL" in statuses else "NOT_EVALUATED" if "NOT_EVALUATED" in statuses else "REVIEW"
            result[name][s.id]={"status":status,"pedestal_base":ped,"control_lines":lines}
            all_status.append(status)
    return {"status":"FAIL" if "FAIL" in all_status else "NOT_EVALUATED" if not all_status or "NOT_EVALUATED" in all_status else "REVIEW",
            "code_basis":code,"cases":result,"basis":"Independent signed pressure and control-line mechanics; advisory resistance only, complete code acceptance excluded"}
