"""ACI 318M-19 bounded bearing and concurrent anchor interaction, not full design.

Bearing: square fully contacting plate on explicit prismatic concrete host.
Interaction: only project-reviewed governing factored anchor/group capacities,
not independently derived or inferred from partial isolated product checks.
"""
import math

def _p(x):
    if type(x) not in (float,int) or not math.isfinite(x) or x<=0:raise ValueError("Explicit positive finite input required")
    return float(x)

def _nn(x):
    if type(x) not in (float,int) or not math.isfinite(x) or x<0:raise ValueError("Explicit finite nonnegative demand required")
    return float(x)

def concrete_bearing(*,side_mm,host_distances_mm,host_depth_mm,fc_mpa,demand_kn,confirmed):
    """ACI 22.8.3.2/Table 22.8.3.2; ACI 21.2.1 bearing phi=0.65.

    Four centre-to-host edge distances (negative X, positive X, negative Z,
    positive Z) and depth represent actual independent vertical-sided prism.
    A square loaded plate permits a geometrically similar 1:2 frustum.
    """
    if confirmed is not True:raise ValueError("Explicit full uniformly contacting concentric square loaded area required")
    b,h,fc=map(_p,(side_mm,host_depth_mm,fc_mpa));p=_nn(demand_kn)
    if not isinstance(host_distances_mm,list) or len(host_distances_mm)!=4:raise ValueError("Four actual concrete edge distances from plate centre required")
    ds=list(map(_p,host_distances_mm))
    if min(ds)<b/2-1e-8:raise ValueError("Loaded plate extends outside actual concrete host")
    lower_side=min(2*min(ds),b+4*h);A1=b*b;A2=lower_side*lower_side
    factor=min(2.,max(1.,math.sqrt(A2/A1)))
    nominal=.85*fc*A1*factor/1000;avail=.65*nominal
    return {"clause":"22.8.3.1 / Table 22.8.3.2 / Table 21.2.1","status":"FAIL" if p>avail else "REVIEW",
            "method":"LRFD","demand_kn":p,"available_kn":avail,"ur":p/avail,"nominal_kn":nominal,
            "steps":{"A1_mm2":A1,"A2_mm2":A2,"frustum_base_side_mm":lower_side,"enhancement":factor,"phi":.65},
            "scope":"Isolated concentric full-contact square bearing area on independent prism; no steel plate bending, grout, anchors, punching, foundation/soil or eccentric contact qualification.","engineering_qualified":False}

def anchor_interaction(*,tension_kn,shear_kn,tension_available_kn,shear_available_kn,confirmed):
    if confirmed is not True:raise ValueError("Project-reviewed governing factored tension/shear strengths of the same group, all applicable limit states, required")
    n,v=_nn(tension_kn),_nn(shear_kn);cn,cv=_p(tension_available_kn),_p(shear_available_kn)
    rn,rv=n/cn,v/cv
    # Treat few-ULP roundoff at the exact 0.2 branch boundary as equality.
    # This is a floating-point guard, not a design tolerance.
    exempt=rn<=.2 or rv<=.2 or math.isclose(rn,.2,rel_tol=0.,abs_tol=4*math.ulp(.2)) or math.isclose(rv,.2,rel_tol=0.,abs_tol=4*math.ulp(.2))
    pair=None if exempt else (rn+rv)/1.2
    ur=max(rn,rv,pair or 0.)
    return {"clause":"17.8.1 / 17.8.2 / 17.8.3","status":"FAIL" if ur>1 else "REVIEW","method":"LRFD","ur":ur,
            "steps":{"tension_ratio":rn,"shear_ratio":rv,"interaction_sum":rn+rv,"interaction_normalized":pair,"individual_bound":max(rn,rv)},
            "branch":"INTERACTION_EXEMPT" if exempt else "TRILINEAR_COMBINED",
            "scope":"ACI 17.8 interaction arithmetic only using explicit project-reviewed governing factored capacities for same group and concurrent case; no independent resistance, product, anchorage, seismic or load distribution qualification.","engineering_qualified":False}
