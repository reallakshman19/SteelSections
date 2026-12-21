// Interactive SVG structural steel & connection viewer (Elevation, Welded/Bolted/Pinned joints, Supports & BMD/SFD).
const SVG_NS = "http://www.w3.org/2000/svg";

function el(tag, attrs = {}, textContent = null) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== undefined && v !== null) node.setAttribute(k, String(v));
  }
  if (textContent !== null) node.textContent = String(textContent);
  return node;
}

function urColor(ur, role) {
  if (typeof ur === "number" && Number.isFinite(ur)) {
    if (ur > 1.0) return "#dc2626";
    if (ur >= 0.7) return "#d97706";
    return "#1d4ed8";
  }
  return role === "brace" ? "#0d9488" : "#0f3d6e";
}

function buildDefs() {
  const defs = el("defs");
  const pat = el("pattern", { id: "ui-conc-hatch", width: 8, height: 8, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
  pat.append(el("rect", { width: 8, height: 8, fill: "#e2e8f0" }), el("line", { x1: 0, y1: 0, x2: 0, y2: 8, stroke: "#64748b", "stroke-width": 1.2 }));
  defs.append(pat);

  const mkLoad = el("marker", { id: "ui-arrow-load", viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto-start-reverse" });
  mkLoad.append(el("path", { d: "M 0 1 L 10 5 L 0 9 z", fill: "#b91c1c" }));
  const mkDim = el("marker", { id: "ui-arrow-dim", viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 5, markerHeight: 5, orient: "auto-start-reverse" });
  mkDim.append(el("path", { d: "M 0 2 L 10 5 L 0 8 z", fill: "#475569" }));
  defs.append(mkLoad, mkDim);

  const weld = el("g", { id: "ui-sym-weld-corner" });
  weld.append(el("polygon", { points: "0,0 8,0 0,8", fill: "#0f172a" }), el("polygon", { points: "0,0 -8,0 0,-8", fill: "#0f172a" }));

  const boltM = el("g", { id: "ui-sym-bolted-moment" });
  boltM.append(
    el("rect", { x: -3, y: -17, width: 6, height: 34, fill: "#334155", rx: 1 }),
    el("circle", { cx: 0, cy: -11, r: 2.8, fill: "#f8fafc", stroke: "#0f172a", "stroke-width": 1.4 }),
    el("circle", { cx: 0, cy: 11, r: 2.8, fill: "#f8fafc", stroke: "#0f172a", "stroke-width": 1.4 })
  );

  const boltPin = el("g", { id: "ui-sym-bolted-pin" });
  boltPin.append(
    el("rect", { x: -2, y: -11, width: 10, height: 22, fill: "#cbd5e1", stroke: "#334155", "stroke-width": 1 }),
    el("circle", { cx: 3, cy: -5, r: 2, fill: "#0f172a" }),
    el("circle", { cx: 3, cy: 5, r: 2, fill: "#0f172a" }),
    el("circle", { cx: 0, cy: 0, r: 4.5, fill: "#ffffff", stroke: "#b91c1c", "stroke-width": 1.8 })
  );

  defs.append(weld, boltM, boltPin);
  return defs;
}

export function renderStructureSvgView(scene, diagrams = null) {
  if (!scene?.members?.length) return null;

  const wrap = document.createElement("section");
  wrap.className = "svg-viewer-wrap";

  const toolbar = document.createElement("div");
  toolbar.className = "svg-toolbar";
  const heading = document.createElement("strong");
  heading.textContent = "Interactive Steel Structure & Connection Detail (SVG)";
  const btnElev = document.createElement("button");
  btnElev.type = "button";
  btnElev.className = "secondary";
  btnElev.textContent = "Structure + Connections";
  const btnBmd = document.createElement("button");
  btnBmd.type = "button";
  btnBmd.className = "secondary";
  btnBmd.textContent = "Governing BMD / SFD";
  toolbar.append(heading);
  if (diagrams && Object.keys(diagrams).length) {
    toolbar.append(btnElev, btnBmd);
  }
  wrap.append(toolbar);

  const stage = document.createElement("div");
  const info = document.createElement("p");
  info.className = "svg-inspector";
  info.textContent = "Click any steel member, joint connection (welded/bolted/pinned), support base, or pipe load to inspect its engineering detail.";

  function drawElevation() {
    const W = 860, H = 440;
    const members = scene.members;
    const xs = members.flatMap((m) => [m.xi, m.xj]);
    const ys = members.flatMap((m) => [m.yi, m.yj]);
    const minX = Math.min(...xs), maxX = Math.max(...xs);
    const minY = Math.min(...ys), maxY = Math.max(...ys);
    const spanX = Math.max(maxX - minX, 0.2), spanY = Math.max(maxY - minY, 0.2);
    const padL = 95, padR = 95, padT = 68, padB = 102;
    const scale = Math.min((W - padL - padR) / spanX, (H - padT - padB) / spanY);
    const offX = padL + 0.5 * ((W - padL - padR) - spanX * scale);
    const offY = padT + 0.5 * ((H - padT - padB) - spanY * scale);
    const px = (xm, ym) => [offX + (xm - minX) * scale, offY + (maxY - ym) * scale];

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Interactive Steel Structure SVG", class: "svg-canvas" });
    svg.append(buildDefs());
    svg.append(
      el("text", { x: 16, y: 22, "font-size": 14, "font-weight": 700, fill: "#0f3d6e" }, `${scene.support_type ?? "Frame"} — Elevation & Connections`),
      el("text", { x: 16, y: 38, "font-size": 11, fill: "#475569" }, `Code basis: ${scene.code_basis ?? "BS5950_BS8110_LEGACY"} | Click any glyph for details`)
    );

    const supports = scene.supports ?? [];
    for (const sp of supports) {
      const [sx, sy] = px(sp.x, sp.y);
      const ori = sp.orientation ?? "floor_post";
      const plateW = Math.max(Math.min(((sp.plate_B_mm ?? 350) / 1000) * scale, 64), 32);
      const plateT = 6;
      const g = el("g", { class: "svg-hit", tabindex: 0 });
      const boltLbl = `${sp.n_bolts ?? 4}x ${sp.bolt_dia ?? "M20"}`;
      if (ori === "floor_post") {
        g.append(
          el("rect", { x: sx - plateW * 0.85, y: sy + plateT, width: plateW * 1.7, height: 24, fill: "url(#ui-conc-hatch)", stroke: "#475569", "stroke-width": 1 }),
          el("rect", { x: sx - plateW / 2, y: sy, width: plateW, height: plateT, fill: "#334155" })
        );
        for (const bx of [-plateW * 0.36, plateW * 0.36]) {
          g.append(
            el("line", { x1: sx + bx, y1: sy - 4, x2: sx + bx, y2: sy + 22, stroke: "#0f172a", "stroke-width": 2 }),
            el("rect", { x: sx + bx - 3, y: sy - 5, width: 6, height: 4, fill: "#0f172a" })
          );
        }
        if (sp.use_shear_lug) g.append(el("rect", { x: sx - 4, y: sy + plateT, width: 8, height: 12, fill: "#0f172a" }));
        g.append(
          el("polygon", { points: `${sx - 9},${sy} ${sx - 9},${sy - 8} ${sx - 17},${sy}`, fill: "#0f172a" }),
          el("polygon", { points: `${sx + 9},${sy} ${sx + 9},${sy - 8} ${sx + 17},${sy}`, fill: "#0f172a" }),
          el("text", { x: sx, y: sy + 41, "text-anchor": "middle", "font-size": 9.5, fill: "#334155" }, `${boltLbl} + CFW`)
        );
      } else if (ori === "overhead_hanger") {
        g.append(
          el("rect", { x: sx - plateW * 0.85, y: sy - 28, width: plateW * 1.7, height: 22, fill: "url(#ui-conc-hatch)", stroke: "#475569", "stroke-width": 1 }),
          el("rect", { x: sx - plateW / 2, y: sy - plateT, width: plateW, height: plateT, fill: "#334155" })
        );
        for (const bx of [-plateW * 0.36, plateW * 0.36]) {
          g.append(
            el("line", { x1: sx + bx, y1: sy - 22, x2: sx + bx, y2: sy + 4, stroke: "#0f172a", "stroke-width": 2 }),
            el("rect", { x: sx + bx - 3, y: sy + 1, width: 6, height: 4, fill: "#0f172a" })
          );
        }
        g.append(
          el("polygon", { points: `${sx - 9},${sy} ${sx - 9},${sy + 8} ${sx - 17},${sy}`, fill: "#0f172a" }),
          el("polygon", { points: `${sx + 9},${sy} ${sx + 9},${sy + 8} ${sx + 17},${sy}`, fill: "#0f172a" }),
          el("text", { x: sx, y: sy - 33, "text-anchor": "middle", "font-size": 9.5, fill: "#334155" }, `Overhead ${boltLbl}`)
        );
      } else {
        g.append(
          el("rect", { x: sx - 28, y: sy - plateW * 0.8, width: 22, height: plateW * 1.6, fill: "url(#ui-conc-hatch)", stroke: "#475569", "stroke-width": 1 }),
          el("rect", { x: sx - plateT, y: sy - plateW / 2, width: plateT, height: plateW, fill: "#334155" })
        );
        for (const by of [-plateW * 0.36, plateW * 0.36]) {
          g.append(
            el("line", { x1: sx - 22, y1: sy + by, x2: sx + 4, y2: sy + by, stroke: "#0f172a", "stroke-width": 2 }),
            el("rect", { x: sx + 1, y: sy + by - 3, width: 4, height: 6, fill: "#0f172a" })
          );
        }
        g.append(
          el("polygon", { points: `${sx},${sy - 9} ${sx + 8},${sy - 9} ${sx},${sy - 17}`, fill: "#0f172a" }),
          el("polygon", { points: `${sx},${sy + 9} ${sx + 8},${sy + 9} ${sx},${sy + 17}`, fill: "#0f172a" }),
          el("text", { x: sx - 32, y: sy + 3, "text-anchor": "end", "font-size": 9.5, fill: "#334155" }, boltLbl)
        );
      }
      g.addEventListener("click", () => {
        info.textContent = `Support ${sp.node} (${ori}): Plate ${sp.plate_B_mm ?? 350}×${sp.plate_L_mm ?? 350}×${sp.plate_t_mm ?? 25} mm, Bolts ${boltLbl}, Weld=${sp.weld_spec ?? "CFW"}, Shear lug=${sp.use_shear_lug ? "Yes" : "No"}`;
      });
      svg.append(g);
    }

    if (scene.support_type === "Goalpost" && scene.footing_mode === "Combined Strip" && supports.length === 2) {
      const [s0x, s0y] = px(supports[0].x, supports[0].y);
      const [s1x] = px(supports[1].x, supports[1].y);
      svg.append(el("rect", { x: Math.min(s0x, s1x) - 24, y: s0y + 24, width: Math.abs(s1x - s0x) + 48, height: 12, fill: "url(#ui-conc-hatch)", stroke: "#475569", "stroke-width": 1 }));
    }

    for (const m of members) {
      const [x1, y1] = px(m.xi, m.yi);
      const [x2, y2] = px(m.xj, m.yj);
      const dx = x2 - x1, dy = y2 - y1, segLen = Math.hypot(dx, dy);
      if (segLen < 1e-6) continue;
      const nx = -dy / segLen, ny = dx / segLen;
      const dVis = m.rotated_90 ? (m.B_m ?? 0.15) : (m.D_m ?? 0.15);
      const hw = Math.max(Math.min(0.5 * dVis * scale, 12), 4);
      const color = urColor(m.gov_ur, m.role);
      const polyPts = `${x1 + nx * hw},${y1 + ny * hw} ${x2 + nx * hw},${y2 + ny * hw} ${x2 - nx * hw},${y2 - ny * hw} ${x1 - nx * hw},${y1 - ny * hw}`;
      const g = el("g", { class: "svg-hit", tabindex: 0 });
      g.append(
        el("polygon", { points: polyPts, fill: color, "fill-opacity": 0.18, stroke: color, "stroke-width": 2 }),
        el("line", { x1, y1, x2, y2, stroke: color, "stroke-width": 1, "stroke-dasharray": "4 3" })
      );
      const mx = 0.5 * (x1 + x2), my = 0.5 * (y1 + y2);
      const urStr = typeof m.gov_ur === "number" ? ` · UR ${m.gov_ur.toFixed(2)}` : "";
      if (Math.abs(dx) >= Math.abs(dy)) {
        g.append(el("text", { x: mx, y: my - hw - 6, "text-anchor": "middle", "font-size": 10, "font-weight": 600, fill: "#1e293b" }, `${m.name} (${m.section}${urStr})`));
      } else {
        const side = x1 <= offX + (spanX * scale) / 2 ? -1 : 1;
        g.append(el("text", { x: mx + side * (hw + 7), y: my + 3, "text-anchor": side < 0 ? "end" : "start", "font-size": 10, "font-weight": 600, fill: "#1e293b" }, `${m.name} (${m.section}${urStr})`));
      }
      g.addEventListener("click", () => {
        info.textContent = `Member ${m.name} (${m.role}): ${m.section}${m.rotated_90 ? " [Rotated 90°]" : ""}${typeof m.gov_ur === "number" ? ` | Governing UR = ${m.gov_ur.toFixed(3)}` : ""}`;
      });
      svg.append(g);
    }

    for (const j of scene.joints ?? []) {
      const [jx, jy] = px(j.x, j.y);
      const kind = j.connection_kind ?? "welded_moment";
      const g = el("g", { class: "svg-hit", tabindex: 0 });
      if (kind === "welded_moment") {
        g.append(
          el("use", { href: "#ui-sym-weld-corner", x: jx, y: jy }),
          el("line", { x1: jx + 6, y1: jy - 6, x2: jx + 22, y2: jy - 20, stroke: "#0f172a", "stroke-width": 1 }),
          el("line", { x1: jx + 22, y1: jy - 20, x2: jx + 74, y2: jy - 20, stroke: "#0f172a", "stroke-width": 1 }),
          el("polygon", { points: `${jx + 30},${jy - 20} ${jx + 30},${jy - 27} ${jx + 37},${jy - 20}`, fill: "none", stroke: "#0f172a", "stroke-width": 1.2 }),
          el("circle", { cx: jx + 22, cy: jy - 20, r: 2.6, fill: "none", stroke: "#0f172a", "stroke-width": 1 }),
          el("text", { x: jx + 41, y: jy - 22, "font-size": 9, "font-weight": 600, fill: "#0f172a" }, j.spec || "CFW")
        );
      } else if (kind === "bolted_endplate") {
        g.append(
          el("use", { href: "#ui-sym-bolted-moment", x: jx, y: jy }),
          el("text", { x: jx + 8, y: jy - 14, "font-size": 9, "font-weight": 600, fill: "#0f172a" }, j.spec || "Bolted M-EP")
        );
      } else {
        g.append(
          el("use", { href: "#ui-sym-bolted-pin", x: jx, y: jy }),
          el("text", { x: jx + 10, y: jy + 14, "font-size": 9, "font-weight": 600, fill: "#b91c1c" }, j.spec || "Pinned Bolted")
        );
      }
      g.addEventListener("click", () => {
        info.textContent = `Joint ${j.node}: ${kind.replaceAll("_", " ")} | Restraint: ${j.restraint ?? "rigid"} | Detail: ${j.spec || "standard"}`;
      });
      svg.append(g);
    }

    for (const pl of scene.pipe_loads ?? []) {
      const [lx, ly] = px(pl.x, pl.y);
      const ey = pl.eccentricity_y_m ?? 0, ez = pl.eccentricity_z_m ?? 0;
      const g = el("g", { class: "svg-hit", tabindex: 0 });
      g.append(
        el("line", { x1: lx, y1: ly - 34, x2: lx, y2: ly - 6, stroke: "#b91c1c", "stroke-width": 2, "marker-end": "url(#ui-arrow-load)" }),
        el("circle", { cx: lx, cy: ly - 36, r: 4, fill: "#fee2e2", stroke: "#b91c1c", "stroke-width": 1.5 }),
        el("text", { x: lx, y: ly - 43, "text-anchor": "middle", "font-size": 9.5, "font-weight": 600, fill: "#b91c1c" }, `${pl.label}: ${pl.fy_vertical_kn}kN${ey || ez ? ` e=(${ey},${ez})m` : ""}`)
      );
      g.addEventListener("click", () => {
        info.textContent = `Pipe Load ${pl.label}: Fy=${pl.fy_vertical_kn} kN, Fz=${pl.fz_friction_kn} kN, Fx=${pl.fx_lateral_kn} kN, Eccentricity=(dy=${ey} m, dz=${ez} m)`;
      });
      svg.append(g);
    }

    const peak = scene.deflection_peak;
    if (peak?.member && peak.station_m != null) {
      const pm = members.find((m) => m.name === peak.member);
      if (pm) {
        const segL = Math.hypot(pm.xj - pm.xi, pm.yj - pm.yi);
        const frac = Math.min(Math.max(peak.station_m / Math.max(segL, 1e-9), 0), 1);
        const [gx, gy] = px(pm.xi + frac * (pm.xj - pm.xi), pm.yi + frac * (pm.yj - pm.yi));
        svg.append(
          el("polygon", { points: `${gx},${gy - 7} ${gx + 7},${gy} ${gx},${gy + 7} ${gx - 7},${gy}`, fill: "#f59e0b", stroke: "#78350f", "stroke-width": 1.5 }),
          el("text", { x: gx, y: gy + 19, "text-anchor": "middle", "font-size": 9.5, "font-weight": 700, fill: "#92400e" }, `Peak δ=${peak.max_mm.toFixed(2)}mm (${peak.combo})`)
        );
      }
    }

    const yDim = offY + spanY * scale + 52;
    const [xLE] = px(minX, minY), [xRE] = px(maxX, minY);
    if (spanX > 0.05) {
      svg.append(
        el("line", { x1: xLE, y1: yDim, x2: xRE, y2: yDim, stroke: "#475569", "stroke-width": 1, "marker-start": "url(#ui-arrow-dim)", "marker-end": "url(#ui-arrow-dim)" }),
        el("text", { x: 0.5 * (xLE + xRE), y: yDim + 13, "text-anchor": "middle", "font-size": 10, fill: "#334155" }, `W = ${spanX.toFixed(2)} m`)
      );
    }
    if (maxY - minY > 0.05) {
      const xDim = offX - 52;
      const [, yBot] = px(minX, minY), [, yTop] = px(minX, maxY);
      svg.append(
        el("line", { x1: xDim, y1: yBot, x2: xDim, y2: yTop, stroke: "#475569", "stroke-width": 1, "marker-start": "url(#ui-arrow-dim)", "marker-end": "url(#ui-arrow-dim)" }),
        el("text", { x: xDim - 6, y: 0.5 * (yBot + yTop), "text-anchor": "end", "font-size": 10, fill: "#334155" }, `H = ${spanY.toFixed(2)} m`)
      );
    }

    const tx = 22, ty = H - 22;
    svg.append(
      el("line", { x1: tx, y1: ty, x2: tx + 24, y2: ty, stroke: "#0f3d6e", "stroke-width": 1.6, "marker-end": "url(#ui-arrow-dim)" }),
      el("line", { x1: tx, y1: ty, x2: tx, y2: ty - 24, stroke: "#0f3d6e", "stroke-width": 1.6, "marker-end": "url(#ui-arrow-dim)" }),
      el("circle", { cx: tx, cy: ty, r: 3, fill: "#fff", stroke: "#0f3d6e", "stroke-width": 1.4 }),
      el("circle", { cx: tx, cy: ty, r: 1, fill: "#0f3d6e" }),
      el("text", { x: tx + 28, y: ty + 3, "font-size": 9, "font-weight": 700, fill: "#0f3d6e" }, "+X"),
      el("text", { x: tx - 4, y: ty - 28, "font-size": 9, "font-weight": 700, fill: "#0f3d6e" }, "+Y"),
      el("text", { x: tx + 7, y: ty - 7, "font-size": 8.5, fill: "#0f3d6e" }, "+Z (out)")
    );

    const lx0 = W - 465, ly0 = H - 22;
    svg.append(
      el("rect", { x: lx0 - 10, y: ly0 - 14, width: 465, height: 22, rx: 4, fill: "#f8fafc", stroke: "#cbd5e1" }),
      el("polygon", { points: `${lx0},${ly0 + 2} ${lx0 + 7},${ly0 + 2} ${lx0},${ly0 - 5}`, fill: "#0f172a" }),
      el("text", { x: lx0 + 11, y: ly0, "font-size": 9.5, fill: "#1e293b" }, "Welded (Rigid)"),
      el("rect", { x: lx0 + 96, y: ly0 - 8, width: 4, height: 11, fill: "#334155" }),
      el("circle", { cx: lx0 + 104, cy: ly0 - 3, r: 2.2, fill: "#fff", stroke: "#0f172a", "stroke-width": 1.2 }),
      el("text", { x: lx0 + 110, y: ly0, "font-size": 9.5, fill: "#1e293b" }, "Bolted End-Plate"),
      el("circle", { cx: lx0 + 205, cy: ly0 - 3, r: 3.5, fill: "#fff", stroke: "#b91c1c", "stroke-width": 1.5 }),
      el("circle", { cx: lx0 + 213, cy: ly0 - 3, r: 1.8, fill: "#0f172a" }),
      el("text", { x: lx0 + 219, y: ly0, "font-size": 9.5, fill: "#1e293b" }, "Pinned Bolted Cleat"),
      el("polygon", { points: `${lx0 + 330},${ly0 - 8} ${lx0 + 335},${ly0 - 3} ${lx0 + 330},${ly0 + 2} ${lx0 + 325},${ly0 - 3}`, fill: "#f59e0b", stroke: "#78350f" }),
      el("text", { x: lx0 + 339, y: ly0, "font-size": 9.5, fill: "#1e293b" }, "Peak Deflection δ")
    );

    stage.replaceChildren(svg);
  }

  function drawBmd() {
    if (!diagrams) return;
    const govM = Object.keys(diagrams).reduce((a, b) =>
      Math.max(...diagrams[a].Mz_knm.map(Math.abs)) >= Math.max(...diagrams[b].Mz_knm.map(Math.abs)) ? a : b
    );
    const d = diagrams[govM];
    const W = 860, H = 360, padL = 62, padR = 24, padT = 50, padB = 46;
    const maxX = Math.max(...d.x_m, 1e-6);
    const maxV = Math.max(...d.Mz_knm.map(Math.abs), ...d.Vy_kn.map(Math.abs), 1e-3);
    const plotW = W - padL - padR, plotH = H - padT - padB, y0 = padT + plotH / 2;
    const pt = (x, v) => [padL + (x / maxX) * plotW, y0 - (v / maxV) * (plotH * 0.44)];
    const mzPts = d.x_m.map((x, i) => pt(x, d.Mz_knm[i]));
    const vyPts = d.x_m.map((x, i) => pt(x, d.Vy_kn[i]));

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Governing BMD SFD SVG", class: "svg-canvas" });
    svg.append(
      el("text", { x: 16, y: 22, "font-size": 14, "font-weight": 700, fill: "#0f3d6e" }, `Governing Member (${govM}) BMD / SFD`),
      el("text", { x: 16, y: 38, "font-size": 11, fill: "#475569" }, `Combo: ${d.combo} | Max |Mz|=${Math.max(...d.Mz_knm.map(Math.abs)).toFixed(2)} kNm, |Vy|=${Math.max(...d.Vy_kn.map(Math.abs)).toFixed(2)} kN`),
      el("rect", { x: padL, y: padT, width: plotW, height: plotH, fill: "#f8fafc", stroke: "#cbd5e1" }),
      el("line", { x1: padL, y1: y0, x2: padL + plotW, y2: y0, stroke: "#475569", "stroke-width": 1 }),
      el("polygon", { points: `${padL},${y0} ` + mzPts.map((p) => p.join(",")).join(" ") + ` ${padL + plotW},${y0}`, fill: "#fecaca", "fill-opacity": 0.45 }),
      el("polyline", { points: mzPts.map((p) => p.join(",")).join(" "), fill: "none", stroke: "#b91c1c", "stroke-width": 2.4 }),
      el("polyline", { points: vyPts.map((p) => p.join(",")).join(" "), fill: "none", stroke: "#1d4ed8", "stroke-width": 1.8, "stroke-dasharray": "5 3" }),
      el("text", { x: padL - 6, y: padT + 10, "text-anchor": "end", "font-size": 10, fill: "#475569" }, `+${maxV.toFixed(1)}`),
      el("text", { x: padL - 6, y: y0 + 3, "text-anchor": "end", "font-size": 10, fill: "#475569" }, "0"),
      el("text", { x: padL - 6, y: padT + plotH - 2, "text-anchor": "end", "font-size": 10, fill: "#475569" }, `-${maxV.toFixed(1)}`),
      el("text", { x: padL + plotW / 2, y: H - 14, "text-anchor": "middle", "font-size": 10.5, fill: "#334155" }, `Distance along member x (0 to ${maxX.toFixed(2)} m)`),
      el("line", { x1: padL + 10, y1: H - 18, x2: padL + 30, y2: H - 18, stroke: "#b91c1c", "stroke-width": 2.4 }),
      el("text", { x: padL + 35, y: H - 14, "font-size": 10, fill: "#1e293b" }, "Major Moment Mz (kNm)"),
      el("line", { x1: padL + 170, y1: H - 18, x2: padL + 190, y2: H - 18, stroke: "#1d4ed8", "stroke-width": 1.8, "stroke-dasharray": "5 3" }),
      el("text", { x: padL + 195, y: H - 14, "font-size": 10, fill: "#1e293b" }, "Major Shear Vy (kN)")
    );
    stage.replaceChildren(svg);
  }

  btnElev.addEventListener("click", drawElevation);
  btnBmd.addEventListener("click", drawBmd);
  drawElevation();
  wrap.append(stage, info);
  return wrap;
}
