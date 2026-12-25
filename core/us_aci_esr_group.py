"""R18: exact static ESR-2691 FH II 12 S M8 two-anchor calculation.

A source-qualified product-table screen, not installed or project approval.
Only concentric equal pair, normal-weight, explicit cracked/uncracked service
condition, Condition B, sole perpendicular shear and uplift. No extrapolated
product, torsion, plate force distribution, seismic or supplementary steel.
"""
from __future__ import annotations
import math
from core.us_aci_breakout import SOURCE, SOURCE_SHA
from core.us_aci_base_limits import anchor_interaction
PRODUCT = "ESR2691_FHII12S_M8"
ACI_SHA = "306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e"
TOL = 1e-7


def _number(value, name, *, positive=True):
    if type(value) not in (int, float) or not math.isfinite(value) or (value <= 0 if positive else value < 0):
        raise ValueError(f"Explicit finite {'positive' if positive else 'nonnegative'} {name} required")
    return float(value)


def installation_geometry(*, edge_mm, opposite_edge_mm, side_edge_mm, spacing_mm, thickness_mm):
    """Report Table 4: coupled minima, not independent edge/spacing checks."""
    c, o, side, s, h = (_number(v, k) for v, k in ((edge_mm, 'near edge'), (opposite_edge_mm, 'opposite edge'),
                       (side_edge_mm, 'side edge'), (spacing_mm, 'spacing'), (thickness_mm, 'host thickness')))
    min_edge = min(c, o, side)
    smin = 60.0 if min_edge >= 100 else 120.0 - 1.5 * (min_edge - 60.0)
    if min_edge < 60 - TOL or h < 120 - TOL or s < smin - TOL:
        raise ValueError(f"Outside ESR2691 Table 4 minimum thickness / coupled edge-spacing installation geometry: actual min edge {min_edge:.6g} mm, spacing {s:.6g} mm, required spacing {smin:.6g} mm, thickness {h:.6g} mm (minimum 120 mm)")
    return {"minimum_actual_edge_mm": min_edge, "minimum_product_edge_mm": 60.0, "minimum_required_spacing_mm": smin,
            "actual_spacing_mm": s, "minimum_product_thickness_mm": 120.0, "actual_thickness_mm": h,
            "status": "REVIEW_GEOMETRY_WITHIN_PRODUCT_SCOPE", "clause": "ACI 17.9 / ESR2691 4.1.9 Table 4"}


