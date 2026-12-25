"""R20 bounded ACI 318M-19 RC geometric detailing/source screens.

Opt-in, actual shell geometry and four-layer layout. No FE changes, crack
width, load-envelope derivation, water-tight design or construction approval.
"""
from __future__ import annotations
import math

SOURCE_SHA256="306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e"
BASIS="ACI_318M_19_ORDINARY_CAST_IN_PLACE_DETAILING"
SOURCE={"edition":"ACI 318M-19", "source_sha256":SOURCE_SHA256,"errata_status":"SI_ERRATA_NOT_RECEIVED",
        "pdf_pages":[94,97,112,116,172,173,174,198,199,384,462,463,464,469,473,475,476],
        "nominal_bar_dimensions_reference":"FHWA Field Formulas M22-24, printed p35, public nominal diameters and areas",
        "nominal_bar_dimensions_url":"https://highways.dot.gov/sites/fhwa.dot.gov/files/docs/federal-lands/construction/15776/field-formulas.pdf"}
DIRS=("x","y");FACES=("positive","negative");REGIONS=("left","right","base")
# Nominal ASTM deformed bar diameters (mm), no arbitrary nominal alias.
BAR_SIZES={10:9.5,13:12.7,16:15.9,19:19.1,22:22.2,25:25.4,29:28.7,32:32.3,36:35.8}
BAR_AREAS={10:71.,13:127.,16:199.,19:287.,22:387.,25:507.,29:647.,32:819.,36:1007.}
EXPOSURES=("CAST_AGAINST_PERMANENT_GROUND","WEATHER_OR_GROUND_CONTACT","NOT_WEATHER_OR_GROUND")
BASE_TYPES=("ONE_WAY_STRUCTURAL_X","ONE_WAY_STRUCTURAL_Y","TWO_WAY_SOLID_STRUCTURAL","UNREVIEWED")
SNAPSHOT_FIELDS=("nu","E_factor","base_down_kpa","support_mode","soil_k_kn_m3","horizontal_restraint","mesh_longitudinal","mesh_transverse","mesh_height","source","rc_combined")

def _number(v,name,minimum=0,strict=False):
    if type(v) not in (int,float) or not math.isfinite(v) or v<minimum or (strict and v==minimum):
        raise ValueError(f"Explicit finite {'positive ' if strict else ''}{name} required")
    return float(v)

def _ref(v,name):
    if not isinstance(v,str) or not v.strip() or len(v)>2000:raise ValueError(f"Explicit {name} source reference required")
    return v.strip()

def _hold(reason,clause=None):return {"status":"NOT_EVALUATED","reason":str(reason),"clause":clause,"ratio":None,"engineering_qualified":False}

def _limit(actual,limit,unit,clause,*,minimum=False,steps=None,reason=None):
    if not math.isfinite(actual) or not math.isfinite(limit) or actual<0 or limit<0:raise ValueError('Invalid geometric screen quantity')
    if minimum:
        ratio=limit/actual if actual>0 else None;fail=actual+1e-8<limit
    else:
        ratio=actual/limit if limit>0 else None;fail=actual>limit+1e-8
    return {"status":"FAIL_BOUNDED_DETAILING_SCREEN" if fail else "REVIEW_BOUNDED_DETAILING_SCREEN","actual":actual,"limit":limit,
            "criterion":"MINIMUM" if minimum else "MAXIMUM","unit":unit,"ratio":ratio,"clause":clause,"steps":steps or {},
            "reason":reason,"engineering_qualified":False}

def _nominal_bar(dia):
    for n,d in BAR_SIZES.items():
        if math.isclose(dia,d,rel_tol=0.,abs_tol=1e-6):return n
    raise ValueError('Actual ASTM nominal bar diameter through No. 36 required; generic metric diameter alias is not accepted')

