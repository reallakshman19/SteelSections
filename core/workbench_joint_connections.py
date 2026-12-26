"""Explicit non-baseplate connection demand and planar elastic resistance screens.

Member-on-node is negative of the FE local nodal end action. The j-face
outward basis is [-x,y,-z] (right handed), not an absolute-value envelope.
Connection geometry / capacities must be explicitly declared by the owner.
No changes to structural stiffness, releases or existing baseplate design.
"""
import math
import numpy as np

PLANES={"x":(0,1,2),"y":(1,2,0),"z":(2,0,1)}
BASIS="Member-on-connection at explicit face; F in kN, M in kNm. Plane axes normal/u/v; positive normal toward member for x face."
def _vec(x,n):
    if not isinstance(x,(list,tuple)) or len(x)!=n or any(type(a) not in (int,float) or not math.isfinite(a) for a in x):
        raise ValueError(f"Expected {n} finite numbers")
    return np.array(x,dtype=float)

def _positive(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x<=0:raise ValueError("Positive explicit resistance/geometry required")
    return float(x)

def face_actions(ends,end,plane,offset):
    """Recover signed force and couple at the new datum, without double transport."""
    if end not in ("i","j") or plane not in PLANES:raise ValueError("Unknown connection end or plane")
    v=_vec(ends,12)[0:6] if end=="i" else _vec(ends,12)[6:12]
    v=-v.reshape(2,3) # member on connection
    if end=="j":v*=np.array([-1.,1.,-1.])
    v=v[:,PLANES[plane]]
    v[1]-=np.cross(_vec(offset,3)/1000,v[0])
    return v.ravel()

def _centred(action,centroid):
    f=np.array(action[:3])*1000; m=np.array(action[3:])*1e6
    m-=np.cross([0.,*centroid],f)
    return f,m

def _normal_field(matrix,load):
    # Work in dimensionless scaled co-ordinates for large/small groups.
    scale=np.sqrt(np.maximum(np.diag(matrix),1e-30))
    a=matrix/np.outer(scale,scale)
    coeff=np.linalg.lstsq(a,load/scale,rcond=1e-12)[0]/scale
    resid=matrix@coeff-load
    if np.linalg.norm(resid/np.maximum(1.,abs(load)),np.inf)>1e-8:
        raise ValueError("Connection group cannot equilibrate requested normal force/bending")
    return coeff

def weld_group(action,segments,throat,allowable):
    """Constant effective-throat line group; exact line area/first/second moments.

    Normal traction affine in u/v, shear uniform plus Saint-Venant in-plane
    torsional elastic group distribution. Demand on each effective line endpoint
    determines peak resultant. Not plate/web/local flange/fatigue qualification.
    """
    a=_positive(throat);allow=_positive(allowable)
    if not isinstance(segments,list) or not 1<=len(segments)<=200:raise ValueError("1–200 explicit weld line segments required")
    lines=[];seen=set()
    for line in segments:
        v=_vec(line,4).reshape(2,2);length=np.linalg.norm(v[1]-v[0])
        if length<=1e-9:raise ValueError("Zero-length weld line")
        k=tuple(sorted(map(tuple,v)))
        if k in seen:raise ValueError("Duplicate weld line")
        # Collinear overlapping line segments would duplicate throat area.
        for old,_ in lines:
            t=v[1]-v[0];r=old-v[0]
            cross=t[0]*r[:,1]-t[1]*r[:,0]
            if max(abs(cross))<1e-8*length:
                u=np.sort((r@t)/(t@t))
                if min(1.,u[1])-max(0.,u[0])>1e-9:raise ValueError("Overlapping weld lines")
        seen.add(k);lines.append((v,float(length*a)))
    A=sum(w for _,w in lines);cg=sum(w*v.mean(axis=0) for v,w in lines)/A
    f,m=_centred(action,cg)
    G=np.zeros((3,3));J=0.;endpoints=[]
    for line,w in lines:
        u,v=line-cg
        b=np.array([1,u[1],-u[0]]);c=np.array([1,v[1],-v[0]])
        G+=w*(2*np.outer(b,b)+np.outer(b,c)+np.outer(c,b)+2*np.outer(c,c))/6
        J+=w*(u@u+u@v+v@v)/3
        endpoints.append((u,v,w))
    cn=_normal_field(G,np.array([f[0],m[1],m[2]]))
    if J<=1e-18 and abs(m[0])>1e-8:raise ValueError("No weld torsional load path")
    t=m[0]/J if J>0 else 0.
    def stress(q):
        y,z=q
        return np.array([cn@np.array([1,z,-y]),f[1]/A-t*z,f[2]/A+t*y])
    # Independently integrate traction resultant and moments about centroid.
    F=np.zeros(3);M=np.zeros(3);records=[]
    for (u,v,w),(line,_) in zip(endpoints,lines):
        for g in (.5-.5/math.sqrt(3),.5+.5/math.sqrt(3)):
            pt=(1-g)*u+g*v;force=stress(pt)*w/2
            F+=force;M+=np.cross([0.,*pt],force)
        for i,pt in enumerate((u,v)):
            st=stress(pt)
            records.append({"uv_mm":line[i].tolist(),"traction_mpa":st.tolist(),"resultant_mpa":float(np.linalg.norm(st))})
    peak=max(r["resultant_mpa"] for r in records)
    residual=np.r_[(F-f)/1000,(M-m)/1e6]
    eq=bool(max(abs(residual))<=1e-6)
    return {"status":"FAIL" if peak>allow or not eq else "REVIEW","equilibrium_status":"PASS" if eq else "FAIL","ur":peak/allow,"peak_mpa":peak,"resistance_mpa":allow,
            "area_mm2":A,"centroid_uv_mm":cg.tolist(),"J_mm4":J,"centroid_actions":np.r_[f/1000,m/1e6].tolist(),
            "endpoints":records,"equilibrium_residual_kn_knm":residual.tolist(),
            "basis":"Elastic effective throat resultant only; plate, flange, root opening, weld execution and fatigue excluded"}

def bolt_group(action,points,shear_capacity,tension_capacity):
    """Equal bolt stiffness elastic group. Bearing/contact and prying are not assumed.

    In-plane force/torsion equilibrates on actual discrete positions. Normal
    load/bending is qualified for the ideal tensile-only elastic group only if
    all bolt normal forces are nonnegative. Requiring compression/contact does
    not silently give bolts compressive resistance.
    """
    cap_s=_positive(shear_capacity);cap_t=_positive(tension_capacity)
    if not isinstance(points,list) or not 1<=len(points)<=500:raise ValueError("1–500 explicit bolt centres required")
    pts=np.array([_vec(p,2) for p in points])
    if len(set(map(tuple,pts)))!=len(pts):raise ValueError("Duplicate bolt centres")
    cg=pts.mean(axis=0);p=pts-cg;f,m=_centred(action,cg);n=len(p)
    J=float((p*p).sum())
    if J<=1e-18 and abs(m[0])>1e-8:raise ValueError("Bolt group cannot resist in-plane eccentric torque")
    k=m[0]/J if J>0 else 0.
    v=np.column_stack((f[1]/n-k*p[:,1],f[2]/n+k*p[:,0]))/1000
    G=np.column_stack((np.ones(n),p[:,1],-p[:,0]));normal=None;nr=None
    try:
        cn=_normal_field(G.T@G,np.array([f[0],m[1],m[2]]))
        hypothetical=G@cn/1000
        if min(hypothetical)>=-1e-9:normal=np.maximum(hypothetical,0.)
    except ValueError:
        hypothetical=None
    vals=np.linalg.norm(v,axis=1);shear_ur=float(max(vals)/cap_s)
    combined=None
    if normal is not None:
        combined=float(max(vals/cap_s+normal/cap_t)) # conservative project linear screen, not code interaction
        nr=(G.T@normal*1000-np.array([f[0],m[1],m[2]])).tolist()
    torsion=float(sum(p[:,0]*v[:,1]-p[:,1]*v[:,0]))/1000
    residual=[float(v[:,0].sum()-f[1]/1000),float(v[:,1].sum()-f[2]/1000),torsion-m[0]/1e6]
    normal_resid=[nr[0]/1000,nr[1]/1e6,nr[2]/1e6] if nr is not None else None
    eq=max(abs(x) for x in residual+(normal_resid or []))<=1e-6
    return {"status":"FAIL" if shear_ur>1 or (combined is not None and combined>1) or not eq else "NOT_EVALUATED" if normal is None else "REVIEW",
            "equilibrium_status":"FAIL" if not eq else "NOT_EVALUATED" if normal_resid is None else "PASS",
            "ur":max(shear_ur,combined or 0.),"individual_shear_ur":shear_ur,"combined_linear_ur":combined,
            "centroid_uv_mm":cg.tolist(),"J_mm2":J,"centroid_actions":np.r_[f/1000,m/1e6].tolist(),
            "bolts":[{"uv_mm":pt.tolist(),"shear_uv_kn":vv.tolist(),"shear_kn":float(s),
                      "tension_kn":float(normal[i]) if normal is not None else None}
                      for i,(pt,vv,s) in enumerate(zip(pts,v,vals))],
            "hypothetical_bilateral_normal_kn":hypothetical.tolist() if hypothetical is not None and normal is None else None,
            "shear_equilibrium_residual_kn_knm":residual,
            "normal_equilibrium_residual_kn_knm":normal_resid,
            "basis":"Explicit project bolt capacities; equal stiffness, linear interaction screen. No plate bearing/slip/block shear/prying/contact or compression capacity"}

def directional_bearing(bolts,parts):
    """Explicit per-part and sign-specific individual bearing resistance.
    The elliptical utilization is the declared project interaction screen,
    e.g. SCI P364 Example 15. It does not derive bearing capacities from geometry.
    """
    if not parts:return {"status":"NOT_EVALUATED","reason":"Connected plate/web bearing capacities not declared","parts":[]}
    if not isinstance(parts,list) or len(parts)>20:raise ValueError("At most 20 explicit bearing parts")
    out=[];seen=set()
    for spec in parts:
        if not isinstance(spec,dict) or not isinstance(spec.get("name"),str) or not spec["name"].strip() or spec["name"] in seen:
            raise ValueError("Bearing parts need distinct nonblank names")
        seen.add(spec["name"])
        caps={k:(_positive(spec[k]) if spec.get(k) is not None else None) for k in ("u_pos","u_neg","v_pos","v_neg")}
        rows=[]
        for b in bolts:
            vu,vv=b["shear_uv_kn"];terms=[];missing=False
            for axis,force in (("u",vu),("v",vv)):
                if abs(force)<=1e-9:terms.append(0.);continue
                cap=caps[axis+("_pos" if force>0 else "_neg")]
                if cap is None:missing=True
                else:terms.append(force/cap)
            lower=math.hypot(*terms)
            rows.append({"uv_mm":b["uv_mm"],"status":"FAIL" if lower>1 else "NOT_EVALUATED" if missing else "REVIEW",
                         "ur":None if missing else lower,"ur_lower_bound":lower})
        st=[r["status"] for r in rows]
        out.append({"name":spec["name"],"status":"FAIL" if "FAIL" in st else "NOT_EVALUATED" if "NOT_EVALUATED" in st else "REVIEW",
                    "capacity_kn":caps,"bolts":rows,"ur_lower_bound":max(r["ur_lower_bound"] for r in rows)})
    status="FAIL" if any(r["status"]=="FAIL" for r in out) else "NOT_EVALUATED" if any(r["status"]=="NOT_EVALUATED" for r in out) else "REVIEW"
    return {"status":status,"parts":out,"ur_lower_bound":max(r["ur_lower_bound"] for r in out),"basis":"Explicit signed individual bearing capacities, elliptical interaction; no geometric capacity derivation, group net/block/slip or prying checks"}


def bearing_context(model,port):
    """Physical basis of a manually confirmed bearing entry at an internal port.

    Include *all* incident sections and their endpoint geometry, not only the
    member supplying the demand. Relative chords preserve rigid translation;
    loads, load combinations and unrelated members are not resistance inputs.
    Legacy imports lacking this receipt require an explicit reconfirmation.
    """
    p=next(j for j in model.joint_ports if j.id==port)
    custom={c.get("name"):c for c in model.custom_sections}
    from core.published_supplement import bindings
    parts=[]
    for m in model.members:
        if port not in (m.ni_port,m.nj_port):continue
        parts.append({"member_id":m.id,"end":"i" if m.ni_port==port else "j",
                      "other_port_id":m.nj_port if m.ni_port==port else m.ni_port,
                      "section":m.section,"custom_section":custom.get(m.section),
                      **({"published_section_sha256":bindings([m.section])[m.section]} if bindings([m.section]) else {}),
                      "rotation_deg":m.rotation_deg,"rotated_90":m.rotated_90,
                      "chord_xyz_m":[m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m]})
    from core.engineering_db import catalog_sha256_bundle
    return {"version":2,"sections_sha256":catalog_sha256_bundle()["sections_sha256"],
            "code_basis":model.code_basis,"grade":model.grade,"port_id":port,
            "port_offset_xyz_m":list(p.eccentric_offset_xyz_m),"port_kind":p.connection_kind,
            "port_spec":p.spec,"members":sorted(parts,key=lambda v:v["member_id"])}


def _basis_equal(a,b):
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(_basis_equal(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)):
        return len(a)==len(b) and all(_basis_equal(x,y) for x,y in zip(a,b))
    if type(a) in (int,float) and type(b) in (int,float):
        return math.isfinite(a) and math.isfinite(b) and abs(a-b)<=1e-8
    return type(a)==type(b) and a==b


def resistance_for(code,spec,actions,*,bearing_basis_valid=True,bearing_basis_reason=None):
    from core.us_code_basis import US_CODE
    if code==US_CODE:
        from core.us_joint_limits import joint_limits
        return joint_limits(spec,actions)
    mode=spec.get("type")
    if not isinstance(spec.get("reference"),str) or not spec["reference"].strip():raise ValueError("Explicit resistance source/reference required")
    if mode=="weld":
        if code=="EUROCODE_EN1993_EN1992":
            allow=_positive(spec.get("fu_mpa"))/(math.sqrt(3)*_positive(spec.get("beta_w"))*_positive(spec.get("gamma_m2")))
        elif code=="BS5950_BS8110_LEGACY":
            allow=_positive(spec.get("allowable_mpa"))
        else:raise ValueError("Unsupported weld basis")
        return weld_group(actions,spec.get("segments_uv_mm"),spec.get("throat_mm"),allow)
    if mode=="bolt":
        r=bolt_group(actions,spec.get("bolts_uv_mm"),spec.get("shear_capacity_kn"),spec.get("tension_capacity_kn"))
        r["bolt_component_status"]=r["status"]
        if not bearing_basis_valid and spec.get("bearing_parts"):
            # Withhold only stale manual part capacities. The independently
            # computed bolt-group result and any bolt-group FAIL are retained.
            br={"status":"NOT_EVALUATED","parts":[],"reason":bearing_basis_reason,
                "basis":"Manual connected-part bearing context missing or changed; reconfirm capacities"}
        else:
            br=directional_bearing(r["bolts"],spec.get("bearing_parts"))
        r["bearing"]=br
        r["ur"]=max(r["ur"],br.get("ur_lower_bound",0.))
        if br["status"]=="FAIL":r["status"]="FAIL"
        elif br["status"]=="NOT_EVALUATED" and r["status"]!="FAIL":r["status"]="NOT_EVALUATED"
        return r
    raise ValueError("Select explicit weld or bolt group")

def assess_joint_connections(model,fe,ends,uls,*,p_delta=False,physical_equilibrium=None):
    specs=model.design_opts.get("joint_connection_checks",[])
    if not isinstance(specs,list):return {"status":"NOT_EVALUATED","reason":"Connection checks must be a list","checks":[]}
    supports={s.port_id for s in model.supports}
    members={m.id:m for m in model.members}
    incident={}
    for m in model.members:
        incident.setdefault(m.ni_port,[]).append((m.id,"i"))
        incident.setdefault(m.nj_port,[]).append((m.id,"j"))
    candidates=sum(len(values) for port,values in incident.items() if port not in supports and len(values)>=2)
    from collections import Counter
    counts=Counter((s.get("member_id"),s.get("end")) for s in specs if isinstance(s,dict) and isinstance(s.get("member_id"),str) and isinstance(s.get("end"),str))
    result=[]
    for spec in specs:
        key=(spec.get("member_id"),spec.get("end")) if isinstance(spec,dict) else (None,None)
        record={"member_id":key[0],"end":key[1],"status":"NOT_EVALUATED","cases":{}}
        result.append(record)
        try:
            if not isinstance(spec,dict) or key[0] not in members or key[1] not in ("i","j"):raise ValueError("Missing/stale member-end binding")
            if counts[key]>1:raise ValueError("Duplicate member-end connection; neither definition evaluated")
            if spec.get("reconfirm_required") is True:raise ValueError(spec.get("reconfirm_reason") or "Physical connection context changed; reconfirm actual geometry and resistance.")
            m=members[key[0]];port=m.ni_port if key[1]=="i" else m.nj_port
            if port in supports or len(incident[port])<2:raise ValueError("Not a non-baseplate internal joint")
            from core.published_supplement import is_elastic_reference
            if any(is_elastic_reference(members[mid].section) for mid,_ in incident[port]):raise ValueError("Published elastic-reference carrier; local joint resistance not qualified")
            if spec.get("port_id")!=port or spec.get("section")!=m.section or spec.get("code_basis")!=model.code_basis:
                raise ValueError("Connection binding changed: reassign after topology, section or code edit")
            if spec.get("rotation_deg")!=m.rotation_deg or spec.get("rotated_90")!=m.rotated_90:
                raise ValueError("Member section orientation changed: reconfirm connection plane")
            chord=np.array([m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m])
            if not np.allclose(_vec(spec.get("axis_xyz"),3),chord/np.linalg.norm(chord),rtol=0,atol=1e-8):
                raise ValueError("Member axis changed: reconfirm connection plane")
            _vec(spec.get("offset_nuv_mm"),3)
            record.update(port_id=port,section=m.section,type=spec.get("type"),reference=spec.get("reference"),
                          plane=spec.get("plane"),offset_nuv_mm=spec["offset_nuv_mm"],basis=BASIS)
            from core.us_code_basis import US_CODE, jurisdiction_applicability
            if spec.get("connection_context") is not None and not _basis_equal(spec["connection_context"],bearing_context(model,port)):
                raise ValueError("Source-declared connection context changed; reconfirm actual effective geometry and resistance")
            if model.code_basis==US_CODE:
                if jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":raise ValueError("Declared adoption differs from AISC 360-22")
                if model.design_opts.get("us_code_basis",{}).get("method")!="LRFD":raise ValueError("Explicit LRFD workbench scope required")
                if not _basis_equal(spec.get("connection_context"),bearing_context(model,port)):raise ValueError("Source-declared connection geometry context missing or changed; reconfirm")
            binding_valid=True
            binding_reason=None
            if spec.get("type")=="bolt" and spec.get("bearing_parts"):
                binding_valid=_basis_equal(spec.get("bearing_context"),bearing_context(model,port))
                if not binding_valid:
                    binding_reason="Connected-member bearing basis missing or changed; review current sections, catalogue revision, geometry and grade, then reconfirm capacities"
                record["bearing_basis_status"]="CURRENT" if binding_valid else "RECONFIRM_REQUIRED"
                if binding_reason:record["bearing_basis_reason"]=binding_reason
            for case,factors in uls.items():
                action=face_actions(ends[case][m.id],key[1],spec.get("plane"),spec["offset_nuv_mm"])
                cr={"face_actions":action.tolist()}
                record["cases"][case]=cr
                try:cr.update(resistance_for(model.code_basis,spec,action,bearing_basis_valid=binding_valid,bearing_basis_reason=binding_reason))
                except (ValueError,KeyError,TypeError,np.linalg.LinAlgError) as e:cr.update(status="NOT_EVALUATED",reason=str(e),ur=None)
                # Sum true incident member-on-node actions in global axes. Include
                # explicit compiled nodal actions. No baseplate support reactions.
                contributions=[];total=np.zeros(6)
                for mid,e in incident[port]:
                    raw=np.array(ends[case][mid][0:6] if e=="i" else ends[case][mid][6:12])
                    R=fe.members[mid].T()[:3,:3].T
                    g=-np.r_[R@raw[:3],R@raw[3:]]
                    total+=g;contributions.append({"member_id":mid,"end":e,"global_member_on_node":g.tolist()})
                nodal=np.zeros(6)
                for direction,value,load_case in fe.nodes[port].NodeLoads:
                    nodal[("FX","FY","FZ","MX","MY","MZ").index(direction)]+=value*factors.get(load_case,0.)
                total+=nodal
                cr["joint_balance"]={"status":"PASS" if max(abs(total))<=1e-6 else "NOT_EVALUATED" if p_delta else "FAIL",
                    "residual_kn_knm":total.tolist(),"compiled_node_actions":nodal.tolist(),"incident_members":contributions,
                    "basis":"Algebraic nodal balance, not independent global physical P-Delta equilibrium"}
                if cr["joint_balance"]["status"]=="FAIL":cr["status"]="FAIL"
                elif cr["joint_balance"]["status"]=="NOT_EVALUATED" and cr["status"]!="FAIL":cr["status"]="NOT_EVALUATED"
                if model.code_basis==US_CODE and cr.get("clause_checks"):
                    eq=(physical_equilibrium or {}).get(case,{})
                    if eq.get("status")!="PASS" or cr["joint_balance"]["status"]!="PASS":
                        cr.update(diagnostic_ur=cr.get("ur"),ur=None,status="FAIL" if cr["status"]=="FAIL" else "NOT_EVALUATED",demand_integrity=eq)
                        for row in cr["clause_checks"].values():
                            row.update(diagnostic_ur=row.get("ur"),ur=None,status="FAIL" if row["status"]=="FAIL" else "NOT_EVALUATED")
                            if row.get("conservative_screen_ur") is not None:
                                row["diagnostic_conservative_screen_ur"]=row.pop("conservative_screen_ur")
            statuses=[c["status"] for c in record["cases"].values()]
            record["status"]="FAIL" if "FAIL" in statuses else "NOT_EVALUATED" if not statuses or "NOT_EVALUATED" in statuses else "REVIEW"
        except (ValueError,KeyError,TypeError,np.linalg.LinAlgError) as e:record["reason"]=str(e)
    evaluated=sum(r["status"] in {"REVIEW","FAIL"} for r in result)
    return {"status":"FAIL" if any(r["status"]=="FAIL" for r in result) else "NOT_EVALUATED" if evaluated<candidates or any(r["status"]=="NOT_EVALUATED" for r in result) else "REVIEW",
            "candidate_internal_member_ends":candidates,"configured":len(result),"screened":evaluated,
            "checks":result,"basis":"Explicit isolated connection component screens only; unconfigured member ends and limit states remain unverified"}
