"""Deterministic STAAD command-file candidate for the canonical frame only.
No STAAD execution, no design code/capacity transfer and no solver changes.
"""
from __future__ import annotations
import hashlib, json, math, re
from collections import defaultdict
from types import SimpleNamespace
from core.workbench_schema import ProjectModel, validate_draft, validate_solve_ready, compute_model_hashes
from core.analysis_settings import load_combinations, action_case_coverage
from core.workbench_actions import authored_truss, actions_at_target, member_station_m, gravity_uses_distributed
from core.workbench_physical_stub import check_physical_stubs
from core.spatial_axes import member_axes

SCHEMA="steel-sections/staad-frame-export/v1"
COMP=("FX","FY","FZ","MX","MY","MZ")
DOF=("DX","DY","DZ","RX","RY","RZ")
OPTIONS={"scope":"frame","source_method":"linear_only","unilateral":"preserve","print_results":True,"precision":"roundtrip"}
LIMIT=79

def _num(x, digits=None):
    x=float(x)
    if not math.isfinite(x): raise ValueError("Non-finite STAAD number")
    if not x:return "0"
    s=repr(x) if digits is None else format(x,f".{digits}g")
    if s.endswith(".0"):s=s[:-2]
    return s.upper()

def _cross(a,b):
    return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]

def _add(a,b):return [x+y for x,y in zip(a,b)]
def _scale(v,k):return [x*k for x in v]
def _point(a,b,t):return [x+(y-x)*t for x,y in zip(a,b)]
def _sha(b):return hashlib.sha256(b).hexdigest()

