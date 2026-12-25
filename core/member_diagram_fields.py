"""Recover actual linear native beam-segment fields, not fitted display samples.

A segment uses normalized t=(x-start)/length, increasing from member i to j.
Shear/axial degree <=2, bending <=3, transverse displacement <=5.
PyNite 3.3 BeamSegY and BeamSegZ have different local bending/displacement signs.
Do not infer continuous P-Delta force recovery from linear polynomials.
"""
from __future__ import annotations
import math

COMPONENTS=("N_compression_kn","Vy_kn","Vz_kn","T_knm","M_major_knm","M_minor_knm")
DISPLACEMENTS=("dx_mm","dy_mm","dz_mm")

def poly_value(c,t):
    out=0.
    for a in reversed(c):out=out*t+a
    return out

def _clean(c):
    c=[float(a) for a in c]
    if not all(map(math.isfinite,c)):raise ValueError("Non-finite native segment coefficient")
    while len(c)>1 and c[-1]==0:c.pop()
    return c

def _neg(c):return [-v for v in c]

def _linear_coefficients(z,y,x,L,rotated):
    # Normalized t coefficients evaluated from the native 3.3 segment equations.
    def shear(s):return _clean([s.V1,s.w1*L,(s.w2-s.w1)*L/2])
    def bending(s,sgn):return _clean([sgn*s.M1,-s.V1*L,-s.w1*L**2/2,-(s.w2-s.w1)*L**2/6])
    vy,vz=shear(z),shear(y);mz,my=bending(z,1),bending(y,-1)
    n=_clean([z.P1,z.p1*L,(z.p2-z.p1)*L/2])
    axial=_clean([1000*z.delta_x1,-1000*z.P1*L/z.EA,-1000*z.p1*L**2/(2*z.EA),-1000*(z.p2-z.p1)*L**2/(6*z.EA)])
    def translation(s,sgn):
        return _clean([1000*s.delta1,1000*sgn*s.theta1*L,-1000*sgn*s.M1*L**2/(2*s.EI),
                       1000*s.V1*L**3/(6*s.EI),1000*s.w1*L**4/(24*s.EI),1000*(s.w2-s.w1)*L**4/(120*s.EI)])
    return ([n,_neg(vz) if rotated else vy,vy if rotated else vz,_clean([x.T1]),my if rotated else mz,_neg(mz) if rotated else my],
            [axial,translation(z,1),translation(y,-1)])

def recover_member_diagram_fields(member,combo,rotated=False):
    if member.model.solution!="Linear":
        return {"status":"NOT_EVALUATED","reason":"Continuous native linear force/displacement field is not qualified for this analysis method.","segments":[]}
    segments=[];offset=0.
    try:
        for sub in member.sub_members.values():
            if not sub.active[combo]:raise ValueError("Inactive member interval")
            if sub._solved_combo is None or sub._solved_combo.name!=combo:
                sub._segment_member(combo);sub._solved_combo=sub.model.load_combos[combo]
            z,y,x=sub.SegmentsZ,sub.SegmentsY,sub.SegmentsX
            if not z or len(z)!=len(y) or len(z)!=len(x):raise ValueError("Unaligned native segment lists")
            for sz,sy,sx in zip(z,y,x):
                if any(not math.isclose(a,b,rel_tol=0.,abs_tol=1e-10) for a,b in [(sz.x1,sy.x1),(sz.x2,sy.x2),(sz.x1,sx.x1),(sz.x2,sx.x2)]):raise ValueError("Unaligned signed load boundaries")
                L=float(sz.length())
                if L<=0:raise ValueError("Invalid native interval")
                f,d=_linear_coefficients(sz,sy,sx,L,rotated)
                # Independent direct native-method evaluations confirm the extraction
                # (especially the local y/z signs and one-sided endpoint values).
                for t in (0.,.371,1.):
                    station=t*L;vy=sz.shear(station);vz=sy.shear(station);my=sy.moment(station);mz=sz.moment(station)
                    actual=[sz.axial(station),-vz if rotated else vy,vy if rotated else vz,sx.torsion(),my if rotated else mz,-mz if rotated else my,1000*sz.axial_deflection(station),1000*sz.deflection(station),1000*sy.deflection(station)]
                    if not all(math.isclose(poly_value(c,t),a,rel_tol=1e-9,abs_tol=1e-8) for c,a in zip(f+d,actual)):raise ValueError("Native coefficient recovery mismatch")
                segments.append({"x0_m":float(offset+sz.x1),"x1_m":float(offset+sz.x2),"f":f,"d":d})
            offset+=sub.L()
        if not segments or not math.isclose(offset,member.L(),rel_tol=1e-9,abs_tol=1e-10):raise ValueError("Member coverage incomplete")
        if not math.isclose(segments[0]["x0_m"],0.,abs_tol=1e-10) or not math.isclose(segments[-1]["x1_m"],offset,abs_tol=1e-10) or any(not math.isclose(a["x1_m"],b["x0_m"],abs_tol=1e-10) for a,b in zip(segments,segments[1:])):raise ValueError("Missing native interval")
        return {"status":"CONTINUOUS_LINEAR","segments":segments}
    except (ValueError,ArithmeticError,TypeError,KeyError,AttributeError) as exc:
        return {"status":"NOT_EVALUATED","reason":str(exc),"segments":[]}


MAX_AUTO_MEMBER_CASES=12000
MAX_NATIVE_INTERVALS=24000
MAX_EXPLICIT_MEMBERS=32

def plan_diagram_recovery(member_ids,case_count,selected=None):
    """Presentation recovery budget only; never restrict the FEA solve."""
    ids=list(member_ids)
    selected=[] if selected is None else selected
    if not isinstance(selected,list) or len(selected)>MAX_EXPLICIT_MEMBERS or any(not isinstance(x,str) or x not in ids for x in selected) or len(set(selected))!=len(selected):
        raise ValueError("Select at most 32 distinct actual members for native diagram review.")
    eligible=set(ids if len(ids)*case_count<=MAX_AUTO_MEMBER_CASES else selected)
    return eligible,{"policy":"ALL_WITHIN_BUDGET" if len(eligible)==len(ids) else "SELECTED_ONLY_LARGE_MODEL",
                     "model_members":len(ids),"named_cases":case_count,"requested_member_ids":selected,
                     "max_auto_member_cases":MAX_AUTO_MEMBER_CASES,"max_native_intervals":MAX_NATIVE_INTERVALS}
