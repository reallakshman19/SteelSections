// Canonical workbench-v2 atomic store: undo/redo, explicit XYZ graph mutations, 2D section arrays, overrides & detach.

const round6 = (v) => Math.round(Number(v) * 1e6) / 1e6;
const dist3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

export function createEmptyWorkbench(projectId = "WB-01", codeBasis = "BS5950_BS8110_LEGACY") {
  return {
    schema: "steel-sections/workbench-v2",
    revision: 1,
    project_id: projectId,
    units: "kN-m-deg",
    axes: { X: "transverse", Y: "vertical", Z: "longitudinal" },
    code_basis: codeBasis,
    grade: "S275",
    weld_leg_mm: 8.0,
    grid: { x_stations_m: [0.0], y_elevations_m: [0.0], z_stations_m: [0.0] },
    analysis: {
      elastic_modulus_mpa: 205000.0,
      poisson_ratio: 0.3,
      gravity_m_s2: 9.81,
      seismic_z_ratio: 0.3,
      hydrotest_basis: "total",
      cantilever_deflection_ratio: 150.0,
      portal_deflection_ratio: 200.0,
      combinations_json: "",
      restraint_lengths_json: "",
      ltb_profiles_json: "",
      section_rotation_json: "",
      portal_joint_json: "",
    },
    design_opts: {},
    custom_sections: [],
    array_defs: [],
    array_instances: [],
    joint_ports: [],
    members: [],
    supports: [],
    foundations: [],
    sleepers: [],
    interface_loads: [],
    load_combinations: null,
    metadata: { include_self_weight: true },
  };
}

function uniqueSorted(nums) {
  const seen = new Set();
  for (const n of nums) seen.add(round6(n));
  if (!seen.size) seen.add(0);
  return [...seen].sort((a, b) => a - b);
}

function refreshGrid(model) {
  const xs = [];
  const ys = [];
  const zs = [];
  for (const p of model.joint_ports || []) {
    xs.push(p.xyz_m[0]);
    ys.push(p.xyz_m[1]);
    zs.push(p.xyz_m[2]);
  }
  model.grid = {
    x_stations_m: uniqueSorted(xs),
    y_elevations_m: uniqueSorted(ys),
    z_stations_m: uniqueSorted(zs),
  };
}

function coordsForPlane(plane, station, u, v) {
  const p = String(plane || "XY").toUpperCase();
  if (p === "XY") return [round6(u), round6(v), round6(station)];
  if (p === "YZ") return [round6(station), round6(v), round6(u)];
  if (p === "XZ") return [round6(u), round6(station), round6(v)];
  throw Error(`Unsupported array plane: ${plane}`);
}

