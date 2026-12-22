from __future__ import annotations

import base64
from datetime import datetime
import html
import io


def render_engineering_schematic_png(
    geom_members: list[dict] | None,
    diagrams: dict | None,
    support_title: str = "Pipe Support Schematic & BMD/SFD",
) -> bytes | None:
    """Render a clean 2-panel Matplotlib schematic (2D Elevation + Governing Member BMD/SFD) as PNG bytes."""
    if not geom_members:
        return None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.3), dpi=160)
    try:
        ax1, ax2 = axes

        for gm in geom_members:
            color = "#0d9488" if gm.get("role") == "brace" else "#0f3d6e"
            ax1.plot([gm["xi"], gm["xj"]], [gm["yi"], gm["yj"]], color=color, linewidth=2.8)
            mx = 0.5 * (gm["xi"] + gm["xj"])
            my = 0.5 * (gm["yi"] + gm["yj"])
            ax1.text(mx, my + 0.08, gm["name"], fontsize=7.0, color="#1e293b", ha="center")
        ax1.set_title(f"Elevation: {support_title}", fontsize=9, fontweight="bold", color="#0f3d6e")
        ax1.set_xlabel("X Transverse (m)", fontsize=8)
        ax1.set_ylabel("Y Elevation (m)", fontsize=8)
        ax1.set_aspect("equal", adjustable="datalim")
        ax1.grid(True, linestyle="--", alpha=0.4)
        ax1.tick_params(labelsize=7.5)

        if diagrams:
            gov_m = max(diagrams.keys(), key=lambda k: max(abs(v) for v in diagrams[k]["Mz_knm"]))
            d = diagrams[gov_m]
            xs = d["x_m"]
            ax2.plot(xs, d["Mz_knm"], color="#b91c1c", linewidth=2.0, label="Major Moment (kN·m)")
            ax2.fill_between(xs, 0, d["Mz_knm"], color="#fecaca", alpha=0.35)
            ax2.plot(xs, d["Vy_kn"], color="#1d4ed8", linewidth=1.6, linestyle="--", label="Major Shear (kN)")
            ax2.axhline(0, color="#334155", linewidth=0.8)
            ax2.set_title(f"Governing Member ({gov_m}) BMD / SFD", fontsize=9, fontweight="bold", color="#0f3d6e")
            ax2.set_xlabel("Distance along member x (m)", fontsize=8)
            ax2.set_ylabel("Force (kN) / Moment (kN·m)", fontsize=8)
            ax2.legend(fontsize=7.5, loc="best")
            ax2.grid(True, linestyle="--", alpha=0.4)
            ax2.tick_params(labelsize=7.5)
        else:
            ax2.text(0.5, 0.5, "BMD/SFD Data Not Supplied", ha="center", va="center", fontsize=8)
            ax2.axis("off")

        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=160)
        return buf.getvalue()
    finally:
        plt.close(fig)


def _clean_dict(d: dict | None) -> dict | None:
    if not d:
        return None
    return {k: (_clean_dict(v) if isinstance(v,dict) else v) for k, v in d.items() if k not in {"fields","calc_steps", "weld_detail", "pedestal_detail", "warping_flag", "End checks", "ULS longitudinal states", "Bolt shear vectors (screen)"}}


