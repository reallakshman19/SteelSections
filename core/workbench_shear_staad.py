"""Separate shear-enabled STAAD input comparator, not the legacy exporter.
Single selected concurrent case, exact axes via global REF point, explicit AY/AZ,
rotational support spring unit conversion. No licensed executable claim.
"""
from __future__ import annotations
import hashlib,math
from collections import defaultdict
import numpy as np
from core.workbench_shear_3d import COMP,DOFS

def export_shear_staad(prep,result,options):
    model,ids,points,elems,props,nodal,fixed,spring,supports,factors=prep
    out=[];rounding=[]
    def num(v):
        v=float(v)
        if not math.isfinite(v):raise ValueError("Nonfinite STAAD input")
        s=format(v,".12g").upper() if v else "0"
        if float(s)!=v:rounding.append([v,float(s)])
        return s
    def emit(s):
        if len(s)>79 or not s.isascii() or "\n" in s:raise ValueError("Shear STAAD command exceeds 79 columns")
        out.append(s)
    def wrap(prefix,tokens):
        s=prefix
        for token in tokens:
            if len((s+" "+token).strip())>77:emit(s+" -");s=""
            s=(s+" "+token).strip()
        emit(s)
    emit("STAAD SPACE");emit("* SHEAR-FLEXIBLE COMPARISON INPUT - NOT LICENSED STAAD VERIFIED")
    emit("INPUT WIDTH 79");emit("UNIT METER KN") # intentionally NO SET SHEAR
    emit("JOINT COORDINATES")
    written_points=[]
    for i,p in enumerate(points,1):
        v=[num(x) for x in p];emit(f"{i} "+" ".join(v));written_points.append(np.array(list(map(float,v))))
    emit("MEMBER INCIDENCES")
    for i,e in enumerate(elems,1):emit(f'{i} {e["i"]+1} {e["j"]+1}')
    emit("MEMBER PROPERTY")
    maprows=[]
    for i,e in enumerate(elems,1):
        p=props[e["id"]]
        vals=[p[k] for k in ("A_m2","J_m4","Iy_m4","Iz_m4","Ay_m2","Az_m2")]
        wrap(f"{i} PRIS",[k+" "+num(v) for k,v in zip(("AX","IX","IY","IZ","AY","AZ"),vals)])
        maprows.append({"staad_id":i,"source_id":e["id"],"start":e["i"]+1,"end":e["j"]+1,**p})
    emit("CONSTANTS")
    E=model.analysis.elastic_modulus_mpa*1000;nu=model.analysis.poisson_ratio;G=E/(2*(1+nu))
    emit(f"E {num(E)} ALL")
    if .01<=nu<=.499:emit(f"POISSON {num(nu)} ALL")
    else:emit(f"G {num(G)} ALL")
    # No STAAD SELFWEIGHT; equivalent explicit member and nodal actions below.
    for i,e in enumerate(elems,1):
        p=points[e["i"]]+max(e["L"],1.)*e["axes"][1]
        v=[num(x) for x in p]
        d=written_points[e["j"]]-written_points[e["i"]]
        if np.linalg.norm(d)<=1e-10:raise ValueError("Rounded STAAD member collapsed")
        x=d/np.linalg.norm(d);y=np.array(list(map(float,v)))-written_points[e["i"]];y-=float(y@x)*x
        if np.linalg.norm(y)<=1e-10:raise ValueError("Rounded STAAD reference axis ambiguous")
        y/=np.linalg.norm(y)
        if max(np.max(abs(x-e["axes"][0])),np.max(abs(y-e["axes"][1])))>1e-8:raise ValueError("STAAD coordinate precision insufficient for orientation")
        emit("REF "+" ".join(v)+f" MEMBER {i}")
        maprows[i-1]["ref_point_xyz_m"]=list(map(float,v))
    releases=[]
    for i,e in enumerate(elems,1):
        for end,flags in (("START",e["rel"][:6]),("END",e["rel"][6:])):
            cc=[k for k,v in zip(COMP,flags) if v]
            if cc:releases.append(f"{i} {end} "+" ".join(cc))
    if releases:
        emit("MEMBER RELEASE")
        for s in releases:emit(s)
    emit("SUPPORTS");supportrows=[]
    for sp in model.supports:
        i=supports[sp.id];flags=sp.restraint_6dof
        free=[];spr=[];mapped={}
        for j,(d,k) in enumerate(zip(DOFS,COMP)):
            if flags[j]:continue
            value=spring[6*i+j]
            if value:
                # STAAD support rotational spring per degree, model per rad.
                emitted=float(value)*(math.pi/180 if j>=3 else 1.)
                spr.append("K"+k+" "+num(emitted));mapped[d]={"source_per_m_or_rad":float(value),"staad_per_m_or_degree":emitted}
            else:free.append(k)
        if all(flags):emit(f"{i+1} FIXED")
        elif any(flags) or spr:wrap(f"{i+1} FIXED BUT",free+spr)
        supportrows.append({"source_id":sp.id,"staad_node":i+1,"fixed":list(flags),"springs":mapped})
    emit("LOAD 1 LOADTYPE NONE TITLE SHEAR COMPARISON")
    joints=defaultdict(list);member=defaultdict(list)
    for i,f in nodal:
        for k,v in zip(COMP,f):
            if v:joints[i+1,k].append(float(v))
    for i,e in enumerate(elems,1):
        for t,f in e["loads"]:
            for k,v in zip(COMP,f):
                if v:member[i,"CON" if k[0]=="F" else "CMOM","G"+k[1],t*e["L"]].append(float(v))
        if e["weight"]:member[i,"UNI","GY",None].append(-e["weight"])
    if joints:
        emit("JOINT LOAD")
        for (i,k),vs in sorted(joints.items()):emit(f"{i} {k} {num(math.fsum(vs))}")
    if member:
        emit("MEMBER LOAD")
        for (i,c,k,t),vs in sorted(member.items()):emit(f"{i} {c} {k} {num(math.fsum(vs))}"+("" if t is None else " "+num(t)))
    if not joints and not member:emit("JOINT LOAD");emit("1 FX 0")
    emit("PERFORM ANALYSIS PRINT STATICS CHECK" if options["method"]=="linear_shear_3d" else "PDELTA 2 ANALYSIS SMALLDELTA PRINT STATICS CHECK")
    for cmd in ("PRINT MEMBER PROPERTIES","PRINT MEMBER INFORMATION","PRINT MATERIAL PROPERTIES","PRINT SUPPORT REACTION","PRINT JOINT DISPLACEMENTS","PRINT MEMBER FORCES","FINISH"):emit(cmd)
    std="\r\n".join(out)+"\r\n"
    return {"schema":"steel-sections/shear-staad-compare/v1","std_text":std,"mapping":{
        "status":"EXTERNAL_RUN_NOT_VERIFIED","std_sha256":hashlib.sha256(std.encode("ascii")).hexdigest(),
        "source_input_sha256":result["input_sha256"],"method":options["method"],"source_combination":options["combination"],"source_factors":factors,"staad_case":1,
        "nodes":[{"source_id":n,"staad_id":i+1,"xyz_m":points[i].tolist()} for i,n in enumerate(ids)],"members":maprows,"supports":supportrows,
        "material":{"E_kN_m2":E,"G_kN_m2":G,"nu":nu},"numeric_rounding":rounding,
        "expected_joint_displacement_m_rad":result["node_displacements_m_rad"],"expected_support_reactions_kn_knm":result["support_reactions_kn_knm"],"expected_member_local_end_actions":{k:v["local_end_actions"] for k,v in result["member_actions"].items()},
        "inactive_rotation_gauges":result["convergence"]["inactive_unloaded_rotation_gauges"],"warnings":["External licensed STAAD not run; compare properties, releases and signed results. Gauge rotations are not physical response; STAAD may handle disconnected DOFs differently.","STAAD printed properties in cm units, joint translations in cm for metric output; normalize and verify exact output headers. Local end force sign basis must be reconciled.","Explicit shear areas, no SET SHEAR. Fixed global REF points align local y; rotational springs kNm/degree converted from kNm/rad.","Finite-step reference is not a converged physical equilibrium method. No design or capacity commands."]}}