function sectionTopology(templateId, params) {
  const h = Number(params.height_m ?? 2.5);
  const w = Number(params.width_m ?? 2.0);
  const bOff = Number(params.brace_offset_m ?? 0.45);
  const useBrace = Boolean(params.use_knee_brace);

  if (templateId === "Cantilever") {
    const ports = [
      ["BASE", 0, 0, true],
      ["TOP", 0, h, false],
      ["TIP", w, h, false],
    ];
    const mems = [
      ["COL", "BASE", "TOP", "column", "post_section", false],
      ["BEAM", "TOP", "TIP", "beam", "beam_section", false],
    ];
    if (useBrace && bOff > 0 && bOff < Math.min(h, w) * 0.9) {
      ports.push(["BRC_P", 0, h - bOff, false], ["BRC_B", bOff, h, false]);
      mems.push(["BRACE", "BRC_P", "BRC_B", "brace", "brace_section", true]);
    }
    return { ports, mems };
  }

  if (templateId === "T-Post") {
    return {
      ports: [
        ["BASE", 0, 0, true],
        ["TOP", 0, h, false],
        ["L_TIP", -0.5 * w, h, false],
        ["R_TIP", 0.5 * w, h, false],
      ],
      mems: [
        ["COL", "BASE", "TOP", "column", "post_section", false],
        ["BEAM_L", "TOP", "L_TIP", "beam", "beam_section", false],
        ["BEAM_R", "TOP", "R_TIP", "beam", "beam_section", false],
      ],
    };
  }

  if (templateId === "Inverted Goalpost") {
    return {
      ports: [
        ["L_TOP", 0, h, true],
        ["R_TOP", w, h, true],
        ["L_BOT", 0, 0, false],
        ["R_BOT", w, 0, false],
      ],
      mems: [
        ["COL_L", "L_TOP", "L_BOT", "hanger", "post_section", false],
        ["COL_R", "R_TOP", "R_BOT", "hanger", "post_section", false],
        ["BEAM", "L_BOT", "R_BOT", "beam", "beam_section", false],
      ],
    };
  }

  if (templateId === "L-Type") {
    return {
      ports: [
        ["TOP", 0, h, true],
        ["BOT", 0, 0, false],
        ["TIP", w, 0, false],
      ],
      mems: [
        ["HANGER", "TOP", "BOT", "hanger", "post_section", false],
        ["BEAM", "BOT", "TIP", "beam", "beam_section", false],
      ],
    };
  }

  // Goalpost / Pipe Rack portal
  const tiers = Math.max(1, Math.trunc(Number(params.tiers ?? 1)));
  const rawHeights = Array.isArray(params.tier_heights_m) && params.tier_heights_m.length === tiers
    ? params.tier_heights_m.map(Number)
    : Array.from({ length: tiers }, (_, i) => (h * (i + 1)) / tiers);

  const ports = [["L0", 0, 0, true], ["R0", w, 0, true]];
  const mems = [];
  let prevL = "L0";
  let prevR = "R0";
  for (let i = 0; i < rawHeights.length; i++) {
    const ti = i + 1;
    const yVal = rawHeights[i];
    const nl = `L${ti}`;
    const nr = `R${ti}`;
    ports.push([nl, 0, yVal, false], [nr, w, yVal, false]);
    mems.push(
      [`COL_L${ti}`, prevL, nl, "column", "post_section", false],
      [`COL_R${ti}`, prevR, nr, "column", "post_section", false],
      [`BEAM_T${ti}`, nl, nr, "beam", "beam_section", false]
    );
    const yPrev = i === 0 ? 0 : rawHeights[i - 1];
    if (useBrace && bOff > 0 && bOff < 0.49 * w && bOff < (yVal - yPrev) * 0.9) {
      const pl = `BLP${ti}`;
      const bl = `BLB${ti}`;
      const pr = `BRP${ti}`;
      const br = `BRB${ti}`;
      ports.push(
        [pl, 0, yVal - bOff, false],
        [bl, bOff, yVal, false],
        [pr, w, yVal - bOff, false],
        [br, w - bOff, yVal, false]
      );
      mems.push(
        [`BRACE_L${ti}`, pl, bl, "brace", "brace_section", true],
        [`BRACE_R${ti}`, pr, br, "brace", "brace_section", true]
      );
    }
    prevL = nl;
    prevR = nr;
  }
  return { ports, mems };
}

function nextUniqueId(prefix, existingSet) {
  let k = 1;
  while (existingSet.has(`${prefix}${k}`)) k++;
  return `${prefix}${k}`;
}

