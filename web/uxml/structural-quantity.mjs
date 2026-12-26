// Model-declared drawing quantities only. No fabrication quantities are invented.
// These adapters do not depend on analysis result UR or extrapolate design geometry.
const arr=x=>Array.isArray(x)?x:[];
const finite=Number.isFinite,pos=x=>finite(x)&&x>0;
const point=(p,n)=>Array.isArray(p)&&p.length===n&&p.every(finite);
const ref=x=>typeof x==='string'&&x.trim().length>0;
const sum=(r,k)=>r.reduce((s,x)=>s+(finite(x[k])?x[k]:0),0);
const rect=b=>point(b,4)&&b[1]>b[0]&&b[3]>b[2];
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const near=(a,b)=>point(a,b.length)&&a.every((v,i)=>Math.abs(v-b[i])<1e-8);
const edge=(p,b)=>Math.min(p[0]-b[0],b[1]-p[0],p[1]-b[2],b[3]-p[1]);
const unique=rows=>new Set(rows.map(x=>JSON.stringify(x))).size===rows.length;
const clone=x=>structuredClone(x);
const csv=v=>{let s=typeof v==='object'&&v!==null?JSON.stringify(v):String(v??'');if(typeof v==='string'&&/^[\s\u0000-\u001f]*[=+\-@]/u.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'};
const lines=rows=>rows.map(r=>r.map(csv).join(',')).join('\r\n');

function incidentContextMatches(model,s){
 const c=s.connection_context;
 if(!c||c.port_id!==s.port_id||c.grade!==model.grade||c.code_basis!==model.code_basis)return false;
 const port=arr(model.joint_ports).find(p=>p.id===s.port_id);
 if(!port||!near(c.port_offset_xyz_m,port.eccentric_offset_xyz_m??[0,0,0])||c.port_kind!==port.connection_kind||!eq(c.port_spec??null,port.spec??null))return false;
 const ms=arr(model.members).filter(m=>m.ni_port===s.port_id||m.nj_port===s.port_id);
 if(!Array.isArray(c.members)||ms.length!==c.members.length)return false;
 return ms.every(m=>{
  const x=c.members.find(r=>r.member_id===m.id),end=m.ni_port===s.port_id?'i':'j';
  return x&&x.end===end&&x.other_port_id===(end==='i'?m.nj_port:m.ni_port)&&x.section===m.section&&x.rotation_deg===(m.rotation_deg??0)&&x.rotated_90===Boolean(m.rotated_90)&&near(x.chord_xyz_m,[m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m])&&eq(x.custom_section??null,arr(model.custom_sections).find(z=>z.name===m.section)??null);
 });
}

// R22 explicitly represents two rectangular plies and a single common bolt group.
// Do not count the same physical assembly from two end assignments; absent an
// explicit assembly identity, multiple declared groups at a port are held.
export function declaredConnectionTakeoff(model,connections,{densityKgM3=null,maxDetails=200}={}){
 if(densityKgM3!==null&&!pos(densityKgM3))throw Error('Explicit positive steel density or blank required');
 const details=[],items=[],holds=[];let omitted=0;
 const rows=connections.filter(c=>c.declaredPhysicalDefinitions?.length);
 const byPort=new Map();for(const c of rows)byPort.set(c.portId,(byPort.get(c.portId)??0)+c.declaredPhysicalDefinitions.length);
 const hold=(c,reason)=>holds.push({memberId:c.memberId,end:c.end,portId:c.portId,reason});
 for(const c of rows){
  if(details.length>=maxDetails){omitted++;continue}
  const s=c.declaredPhysicalDefinitions[0];
  if(c.scope!=='INTERNAL_JOINT'||c.declaredPhysicalDefinitions.length!==1||byPort.get(c.portId)!==1){hold(c,'Ambiguous or multiple physical connection definitions at port; no duplicate hardware quantities inferred');continue}
  if(c.sourceFreshness==='RECONFIRM_REQUIRED'||s.reconfirm_required||!incidentContextMatches(model,s)){hold(c,'Physical connection context missing or stale; re-confirm actual geometry');continue}
  if(!ref(s.reference)||!ref(s.detail_plate_reference)||!rect(s.detail_plate_bounds_uv_mm)||s.sole_planar_path!==true){hold(c,'No supported explicitly referenced planar physical detail; generic capacity inputs are not MTO geometry');continue}
  const identity={memberId:c.memberId,end:c.end,portId:c.portId,mark:c.mark,reference:s.reference,plateReference:s.detail_plate_reference,plane:s.plane,offsetNUVmm:clone(s.offset_nuv_mm),sourceFreshness:c.sourceFreshness};
  const common={...identity,state:'DECLARED_GEOMETRY_PROVISIONAL_NOT_PROCUREMENT',fabricationAuthority:'NONE'};
  if(s.type==='us_eccentric_bearing_group'){
   const b=s.bolts_uv_mm,ps=s.plate_plies,d=s.diameter_mm,h=13/16*25.4;
   if(s.hole_type!=='STANDARD'||Math.abs(d-19.05)>1e-8||s.group!=='120'||s.threads!=='N'||s.shear_planes!==1||s.firm_contact!==true||!Array.isArray(b)||b.length<2||b.length>200||!b.every(p=>point(p,2))||!unique(b)||!Array.isArray(ps)||ps.length!==2||!ps.every(p=>ref(p.reference)&&rect(p.bounds_uv_mm)&&pos(p.thickness_mm)&&pos(p.fu_mpa))||!eq(ps[0].bounds_uv_mm,s.detail_plate_bounds_uv_mm)||ps[0].reference!==s.detail_plate_reference||ps.some(p=>b.some(q=>edge(q,p.bounds_uv_mm)<h/2))){hold(c,'Unsupported or invalid two-ply geometry / hole fit, no plate or bolt quantity');continue}
   const fitWarnings=[];
   if(ps.some(p=>b.some(q=>edge(q,p.bounds_uv_mm)<25.4)))fitWarnings.push('Table J3.4 standard edge target not met; engineering review required');
   if(b.some((p,i)=>b.slice(i+1).some(q=>Math.hypot(q[0]-p[0],q[1]-p[1])<8*d/3)))fitWarnings.push('J3.4 centre spacing target not met; engineering review required');
   for(const [i,p] of ps.entries()){
    const [u,U,v,V]=p.bounds_uv_mm,volume=(U-u)*(V-v)*p.thickness_mm/1e9;
    items.push({...common,kind:'PLATE',part:'PLY '+(i+1),partReference:p.reference,count:1,dimensionsMm:[U-u,V-v,p.thickness_mm],grossVolumeM3:volume,massKg:densityKgM3===null?null:volume*densityKgM3,materialBasis:'Declared steel ply; material grade not identified by Fu alone',fitWarnings});
   }
   items.push({...common,kind:'BOLT',part:'COMMON GROUP',count:b.length,diameterMm:d,holeMm:h,grade:'Declared Group 120 N',massKg:null,fitWarnings});
   details.push({...identity,kind:'TWO_PLY_BOLT',plates:clone(ps),boltCentresMm:clone(b),boltDiameterMm:d,holeDiameterMm:h,fitWarnings});
  }else if(s.type==='us_eccentric_fillet_group'){
   const l=s.segments_uv_mm,w=s.leg_mm,b=s.detail_plate_bounds_uv_mm;
   if(!pos(w)||!Array.isArray(l)||!l.length||l.length>200||!l.every(x=>point(x,4)&&Math.hypot(x[2]-x[0],x[3]-x[1])>0&&edge(x.slice(0,2),b)>=-1e-8&&edge(x.slice(2),b)>=-1e-8)||!unique(l.map(x=>[x.slice(0,2),x.slice(2)].sort((a,b)=>a[0]-b[0]||a[1]-b[1])))){hold(c,'Invalid or duplicate declared weld geometry; quantity held');continue}
   const length=l.reduce((n,x)=>n+Math.hypot(x[2]-x[0],x[3]-x[1]),0);
   // Reject collinear overlap, not merely duplicate rows.
   const overlaps=l.some((a,i)=>l.slice(i+1).some(b=>{const [x,y,X,Y]=a,dx=X-x,dy=Y-y,n=dx*dx+dy*dy,c=p=>dx*(p[1]-y)-dy*(p[0]-x),p=b.slice(0,2),q=b.slice(2);if(Math.abs(c(p))>1e-8||Math.abs(c(q))>1e-8)return false;const proj=p=>((p[0]-x)*dx+(p[1]-y)*dy)/n,t=[proj(p),proj(q)].sort((a,b)=>a-b);return Math.min(1,t[1])-Math.max(0,t[0])>1e-9}));
   if(overlaps){hold(c,'Overlapping weld lines; declared quantity withheld');continue}
   items.push({...common,kind:'WELD',part:'EFFECTIVE LINES',count:l.length,legMm:w,lineLengthMm:length,massKg:null,materialBasis:'Declared effective lines, not deposition or weld purchase quantity'});
   details.push({...identity,kind:'PLANAR_WELD',boundsMm:clone(b),segmentsMm:clone(l),legMm:w,edgePlateThicknessMm:s.edge_plate_mm,fitWarnings:l.some(x=>Math.hypot(x[2]-x[0],x[3]-x[1])<4*w)?['Short declared line; design held']:[]});
   hold(c,'Outline not a full plate solid; no plate quantity/mass derived from weld detail alone');
  }else hold(c,'Unsupported physical definition for quantity derivation');
 }
 if(omitted)holds.push({reason:'Optional detail budget exceeded; exact canonical model remains available',omitted});
 return {schema:'steel-sections/declared-connection-quantity-v1',state:'PROVISIONAL_NOT_PROCUREMENT',densityKgM3,details,items,holds,omitted,summary:{detailCount:details.length,knownPlateCount:sum(items.filter(r=>r.kind==='PLATE'),'count'),knownPlateGrossVolumeM3:sum(items,'grossVolumeM3'),knownPlateMassKg:densityKgM3==null?null:sum(items,'massKg'),knownBoltCount:sum(items.filter(r=>r.kind==='BOLT'),'count'),knownEffectiveLineMm:sum(items,'lineLengthMm'),massCoverage:items.filter(r=>r.massKg!=null).length},limitations:'Only geometry from distinct current declared R22 physical paths. No inferred assemblies, net plate mass, bolt lengths/mass, actual deposited weld length, cut or procurement quantities. No combined steel mass shared with source drawing templates.'};
}
export function declaredConnectionCSV(report){
 return lines([['kind','member','end','port','part','source reference','part reference','count','dimensions mm','gross volume m3','declared mass estimate kg','effective line mm','grade / material basis','state','fit warnings'],
 ...report.items.map(r=>[r.kind,r.memberId,r.end,r.portId,r.part,r.reference,r.partReference,r.count,r.dimensionsMm??null,r.grossVolumeM3??null,r.massKg??null,r.lineLengthMm??null,r.grade??r.materialBasis,r.state,r.fitWarnings??null]),
 ...report.holds.map(r=>['HOLD',r.memberId,r.end,r.portId,null,r.reason,null,null,null,null,null,null,null,'HELD',null])]);
}

// A saved trench is a separate input snapshot, not a part of the frame. Gross
// physical slab and wall solids use top-of-base H; no duplicate junction volume.
// Explicit layer spacing supports reference length intensity only, not bar counts,
// laps, bends, anchorage or mass. No nominal density is invented.
export function trenchQuantity(snapshot){
 const g=snapshot?.geometry,s=snapshot?.shell;
 if(!g||![g.length_m,g.clear_width_m,g.wall_height_m,g.left_thickness_m,g.right_thickness_m,g.base_thickness_m].every(pos)||!ref(g.source))return null;
 const L=g.length_m,W=g.clear_width_m+g.left_thickness_m+g.right_thickness_m,H=g.wall_height_m;
 const regions=[['base',W,g.base_thickness_m],['left',H,g.left_thickness_m],['right',H,g.right_thickness_m]];
 const concrete=regions.map(([region,width,thickness])=>({kind:'TRENCH_CONCRETE',id:region,dimensionsM:[L,width,thickness],grossVolumeM3:L*width*thickness,reference:g.source,state:'SEPARATE_DECLARED_SHELL_GEOMETRY'}));
 const rebar=[],holds=[],r=s?.rc_combined;
 for(const [region,width,t] of regions)for(const direction of ['x','y'])for(const face of ['positive','negative']){
  const b=r?.reinforcement?.[direction]?.[face],keys=[b?.dia_mm,b?.spacing_mm,b?.centroid_depth_mm];
  if(!keys.every(pos)||b.centroid_depth_mm-b.dia_mm/2<0||b.centroid_depth_mm+b.dia_mm/2>t*1000||!ref(r?.reference)){holds.push({region,direction,face,reason:'Complete explicit four-layer diameter/spacing/centroid source unavailable or layer outside physical thickness'});continue}
  rebar.push({kind:'TRENCH_LAYER',id:region,direction,face,faceConvention:region==='base'?(face==='positive'?'TOP':'BOTTOM'):region==='left'?(face==='positive'?'OUTSIDE':'INSIDE'):(face==='positive'?'INSIDE':'OUTSIDE'),diameterMm:b.dia_mm,spacingMm:b.spacing_mm,centroidDepthMm:b.centroid_depth_mm,reference:r.reference,grossReferenceAreaM2:L*width,referenceLengthM:L*width*1000/b.spacing_mm,count:null,cutLengthM:null,massKg:null,state:'LAYOUT_INTENSITY_ONLY_NOT_BAR_SCHEDULE'});
 }
 return {schema:'steel-sections/trench-quantity-v1',status:'SEPARATE_INPUT_GEOMETRY_NOT_FRAME_CONCRETE',caseName:g.case_name,concrete,rebar,holds,summary:{grossConcreteM3:sum(concrete,'grossVolumeM3'),layoutReferenceLengthM:sum(rebar,'referenceLengthM'),explicitLayerRows:rebar.length},limitations:'Source declared physical dimensions; reference steel length = gross panel area / spacing, not bar count or cut length; cover/edge/pattern/end effects, bends, laps, development and mass held. No construction approval.'};
}
export function buildCivilQuantities(model){
 const concrete=[],rebar=[],holds=[],supports=arr(model.supports),fs=arr(model.foundations),ss=arr(model.sleepers);
 const duplicate=(rows,id)=>rows.filter(r=>r.id===id).length!==1;
 for(const p of fs){
  if(duplicate(fs,p.id)||![p.B_m,p.L_m,p.h_m].every(pos)||!point(p.center_xz_m,2)){holds.push({id:p.id,reason:'Foundation geometry/identity missing or duplicate'});continue}
  concrete.push({kind:'PAD',id:p.id,dimensionsM:[p.B_m,p.L_m,p.h_m],centerXZ_m:clone(p.center_xz_m),grossVolumeM3:p.B_m*p.L_m*p.h_m,reference:'Canonical foundation '+p.id,state:'GROSS_DECLARED_SOLID'});
  const ids=arr(p.support_ids),linked=ids.map(id=>supports.filter(s=>s.id===id&&s.foundation_id===p.id));
  if(ids.length&&unique(ids)&&linked.every(a=>a.length===1&&point(a[0].xyz_m,3))&&[p.pedestal_m,p.pedestal_h_m].every(pos)){
   const places=linked.map(a=>[a[0].xyz_m[0],a[0].xyz_m[2]]);
   const valid=places.every(q=>Math.abs(q[0]-p.center_xz_m[0])+p.pedestal_m/2<=p.B_m/2+1e-8&&Math.abs(q[1]-p.center_xz_m[1])+p.pedestal_m/2<=p.L_m/2+1e-8)&&places.every((q,i)=>places.slice(i+1).every(r=>Math.abs(q[0]-r[0])>=p.pedestal_m-1e-8||Math.abs(q[1]-r[1])>=p.pedestal_m-1e-8));
   if(valid)concrete.push({kind:'PEDESTALS',id:p.id,supportIds:ids,count:ids.length,dimensionsM:[p.pedestal_m,p.pedestal_m,p.pedestal_h_m],centresXZ_m:places,grossVolumeM3:ids.length*p.pedestal_m**2*p.pedestal_h_m,reference:'Explicit reciprocal supports and foundation plan geometry',state:'GROSS_DECLARED_SOLID'});
   else holds.push({id:p.id,reason:'Pedestal footprint outside pad or overlaps another pedestal; volume held'});
  }else holds.push({id:p.id,reason:'Pedestal count or reciprocal support binding missing; volume held'});
  const b=p.rebar_layout;
  for(const axis of ['x','z'])if(pos(b?.['bar_'+axis+'_mm'])&&pos(b?.['spacing_'+axis+'_mm'])){
   rebar.push({kind:'PAD_BOTTOM_LAYOUT',id:p.id,direction:axis,diameterMm:b['bar_'+axis+'_mm'],spacingMm:b['spacing_'+axis+'_mm'],referenceLengthM:p.B_m*p.L_m*1000/b['spacing_'+axis+'_mm'],reference:'Declared bottom mat, gross area / spacing',count:null,cutLengthM:null,massKg:null,state:'LAYOUT_INTENSITY_ONLY_NOT_BAR_SCHEDULE'});
  }else holds.push({id:p.id,reason:'Explicit pad bottom '+axis+' diameter and spacing unavailable'});
  for(const axis of ['x','z'])if(pos(b?.['top_bar_'+axis+'_mm'])&&pos(b?.['top_spacing_'+axis+'_mm'])){
   rebar.push({kind:'PAD_TOP_LAYOUT',id:p.id,direction:axis,diameterMm:b['top_bar_'+axis+'_mm'],spacingMm:b['top_spacing_'+axis+'_mm'],referenceLengthM:p.B_m*p.L_m*1000/b['top_spacing_'+axis+'_mm'],reference:'Declared top mat, gross area / spacing',count:null,cutLengthM:null,massKg:null,state:'LAYOUT_INTENSITY_ONLY_NOT_BAR_SCHEDULE'});
  }
  if(b?.starter_layout){const t=b.starter_layout;
    if([4,8,12].includes(t.count)&&[t.diameter_mm,t.cover_mm,t.link_mm].every(pos))rebar.push({kind:'PEDESTAL_STARTER_LAYOUT',id:p.id,diameterMm:t.diameter_mm,crossSectionBarCount:t.count,coverMm:t.cover_mm,linkMm:t.link_mm,count:null,cutLengthM:null,massKg:null,reference:'Explicit starter count per pedestal section, not total bar pieces',state:'CROSS_SECTION_COUNT_ONLY'});
    holds.push({id:p.id,reason:'Starter declaration retained; actual bar length, bends and development not available'});
  }
 }
 for(const s of ss){
  if(!['ground_winkler_rc','pedestal_rc'].includes(s.sleeper_type))continue;
  if(duplicate(ss,s.id)||!point(s.p1_xyz_m,3)||!point(s.p2_xyz_m,3)||![s.width_m,s.depth_m].every(pos)){holds.push({id:s.id,reason:'RC sleeper solid geometry not uniquely declared'});continue}
  const len=Math.hypot(...s.p1_xyz_m.map((x,i)=>x-s.p2_xyz_m[i]));
  if(!pos(len)){holds.push({id:s.id,reason:'RC sleeper length invalid'});continue}
  concrete.push({kind:'RC_SLEEPER',id:s.id,dimensionsM:[len,s.width_m,s.depth_m],p1XYZ_m:clone(s.p1_xyz_m),p2XYZ_m:clone(s.p2_xyz_m),grossVolumeM3:len*s.width_m*s.depth_m,reference:'Declared RC sleeper endpoints and section',state:'GROSS_DECLARED_SOLID'});
  if(s.rebar_layout){
   const b=s.rebar_layout,faces={...(b.faces??{})};if(!faces.bottom&&Object.hasOwn(b,'bar_mm')&&Object.hasOwn(b,'n_bars_tension'))faces.bottom={bar_mm:b.bar_mm,count:b.n_bars_tension};
   for(const face of ['bottom','top','side_positive','side_negative']){const f=faces[face];if(pos(f?.bar_mm)&&Number.isInteger(f.count)&&f.count>=0)rebar.push({kind:'SLEEPER_FACE_LAYOUT',id:s.id,face,diameterMm:f.bar_mm,crossSectionBarCount:f.count,coverMm:f.cover_mm??s.cover_mm??null,count:null,cutLengthM:null,massKg:null,reference:'Explicit bar count at section face; continuity and fabrication lengths not supplied',state:'CROSS_SECTION_COUNT_ONLY'});}
   holds.push({id:s.id,reason:'Sleeper reinforcement declaration retained; exact bar lengths / cut schedule held'});
  }
 }
 const trench=trenchQuantity(model.metadata?.trench_shell_review);
 return {schema:'steel-sections/civil-quantity-v1',state:'PROVISIONAL_NOT_PROCUREMENT',concrete,rebar,holds,trench,summary:{knownGrossFrameConcreteM3:sum(concrete,'grossVolumeM3'),knownFrameLayoutReferenceLengthM:sum(rebar,'referenceLengthM'),separateTrenchConcreteM3:trench?.summary.grossConcreteM3??null},limitations:'Known gross individual geometric volumes only, not net in-situ or procurement subtotal; overlap between separate components, waste, openings, stock, actual bar counts and reinforcement mass not established. Saved trench is separate, never added to frame quantities.'};
}
export function civilQuantityCSV(r){
 return lines([['kind','id','support IDs','direction','face','dimensions m','gross concrete m3','diameter mm','spacing mm','centroid depth mm','reference length m (area/spacing)','count','cross-section bar count','cut length m','mass kg','source','state'],
 ...[...r.concrete,...r.rebar,...(r.trench?.concrete??[]),...(r.trench?.rebar??[])].map(x=>[x.kind,x.id,x.supportIds,x.direction,x.face,x.dimensionsM,x.grossVolumeM3,x.diameterMm,x.spacingMm,x.centroidDepthMm,x.referenceLengthM,x.count,x.crossSectionBarCount,x.cutLengthM,x.massKg,x.reference,x.state]),
 ...[...r.holds,...(r.trench?.holds??[])].map(x=>['HOLD',x.id??x.region,null,x.direction,x.face,null,null,null,null,null,null,null,null,null,null,x.reason,'HELD'])]);
}
