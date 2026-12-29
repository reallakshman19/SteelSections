"""Canonical workbench solver; separated compile/assemble/solve/postprocess, stiffness LU cache, and P-Delta."""
from __future__ import annotations

from collections import Counter, OrderedDict
from dataclasses import asdict
import math
import time
from typing import Any
import numpy as np
from scipy.sparse.linalg import splu

from core.bs_sections import BS_SECTIONS, BSSection
from core.workbench_schema import ProjectModel, compute_model_hashes, validate_solve_ready
from core.workbench_serviceability import deflection_reference_m, span_serviceability
from core.analysis_settings import load_combinations, action_case_coverage
from core.frame_stability import elastic_stability, require_positive_stiffness
from core.ltb_solver import span_checks
from core.member_deflection import frame_peak_translation
from core.member_diagram_fields import COMPONENTS, DISPLACEMENTS, recover_member_diagram_fields, plan_diagram_recovery, MAX_NATIVE_INTERVALS
from core.signed_actions import (
    fast_member_combo_actions,
    fast_member_diagrams,
    h1_concurrent_sample_actions,
    recover_member_local_end_forces,
    linear_member_recovery,
    global_reaction,
    physical_axial_segments,
    reaction_envelope,
)
from core.workbench_actions import authored_truss, actions_at_target, member_station_m, gravity_uses_distributed, equilibrium_receipt

_LINEAR_LU_CACHE: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()
_MAX_LINEAR_CACHE = 8


def clear_linear_solve_cache() -> None:
    """Reset the bounded stiffness factorization cache."""
    _LINEAR_LU_CACHE.clear()


def _vectorized_diagonal_check(fe: Any, K: Any) -> None:
    """O(N) replacement for PyNite O(N^2) nodal stability diagonal check with clear mechanism diagnostics."""
    dofs = ("DX", "DY", "DZ", "RX", "RY", "RZ")
    sup_attrs = ("support_DX", "support_DY", "support_DZ", "support_RX", "support_RY", "support_RZ")
    node_by_id = [None] * len(fe.nodes)
    for node in fe.nodes.values():
        if 0 <= node.ID < len(node_by_id):
            node_by_id[node.ID] = node
    diag = K.diagonal()
    bad: list[str] = []
    for i in range(K.shape[0]):
        if abs(float(diag[i])) <= 1e-12:
            nid = i // 6
            dof_i = i % 6
            node = node_by_id[nid] if nid < len(node_by_id) else None
            if node is None:
                continue
            if not getattr(node, sup_attrs[dof_i]):
                bad.append(f"{node.name}.{dofs[dof_i]}")
                if len(bad) >= 8:
                    break
    if bad:
        raise ValueError(f"Mechanism / unstable zero-stiffness DOF(s): {', '.join(bad)}")