def export_staad(raw, options=None):
    opts={**OPTIONS,**(options or {})}
    if set(opts)!=set(OPTIONS):raise ValueError("Unknown STAAD export option")
    if opts["scope"] not in ("frame","geometry") or opts["source_method"] not in ("linear_only","linear_snapshot") or opts["unilateral"] not in ("preserve","bilateral_snapshot") or opts["precision"] not in ("roundtrip","engineering") or type(opts["print_results"]) is not bool:
        raise ValueError("Invalid STAAD export configuration")
    geometry=opts["scope"]=="geometry"
    model=ProjectModel.from_dict(raw)
    if geometry:
        # Draft geometry can be exported even without support definition or a
        # qualified resistance code; still reject invalid geometry/properties.
        from core.workbench_validation import validate_contract
        from core.bs_sections import BS_SECTIONS
        from core.engineering_db import validate_custom_section
        from core.published_supplement import bindings,workbench_names,verify_declared,with_selected
        gaps=validate_draft(model);model.analysis.validate()
        errors=validate_contract(model)
        if errors:raise ValueError("Invalid geometry export: "+"; ".join(errors))
        if not model.members:raise ValueError("No frame members to export.")
        sections=dict(BS_SECTIONS)
        sections.update({c.name:c for c in map(validate_custom_section,model.custom_sections)})
        verify_declared(bindings(workbench_names(model)),model.metadata.get("published_section_bindings"))
        sections=with_selected(sections,workbench_names(model))
        if any(m.section not in sections for m in model.members):raise ValueError("Missing declared geometry section properties.")
    else:
        ready=validate_solve_ready(model)
        sections=ready["sections"]
    method=str(model.metadata.get("analysis_method","linear")).lower()
    if not geometry and model.design_opts.get("timoshenko_temperature_loads"):
        raise ValueError("STAAD action export requires member temperature load support; Geometry only is available.")
    nonlinear=method!="linear"
    unilateral=any(v is not None for s in model.supports for v in s.spring_directions.values())
    if not geometry and nonlinear and opts["source_method"]!="linear_snapshot":
        raise ValueError("Select Linear snapshot for this source analysis method, or Geometry only. No source model change.")
    if not geometry and unilateral and opts["unilateral"]!="bilateral_snapshot":
        raise ValueError("Select Bilateral spring snapshot for directional springs, or Geometry only; not a nonlinear equivalent.")
    # The original project stays untouched. Separate physical-stub local checks
    # are not a beam in the canonical frame; validate their condensed action first.
    if not geometry:check_physical_stubs(model,method)
    hashes=compute_model_hashes(model)
    warnings=[]
    changes=[]
    from core.aisc_benchmark_sections import is_aisc_reference
    aisc_rows={c["name"]:c for c in model.custom_sections if is_aisc_reference(c.get("name"))}
    if any(is_aisc_reference(m.section) for m in model.members):
        warnings.append("AISC v16 project source-bound W profiles: elastic PRIS properties only; AISC/BS/EN resistance and licensed STAAD execution not qualified.")
    if geometry:changes.append("GEOMETRY_ONLY: no loads, combinations, supports with directional behavior or analysis commands.")
    if nonlinear and not geometry:changes.append("LINEAR_SNAPSHOT: source method "+method+" not transferred; not an equivalent nonlinear result.")
    if unilateral and not geometry:changes.append("BILATERAL_SPRING_SNAPSHOT: directional spring activation not transferred.")
    if geometry:warnings.extend(gaps)
    if model.foundations:warnings.append("Foundation/baseplate checks are outside the frame analysis export.")
    if model.sleepers:warnings.append("Sleeper calculations are separate; sleeper-target loads are not frame loads.")
    if model.metadata.get("physical_stubs"):warnings.append("Equivalent host actions retained; physical-stub local checks/geometry not exported.")
    basis=model.metadata.get("environmental_load_basis") or {}
    if basis and basis.get("profile_id")!="PROJECT_INPUT":warnings.append("Unqualified environmental code intent is not converted to a STAAD code generator; only actual modeled actions are exported.")
    warnings.append("Prismatic elastic properties only; no STAAD CHECK CODE, capacity, connection, foundation or dynamic analysis.")
    warnings.append("STAAD executable import and independent result reconciliation are not yet verified.")
    ports={p.id:p for p in model.joint_ports}
    referenced={x for m in model.members for x in (m.ni_port,m.nj_port)}
    referenced.update(s.port_id for s in model.supports)
    referenced.update(l.target_id for l in model.interface_loads if l.target_type=="port")
    node_rows=[p for p in model.joint_ports if p.id in referenced]
    node_map={p.id:i for i,p in enumerate(node_rows,1)}
    member_map={m.id:i for i,m in enumerate(model.members,1)}
    members={m.id:m for m in model.members}
    omitted=[p.id for p in model.joint_ports if p.id not in referenced]
    lines=[]
    rounding=[]
    precision=None if opts["precision"]=="roundtrip" else 12
    def emit(line):
        if not line.isascii() or len(line)>LIMIT or "\n" in line or "\r" in line:
            raise ValueError("STAAD input line cannot be expressed within 79 columns; select Engineering precision or review the numeric range.")
        lines.append(line)
    def number_line(prefix, values, suffix="", keys=None, precision_override=None):
        # Use the shortest roundtrip numbers by default; explicit engineering
        # precision is an option, not a silent mutation of the original model.
        digits=precision if precision_override is None else precision_override
        vals=[_num(v,digits) for v in values]
        words=vals if keys is None else [str(k)+" "+x for k,x in zip(keys,vals)]
        line=" ".join([prefix,*words,*([suffix] if suffix else [])])
        if len(line)>LIMIT and digits is not None:
            # The explicit engineering option can fit a long PRIS/coordinate
            # line without violating the announced 1e-8 relative tolerance.
            for d in range(11,8,-1):
                vals=[_num(v,d) for v in values]
                words=vals if keys is None else [str(k)+" "+x for k,x in zip(keys,vals)]
                line=" ".join([prefix,*words,*([suffix] if suffix else [])])
                if len(line)<=LIMIT:break
        emit(line)
        for v,t in zip(values,vals):
            if float(t)!=float(v):rounding.append({"line":len(lines),"source":float(v),"emitted":float(t)})
    def mapped_num(v,category):
        token=_num(v,precision)
        if float(token)!=float(v):rounding.append({"category":category,"source":float(v),"emitted":float(token)})
        return token
    def list_line(prefix,pairs):
        # Bentley continuation permitted for load combination lists and support lines.
        s=prefix
        for pair in pairs:
            t=str(pair)
            if len((s+" "+t).strip())>LIMIT-2:
                emit(s.strip()+" -");s=""
            s=(s+" "+t).strip()
        if s:emit(s)
    emit("STAAD SPACE")
    emit("* STEELSECTIONS FRAME INPUT - NOT STAAD OR CODE QUALIFIED")
    emit("INPUT WIDTH 79")
    emit("UNIT METER KN")
    emit("SET SHEAR")
    emit("JOINT COORDINATES")
    nodes=[]
    for p in node_rows:
        number_line(str(node_map[p.id]),p.xyz_m)
        nodes.append({"source_id":p.id,"staad_id":node_map[p.id],"xyz_m":list(p.xyz_m)})
    emit("MEMBER INCIDENCES")
    for m in model.members:emit(f"{member_map[m.id]} {node_map[m.ni_port]} {node_map[m.nj_port]}")
    emit("MEMBER PROPERTY")
    member_rows=[]
    for m in model.members:
        sec=sections[m.section];iy,iz=(sec.Ixx,sec.Iyy) if m.rotated_90 else (sec.Iyy,sec.Ixx)
        number_line(f"{member_map[m.id]} PRIS",(sec.A,sec.J,iy,iz),keys=("AX","IX","IY","IZ"))
        a,b=ports[m.ni_port].xyz_m,ports[m.nj_port].xyz_m
        length=math.dist(a,b)
        horizontal=math.hypot(b[0]-a[0],b[2]-a[2])/length
        if 0<horizontal<=1e-12:raise ValueError("Near-vertical member axis is ambiguous for STAAD BETA; review geometry.")
        axes=member_axes(a,b,m.rotation_deg).tolist()
        truss=authored_truss(m)
        if truss:
            ri,rj=[False]*6,[False]*6
        elif m.pinned:
            ri,rj=[False,False,False,True,True,True],[False,False,False,False,True,True]
        else:
            ri,rj=list(m.releases_i),list(m.releases_j)
        member_rows.append({"source_id":m.id,"staad_id":member_map[m.id],"i":node_map[m.ni_port],"j":node_map[m.nj_port],
          "source_section":m.section,"section_source":sec.source,"A_m2":sec.A,"J_m4":sec.J,"Iy_m4":iy,"Iz_m4":iz,
          "mass_kg_m":sec.mass_kg_m,"rotated_90":m.rotated_90,"beta_deg":m.rotation_deg,"axes_rows":axes,"length_m":length,
          "release_start":ri,"release_end":rj,"physical_span_id":m.physical_span_id or m.id,
          **({"member_kind":"TRUSS"} if truss else {}),
          **({"section_source_line":sec.source_line,"aisc_source_row_sha256":aisc_rows[m.section]["source_row_sha256"],"aisc_source_csv_sha256":aisc_rows[m.section]["source_csv_sha256"],"elastic_reference_only":True} if m.section in aisc_rows else {})})
    emit("CONSTANTS")
    E=model.analysis.elastic_modulus_mpa*1000
    nu=model.analysis.poisson_ratio
    G=E/(2*(1+nu))
    number_line("E",[E],"ALL")
    if .01<=nu<=.499:number_line("POISSON",[nu],"ALL")
    else:number_line("G",[G],"ALL")
    number_line("DENSITY",[77],"ALL")
    for r in member_rows:
        if r["beta_deg"]:number_line("BETA",[r["beta_deg"]],f"MEMBER {r['staad_id']}")
    truss_ids=[str(r["staad_id"]) for r in member_rows if r.get("member_kind")=="TRUSS"]
    if truss_ids:
        emit("MEMBER TRUSS")
        list_line("",truss_ids)
    release_lines=[]
    for r in member_rows:
        for end,flags in (("START",r["release_start"]),("END",r["release_end"])):
            names=[x for x,v in zip(COMP,flags) if v]
            if names:release_lines.append(f"{r['staad_id']} {end} "+" ".join(names))
    if release_lines:
        emit("MEMBER RELEASE")
        for s in release_lines:emit(s)
    supports=[]
    # Geometry mode still provides bilateral restraints and releases but avoids
    # inventing a directional spring mapping. Directional spring records remain in the map.
    if model.supports:emit("SUPPORTS")
    for sp in model.supports:
        fixed=list(sp.restraint_6dof);spring=dict(sp.spring_stiffness_6dof or {})
        omitted_springs=[]
        if geometry:
            omitted_springs=[d for d in spring if sp.spring_directions.get(d) is not None]
            spring={d:k for d,k in spring.items() if d not in omitted_springs}
        # Bentley TR.27.1: rotational support spring constants are
        # moment per degree; canonical analysis is moment per radian.
        # Free non-spring DOFs must precede all spring tokens.
        free_tokens=[];spring_tokens=[];emitted={};spring_units={}
        for d,c,f in zip(DOF,COMP,fixed):
            if not f:
                if d in spring:
                    rot=d.startswith("R")
                    value=spring[d]*(math.pi/180 if rot else 1.)
                    token=mapped_num(value,"rotational_spring_per_degree" if rot else "translational_spring_per_m")
                    emitted[d]=float(token)
                    spring_units[d]={"source_unit":"kNm/rad" if rot else "kN/m","staad_unit":"kNm/degree" if rot else "kN/m","source_value":spring[d],"emitted_value":float(token)}
                    spring_tokens.append("K"+c+" "+token)
                else:free_tokens.append(c)
        tokens=free_tokens+spring_tokens
        n=node_map[sp.port_id]
        if all(fixed):emit(f"{n} FIXED")
        elif fixed==[True,True,True,False,False,False] and not spring:emit(f"{n} PINNED")
        elif any(fixed) or spring:list_line(f"{n} FIXED BUT",tokens)
        else: warnings.append(f"Support {sp.id} has no active restraint; no fictitious support emitted.")
        supports.append({"source_id":sp.id,"node":n,"fixed":fixed,"source_springs":dict(sp.spring_stiffness_6dof or {}),
                         "emitted_springs":emitted,"spring_units":spring_units,"source_directions":sp.spring_directions,"omitted_directional_springs":omitted_springs})
    if any(d.startswith("R") for sp in supports for d in sp["emitted_springs"]):warnings.append("Rotational support springs converted from canonical kNm/rad to STAAD kNm/degree (× π/180; Bentley TR.27.1).")
    active={c for l in model.interface_loads for c in l.actions_by_case}
    active.update(c for l in model.member_line_loads for c in l.actions_by_case)
    has_hydro="H" in active
    sw_cases=("D","H") if has_hydro else ("D",)
    ul,sl=({}, {}) if geometry else ((model.load_combinations["ULS"],model.load_combinations["SLS"]) if model.load_combinations and "ULS" in model.load_combinations and "SLS" in model.load_combinations else load_combinations(model.analysis,has_hydro,"E" in active))
    coverage=action_case_coverage(model,ul,sl) if not geometry else None
    if coverage and coverage['omitted_from_all']:
        warnings.append('Nonzero action cases absent from every exported named combination: '+', '.join(coverage['omitted_from_all'])+'. Primary loads remain exported; incomplete envelope is not an accepted comparison.')
    primary=list(dict.fromkeys([*sorted(active),*(sw_cases if model.metadata.get("include_self_weight",True) else ()),*(c for group in (ul,sl) for v in group.values() for c in v)]))
    pmap={c:i for i,c in enumerate(primary,1)}
    combos=[{"group":g,"source_name":c,"staad_id":len(primary)+i,"factors":f} for i,(g,c,f) in enumerate([(g,c,f) for g,group in (("ULS",ul),("SLS",sl)) for c,f in group.items()],1)]
    if len(primary)+len(combos)>=100000:raise ValueError("STAAD case number limit exceeded")
    joint=defaultdict(lambda:defaultdict(list));point=defaultdict(lambda:defaultdict(list));uniform=defaultdict(lambda:defaultdict(list))
    source_actions=[];excluded_loads=[];gravity=[]
    line_rows=defaultdict(list);line_source=[]
    for ld in (() if geometry else model.interface_loads):
        if ld.target_type=="sleeper":
            excluded_loads.append({"id":ld.id,"target":ld.target_id,"cases":list(ld.actions_by_case),"reason":"separate sleeper domain, not assembled in frame solver"});continue
        for case in ld.actions_by_case:
            a=actions_at_target(ld,case)
            if ld.target_type=="port":
                n=node_map[ld.target_id];xyz=ports[ld.target_id].xyz_m;loc=None
                for c,v in a.items():joint[case][(n,c)].append(v)
                target=n
            else:
                m=members[ld.target_id];start,end=ports[m.ni_port].xyz_m,ports[m.nj_port].xyz_m
                L=math.dist(start,end);loc=member_station_m(ld,L);xyz=_point(start,end,loc/L);target=member_map[ld.target_id]
                for c,v in a.items():point[case][(target,c,loc)].append(v)
            source_actions.append({"load_id":ld.id,"target_type":ld.target_type,"source_target":ld.target_id,"staad_target":target,
                "case":case,"staad_case":pmap[case],"station_m":loc,"xyz_m":list(xyz),"source_reference":ld.action_reference,
                "offset_m":list(ld.eccentricity_xyz_m),"original":ld.actions_by_case[case],"transported_global":a})
    if not geometry:
        for ld in model.member_line_loads:
            member=members[ld.member_id]
            a,b=ports[member.ni_port].xyz_m,ports[member.nj_port].xyz_m
            L=math.dist(a,b);R=member_axes(a,b,member.rotation_deg).T
            for case in ld.actions_by_case:
                intensity=ld.intensity_for(case)
                wa,wb=intensity.global_ends(R)
                F,M=intensity.resultants(a,b,R)
                ident=member_map[ld.member_id]
                x0,x1=L*ld.start_ratio,L*ld.end_ratio
                for k,axis in enumerate(("GX","GY","GZ")):
                    if wa[k]==0 and wb[k]==0:continue
                    if wa[k]==wb[k]:
                        args=[float(wa[k])] if ld.start_ratio==0 and ld.end_ratio==1 else [float(wa[k]),x0,x1]
                        line_rows[case].append((ident,"UNI",axis,args))
                    else:
                        line_rows[case].append((ident,"TRAP",axis,[float(wa[k]),float(wb[k]),x0,x1]))
                line_source.append({"load_id":ld.id,"source_member":ld.member_id,"staad_member":ident,"case":case,"staad_case":pmap[case],
                    "axes":ld.axes,"start_ratio":ld.start_ratio,"end_ratio":ld.end_ratio,"station_m":[x0,x1],
                    "original":{k:list(v) for k,v in ld.actions_by_case[case].items()},"global_start_kn_m":wa.tolist(),"global_end_kn_m":wb.tolist(),
                    "force_kN":F.tolist(),"moment_kNm":M.tolist(),"source_basis":"Bentley TR.32.2 UNI/TRAP, actual global direction; STAAD TRAP internal approximation not independently run"})
        if line_source:warnings.append("Member line-load records use native STAAD UNI/TRAP command syntax, not repeated source point loads; Bentley TRAP internal approximation and licensed STAAD results remain unverified.")
    if not geometry and model.metadata.get("include_self_weight",True):
        for m,r in zip(model.members,member_rows):
            a,b=ports[m.ni_port].xyz_m,ports[m.nj_port].xyz_m
            def node(x):return SimpleNamespace(X=x[0],Y=x[1],Z=x[2])
            distributed=not authored_truss(m) and gravity_uses_distributed(SimpleNamespace(i_node=node(a),j_node=node(b)),m.pinned)
            w=r["mass_kg_m"]*model.analysis.gravity_m_s2/1000
            for case in sw_cases:
                if distributed:uniform[case][(r["staad_id"],"GY")].append(-w)
                else:
                    joint[case][(r["i"],"FY")].append(-.5*w*r["length_m"])
                    joint[case][(r["j"],"FY")].append(-.5*w*r["length_m"])
                gravity.append({"member_id":m.id,"staad_member":r["staad_id"],"case":case,"type":"member_uniform" if distributed else "end_node_equivalent",
                                "w_kN_m":-w,"length_m":r["length_m"],"force_kN":-w*r["length_m"]})
    node_xyz={r["staad_id"]:r["xyz_m"] for r in nodes}
    mem={r["staad_id"]:r for r in member_rows}
    totals={};emitted=[]
    if not geometry:
        for case in primary:
            emit(f"LOAD {pmap[case]} LOADTYPE NONE TITLE SS CASE {pmap[case]}")
            terms=[];jrows=[];mrows=[]
            for (n,c),vs in sorted(joint[case].items()):
                v=math.fsum(vs)
                if v==0:continue
                jrows.append((n,c,v));terms.append((c,v,node_xyz[n]))
            for (n,c,loc),vs in sorted(point[case].items()):
                v=math.fsum(vs)
                if v==0:continue
                r=mem[n];xyz=_point(node_xyz[r["i"]],node_xyz[r["j"]],loc/r["length_m"])
                mrows.append((n,"CON" if c[0]=="F" else "CMOM","G"+c[1],v,loc));terms.append((c,v,xyz))
            for (n,c),vs in sorted(uniform[case].items()):
                v=math.fsum(vs)
                if v==0:continue
                r=mem[n];xyz=_point(node_xyz[r["i"]],node_xyz[r["j"]],.5)
                mrows.append((n,"UNI",c,v,None));terms.append(("F"+c[1],v*r["length_m"],xyz))
            zero=not jrows and not mrows and not line_rows[case]
            if zero:jrows=[(nodes[0]["staad_id"],"FX",0.)]
            if jrows:
                emit("JOINT LOAD")
                for n,c,v in jrows:number_line(f"{n} {c}",[v])
            if mrows or line_rows[case]:
                emit("MEMBER LOAD")
                for n,k,c,v,loc in mrows:number_line(f"{n} {k} {c}",[v] if loc is None else [v,loc])
                for n,k,c,args in line_rows[case]:number_line(f"{n} {k} {c}",args)
            forces=[[],[],[]];moments=[[],[],[]]
            for c,v,x in terms:
                i=COMP.index(c)
                if i<3:
                    f=[0.,0.,0.];f[i]=v;moment=_cross(x,f)
                    for k in range(3):forces[k].append(f[k]);moments[k].append(moment[k])
                else:moments[i-3].append(v)
            for ld in line_source:
                if ld["case"]==case:
                    for i in range(3):forces[i].append(ld["force_kN"][i]);moments[i].append(ld["moment_kNm"][i])
            totals[case]={"force_kN":[math.fsum(v) for v in forces],"moment_kNm":[math.fsum(v) for v in moments]}
            emitted.append({"source_name":case,"staad_id":pmap[case],"zero_case":zero,"joint_rows":len(jrows),"member_rows":len(mrows)+len(line_rows[case]),**totals[case]})
        for r in combos:
            emit(f"LOAD COMB {r['staad_id']} TITLE SS {r['group']} {r['staad_id']}")
            factors=r["factors"];list_line("",[f"{pmap[c]} {mapped_num(v,'combination_factor')}" for c,v in factors.items()])
            for k in ("force_kN","moment_kNm"):
                r["applied_"+k]=[math.fsum(totals[c][k][i]*v for c,v in factors.items()) for i in range(3)]
                r["expected_support_resultant_"+k]=[-x for x in r["applied_"+k]]
        emit("PERFORM ANALYSIS PRINT STATICS CHECK")
        if opts["print_results"]:
            emit("PRINT SUPPORT REACTION")
            emit("PRINT JOINT DISPLACEMENTS")
            emit("PRINT MEMBER FORCES")
    emit("FINISH")
    std="\r\n".join(lines)+"\r\n"
    if rounding:warnings.append("Configured numeric formatting rounded values; exact source and emitted values are retained in the map. Reconcile before use.")
    if opts["precision"]=="engineering":changes.append("ENGINEERING_PRECISION: numeric serialization uses 12 significant figures, fitted to 79 columns if necessary.")
    if not geometry and not changes:scope="LINEAR_FRAME_INPUT_CANDIDATE"
    elif geometry:scope="GEOMETRY_ONLY_NOT_ANALYSIS_INPUT"
    else:scope="CONFIGURED_LINEAR_SNAPSHOT_NOT_EQUIVALENCE"
    mapping={"schema":SCHEMA,"status":scope,"external_validation":"STAAD_PRO_NOT_RUN","source_project_id":model.project_id,"source_input_sha256":hashes["canonical_sha256"],"source_hashes":hashes,"std_sha256":_sha(std.encode("ascii")),"options":opts,
      "source_method":method,"load_case_coverage":coverage,"material":{"E_kN_m2":E,"G_kN_m2":G,"poisson_ratio":nu,"density_kN_m3":77,"shear_deformation":"not modelled; SET SHEAR"},
      "nodes":nodes,"members":member_rows,"supports":supports,"primary_cases":emitted,"combinations":combos if not geometry else [],"source_actions":source_actions if not geometry else [],"self_weight":gravity if not geometry else [],
      "omitted":{"inactive_ports":omitted,"foundations":[f.id for f in model.foundations],"sleepers":[s.id for s in model.sleepers],"sleeper_loads":excluded_loads,"all_loads_and_combinations":geometry},
      "warnings":warnings,"configuration_differences":changes,"numeric_rounding":rounding,
      "reconciliation":{"reference":"Use exact unchanged SteelSections source analysis JSON input_sha256 and mapped STAAD node/member/case IDs. Actual STAAD run not performed.",
      "comparison_eligible":scope=="LINEAR_FRAME_INPUT_CANDIDATE" and not rounding and not (coverage and coverage["omitted_from_all"]),"force_moment_origin_m":[0,0,0],"result_units":"kN, kNm; global reactions; STAAD printed metric joint translations in cm, rotations rad; normalize signed local member end convention via axes_rows before comparison."}}
    if model.member_line_loads:mapping["member_line_loads"]=line_source
    return {"schema":SCHEMA,"std_text":std,"mapping":mapping}
