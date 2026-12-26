"""Source custody and unresolved compliance obligations, never resistance data.

Only publisher locators, checksums and engineering scope metadata are shipped.
Licensed originals are retained privately by the owner. A custody match is not
proof of project adoption, applicability, or implementation qualification.
"""
from copy import deepcopy

def _record(id, title, state, url, sha=None, *, scope, required=None):
    return dict(source_id=id, title=title, custody=state, publisher_url=url,
                sha256=sha, scope=scope, remaining=required,
                project_adoption="NOT_VERIFIED")

AISC="https://www.aisc.org/aisc/publications/current-standards/aisc-360/"
AISC_ERRATA="https://www.aisc.org/aisc/publications/revisions-and-errata/"
ASCE="https://www.asce.org/publications-and-news/asce-7/"
ACI="https://www.concrete.org/store/productdetail.aspx?ItemID=318U19"
AISC_EXAMPLES="https://www.aisc.org/university-programs/teaching-aids-library/steel-construction-manual-design-examples-v160/"
CATALOGUE="https://www.aisc.org/aisc/publications/steel-construction-manual/aisc-shapes-database-v160/"
_RECORDS=(
    _record("AISC_360_16_H1B_SCOPE","ANSI/AISC 360-16 H1.B comparison","PUBLISHER_RECORD_VERIFIED","https://www.aisc.org/globalassets/aisc/publications/standards/a360-16-spec-and-commentary_march-2021.pdf",scope="Indexed H1-1a/b, F2/F3/F6 and B4.1 clauses reviewed; E3/E4 source comparison. Chapter C and project adoption not established."),
    _record("AISC_360_16_F2_SCOPE","ANSI/AISC 360-16 F1/F2 compact W flexure","PUBLISHER_RECORD_VERIFIED","https://www.aisc.org/globalassets/aisc/publications/standards/a360-16-spec-and-commentary_march-2021.pdf",scope="Publisher indexed B4.1b/F1/F2 reviewed for isolated compact W major bending; source printing/errata and project adoption not independently qualified."),
    _record("AISC_360_16_W_SCOPE","ANSI/AISC 360-16 W compression clauses","PUBLISHER_RECORD_VERIFIED","https://www.aisc.org/globalassets/aisc/publications/standards/a360-16-spec-and-commentary_march-2021.pdf",scope="Publisher indexed B4.1/E1/E3/E4 clauses independently reviewed for isolated nonslender W comparison; full source bytes and adopted printing/errata not retained."),
    _record("AISC_360_22","ANSI/AISC 360-22, Aug 2022 first printing","BYTES_VERIFIED",AISC,"c729ca85fe1d196177dd002631c009a12d80023e79ad3b3ba7c7fb353a6f744a",scope="Normative document; individual reviewed formula IDs and exact bounded receipts below are controlling. No full chapter qualification."),
    _record("AISC_360_22_ERR_2025","AISC 360-22 errata, 23 Jan 2025","BYTES_VERIFIED",AISC_ERRATA,"b2c8a9db622f583ebff013be1d1b4ffd3b992f7c7344d6cb815991ed400a1be6",scope="Separate correction; preserve first-printing identity."),
    _record("AISC_360_22_ERR_2026","AISC 360-22 errata, 23 Sep 2026","BYTES_VERIFIED",AISC_ERRATA,"d53ff5cc753cfcf6af70fd10355895b0120074527946f997084482fb626732e6",scope="Additional correction; H1-2 length unit, not a change to H1-1a/b ratios."),
    _record("AISC_V16_EXAMPLES","AISC first-semester design examples v16.0","BYTES_VERIFIED",AISC_EXAMPLES,"f1994720c26fc3bb9fbc57f896ae3a93b8d573dd677d76ac283030103d4e6253",scope="Worked benchmark source, not normative text or full capacity coverage."),
    _record("AISC_V16_A1085","AISC v16.0 ASTM A1085 HSS subset","BYTES_VERIFIED",CATALOGUE,"fcb3ff5e010d05aee3a3480f95aec4ea1893004b31ab5fdcabfb5f56b443ff0b",scope="Official subset only; do not substitute A1085 for A500 or generic pipe."),
    _record("AISC_V16_INTERIM","cmccomb v16 derivative (US customary; 2,299 entries)","BYTES_VERIFIED","https://github.com/cmccomb/structural-shapes/tree/afacff69cc69fb098d8eee6a26b11022a81a5c50","4748bc7fa63fddcd9d2460515e49ed0a91a9ae7c18dfb025cf8cf98870f1d3d2",scope="Interim third-party geometry reference; no material or code qualification, absent properties remain missing. License file hash ae385e7e558e5b8d50665d9e64b70562741c8e06fa5d9c29dfc5155e84827c86."),
    _record("NUCOR_2026_GEOMETRY","Nucor Skyline 2026 product manual, structural geometry","BYTES_VERIFIED","https://www.nucorskyline.com/File%20Library/Document%20Library/English/Brochures/Product_Manual_EN.pdf","6f647958d3cdfda9831b0c92a77cfa4670d2ad5433a8e8f1ffb85c8aa28147a7",scope="Independent manufacturer geometry; page 66 W24x62 and W24x55 source clear-web ratios. Not general AISC catalogue or material certification."),
    _record("AISC_V16_FULL","AISC Shapes Database v16.0, full official workbook","MISSING_SOURCE",CATALOGUE,scope="General shapes catalogue; official independently rounded SI fields and omitted design properties.",required="Authorized original v16.0 Excel workbook, edition and checksum."),
    _record("AISC_V16_COMPANION","AISC Manual Companion v16.0 full worked examples","MISSING_SOURCE","https://www.aisc.org/aisc/publications/steel-construction-manual/manual-companion-for-16th-edition/",scope="Broader member and connection benchmark coverage.",required="Authorized original companion; independent controls for the proposed check."),
    _record("AISC_DG1","AISC Design Guide 1, third edition","MISSING_SOURCE","https://www.aisc.org/aisc/publications/design-guides/design-guides-for-download/",scope="Base connection engineering guidance, not substitute for specification.",required="Authorized guide, corrections and base connection independent examples."),
    _record("ASCE_7_22","ASCE/SEI 7-22 main standard and commentary (owner compressed copy)","OWNER_COPY_BYTES_VERIFIED",ASCE,"522d341d8ab21eb254c8af2d853910633233285eb3704933729e0aeefdc88eb0",scope="Owner copy, 1047 pages; all 32 chapter openings and commentary present. Chapter 2 actual pages reviewed; not publisher-original bytes or complete applicability qualification.",required="Project-adopted editions, hazard and loading applicability; independently qualify each generator."),
    _record("ASCE_7_22_SUP1","ASCE 7-22 supplement 1","PROVIDER_HASH_MATCH","https://ascelibrary.org/doi/10.1061/9780784415788.sup1","7ea280701588576dc7452c134ee6951534eaec6d6c7f2894a451587bab558120",scope="Separate supplement; publication is not adoption."),
    _record("ASCE_7_22_SUP2","ASCE 7-22 supplement 2","PROVIDER_HASH_MATCH","https://ascelibrary.org/doi/10.1061/9780784415788.sup2","3388c4d1f86a92144e2fa495cffc6d7c39e5f295919635f5129a0d8240815036",scope="Separate supplement; flood scope and adoption must be established."),
    _record("ASCE_7_22_SUP3","ASCE 7-22 supplement 3","PROVIDER_HASH_MATCH","https://ascelibrary.org/doi/10.1061/9780784415788.sup3","6b413196fbddcabcf9e35773057d74c40e84c574d047cdcddb8bcd953c7f135b",scope="Separate supplement; adoption not established."),
    _record("ASCE_7_22_ERR","ASCE 7-22 consolidated errata with supplement 1","PROVIDER_HASH_MATCH","https://ascelibrary.org/doi/10.1061/9780784415788.err","5fe83e8c8b16f4877f37ebe879dfca978a7ccfe840ce4172b3f2a10331fc3030",scope="Separate source receipt; base text still required."),
    _record("ACI_318M_19","ACI 318M-19 / 318R-19 SI first printing (Oct 2019)","BYTES_VERIFIED",ACI,"306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e",scope="SI base text available. Not equivalent to qualified revised checks until errata and benchmarks are resolved."),
    _record("ACI_318M_19_ERR","ACI 318M-19 SI errata (141783)","MISSING_SOURCE","https://www.concrete.org/publications/documenterrata.aspx?id=141783",scope="Printing-specific corrections, not the US customary errata.",required="Authorized SI errata and exact affected-clause review."),
    _record("PROJECT_ADOPTION","Applicable project design basis and adopted amendments","PROJECT_INPUT_REQUIRED",None,scope="Independent of edition selection and availability.",required="Authority, editions, amendments, design method, load type and applicability."),
    _record("ICC_ES_2691","ICC-ES ESR-2691 April 2025; SI breakout example subresults","BYTES_VERIFIED","https://cdn-v2.icc-es.org/wp-content/uploads/report-directory/ESR-2691.pdf","f9bcd0f566a1ef153925d8edf60997fbc70d3939ca3bbb3db08123a61e3c9f55",scope="Two product-specific static concrete-breakout controls; printed roundings and conflicts disclosed. Not generic anchor qualification."),
    _record("ACI_BENCHMARKS","Independent ACI SI concrete and anchor worked examples","MISSING_SOURCE",None,scope="Two bounded static breakout subresults available; broader independent controls needed for each other failure mode.",required="Additional source-qualified steel, pullout, pryout, interaction, foundation and concrete examples."),
    _record("FEMA_P2192_V1","FEMA P-2192-V1 ordinary seismic coefficient witness","PUBLISHER_RECORD_VERIFIED","https://www.fema.gov/sites/default/files/documents/fema_nehrp_design-examples-training-materials_volume-1.pdf#page=147",scope="Published §4.5.1.2–1.6 coefficient witness; publisher text inspected, original raw PDF not retained. Not entire frame response validation."),
    _record("ASCE_BENCHMARKS","Independent ASCE 7-22 wind/seismic/load examples","MISSING_SOURCE",None,scope="Basic gravity source controls available; independent wind/seismic and broader loading examples outstanding.",required="Edition-qualified hazard and special load calculations with actual inputs/results."),
)
_STEEL=["AISC_360_22","AISC_360_22_ERR_2025","AISC_360_22_ERR_2026"]
_SECTIONS=[*_STEEL,"AISC_V16_FULL","AISC_V16_COMPANION","PROJECT_ADOPTION"]
_CONNECTION=[*_STEEL,"AISC_DG1","AISC_V16_COMPANION","PROJECT_ADOPTION"]
_CONCRETE=["ACI_318M_19","ACI_318M_19_ERR","ACI_BENCHMARKS","PROJECT_ADOPTION"]
_LOADS=["ASCE_7_22","ASCE_7_22_SUP1","ASCE_7_22_SUP2","ASCE_7_22_SUP3","ASCE_7_22_ERR","ASCE_BENCHMARKS","PROJECT_ADOPTION"]
def _gap(standard, locator, sources, inputs, note=None):
    return {"standard":standard,"clause_locator":locator,"source_ids":list(dict.fromkeys(sources)),
            "status":"NOT_EVALUATED","validation":"NOT_RUN",
            "required_inputs":inputs,"note":note or "Scope/applicability and independent benchmark outstanding."}
