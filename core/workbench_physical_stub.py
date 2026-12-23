"""Exact first-order host-load condensation; no stiffness, bracing or modal credit."""
from __future__ import annotations

import math

import numpy as np

from core.bs_sections import BS_SECTIONS
from core.published_supplement import with_selected
from core.workbench_actions import actions_at_target

BASIS = "free_stub_first_order_condensation_v1"
LABEL = "Physical stub · "
SCOPE = ("First-order equivalent loads only. The offset arm is idealised rigid and massless. "
         "Local values are raw-case elastic bending/axial components relative to the base, not absolute motion "
         "or a weld, face or stability check. Stub self-weight, shear/warping deflection, dynamics and second-order behaviour are excluded.")
PROPS = ("A", "Ixx", "Iyy", "Zxx", "Zyy", "mass_kg_m")


def _vec(value):
    a = np.asarray(value, dtype=float)
    if a.shape != (3,) or not np.isfinite(a).all():
        raise ValueError("invalid physical datum")
    return a


def _same(a, b):
    return np.allclose(_vec(a), _vec(b), atol=1e-9, rtol=0)


def check_physical_stubs(model, method):
    """Validate source binding and independently calculate current local receipts."""
    by_id = {l.id: l for l in model.interface_loads}
    records = model.metadata.get("physical_stubs", {})
    if not isinstance(records, dict):
        raise ValueError("Physical stub receipts must be keyed by their canonical load ID")
    guarded = {l.id for l in model.interface_loads if l.label.startswith(LABEL)}
    if guarded - records.keys():
        raise ValueError("Physical stub load is missing its source binding; remove its equivalent load or restore the receipt")
    active = records.keys() & by_id.keys()
    if active and method != "linear":
        raise ValueError("Physical stub equivalent loads support linear analysis only. Remove/deactivate these loads, or use an explicitly linear model. The independent original frame is unchanged.")
    result = {}
    host_by_id = {m.id: m for m in model.members}
    custom_names = {c.get("name") for c in model.custom_sections if isinstance(c, dict)}
    for lid, r in records.items():
        if lid not in active:
            result[lid] = {"status": "NOT_EVALUATED", "reason": "Equivalent load absent; stored geometry is not active"}
            continue
        try:
            l = by_id[lid]
            if not isinstance(r, dict) or r.get("basis") != BASIS or r.get("load_id") != lid or lid not in guarded:
                raise ValueError("unrecognised or altered load/receipt identity")
            h = host_by_id.get(r.get("host_id"))
            if not h or h.pinned or h.section != r["host_section"] or h.rotated_90 != r["host_rotated_90"] or h.rotation_deg != r["host_rotation_deg"]:
                raise ValueError("host member/section/orientation changed")
            from core.published_supplement import is_elastic_reference
            if is_elastic_reference(h.section) or is_elastic_reference(r.get("stub_section")):
                raise ValueError("Elastic reference local stub/host face not qualified; use centreline loads")
            if h.section in custom_names or r.get("stub_section") in custom_names:
                raise ValueError("model-embedded custom section shadows the sourced analytical host or stub section")
            a, b = (h.xi_m, h.yi_m, h.zi_m), (h.xj_m, h.yj_m, h.zj_m)
            if not (_same(a, r["host_i_m"]) and _same(b, r["host_j_m"])):
                raise ValueError("host end geometry changed")
            Lh = h.length_m
            s = float(r["host_station_mm"]) / 1000
            root = _vec(a) + (_vec(b)-_vec(a))*s/Lh
            if (not 1e-6 < s < Lh-1e-6 or not _same(root,r["host_xyz_m"]) or not _same(root,l.xyz_m)
                    or l.target_type!="member" or l.target_id!=h.id or l.station_ratio is None
                    or not math.isclose(l.station_ratio,s/Lh,abs_tol=1e-12,rel_tol=0)
                    or l.action_reference!="interface" or l.actions_by_case!=r["raw_actions_by_case"]):
                raise ValueError("canonical target or raw signed actions changed")
            u,v,w = (_vec(r[k]) for k in ("axial_axis_global","major_axis_global","minor_axis_global"))
            if any(list(x) not in ([1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]) for x in (u,v,w)) or not _same(np.cross(u,v),w):
                raise ValueError("invalid signed principal-axis basis")
            base, tip, force_point = (_vec(r[k]) for k in ("base_xyz_m","tip_xyz_m","force_xyz_m"))
            length = float(r["height_mm"])/1000
            if not math.isfinite(length) or length<.02 or not _same(tip,base+length*u) or not _same(force_point-root,l.eccentricity_xyz_m):
                raise ValueError("tip geometry or load eccentricity changed")
            face = r["face_source"]
            if face.get("mode") == "top_flange_center":
                hsec = BS_SECTIONS.get(h.section)
                if (not hsec or hsec.section_type not in ("UC","UB") or abs(b[1]-a[1])>1e-6 or h.rotated_90
                        or abs(math.remainder(h.rotation_deg,180))>1e-8 or not _same(u,[0,1,0])
                        or not _same(base,root+[0,hsec.D/2,0]) or face.get("section")!=h.section
                        or face.get("depth_m")!=hsec.D or face.get("source")!=hsec.source or face.get("source_line")!=hsec.source_line):
                    raise ValueError("automatic top flange datum is no longer valid")
            elif face.get("mode") == "explicit":
                hsec = with_selected(BS_SECTIONS,(h.section,)).get(h.section)
                if (not hsec or abs((base-root) @ (_vec(b)-_vec(a))/Lh)>1e-6
                        or np.linalg.norm(base-root)>math.hypot(hsec.D,hsec.B)/2+1e-6):
                    raise ValueError("measured base is outside the host cross-section envelope")
            else:
                raise ValueError("unsupported physical face source")
            name = r["stub_section"]
            sec = with_selected(BS_SECTIONS,(name,)).get(name)
            if (not sec or sec.section_type not in ("UC","UB","EA","RHS","SHS","CHS")
                    or r["section_source"]!=sec.source or r["section_source_line"]!=sec.source_line
                    or r["section_properties"]!={k:getattr(sec,k) for k in PROPS}
                    or sec.section_type=="EA" and "principal axes" not in sec.source.lower()
                    or r["E_mpa"]!=model.analysis.elastic_modulus_mpa or r["self_weight_mode"]!="excluded"):
                raise ValueError("catalogue, elastic modulus or self-weight basis changed")
            lever=force_point-tip
            if abs(lever@u)>1e-6 or np.linalg.norm(lever)>math.hypot(sec.D,sec.B)/2+1e-6:
                raise ValueError("force point is outside the stub end cross-section envelope")
            E = model.analysis.elastic_modulus_mpa*1000
            cases = {}
            for case, raw in l.actions_by_case.items():
                f = _vec([raw.get(k,0.) for k in ("FX","FY","FZ")])
                m = _vec([raw.get(k,0.) for k in ("MX","MY","MZ")])
                host = actions_at_target(l,case)
                bt = m+np.cross(force_point-base,f)
                tt = m+np.cross(force_point-tip,f)
                du = f@u*length/(E*sec.A)
                dv = (f@v*length**3/3+(tt@w)*length**2/2)/(E*sec.Iyy)
                dw = (f@w*length**3/3-(tt@v)*length**2/2)/(E*sec.Ixx)
                sigma = np.array([f@u/sec.A,abs(bt@v)/sec.Zxx,abs(bt@w)/sec.Zyy])/1000
                disp = 1000*(du*u+dv*v+dw*w)
                if not np.isfinite(np.r_[bt,sigma,disp]).all():
                    raise ValueError("non-finite local response")
                cases[case] = {"force_global_kn":f.tolist(),"host_moment_global_knm":[host[k] for k in ("MX","MY","MZ")],
                    "base_moment_global_knm":bt.tolist(),"relative_tip_axial_bending_mm":disp.tolist(),
                    "nominal_stress_components_mpa":sigma.tolist(),"nominal_normal_stress_envelope_mpa":float(abs(sigma).sum()),
                    "torsional_demand_knm":float(bt@u)}
            result[lid] = {**r, "scope":SCOPE,"by_case":cases,"status":"REVIEW","connection_status":"NOT_EVALUATED",
                           "coupled_stability_status":"NOT_EVALUATED"}
        except (ValueError, TypeError, OverflowError, ZeroDivisionError, KeyError, AttributeError) as exc:
            raise ValueError(f"Physical stub {lid} is stale: {exc}. Remove the equivalent load or recreate its source binding.") from exc
    return result