def _layers(section):
    out={}
    for axis in DIRS:
        out[axis]={}
        for face,l in section['layers'][axis].items():
            dia=l['dia_mm'];size=_nominal_bar(dia);spacing=l['spacing_mm'];cover=l['centroid_depth_mm']-dia/2
            out[axis][face]={**l,"nominal_size":size,"clear_cover_mm":cover,"clear_spacing_mm":spacing-dia,"nominal_bar_area_mm2":BAR_AREAS[size],"nominal_As_mm2_per_m":1000*BAR_AREAS[size]/spacing}
    return out

def detailing_basis_snapshot(geometry,shell):
    """Project geometry, actions and actual four explicit layer input (not resistance outputs)."""
    return {"geometry":geometry,"shell":{k:shell.get(k) for k in SNAPSHOT_FIELDS}}

def _geometry_cover(layer,exposure):
    if exposure not in EXPOSURES:raise ValueError('Explicit actual concrete exposure for each face required')
    threshold=75. if exposure==EXPOSURES[0] else (40. if layer['nominal_size']<=16 else 50.) if exposure==EXPOSURES[1] else 20.
    return _limit(layer['clear_cover_mm'],threshold,'mm','20.5.1.3.1 Table 20.5.1.3.1',minimum=True,
                  steps={"exposure":exposure,"nominal_bar_size":layer['nominal_size'],"centroid_mm":layer['centroid_depth_mm'],"bar_dia_mm":layer['dia_mm']},
                  reason='Nominal cover screen only; actual tolerance, additional exposure/durability/fire and corrosion not qualified.')

def _wall_checks(geometry,section,zone,layers,review):
    t=section['thickness_mm'];a=1000*t;H=1000*_number(geometry['wall_height_m'],'wall height',strict=True);L=1000*_number(geometry['length_m'],'wall length',strict=True)
    # Ordinary cast-in-place solid wall, actual whole-wall shear plane.
    alpha=.25 if H/L<=1.5 else .17 if H/L>=2. else .25-.16*(H/L-1.5)
    Acv=t*L
    result={"scope":"Only independent factored in-plane envelope declaration; shell Q or a single Gauss Nxy is not the wall shear demand.","minimum_steel":{},"maximum_spacing":{}}
    branch=None
    try:
        if not isinstance(review,dict) or review.get('confirmed_full_wall_envelope') is not True:
            raise ValueError('Explicit applicable whole-wall factored in-plane shear and non-tensile axial envelope source required; not derived from shell samples')
        src=_ref(review.get('reference'),'whole-wall in-plane envelope')
        V=_number(review.get('max_abs_Vu_kn'),'governing in-plane factored shear')
        P=_number(review.get('least_Pu_compression_kn'),'least concurrent compression-positive axial demand')
        # 11.5.4.4 axial tension modifier not used. Escalation held rather than assume Nxy section envelope.
        threshold=.04*.75*alpha*math.sqrt(section['fc_mpa'])*Acv/1000
        branch='LOW_SHEAR_TABLE' if V<=threshold else 'HIGH_SHEAR_HELD'
        result['independent_inplane_envelope']={"source":src,"max_abs_Vu_kn":V,"least_Pu_compression_kn":P,"hw_over_lw":H/L,"Acv_mm2":Acv,"phi":.75,"alpha_c":alpha,"threshold_kn":threshold,"branch":branch,"clause":"11.5.4.3 / 11.6.1 / 11.6.2"}
        for axis in DIRS:
            group=layers[axis];As=sum(l['nominal_As_mm2_per_m'] for l in group.values())
            if branch!='LOW_SHEAR_TABLE':
                result['minimum_steel'][axis]=_hold('High in-plane shear branch requires a verified in-plane wall strength and rho_t design; no table fallback','11.6.2');continue
            # Mixed bars use the larger-size table row if any layer No. 19 or larger.
            small=all(l['nominal_size']<=16 for l in group.values());rho=(.0012 if small else .0015) if axis=='y' else (.0020 if small else .0025)
            result['minimum_steel'][axis]=_limit(As,rho*a,'mm2/m','11.6.1 Table 11.6.1',minimum=True,
                steps={"provided_rho":As/a,"required_rho":rho,"gross_strip_area_mm2":a,"direction":"vertical longitudinal" if axis=='y' else 'horizontal transverse',"mixed_bar_conservative_larger_row":not small},
                reason='Minimum distribution only under declared low-shear source branch; no strength/stability exception taken.')
    except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
        result['independent_inplane_envelope']=_hold(exc,'11.6.1');result['minimum_steel']={axis:_hold(exc,'11.6.1') for axis in DIRS}
    for axis in DIRS:
        result['maximum_spacing'][axis]={}
        # General 3h and 450 limit. Additional l_w/3 or /5 for in-plane strength
        # reinforcement is not assumed absent unless explicitly declared low-shear envelope.
        for face,l in layers[axis].items():
            clause='11.7.2.1' if axis=='y' else '11.7.3.1'
            result['maximum_spacing'][axis][face]=_limit(l['spacing_mm'],min(3*t,450.),'mm',clause,
                 reason='General cast-in-place maximum only. In-plane strength reinforcement additional spacing constraints remain held unless independently established.')
    result['layer_distribution']={"status":"REVIEW_EXPLICIT_TWO_FACE_LAYERS","clause":"11.7.2.3","two_face_layers_provided":True,"wall_thickness_mm":t,"engineering_qualified":False,
              "reason":"Actual four layers supplied; no compression-bar support, boundary elements or opening details qualified."}
    return result

