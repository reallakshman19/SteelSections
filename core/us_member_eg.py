"""Bounded AISC 360-22 E3 and G2/G6 numerical checks, not code certification."""
import math
from core.us_code_basis import SOURCE

def positive(*numbers):
    return all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in numbers)

def demand_ok(demand,method,confirmed):
    if type(demand) not in (float,int) or not math.isfinite(demand) or demand<0 or method not in ("LRFD","ASD") or confirmed is not True:
        raise ValueError("Explicit scope confirmation, nonnegative demand and LRFD/ASD method required")

def e3_flexural_compression(*,fy_mpa,e_mpa,ag_mm2,rx_mm,ry_mm,lx_eff_mm,ly_eff_mm,flange_ratio,web_ratio,demand_kn,method,confirmed):
    demand_ok(demand_kn,method,confirmed)
    if not positive(fy_mpa,e_mpa,ag_mm2,rx_mm,ry_mm,lx_eff_mm,ly_eff_mm,flange_ratio,web_ratio) or e_mpa<=fy_mpa:
        raise ValueError("Explicit positive material, section, effective axis lengths and width/thickness ratios required")
    root=math.sqrt(e_mpa/fy_mpa);limits=[.56*root,1.49*root]
    if flange_ratio>limits[0] or web_ratio>limits[1]:
        raise ValueError("Slender flange/web: E7 is outside this hot-rolled I-section E3 screen")
    rows={}
    for axis,length,radius in [('x',lx_eff_mm,rx_mm),('y',ly_eff_mm,ry_mm)]:
        slender=length/radius;fe=math.pi**2*e_mpa/slender**2
        fn=.658**(fy_mpa/fe)*fy_mpa if fy_mpa/fe<=2.25 else .877*fe
        pn=fn*ag_mm2/1000
        rows[axis]={"slenderness":slender,"fe_mpa":fe,"fn_mpa":fn,"nominal_kn":pn,"regime":"INELASTIC_FLEXURAL" if fy_mpa/fe<=2.25 else "ELASTIC_FLEXURAL"}
    axis=min(rows,key=lambda x:rows[x]["nominal_kn"]);nom=rows[axis]["nominal_kn"]
    cap=nom*.9 if method=="LRFD" else nom/1.67
    return {"code":"AISC 360-22","method":method,"clauses":["B4.1a","E3-1","E3-2","E3-3","E3-4"],"scope":"Flexural buckling only, rolled symmetric non-slender I-section. Effective lengths are inputs; E4 torsional/flexural-torsional buckling, Chapter C stability and interaction not evaluated.","engineering_qualified":False,"axes":rows,"governing_axis":axis,"flange_limit":limits[0],"web_limit":limits[1],"phi":.9,"omega":1.67,"nominal_kn":nom,"available_kn":cap,"demand_kn":demand_kn,"ur":demand_kn/cap,"status":"FAIL" if demand_kn>cap else "REVIEW","reference":SOURCE}