def generate_html_report(
    project_meta: dict,
    steel_rows: list[dict],
    rxn_rows: list[dict],
    joint_weld_res: dict | None,
    baseplate_res: dict | None,
    footing_res: dict | None,
    geom_members: list[dict] | None = None,
    diagrams: dict | None = None,
    svg_scene: dict | None = None,
) -> str:
    """Generate a clause-by-clause printable HTML calculation sheet with embedded vector SVG schematic."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    def dict_to_table(d: dict | None) -> str:
        cd = _clean_dict(d)
        if not cd:
            return "<p>N/A</p>"
        rows = "".join(
            f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>"
            for k, v in cd.items()
        )
        return f"<table>{rows}</table>"

    def list_to_table(items: list[dict]) -> str:
        if not items:
            return "<p>None</p>"
        cleaned = [_clean_dict(i) for i in items]
        headers = list(cleaned[0].keys())
        th = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
        body = ""
        for item in cleaned:
            tds = "".join(f"<td>{html.escape(str(item.get(h, '')))}</td>" for h in headers)
            body += f"<tr>{tds}</tr>"
        return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"

    def steps_html(steps: list[str] | None) -> str:
        if not steps:
            return ""
        li = "".join(f"<li>{html.escape(s)}</li>" for s in steps)
        return f"<ul class='steps'>{li}</ul>"

    steel_traces = ""
    for sr in steel_rows:
        if sr.get("calc_steps"):
            steel_traces += f"<h3>Member: {html.escape(str(sr.get('Member', '')))} ({html.escape(str(sr.get('Section', '')))})</h3>"
            steel_traces += steps_html(sr["calc_steps"])

    from core.svg_schematic import render_engineering_schematic_svg
    scene = svg_scene
    if not scene and geom_members:
        scene = {"support_type": "Frame", "members": geom_members, "joints": [], "supports": [], "pipe_loads": []}
    svg_markup = render_engineering_schematic_svg(
        scene, diagrams, str(project_meta.get("Support Tag", "Support"))
    )
    img_block = f"<div class='fig'>{svg_markup}</div>" if svg_markup else ""
    code_hdr = str(project_meta.get("Code Basis", "BS 4-1, BS EN 10210, BS 5950-1:2000, BS 8110-1:1997"))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>BS Pipe Support Calculation Sheet</title>
<style>
  body {{ font-family: Arial, sans-serif; color: #1b2430; margin: 28px; font-size: 12.5px; }}
  h1 {{ font-size: 20px; margin-bottom: 4px; color: #0f3d6e; }}
  h2 {{ font-size: 14.5px; margin-top: 20px; border-bottom: 1.5px solid #0f3d6e; padding-bottom: 3px; color: #0f3d6e; }}
  h3 {{ font-size: 12.5px; margin-top: 10px; margin-bottom: 4px; color: #334155; }}
  .meta {{ color: #475569; margin-bottom: 14px; }}
  table {{ width: 100%; table-layout: fixed; border-collapse: collapse; margin-top: 6px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px 7px; text-align: left; overflow-wrap: anywhere; word-break: break-word; }}
  th {{ background: #f1f5f9; font-weight: 600; }}
  .steps {{ background: #f8fafc; border-left: 3px solid #0f3d6e; padding: 8px 12px 8px 24px; margin: 6px 0; font-family: Consolas, monospace; font-size: 11.5px; }}
  .fig {{ margin: 12px 0; text-align: center; }}
  .fig img {{ max-width: 100%; border: 1px solid #e2e8f0; }}
  .footer {{ margin-top: 24px; font-size: 11px; color: #64748b; }}
</style>
</head>
<body>
  <h1>Oil &amp; Gas Pipe Support &amp; Foundation Calculation Sheet</h1>
  <div class="meta">Generated: {now} | Standards: {html.escape(code_hdr)}</div>

  <h2>1. Project &amp; Design Basis</h2>
  {dict_to_table(project_meta)}
  {img_block}

  <h2>2. BS 5950-1:2000 Steel Member &amp; Torsion Checks</h2>
  {list_to_table(steel_rows)}
  {steel_traces}

  <h2>3. BS 5950-1:2000 Section 6.8 Joint Fillet Weld Check</h2>
  {dict_to_table(joint_weld_res)}
  {steps_html(joint_weld_res.get("calc_steps") if joint_weld_res else None)}

  <h2>4. Enveloped ULS Support Reactions</h2>
  {list_to_table(rxn_rows)}

  <h2>5. BS 5950-1:2000 Baseplate, Anchor Bolts &amp; Base Weld</h2>
  {dict_to_table(baseplate_res)}
  {steps_html(baseplate_res.get("calc_steps") if baseplate_res else None)}

  <h2>6. BS 8110-1:1997 Foundation &amp; Pedestal Design</h2>
  {dict_to_table(footing_res)}
  {steps_html(footing_res.get("calc_steps") if footing_res else None)}

  <div class="footer">
    Verification Note: Independently benchmark governing Oil &amp; Gas load cases against STAAD.Pro or hand calculations before AFC issue.
  </div>
</body>
</html>
"""