def _base_checks(section,layers,base_type,face_map,foundation_depth_confirmed):
    t=section['thickness_mm'];Ag=1000*t
    result={"scope":"Structural solid base class only by explicit designer declaration; no punching load-path, column perimeter, supports or shrinkage restraint inferred.","minimum_steel":{},"maximum_spacing":{}}
    flex=DIRS if base_type=='TWO_WAY_SOLID_STRUCTURAL' else ('x',) if base_type=='ONE_WAY_STRUCTURAL_X' else ('y',) if base_type=='ONE_WAY_STRUCTURAL_Y' else ()
    for axis in DIRS:
        group=layers[axis];result['maximum_spacing'][axis]={}
        if axis in flex:
            faces=face_map.get(axis) if isinstance(face_map,dict) else None
            if not isinstance(faces,list) or not faces or len(set(faces))!=len(faces) or any(x not in FACES for x in faces):
                result['minimum_steel'][axis]=_hold('Explicit governing tension face(s) across applicable design cases required; cannot infer from one shell solve','8.6.1.1' if len(flex)==2 else '7.6.1.1')
            else:
                result['minimum_steel'][axis]={face:_limit(group[face]['nominal_As_mm2_per_m'],.0018*Ag,'mm2/m','8.6.1.1' if len(flex)==2 else '7.6.1.1',minimum=True,
                    steps={"gross_strip_area_mm2":Ag,"minimum_ratio":.0018,"declared_tension_face":face},reason='Minimum flexural steel nearest explicitly declared tension face, not strength or punching adequacy.') for face in faces}
                for face in set(FACES)-set(faces):result['minimum_steel'][axis][face]=_hold('Face not declared a governing tension face; other cases not inferred')
            for face,l in group.items():
                # At all sections use critical section maximum (conservative uniform layout).
                cap=min((2 if len(flex)==2 else 3)*t,450.)
                result['maximum_spacing'][axis][face]=_limit(l['spacing_mm'],cap,'mm','8.7.2.2' if len(flex)==2 else '7.7.2.3',reason='Basic maximum; separate one-way service stress distribution and punching concentration held.')
        elif flex:
            As=sum(l['nominal_As_mm2_per_m'] for l in group.values())
            result['minimum_steel'][axis]=_limit(As,.0018*Ag,'mm2/m','24.4.1 / 24.4.3.2',minimum=True,reason='Orthogonal shrinkage/temperature distribution in explicitly declared structural one-way slab only; restraint action not modeled.')
            for face,l in group.items():result['maximum_spacing'][axis][face]=_limit(l['spacing_mm'],min(5*t,450.),'mm','24.4.3.3')
        else:
            result['minimum_steel'][axis]=_hold('Structural slab class and applicability not reviewed')
            result['maximum_spacing'][axis]={face:_hold('Structural slab class not reviewed') for face in FACES}
    if foundation_depth_confirmed is True:
        result['bottom_foundation_depth']={axis:_limit(t-layers[axis]['negative']['centroid_depth_mm'],150.,'mm','13.3.1.2',minimum=True,
               reason='Independent explicitly declared shallow foundation geometric minimum effective bottom depth only; no shear or flexural adequacy.') for axis in DIRS}
    else:result['bottom_foundation_depth']=_hold('Shallow foundation Chapter 13 scope not independently declared','13.3.1.2')
    return result