def g21_g6_yielding_shear(*,fy_mpa,e_mpa,depth_or_flange_width_mm,thickness_mm,mode,demand_kn,method,confirmed,clear_web_ratio=None,clear_web_reference=None):
    demand_ok(demand_kn,method,confirmed)
    if not positive(fy_mpa,e_mpa,depth_or_flange_width_mm,thickness_mm) or e_mpa<=fy_mpa:
        raise ValueError("Explicit positive material and physical section dimensions required")
    d=depth_or_flange_width_mm;t=thickness_mm
    if d<=t:raise ValueError("Invalid section thickness")
    evidence={}
    if mode in ("W_MAJOR_G2_1A","W_MAJOR_G2_1B_CV1","CHANNEL_MAJOR_CV1","CHANNEL_MAJOR_G2_1B"):
        gross=d/t
        if clear_web_ratio is None:
            if clear_web_reference:raise ValueError("Clear web reference requires a numerical ratio")
            ratio=gross;source="CONSERVATIVE_GROSS_DEPTH_UPPER_BOUND"
        else:
            if not positive(clear_web_ratio) or clear_web_ratio>gross or not isinstance(clear_web_reference,str) or not clear_web_reference.strip():
                raise ValueError("Provide a positive source-linked clear web h/tw no greater than gross d/tw")
            ratio=clear_web_ratio;source="EXPLICIT_SOURCE_LINKED_CLEAR_WEB_RATIO"
        limit_a=2.24*math.sqrt(e_mpa/fy_mpa)
        limit_b=1.10*math.sqrt(5.34*e_mpa/fy_mpa)
        evidence={"web_ratio":ratio,"web_ratio_basis":source,"clear_web_reference":clear_web_reference,"gross_depth_ratio":gross,"g21a_limit":limit_a,"g21b_cv1_limit":limit_b}
        if mode=="W_MAJOR_G2_1A":
            if ratio>limit_a:raise ValueError("G2.1(a) clear-web limit exceeded or not established; supply verified h/tw or evaluate applicable G2.1(b) branch")
            area=d*t;phi,omega=1.0,1.5;clause="G2.1(a)";basis="Rolled I-shape G2.1(a) clear-web condition established, no holes or stiffener effects"
        else:
            if mode=="W_MAJOR_G2_1B_CV1" and (clear_web_ratio is None or ratio<=limit_a):
                raise ValueError("G2.1(b) rolled-I branch requires explicit clear web h/tw above G2.1(a) limit")
            if ratio>limit_b and (mode!="CHANNEL_MAJOR_G2_1B" or clear_web_ratio is None):raise ValueError("Unstiffened Cv1=1 not established; an exact source clear web is required for channel buckling branch")
            area=d*t;phi,omega=.9,1.67;clause="G2.1(b)";basis="Unstiffened clear-web shear; kv=5.34"
    elif mode=="W_MINOR_G6":
        if clear_web_ratio is not None or clear_web_reference:raise ValueError("Clear web ratio does not apply to minor-axis flange shear")
        ratio=d/(2*t);limit=1.1*math.sqrt(1.2*e_mpa/fy_mpa)
        if ratio>limit:raise ValueError("Minor-axis Cv2=1 branch not qualified")
        evidence={"flange_ratio":ratio,"cv2_limit":limit}
        area=2*d*t;phi,omega=.9,1.67;clause="G6-1";basis="Doubly symmetric two-flange weak-axis shear, Cv2=1, no other shear mode combined"
    else:raise ValueError("Unsupported shear mode")
    cv=min(1.,limit_b/ratio) if mode=="CHANNEL_MAJOR_G2_1B" else 1.0
    nom=.6*fy_mpa*area*cv/1000;cap=nom*phi if method=="LRFD" else nom/omega
    return {"code":"AISC 360-22","method":method,"clauses":[clause],"scope":basis+"; no joint, interaction, web openings or postbuckling strength evaluated","engineering_qualified":False,"mode":mode,**evidence,"shear_area_mm2":area,"cv":cv,"phi":phi,"omega":omega,"nominal_kn":nom,"available_kn":cap,"demand_kn":demand_kn,"ur":demand_kn/cap,"status":"FAIL" if demand_kn>cap else "REVIEW","reference":SOURCE}

# Owner-authorized AISC 360-22 first-printing and both errata verified
# against existing source custody hashes. B4.1a cases 1/5 and B4.1b cases
# 10/15; E3, E4(a), E7.1; no relevant changes in Jan 2025/Sep 2026 errata.
# Formula review does not establish applicability or overall design compliance.
W_COMPRESSION_REFERENCES = {
    "normative": "https://www.aisc.org/aisc/publications/current-standards/aisc-360/",
    "errata": "https://www.aisc.org/aisc/publications/revisions-and-errata/",
    "locators": "AISC 360-22 16.1-19–23, 39–41, 48–49; B4.1a cases 1/5, B4.1b cases 10/15, E3, E4-2, E7-1–5 and Table E7.1",
    "source_sha256": "c729ca85fe1d196177dd002631c009a12d80023e79ad3b3ba7c7fb353a6f744a",
    "errata_2025_sha256": "b2c8a9db622f583ebff013be1d1b4ffd3b992f7c7344d6cb815991ed400a1be6",
    "errata_2026_sha256": "d53ff5cc753cfcf6af70fd10355895b0120074527946f997084482fb626732e6",
    "edition_comparison": "https://www.aisc.org/media/myzl4doa/2022-to-2016-spec-comparison.pdf",
    "benchmark": "https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2025.0.1/Help/en/topics/Verification/Design%20Steel%20AISC%20360/v-stpst_AISC_360_22_W_Section_Classification.html",
}

