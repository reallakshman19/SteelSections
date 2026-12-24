"""Exact linear native moment extrema over explicitly declared unbraced intervals.

Does not infer lateral restraints, extrapolate P-Delta polynomials, reconstruct
missing spans, or use five full-member display stations as segment demands.
"""
import math

def _roots(a,b,c):
    # Stable quadratic roots; derivative of native linear moment polynomial.
    scale=max(abs(a),abs(b),abs(c),1.0)
    a,b,c=a/scale,b/scale,c/scale
    if a==0:return [] if b==0 else [-c/b]
    disc=b*b-4*a*c
    if disc<0:return []
    root=math.sqrt(disc);q=-.5*(b+math.copysign(root,b))
    return [-b/(2*a)] if q==0 else [q/a,c/q]

def collect_ltb_segments(member,combo,rotated,stations):
    if member.model.solution!="Linear" or len(member.sub_members)!=1:
        raise ValueError("Segment-specific LTB recovery currently requires one unsplit linear native member")
    sub=next(iter(member.sub_members.values()))
    if not sub.active.get(combo,True):raise ValueError("Inactive native member in this combination")
    if sub._solved_combo is None or sub._solved_combo.name!=combo:
        sub._segment_member(combo);sub._solved_combo=sub.model.load_combos[combo]
    segments=sub.SegmentsY if rotated else sub.SegmentsZ
    if not segments:raise ValueError("No actual native major moment segments")
    length=member.L()
    if not isinstance(stations,list) or not 2<=len(stations)<=101 or any(type(x) not in (float,int) or not math.isfinite(x) for x in stations) or not math.isclose(stations[0],0,abs_tol=1e-8) or not math.isclose(stations[-1],length,abs_tol=1e-8):
        raise ValueError("Unbraced intervals must explicitly cover the exact member length")
    results=[]
    for start,end in zip(stations,stations[1:]):
        if not (math.isfinite(start) and math.isfinite(end) and end>start):raise ValueError("Invalid explicit unbraced interval")
        candidates=[];parts=[]
        for s in segments:
            low=max(start,s.x1);high=min(end,s.x2)
            if high-low<=1e-10:continue
            L=s.length()
            if L<=0:raise ValueError("Invalid actual native moment segment")
            # Same derivative roots for both native axes (overall sign irrelevant).
            roots=_roots((s.w2-s.w1)/(2*L),s.w1,s.V1)
            xs=[low-s.x1,high-s.x1,*[x for x in roots if low-s.x1<x<high-s.x1]]
            for x in xs:
                value=float(s.moment(x,False))
                if not math.isfinite(value):raise ValueError("Nonfinite actual native moment")
                candidates.append({"x_m":s.x1+x,"moment_knm":value,"native_interval_m":[s.x1,s.x2]})
            parts.append((low,high,s))
        if not candidates or not parts or not math.isclose(parts[0][0],start,abs_tol=1e-8) or not math.isclose(parts[-1][1],end,abs_tol=1e-8) or any(not math.isclose(left[1],right[0],abs_tol=1e-8) for left,right in zip(parts,parts[1:])) or not math.isclose(sum(hi-lo for lo,hi,_ in parts),end-start,rel_tol=1e-8,abs_tol=1e-9):
            raise ValueError("Native moment coverage does not match explicit unbraced interval")
        gov=max(candidates,key=lambda c:abs(c["moment_knm"]));quarters=[]
        for frac in (.25,.5,.75):
            x=start+(end-start)*frac
            vals=[float(s.moment(x-s.x1,False)) for lo,hi,s in parts if lo-1e-10<=x<=hi+1e-10]
            if not vals or any(not math.isfinite(v) for v in vals):raise ValueError("No native moment at exact quarter point")
            # For a discontinuity choose the larger magnitude for conservative Cb.
            val=max(vals,key=abs)
            quarters.append({"x_m":x,"moment_knm":val,"one_sided_moments_knm":vals})
        # Native cut signs are axis-dependent: Mz<0 compresses local +y;
        # My<0 compresses local +z. Property-swapped section y'=-local z,
        # so the same raw negative My compresses section -y', not +y'.
        # Retain raw engine signs rather than silently changing legacy M_major.
        mn=min(candidates,key=lambda c:c["moment_knm"]);mx=max(candidates,key=lambda c:c["moment_knm"])
        tol=1e-8  # numerical zero only, kN m; never used to reduce demand
        signs=[]
        if mn["moment_knm"] < -tol:signs.append("SECTION_MINUS_Y" if rotated else "SECTION_PLUS_Y")
        if mx["moment_knm"] > tol:signs.append("SECTION_PLUS_Y" if rotated else "SECTION_MINUS_Y")
        results.append({"start_m":start,"end_m":end,"peak":gov,"quarters":quarters,
                        "signed_min":mn,"signed_max":mx,"compression_flange_sides":signs,
                        "native_major_axis":"My" if rotated else "Mz",
                        "method":"NATIVE_LINEAR_POLYNOMIAL_EXTREMA_AND_ONE_SIDED_BOUNDARIES"})
    return results