# Locators support migration, not an assertion that each provision applies.
GAPS={
 "MEMBER.TENSION":_gap("AISC 360-22","Chapter D; J4",_SECTIONS,"Verified net/gross geometry, rupture, shear lag, connection transfer and block shear; bounded D2/D3 do not resolve complete tension design."),
 "MEMBER.INTERACTION":_gap("AISC 360-22","H1–H3; Chapter C",_SECTIONS,"Actual concurrent signed actions, verified axial/shear/flexural/torsional resistance, applicable section and physical second-order demand; mathematical H1 enclosure is not whole interaction qualification."),
 "MEMBER.COMPRESSION":_gap("AISC 360-22","B4.1a; E3/E4/E7",_SECTIONS,"Shape class, effective lengths, stiffness and verified material."),
 "MEMBER.FLEXURE":_gap("AISC 360-22","B4.1b; Chapter F",_SECTIONS,"Section family, local slenderness, bracing and concurrent moments."),
 "MEMBER.SHEAR":_gap("AISC 360-22","Chapter G",_SECTIONS,"Axis, shear area, slenderness and stiffeners."),
 "MEMBER.TORSION":_gap("AISC 360-22","H3 (where applicable)",_SECTIONS,"Section symmetry, J, Cw, C and torsional restraint."),
 "MEMBER.STABILITY":_gap("AISC 360-22","Chapter C; Appendices 7/8",_SECTIONS,"Explicit project/code elastic and shear moduli, second-order method, imperfections, reduced stiffness, stability demonstration."),
 "MEMBER.CONNECTION":_gap("AISC 360-22","J/K",_CONNECTION,"Connection geometry, fasteners and force transfer."),
 "CONNECTION.BASEPLATE":_gap("AISC 360-22 / ACI 318M-19","J8; ACI 22.8",[*_CONNECTION,*_CONCRETE],"Plate geometry, signed force/moment, contact and anchor layout."),
 "CONNECTION.WELD":_gap("AISC 360-22","J2",_CONNECTION,"Weld geometry and consumable, signed force transfer."),
 "CONNECTION.JOINT_MEMBER_END":_gap("AISC 360-22","J/K",_CONNECTION,"Joint geometry and connection intent."),
 "ANCHOR.STEEL":_gap("ACI 318M-19","17.6.1; 17.7.1",_CONCRETE,"Anchor steel properties, tensile/shear area and signed actions."),
 "ANCHOR.CONCRETE.BREAKOUT":_gap("ACI 318M-19","17.6.2; 17.7.2",_CONCRETE,"Embedment, edge distances, spacing, concrete and crack state."),
 "ANCHOR.PULLOUT":_gap("ACI 318M-19","17.6.3",_CONCRETE,"Anchor type, head or product qualification and concrete strength."),
 "ANCHOR.PRYOUT":_gap("ACI 318M-19","17.7.3",_CONCRETE,"Embedment, breakout resistance and shear direction."),
 "ANCHOR.INTERACTION":_gap("ACI 318M-19","17.8",_CONCRETE,"Concurrent tensile/shear ratios with applicable limit states."),
 "CONCRETE.BEARING":_gap("ACI 318M-19","22.8",_CONCRETE,"Bearing/support areas, concrete strength and contact."),
 "FOUNDATION.BENDING":_gap("ACI 318M-19","13; 22.3",_CONCRETE,"Footing geometry, reinforcement and pressure distribution."),
 "FOUNDATION.ONE_WAY_SHEAR":_gap("ACI 318M-19","13; 22.5",_CONCRETE,"Effective depth, reinforcement and signed section action."),
 "FOUNDATION.PUNCHING":_gap("ACI 318M-19","13; 22.6",_CONCRETE,"Critical perimeter, openings, depth, shear and moment transfer."),
 "FOUNDATION.BEARING":_gap("Project geotechnical / ACI 318M-19","13.2.6",_CONCRETE,"Source-qualified soil allowable pressure and contact model."),
 "FOUNDATION.SLIDING_OVERTURNING":_gap("Project geotechnical / ASCE","Project basis",_LOADS,"Soil resistance, signed concurrent load effects and criteria."),
 "SLEEPER.BENDING":_gap("ACI 318M-19","22.3",_CONCRETE,"Section, reinforcement and load path."),
 "SLEEPER.SHEAR":_gap("ACI 318M-19","22.5",_CONCRETE,"Shear geometry, concrete and reinforcement."),
 "SLEEPER.BEARING":_gap("ACI 318M-19","22.8",_CONCRETE,"Bearing areas and local contact."),
 "LOAD.COMBINATIONS":_gap("ASCE 7-22","Chapter 2",_LOADS,"Explicit action types, applicable combinations and project adoption. Basic and ordinary seismic LRFD factor preview/application; overstrength/capacity-limited preview only. Hazard and other special combinations remain unresolved."),
 "LOAD.WIND":_gap("ASCE 7-22","Chapters 26–30",_LOADS,"Site hazard, exposure, geometry and applicable industrial provisions."),
 "LOAD.SEISMIC":_gap("ASCE 7-22","2.3.6; Chapters 11–15",_LOADS,"Hazard, site class, system, mass and applicability; source-declared factor preview does not generate loads."),
 "FRAME.STABILITY":_gap("AISC 360-22","Chapter C",_SECTIONS,"Applicable second-order method, stiffness reductions and notional loads."),
}
# Checked formula terms only, not material/shape data, H1 applicability,
# Chapter C demands, connection capacity or whole-code qualification.
REVIEWED={
 "US.D2.YIELD":("D2-1","16.1-32"),
 "US.D2.RUPTURE":("D2-2 / D3-1","16.1-33"),
 "US.H1B16":("H1-1a/b; B4.1; E3/E4; F2/F3/F6","16.1-17–19,33–36,46–56,77"),
 "US.H1":("H1-1a / H1-1b; H1.2","16.1-82–83"),
 "US.G2.MAJOR":("G2.1(a)/(b), Cv1=1 only","16.1-75–76"),
 "US.G5":("B4.2 / G5-1 / G5-2b exact yielding cap; no inferred Lv","16.1-27,80-81"),
 "US.G6.MINOR":("G6-1, Cv2=1 without torsion","16.1-81"),
 "US.E3":("B4.1a / E3-1 to E3-4","16.1-19–21,40–41"),
 "US.F2Y":("B4.1b / F2-1 / F2-5, Lb<=Lp","16.1-23–26,53–55"),
 "US.F3":("B4.1b / F3-1, continuously braced noncompact flange","16.1-23–26,55–56"),
 "US.F2LTB16":("B4.1b cases 10/15, F1-1, F2-1–F2-8a","16.1-19,46–48"),
 "US.WCOMP16":("B4.1a cases 1/5; B4.1b cases 10/15; E1/E3/E4-2, nonslender W axial-only diagnostic","16.1-17–19,33–36"),
 "US.WCOMP":("B4.1a cases 1/5; B4.1b cases 10/15; E3, E4-2, E7-1–5 and Table E7.1, pure axial W","16.1-19–23,39–41,48–49"),
 "US.E4":("B4.1a / E4-3 / E4-5–9; E3-1–3; nonslender WT","16.1-19–21,41–43"),
 "US.J2.WELD":("J2.2b / J2-1 / J2-4 / Table J2.4/5; two longitudinal welds","16.1-127–131; V16 J.1"),
 "US.J2.BASE":("J2-2 / Table J2.5; isolated base-metal shear rupture","16.1-130–131; V16 J.1"),
 "US.J3.SHEAR":("J3-1 / Table J3.2; 3/4 inch Group 120 N single bolt","16.1-134–141; V16 J.3"),
 "US.J2.GROUP.WELD":("J2.2b / J2-4 / Table J2.4/5; elastic in-plane group kds=1","16.1-127-132"),
 "US.J3.GROUP.SHEAR":("J3-1 / Table J3.2; Group120 N standard short-pattern multi-bolt","16.1-137-141"),
 "US.J3.GROUP.BEARING":("J3.11a(1) / J3-6a","16.1-143"),
 "US.J3.GROUP.TEAROUT":("J3.11a(1) / J3-6c; exact axis or lower-bound screen","16.1-144"),
 "US.J3.TENSION":("J3.8 / J3-2 / J3-3a/b; 3/4 inch Group 120 N single bolt","16.1-141–142; V16 J.3"),
 "US.H3C":("H3.2 / H3-6; low torque H1, declared available strengths","16.1-86–87"),
 "US.H3T":("B4.2 / H3-1 / H3-2a / H3-2b; round HSS isolated torsion","16.1-24,85–86"),
 "US.F6":("B4.1b / F6-1, compact flange minor yielding","16.1-23–26,61–62"),
 "US.F2LTB":("F1-1 / F2-1–F2-8a, exact linear unbraced intervals","16.1-51–55"),
 "US.ACI.SLEEPER.FLEXURE":("22.3 / 21.2.2 / 9.6.1.2; singly reinforced Grade420 beam","ACI 318M-19 Ch.9/21/22"),
 "US.ACI.SLEEPER.SHEAR":("Table 22.5.5.1(c) / 9.6.3.1; no stirrups, size effect retained","ACI 318M-19 Ch.9/22"),
 "US.ACI.PAD.FLEXURE.X":("22.2.2.4 / 22.3 / 21.2.2, tension-controlled square pad strip","ACI 318M-19 Ch.21/22"),
 "US.ACI.PAD.FLEXURE.Z":("22.2.2.4 / 22.3 / 21.2.2, tension-controlled square pad strip","ACI 318M-19 Ch.21/22"),
 "US.ACI.PAD.SHEAR.X":("Table 22.5.5.1(c); no shear reinforcement, size factor retained","ACI 318M-19 Ch.22"),
 "US.ACI.PAD.SHEAR.Z":("Table 22.5.5.1(c); no shear reinforcement, size factor retained","ACI 318M-19 Ch.22"),
 "US.ACI.PAD.PUNCHING":("22.6.4.1 / Table 22.6.5.2; square interior perimeter","ACI 318M-19 Ch.22"),
 "US.ACI.PAD.BEARING":("13.2.6.1; explicit project gross allowable SLS","ACI 318M-19 Ch.13"),
 "US.ACI.BEARING":("22.8.3.1 / Table 22.8.3.2 / Table 21.2.1, square concentric bearing","ACI 318M-19 Ch.21/22"),
 "US.ACI.INTERACTION":("17.8.1–17.8.3, project-declared governing available strengths","ACI 318M-19 Ch.17"),
 "US.ACI.TENSION":("17.6.2.1b / 17.6.2.2.1 / 17.6.2.4.1b","ACI 318M-19 Ch.17; ESR-2691 Fig.5 SI p.13"),
 "US.ACI.SHEAR":("17.7.2.1b / 17.7.2.2.1a,b / 17.7.2.1.3","ACI 318M-19 Ch.17; ESR-2691 Fig.7 SI p.15"),
 "US.ACI.STEEL.TENSION":("17.6.1.2","ACI 318M-19 Ch.17; ESR-2691 Table 3 p.10 / Fig.5 p.13"),
 "US.ACI.STEEL.SHEAR":("17.7.1.2","ACI 318M-19 Ch.17; ESR-2691 Table 3 p.10 / Fig.7 p.15"),
 "US.ACI.PRYOUT":("17.7.3.1b / 17.7.3.1.2","ACI 318M-19 Ch.17; ESR-2691 Fig.7 p.15"),
 "US.ACI.SPLITTING":("17.9 / 17.6.2.6; product installation and uncracked breakout factor","ACI 318M-19 PDF pp.255,272–274; ESR-2691 4.1.4, 4.1.9 and Table 4 pp.3,11"),
}
def source_register(package):
    if package!="US_DEVELOPMENT": return {"sources":[],"obligation_requirements":{},"reviewed_formulae":{}}
    return {"sources":list(deepcopy(_RECORDS)),"obligation_requirements":deepcopy(GAPS),
            "reviewed_formulae":{k:{"source_ids":list(_CONCRETE if k.startswith("US.ACI.") else ["AISC_360_16_H1B_SCOPE"] if k=="US.H1B16" else ["AISC_360_16_W_SCOPE"] if k=="US.WCOMP16" else ["AISC_360_16_F2_SCOPE"] if k=="US.F2LTB16" else _STEEL),"clause":clause,"locator":page,
                    "status":"FORMULA_REVIEWED_BOUNDED","validation":"NOT_FULLY_QUALIFIED"}
                    for k,(clause,page) in REVIEWED.items()}}