def generate_pdf_report(
    project_meta: dict,
    steel_rows: list[dict],
    rxn_rows: list[dict],
    joint_weld_res: dict | None,
    baseplate_res: dict | None,
    footing_res: dict | None,
    geom_members: list[dict] | None = None,
    diagrams: dict | None = None,
) -> bytes | None:
    """Generate an A4 clause-by-clause PDF calculation sheet with wrapped columns (no horizontal overflow)."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        return None

    buf = io.BytesIO()
    page_w, _ = A4
    margin = 28.0
    usable_w = page_w - 2.0 * margin - 12.0

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=margin)
    styles = getSampleStyleSheet()
    step_style = ParagraphStyle("CalcStep", parent=styles["Normal"], fontName="Courier", fontSize=6.8, leading=9.0, leftIndent=8)
    hdr_style = ParagraphStyle("TblHdr", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=6.5, leading=8.0, textColor=colors.white)
    cell_style = ParagraphStyle("TblCell", parent=styles["Normal"], fontName="Helvetica", fontSize=6.5, leading=8.0, textColor=colors.HexColor("#1b2430"))

    story = [
        Paragraph("BS Oil & Gas Pipe Support & Foundation Calculation Sheet", styles["Title"]),
        Paragraph(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | BS 4-1 / BS EN 10210 / BS 5950-1:2000 / BS 8110-1:1997",
            styles["Normal"],
        ),
        Spacer(1, 8),
    ]

    tbl_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f3d6e")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ])

    def build_wrapped_table(cols: list[str], data_rows: list[list[str]], col_weights: list[float] | None = None) -> Table:
        if col_weights is None:
            col_weights = [1.0] * len(cols)
        tot = sum(col_weights)
        widths = [usable_w * (w / tot) for w in col_weights]
        wrapped = [[Paragraph(html.escape(str(c)), hdr_style) for c in cols]]
        for r in data_rows:
            wrapped.append([Paragraph(html.escape(str(val)), cell_style) for val in r])
        t = Table(wrapped, colWidths=widths, repeatRows=1, splitInRow=1)
        t.setStyle(tbl_style)
        return t

    def add_steps(steps: list[str] | None) -> None:
        if not steps:
            return
        for s in steps:
            story.append(Paragraph(f"• {html.escape(s)}", step_style))
        story.append(Spacer(1, 6))

    def add_kv_section(title: str, data: dict | None) -> None:
        story.append(Paragraph(title, styles["Heading2"]))
        cd = _clean_dict(data)
        if not cd:
            story.append(Paragraph("N/A", styles["Normal"]))
            story.append(Spacer(1, 6))
            return
        rows = [[str(k), str(v)] for k, v in cd.items()]
        story.append(build_wrapped_table(["Parameter", "Value"], rows, [0.35, 0.65]))
        story.append(Spacer(1, 5))
        if data and data.get("calc_steps"):
            add_steps(data["calc_steps"])

    def add_list_section(title: str, items: list[dict], include_steps: bool = False) -> None:
        story.append(Paragraph(title, styles["Heading2"]))
        if not items:
            story.append(Paragraph("None", styles["Normal"]))
            return
        cleaned = [_clean_dict(i) for i in items]
        all_cols = list(cleaned[0].keys())

        if len(all_cols) > 8:
            id_col = all_cols[0]
            mid = (len(all_cols) + 1) // 2
            part1_cols = all_cols[:mid]
            part2_cols = [id_col] + all_cols[mid:]
            for sub_cols in (part1_cols, part2_cols):
                rows = [[str(r.get(c, "")) for c in sub_cols] for r in cleaned]
                weights = [1.4 if c in {"Member", "Section", "Class", "Gov. Combo"} else 0.9 for c in sub_cols]
                story.append(build_wrapped_table(sub_cols, rows, weights))
                story.append(Spacer(1, 4))
        else:
            rows = [[str(r.get(c, "")) for c in all_cols] for r in cleaned]
            weights = [1.4 if c in {"Node", "Member", "Section"} else 1.0 for c in all_cols]
            story.append(build_wrapped_table(all_cols, rows, weights))
            story.append(Spacer(1, 5))

        if include_steps:
            for item in items:
                if item.get("calc_steps"):
                    story.append(Paragraph(f"<b>{html.escape(str(item.get('Member', '')))} ({html.escape(str(item.get('Section', '')))})</b>", styles["Normal"]))
                    add_steps(item["calc_steps"])

    add_kv_section("1. Project & Design Basis", project_meta)

    png_bytes = render_engineering_schematic_png(
        geom_members, diagrams, str(project_meta.get("Support Tag", "Support"))
    )
    if png_bytes:
        story.append(Image(io.BytesIO(png_bytes), width=usable_w, height=usable_w * 0.36))
        story.append(Spacer(1, 8))

    add_list_section("2. BS 5950-1:2000 Steel Member & Torsion Checks", steel_rows, include_steps=True)
    add_kv_section("3. BS 5950-1:2000 Section 6.8 Joint Fillet Weld Check", joint_weld_res)
    add_list_section("4. Enveloped ULS Support Reactions", rxn_rows)
    add_kv_section("5. BS 5950-1:2000 Baseplate, Anchor Bolts & Base Weld", baseplate_res)
    add_kv_section("6. BS 8110-1:1997 Foundation & Pedestal Design", footing_res)

    doc.build(story)
    return buf.getvalue()
