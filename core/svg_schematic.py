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


def render_structure_svg(
    scene: dict,
    support_title: str = "Pipe Support Structure & Connections",
    width: int = 860,
    height: int = 440,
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

    pad_l, pad_r, pad_t, pad_b = 95.0, 95.0, 68.0, 102.0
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

    # 1. Support substrates, baseplates, anchor bolts, and shear lugs
    supports = scene.get("supports") or []
    for sp in supports:
        sx, sy = px(sp["x"], sp["y"])
        ori = sp.get("orientation", "floor_post")
        plate_w = max(min(sp.get("plate_B_mm", 350.0) / 1000.0 * scale, 64.0), 32.0)
        plate_t = 6.0
        n_bolts = int(sp.get("n_bolts", 4))
        bolt_lbl = f"{n_bolts}x {sp.get('bolt_dia', 'M20')}"
        if ori == "floor_post":
            parts.append(f'<rect x="{sx - plate_w*0.85:.1f}" y="{sy + plate_t:.1f}" width="{plate_w*1.7:.1f}" height="24" fill="url(#conc-hatch)" stroke="#475569" stroke-width="1"/>')
            parts.append(f'<rect x="{sx - plate_w/2:.1f}" y="{sy:.1f}" width="{plate_w:.1f}" height="{plate_t:.1f}" fill="#334155"/>')
            for bx in (-plate_w * 0.36, plate_w * 0.36):
                parts.append(f'<line x1="{sx+bx:.1f}" y1="{sy-4:.1f}" x2="{sx+bx:.1f}" y2="{sy+22:.1f}" stroke="#0f172a" stroke-width="2"/>')
                parts.append(f'<rect x="{sx+bx-3:.1f}" y="{sy-5:.1f}" width="6" height="4" fill="#0f172a"/>')
            if sp.get("use_shear_lug"):
                parts.append(f'<rect x="{sx-4:.1f}" y="{sy+plate_t:.1f}" width="8" height="12" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx-9:.1f},{sy:.1f} {sx-9:.1f},{sy-8:.1f} {sx-17:.1f},{sy:.1f}" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx+9:.1f},{sy:.1f} {sx+9:.1f},{sy-8:.1f} {sx+17:.1f},{sy:.1f}" fill="#0f172a"/>')
            parts.append(f'<text x="{sx:.1f}" y="{sy+41:.1f}" text-anchor="middle" font-size="9.5" fill="#334155">{_esc(bolt_lbl)} + CFW</text>')
        elif ori == "overhead_hanger":
            parts.append(f'<rect x="{sx - plate_w*0.85:.1f}" y="{sy - 28:.1f}" width="{plate_w*1.7:.1f}" height="22" fill="url(#conc-hatch)" stroke="#475569" stroke-width="1"/>')
            parts.append(f'<rect x="{sx - plate_w/2:.1f}" y="{sy - plate_t:.1f}" width="{plate_w:.1f}" height="{plate_t:.1f}" fill="#334155"/>')
            for bx in (-plate_w * 0.36, plate_w * 0.36):
                parts.append(f'<line x1="{sx+bx:.1f}" y1="{sy-22:.1f}" x2="{sx+bx:.1f}" y2="{sy+4:.1f}" stroke="#0f172a" stroke-width="2"/>')
                parts.append(f'<rect x="{sx+bx-3:.1f}" y="{sy+1:.1f}" width="6" height="4" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx-9:.1f},{sy:.1f} {sx-9:.1f},{sy+8:.1f} {sx-17:.1f},{sy:.1f}" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx+9:.1f},{sy:.1f} {sx+9:.1f},{sy+8:.1f} {sx+17:.1f},{sy:.1f}" fill="#0f172a"/>')
            parts.append(f'<text x="{sx:.1f}" y="{sy-33:.1f}" text-anchor="middle" font-size="9.5" fill="#334155">Overhead {_esc(bolt_lbl)}</text>')
        elif ori == "wall_bracket":
            parts.append(f'<rect x="{sx - 28:.1f}" y="{sy - plate_w*0.8:.1f}" width="22" height="{plate_w*1.6:.1f}" fill="url(#conc-hatch)" stroke="#475569" stroke-width="1"/>')
            parts.append(f'<rect x="{sx - plate_t:.1f}" y="{sy - plate_w/2:.1f}" width="{plate_t:.1f}" height="{plate_w:.1f}" fill="#334155"/>')
            for by in (-plate_w * 0.36, plate_w * 0.36):
                parts.append(f'<line x1="{sx-22:.1f}" y1="{sy+by:.1f}" x2="{sx+4:.1f}" y2="{sy+by:.1f}" stroke="#0f172a" stroke-width="2"/>')
                parts.append(f'<rect x="{sx+1:.1f}" y="{sy+by-3:.1f}" width="4" height="6" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx:.1f},{sy-9:.1f} {sx+8:.1f},{sy-9:.1f} {sx:.1f},{sy-17:.1f}" fill="#0f172a"/>')
            parts.append(f'<polygon points="{sx:.1f},{sy+9:.1f} {sx+8:.1f},{sy+9:.1f} {sx:.1f},{sy+17:.1f}" fill="#0f172a"/>')
            parts.append(f'<text x="{sx-32:.1f}" y="{sy+3:.1f}" text-anchor="end" font-size="9.5" fill="#334155">{_esc(bolt_lbl)}</text>')

    # Combined strip footing tie beam indicator for Goalpost
    if scene.get("support_type") == "Goalpost" and scene.get("footing_mode") == "Combined Strip" and len(supports) == 2:
        s0x, s0y = px(supports[0]["x"], supports[0]["y"])
        s1x, _ = px(supports[1]["x"], supports[1]["y"])
        parts.append(f'<rect x="{min(s0x,s1x)-24:.1f}" y="{s0y+24:.1f}" width="{abs(s1x-s0x)+48:.1f}" height="12" fill="url(#conc-hatch)" stroke="#475569" stroke-width="1"/>')

    # 2. Steel members with scaled section depth/width silhouettes & UR color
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
        if abs(dx) >= abs(dy):
            parts.append(f'<text x="{mx:.1f}" y="{my - half_w - 6:.1f}" text-anchor="middle" font-size="10" font-weight="600" fill="#1e293b">{_esc(m["name"])} ({_esc(m["section"])}{_esc(ur_str)})</text>')
        else:
            side = -1 if x1 <= (off_x + draw_w / 2) else 1
            anchor = "end" if side < 0 else "start"
            parts.append(f'<text x="{mx + side*(half_w+7):.1f}" y="{my + 3:.1f}" text-anchor="{anchor}" font-size="10" font-weight="600" fill="#1e293b">{_esc(m["name"])} ({_esc(m["section"])}{_esc(ur_str)})</text>')
        parts.append("</g>")

    # 3. Connection / Joint detailing glyphs (welded, bolted end-plate, bolted pinned cleat, pinned gusset)
    for j in scene.get("joints") or []:
        jx, jy = px(j["x"], j["y"])
        kind = j.get("connection_kind", "welded_moment")
        spec = j.get("spec", "")
        parts.append(f'<g class="svg-joint" data-node="{_esc(j.get("node", ""))}" data-kind="{_esc(kind)}" data-spec="{_esc(spec)}">')
        if kind == "welded_moment":
            parts.append(f'<use href="#sym-weld-corner" x="{jx:.1f}" y="{jy:.1f}"/>')
            parts.append(f'<line x1="{jx+6:.1f}" y1="{jy-6:.1f}" x2="{jx+22:.1f}" y2="{jy-20:.1f}" stroke="#0f172a" stroke-width="1"/>')
            parts.append(f'<line x1="{jx+22:.1f}" y1="{jy-20:.1f}" x2="{jx+74:.1f}" y2="{jy-20:.1f}" stroke="#0f172a" stroke-width="1"/>')
            parts.append(f'<polygon points="{jx+30:.1f},{jy-20:.1f} {jx+30:.1f},{jy-27:.1f} {jx+37:.1f},{jy-20:.1f}" fill="none" stroke="#0f172a" stroke-width="1.2"/>')
            parts.append(f'<circle cx="{jx+22:.1f}" cy="{jy-20:.1f}" r="2.6" fill="none" stroke="#0f172a" stroke-width="1"/>')
            parts.append(f'<text x="{jx+41:.1f}" y="{jy-22:.1f}" font-size="9" font-weight="600" fill="#0f172a">{_esc(spec or "CFW")}</text>')
        elif kind == "bolted_endplate":
            parts.append(f'<use href="#sym-bolted-moment" x="{jx:.1f}" y="{jy:.1f}"/>')
            parts.append(f'<text x="{jx+8:.1f}" y="{jy-14:.1f}" font-size="9" font-weight="600" fill="#0f172a">{_esc(spec or "Bolted M-EP")}</text>')
        else:
            parts.append(f'<use href="#sym-bolted-pin" x="{jx:.1f}" y="{jy:.1f}"/>')
            parts.append(f'<text x="{jx+10:.1f}" y="{jy+14:.1f}" font-size="9" font-weight="600" fill="#b91c1c">{_esc(spec or "Pinned Bolted")}</text>')
        parts.append("</g>")

    # 4. Pipe loads & eccentricity arrows
    for pl in scene.get("pipe_loads") or []:
        lx, ly = px(pl["x"], pl["y"])
        ey = float(pl.get("eccentricity_y_m", 0.0))
        ez = float(pl.get("eccentricity_z_m", 0.0))
        parts.append(f'<line x1="{lx:.1f}" y1="{ly-34:.1f}" x2="{lx:.1f}" y2="{ly-6:.1f}" stroke="#b91c1c" stroke-width="2" marker-end="url(#arrow-load)"/>')
        parts.append(f'<circle cx="{lx:.1f}" cy="{ly-36:.1f}" r="4" fill="#fee2e2" stroke="#b91c1c" stroke-width="1.5"/>')
        ecc_txt = f" e=({ey:g},{ez:g})m" if (ey or ez) else ""
        parts.append(f'<text x="{lx:.1f}" y="{ly-43:.1f}" text-anchor="middle" font-size="9.5" font-weight="600" fill="#b91c1c">{_esc(pl["label"])}: {pl["fy_vertical_kn"]:g}kN{_esc(ecc_txt)}</text>')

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
            parts.append(f'<polygon points="{gx:.1f},{gy-7:.1f} {gx+7:.1f},{gy:.1f} {gx:.1f},{gy+7:.1f} {gx-7:.1f},{gy:.1f}" fill="#f59e0b" stroke="#78350f" stroke-width="1.5"/>')
            parts.append(f'<text x="{gx:.1f}" y="{gy+19:.1f}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#92400e">Peak δ={peak["max_mm"]:.2f}mm ({_esc(peak["combo"])})</text>')

    # 6. Dimension lines (W and H) + Axis Triad + Legend
    y_dim = off_y + draw_h + 52.0
    x_l_edge, _ = px(min_x, min_y)
    x_r_edge, _ = px(max_x, min_y)
    if span_x > 0.05:
        parts.append(f'<line x1="{x_l_edge:.1f}" y1="{y_dim:.1f}" x2="{x_r_edge:.1f}" y2="{y_dim:.1f}" stroke="#475569" stroke-width="1" marker-start="url(#arrow-dim)" marker-end="url(#arrow-dim)"/>')
        parts.append(f'<text x="{0.5*(x_l_edge+x_r_edge):.1f}" y="{y_dim+13:.1f}" text-anchor="middle" font-size="10" fill="#334155">W = {span_x:.2f} m</text>')
    if max_y - min_y > 0.05:
        x_dim = off_x - 52.0
        _, y_bot = px(min_x, min_y)
        _, y_top = px(min_x, max_y)
        parts.append(f'<line x1="{x_dim:.1f}" y1="{y_bot:.1f}" x2="{x_dim:.1f}" y2="{y_top:.1f}" stroke="#475569" stroke-width="1" marker-start="url(#arrow-dim)" marker-end="url(#arrow-dim)"/>')
        parts.append(f'<text x="{x_dim-6:.1f}" y="{0.5*(y_bot+y_top):.1f}" text-anchor="end" font-size="10" fill="#334155">H = {span_y:.2f} m</text>')

    # Global Axis Triad (bottom left)
    tx, ty = 22, height - 22
    parts.append(f'<line x1="{tx}" y1="{ty}" x2="{tx+24}" y2="{ty}" stroke="#0f3d6e" stroke-width="1.6" marker-end="url(#arrow-dim)"/>')
    parts.append(f'<line x1="{tx}" y1="{ty}" x2="{tx}" y2="{ty-24}" stroke="#0f3d6e" stroke-width="1.6" marker-end="url(#arrow-dim)"/>')
    parts.append(f'<circle cx="{tx}" cy="{ty}" r="3" fill="#ffffff" stroke="#0f3d6e" stroke-width="1.4"/><circle cx="{tx}" cy="{ty}" r="1" fill="#0f3d6e"/>')
    parts.append(f'<text x="{tx+28}" y="{ty+3}" font-size="9" font-weight="700" fill="#0f3d6e">+X</text>')
    parts.append(f'<text x="{tx-4}" y="{ty-28}" font-size="9" font-weight="700" fill="#0f3d6e">+Y</text>')
    parts.append(f'<text x="{tx+7}" y="{ty-7}" font-size="8.5" fill="#0f3d6e">+Z (out)</text>')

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
