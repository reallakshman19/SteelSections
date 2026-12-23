// Typed intent helpers shared by the SVG brush, numeric authoring and explicit snap picks.
// Never convert a nearby coordinate into a port identity.
export function canvasSectionRows(rows,model){
  const byName=new Map();
  for(const r of rows??[])if(r&&typeof r.name==="string"&&r.name.trim())byName.set(r.name,r);
  for(const r of model?.custom_sections??[])if(r&&typeof r.name==="string"&&r.name.trim()){
    const global=byName.get(r.name);
    if(global&&!global.custom)byName.set(r.name,{...r,custom:true,case_custom:true,conflict:true});
    else byName.set(r.name,{...r,custom:true,case_custom:true});
  }
  return [...byName.values()].sort((a,b)=>a.name.localeCompare(b.name));
}
export function resolveCanvasSection(rows,model,name){
  if(!name)throw Error("Choose a section from the repository catalogue first.");
  const r=canvasSectionRows(rows,model).find(row=>row.name===name);
  if(!r||r.conflict)throw Error("Unresolved section identity: "+name+". Select an exact available section.");
  if(r.published_supplement&&!r.supplement_sha256)throw Error("Published section binding unavailable.");
  const local=r.custom&&!r.case_custom?structuredClone(r):null;
  return {section:r.name,sectionBinding:r.published_supplement?r.supplement_sha256:undefined,customSection:local??undefined};
}
const valid=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
export function exactCanvasTarget(snap,model){
  if(!snap||!valid(snap.xyz))throw Error("Choose an exact point or explicit port.");
  if(snap.kind==="ambiguous")throw Error("Choose the actual port or a new independent workplane point.");
  if(snap.kind==="port"){
    const p=model.joint_ports?.find(p=>p.id===snap.portId);
    if(!p||!valid(p.xyz_m)||p.xyz_m.some((x,i)=>Math.abs(x-snap.xyz[i])>1e-6))throw Error("Port changed; pick it again.");
    return p.id;
  }
  if(snap.kind!=="workplane")throw Error("Unrecognised canvas point.");
  return [...snap.xyz];
}
export function axisEndpoint(start,axis,lengthMm){
  if(!valid(start)||!["X+","X-","Y+","Y-","Z+","Z-"].includes(axis)||typeof lengthMm!=="number"||!Number.isFinite(lengthMm)||lengthMm<20)throw Error("Choose an axis and a finite member length of at least 20 mm.");
  const p=[...start],i="XYZ".indexOf(axis[0]);p[i]+=lengthMm/1000*(axis[1]==="+"?1:-1);
  return {kind:"workplane",portId:null,xyz:p.map(x=>Math.round(x*1e6)/1e6)};
}
export function snapCanvasPlane(point,plane,offsetM,step){
  if(!valid(point)||!["XY","YZ","XZ"].includes(plane)||!Number.isFinite(offsetM)||!Number.isFinite(step)||step<0)throw Error("Invalid workplane or snap.");
  const normal={XY:2,YZ:0,XZ:1}[plane];
  return point.map((x,i)=>Math.round((i===normal?offsetM:step>0?Math.round(x/step)*step:x)*1e6)/1e6);
}
export function chooseProjectedPort(candidates,threshold=11,ambiguity=2){
  const rows=candidates.filter(x=>Number.isFinite(x.distance)&&x.distance<threshold).sort((a,b)=>a.distance-b.distance||String(a.portId).localeCompare(String(b.portId)));
  if(!rows.length)return null;
  const equal=rows.filter(x=>x.distance-rows[0].distance<=ambiguity);
  if(equal.length===1)return rows[0];
  return {kind:"ambiguous",portId:null,xyz:[...equal[0].xyz],screen:[...equal[0].screen],candidates:equal};
}

