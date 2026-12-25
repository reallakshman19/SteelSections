"""Independent validation of additive A1/A2 receipts in matched legacy replays."""
import math

def same(a,b):
    return math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8)

def member_length(m):
    return math.dist([m[k+"i_m"] for k in "xyz"],[m[k+"j_m"] for k in "xyz"])

def validate_rigid_pad_witnesses(result, model):
    """Independently integrate the existing affine contact polygon by edge
    moments (Green's theorem), not the production triangle integration. Only
    after result/geometry/signed-case parity is established remove the one
    new review receipt from the comparator's cloned dictionary.
    """
    foundations={f["id"]:f for f in model.get("foundations",[])}
    checked=held=0
    def vector(actual,expected):
        assert isinstance(actual,(tuple,list)) and len(actual)==len(expected)
        assert all(type(x) in (int,float) and math.isfinite(x) and same(x,y) for x,y in zip(actual,expected)),(actual,expected)
    for fid,fd in result.get("component_design",{}).get("foundations",{}).items():
        for name,case in fd.get("cases",{}).items():
            if "soil_contact" not in case:
                assert "rigid_contact_stability_geometry" not in case,(fid,name)
                continue
            assert fid in foundations,(fid,name)
            f=foundations[fid]; B,L=f["B_m"],f["L_m"]
            c=case["soil_contact"]; w=case.get("rigid_contact_stability_geometry")
            assert isinstance(w,dict) and w.get("engineering_qualified") is False and w.get("reason"),(fid,name,w)
            if c["status"]!="EQUILIBRIUM":
                assert w["status"]=="NOT_EVALUATED" and set(w)=={"status","engineering_qualified","reason"},(fid,name,w)
                held+=1
            else:
                assert w["status"]=="REVIEW_RIGID_CONTACT_GEOMETRY_ONLY",(fid,name,w)
                assert set(w)=={"status","engineering_qualified","reason","normal_kn","pressure_centroid_relative_xz_m","pressure_centroid_world_xz_m","centroid_to_footprint_edge_m","pressure_first_moment_xz_knm","pressure_force_first_moment_residual","contact_area_m2","contact_fraction","reported_underside_moment_xyz_knm"},(fid,name,w)
                assert B>0 and L>0 and len(c["vertices"])>=3
                a,b,d=c["pressure_coefficients"];px=2*b/B;pz=2*d/L
                pts=[(x*B/2,z*L/2) for x,z in c["vertices"]]
                assert all(abs(x)<=B/2+1e-8 and abs(z)<=L/2+1e-8 and a+px*x+pz*z>=-1e-8 for x,z in pts),(fid,name,pts)
                # Polygon area and raw moments, sign normalized for either winding.
                A=X=Z=XX=ZZ=XZ=0.
                for (x,z),(u,v) in zip(pts,pts[1:]+pts[:1]):
                    k=x*v-u*z;A+=k/2;X+=k*(x+u)/6;Z+=k*(z+v)/6
                    XX+=k*(x*x+x*u+u*u)/12;ZZ+=k*(z*z+z*v+v*v)/12
                    XZ+=k*(2*x*z+x*v+u*z+2*u*v)/24
                if A<0:A,X,Z,XX,ZZ,XZ=(-q for q in (A,X,Z,XX,ZZ,XZ))
                N=a*A+px*X+pz*Z;Qx=a*X+px*XX+pz*XZ;Qz=a*Z+px*XZ+pz*ZZ
                P=case["net_compression_kn"];M=case["moment_at_underside_knm"]
                assert A>0 and N>0 and P>0,(fid,name,A,N,P)
                assert same(N,P) and same(Qx,M[2]) and same(Qz,-M[0]),(fid,name,N,P,Qx,M[2],Qz,M[0])
                assert same(A/(B*L)*100,c["area_pct"]),(fid,name,A,c["area_pct"])
                assert same(w["normal_kn"],N) and same(w["contact_area_m2"],A) and same(w["contact_fraction"],A/(B*L))
                cx,cz=Qx/N,Qz/N;ox,oz=f["center_xz_m"]
                vector(w["pressure_first_moment_xz_knm"],[Qx,Qz]);vector(w["reported_underside_moment_xyz_knm"],M)
                vector(w["pressure_centroid_relative_xz_m"],[cx,cz]);vector(w["pressure_centroid_world_xz_m"],[ox+cx,oz+cz])
                vector(w["centroid_to_footprint_edge_m"],[B/2-abs(cx),L/2-abs(cz)])
                vector(w["pressure_force_first_moment_residual"],[N-P,Qx-M[2],Qz+M[0]])
                checked+=1
            # Original exported payload is not passed here; result_body clones it.
            del case["rigid_contact_stability_geometry"]
    return {"rigid_contact_geometry_cases":checked,"rigid_contact_geometry_held_cases":held}