def _solve_linear_cached(
    fe: Any,
    cache_key: tuple[Any, ...],
    use_cache: bool,
) -> tuple[bool, float, float, int]:
    """Assemble and solve linear static combos with stiffness_sha256 LU cache. Returns (cache_hit, assemble_ms, solve_ms, nnz)."""
    from Pynite import Analysis

    ta0 = time.perf_counter()
    Analysis._prepare_model(fe)
    D1_indices, D2_indices, D2 = Analysis._partition_D(fe)

    entry = _LINEAR_LU_CACHE.get(cache_key) if use_cache else None
    if entry is not None and entry["D1_indices"] == D1_indices and np.array_equal(entry["D2"], D2):
        _LINEAR_LU_CACHE.move_to_end(cache_key)
        cache_hit = True
        K11_csr = entry["K11_csr"]
        K12_csr = entry["K12_csr"]
        K21_csr = entry["K21_csr"]
        K22_csr = entry["K22_csr"]
        K11_lu = entry["K11_lu"]
        assemble_ms = (time.perf_counter() - ta0) * 1000.0
    else:
        cache_hit = False
        combo0 = next(iter(fe.load_combos.keys()))
        K = fe.Ke(combo0, log=False, check_stability=False, sparse=True).tocsr()
        _vectorized_diagonal_check(fe, K)
        K11, K12, K21, K22 = Analysis._partition(fe, K, D1_indices, D2_indices)
        K11_csr = K11.tocsr()
        K12_csr = K12.tocsr()
        K21_csr = K21.tocsr()
        K22_csr = K22.tocsr()
        if K11_csr.shape != (0, 0):
            require_positive_stiffness(K11_csr, "Global mechanism / invalid elastic stiffness")
            try:
                K11_lu = splu(K11_csr.tocsc())
            except RuntimeError as exc:
                raise ValueError(f"Global mechanism / rank-deficient stiffness matrix: {exc}") from exc
        else:
            K11_lu = None
        assemble_ms = (time.perf_counter() - ta0) * 1000.0
        if use_cache:
            _LINEAR_LU_CACHE[cache_key] = {
                "K11_csr": K11_csr,
                "K12_csr": K12_csr,
                "K21_csr": K21_csr,
                "K22_csr": K22_csr,
                "K11_lu": K11_lu,
                "D1_indices": list(D1_indices),
                "D2": np.array(D2, copy=True),
            }
            while len(_LINEAR_LU_CACHE) > _MAX_LINEAR_CACHE:
                _LINEAR_LU_CACHE.popitem(last=False)

    node_by_id = [None] * len(fe.nodes)
    for node in fe.nodes.values():
        if 0 <= node.ID < len(node_by_id):
            node_by_id[node.ID] = node
    rxn_attrs = ("RxnFX", "RxnFY", "RxnFZ", "RxnMX", "RxnMY", "RxnMZ")
    spring_checks = (
        ("spring_DX", "DX", "RxnFX"),
        ("spring_DY", "DY", "RxnFY"),
        ("spring_DZ", "DZ", "RxnFZ"),
        ("spring_RX", "RX", "RxnMX"),
        ("spring_RY", "RY", "RxnMY"),
        ("spring_RZ", "RZ", "RxnMZ"),
    )
    sup_nodes = [
        n for n in fe.nodes.values()
        if any(getattr(n, f"support_{dof}") for dof in ("DX", "DY", "DZ", "RX", "RY", "RZ"))
        or any(getattr(n, spring_attr)[0] is not None for spring_attr, _, _ in spring_checks)
    ]

    # Assemble (FER1, FER2, P1, P2) ONCE per distinct load case and superpose cleanly per combo
    all_combos_list = list(fe.load_combos.values())
    active_cases = sorted({lc for c in all_combos_list for lc, fac in c.factors.items() if fac != 0.0})
    unit_fer1: dict[str, np.ndarray] = {}
    unit_fer2: dict[str, np.ndarray] = {}
    unit_p1: dict[str, np.ndarray] = {}
    unit_p2: dict[str, np.ndarray] = {}
    zero_n1 = (len(D1_indices), 1)
    zero_n2 = (len(D2_indices), 1)

    ts0 = time.perf_counter()
    for lc in active_cases:
        u_name = f"__UNIT_CASE__{lc}"
        while u_name in fe.load_combos:
            u_name = "_" + u_name
        fe.add_load_combo(u_name, {lc: 1.0})
        try:
            f1, f2 = Analysis._partition(fe, fe.FER(u_name), D1_indices, D2_indices)
            p1, p2 = Analysis._partition(fe, fe.P(u_name), D1_indices, D2_indices)
            unit_fer1[lc] = np.asarray(f1, dtype=float)
            unit_fer2[lc] = np.asarray(f2, dtype=float)
            unit_p1[lc] = np.asarray(p1, dtype=float)
            unit_p2[lc] = np.asarray(p2, dtype=float)
        finally:
            fe.load_combos.pop(u_name, None)

    for combo in all_combos_list:
        cname = combo.name
        FER1 = np.zeros(zero_n1, dtype=float)
        FER2 = np.zeros(zero_n2, dtype=float)
        P1 = np.zeros(zero_n1, dtype=float)
        P2 = np.zeros(zero_n2, dtype=float)
        for lc, fac in combo.factors.items():
            if fac == 0.0 or lc not in unit_fer1:
                continue
            f = float(fac)
            FER1 += f * unit_fer1[lc]
            FER2 += f * unit_fer2[lc]
            P1 += f * unit_p1[lc]
            P2 += f * unit_p2[lc]
        if K11_csr.shape == (0, 0):
            D1 = np.zeros((0, 1), dtype=float)
        else:
            rhs = np.subtract(np.subtract(P1, FER1), K12_csr @ D2)
            rhs_vec = np.asarray(rhs, dtype=float).ravel()
            x = K11_lu.solve(rhs_vec).reshape(-1, 1)
            if not np.isfinite(x).all():
                raise ValueError("Global mechanism / non-finite displacement solution")
            rhs_norm = float(np.linalg.norm(rhs_vec))
            res = float(np.linalg.norm((K11_csr @ x).ravel() - rhs_vec))
            if (rhs_norm > 0.0 and res > 1e-6 * rhs_norm) or (rhs_norm == 0.0 and float(np.linalg.norm(x)) > 1e-6):
                raise ValueError(f"Global mechanism / singular stiffness matrix (residual={res:.3e})")
            D1 = x
        Analysis._store_displacements(fe, D1 if len(D1) else [], D2, D1_indices, D2_indices, combo)

        # Exact matrix nodal reactions: R2 = K21 @ D1 + K22 @ D2 + FER2 - P2
        for node in sup_nodes:
            for attr in rxn_attrs:
                getattr(node, attr)[cname] = 0.0
            for sp_attr, d_attr, r_attr in spring_checks:
                sp_spec = getattr(node, sp_attr)
                if sp_spec[0] is not None and sp_spec[2] == True:
                    getattr(node, r_attr)[cname] -= float(sp_spec[0]) * float(getattr(node, d_attr)[cname])
        if D2_indices:
            term1 = (K21_csr @ D1) if K11_csr.shape[0] > 0 else np.zeros((len(D2_indices), 1), dtype=float)
            R2 = np.asarray(term1 + (K22_csr @ D2) + FER2 - P2, dtype=float).ravel()
            for pos, g_idx in enumerate(D2_indices):
                node = node_by_id[g_idx // 6]
                getattr(node, rxn_attrs[g_idx % 6])[cname] += float(R2[pos])

    fe.solution = "Linear"
    solve_ms = (time.perf_counter() - ts0) * 1000.0
    return cache_hit, assemble_ms, solve_ms, int(K11_csr.nnz)


def _canonical_fe_model():
    """One solver element per explicit canonical edge, independent of coordinate coincidence."""
    from Pynite import FEModel3D
    from Pynite.Member3D import Member3D
    from Pynite.PhysMember import PhysMember

    class CanonicalMember(PhysMember):
        # PyNite 3.3.0 calls this (upstream spelling) at model preparation.
        def descritize(self):
            child = Member3D(self.model, self.name+"a", self.i_node, self.j_node,
                             self.material.name, self.section.name, self.rotation,
                             self.tension_only, self.comp_only)
            child.Releases = list(self.Releases)
            child.DistLoads = [list(ld) for ld in self.DistLoads]
            child.PtLoads = [list(ld) for ld in self.PtLoads]
            child.active = {combo: True for combo in self.model.load_combos}
            self.sub_members = {child.name: child}

    class CanonicalFEModel(FEModel3D):
        def add_member(self, *args, **kwargs):
            name = super().add_member(*args, **kwargs)
            old = self.members[name]
            self.members[name] = CanonicalMember(self, name, old.i_node, old.j_node,
                old.material.name, old.section.name, old.rotation, old.tension_only, old.comp_only)
            return name

    return CanonicalFEModel()


def _evaluate_steel_members(
    member_results: dict[str, dict[str, Any]],
    sec_db: dict[str, BSSection],
    code_basis: str,
    grade: str,
    clause_trace: dict | None = None,
) -> dict[str, Any]:
    """Run non-blended BS 5950 or Eurocode 3 member screening on solved member envelopes."""
    if code_basis == "EUROCODE_EN1993_EN1992":
        from core.eurocode_check import evaluate_member_combos_ec3
        fn = evaluate_member_combos_ec3
    elif code_basis == "BS5950_BS8110_LEGACY":
        from core.bs5950_check import evaluate_member_combos_bs5950
        fn = evaluate_member_combos_bs5950
    else:
        return {"status": "NOT_EVALUATED", "code_basis": code_basis, "members": {}}

    checks: dict[str, dict[str, Any]] = {}
    max_ur = 0.0
    any_fail = False
    from core.published_supplement import is_elastic_reference
    from core.staad_european_sections import is_european_reference
    unassessed = 0
    for m_name, m_res in member_results.items():
        sec = sec_db[m_res["section"]]
        if is_elastic_reference(sec.name):
            checks[m_name] = {"Status":"NOT_EVALUATED","Gov. UR":None,"reason":"Published elastic-reference carrier; section resistance not qualified"}
            unassessed += 1
            continue
        if code_basis == "BS5950_BS8110_LEGACY" and is_european_reference(sec.name):
            checks[m_name] = {"Status": "NOT_EVALUATED", "Gov. UR": None,
                              "reason": "European section reference has no BS5950 buckling properties"}
            unassessed += 1
            continue
        out = fn(sec, m_res, grade, capture_case_checks=True, clause_trace=clause_trace.setdefault(m_name,{}) if clause_trace is not None else None)
        checks[m_name] = out
        ur = float(out.get("Gov. UR", 0.0))
        max_ur = max(max_ur, ur)
        if out.get("Status") == "FAIL":
            any_fail = True
    return {
        "status": "FAIL" if any_fail else "NOT_EVALUATED" if unassessed else "REVIEW",
        "code_basis": code_basis,
        "grade": grade,
        "max_ur": None if unassessed == len(checks) else max_ur,
        "members": checks,
    }


def solve_workbench_v2(
    model: ProjectModel,
    sections: dict[str, BSSection] | None = None,
    *,
    analysis_method: str | None = None,
    clause_trace_sink: dict | None = None,
    diagram_member_ids: list[str] | None = None,
    rust_solve=None,
    soil_solve=None,
) -> dict[str, Any]:
    """Compile a canonical workbench-v2 ProjectModel directly into global XYZ FEModel3D and solve."""
    t0 = time.perf_counter()
    ready = validate_solve_ready(model)
    req_method = str(analysis_method if analysis_method is not None else model.metadata.get("analysis_method", "linear")).lower()
    sec_db = ready["sections"]
    if sections is not None and any(sections.get(name) != sec_db[name] for name in {m.section for m in model.members}):
        raise ValueError("External section database disagrees with canonical workbench; include custom sections in model")
    if req_method == "timoshenko":
        if soil_solve is not None:
            raise ValueError("Rust soil contact requires an Euler-Bernoulli Workbench frame analysis.")
        from core.workbench_timoshenko import solve_timoshenko_workbench
        return solve_timoshenko_workbench(model, ready, rust_solve=rust_solve)
    if req_method not in {"linear", "p_delta", "p_delta_second_order", "p-delta"}:
        raise ValueError(f"Unsupported workbench analysis method: {req_method}")
    if req_method != "linear":
        # Source-reviewed environmental transfers are qualified for linear
        # statics only. Guard here, not just at the JSON/browser wrapper.
        for key, reason in (
            ("environmental_wind_receipts","Environmental wind HOLD: P2 wind witness is linear only"),
            ("environmental_seismic_receipts","Environmental seismic HOLD: static inertia witness is linear only"),
            ("environmental_external_receipts","External environmental HOLD: static input transfer is linear only"),
        ):
            if model.metadata.get(key):raise ValueError(reason)
    use_p_delta = req_method != "linear"
    if use_p_delta and any(authored_truss(member) for member in model.members):
        raise ValueError("Authored trusses require linear analysis and transfer member loads to their joints")
    from core.workbench_physical_stub import check_physical_stubs
    physical_stubs = check_physical_stubs(model,req_method)
    hashes = compute_model_hashes(model)
    t1 = time.perf_counter()

    cfg = model.analysis
    E = cfg.elastic_modulus_mpa * 1000.0
    nu = cfg.poisson_ratio
    G = E / (2.0 * (1.0 + nu))

    fe = _canonical_fe_model()
    fe.add_material("Steel", E=E, G=G, nu=nu, rho=77.0)

    added_sections: set[str] = set()
    for m in model.members:
        sec = sec_db[m.section]
        s_key = f"{m.section}__{'r90' if m.rotated_90 else 'std'}"
        if s_key not in added_sections:
            if m.rotated_90:
                fe.add_section(s_key, A=sec.A, Iy=sec.Ixx, Iz=sec.Iyy, J=sec.J)
            else:
                fe.add_section(s_key, A=sec.A, Iy=sec.Iyy, Iz=sec.Ixx, J=sec.J)
            added_sections.add(s_key)

    # A draft port with no physical or declared analytical reference is only
    # model geometry. Do not create six fictitious free DOFs for that marker.
    # Once referenced, all its unrestrained DOFs remain in the positivity
    # check, irrespective of the magnitude or direction of the load.
    referenced_ports = {p for m in model.members for p in (m.ni_port, m.nj_port)}
    referenced_ports.update(sp.port_id for sp in model.supports)
    referenced_ports.update(ld.target_id for ld in model.interface_loads if ld.target_type == "port")
    analysis_ports = [p for p in model.joint_ports if p.id in referenced_ports]
    inactive_ports = [p.id for p in model.joint_ports if p.id not in referenced_ports]
    for p in analysis_ports:
        fe.add_node(p.id, p.xyz_m[0], p.xyz_m[1], p.xyz_m[2])

    dof_names = ("DX", "DY", "DZ", "RX", "RY", "RZ")
    rel_names = ("Dxi", "Dyi", "Dzi", "Rxi", "Ryi", "Rzi", "Dxj", "Dyj", "Dzj", "Rxj", "Ryj", "Rzj")

    member_meta: dict[str, dict[str, Any]] = {}
    bracing_warnings: list[str] = []
    for m in model.members:
        s_key = f"{m.section}__{'r90' if m.rotated_90 else 'std'}"
        fe.add_member(m.id, m.ni_port, m.nj_port, "Steel", s_key, rotation=m.rotation_deg)
        if m.pinned:
            fe.def_releases(m.id, Rxi=True, Ryi=True, Rzi=True, Ryj=True, Rzj=True)
        elif any(m.releases_i) or any(m.releases_j):
            kw = {name: True for name, flag in zip(rel_names, (*m.releases_i, *m.releases_j)) if flag}
            if kw:
                fe.def_releases(m.id, **kw)

        L_len = m.length_m
        phys_span = float(m.provenance.get("physical_span_m", L_len))
        r_dirs = dict(m.restraint_directions or {})
        le_x = float(m.Le_x_m if m.Le_x_m is not None else L_len)
        le_y = float(m.Le_y_m if m.Le_y_m is not None else L_len)
        l_ltb = float(m.L_ltb_m if m.L_ltb_m is not None else L_len)
        r_basis = str(m.provenance.get("restraint_basis", "unverified_screening_no_brace_credit"))

        if r_dirs:
            y_braced = bool(r_dirs.get("y", r_dirs.get("major", True)))
            z_braced = bool(r_dirs.get("z", r_dirs.get("minor", True)))
            ltb_braced = bool(r_dirs.get("ltb", y_braced and z_braced))
            if not z_braced and le_y < phys_span - 1e-6:
                bracing_warnings.append(f"DIRECTIONAL_BRACING_UNBRACED_MINOR: Member {m.id} lacks minor-axis brace credit; Le_y reset from {le_y:.2f}m to {phys_span:.2f}m")
                le_y = phys_span
            if not y_braced and le_x < phys_span - 1e-6:
                bracing_warnings.append(f"DIRECTIONAL_BRACING_UNBRACED_MAJOR: Member {m.id} lacks major-axis brace credit; Le_x reset from {le_x:.2f}m to {phys_span:.2f}m")
                le_x = phys_span
            if not ltb_braced and l_ltb < phys_span - 1e-6:
                bracing_warnings.append(f"DIRECTIONAL_BRACING_UNBRACED_LTB: Member {m.id} lacks torsional LTB brace credit; L_ltb reset from {l_ltb:.2f}m to {phys_span:.2f}m")
                l_ltb = phys_span
            r_basis = f"directional_restraint(y={y_braced},z={z_braced},ltb={ltb_braced})"

        member_meta[m.id] = {
            "ni": m.ni_port,
            "nj": m.nj_port,
            "role": m.role,
            "section": m.section,
            "le_factor": float(m.provenance.get("le_factor", 1.0)),
            "Le_x_m": le_x,
            "Le_y_m": le_y,
            "L_ltb_m": l_ltb,
            "restraint_directions": r_dirs,
            "is_cantilever": m.is_cantilever,
            "rotated_90": m.rotated_90,
            "pinned": m.pinned,
            "section_rotation_deg": m.rotation_deg,
            "physical_span_id": m.physical_span_id or m.id,
            "physical_span_m": phys_span,
            "restraint_basis": r_basis,
            "joint_release_local_dofs": [i for i, flag in enumerate((*m.releases_i, *m.releases_j)) if flag],
        }

    support_nodes: list[str] = []
    for sp in model.supports:
        support_nodes.append(sp.port_id)
        fe.def_support(sp.port_id, *sp.restraint_6dof)
        if sp.spring_stiffness_6dof:
            for dof, kval in sp.spring_stiffness_6dof.items():
                if dof in dof_names:
                    fe.def_support_spring(sp.port_id, dof, float(kval), sp.spring_directions.get(dof))

    active_cases = {case for ld in model.interface_loads for case in ld.actions_by_case}
    active_cases.update(case for ld in model.member_line_loads for case in ld.actions_by_case)
    trusses = {m.id for m in model.members if authored_truss(m)}
    if trusses:
        truss_ports = {port for m in model.members if m.id in trusses for port in (m.ni_port, m.nj_port)}
        frame_ports = {port for m in model.members if m.id not in trusses for port in (m.ni_port, m.nj_port)}
        rotations = {"RX": "MX", "RY": "MY", "RZ": "MZ"}
        springs = {(s.port_id, dof) for s in model.supports for dof, k in (s.spring_stiffness_6dof or {}).items() if k > 0}
        moments = {(ld.target_id, key) for ld in model.interface_loads if ld.target_type == "port"
                   for case in ld.actions_by_case for key,value in actions_at_target(ld, case).items() if value and key.startswith("M")}
        # A joint connected only to trusses has no rotational field. Remove
        # the unused rotations while retaining every real restraint and spring.
        for port in sorted(truss_ports - frame_ports):
            node=fe.nodes[port]
            for dof, key in rotations.items():
                attr=f"support_{dof}"
                if not getattr(node,attr) and (port,dof) not in springs:
                    if (port,key) in moments:
                        raise ValueError(f"Truss-only joint {port} has no resistance for applied {key}")
                    setattr(node,attr,True)

    def add_truss_end_forces(member, i_force, j_force, case):
        for node, force in ((member.i_node.name, i_force), (member.j_node.name, j_force)):
            for direction, value in zip(("FX", "FY", "FZ"), force):
                if value:
                    fe.add_node_load(node, direction, float(value), case=case)

    for ld in model.member_line_loads:
        for case in ld.actions_by_case:
            intensity = ld.intensity_for(case)
            if ld.member_id in trusses:
                member = fe.members[ld.member_id]
                i_force, j_force = intensity.linear_end_forces(member.L(), member.T()[:3, :3].T)
                add_truss_end_forces(member, i_force, j_force, case)
            else:
                intensity.apply_to_pynite(fe,ld.member_id,case)
    load_nodes: list[str] = []
    for ld in model.interface_loads:
        if ld.target_type == "port" and ld.target_id not in load_nodes:
            load_nodes.append(ld.target_id)
        for lc in ld.actions_by_case:
            if ld.target_type == "sleeper":
                continue  # evaluated separately, never credited to frame equilibrium
            actions = actions_at_target(ld, lc)
            if ld.target_type == "member" and ld.target_id in trusses:
                member = fe.members[ld.target_id]
                t = member_station_m(ld, member.L()) / member.L()
                force = np.array([actions.get(key, 0) for key in ("FX", "FY", "FZ")])
                add_truss_end_forces(member, (1-t)*force, t*force, lc)
                continue
            for comp, val in actions.items():
                if val == 0.0:
                    continue
                if ld.target_type == "port":
                    fe.add_node_load(ld.target_id, comp, float(val), case=lc)
                elif ld.target_type == "member":
                    m_obj = fe.members[ld.target_id]
                    x_loc = member_station_m(ld, m_obj.L())
                    fe.add_member_pt_load(ld.target_id, comp, float(val), x_loc, case=lc)


    include_sw = bool(model.metadata.get("include_self_weight", True))
    has_hydro = "H" in active_cases
    sw_cases = ("D", "H") if has_hydro else ("D",)
    if include_sw:
        for m_id, meta in member_meta.items():
            pm = fe.members[m_id]
            w_kn_m = sec_db[meta["section"]].mass_kg_m * cfg.gravity_m_s2 / 1000.0
            if m_id not in trusses and gravity_uses_distributed(pm, meta["pinned"]):
                for lc in sw_cases:
                    fe.add_member_dist_load(m_id, "FY", -w_kn_m, -w_kn_m, case=lc)
            else:
                half_wt = 0.5 * w_kn_m * pm.L()
                for lc in sw_cases:
                    fe.add_node_load(pm.i_node.name, "FY", -half_wt, case=lc)
                    fe.add_node_load(pm.j_node.name, "FY", -half_wt, case=lc)

    if model.load_combinations and "ULS" in model.load_combinations and "SLS" in model.load_combinations:
        uls_combos = model.load_combinations["ULS"]
        sls_combos = model.load_combinations["SLS"]
    else:
        uls_combos, sls_combos = load_combinations(cfg, has_hydro, "E" in active_cases)

    case_coverage = action_case_coverage(model, uls_combos, sls_combos)
    from core.material_stiffness_basis import stiffness_receipt
    stiffness_basis=stiffness_receipt(model)
    all_combos = {**uls_combos, **sls_combos}
    for cname, factors in all_combos.items():
        fe.add_load_combo(cname, factors)

    t2 = time.perf_counter()
    compile_ms = (t2 - t1) * 1000.0

    unilateral = any(v is not None for sp in model.supports for v in sp.spring_directions.values())
    bypass_cache = bool(model.metadata.get("bypass_stiffness_cache", False))

    cache_hit = False
    k11_nnz = 0
    p_delta_convergence = {}
    rust_receipt = None
    if rust_solve is not None:
        if unilateral and not use_p_delta:
            raise ValueError("Workbench Rust linear analysis requires bilateral springs. Select the Python solver for directional springs.")
        from core.pynite_rust import solve_prepared_frame
        max_iter = int(model.metadata.get("p_delta_max_iter", 30)) if use_p_delta else None
        if max_iter is not None and max_iter < 1:
            raise ValueError("P_DELTA_NONCONVERGENCE: the iteration limit must be positive")
        rust_receipt = solve_prepared_frame(fe, rust_solve, p_delta_max_iter=max_iter)
        assemble_ms = rust_receipt["prepare_and_encode_ms"]
        solve_ms = rust_receipt["solve_round_trip_ms"] + rust_receipt["restore_ms"]
        metrics = rust_receipt["timings_ms"]
        k11_nnz = 2 * metrics["nnz_lower"] - metrics["n_free_dofs"]
        method_label = "linear elastic"
        if use_p_delta:
            p_delta_convergence = rust_receipt.pop("p_delta_convergence_by_combo")
            method_label = "p_delta_second_order + unilateral supports" if unilateral else "p_delta_second_order"
    elif use_p_delta:
        from Pynite import Analysis
        ta0 = time.perf_counter()
        Analysis._prepare_model(fe)
        combo0 = next(iter(fe.load_combos.keys()))
        K_pre = fe.Ke(combo0, log=False, check_stability=False, sparse=True).tocsr()
        _vectorized_diagonal_check(fe, K_pre)
        assemble_ms = (time.perf_counter() - ta0) * 1000.0
        ts0 = time.perf_counter()
        max_iter = int(model.metadata.get("p_delta_max_iter", 30))
        from core.workbench_p_delta import solve_consistent_p_delta
        p_delta_convergence = solve_consistent_p_delta(fe, max_iter)
        solve_ms = (time.perf_counter() - ts0) * 1000.0
        k11_nnz = int(K_pre.nnz)
        method_label = "p_delta_second_order + unilateral supports" if unilateral else "p_delta_second_order"
    elif unilateral:
        from Pynite import Analysis
        ta0 = time.perf_counter()
        # Validate active elastic stiffness after unilateral iteration as well;
        # a spring that opens must not mask a coupled mechanism under zero RHS.
        try:
            fe.analyze(log=False, check_stability=True, check_statics=False, sparse=True)
        except Exception as exc:
            # PyNite exposes its global rank diagnostic as plain
            # Exception, rather than the documented ValueError.
            if str(exc) == getattr(Analysis, "_SINGULAR_MSG", None):
                raise ValueError(f"Global mechanism / invalid unilateral stiffness: {exc}") from exc
            raise
        free, _, _ = Analysis._partition_D(fe)
        verified_states = set()
        directional = [(node, dof, getattr(node, "spring_" + dof))
                       for node in fe.nodes.values() for dof in dof_names
                       if getattr(node, "spring_" + dof)[1] is not None]
        original_states = [spring[2] for _, _, spring in directional]
        try:
            for cname in all_combos:
                # Match the existing PyNite zero-tolerance active-set rule.
                for node, dof, spring in directional:
                    d = getattr(node, dof)[cname]
                    spring[2] = ((spring[1] == "-" and d <= 0.0)
                                 or (spring[1] == "+" and d >= 0.0))
                state = tuple(spring[2] for _, _, spring in directional)
                if state not in verified_states:
                    Ke = fe.Ke(cname, log=False, check_stability=False, sparse=True).tocsr()
                    require_positive_stiffness(
                        Ke[free, :][:, free], f"Global mechanism / invalid unilateral stiffness ({cname})")
                    verified_states.add(state)
        finally:
            # Reading reactions later must not see a changed solver state.
            for (_, _, spring), was_active in zip(directional, original_states):
                spring[2] = was_active
        assemble_ms = 0.0
        solve_ms = (time.perf_counter() - ta0) * 1000.0
        method_label = "iterative unilateral supports"
    else:
        cache_key = (
            hashes["stiffness_sha256"],
            tuple(p.id for p in analysis_ports),
            float(E),
            float(G),
        )
        cache_hit, assemble_ms, solve_ms, k11_nnz = _solve_linear_cached(
            fe, cache_key, use_cache=not bypass_cache
        )
        method_label = "linear elastic"

    t3 = time.perf_counter()
    member_results: dict[str, dict[str, Any]] = {}
    diagrams: dict[str, dict[str, Any]] = {}
    diagram_fields: dict[str, dict[str, Any]] = {}
    diagram_ids,diagram_coverage=plan_diagram_recovery(member_meta, len(all_combos), diagram_member_ids)
    interval_count=0
    stability_axial: dict[str, dict[str, Any]] = {}
    for m_name, meta in member_meta.items():
        m = fe.members[m_name]
        with linear_member_recovery(m):
            L_m = m.L()
            rot90 = bool(meta["rotated_90"])
            maj_axis = "My" if rot90 else "Mz"
            combo_forces: dict[str, dict[str, Any]] = {}
            env: dict[str, Any] = {
                "L_m": L_m,
                "Mx_knm": 0.0,
                "My_knm": 0.0,
                "Vy_kn": 0.0,
                "Vz_kn": 0.0,
                "F_comp_kn": 0.0,
                "F_tens_kn": 0.0,
                "T_knm": 0.0,
                "gov_combo": next(iter(uls_combos)),
                **meta,
                "E_mpa": E / 1000.0,
                "G_mpa": G / 1000.0,
            }
            gov_metric = -1.0
            sec = sec_db[meta["section"]]
            if sec.section_type=="WT":env["section_axis_basis"]="SOURCE_CENTROIDAL_X_X_Y_Y_NOT_MAJOR_MINOR_ORDER";env["section_scope"]="WT native centroidal frame mechanics; warping resistance only by scoped E4 formula, no installed restraint qualification"
            twist_den = 8.0 * G * sec.J
            stability_axial[m_name] = {}
            named_fields = {}
            for cname in uls_combos:
                f_env, q_moms, stations = fast_member_combo_actions(m, cname, rot90)
                if m_name in diagram_ids and interval_count<MAX_NATIVE_INTERVALS:named_fields[cname] = recover_member_diagram_fields(m, cname, rot90)
                stability_axial[m_name][cname] = physical_axial_segments(m, cname)
                c_rec: dict[str, Any] = {**f_env, **q_moms, "signed_station_actions": stations}
                # Only explicit G2-bound US cases need the signed extrema pair.
                g2 = model.design_opts.get("us_g2_bindings", {})
                g2_member = g2.get(m_name, {}) if isinstance(g2, dict) else {}
                if (model.code_basis == "AISC360_ASCE7_ACI318" and isinstance(g2_member, dict)
                        and cname in g2_member):
                    axis = "Fz" if rot90 else "Fy"
                    lo, hi = float(m.min_shear(axis, cname)), float(m.max_shear(axis, cname))
                    c_rec["section_major_shear_extrema"] = {"min_kn": -hi if rot90 else lo, "max_kn": -lo if rot90 else hi}
                scoped = model.design_opts.get("us_member_bindings", {})
                scoped_member = scoped.get(m_name, {}) if isinstance(scoped, dict) else {}
                scoped_case = scoped_member.get(cname, {}) if isinstance(scoped_member, dict) else {}
                if model.code_basis=="AISC360_ASCE7_ACI318" and isinstance(scoped_case,dict) and isinstance(scoped_case.get("G5"),dict):
                    ylo,yhi=float(m.min_shear("Fy",cname)),float(m.max_shear("Fy",cname))
                    zlo,zhi=float(m.min_shear("Fz",cname)),float(m.max_shear("Fz",cname))
                    c_rec["g5_signed_shear_extrema"]={"Vy_kn":{"min":-zhi if rot90 else ylo,"max":-zlo if rot90 else yhi},"Vz_kn":{"min":ylo if rot90 else zlo,"max":yhi if rot90 else zhi}}
                ltb = (scoped_case.get("F2LTB") or scoped_case.get("F2LTB16")) if isinstance(scoped_case, dict) else None
                if model.code_basis == "AISC360_ASCE7_ACI318" and isinstance(ltb, dict):
                    from core.us_ltb_segments import collect_ltb_segments
                    try:c_rec["ltb_unbraced_segments"] = collect_ltb_segments(m,cname,rot90,ltb.get("brace_stations_m"))
                    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError) as exc:c_rec["ltb_unbraced_error"] = str(exc)
                h1b=scoped_case.get("H1B16") if isinstance(scoped_case,dict) else None
                if not use_p_delta and not unilateral and model.code_basis=="AISC360_ASCE7_ACI318" and isinstance(h1b,dict) and h1b.get("asd_case_id") in sls_combos:
                    asd=h1b["asd_case_id"]
                    try:
                        ae,aq,ast=fast_member_combo_actions(m,asd,rot90)
                        c_rec["h1b16_asd_actions"]={**ae,**aq,"signed_station_actions":ast,"case_id":asd}
                    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError) as exc:c_rec["h1b16_asd_error"]=str(exc)
                h3=scoped_case.get("H3C") if isinstance(scoped_case,dict) else None
                if model.code_basis=="AISC360_ASCE7_ACI318" and isinstance(h3,dict):
                    from core.us_h1_bounds import recover_h3_enclosure
                    try:c_rec["h3_continuous_enclosure"]=recover_h3_enclosure(m,cname,rot90,h3)
                    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError) as exc:c_rec["h3_continuous_enclosure"]={"status":"NOT_EVALUATED","reason":str(exc)}
                # Only H1-bound US cases need the supplementary sampled cuts;
                # do not expand legacy diagram/stability/force result contracts.
                h1 = model.design_opts.get("us_h_bindings", {})
                member_bind = h1.get(m_name, {}) if isinstance(h1, dict) else {}
                if (model.code_basis == "AISC360_ASCE7_ACI318" and isinstance(member_bind, dict)
                        and cname in member_bind):
                    c_rec["h1_concurrent_sample_actions"] = h1_concurrent_sample_actions(m, cname, rot90, stations)
                    from core.us_h1_bounds import recover_h1_enclosure
                    try:c_rec["h1_continuous_enclosure"]=recover_h1_enclosure(m,cname,rot90,member_bind[cname])
                    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError) as exc:c_rec["h1_continuous_enclosure"]={"status":"NOT_EVALUATED","reason":str(exc)}

                tor = [s["local"]["Mx_torsion_knm"] for s in stations]
                c_rec["st_venant_twist_increment_rad"] = float(L_m * (tor[0] + 2.0 * sum(tor[1:-1]) + tor[-1]) / twist_den)
                combo_forces[cname] = c_rec
                metric = f_env["Mx_knm"] + 1.5 * f_env["My_knm"] + 0.1 * (f_env["F_comp_kn"] + f_env["F_tens_kn"]) + 2.0 * f_env["T_knm"]
                if metric > gov_metric and not math.isclose(metric, gov_metric, rel_tol=1e-10, abs_tol=1e-9):
                    gov_metric = metric
                    env["gov_combo"] = cname
                for k in ("Mx_knm", "My_knm", "Vy_kn", "Vz_kn", "F_comp_kn", "F_tens_kn", "T_knm"):
                    if f_env[k] > env[k]:
                        env[k] = f_env[k]
            gc = env["gov_combo"]
            env.update({
                "m_start": combo_forces[gc]["m_start"],
                "m_q2": combo_forces[gc]["m_q2"],
                "m_q3": combo_forces[gc]["m_q3"],
                "m_q4": combo_forces[gc]["m_q4"],
                "m_end": combo_forces[gc]["m_end"],
                "combo_forces": combo_forces,
                "envelope_is_concurrent": False,
                "gov_combo_basis": "legacy_display_metric_not_governing_utilization",
            })
            member_results[m_name] = env
            diagrams[m_name] = {
                "combo": gc,
                "selection_basis": "legacy_display_metric_not_governing_utilization",
                **fast_member_diagrams(m, gc, rot90),
            }
            if m_name in diagram_ids and interval_count<MAX_NATIVE_INTERVALS:
                for cname in sls_combos:
                    if cname not in named_fields:named_fields[cname]=recover_member_diagram_fields(m,cname,rot90)
                n=sum(len(v["segments"]) for v in named_fields.values())
                if interval_count+n<=MAX_NATIVE_INTERVALS:
                    diagram_fields[m_name]=named_fields;interval_count+=n
                else:diagram_coverage["interval_budget_reached"]=True;interval_count=MAX_NATIVE_INTERVALS

    ends = recover_member_local_end_forces(fe, member_meta, all_combos, allow_batch=not use_p_delta and not unilateral)
    displacements = {c: {name: [float(getattr(n, d)[c]) for d in dof_names] for name, n in fe.nodes.items()} for c in all_combos}
    sls_primary = next(iter(sls_combos))
    reactions: dict[str, dict[str, Any]] = {}
    for sn in support_nodes:
        node = fe.nodes[sn]
        sls_map = {c: global_reaction(node, c) for c in sls_combos}
        uls_map = {c: global_reaction(node, c) for c in uls_combos}
        reactions[sn] = {
            "SLS": reaction_envelope(sls_map),
            "ULS": reaction_envelope(uls_map),
            "SLS_combos": sls_map,
            "ULS_combos": uls_map,
            "envelope_is_concurrent": False,
            "action_basis": "support_on_structure",
        }

    deflection_peak = frame_peak_translation(fe, sls_combos)
    max_defl_mm = deflection_peak["max_mm"]
    max_rotation_rad = max(
        (math.hypot(n.RX[c], n.RY[c], n.RZ[c]) for c in sls_combos for n in fe.nodes.values()),
        default=0.0,
    )
    supp_type = str(model.metadata.get("support_type", "Custom"))
    defl_ref_m = deflection_reference_m(model)
    defl_limit_mm = (defl_ref_m * 1000.0) / (
        cfg.cantilever_deflection_ratio if supp_type in {"T-Post", "Cantilever", "L-Type"} else cfg.portal_deflection_ratio
    )

    span_checks_sls = span_serviceability(model, fe, sls_combos)
    # Preserve the historical declared absolute-displacement screen as a
    # separate criterion; it must never override a failed physical-span check.
    absolute_status = ("FAIL" if max_defl_mm > defl_limit_mm else
                       "REVIEW" if deflection_peak.get("coverage") else "PASS")
    deflection_status = ("FAIL" if "FAIL" in (absolute_status, span_checks_sls["status"]) else
                         "REVIEW" if "REVIEW" in (absolute_status, span_checks_sls["status"]) else "PASS")
    deflection_ok = {"PASS": True, "FAIL": False}.get(deflection_status)

    node_coords = {p.id: p.xyz_m for p in model.joint_ports}
    node_disp_sls = {n_name: (n.DX[sls_primary], n.DY[sls_primary], n.DZ[sls_primary]) for n_name, n in fe.nodes.items()}
    topo_compat = {
        "nodes": {p.id: p.xyz_m for p in analysis_ports},
        "members": member_meta,
        "support_nodes": support_nodes,
        "support_restraints": {
            sp.port_id: {"fixed": sp.restraint_6dof, "springs": sp.spring_stiffness_6dof or {}, "directions": sp.spring_directions}
            for sp in model.supports
        },
        "anchor_orientation": str(model.metadata.get("anchor_orientation", "floor_post")),
    }
    geom_members = [
        {
            "name": m_name,
            "ni": meta["ni"],
            "nj": meta["nj"],
            "xi": fe.members[m_name].i_node.X,
            "yi": fe.members[m_name].i_node.Y,
            "zi": fe.members[m_name].i_node.Z,
            "xj": fe.members[m_name].j_node.X,
            "yj": fe.members[m_name].j_node.Y,
            "zj": fe.members[m_name].j_node.Z,
            "section": meta["section"],
            "role": meta["role"],
        }
        for m_name, meta in member_meta.items()
    ]

    t4 = time.perf_counter()
    stability = elastic_stability(topo_compat, sec_db, E, G, member_results, uls_combos, axial_segments=stability_axial)
    t5 = time.perf_counter()
    ltb = span_checks(topo_compat, member_results, sec_db, E, G, uls_combos, cfg.ltb_profiles_json)

    t6 = time.perf_counter()
    from core.workbench_foundation import assess_support_components, component_status
    equilibrium = equilibrium_receipt(model, reactions, all_combos, sec_db, deformed_fe=fe if use_p_delta else None)
    components = assess_support_components(model, reactions, uls_combos, sls_combos, sec_db,
                                          physical_equilibrium=equilibrium, soil_solve=soil_solve)
    from core.workbench_joint_connections import assess_joint_connections
    joint_checks=assess_joint_connections(model,fe,ends,uls_combos,p_delta=use_p_delta,physical_equilibrium=equilibrium)
    components["joint_connections"] = joint_checks
    from core.workbench_coupled_sleeper import assess as coupled_sleeper_assess
    coupled_sleeper_studies = coupled_sleeper_assess(model, fe, all_combos, use_p_delta, unilateral, soil_solve=soil_solve)
    from core.foundation_resistance import assess_coupled as foundation_assess
    foundation_assess(model,coupled_sleeper_studies,hashes,uls_combos,sls_combos,case_coverage)
    from core.foundation_stability import assess_coupled_stability
    assess_coupled_stability(model,coupled_sleeper_studies,uls_combos,sls_combos,case_coverage)
    existing_component_rows = [row for family in ("foundations", "sleepers", "connections")
                               for row in components[family].values()]
    declared_joints = model.design_opts.get("joint_connection_checks", [])
    joint_family_scoped = not isinstance(declared_joints, list) or bool(declared_joints)
    # The joint result retains its own unconfigured-demand coverage, but an
    # entirely undeclared optional family must not downgrade a frame-only run.
    if joint_family_scoped:
        existing_component_rows.append(joint_checks)
    components["status"] = component_status(*existing_component_rows)
    components["scope_declared"] = bool(existing_component_rows)
    components["coverage_by_family"]["joint_connections"] = dict(
        Counter(check["status"] for check in joint_checks.get("checks", [])))
    steel_design = (
        {"status": "NOT_EVALUATED", "reason": "Skipped on synthetic scalability run", "members": {}}
        if model.metadata.get("skip_steel_design", False)
        else _evaluate_steel_members(member_results, sec_db, model.code_basis, model.grade, clause_trace=clause_trace_sink.setdefault("legacy",{}) if clause_trace_sink is not None else None)
    )
    from core.us_code_basis import US_CODE, evaluate_us_steel, us_receipt
    if model.code_basis == US_CODE:
        steel_design = evaluate_us_steel(model,member_results,sec_db,convergence=p_delta_convergence,clause_trace=clause_trace_sink.setdefault("d2",{}) if clause_trace_sink is not None else None)
    t7 = time.perf_counter()

    post_ms = (t4 - t3) * 1000.0
    validate_ms = (t1 - t0) * 1000.0
    stab_ms = (t5 - t4) * 1000.0
    ltb_ms = (t6 - t5) * 1000.0
    comp_ms = (t7 - t6) * 1000.0
    total_ms = (t7 - t0) * 1000.0

    translation_ratio = max_defl_mm / (1000.0 * max(defl_ref_m, 1e-6))
    warnings = list(ready["gaps"]) + bracing_warnings
    if coupled_sleeper_studies:
        warnings.append("COUPLED_SLEEPER_REVIEW_ONLY: ordinary model responses, code checks, and handover remain rigid-support reference results. Coupled receipts separately report first-order vertical seat/soil response; no coupled strength or construction approval.")
    if model.code_basis == US_CODE:
        from core.us_code_basis import jurisdiction_applicability
        adoption=jurisdiction_applicability(model)
        if adoption["status"]=="EDITION_MISMATCH":
            warnings.append("US_ADOPTION_EDITION_MISMATCH: "+adoption["reason"])
    from core.published_supplement import is_elastic_reference
    from core.aisc_benchmark_sections import is_aisc_reference
    if any(is_aisc_reference(m.section) for m in model.members):
        warnings.append("AISC_ELASTIC_REFERENCE_ONLY: pinned third-party AISC v16 W-profile stiffness and nominal mass; UB is a geometry carrier only. AISC, BS/EN resistance, LTB and affected connections are not qualified.")
    if any(is_elastic_reference(m.section) and not is_aisc_reference(m.section) for m in model.members):
        warnings.append("ELASTIC_REFERENCE_ONLY: source stiffness and mass used; centreline carrier family is not a product alias. Local strength, LTB and affected connections not qualified. Reactions and deflection available.")
    if any(x["status"]=="REVIEW" for x in physical_stubs.values()):
        warnings.append("Physical stub: equivalent first-order host actions only. Local connection, host flange, coupled stability, self-weight and higher-order response are not evaluated.")
    if inactive_ports:
        shown = ", ".join(inactive_ports[:8])
        warnings.append(f"INACTIVE_UNREFERENCED_PORTS: {len(inactive_ports)} draft port(s) excluded from frame assembly ({shown})")
    mapped = {case for factors in all_combos.values() for case, factor in factors.items() if factor != 0.0}
    for case in sorted(active_cases - mapped):
        warnings.append(f"UNMAPPED_ACTION_CASE: {case!r} is absent from all evaluated combinations")
    if case_coverage["omitted_from_all"]:
        warnings.append("INCOMPLETE_ACTION_COVERAGE: nonzero actual actions omitted from every evaluated combination: " + ", ".join(case_coverage["omitted_from_all"]))
    if case_coverage["policy"]=="LEGACY_GENERATED_POLICY" and model.code_basis!="BS5950_BS8110_LEGACY":
        warnings.append("LEGACY_COMBINATION_POLICY: current generated factors are not qualified for the selected code. Review or enter explicit combinations.")
    if translation_ratio > float(model.metadata.get("large_translation_warning_ratio", 0.05)):
        warnings.append("LARGE_TRANSLATION: first-order small-displacement analysis may be unreliable; second-order/nonlinear verification is required")
    if not stability["coverage_complete"]:
        warnings.append("INCOMPLETE_STABILITY: " + stability.get("message", "one or more stability cases not evaluated"))
    if any(r["status"] == "FAIL" for r in equilibrium.values()):
        warnings.append("EQUILIBRIUM_FAILURE: result not suitable for engineering acceptance")
    if use_p_delta:
        warnings.append("P_DELTA_PHYSICAL_BALANCE: algebraic convergence is distinct from independent displaced-geometry force/moment balance; this is a small-rotation approximation.")
        warnings.append("P_DELTA_DISCRETIZATION_NOTE: Second-order geometric stiffness acts on element chords; subdivide slender beam-columns (>=4 elements) for member-interior P-little-delta fidelity.")

    from core.engineering_status import engineering_status,combined_serviceability_receipt
    receipt_status=engineering_status(deflection_peak,defl_limit_mm,equilibrium,all_combos)
    deflection_check=combined_serviceability_receipt(receipt_status["deflection"],span_checks_sls,deflection_status)
    receipt_status["deflection"]=deflection_check
    equilibrium_check=receipt_status["equilibrium"]
    if equilibrium_check["status"] in ("NOT_EVALUATED","REVIEW","ERROR") or not equilibrium_check["coverage_complete"]:
        warnings.append("EQUILIBRIUM_COVERAGE_INCOMPLETE: at least one physical force or moment evaluation is incomplete; diagnostic residuals are not verified.")
    if absolute_status == "FAIL":
        warnings.append("DEFLECTION_LIMIT_EXCEEDED: declared service limit is exceeded")
    elif deflection_status == "FAIL":
        warnings.append("DEFLECTION_LIMIT_EXCEEDED: declared relative physical-span service limit is exceeded")
    elif deflection_status == "REVIEW":
        warnings.append("DEFLECTION_COVERAGE_REVIEW: incomplete continuous displacement or physical-span coverage; do not report a pass")
    frame_fail = (
        deflection_status == "FAIL"
        or ltb["status"] == "FAIL"
        or stability["status"] == "FAIL"
        or any(r["status"] == "FAIL" for r in equilibrium.values())
    )
    # Preserve independent frame and component receipts. A known failure
    # dominates error or incomplete coverage in the overall screening rollup.
    frame_status = component_status(
        {"status": "FAIL" if frame_fail else "REVIEW"}, stability,equilibrium_check,deflection_check)
    scopes = [{"status": frame_status}]
    if case_coverage["omitted_from_all"]:
        scopes.append({"status":"NOT_EVALUATED"})
    if model.code_basis == US_CODE:
        scopes.append(us_receipt(model))
        warnings.append("US CODE DEVELOPMENT: ASCE loads project-declared; bounded member/isolated component checks only; complete AISC direct analysis, ACI anchorage, foundations and connections not qualified.")
    if components["scope_declared"]:
        scopes.append(components)
    if not model.metadata.get("skip_steel_design", False):
        scopes.append(steel_design)
    if any(x["status"]=="REVIEW" for x in physical_stubs.values()):
        scopes.append({"status":"NOT_EVALUATED"})
    if coupled_sleeper_studies:
        capacity_fail=any(x.get("foundation_resistance",{}).get("status")=="FAIL_BOUNDED_SCREEN" for x in coupled_sleeper_studies.values())
        stability_fail=any(x.get("foundation_stability",{}).get("status")=="FAIL_BOUNDED_SCREEN" for x in coupled_sleeper_studies.values())
        scopes.append({"status":"FAIL" if capacity_fail or stability_fail else "NOT_EVALUATED"})
        if capacity_fail:warnings.append("COUPLED_FOUNDATION_RESISTANCE_EXCEEDED: a source-bound current case resistance screen exceeds its declared limit; no whole-project qualification.")
        if stability_fail:warnings.append("COUPLED_FOUNDATION_STABILITY_EXCEEDED: a source-bound current case discrete stability criterion or necessary friction bound is violated at both meshes; no whole-project qualification.")
    overall_status = component_status(*scopes)

    return {
        "analysis_status": overall_status,
        **({"rust_solver": rust_receipt} if rust_receipt is not None else {}),
        **({"us_code_receipt":us_receipt(model)} if model.code_basis==US_CODE else {}),
        "frame_analysis_status": frame_status,
        "physical_stubs": physical_stubs,
        "analysis_warnings": warnings,
        "phase_timings_ms": {
            "validate": validate_ms,
            "compile": compile_ms,
            "assemble": assemble_ms,
            "solve": solve_ms,
            "postprocess": post_ms,
            "results": post_ms,
            "stability": stab_ms,
            "ltb": ltb_ms,
            "components_and_equilibrium": comp_ms,
            "total": total_ms,
        },
        "stiffness_cache_hit": cache_hit,
        "k11_nnz": k11_nnz,
        "p_delta_active": use_p_delta,
        "p_delta_convergence_by_combo": p_delta_convergence,
        "equilibrium_by_combo": equilibrium,
        "load_case_coverage":case_coverage,
        "material_stiffness_basis":stiffness_basis,
        "component_design": components,
        **({"coupled_sleeper_studies":coupled_sleeper_studies} if coupled_sleeper_studies else {}),
        "steel_design": steel_design,
        "model_gaps": ready["gaps"],
        "analysis_method": method_label,
        "coupled_member_ltb": ltb,
        "elastic_stability": stability,
        "anchor_orientation": topo_compat["anchor_orientation"],
        "support_nodes": support_nodes,
        "load_nodes": load_nodes,
        "node_coords": node_coords,
        "inactive_unreferenced_ports": inactive_ports,
        "node_disp_sls": node_disp_sls,
        "node_displacements_all": displacements,
        "member_local_end_actions": ends,
        "fe_compiled_edges": {name: [(sub.i_node.name,sub.j_node.name) for sub in m.sub_members.values()]
                              for name,m in fe.members.items()},
        "member_end_action_basis": "Local nodal member-end forces [Fx,Fy,Fz,Mx,My,Mz] i then j; member-on-node sign opposite; not cut actions.",
        "members": member_results,
        "diagrams": diagrams,
        "member_diagram_fields": {"schema":"steel-sections/member-fields-v1","coverage":{**diagram_coverage,"included_member_count":len(diagram_fields),"included_interval_count":sum(len(v["segments"]) for c in diagram_fields.values() for v in c.values())},"member_lengths":{k:member_results[k]["L_m"] for k in diagram_fields},"case_groups":{"ULS":list(uls_combos),"SLS":list(sls_combos)},"basis":("Recovered P-Delta end actions with small-rotation load-segment polynomials" if use_p_delta else "Actual native linear FEA load-segment polynomials")+". Stations use normalized t from x0 to x1 with independent one-sided cuts. Force axes follow the section axes. Displacement axes follow member local axes.","components":list(COMPONENTS),"displacements":list(DISPLACEMENTS),"members":diagram_fields},
        "geom_members": geom_members,
        "reactions": reactions,
        "sls_combo": sls_primary,
        "action_contract_version": "WORKBENCH-V2",
        "combination_factors": {"ULS": uls_combos, "SLS": sls_combos},
        **({"member_line_loads":[asdict(l) for l in model.member_line_loads],"member_line_load_basis":"Native signed line loads, canonical fractional intervals and actual kN/m"} if model.member_line_loads else {}),
        "analysis_settings": cfg.to_dict(),
        "uls_combos": list(uls_combos.keys()),
        "max_defl_mm": max_defl_mm,
        "deflection_peak": deflection_peak,
        "max_sls_rotation_rad": max_rotation_rad,
        "max_sls_translation_reference_ratio": translation_ratio,
        "defl_limit_mm": defl_limit_mm,
        "defl_ok": deflection_ok,
        "deflection_status": deflection_status,
        "absolute_translation_screen": {"status": absolute_status, "max_mm": max_defl_mm, "limit_mm": defl_limit_mm,
                                        "basis": "Legacy declared global resultant displacement screen; not a member-relative or drift check"},
        "physical_span_serviceability": span_checks_sls,
        "engineering_status":receipt_status,
    }