def source_product_screen(*, product_id, fc_mpa, geometry, cracked_state, tension_kn, shear_kn=None,
                          confirmed_equal_participation, confirmed_condition_b, source_reference):
    """Independent factored strengths and concurrent interaction for the same pair.

    shear_kn=None is a tension-only path; do not imply simultaneous shear
    resistance. The report explicitly dispenses with numerical pullout for this
    product, so the status is source-specific rather than an invented strength.
    """
    if product_id != PRODUCT or confirmed_equal_participation is not True or confirmed_condition_b is not True:
        raise ValueError("Explicit exact FH II 12 S M8 product, equal participation and Condition B normal-weight source required")
    if not isinstance(source_reference, str) or not source_reference.strip():
        raise ValueError("Explicit product, concrete condition and load-path source required")
    if cracked_state not in ("CRACKED", "UNCRACKED"):
        raise ValueError("Explicit cracked or verified uncracked service condition required")
    fc = _number(fc_mpa, 'concrete cylinder strength')
    if not 17.2 <= fc <= 55.2:
        raise ValueError("Outside pinned ESR2691 concrete cylinder strength range 17.2–55.2 MPa; no extrapolation")
    if not isinstance(geometry, dict):
        raise ValueError("Actual independent host geometry required")
    install = installation_geometry(**{k: geometry.get(k) for k in ('edge_mm','opposite_edge_mm','side_edge_mm','spacing_mm','thickness_mm')})
    c, o, side, s, h = (float(geometry[k]) for k in ('edge_mm','opposite_edge_mm','side_edge_mm','spacing_mm','thickness_mm'))
    # Overlapping parallel pair, only one potentially clipped free edge;
    # other edges do not influence the tension projection.
    if s >= 180 or min(o, side) < 90 - TOL:
        raise ValueError("Outside overlapping two-anchor tension projection with other remote edges")
    nt = _number(tension_kn, 'tensile action', positive=False)
    v = None if shear_kn is None else _number(shear_kn, 'perpendicular shear action', positive=False)
    hef = 60.0; da = 12.0; le = 24.0; cac = 155.0
    edge_t = min(1.0, .7 + .3 * c / (1.5 * hef))
    # Report table, not the rounded 7.0 used in the published example.
    k = 7.1 if cracked_state == 'CRACKED' else 11.3
    psi_split = 1.0 if cracked_state == 'CRACKED' else min(1.0, max(install['minimum_actual_edge_mm']/cac, 1.5*hef/cac))
    area0 = 9 * hef**2
    area = (1.5*hef + min(c, 1.5*hef)) * (3*hef + s)
    nb = k * math.sqrt(fc) * hef**1.5 / 1000
    ncb = area / area0 * edge_t * psi_split * nb
    def row(kind, clause, demand, nominal, phi, steps):
        cap = nominal * phi
        if not math.isfinite(cap) or cap <= 0:
            raise ValueError('Invalid source-specific resistance')
        ur = demand/cap
        return {"kind":kind,"clause":clause,"status":"FAIL" if ur>1 else "REVIEW", "demand_kn":demand,
                "nominal_kn":nominal,"phi":phi,"available_kn":cap,"ur":ur,"steps":steps,
                "source_pdf_sha256":SOURCE_SHA,"reference":SOURCE,"source_reference":source_reference,"engineering_qualified":False}
    ts = {"projected_area_mm2":area,"single_projected_area_mm2":area0,"basic_kn":nb,"k_table3":k,
          "edge_factor":edge_t,"cracking_factor":1.0,"splitting_factor":psi_split,"critical_edge_mm":cac,
          "minimum_actual_edge_mm":install['minimum_actual_edge_mm'],"eccentricity_factor":1.0}
    rows = {"TENSION_BREAKOUT":row('TENSION_BREAKOUT','17.6.2 / ESR2691 4.1.3 and 4.1.4',nt,ncb,.65,ts),
            "STEEL_TENSION":row('STEEL_TENSION','17.6.1.2 / ESR2691 Table 3',nt,58.,.75,{"anchor_count":2,"per_anchor_kn":29.}),
            "PULLOUT":{"status":"NOT_APPLICABLE_SOURCE_PRODUCT", "ur":None,"available_kn":None,
                       "clause":"17.6.3 / ESR2691 4.1.5 and Table 3", "reason":"Pinned FH II product report excludes pullout from the governing calculation in this verified product scope; no numerical resistance is supplied or inferred."},
            "SPLITTING":{"status":"REVIEW_GEOMETRY_AND_BREAKOUT_FACTOR", "ur":None,"clause":"17.9 / 17.6.2.6 / ESR2691 4.1.4 and 4.1.9", "steps":{**install,'splitting_factor':psi_split,'critical_edge_mm':cac},"reason":"Installation geometry checked and applicable splitting factor included in tension breakout; not a separate design capacity."}}
    n_id = min(('TENSION_BREAKOUT','STEEL_TENSION'),key=lambda x: rows[x]['available_kn']); cn=rows[n_id]['available_kn']
    v_id=None;cv=None;interaction=None
    if v is not None:
        if s >= 3*c or min(h,side,o) < 1.5*c - TOL:
            raise ValueError("Outside overlapping perpendicular shear group projection with adequate slab thickness and remote edges")
        av0=4.5*c*c;av=1.5*c*(3*c+s)
        base=math.sqrt(fc)*c**1.5/1000
        va=.6*(le/da)**.2*math.sqrt(da)*base;vb=3.7*base
        psi_v=1.0 if cracked_state=='CRACKED' else 1.4
        vc=av/av0*min(va,vb)*psi_v
        rows.update(SHEAR_BREAKOUT=row('SHEAR_BREAKOUT','17.7.2 / ESR2691 4.1.7',v,vc,.70,{"projected_area_mm2":av,"single_projected_area_mm2":av0,"basic_a_kn":va,"basic_b_kn":vb,"cracking_factor":psi_v,"edge_factor":1.0,"thickness_factor":1.0,"eccentricity_factor":1.0}),
                    STEEL_SHEAR=row('STEEL_SHEAR','17.7.1.2 / ESR2691 Table 3',v,66.,.65,{"anchor_count":2,"per_anchor_kn":33.}),
                    PRYOUT=row('PRYOUT','17.7.3.1b / ESR2691 4.1.8',v,ncb,.70,{"kcp":1.0,"nominal_tension_breakout_kn":ncb}))
        v_id=min(('SHEAR_BREAKOUT','STEEL_SHEAR','PRYOUT'),key=lambda x: rows[x]['available_kn']);cv=rows[v_id]['available_kn']
        interaction=anchor_interaction(tension_kn=nt,shear_kn=v,tension_available_kn=cn,shear_available_kn=cv,confirmed=True)
        interaction.update(tension_governing=n_id,shear_governing=v_id)
    gov=max([r['ur'] for r in rows.values() if r.get('ur') is not None]+([interaction['ur']] if interaction else []))
    return {"status":"FAIL" if gov>1 else "REVIEW_INCOMPLETE", "engineering_qualified":False, "overall_anchor_status":"NOT_EVALUATED", "gov_ur":gov,
            "tension_available_kn":cn,"shear_available_kn":cv,"tension_governing":n_id,"shear_governing":v_id,"tension_kn":nt,"shear_kn":v,
            "limit_states":rows,"interaction":interaction,"geometry":dict(geometry),"product_id":PRODUCT,"cracked_state":cracked_state,"source_pdf_sha256":SOURCE_SHA,"aci_source_sha256":ACI_SHA,
            "source_correction_status":"ACI_318M_19_SI_ERRATA_NOT_RECEIVED", "scope":"Static concentric equal two-anchor group, pinned ESR product table, Condition B; no installed qualification, plate/load distribution, seismic, source adoption or full approval.",
            "source_discrepancy":"Table 3 kcr=7.1; Figure 5 uses 7.0 (rounded). Table 3 selected explicitly; Figure 7 shear steel computed from 2×33, not the printed 68 multiplier."}