def development_screen(geometry,section,zone,axis,face,layer,d):
    """General straight-bar development with Ktr=0, no phi, full fy in tension."""
    if not isinstance(d,dict) or d.get('confirmed_straight_continuous_tension_path') is not True:raise ValueError('Explicit continuous straight unbundled tension-bar path from named critical section on both sides required')
    src=_ref(d.get('reference'),'development path and critical section')
    t=section['thickness_mm'];dim=(1000*geometry['length_m'] if axis=='x' else 1000*(geometry['wall_height_m'] if zone!='base' else geometry['clear_width_m']+geometry['left_thickness_m']+geometry['right_thickness_m']))
    before=_number(d.get('available_minus_mm'),'available continuous embedment minus',strict=True);after=_number(d.get('available_plus_mm'),'available continuous embedment plus',strict=True)
    if before+after>dim+1e-7:raise ValueError('Declared continuous straight development exceeds physical region length; cross-joint or hooked path outside scope')
    side=_number(d.get('side_clear_cover_mm'),'minimum clear side cover along development',strict=True)
    # Crosswise actual physical width bound (does not assert bar-end/termination fit).
    transverse=(1000*geometry['length_m'] if axis=='y' else 1000*(geometry['wall_height_m'] if zone!='base' else geometry['clear_width_m']+geometry['left_thickness_m']+geometry['right_thickness_m']))
    db=layer['dia_mm'];clear=min(layer['clear_cover_mm'],side)
    if side+db/2>transverse/2+1e-8:raise ValueError('Declared side cover cannot fit transverse region dimension')
    # Conservative Ktr=0 permitted. c_b from least real centre depth/side cover/half pitch.
    cb=min(layer['centroid_depth_mm'],side+db/2,layer['spacing_mm']/2)
    conf=min(2.5,cb/db)
    if conf<=0:raise ValueError('Actual positive bond confinement distance required')
    horizontal=zone=='base' or axis=='x'
    if horizontal:fresh=_number(d.get('fresh_concrete_below_mm'),'fresh concrete below horizontal bar')
    elif d.get('fresh_concrete_below_mm') is not None:raise ValueError('Vertical bar has no horizontal casting-position input')
    else:fresh=None
    psi_t=1.3 if horizontal and fresh>300 else 1.
    coating=d.get('coating')
    if coating=='UNCOATED_OR_ZINC':psi_e=1.
    elif coating=='EPOXY_OR_DUAL':psi_e=1.5 if clear<3*db or layer['clear_spacing_mm']<6*db else 1.2
    else:raise ValueError('Explicit supported uncoated/zinc or epoxy/dual coating required')
    psi_s=.8 if layer['nominal_size']<=19 else 1.
    psi_te=min(1.7,psi_t*psi_e);root=min(math.sqrt(section['fc_mpa']),8.3)
    raw=section['fy_mpa']*psi_te*psi_s*db/(1.1*root*conf)
    required=max(300.,raw)
    return _limit(min(before,after),required,'mm','25.4.1 / 25.4.2.1 / 25.4.2.4a / Table 25.4.2.5',minimum=True,
                  steps={"region":zone,"axis":axis,"face":face,"source":src,"minus_available_mm":before,"plus_available_mm":after,"db_mm":db,"min_actual_clear_cover_mm":clear,
                         "minimum_clear_side_cover_mm":side,"spacing_mm":layer['spacing_mm'],"cb_mm":cb,"Ktr_mm":0.,"confinement_term":conf,"psi_t":psi_t,"psi_e":psi_e,"psi_t_e_capped":psi_te,"psi_s":psi_s,"psi_g":1.,"lambda":1.,"sqrt_fc_capped":root,"unclamped_ld_mm":raw},
                  reason='Conservative full-yield tension development for selected continuous straight path only. No hook, splice, bundled-bar, joint, cutoff, compression development, or verified actual construction.')

