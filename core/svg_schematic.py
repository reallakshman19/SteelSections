"""Pure-Python vector SVG generator for pipe-support structures, connections, and BMD/SFD."""
from __future__ import annotations

import html
import math


def _esc(val: object) -> str:
    return html.escape(str(val), quote=True)


def _ur_color(ur: float | None, role: str = "beam") -> str:
    if ur is not None:
        if ur > 1.0:
            return "#dc2626"
        if ur >= 0.7:
            return "#d97706"
        return "#1d4ed8"
    return "#0d9488" if role == "brace" else "#0f3d6e"


def _svg_defs() -> str:
    return """<defs>
  <pattern id="conc-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="8" height="8" fill="#e2e8f0"/>
    <line x1="0" y1="0" x2="0" y2="8" stroke="#64748b" stroke-width="1.2"/>
  </pattern>
  <marker id="arrow-load" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
    <path d="M 0 1 L 10 5 L 0 9 z" fill="#b91c1c"/>
  </marker>
  <marker id="arrow-dim" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
    <path d="M 0 2 L 10 5 L 0 8 z" fill="#475569"/>
  </marker>
  <g id="sym-weld-corner">
    <polygon points="0,0 8,0 0,8" fill="#0f172a"/>
    <polygon points="0,0 -8,0 0,-8" fill="#0f172a"/>
  </g>
  <g id="sym-bolted-moment">
    <rect x="-3" y="-17" width="6" height="34" fill="#334155" rx="1"/>
    <circle cx="0" cy="-11" r="2.8" fill="#f8fafc" stroke="#0f172a" stroke-width="1.4"/>
    <circle cx="0" cy="11" r="2.8" fill="#f8fafc" stroke="#0f172a" stroke-width="1.4"/>
  </g>
  <g id="sym-bolted-pin">
    <rect x="-2" y="-11" width="10" height="22" fill="#cbd5e1" stroke="#334155" stroke-width="1"/>
    <circle cx="3" cy="-5" r="2" fill="#0f172a"/>
    <circle cx="3" cy="5" r="2" fill="#0f172a"/>
    <circle cx="0" cy="0" r="4.5" fill="#ffffff" stroke="#b91c1c" stroke-width="1.8"/>
  </g>
</defs>"""


def _est_box(x: float, y: float, text: str, fs: float, anchor: str) -> tuple[float, float, float, float]:
    w = len(text) * fs * 0.56 + 8.0
    if anchor == "start":
        x0 = x - 2.0
    elif anchor == "end":
        x0 = x - w + 2.0
    else:
        x0 = x - 0.5 * w
    return (x0, y - fs * 0.95, x0 + w, y + fs * 0.30)


def _boxes_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], pad: float = 2.0) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def _place_clear(
    x: float,
    y: float,
    text: str,
    fs: float,
    anchor: str,
    placed: list[tuple[float, float, float, float]],
    step_y: float = 15.0,
    max_tries: int = 10,
    min_y: float = 52.0,
    max_y: float = 485.0,
) -> float:
    for i in range(max_tries):
        cy = y + i * step_y
        box = _est_box(x, cy, text, fs, anchor)
        if box[1] >= min_y and box[3] <= max_y and not any(_boxes_overlap(box, p) for p in placed):
            placed.append(box)
            return cy
    alt_y = min(max(y, min_y + fs), max_y - 4.0)
    placed.append(_est_box(x, alt_y, text, fs, anchor))
    return alt_y