W_COMPRESSION_2016_REFERENCES={
    "normative":"https://www.aisc.org/globalassets/aisc/publications/standards/a360-16-spec-and-commentary_march-2021.pdf",
    "publisher_tables":"https://www.aisc.org/globalassets/aisc/publications/standards/a360-16w-rev-june-2019.pdf#page=75",
    "publisher_e3":"https://www.aisc.org/globalassets/aisc/publications/standards/a360-16-spec-and-commentary.pdf#page=91",
    "publisher_e4":"https://www.aisc.org/globalassets/aisc/publications/standards/a360-16w-rev-june-2019.pdf#page=94",
    "locators":"AISC 360-16 B4.1a cases 1/5, B4.1b cases 10/15, E1, E2, E3-1–4 and E4-1/2; printed pp.16.1-17–19,33–36",
    "custody":"Publisher indexed clauses checked; full source bytes and adopted print/errata not independently retained.",
    "benchmark":"https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v18/en/GUID-5B3454F6-B126-E354-4934-09173F13E4C5.html",
}

def w_axial_compression(*,fy_mpa,e_mpa,g_mpa,geometry,clear_web_ratio,cw_mm6,
                        lx_eff_mm,ly_eff_mm,lz_eff_mm,demand_kn,method,confirmed,edition="360-22"):
    """Rolled doubly symmetric W only, centroidal compression, declared centered restraints."""
    demand_ok(demand_kn,method,confirmed)
    if edition not in ("360-16","360-22"):raise ValueError("Explicit supported AISC W comparison edition required")
    bf,tf,d,tw,ag,rx,ry,ix,iy,j=(geometry[k] for k in
        ("bf_mm","tf_mm","d_mm","tw_mm","ag_mm2","rx_mm","ry_mm","ix_mm4","iy_mm4","j_mm4"))
    if not positive(fy_mpa,e_mpa,g_mpa,bf,tf,d,tw,ag,rx,ry,ix,iy,j,cw_mm6,
                    lx_eff_mm,ly_eff_mm,lz_eff_mm,clear_web_ratio) or not (fy_mpa<e_mpa and g_mpa<e_mpa):
        raise ValueError("Positive explicit W geometry, Fy/E/G, clear web, Cw and all three effective lengths required")
    h=clear_web_ratio*tw
    if not (bf>tw and d>2*tf and h<=d-2*tf+1e-8 and rx>=ry and ix>=iy):
        raise ValueError("Invalid doubly symmetric rolled W dimensions or principal axes")
    # Catalogue rounding is allowed, but an arbitrary area/inertia/radius mismatch is not.
    if (abs(rx*rx*ag/ix-1)>.02 or abs(ry*ry*ag/iy-1)>.02
            or abs((2*bf*tf+(d-2*tf)*tw)/ag-1)>.08):
        raise ValueError("Gross area, radii and inertias are inconsistent with source rolled W geometry")
    root=math.sqrt(e_mpa/fy_mpa)
    def classify(r,p,l):
        return {"ratio":r,"compact_limit":p,"slender_limit":l,"class":
                "COMPACT" if r<=p else "NONCOMPACT" if r<=l else "SLENDER"}
    def axial_class(r,l):
        return {"ratio":r,"slender_limit":l,"class":"NONSLENDER" if r<=l else "SLENDER"}
    flange=bf/(2*tf);web=h/tw
    classes={"compression_flange":axial_class(flange,.56*root),
             "compression_web":axial_class(web,1.49*root),
             "flexure_flange":classify(flange,.38*root,root),
             "flexure_web":classify(web,3.76*root,5.70*root)}
    if edition=="360-16" and any(classes[k]["class"]=="SLENDER" for k in ("compression_flange","compression_web")):
        raise ValueError("AISC 360-16 scoped E3/E4 requires nonslender elements; 2016 E7 not evaluated")
    def effective(width,t,count,lr,c1,fn):
        ratio=width/t;threshold=lr*math.sqrt(fy_mpa/fn)
        # Exact E7-4 expression avoids a discontinuity from rounding c2.
        c2=2/(1+math.sqrt(1-4*c1))
        fel=(c2*lr/ratio)**2*fy_mpa
        q=math.sqrt(fel/fn)
        be=width if ratio<=threshold else width*min(1,(1-c1*q)*q)
        if not 0<be<=width:raise ValueError("Effective width outside physical bounds")
        return {"width_mm":width,"effective_width_mm":be,"thickness_mm":t,"count":count,
                "lambda":ratio,"lambda_r":lr,"full_width_limit":threshold,"c1":c1,"c2":c2,
                "fel_mpa":fel,"area_reduction_mm2":count*(width-be)*t}
    modes={}
    for name,fe in (("FLEXURAL_X",math.pi**2*e_mpa/(lx_eff_mm/rx)**2),
                    ("FLEXURAL_Y",math.pi**2*e_mpa/(ly_eff_mm/ry)**2),
                    ("TORSIONAL_Z",(math.pi**2*e_mpa*cw_mm6/lz_eff_mm**2+g_mpa*j)/(ix+iy))):
        fn=.658**(fy_mpa/fe)*fy_mpa if fy_mpa/fe<=2.25 else .877*fe
        if edition=="360-16":
            # Independent 2016 E3-1/E4-1 gross-section branch: no E7 width equation.
            pn=fn*ag/1000
            modes[name]={"fe_mpa":fe,"fn_mpa":fn,"fcr_mpa":fn,"effective_area_mm2":ag,
                         "area_basis":"GROSS_NONSLENDER_2016_E3_E4","nominal_kn":pn,"lrfd_kn":.9*pn,"asd_kn":pn/1.67}
            continue
        flange_row=effective(bf/2,tf,4,.56*root,.22,fn)
        web_row=effective(h,tw,1,1.49*root,.18,fn)
        ae=ag-flange_row["area_reduction_mm2"]-web_row["area_reduction_mm2"]
        if not 0<ae<=ag:raise ValueError("Effective section area outside physical bounds")
        pn=fn*ae/1000
        modes[name]={"fe_mpa":fe,"fn_mpa":fn,"effective_area_mm2":ae,"flange":flange_row,"web":web_row,
                     "nominal_kn":pn,"lrfd_kn":.9*pn,"asd_kn":pn/1.67}
    gov=min(modes,key=lambda key:modes[key]["nominal_kn"])
    row=modes[gov];cap=row["lrfd_kn" if method=="LRFD" else "asd_kn"]
    ur=demand_kn/cap
    if edition=="360-16":
        return {"code":"AISC 360-16 (bounded nonslender comparison)","edition":edition,"method":method,
                "classification":classes,"modes":modes,"governing_mode":gov,"nominal_kn":row["nominal_kn"],
                "available_kn":cap,"demand_kn":demand_kn,"ur":ur,"phi":.9,"omega":1.67,
                "engineering_qualified":False,"status":"FAIL" if ur>1 else "REVIEW",
                "scope":"AISC 360-16 E3/E4-2 nonslender rolled doubly symmetric W only; three source-declared effective lengths are not actual physical bracing. Equilibrated first-order axial demand comparison only, no 2016 E7, flexure, combined design, Chapter C, project code adoption or warping FEA. Separate physical frame stability remains authoritative.",
                "references":W_COMPRESSION_2016_REFERENCES}
    # H1 is only a scalar pure-axial illustration, not an interaction approval.
    return {"code":"AISC 360-22 (bounded comparison)","method":method,"classification":classes,
            "modes":modes,"governing_mode":gov,"nominal_kn":row["nominal_kn"],"available_kn":cap,
            "demand_kn":demand_kn,"ur":ur,"phi":.9,"omega":1.67,
            "pure_axial_h1_ratio":ur/2 if ur<.2 else ur,
            "engineering_qualified":False,"status":"FAIL" if ur>1 else "REVIEW",
            "scope":"Axial-only doubly symmetric rolled W, centered restraint and source-declared Fy, E, G, Cw, clear web and effective lengths. No bending resistance, warping FEA, material-grade approval or Chapter C qualification. B4.1/E3/E4-2/E7 checked against 360-22 and both errata; project adoption and independent engineering qualification remain separate.",
            "references":W_COMPRESSION_REFERENCES}