def service_spacing_screen(section,layer,d):
    if not isinstance(d,dict) or d.get('confirmed_one_way_service_tension_face') is not True:raise ValueError('Independent current one-way service tensile steel stress and tension-face reference required')
    src=_ref(d.get('reference'),'service steel stress source (not inferred from elastic shell)')
    fs=_number(d.get('fs_mpa'),'unfactored service tensile steel stress',strict=True)
    if fs>section['fy_mpa']:raise ValueError('Service tensile steel stress above yield outside scope')
    cc=layer['clear_cover_mm'];cap=min(380*280/fs-2.5*cc,300*280/fs)
    if cap<=0:return {**_hold('No positive spacing limit at declared stress/cover','24.3.2 Table 24.3.2'),"status":"FAIL_BOUNDED_DETAILING_SCREEN","actual":layer['spacing_mm'],"limit":0.,"unit":"mm"}
    return _limit(layer['spacing_mm'],cap,'mm','7.7.2.2 / 24.3.2 Table 24.3.2 / 24.3.2.1',
                  steps={"fs_mpa":fs,"cc_mm":cc,"service_reference":src},reason='Spacing diagnostic only, not predicted crack width; watertightness, corrosion, fatigue and volume restraint need separate investigation.')

def _statuses(obj):
    if isinstance(obj,dict):
        if 'status' in obj:yield obj['status']
        else:
            for value in obj.values():yield from _statuses(value)
    elif isinstance(obj,list):
        for value in obj:yield from _statuses(value)

