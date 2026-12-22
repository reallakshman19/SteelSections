"""Thin-wall sectorial geometry and Vlasov fixed-free uniform torque reference.

Geometry omits roots/fillets; compare with tabulated Cw for rolled shapes.
For a uniform end torque, one end fixed in twist and warping and the other
free to warp, |B(0)|=|T| a tanh(L/a). Not a universal frame boundary solution.
"""
import math
import numpy as np

def sectorial_properties(sec):
    D,B,t,T=sec.D,sec.B,sec.t,sec.T
    h=D-T
    if sec.section_type in {"UB","UC"}:
        # Midline I with four flange branches; sectorial origin at web centre.
        paths=[((0,-h/2),(0,h/2),t,0.)]
        for y in (-h/2,h/2):
            for x in (-B/2,B/2):paths.append(((0,y),(x,y),T,0.))
    elif sec.section_type=="PFC":
        b=B-t/2
        paths=[((0,-h/2),(0,h/2),t,0.)]
        for y in (-h/2,h/2):paths.append(((0,y),(b,y),T,0.))
    else:return None
    rows=[];weights=[];ends=[]
    for (x,y),(u,v),th,w0 in paths:
        delta=x*v-y*u
        for s,w in ((.5-math.sqrt(.6)/2,5/18),(.5,4/9),(.5+math.sqrt(.6)/2,5/18)):
            rows.append((1,x+s*(u-x),y+s*(v-y),w0+s*delta))
            weights.append(w*th*math.hypot(u-x,v-y))
        ends.extend(((1,x,y,w0),(1,u,v,w0+delta)))
    rows=np.asarray(rows);weights=np.asarray(weights)
    base=rows[:,:3];coeff=np.linalg.solve(base.T@(weights[:,None]*base),base.T@(weights*rows[:,3]))
    omega=rows[:,3]-base@coeff
    end=np.asarray(ends);edge=end[:,3]-end[:,:3]@coeff
    cx,cy=np.average(rows[:,1:3],axis=0,weights=weights)
    return {"Cw_m6":float(np.dot(weights,omega**2)),"omega_max_m2":float(max(abs(edge))),
            "shear_center_x_from_centroid_m":float(coeff[2]-cx),
            "shear_center_y_from_centroid_m":float(-coeff[1]-cy),
            "basis":"sharp thin-wall midline, principal sectorial coordinate; x from web midline toward channel tips"}

def fixed_free_warping(sec,T_knm,L,E_mpa,G_mpa):
    geom=sectorial_properties(sec)
    if geom is None:return None
    if min(L,E_mpa,G_mpa,sec.J)<=0:raise ValueError("Positive torsion reference dimensions required")
    Cw=geom["Cw_m6"];a=math.sqrt(E_mpa*Cw/(G_mpa*sec.J))
    bimoment=abs(T_knm)*a*math.tanh(L/a)
    sigma=bimoment*geom["omega_max_m2"]/Cw/1000
    twist=abs(T_knm)/(1000*G_mpa*sec.J)*(L-a*math.tanh(L/a))
    return {**geom,"a_m":a,"root_bimoment_knm2":bimoment,"root_sigma_mpa":sigma,
            "tip_twist_rad":twist,"free_warping_st_venant_tip_twist_rad":abs(T_knm)*L/(1000*G_mpa*sec.J),
            "boundary":"fixed twist and warping at root; uniform torque at free-warping tip"}