export function applyAxisLock(startXyz, targetXyz, axis) {
  if (!valid(startXyz) || !valid(targetXyz) || !["X", "Y", "Z"].includes(axis)) return targetXyz;
  const idx = "XYZ".indexOf(axis);
  return startXyz.map((v, i) => Math.round((i === idx ? targetXyz[i] : v) * 1e6) / 1e6);
}

export function formatDrawDelta(startXyz, endXyz) {
  if (!valid(startXyz) || !valid(endXyz)) return null;
  const dxMm = Math.round((endXyz[0] - startXyz[0]) * 1000);
  const dyMm = Math.round((endXyz[1] - startXyz[1]) * 1000);
  const dzMm = Math.round((endXyz[2] - startXyz[2]) * 1000);
  const lengthMm = Math.round(Math.hypot(dxMm, dyMm, dzMm));
  const label = `L=${lengthMm} mm (ΔX ${dxMm}, ΔY ${dyMm}, ΔZ ${dzMm})`;
  return { lengthMm, dxMm, dyMm, dzMm, label };
}

export function checkVerticalBeamHint(startXyz, endXyz, role) {
  if (!valid(startXyz) || !valid(endXyz) || !["beam", "girder"].includes(role)) return null;
  const dx = endXyz[0] - startXyz[0], dy = endXyz[1] - startXyz[1], dz = endXyz[2] - startXyz[2];
  const absY = Math.abs(dy);
  const horiz = Math.hypot(dx, dz);
  if (absY >= 0.02 && horiz <= absY * 0.02) {
    return "Note: member is vertical — consider role 'column' or 'post'.";
  }
  return null;
}

export function findMemberMidpointAndPerpSnaps(members, startXyz, projectFn, sx, sy, threshold = 11) {
  let best = null;
  const check = (cand) => {
    if (cand.distance < threshold && (!best || cand.distance < best.distance)) best = cand;
  };
  for (const m of members ?? []) {
    const a = [m.xi_m, m.yi_m, m.zi_m], b = [m.xj_m, m.yj_m, m.zj_m];
    if (!valid(a) || !valid(b)) continue;
    const dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2];
    const lenSq = dx * dx + dy * dy + dz * dz;
    if (lenSq < 1e-6) continue;
    const lenMm = Math.sqrt(lenSq) * 1000;
    const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2].map(v => Math.round(v * 1e6) / 1e6);
    const midScreen = projectFn(mid);
    if (midScreen && Number.isFinite(midScreen[0]) && Number.isFinite(midScreen[1])) {
      check({
        kind: "midpoint",
        memberId: m.id,
        stationRatio: 0.5,
        distanceMm: Math.round(lenMm * 0.5 * 10) / 10,
        portId: null,
        xyz: mid,
        screen: midScreen,
        distance: Math.hypot(midScreen[0] - sx, midScreen[1] - sy),
      });
    }
    if (valid(startXyz)) {
      const t = ((startXyz[0] - a[0]) * dx + (startXyz[1] - a[1]) * dy + (startXyz[2] - a[2]) * dz) / lenSq;
      if (t > 0.02 && t < 0.98 && Math.abs(t - 0.5) > 0.01) {
        const foot = [a[0] + dx * t, a[1] + dy * t, a[2] + dz * t].map(v => Math.round(v * 1e6) / 1e6);
        const startToFoot = Math.hypot(foot[0] - startXyz[0], foot[1] - startXyz[1], foot[2] - startXyz[2]);
        if (startToFoot >= 0.02) {
          const footScreen = projectFn(foot);
          if (footScreen && Number.isFinite(footScreen[0]) && Number.isFinite(footScreen[1])) {
            check({
              kind: "perpendicular",
              memberId: m.id,
              stationRatio: Math.round(t * 1e9) / 1e9,
              distanceMm: Math.round(lenMm * t * 10) / 10,
              portId: null,
              xyz: foot,
              screen: footScreen,
              distance: Math.hypot(footScreen[0] - sx, footScreen[1] - sy),
            });
          }
        }
      }
    }
  }
  return best;
}