def assess_trench_detailing(result,declaration):
    """Actual exact current native shell receipt, optional opt-in review. Never disrupt FEA."""
    root={"schema":"steel-sections/trench-rc-detailing/v1","source":dict(SOURCE),"engineering_qualified":False,"source_input_sha256":result.get('input_sha256'),
          "holds":["Full code compliance, construction, groundwater/watertight crack width, fire/durability and environmental exposure material limits not qualified.","No induced restraint/temperature/shrinkage demand or independent cracked-section service stress derived from the shell.","One/two-way shear/punching load path and local critical sections of this trench remain separate; no combined strength or foundation approval.","Only selected straight-bar development path if expressly declared; compression support, hooks, cutoffs, splices, joints, detailing of all other bars and construction tolerances not qualified."]}
    try:
        if not isinstance(declaration,dict) or declaration.get('basis')!=BASIS or declaration.get('confirmed_ordinary_scope') is not True or declaration.get('confirmed_astm_nominal_layers') is not True:raise ValueError('Explicit ordinary cast-in-place nonprestressed nonseismic and ASTM nominal reinforcement scope required')
        source=_ref(declaration.get('reference'),'detailing and member applicability')
        geometry=result['inputs']['geometry'];shell=result['inputs']['shell']
        if declaration.get('basis_snapshot')!=detailing_basis_snapshot(geometry,shell):raise ValueError('Detailing source is stale; bind the exact current shell geometry, action and layer inputs')
        if result.get('equilibrium',{}).get('status')!='PASS':raise ValueError('Current native shell equilibrium must be verified')
        from core.trench_rc_combined import prepare_section
        thickness={"left":geometry['left_thickness_m'],"right":geometry['right_thickness_m'],"base":geometry['base_thickness_m']}
        sections={zone:prepare_section(t,shell.get('rc_combined')) for zone,t in thickness.items()}
        layers={zone:_layers(s) for zone,s in sections.items()}
        agg=_number(declaration.get('aggregate_mm'),'maximum nominal aggregate size',strict=True)
        exposures=declaration.get('exposures');base_type=declaration.get('base_type')
        if not isinstance(exposures,dict) or base_type not in BASE_TYPES:raise ValueError('Explicit per-face exposure and base structural class required')
        regions={}
        for zone in REGIONS:
            sec=sections[zone];ls=layers[zone];cover={};spacing={}
            for axis in DIRS:
                cover[axis]={};spacing[axis]={}
                for face,l in ls[axis].items():
                    try:cover[axis][face]=_geometry_cover(l,exposures.get(zone,{}).get(face))
                    except (ValueError,TypeError,AttributeError) as exc:cover[axis][face]=_hold(exc,'20.5.1.3.1')
                    if zone=='base':spacing[axis][face]=_limit(l['clear_spacing_mm'],max(25.,l['dia_mm'],4*agg/3),'mm','25.2.1',minimum=True,steps={"aggregate_mm":agg,"dia_mm":l['dia_mm']})
                    else:spacing[axis][face]=_hold('Minimum clear spacing for wall vertical layer arrangement and consolidation not qualified by horizontal-layer clause 25.2.1; project constructability review required','25.2')
            region={"section_thickness_mm":sec['thickness_mm'],"actual_layers":ls,"cover":cover,"minimum_clear_spacing":spacing}
            if zone=='base':region.update(_base_checks(sec,ls,base_type,declaration.get('base_tension_faces'),declaration.get('confirmed_shallow_foundation_depth')))
            else:region.update(_wall_checks(geometry,sec,zone,ls,(declaration.get('wall_inplane') or {}).get(zone)))
            regions[zone]=region
        dev=declaration.get('development');sr=declaration.get('service')
        development=_hold('No selected independently declared straight development location','25.4')
        if dev is not None:
            try:
                z,a,f=(dev[k] for k in ('region','axis','face'))
                development=development_screen(geometry,sections[z],z,a,f,layers[z][a][f],dev)
            except (ValueError,KeyError,TypeError,ArithmeticError) as exc:development=_hold(exc,'25.4')
        service=_hold('No applicable one-way independent service stress declaration','24.3.2')
        if sr is not None:
            try:
                if geometry['load_level']!='SERVICE' or sr.get('case_name')!=geometry['case_name']:raise ValueError('Exact current named SERVICE case required for this optional distribution screen')
                a,f=sr['axis'],sr['face']
                if base_type!=f'ONE_WAY_STRUCTURAL_{a.upper()}' or f not in (declaration.get('base_tension_faces') or {}).get(a,[]):raise ValueError('Explicit one-way base flexure direction and applicable tension face required; no two-way or wall substitution')
                service=service_spacing_screen(sections['base'],layers['base'][a][f],sr)
            except (ValueError,KeyError,TypeError,ArithmeticError,AttributeError) as exc:service=_hold(exc,'24.3.2')
        states=list(_statuses(regions))+list(_statuses(development))+list(_statuses(service))
        verdict='FAIL_BOUNDED_DETAILING_SCREEN' if any(x.startswith('FAIL') for x in states) else 'REVIEW_INCOMPLETE_DETAILING_ONLY'
        return {**root,"status":verdict,"reference":source,"named_case":geometry['case_name'],"load_level":geometry['load_level'],"base_type":base_type,"regions":regions,"development":development,"service_spacing":service,
                "counts":{"failed":sum(x.startswith('FAIL') for x in states),"held":sum(x.startswith('NOT_EVALUATED') for x in states),"reviewed":sum(x.startswith('REVIEW') for x in states)}}
    except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError) as exc:return {**root,**_hold(exc),"regions":{}}