def validate_and_remove_audit_receipts(result, model):
    """Only verified additive fields are removed. All original fields still compare."""
    receipt={}
    absolute=result.pop("absolute_translation_screen")
    assert same(absolute["max_mm"],result["max_defl_mm"])
    assert same(absolute["limit_mm"],result["defl_limit_mm"])
    assert absolute["status"]==("FAIL" if absolute["max_mm"]>absolute["limit_mm"] else "PASS")
    spans=result.pop("physical_span_serviceability")
    groups={}
    for m in model["members"]:
        groups.setdefault(m.get("physical_span_id") or m["id"],[]).append(m)
    expected={k:v for k,v in groups.items() if any(m.get("is_cantilever") or m["role"] in {"beam","girder","tie"} for m in v)}
    assert {s["span_id"] for s in spans["spans"]}==set(expected)
    for s in spans["spans"]:
        group=expected[s["span_id"]]
        assert set(s["member_ids"])=={m["id"] for m in group}
        if s["status"]=="NOT_EVALUATED":
            assert s["reason"] and not s["cases"]
            continue
        assert set(s["cases"])==set(result["combination_factors"]["SLS"])
        ratio=model["analysis"]["cantilever_deflection_ratio" if group[0].get("is_cantilever") else "portal_deflection_ratio"]
        assert same(s["span_length_m"],sum(member_length(m) for m in group))
        assert same(s["entered_ratio"],ratio) and same(s["limit_mm"],1000*s["span_length_m"]/ratio)
        for name,c in s["cases"].items():
            assert c["coverage"]=="CONTINUOUS" and not c["withheld_member_ids"],(s["span_id"],name,c)
            assert same(math.hypot(*c["relative_global_mm"]),c["max_mm"])
            assert same(c["ur"],c["max_mm"]/s["limit_mm"])
            assert c["status"]==("FAIL" if c["max_mm"]>s["limit_mm"] else "PASS")
            assert c["diagnostic_ur"] is None
            if c["member_id"] is not None:
                m=next(m for m in group if m["id"]==c["member_id"])
                assert -1e-8<=c["station_m"]<=member_length(m)+1e-8
        assert s["status"]==("FAIL" if any(c["status"]=="FAIL" for c in s["cases"].values()) else "PASS")
    st=[s["status"] for s in spans["spans"]]
    assert spans["status"]==("FAIL" if "FAIL" in st else "REVIEW" if any(v=="NOT_EVALUATED" for v in st) else "PASS" if st else "NOT_EVALUATED")
    ds=result.pop("deflection_status")
    assert ds==("FAIL" if "FAIL" in (absolute["status"],spans["status"]) else "REVIEW" if spans["status"]=="REVIEW" else "PASS")
    assert result["defl_ok"]=={"PASS":True,"FAIL":False}.get(ds)
    receipt["physical_span_count"]=len(st)
    receipt["span_status"]=spans["status"]
    receipt["absolute_status"]=absolute["status"]
    receipt["deflection_status"]=ds
    lc=result.pop("load_case_coverage",None)
    if lc is not None:
        active={case for l in model["interface_loads"] for case,values in l["actions_by_case"].items() if any(values.values())}
        if model["metadata"].get("include_self_weight",True) and model["members"]:active.add("D")
        membership={g:{c:sorted(n for n,f in combos.items() if f.get(c,0)!=0) for c in sorted(active)} for g,combos in result["combination_factors"].items()}
        absent={g:sorted(c for c,names in m.items() if not names) for g,m in membership.items()}
        omitted=sorted(c for c in active if all(c in n for n in absent.values()))
        explicit=bool(model.get("load_combinations")) or bool(model["analysis"].get("combinations_json","").strip())
        assert lc["actual_nonzero_cases"]==sorted(active)
        assert lc["combination_membership"]==membership and lc["absent_by_group"]==absent and lc["omitted_from_all"]==omitted
        assert lc["policy"]==("EXPLICIT_PROJECT_REGISTER" if explicit else "LEGACY_GENERATED_POLICY")
        assert lc["code_basis"]==model["code_basis"] and lc["status"]==("NOT_EVALUATED" if omitted else "REVIEW" if any(absent.values()) or not explicit else "PASS")
        assert not omitted,"Matched legacy journeys changed coverage: explicit reconciliation required"
        receipt["load_case_coverage"]=lc["status"]
    mb=result.pop("material_stiffness_basis",None)
    if mb is not None:
        assert mb["code_basis"]==model["code_basis"] and same(mb["actual_E_mpa"],model["analysis"]["elastic_modulus_mpa"])
        assert mb["declared"]==model["metadata"].get("elastic_modulus_basis")
        ref=mb["reference"]
        if ref is not None:assert mb["matches_reference"]==same(mb["actual_E_mpa"],ref["E_mpa"])
        receipt["stiffness_basis_status"]=mb["status"]
    fields=result.pop("member_diagram_fields",None)
    if fields is not None:
        assert fields["schema"]=="steel-sections/member-fields-v1"
        assert set(fields["members"])==set(result["members"])
        assert fields["components"]==["N_compression_kn","Vy_kn","Vz_kn","T_knm","M_major_knm","M_minor_knm"]
        assert fields["displacements"]==["dx_mm","dy_mm","dz_mm"]
        combinations=set(result["combination_factors"]["ULS"])|set(result["combination_factors"]["SLS"])
        count=0
        def value(c,t):
            return sum(a*t**i for i,a in enumerate(c))
        def all_values(c,t,expected):
            return all(same(value(p,t),q) for p,q in zip(c,expected))
        for mid,rows in fields["members"].items():
            assert set(rows)==combinations
            m=next(m for m in model["members"] if m["id"]==mid)
            for case,field in rows.items():
                assert field["status"]=="CONTINUOUS_LINEAR", (mid,case,field)
                segs=field["segments"]
                assert segs and same(segs[0]["x0_m"],0) and same(segs[-1]["x1_m"],member_length(m))
                assert all(same(a["x1_m"],b["x0_m"]) for a,b in zip(segs,segs[1:]))
                for seg in segs:
                    assert seg["x1_m"]>seg["x0_m"] and len(seg["f"])==6 and len(seg["d"])==3
                    assert all(1<=len(c)<=n and all(math.isfinite(v) for v in c) for c,n in zip(seg["f"]+seg["d"],[3,3,3,1,4,4,4,6,6]))
                if case in result["combination_factors"]["ULS"]:
                    samples=result["members"][mid]["combo_forces"][case]["signed_station_actions"]
                    for cut in samples:
                        x=cut["x_m"];expected=[cut["section"][k] for k in fields["components"]]
                        candidates=[seg for seg in segs if seg["x0_m"]-1e-8<=x<=seg["x1_m"]+1e-8]
                        assert any(all_values(seg["f"],(x-seg["x0_m"])/(seg["x1_m"]-seg["x0_m"]),expected) for seg in candidates),(mid,case,cut)
                for end,seg,t in (("i",segs[0],0),("j",segs[-1],1)):
                    node=m["n"+end+"_port"];global_d=result["node_displacements_all"][case][node][:3]
                    assert same(math.hypot(*(value(c,t) for c in seg["d"])),1000*math.hypot(*global_d)),(mid,case,end)
                count+=len(segs)
        receipt["native_polynomial_intervals"]=count
    receipt.update(validate_rigid_pad_witnesses(result,model))
    return receipt