def render_structure_svg(
    scene: dict,
    support_title: str = "Pipe Support Structure & Connections",
    width: int = 940,
    height: int = 520,
) -> str:
    """Render an interactive/printable SVG elevation with typologies, joints (welded/bolted/pinned), supports, and peak deflection."""
    members = scene.get("members") or []
    if not members:
        return ""

    xs = [m["xi"] for m in members] + [m["xj"] for m in members]
    ys = [m["yi"] for m in members] + [m["yj"] for m in members]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(max_x - min_x, 0.2)
    span_y = max(max_y - min_y, 0.2)

    pad_l, pad_r, pad_t, pad_b = 118.0, 112.0, 116.0, 116.0
    scale = min((width - pad_l - pad_r) / span_x, (height - pad_t - pad_b) / span_y)
    draw_w = span_x * scale
    draw_h = span_y * scale
    off_x = pad_l + 0.5 * ((width - pad_l - pad_r) - draw_w)
    off_y = pad_t + 0.5 * ((height - pad_t - pad_b) - draw_h)

    def px(x_m: float, y_m: float) -> tuple[float, float]:
        return off_x + (x_m - min_x) * scale, off_y + (max_y - y_m) * scale

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{_esc(support_title)}" style="width:100%;height:auto;background:#ffffff;border:1px solid #d1dce4;border-radius:6px;font-family:system-ui,-apple-system,sans-serif">',
        _svg_defs(),
        f'<text x="16" y="22" font-size="14" font-weight="700" fill="#0f3d6e">{_esc(support_title)}</text>',
    ]
    subtitle = f"Typology: {scene.get('support_type', 'Frame')} | Code: {scene.get('code_basis', 'BS5950_BS8110_LEGACY')}"
    parts.append(f'<text x="16" y="38" font-size="11" fill="#475569">{_esc(subtitle)}</text>')
    placed_boxes: list[tuple[float, float, float, float]] = [
        (0.0, 0.0, float(width), 46.0),
        (0.0, float(height - 38), float(width), float(height)),
    ]

    # 1. Support substrates, baseplates, anchor bolts, and shear lugs
    supports = scene.get("supports") or []
    for sp in supports:
        sx, sy = px(sp["x"], sp["y"])
        ori = sp.get("orientation", "floor_post")
        plate_w = max(min(sp.get("plate_B_mm", 350.0) / 1000.0 * scale, 72.0), 34.0)
        plate_t = max(min(sp.get("plate_t_mm", 25.0) / 3.5, 10.0), 5.0)
        n_bolts = int(sp.get("n_bolts", 4))
        bolt_offsets = (-plate_w * 0.36, 0.0, plate_w * 0.36) if n_bolts == 6 else (-plate_w * 0.36, plate_w * 0.36)
        bolt_lbl = f"{n_bolts}x {sp.get('bolt_dia', 'M20')} Gr.{sp.get('bolt_grade', '8.8')}"
        weld_leg = int(round(float(sp.get("weld_leg_mm", scene.get("weld_leg_mm", 8.0)))))
        if ori == "floor_post":
            parts.append(f'<rect x="{sx - plate_w*0.85:.1f}" y="{sy + plate_t:.1f}" width="{plate_w*1.7:.1f}" height="24" fill="url(#conc-hatch)" stroke="#475569" stroke-width="1"/>')
            parts.append(f'<rect x="{sx - plate_w/2:.1f}" y="{sy:.1f}" width="{plate_w:.1f}" height="{plate_t:.1f}" fill="#334155"/>')
            for bx in bolt_offsets:
                parts.append(f'<line x1="{sx+bx:.1f}" y1="{sy-4:.1f}" x2="{sx+bx:.1f}" y2="{sy+22:.1f}" stroke="#0f172a" stroke-width="2"/>')
                parts.append(f'<rect x="{sx+bx-3:.1f}" y="{sy-5:.1f}" width="6" height="4" fill="#0f172a"/>')
            if sp.get("use_shear_lug"):
                lug_w = max(min(float(sp.get("lug_thick_mm", 20.0)) / 2.5, 14.0), 7.0)
                lug_h = max(min(float(sp.get("lug_depth_mm", 100.0)) / 7.5, 18.0), 10.0)
                parts.append(f'<rect x="{sx - lug_w/2:.1f}" y="{sy+plate_t:.1f}" width="{lug_w:.1f}" height="{lug_h:.1f}" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx-9:.1f},{sy:.1f} {sx-9:.1f},{sy-8:.1f} {sx-17:.1f},{sy:.1f}" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx+9:.1f},{sy:.1f} {sx+9:.1f},{sy-8:.1f} {sx+17:.1f},{sy:.1f}" fill="#0f172a"/>')
            sp_txt = f"{bolt_lbl} + {weld_leg}mm CFW"
            parts.append(f'<text x="{sx:.1f}" y="{sy+42:.1f}" text-anchor="middle" font-size="9.5" fill="#334155">{_esc(sp_txt)}</text>')
            placed_boxes.append(_est_box(sx, sy + 42.0, sp_txt, 9.5, "middle"))
        elif ori == "overhead_hanger":
            parts.append(f'<rect x="{sx - plate_w*0.85:.1f}" y="{sy - 28:.1f}" width="{plate_w*1.7:.1f}" height="22" fill="url(#conc-hatch)" stroke="#475569" stroke-width="1"/>')
            parts.append(f'<rect x="{sx - plate_w/2:.1f}" y="{sy - plate_t:.1f}" width="{plate_w:.1f}" height="{plate_t:.1f}" fill="#334155"/>')
            for bx in bolt_offsets:
                parts.append(f'<line x1="{sx+bx:.1f}" y1="{sy-22:.1f}" x2="{sx+bx:.1f}" y2="{sy+4:.1f}" stroke="#0f172a" stroke-width="2"/>')
                parts.append(f'<rect x="{sx+bx-3:.1f}" y="{sy+1:.1f}" width="6" height="4" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx-9:.1f},{sy:.1f} {sx-9:.1f},{sy+8:.1f} {sx-17:.1f},{sy:.1f}" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx+9:.1f},{sy:.1f} {sx+9:.1f},{sy+8:.1f} {sx+17:.1f},{sy:.1f}" fill="#0f172a"/>')
            sp_txt = f"Overhead {bolt_lbl}"
            parts.append(f'<text x="{sx:.1f}" y="{sy-34:.1f}" text-anchor="middle" font-size="9.5" fill="#334155">{_esc(sp_txt)}</text>')
            placed_boxes.append(_est_box(sx, sy - 34.0, sp_txt, 9.5, "middle"))
        elif ori == "wall_bracket":
            parts.append(f'<rect x="{sx - 28:.1f}" y="{sy - plate_w*0.8:.1f}" width="22" height="{plate_w*1.6:.1f}" fill="url(#conc-hatch)" stroke="#475569" stroke-width="1"/>')
            parts.append(f'<rect x="{sx - plate_t:.1f}" y="{sy - plate_w/2:.1f}" width="{plate_t:.1f}" height="{plate_w:.1f}" fill="#334155"/>')
            for by in bolt_offsets:
                parts.append(f'<line x1="{sx-22:.1f}" y1="{sy+by:.1f}" x2="{sx+4:.1f}" y2="{sy+by:.1f}" stroke="#0f172a" stroke-width="2"/>')
                parts.append(f'<rect x="{sx+1:.1f}" y="{sy+by-3:.1f}" width="4" height="6" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx:.1f},{sy-9:.1f} {sx+8:.1f},{sy-9:.1f} {sx:.1f},{sy-17:.1f}" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx:.1f},{sy+9:.1f} {sx+8:.1f},{sy+9:.1f} {sx:.1f},{sy+17:.1f}" fill="#0f172a"/>')
            parts.append(f'<text x="{sx-32:.1f}" y="{sy+3:.1f}" text-anchor="end" font-size="9.5" fill="#334155">{_esc(bolt_lbl)}</text>')
            placed_boxes.append(_est_box(sx - 32.0, sy + 3.0, bolt_lbl, 9.5, "end"))

    # Combined strip footing tie beam indicator for Goalpost
    if scene.get("support_type") == "Goalpost" and scene.get("footing_mode") == "Combined Strip" and len(supports) == 2:
        s0x, s0y = px(supports[0]["x"], supports[0]["y"])
        s1x, _ = px(supports[1]["x"], supports[1]["y"])
        parts.append(f'<rect x="{min(s0x,s1x)-24:.1f}" y="{s0y+24:.1f}" width="{abs(s1x-s0x)+48:.1f}" height="12" fill="url(#conc-hatch)" stroke="#475569" stroke-width="1"/>')

    # 2. Steel members with scaled section depth/width silhouettes & UR color
    beam_count = sum(1 for mm in members if mm.get("role") == "beam")
    h_beam_idx = 0
    for m in members:
        x1, y1 = px(m["xi"], m["yi"])
        x2, y2 = px(m["xj"], m["yj"])
        dx, dy = x2 - x1, y2 - y1
        seg_len = math.hypot(dx, dy)
        if seg_len < 1e-6:
            continue
        nx, ny = -dy / seg_len, dx / seg_len
        d_vis_m = m.get("B_m", 0.15) if m.get("rotated_90") else m.get("D_m", 0.15)
        half_w = max(min(0.5 * d_vis_m * scale, 12.0), 4.0)
        color = _ur_color(m.get("gov_ur"), m.get("role", "beam"))
        poly = (
            f"{x1 + nx*half_w:.1f},{y1 + ny*half_w:.1f} "
            f"{x2 + nx*half_w:.1f},{y2 + ny*half_w:.1f} "
            f"{x2 - nx*half_w:.1f},{y2 - ny*half_w:.1f} "
            f"{x1 - nx*half_w:.1f},{y1 - ny*half_w:.1f}"
        )
        ur_str = f" · UR {m['gov_ur']:.2f}" if m.get("gov_ur") is not None else ""
        parts.append(
            f'<g class="svg-member" data-member="{_esc(m["name"])}" data-section="{_esc(m["section"])}" data-ur="{_esc(m.get("gov_ur", ""))}">'
            f'<polygon points="{poly}" fill="{color}" fill-opacity="0.18" stroke="{color}" stroke-width="2"/>'
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="1" stroke-dasharray="4 3"/>'
        )
        mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        lbl = f"{m['name']} ({m['section']}{ur_str})"
        frame_mid_x = off_x + 0.5 * draw_w
        if abs(dx) >= abs(dy):
            is_bottom_beam = abs(m["yi"] - min_y) < 1e-6 and abs(m["yj"] - min_y) < 1e-6
            if scene.get("support_type") == "T-Post" and beam_count >= 2:
                ly_pref = my + half_w + 17.0
                if mx < frame_mid_x - 2.0:
                    lx, anchor = max(x2 - 14.0, x1 + 6.0), "end"
                else:
                    lx, anchor = min(x1 + 14.0, x2 - 6.0), "start"
            elif beam_count >= 2 and seg_len < 220.0:
                row = h_beam_idx
                if h_beam_idx % 2 == 0:
                    lx = min(max(off_x + 15.0, x1 + 14.0), frame_mid_x - 8.0) if draw_w >= 170.0 else frame_mid_x
                    anchor = "start" if draw_w >= 170.0 else "middle"
                else:
                    lx = max(min(off_x + draw_w - 15.0, x2 - 14.0), frame_mid_x + 8.0) if draw_w >= 170.0 else frame_mid_x
                    anchor = "end" if draw_w >= 170.0 else "middle"
                ly_pref = my + half_w + 17.0 + row * 15.0
                h_beam_idx += 1
            else:
                ly_pref = (my - half_w - 12.0) if (is_bottom_beam and scene.get("support_type") == "Cantilever") else (my + half_w + 17.0)
                lx, anchor = mx, "middle"
                h_beam_idx += 1
            ly = _place_clear(lx, ly_pref, lbl, 9.5, anchor, placed_boxes, step_y=15.0, max_y=float(height - 64))
            parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="9.5" font-weight="600" fill="#1e293b" paint-order="stroke" stroke="#ffffff" stroke-width="4" stroke-linejoin="round">{_esc(lbl)}</text>')
        elif abs(dx) > 4.0 and abs(dy) > 4.0:
            side = -1.0 if mx < frame_mid_x else 1.0
            anchor = "end" if side < 0 else "start"
            lx = mx + side * (half_w + 9.0)
            ly = _place_clear(lx, my + 4.0, lbl, 9.0, anchor, placed_boxes, step_y=14.0)
            parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="9" font-weight="600" fill="#0d9488" paint-order="stroke" stroke="#ffffff" stroke-width="4" stroke-linejoin="round">{_esc(lbl)}</text>')
        else:
            # Place all vertical post labels to the right (+X) so left-side H dimension never collides.
            lx = mx + half_w + 9.0
            ly = _place_clear(lx, my + 3.0, lbl, 9.5, "start", placed_boxes, step_y=15.0)
            parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="start" font-size="9.5" font-weight="600" fill="#1e293b" paint-order="stroke" stroke="#ffffff" stroke-width="4" stroke-linejoin="round">{_esc(lbl)}</text>')
        parts.append("</g>")

    # 3. Connection / Joint detailing glyphs (welded, bolted end-plate, bolted pinned cleat, pinned gusset)
    for j in scene.get("joints") or []:
        jx, jy = px(j["x"], j["y"])
        kind = j.get("connection_kind", "welded_moment")
        spec = j.get("spec", "")
        at_left_outer = span_x > 0.2 and abs(j["x"] - min_x) < 1e-6 and kind != "pinned_gusset"
        parts.append(f'<g class="svg-joint" data-node="{_esc(j.get("node", ""))}" data-kind="{_esc(kind)}" data-spec="{_esc(spec)}">')
        if kind == "welded_moment":
            parts.append(f'<use href="#sym-weld-corner" x="{jx:.1f}" y="{jy:.1f}"/>')
            s_dir = -1.0 if at_left_outer else 1.0
            t_anchor = "end" if at_left_outer else "start"
            j_txt = spec or "CFW"
            jy_lbl = _place_clear(jx + 41 * s_dir, jy - 22.0, j_txt, 9.0, t_anchor, placed_boxes, step_y=-14.0)
            parts.append(f'<line x1="{jx+6*s_dir:.1f}" y1="{jy-6:.1f}" x2="{jx+22*s_dir:.1f}" y2="{jy_lbl+2:.1f}" stroke="#0f172a" stroke-width="1"/>')
            parts.append(f'<line x1="{jx+22*s_dir:.1f}" y1="{jy_lbl+2:.1f}" x2="{jx+74*s_dir:.1f}" y2="{jy_lbl+2:.1f}" stroke="#0f172a" stroke-width="1"/>')
            tri_x0 = jx + 30 * s_dir
            tri_x1 = jx + (30 + 7) * s_dir
            parts.append(f'<polygon points="{tri_x0:.1f},{jy_lbl+2:.1f} {tri_x0:.1f},{jy_lbl-5:.1f} {tri_x1:.1f},{jy_lbl+2:.1f}" fill="none" stroke="#0f172a" stroke-width="1.2"/>')
            parts.append(f'<circle cx="{jx+22*s_dir:.1f}" cy="{jy_lbl+2:.1f}" r="2.6" fill="none" stroke="#0f172a" stroke-width="1"/>')
            parts.append(f'<text x="{jx+41*s_dir:.1f}" y="{jy_lbl:.1f}" text-anchor="{t_anchor}" font-size="9" font-weight="600" fill="#0f172a" paint-order="stroke" stroke="#ffffff" stroke-width="3.5" stroke-linejoin="round">{_esc(j_txt)}</text>')
        elif kind == "bolted_endplate":
            parts.append(f'<use href="#sym-bolted-moment" x="{jx:.1f}" y="{jy:.1f}"/>')
            lx_lbl = jx - 12.0 if at_left_outer else jx + 12.0
            t_anchor = "end" if at_left_outer else "start"
            j_txt = spec or "Bolted M-EP"
            jy_lbl = _place_clear(lx_lbl, jy - 16.0, j_txt, 9.0, t_anchor, placed_boxes, step_y=-14.0)
            parts.append(f'<text x="{lx_lbl:.1f}" y="{jy_lbl:.1f}" text-anchor="{t_anchor}" font-size="9" font-weight="600" fill="#0f172a" paint-order="stroke" stroke="#ffffff" stroke-width="3.5" stroke-linejoin="round">{_esc(j_txt)}</text>')
        else:
            parts.append(f'<use href="#sym-bolted-pin" x="{jx:.1f}" y="{jy:.1f}"/>')
            lx_lbl = jx - 12.0 if at_left_outer else jx + 12.0
            t_anchor = "end" if at_left_outer else "start"
            j_txt = spec or "Pinned Bolted"
            jy_lbl = _place_clear(lx_lbl, jy + 15.0, j_txt, 9.0, t_anchor, placed_boxes, step_y=14.0)
            parts.append(f'<text x="{lx_lbl:.1f}" y="{jy_lbl:.1f}" text-anchor="{t_anchor}" font-size="9" font-weight="600" fill="#b91c1c" paint-order="stroke" stroke="#ffffff" stroke-width="3.5" stroke-linejoin="round">{_esc(j_txt)}</text>')
        parts.append("</g>")

    # 4. Pipe loads & eccentricity arrows
    for pl in scene.get("pipe_loads") or []:
        lx, ly = px(pl["x"], pl["y"])
        ey = float(pl.get("eccentricity_y_m", 0.0))
        ez = float(pl.get("eccentricity_z_m", 0.0))
        ecc_txt = f" e=({ey:g},{ez:g})m" if (ey or ez) else ""
        pl_txt = f'{pl["label"]}: {pl["fy_vertical_kn"]:g}kN{ecc_txt}'
        lbl_y = _place_clear(lx, ly - 44.0, pl_txt, 9.5, "middle", placed_boxes, step_y=-14.0, min_y=52.0)
        stem_top = lbl_y + 8.0
        parts.append(f'<line x1="{lx:.1f}" y1="{stem_top:.1f}" x2="{lx:.1f}" y2="{ly-6:.1f}" stroke="#b91c1c" stroke-width="2" marker-end="url(#arrow-load)"/>')
        parts.append(f'<circle cx="{lx:.1f}" cy="{stem_top-2:.1f}" r="4" fill="#fee2e2" stroke="#b91c1c" stroke-width="1.5"/>')
        parts.append(f'<text x="{lx:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="9.5" font-weight="600" fill="#b91c1c" paint-order="stroke" stroke="#ffffff" stroke-width="3.5" stroke-linejoin="round">{_esc(pl_txt)}</text>')

    # 5. Deflection peak marker
    peak = scene.get("deflection_peak")
    if peak and peak.get("member") and peak.get("station_m") is not None:
        pm = next((m for m in members if m["name"] == peak["member"]), None)
        if pm:
            seg_l = math.hypot(pm["xj"] - pm["xi"], pm["yj"] - pm["yi"])
            frac = min(max(peak["station_m"] / max(seg_l, 1e-9), 0.0), 1.0)
            px_m = pm["xi"] + frac * (pm["xj"] - pm["xi"])
            py_m = pm["yi"] + frac * (pm["yj"] - pm["yi"])
            gx, gy = px(px_m, py_m)
            is_bot = abs(pm["yi"] - min_y) < 1e-6 and abs(pm["yj"] - min_y) < 1e-6
            pk_txt = f'Peak δ={peak["max_mm"]:.2f}mm ({peak["combo"]})'
            if pm.get("role") == "beam" and is_bot:
                lbl_y = _place_clear(gx, gy - 54.0, pk_txt, 9.5, "middle", placed_boxes, step_y=-15.0, min_y=52.0)
                tick_y = lbl_y + 10.0
            else:
                lbl_y = _place_clear(gx, gy + 66.0, pk_txt, 9.5, "middle", placed_boxes, step_y=15.0, max_y=float(height - 64))
                tick_y = lbl_y - 11.0
            parts.append(f'<line x1="{gx:.1f}" y1="{gy:.1f}" x2="{gx:.1f}" y2="{tick_y:.1f}" stroke="#d97706" stroke-width="1" stroke-dasharray="2 2"/>')
            parts.append(f'<polygon points="{gx:.1f},{gy-7:.1f} {gx+7:.1f},{gy:.1f} {gx:.1f},{gy+7:.1f} {gx-7:.1f},{gy:.1f}" fill="#f59e0b" stroke="#78350f" stroke-width="1.5"/>')
            parts.append(f'<text x="{gx:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#92400e" paint-order="stroke" stroke="#ffffff" stroke-width="3.5" stroke-linejoin="round">{_esc(pk_txt)}</text>')

    # 6. Dimension lines (W and H) + Axis Triad + Legend
    y_dim = off_y + draw_h + 56.0
    x_l_edge, _ = px(min_x, min_y)
    x_r_edge, _ = px(max_x, min_y)
    if span_x > 0.05:
        parts.append(f'<line x1="{x_l_edge:.1f}" y1="{y_dim:.1f}" x2="{x_r_edge:.1f}" y2="{y_dim:.1f}" stroke="#475569" stroke-width="1" marker-start="url(#arrow-dim)" marker-end="url(#arrow-dim)"/>')
        parts.append(f'<text x="{0.5*(x_l_edge+x_r_edge):.1f}" y="{y_dim+13:.1f}" text-anchor="middle" font-size="10" fill="#334155">W = {span_x:.2f} m</text>')
    if max_y - min_y > 0.05:
        x_dim = off_x - 68.0
        _, y_bot = px(min_x, min_y)
        _, y_top = px(min_x, max_y)
        parts.append(f'<line x1="{x_dim:.1f}" y1="{y_bot:.1f}" x2="{x_dim:.1f}" y2="{y_top:.1f}" stroke="#475569" stroke-width="1" marker-start="url(#arrow-dim)" marker-end="url(#arrow-dim)"/>')
        parts.append(f'<text x="{x_dim-6:.1f}" y="{0.5*(y_bot+y_top):.1f}" text-anchor="end" font-size="10" fill="#334155">H = {span_y:.2f} m</text>')

    # Global Axis Triad (bottom left)
    tx, ty = 22, height - 22
    parts.append(f'<line x1="{tx}" y1="{ty}" x2="{tx+24}" y2="{ty}" stroke="#0f3d6e" stroke-width="1.6" marker-end="url(#arrow-dim)"/>')
    parts.append(f'<line x1="{tx}" y1="{ty}" x2="{tx}" y2="{ty-24}" stroke="#0f3d6e" stroke-width="1.6" marker-end="url(#arrow-dim)"/>')
    parts.append(f'<circle cx="{tx}" cy="{ty}" r="3" fill="#ffffff" stroke="#0f3d6e" stroke-width="1.4"/><circle cx="{tx}" cy="{ty}" r="1" fill="#0f3d6e"/>')
    parts.append(f'<text x="{tx+28}" y="{ty+4}" font-size="9" font-weight="700" fill="#0f3d6e">+X</text>')
    parts.append(f'<text x="{tx-5}" y="{ty-29}" font-size="9" font-weight="700" fill="#0f3d6e">+Y</text>')
    parts.append(f'<text x="{tx+7}" y="{ty-12}" font-size="8.5" fill="#0f3d6e">+Z (out)</text>')

    # Legend (bottom right)
    lx0 = width - 465
    ly0 = height - 22
    parts.append(f'<rect x="{lx0-10}" y="{ly0-14}" width="465" height="22" rx="4" fill="#f8fafc" stroke="#cbd5e1"/>')
    parts.append(f'<polygon points="{lx0},{ly0+2} {lx0+7},{ly0+2} {lx0},{ly0-5}" fill="#0f172a"/><text x="{lx0+11}" y="{ly0}" font-size="9.5" fill="#1e293b">Welded (Rigid)</text>')
    parts.append(f'<rect x="{lx0+96}" y="{ly0-8}" width="4" height="11" fill="#334155"/><circle cx="{lx0+104}" cy="{ly0-3}" r="2.2" fill="#fff" stroke="#0f172a" stroke-width="1.2"/><text x="{lx0+110}" y="{ly0}" font-size="9.5" fill="#1e293b">Bolted End-Plate</text>')
    parts.append(f'<circle cx="{lx0+205}" cy="{ly0-3}" r="3.5" fill="#fff" stroke="#b91c1c" stroke-width="1.5"/><circle cx="{lx0+213}" cy="{ly0-3}" r="1.8" fill="#0f172a"/><text x="{lx0+219}" y="{ly0}" font-size="9.5" fill="#1e293b">Pinned Bolted Cleat</text>')
    parts.append(f'<polygon points="{lx0+330},{ly0-8} {lx0+335},{ly0-3} {lx0+330},{ly0+2} {lx0+325},{ly0-3}" fill="#f59e0b" stroke="#78350f"/><text x="{lx0+339}" y="{ly0}" font-size="9.5" fill="#1e293b">Peak Deflection δ</text>')

    parts.append("</svg>")
    return "".join(parts)


