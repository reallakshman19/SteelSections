"""Signed cut forces: PyNite local +x i->j, axial positive compression.

Keep raw local and section axes. For +90° about member +x, section y'=-z,
z'=y; engineering major M is Mz' and minor M is My'. Existing magnitude
envelopes remain compatibility fields, never a concurrent six-vector.
"""
from __future__ import annotations

import math
from contextlib import contextmanager
from functools import lru_cache
from typing import Any


@contextmanager
def linear_member_recovery(member: Any):
    """Reuse exact PyNite inputs while collecting one linear member's results.

    Leave PyNite's segmentation, end-release treatment, extrema and one-sided
    load intervals untouched. The element geometry/release state is invariant
    over this synchronous collection, while d and fixed-end reactions depend
    on the load combination and are reused only for the latest combination.
    Never retain result-array caches across members or solve revisions.
    """
    subs = member.sub_members
    if member.model.solution != "Linear" or len(subs) != 1:
        yield
        return
    from Pynite.Member3D import Member3D

    sub = next(iter(subs.values()))
    if type(sub) is not Member3D or any(not active for active in sub.active.values()):
        yield
        return

    names = ("L", "T", "_ke_unc", "ke", "d", "_fer_unc")
    if any(name in vars(sub) for name in names):
        # Keep existing specialized method dispatch and nested scopes intact.
        yield
        return

    length, transform, uncondensed, elastic, local_disp, fixed_end = (
        getattr(sub, name) for name in names
    )
    cached_elastic = lru_cache(maxsize=1)(elastic)
    overrides = (
        lru_cache(maxsize=1)(length),
        lru_cache(maxsize=1)(transform),
        lru_cache(maxsize=1)(uncondensed),
        lambda combo_name=None: cached_elastic(),
        lru_cache(maxsize=1)(local_disp),
        lru_cache(maxsize=1)(fixed_end),
    )
    try:
        for name, method in zip(names, overrides):
            setattr(sub, name, method)
        yield
    finally:
        for name in names:
            vars(sub).pop(name, None)


def _find_seg(segments: list[Any], x: float, length: float) -> Any:
    rx = round(x, 10)
    for seg in segments:
        if rx >= round(seg.x1, 10) and rx < round(seg.x2, 10):
            return seg
    if math.isclose(x, length):
        return segments[-1]
    return segments[-1]


def signed_station_actions(member: Any, combo: str, rotated: bool) -> list[dict[str, Any]]:
    """Evaluate 5 cut stations along member in one segment initialization pass."""
    length = member.L()
    if member._solved_combo is None or member._solved_combo.name != combo:
        member._segment_member(combo)
        member._solved_combo = member.model.load_combos[combo]

    p_delta = member.model.solution == "P-Delta" or (
        member.model.solution == "Pushover" and bool(getattr(member.model, "_pushover_P_Delta", False))
    )
    segs_z = getattr(member, "SegmentsZ", None) or []
    segs_y = getattr(member, "SegmentsY", None) or []
    segs_x = getattr(member, "SegmentsX", None) or []

    if not segs_z or not segs_y or not segs_x:
        result = []
        for frac in (0, 0.25, 0.5, 0.75, 1):
            x = frac * length
            n = float(member.axial(x, combo))
            fy = float(member.shear("Fy", x, combo))
            fz = float(member.shear("Fz", x, combo))
            my = float(member.moment("My", x, combo))
            mz = float(member.moment("Mz", x, combo))
            t = float(member.torque(x, combo))
            result.append({
                "x_m": x, "fraction": frac,
                "local": {"N_compression_kn": n, "Fy_kn": fy, "Fz_kn": fz, "Mx_torsion_knm": t, "My_knm": my, "Mz_knm": mz},
                "section": {"N_compression_kn": n, "Vy_kn": -fz if rotated else fy, "Vz_kn": fy if rotated else fz,
                            "T_knm": t, "M_major_knm": my if rotated else mz, "M_minor_knm": -mz if rotated else my},
            })
        return result

    result = []
    for frac in (0, 0.25, 0.5, 0.75, 1):
        x = frac * length
        sz = _find_seg(segs_z, x, length)
        sy = _find_seg(segs_y, x, length)
        sx = _find_seg(segs_x, x, length)
        xz = x - sz.x1
        xy = x - sy.x1
        n = float(sz.axial(xz))
        fy = float(sz.shear(xz))
        fz = float(sy.shear(xy))
        mz = float(sz.moment(xz, p_delta))
        my = float(sy.moment(xy, p_delta))
        t = float(sx.torsion())
        result.append({
            "x_m": x, "fraction": frac,
            "local": {"N_compression_kn": n, "Fy_kn": fy, "Fz_kn": fz, "Mx_torsion_knm": t, "My_knm": my, "Mz_knm": mz},
            "section": {"N_compression_kn": n, "Vy_kn": -fz if rotated else fy, "Vz_kn": fy if rotated else fz,
                        "T_knm": t, "M_major_knm": my if rotated else mz, "M_minor_knm": -mz if rotated else my},
        })
    return result


