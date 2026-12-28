import {markStaleConnections,staleConnections} from "./workbench-connection-freshness.mjs";
import {assertLineLoadEdit} from "./workbench-line-loads.mjs";
import {assertEnvironmentalFactorReviewEdit} from "./environmental-combination-review.mjs";
import {assertExternalTransferEdit} from "./environmental-external-actions.mjs";
import {assertEnvironmentalSeismicEdit} from "./environmental-seismic.mjs";
import {assertEnvironmentalWindEdit} from "./environmental-wind.mjs";
import {assertBandedWindEdit} from "./workbench-banded-wind.mjs";
import {assertPipeCustodyEdit} from "./workbench-pipe-custody.mjs";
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

export function deriveWorkbenchGrid(model) {
  const xs = [...(model.grid?.x_stations_m || [])];
  const ys = [...(model.grid?.y_elevations_m || [])];
  const zs = [...(model.grid?.z_stations_m || [])];
  for (const p of model.joint_ports || []) {
    xs.push(p.xyz_m[0]);
    ys.push(p.xyz_m[1]);
    zs.push(p.xyz_m[2]);
  }
  return {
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

// Only array wire aliases: identical parametric picker names meant different shapes.
const arrayTemplateAliases = new Map([
  ["Goalpost", "floor_goalpost"], ["T-Post", "floor_t_post"], ["Cantilever", "floor_l_frame"],
  ["Inverted Goalpost", "overhead_goalpost"], ["L-Type", "overhead_l_frame"],
]);
export const arrayTemplateChoices = Object.freeze([
  ["floor_goalpost", "Floor-mounted goalpost portal", "floor_post"],
  ["floor_t_post", "Floor-mounted T-post", "floor_post"],
  ["wall_cantilever", "Wall-mounted cantilever arm (XY only)", "wall_bracket"],
  ["floor_l_frame", "Floor-mounted L-frame (post and arm)", "floor_post"],
  ["overhead_goalpost", "Overhead inverted goalpost", "overhead_hanger"],
  ["overhead_l_frame", "Overhead L-frame (hanger and arm)", "overhead_hanger"],
].map(Object.freeze));
const arrayTemplateOrientations = new Map(arrayTemplateChoices.map(([id, , orientation]) => [id, orientation]));

export function resolveArrayTemplateId(templateId, { storedLegacy = false } = {}) {
  if (arrayTemplateOrientations.has(templateId)) return templateId;
  if (arrayTemplateAliases.has(templateId)) return arrayTemplateAliases.get(templateId);
  // Only previously stored unknown IDs keep the old implicit portal fallback.
  if (storedLegacy) return "floor_goalpost";
  throw Error("Unknown array topology: " + templateId);
}

// Existing per-ID ties remain physical declarations, not regenerated defaults.
export function existingTieBasis(ties){
  const rows=ties??[], sections=[...new Set(rows.map(t=>t.section))];
  const pinnedI=[false,false,false,true,true,true],pinnedJ=[false,false,false,false,true,true],rigid=Array(6).fill(false);
  const same=(a,b)=>Array.isArray(a)&&a.length===6&&a.every((v,i)=>v===b[i]);
  const modes=[...new Set(rows.map(t=>t.pinned===true&&same(t.releases_i,pinnedI)&&same(t.releases_j,pinnedJ)?"pinned":
    t.pinned!==true&&same(t.releases_i,rigid)&&same(t.releases_j,rigid)?"rigid":"custom"))];
  return {count:rows.length,sections,modes,section:sections.length===1?sections[0]:null,
    pinned:modes.length===1&&modes[0]!=="custom"?modes[0]==="pinned":null};
}

export function isParametricSnapshot(model, definition) {
  if (definition?.parameters?._source_kind === "parametric_snapshot") return true;
  if (definition?.id !== "ADEF-01" || !arrayTemplateAliases.has(definition.template_id)) return false;
  if (!model.array_instances.some(i => i.id === "ARR-01" && i.array_def_id === definition.id)) return false;
  if (model.metadata?.source_template_input?.support_type === definition.template_id) return true;
  return model.members.some(m => m.provenance?.array_instance_id === "ARR-01" && !m.provenance?.array_def_id)
    && model.joint_ports.some(p => p.provenance?.template_node === p.id
      && p.provenance?.support_type === definition.template_id);
}

export function savedArrayTopologyId(model, definition) {
  if (isParametricSnapshot(model, definition)) {
    const source = definition.parameters?._source_support_type ?? definition.template_id;
    if (source === "Cantilever") return "wall_cantilever";
    if (source === "L-Type") return "floor_l_frame";
  }
  return resolveArrayTemplateId(definition.template_id, { storedLegacy: true });
}

export function arrayStationPortIds(model, instanceId) {
  const inst = model.array_instances.find(i => i.id === instanceId);
  const def = inst && model.array_defs.find(d => d.id === inst.array_def_id);
  const linked = new Set(model.joint_ports.filter(p => p.provenance?.array_instance_id === instanceId).map(p => p.id));
  if (!inst || !isParametricSnapshot(model, def)) return linked;
  const owned = model.members.filter(m => m.provenance?.array_instance_id === instanceId);
  const memberPorts = members => new Set(members.flatMap(m => [m.ni_port, m.nj_port]));
  if (def.parameters?._source_kind === "parametric_snapshot") {
    const expected = memberPorts(owned.filter(m => m.provenance?.template_member === m.id));
    if ([...expected].some(id => !linked.has(id))) {
      throw Error("Converted station has incomplete source port ownership; restore its source model before moving.");
    }
    return linked;
  }
  // Older converted snapshots have exact member endpoint/port source IDs but
  // no array ownership on ports. Recover only that relationship, not geometry.
  const endpoints = memberPorts(owned.filter(m => !m.provenance?.array_def_id));
  const recoverable = new Set(model.joint_ports.filter(p => endpoints.has(p.id)
    && p.provenance?.template_node === p.id && p.provenance?.support_type === def.template_id
    && (p.provenance?.array_instance_id == null || p.provenance.array_instance_id === instanceId)
    && (p.provenance?.array_def_id == null || p.provenance.array_def_id === def.id)).map(p => p.id));
  if (!endpoints.size || endpoints.size !== recoverable.size) {
    throw Error("Legacy converted station ownership is incomplete; restore its source model before moving.");
  }
  return new Set([...linked,...recoverable]);
}

export function convertedArrayRebuildMessage(id) {
  return "Converted array " + id + " retains its source geometry and cannot be rebuilt by the generic builder. "
    + "Use Move station for translation; reconvert the parametric template or create a separate array with a new ID.";
}

function sectionTopology(templateId, params) {
  const h = Number(params.height_m ?? 2.5);
  const w = Number(params.width_m ?? 2.0);
  const bOff = Number(params.brace_offset_m ?? 0.45);
  const useBrace = Boolean(params.use_knee_brace);

  if (templateId === "wall_cantilever") {
    return {
      ports: [["WALL", 0, 0, true], ["TIP", w, 0, false]],
      mems: [["BEAM", "WALL", "TIP", "beam", "beam_section", false]],
    };
  }

  if (templateId === "floor_l_frame") {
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

  if (templateId === "floor_t_post") {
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

  if (templateId === "overhead_goalpost") {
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

  if (templateId === "overhead_l_frame") {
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
  const entered=params.tier_heights_m;
  if(entered!=null&&(!Array.isArray(entered)||entered.length!==tiers||entered.some((v,i)=>typeof v!=="number"||!Number.isFinite(v)||v<=0||(i&&v<=entered[i-1]))||Math.abs(entered.at(-1)-h)>1e-8))
    throw Error("Explicit tier elevations must be strictly increasing positive metres, match tier count and end at the stated overall height.");
  const rawHeights=entered??Array.from({length:tiers},(_,i)=>h*(i+1)/tiers);
  if(useBrace&&(!Number.isFinite(bOff)||bOff<=0||bOff>=.49*w||rawHeights.some((v,i)=>bOff>=(v-(i?rawHeights[i-1]:0))*.9)))
    throw Error("Knee brace offset must fit the actual portal width and every tier height.");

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

function explicitPrimarySegments(ports, members) {
  const locations = new Map(ports.map(([slot,u,v]) => [slot,[u,v]]));
  const intended = new Set(members.filter(m => m[3] === "brace").flatMap(m => [m[1],m[2]]));
  return members.flatMap(([slot,ni,nj,role,sec,pinned]) => {
    const [x,y] = locations.get(ni), [xb,yb] = locations.get(nj);
    const vx = xb-x, vy = yb-y, length2 = vx*vx+vy*vy;
    const joints = [];
    if (["beam","column"].includes(role) && length2 > 0) {
      for (const key of intended) {
        if (key === ni || key === nj) continue;
        const [px,py] = locations.get(key), dx = px-x, dy = py-y;
        const t = (dx*vx+dy*vy)/length2;
        if (t > 1e-9 && t < 1-1e-9 && Math.abs(vx*dy-vy*dx) <= 1e-10*Math.max(1,length2)) joints.push([t,key]);
      }
    }
    const keys = [ni,...joints.sort((a,b)=>a[0]-b[0] || a[1].localeCompare(b[1])).map(j=>j[1]),nj];
    return keys.slice(0,-1).map((a,i) => [joints.length ? `${slot}_SEG${i+1}` : slot,
      a,keys[i+1],role,sec,pinned,slot,Math.sqrt(length2)]);
  });
}


function rebindUnchangedSpanLoads(loads, oldMembers, members) {
  const known = new Set(members.map(m=>m.id));
  const bySpan = new Map();
  for (const m of members) {
    const span = m.physical_span_id || m.id;
    if (!bySpan.has(span)) bySpan.set(span,[]);
    bySpan.get(span).push(m);
  }
  return loads.map(load => {
    const previous = oldMembers.get(load.target_id);
    if (load.target_type !== "member" || known.has(load.target_id) || !previous) return load;
    const candidates = [];
    for (const m of bySpan.get(previous.physical_span_id || previous.id) || []) {
      const start = [m.xi_m,m.yi_m,m.zi_m], end = [m.xj_m,m.yj_m,m.zj_m];
      const vec = end.map((v,i)=>v-start[i]);
      const denom = vec.reduce((n,v)=>n+v*v,0);
      if (!(denom>0)) continue;
      const frac = vec.reduce((n,v,i)=>n+(load.xyz_m[i]-start[i])*v,0)/denom;
      if (frac>=-1e-9 && frac<=1+1e-9 && dist3(load.xyz_m,start.map((v,i)=>v+frac*vec[i]))<=1e-6) {
        candidates.push([m.id,Math.min(1,Math.max(0,frac))]);
      }
    }
    return candidates.length===1 ? {...load,target_id:candidates[0][0],station_ratio:candidates[0][1]} : load;
  });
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

  // Published model revisions are read-only snapshots. A member edit allocates
  // only a new member, shallow member table and new root; history keeps the
  // reversible member delta, not a copy of every model record.
  const notify = (reason, memberChange = null) => {
    for (const fn of listeners) fn({ model, reason, memberChange, canUndo: undoStack.length > 0, canRedo: redoStack.length > 0 });
  };

  function pushUndo(entry) {
    undoStack.push(entry);
    if (undoStack.length > 40) undoStack.shift();
  }

  const nextRevision = () => (Number(model.revision) || 1) + 1;

  function applyHistory(entry, forward) {
    if (entry.kind === "full") {
      model = forward ? entry.after : entry.before;
      return null;
    }
    const before = forward ? entry.before : entry.after;
    const after = forward ? entry.after : entry.before;
    const members = model.members.slice();
    members[entry.index] = after;
    model = { ...model, members, revision: forward ? entry.nextRevision : entry.previousRevision };
    if (!forward && !entry.hadRevision) delete model.revision;
    return { index: entry.index, before, after };
  }

  function commit(reason, mutator, reviewedConnectionEnds=[]) {
    const before = model;
    const draft = structuredClone(before);
    const out = mutator(draft);
    draft.revision = nextRevision();
    if (["add_member","connect_ports","delete_entity","build_array","move_array_station","add_support"].includes(reason)) {
      draft.grid=deriveWorkbenchGrid(draft);
    }
    assertLineLoadEdit(before,draft,reason);
    markStaleConnections(before,draft,reason,reviewedConnectionEnds);
    assertPipeCustodyEdit(before,draft,reason);
    assertEnvironmentalWindEdit(before,draft,reason);
    assertBandedWindEdit(before,draft,reason);
    assertEnvironmentalSeismicEdit(before,draft,reason);
    assertExternalTransferEdit(before,draft,reason);
    assertEnvironmentalFactorReviewEdit(before,draft,reason);
    pushUndo({ kind: "full", before, after: draft });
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
    replaceModel(raw, reason = "load", {undoable=false}={}) {
      if (!raw || raw.schema !== "steel-sections/workbench-v2") {
        throw Error("Expected steel-sections/workbench-v2 JSON");
      }
      const after = structuredClone(raw);
      // Full replacement keeps incoming load and connection records intact.
      // An explicitly undoable replacement snapshots the previous whole model.
      if (undoable) {
        after.revision = nextRevision();
        pushUndo({kind: "full", before: model, after});
      } else {
        undoStack = [];
      }
      redoStack = [];
      model = after;
      notify(reason);
    },
    resetModel({confirmed=false}={}) {
      if(confirmed!==true)throw Error("Explicit confirmation required before starting a blank model.");
      const before=model,after=createEmptyWorkbench();after.revision=nextRevision();
      // This is a new empty project, not an edit that drops loads from a retained structure.
      // Keep the complete previous model as one atomic undo snapshot.
      pushUndo({kind:"full",before,after});redoStack=[];model=after;notify("new_blank_model");
    },
    applyCanonicalEdit(raw, reason = "json_edit", {reviewedConnectionEnds=[]}={}) {
      if (!raw || raw.schema !== "steel-sections/workbench-v2") throw Error("Expected workbench-v2 model JSON");
      return commit(reason, (draft) => {
        for (const key of Object.keys(draft)) delete draft[key];
        Object.assign(draft, structuredClone(raw));
      },reviewedConnectionEnds);
    },
    undo() {
      if (!undoStack.length) return false;
      const entry = undoStack.pop();
      const change = applyHistory(entry, false);
      redoStack.push(entry);
      notify("undo", change);
      return true;
    },
    redo() {
      if (!redoStack.length) return false;
      const entry = redoStack.pop();
      const change = applyHistory(entry, true);
      pushUndo(entry);
      notify("redo", change);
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
          const near = opts.explicitPortsOnly ? null : draft.joint_ports.find((p) => dist3(p.xyz_m, target) <= tol);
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
        if(opts.customSection){
          if(opts.customSection.name!==member.section)throw Error("Custom section identity mismatch.");
          const prior=(draft.custom_sections||[]).find(r=>r.name===member.section);
          if(prior)throw Error("Custom section already embedded; use the explicit model-bound record.");
          draft.custom_sections=[...(draft.custom_sections||[]),structuredClone(opts.customSection)];
        }
        draft.members.push(member);
        if(opts.sectionBinding) {
          const bindings={...(draft.metadata?.published_section_bindings||{})};
          if(bindings[member.section]&&bindings[member.section]!==opts.sectionBinding)throw Error("Section source binding conflicts with the existing project.");
          bindings[member.section]=opts.sectionBinding;draft.metadata={...draft.metadata,published_section_bindings:bindings};
        }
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
      const index = model.members.findIndex((member) => member.id === memberId);
      if (index < 0) throw Error(`Member ${memberId} not found`);
      const before = model.members[index];
      const delta = structuredClone(patch);
      const nextRi = delta.releases_i ? [...delta.releases_i] : before.releases_i;
      const nextRj = delta.releases_j ? [...delta.releases_j] : before.releases_j;
      if ((nextRi[0] && nextRj[0]) || (nextRi[3] && nextRj[3])) {
        throw Error("Double axial/torsional release is prohibited");
      }
      const after = { ...before, ...delta, releases_i: nextRi, releases_j: nextRj };
      const entry = { kind: "member", index, before, after,
        previousRevision: model.revision, hadRevision: Object.hasOwn(model, "revision"), nextRevision: nextRevision() };
      const previewMembers=model.members.slice();previewMembers[index]=after;
      assertLineLoadEdit(model,{...model,members:previewMembers},"update_member");
      if(staleConnections(model,{...model,members:previewMembers}).length)return commit("update_member",draft=>{draft.members[index]=after;return after;});
      assertPipeCustodyEdit(model,{...model,members:previewMembers},"update_member");
      assertEnvironmentalWindEdit(model,{...model,members:previewMembers},"update_member");
      assertBandedWindEdit(model,{...model,members:previewMembers},"update_member");
      assertEnvironmentalSeismicEdit(model,{...model,members:previewMembers},"update_member");
      assertExternalTransferEdit(model,{...model,members:previewMembers},"update_member");
      const change = applyHistory(entry, true);
      pushUndo(entry);
      redoStack = [];
      notify("update_member", change);
      return after;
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
        const removedMembers = new Set(victim ? [victim.id] : draft.joint_ports.some(p=>p.id===entityId) ? draft.members.filter(m=>m.ni_port===entityId||m.nj_port===entityId).map(m=>m.id) : []);
        const removedPorts=new Set(!victim&&draft.joint_ports.some(p=>p.id===entityId)?[entityId]:[]);
        if(victim)for(const pid of [victim.ni_port,victim.nj_port]){
          if(draft.joint_ports.find(p=>p.id===pid)?.provenance?.source==="spatial_editor"&&!draft.members.some(m=>!removedMembers.has(m.id)&&(m.ni_port===pid||m.nj_port===pid))&&!draft.supports.some(s=>s.port_id===pid))removedPorts.add(pid);
        }
        const checks = Array.isArray(draft.design_opts?.joint_connection_checks) ? draft.design_opts.joint_connection_checks : [];
        const attachedChecks=checks.filter(c=>c&&(removedMembers.has(c.member_id)||removedPorts.has(c.port_id)));
        if(attachedChecks.length)throw Error("Remove or reassign existing physical connection records first: "+attachedChecks.map(c=>c.member_id+":"+c.end).join(", "));
        const attachedLoads=(draft.interface_loads??[]).filter(l=>l.target_type==="member"&&removedMembers.has(l.target_id)||l.target_type==="port"&&removedPorts.has(l.target_id));
        if(attachedLoads.length)throw Error("Remove or reassign explicit point loads first: "+attachedLoads.map(l=>l.id).join(", "));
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
      const stations = stationsInput.map(Number).sort((a, b) => a - b);
      if (!stations.length || stations.some((s) => !Number.isFinite(s))) throw Error("Section array requires finite stations");
      if (new Set(stations).size !== stations.length) throw Error("Section array stations must be distinct");
      return commit("build_array", (draft) => {
        const id = String(arrayDefInput.id || nextUniqueId("ARR", new Set(draft.array_defs.map((d) => d.id))));
        const oldDef = draft.array_defs.find((def) => def.id === id);
        if (isParametricSnapshot(draft, oldDef)) throw Error(convertedArrayRebuildMessage(id));
        const plane = String(arrayDefInput.plane ?? oldDef?.plane ?? "XY").toUpperCase();
        const requestedId = String(arrayDefInput.template_id ?? oldDef?.template_id ?? "");
        const topologyId = resolveArrayTemplateId(requestedId, { storedLegacy: oldDef?.template_id === requestedId });
        if (oldDef && resolveArrayTemplateId(oldDef.template_id, { storedLegacy: true }) !== topologyId) {
          throw Error("Array " + id + " already has a different topology; use a new Array ID.");
        }
        const storedId = oldDef?.template_id ?? requestedId;
        const isWall = topologyId === "wall_cantilever";
        const legacyXZ = oldDef && !arrayTemplateOrientations.has(oldDef.template_id)
          && String(oldDef.plane).toUpperCase() === "XZ";
        if (legacyXZ && plane !== "XZ") throw Error("Legacy XZ array " + id + " cannot be reoriented in place; use a new Array ID.");
        const savedXZ = legacyXZ && plane === "XZ" && draft.array_instances.some(i => i.array_def_id === id);
        if (!savedXZ && !(plane === "XY" || (!isWall && plane === "YZ"))) {
          throw Error("Topology " + topologyId + " requires " + (isWall ? "XY" : "XY or YZ") + "; global Y is vertical.");
        }
        const orientation = savedXZ && ["Inverted Goalpost", "L-Type"].includes(storedId)
          ? "ceiling_hanger" : arrayTemplateOrientations.get(topologyId);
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
        if (isWall && (!Number.isFinite(Number(params.width_m)) || !(Number(params.width_m) > 0))) {
          throw Error("Wall-mounted cantilever span must be finite and positive.");
        }
        const { ports, mems: templates } = sectionTopology(topologyId, params);
        const mems = explicitPrimarySegments(ports, templates);

        const previous = draft.array_instances.filter((inst) => inst.array_def_id === id);
        const oldAxis = { XY: 2, YZ: 0, XZ: 1 }[String(oldDef?.plane || plane).toUpperCase()];
        const byStation = new Map(previous.map((inst) => [inst.station_xyz_m[oldAxis], inst]));
        if (byStation.size !== previous.length) throw Error("Array has ambiguous existing station coordinates");
        const detachedIds = new Set(previous.filter((inst) => inst.detached).map((inst) => inst.id));
        const oldNonDetached = new Set(previous.filter((inst) => !inst.detached).map((inst) => inst.id));
        const prefix = `${id}_S`;
        const usedIds = new Set(draft.array_instances.map((inst) => inst.id));
        let nextId = oldDef?.parameters?._next_station_id ?? 1;
        if (!Number.isSafeInteger(nextId) || nextId < 1) throw Error("Invalid array station identity counter");
        for (const inst of previous) {
          const suffix = inst.id.slice(prefix.length);
          if (inst.id.startsWith(prefix) && /^\d+$/.test(suffix)) nextId = Math.max(nextId, Number(suffix) + 1);
        }
        const oldPorts = new Map(draft.joint_ports.map((p) => [p.id,p]));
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
        draft.array_defs.push({ id, template_id: storedId, plane, parameters: params });

        const portMap = new Map(draft.joint_ports.map((p) => [p.id, p]));
        const activeInstances = [];
        const priorTies=[...oldMembers.values()].filter(t=>t.role==="tie"&&t.provenance?.array_def_id===id);
        const basis=existingTieBasis(priorTies);
        const explicitSection=typeof opts.tie_section==="string"&&opts.tie_section.trim()?opts.tie_section.trim():null;
        const tieSec=explicitSection??(basis.count?basis.section:String(params.tie_section||params.beam_section));
        const pinnedTies=typeof opts.pinned_ties==="boolean"?opts.pinned_ties:basis.count?basis.pinned:true;

        stations.forEach((st) => {
          const prev = byStation.get(st);
          if (prev?.detached) return;
          let instId = prev?.id;
          if (!instId) {
            while (usedIds.has(`${prefix}${nextId}`)) nextId++;
            instId = `${prefix}${nextId++}`;
            usedIds.add(instId);
          }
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
              let jp = {
                id: pid,
                xyz_m: xyz,
                connection_kind: isSup ? "welded_moment" : "pinned_gusset",
                releases_6dof: [false, false, false, false, false, false],
                stiffness_6dof: null,
                eccentric_offset_xyz_m: [0, 0, 0],
                spec: "",
                provenance: { array_def_id: id, array_instance_id: instId, slot },
              };
              if (oldPorts.has(pid)) jp = {...oldPorts.get(pid),xyz_m:xyz,provenance:{...oldPorts.get(pid).provenance,...jp.provenance}};
              draft.joint_ports.push(jp);
              portMap.set(pid, jp);
            }
            if (isSup) {
              const sid = `${instId}__SUP_${slot}`;
              const oldSup = oldSupports.get(sid);
              if (oldSup) {
                draft.supports.push({ ...oldSup, port_id: pid, xyz_m: xyz });
              } else {
                draft.supports.push({
                  id: sid,
                  port_id: pid,
                  xyz_m: xyz,
                  orientation,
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

          for (const [slot, niS, njS, role, secKey, pinned, parent, length] of mems) {
            const mid = `${instId}__${slot}`;
            const oldM = oldMembers.get(mid);
            const [xi, yi, zi] = slotXyz[niS];
            const [xj, yj, zj] = slotXyz[njS];
            const parentId = `${instId}__${parent}`;
            const source = oldM || oldMembers.get(parentId);
            const sourceId = source?.id;
            const owned = sourceId && overrides[sourceId];
            const portI = `${instId}__${niS}`, portJ = `${instId}__${njS}`;
            const provenance = { array_def_id:id, array_instance_id:instId, slot, section_key:secKey, physical_span_m:length };
            const coords = {ni_port:portI,nj_port:portJ,xi_m:xi,yi_m:yi,zi_m:zi,xj_m:xj,yj_m:yj,zj_m:zj,
              physical_span_id:parentId,provenance};
            if (oldM && owned) {
              draft.members.push({ ...oldM, ...coords });
            } else {
              draft.members.push({ id:mid, ...coords,
                section: (owned || overrides[`${sourceId}.section`]) ? source.section : String(params[secKey]),
                role, rotation_deg: (owned || overrides[`${sourceId}.rotation_deg`]) ? source.rotation_deg : 0,
                rotated_90:false,Le_x_m:isWall ? 2*length : null,Le_y_m:isWall ? 2*length : null,L_ltb_m:isWall ? length : null,restraint_directions:{},
                releases_i:pinned ? [false,false,false,true,true,true] : [false,false,false,false,false,false],
                releases_j:pinned ? [false,false,false,false,true,true] : [false,false,false,false,false,false],
                is_cantilever:isWall,pinned,
              });
            }
          }
        });

        params._next_station_id = nextId;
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
              if (oldT) {
                if(oldT.role!=="tie"||oldT.provenance?.array_def_id!==id||oldT.ni_port!==pa.id||oldT.nj_port!==pb.id)
                  throw Error("Existing tie ID has a different physical endpoint/source binding: "+tid);
                // Never replace a surviving tie's section, roll, releases, effective
                // lengths or source metadata simply because array geometry rebuilds.
                if(!draft.members.some(m=>m.id===tid))draft.members.push(oldT);
              } else if (!draft.members.some((m) => m.id === tid)) {
                if(!tieSec||pinnedTies===null)throw Error("New tie "+tid+" requires an explicit section and conventional end policy; existing mixed/custom ties will be preserved.");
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
        draft.interface_loads = rebindUnchangedSpanLoads(draft.interface_loads || [], oldMembers, draft.members);
        return id;
      });
    },
    moveArrayStation(instanceId, station, {foundationPolicy=null}={}) {
      if (station === "" || station == null || typeof station === "boolean" || !Number.isFinite(Number(station))) throw Error("Station must be finite");
      const target = round6(station);
      const existing = model.array_instances.find(i=>i.id===instanceId && !i.detached);
      if (!existing) throw Error("Select a linked array station");
      const definition = model.array_defs.find(d=>d.id===existing.array_def_id);
      const axis = {XY:2,YZ:0,XZ:1}[definition.plane.toUpperCase()];
      const origin=existing.station_xyz_m[axis], delta=target-origin;
      if (delta===0) return existing;
      return commit("move_array_station", draft=>{
        const inst=draft.array_instances.find(i=>i.id===instanceId);
        for (const other of draft.array_instances) {
          if (other.id===instanceId || other.array_def_id!==inst.array_def_id) continue;
          const x=other.station_xyz_m[axis];
          if (Math.abs(x-target)<1e-6 || (x-origin)*(x-target)<0)
            throw Error("Station cannot cross or coincide with another station; connectivity must be edited explicitly");
        }
        const shift=xyz=>xyz.map((x,i)=>i===axis?round6(x+delta):x);
        const moved=arrayStationPortIds(draft, instanceId);
        if (!moved.size) throw Error("Station has no bound ports");
        inst.station_xyz_m=shift(inst.station_xyz_m);
        for (const p of draft.joint_ports) if (moved.has(p.id)) p.xyz_m=shift(p.xyz_m);
        const points=new Map(draft.joint_ports.map(p=>[p.id,p.xyz_m]));
        const touched=new Set(draft.members.filter(m=>moved.has(m.ni_port)||moved.has(m.nj_port)).map(m=>m.id));
        if ((draft.sleepers||[]).some(s=>(s.coupled_tie_ids||[]).some(id=>touched.has(id))))
          throw Error("Linked sleeper/tie requires a separate civil movement transaction");
        const spans=new Set();
        for (const m of draft.members) if (touched.has(m.id)) {
          const a=points.get(m.ni_port),b=points.get(m.nj_port);
          if (dist3(a,b)<=1e-6) throw Error("Move would collapse an incident member");
          [m.xi_m,m.yi_m,m.zi_m]=a; [m.xj_m,m.yj_m,m.zj_m]=b;
          spans.add(m.physical_span_id||m.id);
        }
        const lengths=new Map(), oldLengths=new Map();
        for (const m of model.members) {
          const span=m.physical_span_id||m.id;
          if (spans.has(span)) oldLengths.set(span,(oldLengths.get(span)||0)+Math.hypot(m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m));
        }
        for (const m of draft.members) {
          const span=m.physical_span_id||m.id;
          if (spans.has(span)) lengths.set(span,(lengths.get(span)||0)+Math.hypot(m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m));
        }
        for (const m of draft.members) {
          const span=m.physical_span_id||m.id;
          if (spans.has(span) && Object.hasOwn(m.provenance||{},"physical_span_m")
              && Math.abs(Number(m.provenance.physical_span_m)-oldLengths.get(span))<=1e-6
              && Math.abs(lengths.get(span)-oldLengths.get(span))>1e-9) m.provenance.physical_span_m=lengths.get(span);
        }
        const movedSupports=new Set(draft.supports.filter(s=>moved.has(s.port_id)).map(s=>s.id));
        for (const s of draft.supports) if(movedSupports.has(s.id)) {
          if(s.sleeper_id) throw Error("Linked sleeper requires a separate civil movement transaction");
          s.xyz_m=[...points.get(s.port_id)];
        }
        const supportMap=new Map(draft.supports.map(s=>[s.id,s]));
        for(const f of draft.foundations||[]) {
          const affected=f.support_ids.filter(id=>movedSupports.has(id));
          if(!affected.length) continue;
          if(!["keep","move"].includes(foundationPolicy)) throw Error("Choose keep or move for linked foundation geometry");
          if(foundationPolicy==="move") {
            if(affected.length!==f.support_ids.length) throw Error("Cannot translate a shared footing unless all its supports move");
            if((draft.sleepers||[]).some(s=>(s.foundation_ids||[]).includes(f.id))) throw Error("Sleeper foundation requires a separate civil movement transaction");
            f.center_xz_m=[f.center_xz_m[0]+(axis===0?delta:0),f.center_xz_m[1]+(axis===2?delta:0)];
          } else if(axis===1) throw Error("Vertical support move requires moving its whole foundation");
          const offsets=f.support_ids.map(id=>{const s=supportMap.get(id);return [s.xyz_m[0]-f.center_xz_m[0],s.xyz_m[2]-f.center_xz_m[1]]});
          if(offsets.some(([x,z])=>Math.abs(x)+f.pedestal_m/2>f.B_m/2+1e-6||Math.abs(z)+f.pedestal_m/2>f.L_m/2+1e-6))
            throw Error("Moved pedestal lies outside its foundation footprint");
          if(f.column_offsets_xz_m?.length) f.column_offsets_xz_m=offsets;
        }
        const mm=new Map(draft.members.map(m=>[m.id,m]));
        for(const l of draft.interface_loads||[]) {
          if(l.target_type==="port"&&moved.has(l.target_id)) l.xyz_m=[...points.get(l.target_id)];
          else if(l.target_type==="member"&&touched.has(l.target_id)) {
            const m=mm.get(l.target_id), t=l.station_ratio;
            if(typeof t!=="number"||!Number.isFinite(t)||t<0||t>1) throw Error("Incident member action lacks an explicit station ratio");
            const a=points.get(m.ni_port),b=points.get(m.nj_port);
            l.xyz_m=a.map((x,i)=>x+(b[i]-x)*t);
          }
        }
        return inst;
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