def render_bmd_sfd_svg(diagrams: dict | None, width: int = 480, height: int = 340) -> str:
    """Render governing member Bending Moment (Mz) & Shear Force (Vy) SVG."""
    if not diagrams:
        return ""
    gov_m = max(diagrams.keys(), key=lambda k: max(abs(v) for v in diagrams[k]["Mz_knm"]))
    d = diagrams[gov_m]
    xs = d["x_m"]
    mz = d["Mz_knm"]
    vy = d["Vy_kn"]
    if len(xs) < 2:
        return ""

    pad_l, pad_r, pad_t, pad_b = 52.0, 20.0, 48.0, 42.0
    max_x = max(max(xs), 1e-6)
    max_val = max(max(abs(v) for v in mz), max(abs(v) for v in vy), 1e-3)
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    y_zero = pad_t + plot_h / 2.0

    def pt(x: float, val: float) -> tuple[float, float]:
        return pad_l + (x / max_x) * plot_w, y_zero - (val / max_val) * (plot_h * 0.44)

    mz_pts = [pt(x, v) for x, v in zip(xs, mz)]
    vy_pts = [pt(x, v) for x, v in zip(xs, vy)]
    mz_poly = f"{pad_l:.1f},{y_zero:.1f} " + " ".join(f"{x:.1f},{y:.1f}" for x, y in mz_pts) + f" {pad_l+plot_w:.1f},{y_zero:.1f}"
    mz_line = " ".join(f"{x:.1f},{y:.1f}" for x, y in mz_pts)
    vy_line = " ".join(f"{x:.1f},{y:.1f}" for x, y in vy_pts)

    return "".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="Governing Member BMD and SFD" style="width:100%;height:auto;background:#ffffff;border:1px solid #d1dce4;border-radius:6px;font-family:system-ui,-apple-system,sans-serif">',
        f'<text x="14" y="20" font-size="13" font-weight="700" fill="#0f3d6e">Governing Member ({_esc(gov_m)}) BMD / SFD</text>',
        f'<text x="14" y="34" font-size="10" fill="#475569">Combo: {_esc(d.get("combo", ""))} | Max |Mz|={max(abs(v) for v in mz):.2f} kNm, |Vy|={max(abs(v) for v in vy):.2f} kN</text>',
        f'<rect x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{plot_h}" fill="#f8fafc" stroke="#cbd5e1"/>',
        f'<line x1="{pad_l}" y1="{y_zero:.1f}" x2="{pad_l+plot_w}" y2="{y_zero:.1f}" stroke="#475569" stroke-width="1"/>',
        f'<polygon points="{mz_poly}" fill="#fecaca" fill-opacity="0.45"/>',
        f'<polyline points="{mz_line}" fill="none" stroke="#b91c1c" stroke-width="2.2"/>',
        f'<polyline points="{vy_line}" fill="none" stroke="#1d4ed8" stroke-width="1.8" stroke-dasharray="5 3"/>',
        f'<text x="{pad_l-6}" y="{pad_t+10}" text-anchor="end" font-size="9.5" fill="#475569">+{max_val:.1f}</text>',
        f'<text x="{pad_l-6}" y="{y_zero+3}" text-anchor="end" font-size="9.5" fill="#475569">0</text>',
        f'<text x="{pad_l-6}" y="{pad_t+plot_h-2}" text-anchor="end" font-size="9.5" fill="#475569">-{max_val:.1f}</text>',
        f'<text x="{pad_l+plot_w/2:.1f}" y="{height-12}" text-anchor="middle" font-size="10" fill="#334155">Distance x (0 to {max_x:.2f} m)</text>',
        f'<line x1="{pad_l+8}" y1="{height-16}" x2="{pad_l+26}" y2="{height-16}" stroke="#b91c1c" stroke-width="2.2"/><text x="{pad_l+30}" y="{height-13}" font-size="9.5" fill="#1e293b">Mz (kNm)</text>',
        f'<line x1="{pad_l+95}" y1="{height-16}" x2="{pad_l+113}" y2="{height-16}" stroke="#1d4ed8" stroke-width="1.8" stroke-dasharray="5 3"/><text x="{pad_l+117}" y="{height-13}" font-size="9.5" fill="#1e293b">Vy (kN)</text>',
        "</svg>",
    ])


def render_engineering_schematic_svg(
    svg_scene: dict | None,
    diagrams: dict | None = None,
    support_title: str = "Pipe Support Schematic & BMD/SFD",
) -> str:
    """Render combined responsive side-by-side HTML container of Structure SVG + BMD/SFD SVG."""
    if not svg_scene or not svg_scene.get("members"):
        return ""
    left = render_structure_svg(svg_scene, support_title=support_title)
    right = render_bmd_sfd_svg(diagrams)
    if not right:
        return left
    return f'<div style="display:grid;grid-template-columns:minmax(0,1.45fr) minmax(0,1fr);gap:10px;align-items:start">{left}{right}</div>'