def h1_concurrent_sample_actions(member: Any, combo: str, rotated: bool,
                                 quarter_stations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Supplement the five display cuts with exact one-sided native load boundaries.

    Preserve the five legacy stations unchanged. Split physical members and
    distributed-load intervals contribute both limits at internal boundaries.
    All six components are evaluated from the same native submember, side,
    coordinate and combination. This is still a sampled lower bound.
    """
    result = [{**s, "sample_side": "native_quarter"} for s in quarter_stations]
    total = member.L()
    offset = 0.0
    p_delta = member.model.solution == "P-Delta" or (
        member.model.solution == "Pushover" and bool(getattr(member.model, "_pushover_P_Delta", False))
    )
    for sub in member.sub_members.values():
        if sub._solved_combo is None or sub._solved_combo.name != combo:
            sub._segment_member(combo)
            sub._solved_combo = sub.model.load_combos[combo]
        axes = [sub.SegmentsZ, sub.SegmentsY, sub.SegmentsX]
        if all(axes):
            # Native segment lists generally have identical partitioning.
            # Use the union so a directional split cannot make a mixed-side cut.
            boundaries = sorted({float(x) for segs in axes for seg in segs
                                 for x in (seg.x1, seg.x2)})
            for lo, hi in zip(boundaries, boundaries[1:]):
                if hi <= lo:
                    continue
                mid = (lo + hi) / 2
                segments = [next((seg for seg in seq if seg.x1 <= mid < seg.x2), None)
                            for seq in axes]
                if any(seg is None for seg in segments):
                    # Never synthesize actions when a native interval is absent.
                    continue
                sz, sy, sx = segments
                for x, side in ((lo, "right"), (hi, "left")):
                    xx = offset + x
                    if math.isclose(xx, 0., abs_tol=1e-10) or math.isclose(xx, total, rel_tol=0., abs_tol=1e-10):
                        continue
                    n = float(sz.axial(x - sz.x1))
                    fy = float(sz.shear(x - sz.x1))
                    fz = float(sy.shear(x - sy.x1))
                    mz = float(sz.moment(x - sz.x1, p_delta))
                    my = float(sy.moment(x - sy.x1, p_delta))
                    t = float(sx.torsion())
                    result.append({
                        "x_m": xx, "fraction": xx / total, "sample_side": side,
                        "local": {"N_compression_kn": n, "Fy_kn": fy, "Fz_kn": fz,
                                  "Mx_torsion_knm": t, "My_knm": my, "Mz_knm": mz},
                        "section": {"N_compression_kn": n, "Vy_kn": -fz if rotated else fy,
                                    "Vz_kn": fy if rotated else fz, "T_knm": t,
                                    "M_major_knm": my if rotated else mz,
                                    "M_minor_knm": -mz if rotated else my},
                    })
        offset += sub.L()
    return sorted(result, key=lambda s: (s["x_m"], {"left": 0, "native_quarter": 1, "right": 2}[s["sample_side"]]))


def fast_member_combo_actions(member: Any, combo: str, rotated: bool) -> tuple[dict[str, float], dict[str, float], list[dict[str, Any]]]:
    """Compute member extrema envelopes, 5 quarter moments, and signed cut stations in one segmentation pass."""
    length = member.L()
    p_delta = member.model.solution == "P-Delta" or (
        member.model.solution == "Pushover" and bool(getattr(member.model, "_pushover_P_Delta", False))
    )
    subs = list(member.sub_members.values())
    if len(subs) == 1:
        sub = subs[0]
        if sub._solved_combo is None or sub._solved_combo.name != combo:
            sub._segment_member(combo)
            sub._solved_combo = sub.model.load_combos[combo]
        szs = sub.SegmentsZ
        sys_ = sub.SegmentsY
        sxs = sub.SegmentsX
        if szs and sys_ and sxs:
            mz_abs = max((max(abs(s.max_moment(p_delta)), abs(s.min_moment(p_delta))) for s in szs), default=0.0)
            my_abs = max((max(abs(s.max_moment(p_delta)), abs(s.min_moment(p_delta))) for s in sys_), default=0.0)
            vy_abs = max((max(abs(s.max_shear()), abs(s.min_shear())) for s in szs), default=0.0)
            vz_abs = max((max(abs(s.max_shear()), abs(s.min_shear())) for s in sys_), default=0.0)
            ax_max = max((s.max_axial() for s in szs), default=0.0)
            ax_min = min((s.min_axial() for s in szs), default=0.0)
            torq = max((max(abs(s.max_torsion()), abs(s.min_torsion())) for s in sxs), default=0.0)
            stations = signed_station_actions(sub, combo, rotated)
            mx_sec, my_sec = (my_abs, mz_abs) if rotated else (mz_abs, my_abs)
            vy_sec, vz_sec = (vz_abs, vy_abs) if rotated else (vy_abs, vz_abs)
            f_comp = max(0.0, float(ax_max))
            f_tens = max(0.0, float(-ax_min))
            key_m = "My_knm" if rotated else "Mz_knm"
            quarters = {
                "m_start": float(stations[0]["local"][key_m]),
                "m_q2": float(stations[1]["local"][key_m]),
                "m_q3": float(stations[2]["local"][key_m]),
                "m_q4": float(stations[3]["local"][key_m]),
                "m_end": float(stations[4]["local"][key_m]),
            }
            env = {
                "Mx_knm": float(mx_sec), "My_knm": float(my_sec),
                "Vy_kn": float(vy_sec), "Vz_kn": float(vz_sec),
                "F_comp_kn": f_comp, "F_tens_kn": f_tens, "T_knm": float(torq),
            }
            return env, quarters, stations

    # Fallback path for split multi-submember elements uses PyNite exact member queries
    maj_axis = "My" if rotated else "Mz"
    m_z = max(abs(member.max_moment("Mz", combo)), abs(member.min_moment("Mz", combo)))
    m_y = max(abs(member.max_moment("My", combo)), abs(member.min_moment("My", combo)))
    v_y = max(abs(member.max_shear("Fy", combo)), abs(member.min_shear("Fy", combo)))
    v_z = max(abs(member.max_shear("Fz", combo)), abs(member.min_shear("Fz", combo)))
    ax_max = member.max_axial(combo)
    ax_min = member.min_axial(combo)
    torq = max(abs(member.max_torque(combo)), abs(member.min_torque(combo)))
    mx_sec, my_sec = (m_y, m_z) if rotated else (m_z, m_y)
    vy_sec, vz_sec = (v_z, v_y) if rotated else (v_y, v_z)
    env = {
        "Mx_knm": float(mx_sec), "My_knm": float(my_sec),
        "Vy_kn": float(vy_sec), "Vz_kn": float(vz_sec),
        "F_comp_kn": max(0.0, float(ax_max)), "F_tens_kn": max(0.0, float(-ax_min)), "T_knm": float(torq),
    }
    quarters = {
        "m_start": float(member.moment(maj_axis, 0.0, combo)),
        "m_q2": float(member.moment(maj_axis, 0.25 * length, combo)),
        "m_q3": float(member.moment(maj_axis, 0.50 * length, combo)),
        "m_q4": float(member.moment(maj_axis, 0.75 * length, combo)),
        "m_end": float(member.moment(maj_axis, length, combo)),
    }
    return env, quarters, signed_station_actions(member, combo, rotated)


def fast_member_diagrams(member: Any, combo: str, rotated: bool) -> dict[str, Any]:
    """Sample 11 diagram stations directly from already-segmented sub-member polynomials."""
    L_m = member.L()
    xs_d = [L_m * i / 10.0 for i in range(11)]
    p_delta = member.model.solution == "P-Delta" or (
        member.model.solution == "Pushover" and bool(getattr(member.model, "_pushover_P_Delta", False))
    )
    subs = list(member.sub_members.values())
    if len(subs) == 1:
        sub = subs[0]
        if sub._solved_combo is None or sub._solved_combo.name != combo:
            sub._segment_member(combo)
            sub._solved_combo = sub.model.load_combos[combo]
        szs, sys_ = sub.SegmentsZ, sub.SegmentsY
        if szs and sys_:
            sign_other = -1.0 if rotated else 1.0
            mz_out, my_out, vy_out, n_out = [], [], [], []
            for x in xs_d:
                sz = _find_seg(szs, x, L_m)
                sy = _find_seg(sys_, x, L_m)
                xz, xy = x - sz.x1, x - sy.x1
                m_z = float(sz.moment(xz, p_delta))
                m_y = float(sy.moment(xy, p_delta))
                v_y = float(sz.shear(xz))
                v_z = float(sy.shear(xy))
                mz_out.append(m_y if rotated else m_z)
                my_out.append(sign_other * (m_z if rotated else m_y))
                vy_out.append(sign_other * (v_z if rotated else v_y))
                n_out.append(float(sz.axial(xz)))
            return {"x_m": xs_d, "Mz_knm": mz_out, "My_knm": my_out, "Vy_kn": vy_out, "N_kn": n_out}

    maj_axis = "My" if rotated else "Mz"
    min_axis = "Mz" if rotated else "My"
    shr_axis = "Fz" if rotated else "Fy"
    sgn = -1.0 if rotated else 1.0
    return {
        "x_m": xs_d,
        "Mz_knm": [float(member.moment(maj_axis, x, combo)) for x in xs_d],
        "My_knm": [sgn * float(member.moment(min_axis, x, combo)) for x in xs_d],
        "Vy_kn": [sgn * float(member.shear(shr_axis, x, combo)) for x in xs_d],
        "N_kn": [float(member.axial(x, combo)) for x in xs_d],
    }


def fast_member_local_end_forces(member: Any, combo: str, cache: dict[str, tuple[Any, Any]] | None = None) -> list[float]:
    """Compute member local end force 12-vector reusing invariant linear ke() and T() across combos."""
    if member.model.solution in {"P-Delta", "Pushover"}:
        return [float(x) for x in member.f(combo).ravel()]
    subs = list(member.sub_members.values())
    if len(subs) == 1 and cache is not None:
        sub = subs[0]
        if sub.active.get(combo, True):
            key = sub.name
            cached = cache.get(key)
            if cached is None:
                cached = (sub.ke(combo), sub.T())
                cache[key] = cached
            ke_mat, T_mat = cached
            d_loc = T_mat @ sub.D(combo)
            f_vec = ke_mat @ d_loc + sub.fer(combo)
            return [float(x) for x in f_vec.ravel()]
    return [float(x) for x in member.f(combo).ravel()]


def recover_member_local_end_forces(
    model: Any, member_names: Any, combination_names: Any, *, allow_batch: bool,
) -> dict[str, dict[str, list[float]]]:
    """Recover the complete physical-member/combination signed end-force table.

    Linear, active, single-submember elements use the same PyNite ke, T and
    condensed fixed-end reactions. Build the latter once per relevant member
    load case and superpose the original combination factors. All split,
    inactive, or nonlinear end forces remain on the scalar PyNite path.
    This is local to one solved model; nothing survives a load/model edit.
    """
    from Pynite.LoadCombo import LoadCombo
    import numpy as np

    combos = tuple(combination_names)
    out: dict[str, dict[str, list[float]]] = {c: {} for c in combos}
    if not combos:
        return out
    old_cache: dict[str, tuple[Any, Any]] = {}

    def scalar(member: Any, name: str) -> None:
        for c in combos:
            out[c][name] = fast_member_local_end_forces(member, c, old_cache)

    names = tuple(member_names)
    if not allow_batch or model.solution != "Linear" or len(combos) < 2:
        for name in names:
            scalar(model.members[name], name)
        return out

    # A displacement column has the six original global nodal DOFs in
    # PyNite's D() order. Cache per node, while the output table stays
    # exactly as before (no reduced result profile or omitted combo).
    dofs = ("DX", "DY", "DZ", "RX", "RY", "RZ")
    nodes: dict[str, Any] = {}

    def node_columns(node: Any) -> Any:
        key = node.name
        if key not in nodes:
            nodes[key] = np.array([[getattr(node, d)[c] for c in combos] for d in dofs], dtype=float)
        return nodes[key]

    factors = [tuple(model.load_combos[c].factors.items()) for c in combos]
    cases = tuple(dict.fromkeys(case for row in factors for case, factor in row if factor != 0.0))
    unit_names: dict[str, str] = {}
    try:
        for case in cases:
            key = f"__STEEL_END_FORCE_UNIT__{case}"
            while key in model.load_combos:
                key = "_" + key
            # add_load_combo resets the model's solved flag. These local FER
            # queries need factors only; don't modify solution/active state.
            model.load_combos[key] = LoadCombo(key, None, {case: 1.0})
            unit_names[case] = key
        for name in names:
            member = model.members[name]
            if len(member.sub_members) != 1:
                scalar(member, name)
                continue
            sub = next(iter(member.sub_members.values()))
            if not all(sub.active.get(c, True) for c in combos):
                scalar(member, name)
                continue
            key = combos[0]
            d_global = np.concatenate((node_columns(sub.i_node), node_columns(sub.j_node)), axis=0)
            columns = sub.ke(key) @ (sub.T() @ d_global)
            relevant = {row[3] for row in sub.PtLoads} | {row[5] for row in sub.DistLoads}
            local_fer = {case: sub.fer(unit_names[case])[:, 0] for case in cases if case in relevant}
            if local_fer:
                fixed = np.zeros_like(columns)
                for i, row in enumerate(factors):
                    for case, factor in row:
                        if factor != 0.0 and case in local_fer:
                            fixed[:, i] += factor * local_fer[case]
                columns += fixed
            if not np.isfinite(columns).all():
                scalar(member, name)
                continue
            for c, row in zip(combos, columns.T.tolist()):
                out[c][name] = row
    finally:
        for key in unit_names.values():
            model.load_combos.pop(key, None)
    return out


def global_reaction(node: Any, combo: str) -> dict[str, float]:
    return {
        key: float(getattr(node, attr)[combo])
        for key, attr in (
            ("Fx_kn", "RxnFX"), ("Fy_kn", "RxnFY"), ("Fz_kn", "RxnFZ"),
            ("Mx_knm", "RxnMX"), ("My_knm", "RxnMY"), ("Mz_knm", "RxnMZ"),
        )
    }


def reaction_envelope(cases: dict[str, dict[str, float]]) -> dict[str, float]:
    return {k: max((r[k] for r in cases.values()), key=abs) for k in next(iter(cases.values()))}



def physical_axial_segments(member: Any, combo: str) -> list[tuple[float, float, float, float]]:
    """Return one-sided signed axial force at each native load interval end."""
    rows = []
    L = member.L()
    offset = 0.
    for sub in member.sub_members.values():
        if sub._solved_combo is None or sub._solved_combo.name != combo:
            sub._segment_member(combo)
            sub._solved_combo = sub.model.load_combos[combo]
        for seg in sub.SegmentsZ:
            length = seg.x2 - seg.x1
            if length <= 0.:
                continue
            a, b = (round((offset + x) / L, 12) for x in (seg.x1,seg.x2))
            rows.append((a,b,float(seg.axial(0.)),float(seg.axial(length))))
        offset += sub.L()
    return rows