export function createWorkbenchStore(initialModel = null) {
  let model = initialModel ? structuredClone(initialModel) : createEmptyWorkbench();
  let undoStack = [];
  let redoStack = [];
  const listeners = new Set();

  const notify = (reason) => {
    for (const fn of listeners) fn({ model, reason, canUndo: undoStack.length > 0, canRedo: redoStack.length > 0 });
  };

  function commit(reason, mutator) {
    const prev = structuredClone(model);
    const draft = structuredClone(model);
    const out = mutator(draft);
    draft.revision = (Number(draft.revision) || 1) + 1;
    refreshGrid(draft);
    undoStack.push(prev);
    if (undoStack.length > 40) undoStack.shift();
    redoStack = [];
    model = draft;
    notify(reason);
    return out;
  }

  return {
    getModel: () => model,
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    canUndo: () => undoStack.length > 0,
    canRedo: () => redoStack.length > 0,
    replaceModel(raw, reason = "load") {
      if (!raw || raw.schema !== "steel-sections/workbench-v2") {
        throw Error("Expected steel-sections/workbench-v2 JSON");
      }
      model = structuredClone(raw);
      refreshGrid(model);
      undoStack = [];
      redoStack = [];
      notify(reason);
    },
    undo() {
      if (!undoStack.length) return false;
      redoStack.push(structuredClone(model));
      model = undoStack.pop();
      notify("undo");
      return true;
    },
    redo() {
      if (!redoStack.length) return false;
      undoStack.push(structuredClone(model));
      model = redoStack.pop();
      notify("redo");
      return true;
    },
    findPortNear(xyz, tolM = 0.05) {
      let best = null;
      let bestD = tolM;
      for (const p of model.joint_ports || []) {
        const d = dist3(p.xyz_m, xyz);
        if (d <= bestD) {
          bestD = d;
          best = p;
        }
      }
      return best;
    },
    addMemberFromCoordsOrPorts(aTarget, bTarget, opts = {}) {
      return commit("add_member", (draft) => {
        const tol = Number(opts.snapTolM ?? 0.05);
        const resolvePort = (target) => {
          if (typeof target === "string") {
            const found = draft.joint_ports.find((p) => p.id === target);
            if (!found) throw Error(`Unknown joint port ${target}`);
            return found;
          }
          const near = draft.joint_ports.find((p) => dist3(p.xyz_m, target) <= tol);
          if (near) return near;
          const usedPorts = new Set(draft.joint_ports.map((p) => p.id));
          const id = nextUniqueId("P", usedPorts);
          const created = {
            id,
            xyz_m: target.map(round6),
            connection_kind: "welded_moment",
            releases_6dof: [false, false, false, false, false, false],
            stiffness_6dof: null,
            eccentric_offset_xyz_m: [0, 0, 0],
            spec: "",
            provenance: { source: "spatial_editor" },
          };
          draft.joint_ports.push(created);
          return created;
        };

        const pa = resolvePort(aTarget);
        const pb = resolvePort(bTarget);
        if (pa.id === pb.id || dist3(pa.xyz_m, pb.xyz_m) < 0.02) {
          throw Error("Cannot create zero-length member between identical points");
        }
        const pinned = Boolean(opts.pinned);
        const ri = opts.releases_i ? [...opts.releases_i] : (pinned ? [false, false, false, true, true, true] : [false, false, false, false, false, false]);
        const rj = opts.releases_j ? [...opts.releases_j] : (pinned ? [false, false, false, false, true, true] : [false, false, false, false, false, false]);
        if ((ri[0] && rj[0]) || (ri[3] && rj[3])) {
          throw Error("Invalid double axial or torsional end release on member");
        }
        const usedMem = new Set(draft.members.map((m) => m.id));
        const mid = opts.id || nextUniqueId("M", usedMem);
        const member = {
          id: mid,
          ni_port: pa.id,
          nj_port: pb.id,
          xi_m: pa.xyz_m[0],
          yi_m: pa.xyz_m[1],
          zi_m: pa.xyz_m[2],
          xj_m: pb.xyz_m[0],
          yj_m: pb.xyz_m[1],
          zj_m: pb.xyz_m[2],
          section: String(opts.section || "UB 203x133x25"),
          role: String(opts.role || "beam"),
          rotation_deg: Number(opts.rotation_deg || 0),
          rotated_90: Boolean(opts.rotated_90),
          physical_span_id: mid,
          Le_x_m: null,
          Le_y_m: null,
          L_ltb_m: null,
          restraint_directions: {},
          releases_i: ri,
          releases_j: rj,
          is_cantilever: false,
          pinned,
          provenance: { source: opts.source || "spatial_editor" },
        };
        draft.members.push(member);
        return member;
      });
    },
    addSupportAt(target, opts = {}) {
      return commit("add_support", (draft) => {
        const tol = Number(opts.snapTolM ?? 0.05);
        let port = typeof target === "string"
          ? draft.joint_ports.find((p) => p.id === target)
          : draft.joint_ports.find((p) => dist3(p.xyz_m, target) <= tol);
        if (!port) {
          if (typeof target === "string") throw Error(`Unknown joint port ${target}`);
          const usedPorts = new Set(draft.joint_ports.map((p) => p.id));
          port = {
            id: nextUniqueId("P", usedPorts),
            xyz_m: target.map(round6),
            connection_kind: "welded_moment",
            releases_6dof: [false, false, false, false, false, false],
            stiffness_6dof: null,
            eccentric_offset_xyz_m: [0, 0, 0],
            spec: "",
            provenance: { source: "spatial_editor" },
          };
          draft.joint_ports.push(port);
        }
        if (draft.supports.some((s) => s.port_id === port.id)) {
          throw Error(`Port ${port.id} already has a support`);
        }
        const usedSup = new Set(draft.supports.map((s) => s.id));
        const sup = {
          id: nextUniqueId("SUP", usedSup),
          port_id: port.id,
          xyz_m: [...port.xyz_m],
          orientation: String(opts.orientation || "floor_post"),
          restraint_6dof: opts.restraint_6dof ? [...opts.restraint_6dof] : [true, true, true, true, true, true],
          spring_stiffness_6dof: null,
          spring_directions: {},
          baseplate: {},
          foundation_id: null,
          sleeper_id: null,
        };
        draft.supports.push(sup);
        return sup;
      });
    },
    updateMember(memberId, patch) {
      return commit("update_member", (draft) => {
        const m = draft.members.find((x) => x.id === memberId);
        if (!m) throw Error(`Member ${memberId} not found`);
        const nextRi = patch.releases_i ? [...patch.releases_i] : m.releases_i;
        const nextRj = patch.releases_j ? [...patch.releases_j] : m.releases_j;
        if ((nextRi[0] && nextRj[0]) || (nextRi[3] && nextRj[3])) {
          throw Error("Double axial/torsional release is prohibited");
        }
        Object.assign(m, patch, { releases_i: nextRi, releases_j: nextRj });
        return m;
      });
    },
    updateSupport(supportId, patch) {
      return commit("update_support", (draft) => {
        const s = draft.supports.find((x) => x.id === supportId);
        if (!s) throw Error(`Support ${supportId} not found`);
        Object.assign(s, patch);
        return s;
      });
    },
    deleteEntity(entityId) {
      return commit("delete_entity", (draft) => {
        const victim = draft.members.find((m) => m.id === entityId);
        if (victim) {
          draft.members = draft.members.filter((m) => m.id !== entityId);
          for (const pid of [victim.ni_port, victim.nj_port]) {
            const p = draft.joint_ports.find((x) => x.id === pid);
            if (!p || p.provenance?.source !== "spatial_editor") continue;
            const hasMember = draft.members.some((m) => m.ni_port === pid || m.nj_port === pid);
            const hasSupport = draft.supports.some((s) => s.port_id === pid);
            if (!hasMember && !hasSupport) {
              draft.joint_ports = draft.joint_ports.filter((x) => x.id !== pid);
            }
          }
          return { kind: "member", id: entityId };
        }
        const sLen = draft.supports.length;
        draft.supports = draft.supports.filter((s) => s.id !== entityId);
        if (draft.supports.length !== sLen) return { kind: "support", id: entityId };
        const pLen = draft.joint_ports.length;
        draft.joint_ports = draft.joint_ports.filter((p) => p.id !== entityId);
        if (draft.joint_ports.length !== pLen) {
          draft.members = draft.members.filter((m) => m.ni_port !== entityId && m.nj_port !== entityId);
          draft.supports = draft.supports.filter((s) => s.port_id !== entityId);
          return { kind: "port", id: entityId };
        }
        return null;
      });
    },
    buildSectionArray(arrayDefInput, stationsInput, opts = {}) {
      const stations = [...new Set(stationsInput.map(Number))].filter(Number.isFinite).sort((a, b) => a - b);
      if (!stations.length) throw Error("Section array requires at least one numeric station");
      return commit("build_array", (draft) => {
        const id = String(arrayDefInput.id || nextUniqueId("ARR", new Set(draft.array_defs.map((d) => d.id))));
        const plane = String(arrayDefInput.plane || "XY").toUpperCase();
        const templateId = String(arrayDefInput.template_id || "Goalpost");
        const params = {
          height_m: 2.5,
          width_m: 2.0,
          post_section: "UC 152x152x30",
          beam_section: "UB 203x133x25",
          brace_section: "EA 75x75x8",
          brace_offset_m: 0.45,
          use_knee_brace: false,
          tiers: 1,
          ...(arrayDefInput.parameters || {}),
        };
        const baseU = Number(params.origin_u_m ?? 0);
        const baseV = Number(params.origin_v_m ?? 0);
        const { ports, mems } = sectionTopology(templateId, params);

        const detachedIds = new Set(
          draft.array_instances.filter((inst) => inst.array_def_id === id && inst.detached).map((inst) => inst.id)
        );
        const prevInstMap = new Map(
          draft.array_instances.filter((inst) => inst.array_def_id === id && !inst.detached).map((inst) => [inst.id, inst])
        );
        const oldNonDetached = new Set(prevInstMap.keys());
        const oldMembers = new Map(draft.members.map((m) => [m.id, m]));
        const oldSupports = new Map(draft.supports.map((s) => [s.id, s]));

        draft.joint_ports = draft.joint_ports.filter(
          (p) => p.provenance?.array_def_id !== id || detachedIds.has(p.provenance?.array_instance_id)
        );
        draft.members = draft.members.filter(
          (m) => m.provenance?.array_def_id !== id || detachedIds.has(m.provenance?.array_instance_id)
        );
        draft.supports = draft.supports.filter((s) => ![...oldNonDetached].some((iid) => s.id.startsWith(`${iid}__`)));
        draft.array_instances = draft.array_instances.filter((inst) => inst.array_def_id !== id || inst.detached);
        draft.array_defs = draft.array_defs.filter((d) => d.id !== id);
        draft.array_defs.push({ id, template_id: templateId, plane, parameters: params });

        const portMap = new Map(draft.joint_ports.map((p) => [p.id, p]));
        const activeInstances = [];
        const tieSec = String(opts.tie_section || params.tie_section || params.beam_section);
        const pinnedTies = opts.pinned_ties ?? true;

        stations.forEach((st, idx) => {
          const instId = `${id}_S${idx + 1}`;
          if (detachedIds.has(instId)) return;
          const prev = prevInstMap.get(instId);
          const overrides = { ...(prev?.override_ownership || {}) };
          const inst = {
            id: instId,
            array_def_id: id,
            station_xyz_m: coordsForPlane(plane, st, baseU, baseV),
            override_ownership: overrides,
            detached: false,
          };
          draft.array_instances.push(inst);
          activeInstances.push(inst);

          const slotXyz = {};
          for (const [slot, u, v, isSup] of ports) {
            const pid = `${instId}__${slot}`;
            const xyz = coordsForPlane(plane, st, baseU + u, baseV + v);
            slotXyz[slot] = xyz;
            if (!portMap.has(pid)) {
              const jp = {
                id: pid,
                xyz_m: xyz,
                connection_kind: isSup ? "welded_moment" : "pinned_gusset",
                releases_6dof: [false, false, false, false, false, false],
                stiffness_6dof: null,
                eccentric_offset_xyz_m: [0, 0, 0],
                spec: "",
                provenance: { array_def_id: id, array_instance_id: instId, slot },
              };
              draft.joint_ports.push(jp);
              portMap.set(pid, jp);
            }
            if (isSup) {
              const sid = `${instId}__SUP_${slot}`;
              const oldSup = oldSupports.get(sid);
              if (oldSup && overrides[sid]) {
                draft.supports.push(oldSup);
              } else {
                draft.supports.push({
                  id: sid,
                  port_id: pid,
                  xyz_m: xyz,
                  orientation: templateId === "Inverted Goalpost" || templateId === "L-Type" ? "ceiling_hanger" : "floor_post",
                  restraint_6dof: [true, true, true, true, true, true],
                  spring_stiffness_6dof: null,
                  spring_directions: {},
                  baseplate: {},
                  foundation_id: null,
                  sleeper_id: null,
                });
              }
            }
          }

          for (const [slot, niS, njS, role, secKey, pinned] of mems) {
            const mid = `${instId}__${slot}`;
            const oldM = oldMembers.get(mid);
            const [xi, yi, zi] = slotXyz[niS];
            const [xj, yj, zj] = slotXyz[njS];
            if (oldM && (overrides[mid] || overrides[`${mid}.section`] || overrides[`${mid}.rotation_deg`])) {
              draft.members.push({ ...oldM, xi_m: xi, yi_m: yi, zi_m: zi, xj_m: xj, yj_m: yj, zj_m: zj });
            } else {
              draft.members.push({
                id: mid,
                ni_port: `${instId}__${niS}`,
                nj_port: `${instId}__${njS}`,
                xi_m: xi,
                yi_m: yi,
                zi_m: zi,
                xj_m: xj,
                yj_m: yj,
                zj_m: zj,
                section: String(params[secKey]),
                role,
                rotation_deg: 0,
                rotated_90: false,
                physical_span_id: mid,
                Le_x_m: null,
                Le_y_m: null,
                L_ltb_m: null,
                restraint_directions: {},
                releases_i: pinned ? [false, false, false, true, true, true] : [false, false, false, false, false, false],
                releases_j: pinned ? [false, false, false, false, true, true] : [false, false, false, false, false, false],
                is_cantilever: false,
                pinned,
                provenance: { array_def_id: id, array_instance_id: instId, slot, section_key: secKey },
              });
            }
          }
        });

        if (opts.connect_ties !== false && activeInstances.length > 1) {
          const tieSlots = ports.filter((p) => !p[3] && !p[0].startsWith("BRC_") && !p[0].startsWith("BL") && !p[0].startsWith("BR")).map((p) => p[0]);
          for (let k = 0; k < activeInstances.length - 1; k++) {
            const aInst = activeInstances[k];
            const bInst = activeInstances[k + 1];
            for (const slot of tieSlots) {
              const pa = portMap.get(`${aInst.id}__${slot}`);
              const pb = portMap.get(`${bInst.id}__${slot}`);
              if (!pa || !pb) continue;
              const tid = `${id}_TIE_${aInst.id}_TO_${bInst.id}_${slot}`;
              const oldT = oldMembers.get(tid);
              if (oldT && aInst.override_ownership?.[tid]) {
                draft.members.push(oldT);
              } else if (!draft.members.some((m) => m.id === tid)) {
                draft.members.push({
                  id: tid,
                  ni_port: pa.id,
                  nj_port: pb.id,
                  xi_m: pa.xyz_m[0],
                  yi_m: pa.xyz_m[1],
                  zi_m: pa.xyz_m[2],
                  xj_m: pb.xyz_m[0],
                  yj_m: pb.xyz_m[1],
                  zj_m: pb.xyz_m[2],
                  section: tieSec,
                  role: "tie",
                  rotation_deg: 0,
                  rotated_90: false,
                  physical_span_id: tid,
                  Le_x_m: null,
                  Le_y_m: null,
                  L_ltb_m: null,
                  restraint_directions: {},
                  releases_i: pinnedTies ? [false, false, false, true, true, true] : [false, false, false, false, false, false],
                  releases_j: pinnedTies ? [false, false, false, false, true, true] : [false, false, false, false, false, false],
                  is_cantilever: false,
                  pinned: Boolean(pinnedTies),
                  provenance: { array_def_id: id, array_instance_id: aInst.id, slot: `TIE_${slot}` },
                });
              }
            }
          }
        }
        // Keep all attached/detached member endpoints synchronized with bound JointPort coordinates
        for (const m of draft.members) {
          const pa = portMap.get(m.ni_port);
          const pb = portMap.get(m.nj_port);
          if (pa && pb) {
            m.xi_m = pa.xyz_m[0];
            m.yi_m = pa.xyz_m[1];
            m.zi_m = pa.xyz_m[2];
            m.xj_m = pb.xyz_m[0];
            m.yj_m = pb.xyz_m[1];
            m.zj_m = pb.xyz_m[2];
          }
        }
        return id;
      });
    },
    overrideInstanceMember(instanceId, memberId, patch) {
      return commit("override_instance", (draft) => {
        const inst = draft.array_instances.find((i) => i.id === instanceId && !i.detached);
        if (!inst) throw Error(`Active ArrayInstance ${instanceId} not found`);
        const m = draft.members.find((x) => x.id === memberId && x.provenance?.array_instance_id === instanceId);
        if (!m) throw Error(`Member ${memberId} does not belong to ${instanceId}`);
        Object.assign(m, patch);
        inst.override_ownership = { ...(inst.override_ownership || {}), [memberId]: "instance_override" };
        return m;
      });
    },
    detachArrayInstance(instanceId) {
      return commit("detach_instance", (draft) => {
        const inst = draft.array_instances.find((i) => i.id === instanceId);
        if (!inst) throw Error(`ArrayInstance ${instanceId} not found`);
        inst.detached = true;
        return inst;
      });
    },
  };
}
