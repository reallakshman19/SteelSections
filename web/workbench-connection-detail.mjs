// Geometry authoring and signed display only. Existing worker remains numerical authority.
import {jointMemberAxes,jointCapacityContext} from './workbench-joint-editor.mjs';
const fail=m=>{throw Error(m);};
const finite=Number.isFinite;
const vec=(x,n)=>Array.isArray(x)&&x.length===n&&x.every(finite);
const clean=x=>x===0?0:x;
const own=(o,k)=>Object.hasOwn(o||{},k);
const neg=a=>a.map(x=>-x);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const add=(a,b)=>a.map((v,i)=>v+b[i]);
const scale=(a,k)=>a.map(v=>v*k);
const num=(v,label)=>{
  if(typeof v==='string'&&/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/u.test(v.trim())){
    const raw=v.trim();v=Number(raw);if(v===0&&/[1-9]/u.test(raw.split(/[eE]/u)[0]))fail(label+' is too small to represent.');
  }
  if(typeof v!=='number'||!finite(v))fail(label+' must be an explicit finite number.');
  return clean(v);
};
const blank=v=>v==null||typeof v==='string'&&!v.trim();
const permutation={x:[0,1,2],y:[1,2,0],z:[2,0,1]};
export const FACE_ACTIONS=['Fn','Fu','Fv','Mn','Mu','Mv'];
export const GLOBAL_REACTION_KEYS=['Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm'];
export function parseFaceOffset(raw){
  const v=typeof raw==='string'?raw.split(','):raw;
  if(!Array.isArray(v)||v.length!==3)fail('Enter three explicit offsets n,u,v (mm).');
  return v.map((x,i)=>num(x,'Face offset '+['n','u','v'][i]));
}
export function connectionFaceBasis(model,memberId,end,plane,offset){
  const members=(model.members||[]).filter(m=>m.id===memberId);
  if(members.length!==1||!['i','j'].includes(end)||!own(permutation,plane))fail('Select exact member end and face normal.');
  const m=members[0],pid=m['n'+end+'_port'],ports=(model.joint_ports||[]).filter(p=>p.id===pid);
  if(ports.length!==1||!vec(ports[0].xyz_m,3))fail('Exact shared port geometry unavailable.');
  const p=ports[0],endXYZ=['x','y','z'].map(a=>m[a+end+'_m']);
  if(!vec(endXYZ,3)||Math.hypot(...endXYZ.map((v,i)=>v-p.xyz_m[i]))>1e-6)fail('Member end geometry does not match the selected port.');
  if((model.supports||[]).some(s=>s.port_id===pid)||(model.members||[]).filter(v=>v.ni_port===pid||v.nj_port===pid).length<2)fail('Select a non-baseplate internal joint.');
  const axes=jointMemberAxes(m);if(!axes)fail('Local axes unavailable or ambiguous; review member orientation.');
  const outward=end==='i'?[axes.x,axes.y,axes.z]:[neg(axes.x),axes.y,neg(axes.z)];
  const [n,u,v]=permutation[plane].map(i=>outward[i].map(clean)),off=parseFaceOffset(offset);
  const origin=add(p.xyz_m,add(scale(n,off[0]/1000),add(scale(u,off[1]/1000),scale(v,off[2]/1000))));
  if(!vec(origin,3))fail('Face origin is outside representable geometry.');
  return {member:m,port:p,end,plane,n,u,v,offset_nuv_mm:off,origin_xyz_m:origin};
}
/** Existing member-on-connection sign and moment transport from nodal actions.
 * Never pass an already-transformed face_actions vector here.
 */
export function signedFaceActions(localNodal,end,plane,offset){
  if(!vec(localNodal,12)||!['i','j'].includes(end)||!own(permutation,plane))fail('Current signed twelve-component member-end actions and exact face required.');
  const a=localNodal.slice(end==='i'?0:6,end==='i'?6:12).map((v,i)=>-v*(end==='j'&&i%3!==1?-1:1));
  const idx=permutation[plane],f=idx.map(i=>a[i]),m=idx.map(i=>a[i+3]),shift=cross(parseFaceOffset(offset).map(x=>x/1000),f);
  const out=[...f,...m.map((v,i)=>v-shift[i])].map(clean);if(!vec(out,6))fail('Face action transport exceeds finite range.');return out;
}
export function parsePlateOutline(raw,source=''){
  if(raw==null||Array.isArray(raw)&&raw.every(blank)){
    if(String(source||'').trim())fail('A documented plate outline needs all four edges.');
    return null;
  }
  if(!Array.isArray(raw)||raw.length!==4||raw.some(blank))fail('Supply all four plate edges, or leave all blank.');
  const b=raw.map((x,i)=>num(x,['u minimum','u maximum','v minimum','v maximum'][i]));
  if(!(b[0]<b[1]&&b[2]<b[3])||!finite(b[1]-b[0])||!finite(b[3]-b[2]))fail('Plate edges must be strictly ordered and finite in local u/v.');
  if(!String(source||'').trim())fail('Enter the documented plate outline reference.');
  return {bounds:b,reference:String(source).trim()};
}
export function validateEffectiveGeometry(rows,type,outline=null){
  if(!['weld','bolt'].includes(type)||!Array.isArray(rows)||!rows.length||rows.length>200)fail('Enter 1–200 actual weld lines or bolt centres.');
  const count=type==='weld'?4:2,seen=new Set();
  return rows.map((r,i)=>{
    if(!Array.isArray(r)||r.length!==count)fail('Invalid geometry row '+(i+1)+'.');
    const a=r.map((v,j)=>num(v,'Geometry row '+(i+1)+' value '+(j+1)));
    const points=type==='weld'?[a.slice(0,2),a.slice(2)]:[a];
    if(type==='weld'){const length=Math.hypot(a[2]-a[0],a[3]-a[1]);if(length<=1e-9)fail('Zero-length effective weld line at row '+(i+1)+'.');if(!finite(length))fail('Effective weld length outside finite range at row '+(i+1)+'.');}
    const key=JSON.stringify(points.map(p=>p.join(',')).sort());if(seen.has(key))fail('Duplicate effective geometry at row '+(i+1)+'.');seen.add(key);
    if(outline&&points.some(([u,v])=>u<outline.bounds[0]||u>outline.bounds[1]||v<outline.bounds[2]||v>outline.bounds[3]))fail('Effective geometry outside documented plate outline at row '+(i+1)+'.');
    return a;
  });
}
export function existingBoltCentres(B,L,edge,count){
  [B,L,edge,count]=[B,L,edge,count].map((v,i)=>num(v,['Plate B','Plate L','Anchor edge','Bolt count'][i]));
  if(![4,6].includes(count)||edge<=0||B-2*edge<=0||L-2*edge<=0)fail('Existing rectangular anchor pattern requires 4 or 6 centres and positive pitches.');
  const x=B/2-edge,y=L/2-edge;
  return (count===4?[-y,y]:[-y,0,y]).flatMap(v=>[[-x,v],[x,v]]);
}
export function baseplateHost(model,support){
  const m=(model.members||[]).filter(m=>['column','post','hanger'].includes(m.role)&&(m.ni_port===support.port_id||m.nj_port===support.port_id));
  return m.length===1?m[0]:null;
}
/** Signed existing BS plate coordinate directions; the force origin is the support port. */
export function baseplateAxes(orientation,rotated90=false,roll=0){
  if(orientation==='ceiling_hanger')orientation='overhead_hanger';
  if(!finite(roll)||!['floor_post','wall_bracket','overhead_hanger'].includes(orientation)||roll&&rotated90&&orientation!=='wall_bracket')fail('Unsupported or conflicting plate axes.');
  let [x,y,n]=orientation==='wall_bracket'?[[0,0,-1],[0,1,0],[1,0,0]]:
    orientation==='overhead_hanger'?[[0,0,1],[-1,0,0],[0,-1,0]]:[[0,0,1],[1,0,0],[0,1,0]];
  if(rotated90&&orientation!=='wall_bracket')[x,y]=[y,neg(x)];
  if(roll){const angle=roll*Math.PI/180*(orientation==='overhead_hanger'?-1:1),c=Math.cos(angle),s=Math.sin(angle);[x,y]=[add(scale(x,c),scale(y,s)),add(scale(x,-s),scale(y,c))];}
  return {x:x.map(clean),y:y.map(clean),n:n.map(clean)};
}
/** Existing BS plate reaction basis (reaction on structure), not a resistance calculation. */
export function signedBaseplateReaction(reaction,orientation,rotated90=false,roll=0){
  const a=GLOBAL_REACTION_KEYS.map(k=>reaction?.[k]);if(!a.every(finite))fail('All six signed support reaction components required.');
  if(orientation==='ceiling_hanger')orientation='overhead_hanger';
  if(!finite(roll)||!['floor_post','wall_bracket','overhead_hanger'].includes(orientation)||roll&&rotated90&&orientation!=='wall_bracket')fail('Unsupported or conflicting plate axes.');
  const [fx,fy,fz,mx,my,mz]=a;let vx,vy,t,ma,mb,normal;
  if(orientation==='wall_bracket'){[normal,vx,vy,t,ma,mb]=[fx,-fz,fy,mx,-mz,my];}
  else if(orientation==='overhead_hanger'){[normal,vx,vy,t,ma,mb]=[-fy,fz,-fx,-my,mz,-mx];}
  else [normal,vx,vy,t,ma,mb]=[fy,fz,fx,my,mz,mx];
  if(rotated90&&orientation!=='wall_bracket'){[vx,vy]=[vy,-vx];[ma,mb]=[mb,-ma];}
  if(roll){const angle=roll*Math.PI/180*(orientation==='overhead_hanger'?-1:1),c=Math.cos(angle),s=Math.sin(angle);[vx,vy]=[c*vx+s*vy,-s*vx+c*vy];[ma,mb]=[c*ma+s*mb,-s*ma+c*mb];}
  const out={normal_signed_kn:normal,Vx_signed_kn:vx,Vy_signed_kn:vy,T_signed_knm:t,first_x_knm:-mb,first_y_knm:ma};
  return Object.fromEntries(Object.entries(out).map(([k,v])=>[k,clean(v)]));
}
const layoutKeys=['plate_B_mm','plate_L_mm','plate_t_mm','n_bolts','edge_dist_mm','bolt_dia','bolt_grade'];
const numericKeys=layoutKeys.slice(0,5);
export function planBaseplateDetail(model,supportId,fields){
  const matches=(model.supports||[]).filter(s=>s.id===supportId);if(matches.length!==1)fail('Choose one exact support.');
  if(Object.keys(fields).some(k=>![...layoutKeys,'detail_reference'].includes(k)))fail('Unsupported baseplate geometry field.');
  const support=matches[0],bp={...(support.baseplate||{})};
  for(const key of layoutKeys)if(own(fields,key)){
    const raw=fields[key];if(blank(raw)){delete bp[key];continue;}
    if(numericKeys.includes(key)){const v=num(raw,key);if(v<=0)fail(key+' must be positive.');bp[key]=v;}
    else bp[key]=String(raw);
  }
  if(own(fields,'detail_reference')){if(blank(fields.detail_reference))delete bp.detail_reference;else bp.detail_reference=String(fields.detail_reference).trim();}
  for(const k of layoutKeys.slice(0,3))if(!finite(bp[k])||bp[k]<=0)fail('Enter explicit plate B, L and thickness.');
  if(bp.bolt_dia!=null&&!['M16','M20','M24','M30'].includes(bp.bolt_dia))fail('Choose an existing supported bolt diameter.');
  if(bp.bolt_grade!=null&&!['4.6','8.8'].includes(bp.bolt_grade))fail('Choose an existing supported bolt grade.');
  if(bp.n_bolts!=null&&![4,6].includes(bp.n_bolts))fail('Existing model allows 4 or 6 bolt centres.');
  if(bp.edge_dist_mm!=null&&(!finite(bp.edge_dist_mm)||bp.edge_dist_mm<=0||Math.min(bp.plate_B_mm,bp.plate_L_mm)<=2*bp.edge_dist_mm))fail('Anchor edge must leave positive plate pitches.');
  const missing=layoutKeys.filter(k=>bp[k]==null);
  const centres=bp.n_bolts!=null&&bp.edge_dist_mm!=null?existingBoltCentres(bp.plate_B_mm,bp.plate_L_mm,bp.edge_dist_mm,bp.n_bolts):null;
  const next=structuredClone(model);next.supports.find(s=>s.id===supportId).baseplate=bp;
  return {model:next,baseplate:bp,missing,centres};
}

const NS='http://www.w3.org/2000/svg';
const dom=(doc,tag,text,cls)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
const el=(doc,tag,attrs={},text)=>{const e=doc.createElementNS(NS,tag);for(const [k,v]of Object.entries(attrs))e.setAttribute(k,String(v));if(text!==undefined)e.textContent=text;return e;};
const fmt=x=>finite(x)?String(Number(x.toPrecision(7))):'Not reported';
function dataTable(doc,head,rows){
  const table=dom(doc,'table',undefined,'wb-connection-detail-table'),header=table.createTHead().insertRow();
  for(const h of head){const td=dom(doc,'th',h);td.scope='col';header.append(td);}
  const body=table.createTBody();for(const row of rows){const tr=body.insertRow();for(const v of row)tr.insertCell().textContent=v;}
  return table;
}
const selectOf=(doc,label,opts,value)=>{const sel=dom(doc,'select');sel.setAttribute('aria-label',label);for(const [v,t]of opts){const o=dom(doc,'option',t);o.value=v;sel.append(o);}sel.value=value;return sel;};

/** Local u-v geometry sketch. Pointer gestures update only draft rows. */
export function mountFaceGeometryCanvas(host,{type,onRows=()=>{},getOutline=()=>null,onStatus=()=>{},onSelection=()=>{}}){
  const doc=host.ownerDocument,svg=el(doc,'svg',{viewBox:'0 0 420 300',width:'100%',height:300,role:'group','aria-label':'Editable local face geometry in millimetres','data-face-canvas':'true'});
  svg.style.touchAction='none';
  const controls=dom(doc,'div',undefined,'wb-face-tools'),mode=selectOf(doc,'Face geometry gesture',[['move','Move existing handle'],[type==='weld'?'weld':'bolt',type==='weld'?'Draw weld line (two clicks)':'Place bolt centre']],'move');
  const snap=selectOf(doc,'Graphical snap (mm)',[['0.1','0.1 mm'],['1','1 mm'],['5','5 mm'],['10','10 mm']],'1');
  const extent=selectOf(doc,'Face view extent',[['0','Fit geometry'],['100','View ±100 mm'],['250','View ±250 mm'],['500','View ±500 mm'],['1000','View ±1000 mm']],'0');
  const hint=dom(doc,'p','Drag a centre or weld endpoint; use the exact numeric rows below. Graphical placement snaps to the selected increment. Draft only.','muted'),status=dom(doc,'p','', 'muted');status.setAttribute('role','status');
  for(const [label,select]of [["Gesture",mode],["Snap",snap],["Viewport",extent]]){const l=dom(doc,"label",label);l.append(select);controls.append(l);}host.replaceChildren(controls,svg,hint,status);
  let rows=[],pending=null,drag=null,activeRow=null,scalePx=1,origin=[210,146];
  const say=t=>{status.textContent=t;onStatus(t);};
  function validRows(){
    const c=type==='weld'?4:2;return rows.map((r,index)=>({index,r:r.map(Number),ok:r.length===c&&r.every(v=>!blank(v)&&finite(Number(v)))})).filter(r=>r.ok);
  }
  const P=([u,v])=>[origin[0]+u*scalePx,origin[1]-v*scalePx];
  function point(ev){
    const p=svg.createSVGPoint();p.x=ev.clientX;p.y=ev.clientY;
    const m=svg.getScreenCTM();if(!m)return null;const q=p.matrixTransform(m.inverse()),step=Number(snap.value);
    const round=x=>clean(Number((Math.round(x/step)*step).toFixed(8)));
    return [round((q.x-origin[0])/scalePx),round((origin[1]-q.y)/scalePx)];
  }
  function render(){
    svg.replaceChildren();let outline=null;
    try{outline=getOutline();}catch(e){status.textContent=e.message||String(e);}
    const valid=validRows(),coords=valid.flatMap(x=>type==='weld'?[x.r.slice(0,2),x.r.slice(2)]:[x.r]);
    if(outline)coords.push([outline.bounds[0],outline.bounds[2]],[outline.bounds[1],outline.bounds[3]]);
    const halfU=Math.max(25,Number(extent.value),...coords.map(c=>Math.abs(c[0]))),halfV=Math.max(25,Number(extent.value),...coords.map(c=>Math.abs(c[1])));
    // Keep the face origin visible. Stable gesture transform until pointer-up.
    scalePx=Math.min(170/halfU,113/halfV);
    svg.append(el(doc,'rect',{x:1,y:1,width:418,height:298,rx:5,fill:'#f8fbfe',stroke:'#c4d5e6'}));
    if(outline){
      const [umin,umax,vmin,vmax]=outline.bounds,[x,y]=P([umin,vmax]),[xx,yy]=P([umax,vmin]);
      svg.append(el(doc,'rect',{x,y,width:xx-x,height:yy-y,fill:'#e3edf5',stroke:'#486480','stroke-width':1.5,'data-declared-plate-outline':'true'}),
        el(doc,'text',{x:(x+xx)/2,y:y-5,'font-size':10,fill:'#304d68','text-anchor':'middle'},'u span '+fmt(umax-umin)+' mm'),
        el(doc,'text',{x:xx-3,y:yy+13,'font-size':10,fill:'#304d68','text-anchor':'end'},'v span '+fmt(vmax-vmin)+' mm'));
    }
    svg.append(el(doc,'line',{x1:18,y1:origin[1],x2:400,y2:origin[1],stroke:'#91a4b7','stroke-dasharray':'4 4'}),
      el(doc,'line',{x1:origin[0],y1:18,x2:origin[0],y2:271,stroke:'#91a4b7','stroke-dasharray':'4 4'}),
      el(doc,'text',{x:392,y:origin[1]-7,'font-size':10,fill:'#304d68'},'+u'),
      el(doc,'text',{x:origin[0]+8,y:11,'font-size':10,fill:'#304d68'},'+v'),
      el(doc,'circle',{cx:origin[0],cy:origin[1],r:3,fill:'#a34816'}),
      el(doc,'text',{x:origin[0]+5,y:origin[1]+13,'font-size':10,fill:'#7e3f16'},'Face force origin (0,0)'));
    const ordered=[...valid].sort((a,b)=>Number(a.index===activeRow)-Number(b.index===activeRow)),labels=new Map();
    for(const {index,r}of ordered){
      const pts=type==='weld'?[r.slice(0,2),r.slice(2)]:[r],xy=pts.map(P);
      if(type==='weld')svg.append(el(doc,'line',{x1:xy[0][0],y1:xy[0][1],x2:xy[1][0],y2:xy[1][1],stroke:index===activeRow?'#e58b18':'#205d91','stroke-width':index===activeRow?5:4,'stroke-linecap':'round','data-weld-line':index}));
      for(const [k,[x,y]]of xy.entries()){
        const mark=el(doc,'circle',{cx:x,cy:y,r:type==='bolt'?5:4.5,fill:type==='bolt'?'#205d91':'#fff',stroke:index===activeRow?'#e58b18':'#205d91','stroke-width':index===activeRow?3:2,tabindex:0,role:'button','aria-label':type==='bolt'?'Move bolt '+(index+1):'Move weld '+(index+1)+' endpoint '+(k+1),'data-geometry-handle':index+':'+k});
        mark.append(el(doc,'title',{},pts[k].join(', ')+' mm'));svg.append(mark);
        mark.onpointerdown=ev=>{if(mode.value!=='move')return;ev.preventDefault();ev.stopPropagation();
          const shared=valid.flatMap(x=>type==='weld'?[x.r.slice(0,2),x.r.slice(2)]:[x.r]).filter(q=>q[0]===pts[k][0]&&q[1]===pts[k][1]).length>1;
          if(shared&&activeRow!==index){say('Overlapping handles: select the exact geometry row below before moving a shared coordinate.');return;}
          activeRow=index;onSelection(index);drag={index,k,id:ev.pointerId,start:[ev.clientX,ev.clientY],point:pts[k]};svg.setPointerCapture(ev.pointerId);};
        mark.onkeydown=e=>{
          if(mode.value!=='move'||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();
          const step=Number(snap.value),a=[...pts[k]];a[e.key==='ArrowLeft'||e.key==='ArrowRight'?0:1]+=step*(['ArrowRight','ArrowUp'].includes(e.key)?1:-1);
          activeRow=index;onSelection(index);const next=rows.map(r=>[...r]);next[index].splice(k*2,2,...a.map(v=>Number(v.toFixed(8))));onRows(next);say('Draft handle moved; review before applying.');
        };
        const labelKey=pts[k].join(',');
        if(!labels.has(labelKey))labels.set(labelKey,{x,y,names:[]});
        const label=labels.get(labelKey);label.names.push((index+1)+(type==='weld'?(k?'b':'a'):''));
      }
    }
    for(const {x,y,names}of labels.values()){const label=el(doc,'text',{x:x+7,y:y-6,'font-size':10,fill:'#153953','pointer-events':'none'},names.slice(0,3).join('/')+(names.length>3?' +'+(names.length-3):''));label.append(el(doc,'title',{},names.join(', ')));svg.append(label);}
    if(pending){const [x,y]=P(pending);svg.append(el(doc,'circle',{cx:x,cy:y,r:5,fill:'#edb24b',stroke:'#805010'}));}
    svg.append(el(doc,'text',{x:12,y:289,'font-size':10,fill:'#50677b'},outline?'Documented outline only — no edge/capacity check':'No plate outline declared; effective geometry only'));
  }
  svg.onpointermove=e=>{if(!drag||drag.id!==e.pointerId)return;const p=point(e);if(p){status.textContent='Draft handle → '+p.join(', ')+' mm';const xy=P(p),handle=svg.querySelector('[data-geometry-handle="'+drag.index+':'+drag.k+'"]');handle?.setAttribute('cx',xy[0]);handle?.setAttribute('cy',xy[1]);if(type==='weld'){const line=svg.querySelector('[data-weld-line="'+drag.index+'"]');line?.setAttribute(drag.k?'x2':'x1',xy[0]);line?.setAttribute(drag.k?'y2':'y1',xy[1]);}}};
  svg.onpointerup=e=>{if(!drag||drag.id!==e.pointerId)return;const d=drag;drag=null;svg.releasePointerCapture(e.pointerId);if(Math.hypot(e.clientX-d.start[0],e.clientY-d.start[1])<2){render();return;}const p=point(e);if(!p)return;const next=rows.map(r=>[...r]);next[d.index].splice(d.k*2,2,...p);onRows(next);say('Draft handle moved to '+p.join(', ')+' mm; review before applying.');};
  svg.onpointercancel=()=>{drag=null;render();};
  svg.onclick=e=>{
    if(mode.value==='move')return;const p=point(e);if(!p)return;
    if(type==='weld'&&!pending){pending=p;render();say('First endpoint staged; click second endpoint.');return;}
    if(rows.length>=200){say('At most 200 actual geometry rows.');pending=null;render();return;}
    if(type==='weld'&&Math.hypot(p[0]-pending[0],p[1]-pending[1])<=1e-9){say('Choose a distinct second weld endpoint.');return;}
    const r=type==='weld'?[...pending,...p]:p;pending=null;onRows([...rows,r]);say('Draft geometry added at explicit snapped coordinates; review actual detail.');
  };
  mode.onchange=()=>{pending=null;render();};snap.onchange=()=>{pending=null;render();};extent.onchange=()=>{pending=null;render();};
  return {setRows(value){rows=value.map(r=>[...r]);if(activeRow!=null&&activeRow>=rows.length){activeRow=null;}status.textContent="";onSelection(activeRow);render();},selectRow(index){activeRow=Number.isInteger(index)&&index>=0&&index<rows.length?index:null;onSelection(activeRow);render();if(activeRow!==null)say('Exact geometry row '+(activeRow+1)+' selected; shared endpoints move only on this row.');},redraw:render};
}

export function renderFaceDemand(host,{model,result,memberId,end,plane,offset,dirty=false,draftReference='',selectedCase='',onCase=()=>{}}){
  const doc=host.ownerDocument;host.replaceChildren();
  const card=dom(doc,'section',undefined,'wb-connection-demand');card.append(dom(doc,'h4','Selected face · signed demand and origin'));host.append(card);
  let basis;
  try{basis=connectionFaceBasis(model,memberId,end,plane,offset);}
  catch(e){card.append(dom(doc,'p',e.message||String(e)),dom(doc,'p','Physical assessment: NOT_EVALUATED for this unconfirmed face.'));return;}
  card.append(dom(doc,'p',basis.member.id+' / '+basis.end+' · port '+basis.port.id+' · face '+plane+' · '+basis.member.section+' · '+model.code_basis+' / '+model.grade),
    dom(doc,'p','Member-on-connection origin XYZ '+basis.origin_xyz_m.map(fmt).join(', ')+' m · offset (n,u,v) '+basis.offset_nuv_mm.join(', ')+' mm.'));
  card.append(dataTable(doc,['Outward face axis','Global X','Global Y','Global Z'],[['+n',...basis.n.map(fmt)],['+u',...basis.u.map(fmt)],['+v',...basis.v.map(fmt)]]));
  const state=dirty?{status:'NOT_EVALUATED',freshness:'DRAFT_UNEVALUATED',source:draftReference||null,reason:'Draft geometry/datum/resistance is not a current component assessment.'}:jointCapacityContext(model,basis.port.id,basis.member,end,result);
  const st=dom(doc,'strong','Physical capacity: '+state.status+' · '+state.freshness.replaceAll('_',' '));st.dataset.faceCapacity=state.status;st.dataset.faceFreshness=state.freshness;
  card.append(st,dom(doc,'p','Source: '+(state.source||'Not supplied')),dom(doc,'p',state.reason));
  const cases=Object.entries(result?.member_local_end_actions||{}).filter(([,v])=>vec(v?.[memberId],12)).map(([k])=>k);
  if(!cases.length){card.append(dom(doc,'p','No current returned signed member-end actions; solve the current analytical model.'));return;}
  const selected=cases.includes(selectedCase)?selectedCase:cases[0];
  const combo=selectOf(doc,'Face demand case',cases.map(k=>[k,(own(result.combination_factors?.ULS,k)?'ULS ':own(result.combination_factors?.SLS,k)?'SLS ':'')+k]),selected);
  const label=dom(doc,'label','Named concurrent case');label.append(combo);card.append(label);
  const values=dom(doc,'div');card.append(values);
  function update(){
    values.replaceChildren();
    try{
      const a=signedFaceActions(result.member_local_end_actions[combo.value][memberId],end,plane,basis.offset_nuv_mm),table=dataTable(doc,FACE_ACTIONS.map((k,i)=>k+(i<3?' (kN)':' (kN·m)')),[a.map(fmt)]);
      table.dataset.faceDemandVector='true';for(const [i,td] of Array.from(table.tBodies[0].rows[0].cells).entries())td.dataset.signedValue=String(a[i]);
      values.append(table,dom(doc,'p',(dirty?'Current frame action transformed to draft face; not evaluated resistance. ':'Current frame action transformed at the declared face. ')+'Local member nodal sign reversed once, j outward basis and M − r×F once. No envelope maxima combined.','muted'));
      if(!dirty){
        const record=(result.component_design?.joint_connections?.checks||[]).find(r=>r.member_id===memberId&&r.end===end&&r.port_id===basis.port.id);
        const c=record?.cases?.[combo.value];
        if(c?.face_actions&&vec(c.face_actions,6)){
          const matches=c.face_actions.every((v,i)=>Math.abs(v-a[i])<=1e-7*Math.max(1,Math.abs(v)));
          const t=dom(doc,'p',matches?'Matches the current worker face-action receipt. Component: '+c.status+(finite(c.ur)?' · reported UR '+fmt(c.ur):''):'Face vector does not match current component receipt; review binding.');
          t.dataset.faceReceiptMatch=String(matches);values.append(t);
        }else values.append(dom(doc,'p','No evaluated component receipt for this exact named case.'));
      }
    }catch(e){values.append(dom(doc,'p',e.message||String(e)));}
  }
  combo.onchange=()=>{onCase(combo.value);update();};onCase(selected);update();
}
function baseplateDrawing(doc,bp,centres){
  const B=bp.plate_B_mm,L=bp.plate_L_mm,t=bp.plate_t_mm;
  if(![B,L,t].every(x=>finite(x)&&x>0))return dom(doc,'p','Plate outline not declared: enter positive B, L and thickness to preview.');
  const svg=el(doc,'svg',{viewBox:'0 0 420 290',width:'100%',height:290,role:'img','aria-label':'Declared rectangular baseplate and supported parametric anchor layout','data-baseplate-svg':'true'});
  const k=Math.min(310/B,180/L),x=210-B*k/2,y=115-L*k/2,w=B*k,h=L*k;
  svg.append(el(doc,'rect',{x,y,width:w,height:h,fill:'#e5edf5',stroke:'#486480','stroke-width':2,'data-baseplate-outline':'true'}),
    el(doc,'line',{x1:x,y1:115,x2:x+w,y2:115,stroke:'#91a4b7','stroke-dasharray':'4 4'}),
    el(doc,'line',{x1:210,y1:y,x2:210,y2:y+h,stroke:'#91a4b7','stroke-dasharray':'4 4'}),
    el(doc,'circle',{cx:210,cy:115,r:3,fill:'#a34816'}),el(doc,'text',{x:215,y:130,'font-size':10,fill:'#7e3f16'},'Support force origin'),
    el(doc,'text',{x:x+w-15,y:108,'font-size':10,fill:'#304d68'},'+x'),el(doc,'text',{x:217,y:y+13,'font-size':10,fill:'#304d68'},'+y'),
    el(doc,'text',{x:210,y:y-6,'font-size':12,'text-anchor':'middle',fill:'#304d68'},'B '+fmt(B)+' mm'),
    el(doc,'text',{x:350,y:115,'font-size':12,fill:'#304d68'},'L '+fmt(L)+' mm'));
  if(centres)for(const [i,[bx,by]]of centres.entries()){
    const cx=210+bx*k,cy=115-by*k;
    const bolt=el(doc,'circle',{cx,cy,r:5,fill:'#205d91',stroke:'#fff','data-baseplate-anchor':i,'data-anchor-xy':JSON.stringify([bx,by])});bolt.append(el(doc,'title',{},'Anchor '+(i+1)+' · '+bx+', '+by+' mm'));svg.append(bolt,el(doc,'text',{x:cx+7,y:cy-7,'font-size':10,fill:'#153953'},String(i+1)));
  }
  svg.append(el(doc,'text',{x:12,y:235,'font-size':11,fill:'#304d68'},centres?'Existing supported rectangular pitch; centres from explicit count/edge':'Anchor centres not declared; no assumed layout'),
    el(doc,'rect',{x:80,y:251,width:260,height:Math.max(4,Math.min(t*k,18)),fill:'#b8cbdc',stroke:'#486480'}),
    el(doc,'text',{x:12,y:266,'font-size':11,fill:'#304d68'},'t '+fmt(t)+' mm'),el(doc,'text',{x:110,y:284,'font-size':10,fill:'#50677b'},'Section strip · thickness labelled; no pressure distribution'));
  return svg;
}
export function renderBaseplateDetail(host,{model,supportId,result=null,getModel=()=>model,onCommit=()=>{},onStatus=()=>{},onHost=()=>{}}){
  const doc=host.ownerDocument,sp=(model.supports||[]).find(s=>s.id===supportId);host.replaceChildren();if(!sp)return;
  const base=sp.baseplate||{},member=baseplateHost(model,sp),card=dom(doc,'section',undefined,'wb-baseplate-detail');
  card.append(dom(doc,'h4','Graphical baseplate · '+sp.id),dom(doc,'p','Exact support port '+sp.port_id+' · '+sp.orientation+' · '+model.code_basis+' / '+model.grade),
    dom(doc,'p','Attached host: '+(member?member.id+' · '+member.section:'No unique column/post/hanger identified. No assumed host.')));
  const button=(label,fn)=>{const b=dom(doc,'button',label,'secondary');b.type='button';b.onclick=fn;return b;};
  if(member)card.append(button('Inspect attached steel member',()=>onHost(member.id)));
  const form=dom(doc,'div',undefined,'wb-baseplate-fields'),fields={};
  const preview=dom(doc,'div'),status=dom(doc,'p','', 'wb-bulk-load-status');status.setAttribute('role','status');
  const say=t=>{status.textContent=t;onStatus(t);};
  const initial={};let staged=null,stagedKey=null,dirty=false,stagedChanged=false;
  const geometry=dom(doc,'div'),demand=dom(doc,'div'),review=dom(doc,'div');
  const guard=fn=>()=>{try{fn();}catch(e){say(e.message||String(e));}};
  function field(key,label,choices=null){
    const available=choices&&base[key]!=null&&!choices.some(([v])=>v===String(base[key]))?[...choices,[String(base[key]),String(base[key])+' (existing unsupported)']]:choices;
    const wrap=dom(doc,'label',label),input=available?selectOf(doc,label,[['','Not declared'],...available],base[key]==null?'':String(base[key])):dom(doc,'input');
    if(!choices){input.type=key==='detail_reference'?'text':'number';if(input.type==='number')input.step='any';input.value=base[key]==null?'':String(base[key]);input.setAttribute('aria-label',label);}
    fields[key]=input;initial[key]=input.value;wrap.append(input);form.append(wrap);
    input.oninput=input.onchange=()=>invalidate();
  }
  field('plate_B_mm','Baseplate width B (mm)');field('plate_L_mm','Baseplate length L (mm)');field('plate_t_mm','Baseplate thickness t (mm)');
  field('n_bolts','Anchor count',[['4','4 centres'],['6','6 centres']]);field('edge_dist_mm','Anchor edge (mm)');
  field('bolt_dia','Anchor diameter',['M16','M20','M24','M30'].map(v=>[v,v]));field('bolt_grade','Anchor grade',['4.6','8.8'].map(v=>[v,v]));field('detail_reference','Documented baseplate detail reference');
  const gather=()=>Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value]));
  const draftPlate=()=>{const bp={...base};for(const [k,v]of Object.entries(gather())){if(blank(v))delete bp[k];else bp[k]=numericKeys.includes(k)?Number(v):v;}return bp;};
  const apply=button('Apply reviewed baseplate detail',guard(()=>{
    if(!staged||getModel()!==model||JSON.stringify(gather())!==stagedKey||!confirmed.checked)fail('Model or detail changed; preview and confirm again.');
    if(onCommit(staged.model,'baseplate_detail_reviewed')===false)fail('Model did not accept baseplate detail.');
    say('Baseplate detail saved. Re-run analysis. Existing resistance method and structural DOFs unchanged.');
  }));apply.disabled=true;
  const confirmed=dom(doc,'input');confirmed.type='checkbox';confirmed.setAttribute('aria-label','Confirm actual baseplate detail');confirmed.onchange=()=>apply.disabled=!staged||!stagedChanged||!confirmed.checked;
  const confirmLabel=dom(doc,'label',' I confirm actual plate dimensions, any declared anchor pattern and documented reference; no new resistance is inferred.','wb-baseplate-confirm');confirmLabel.prepend(confirmed);
  const stage=button('Preview baseplate detail',guard(()=>{
    if(getModel()!==model)fail('Model changed; reselect this support.');
    staged=planBaseplateDetail(model,supportId,gather());stagedChanged=JSON.stringify(staged.baseplate)!==JSON.stringify(base);stagedKey=JSON.stringify(gather());confirmed.checked=false;apply.disabled=true;
    review.replaceChildren(dom(doc,'p',staged.missing.length?'Unspecified declared layout fields: '+staged.missing.join(', ')+'. Existing solver defaults are not confirmed detail.':'All supported parametric layout fields explicitly entered.'),
      dom(doc,'p','Preview only; apply in one undoable operation. Arbitrary anchor positions are not supported by the existing solver.'));
    say(stagedChanged?'Baseplate preview ready; confirm actual geometry before applying.':'No baseplate geometry changes.');
  }));
  const combos=result?.reactions?.[sp.port_id]?.ULS_combos||{},options=Object.keys(combos);
  const select=selectOf(doc,'Baseplate demand ULS case',options.map(k=>[k,k]),options[0]||'');
  function drawDemand(){
    demand.replaceChildren(dom(doc,'h4','Named current support reaction'));
    if(dirty)demand.append(dom(doc,'p','Draft detail: NOT_EVALUATED; current frame reaction below belongs to the unchanged solved frame, not a new plate assessment.'));
    const actual=result?.component_design?.connections?.[sp.id];
    const declaredMissing=layoutKeys.filter(k=>base[k]==null);
    const st=dom(doc,'strong','Physical assessment: '+(dirty||!actual?'NOT_EVALUATED':actual.status)+' · '+(dirty?'DRAFT_UNEVALUATED':actual?'CURRENT SCREEN':'NO CURRENT RESULT'));
    st.dataset.baseplateCapacity=dirty||!actual?'NOT_EVALUATED':actual.status;demand.append(st);
    if(declaredMissing.length)demand.append(dom(doc,'p','Actual detail unconfirmed: '+declaredMissing.join(', ')+'. Legacy screen may use existing defaults; these are not declared geometry.'));
    if(model.code_basis!=='BS5950_BS8110_LEGACY')demand.append(dom(doc,'p','EC3 existing compression-only screen does not evaluate anchor or weld resistance; anchor layout is documentation only.'));
    if(actual?.reason)demand.append(dom(doc,'p',actual.reason));
    if(!options.length){demand.append(dom(doc,'p','No current named ULS reaction for this exact support port. Solve the current model.'));return;}
    const lab=dom(doc,'label','Current ULS case');lab.append(select);demand.append(lab);
    const reaction=combos[select.value],raw=GLOBAL_REACTION_KEYS.map(k=>reaction?.[k]);
    if(raw.every(finite)){
      const tab=dataTable(doc,['Fx (kN)','Fy (kN)','Fz (kN)','Mx (kN·m)','My (kN·m)','Mz (kN·m)'],[raw.map(fmt)]);
      tab.dataset.baseplateGlobalReaction='true';Array.from(tab.tBodies[0].rows[0].cells).forEach((td,i)=>td.dataset.signedValue=String(raw[i]));
      demand.append(dom(doc,'p','Global support-on-structure reaction at port XYZ '+sp.xyz_m?.join(', ')+' m.'),tab);
      if(model.code_basis==='BS5950_BS8110_LEGACY'&&member){
        try{const axes=baseplateAxes(sp.orientation,Boolean(member.rotated_90),member.rotation_deg??0),p=signedBaseplateReaction(reaction,sp.orientation,Boolean(member.rotated_90),member.rotation_deg??0);
          const tb=dataTable(doc,['N comp+ (kN)','Vx (kN)','Vy (kN)','First x (kN·m)','First y (kN·m)','T (kN·m)'],[[p.normal_signed_kn,p.Vx_signed_kn,p.Vy_signed_kn,p.first_x_knm,p.first_y_knm,p.T_signed_knm].map(fmt)]);
          tb.dataset.baseplateLocalReaction='true';demand.append(dom(doc,'p','Existing BS signed plate basis (global XYZ direction cosines); not new resistance.'),dataTable(doc,['Plate axis','Global X','Global Y','Global Z'],[['+x (B)',...axes.x.map(fmt)],['+y (L)',...axes.y.map(fmt)],['+n',...axes.n.map(fmt)]]),tb);
        }catch(e){demand.append(dom(doc,'p',e.message||String(e)));}
      }
      if(!dirty&&actual){const row=actual.refined_by_combo?.[select.value]||actual.analytical_by_combo?.[select.value];
        if(row)demand.append(dom(doc,'p','Reported current case screen '+row.status+(finite(row.ur)?' · UR '+fmt(row.ur):'')+(row.reason?' · '+row.reason:'')));}
    }else demand.append(dom(doc,'p','Incomplete returned reaction; missing components are not zero.'));
  }
  select.onchange=drawDemand;
  function invalidate(){
    staged=null;stagedKey=null;stagedChanged=false;confirmed.checked=false;apply.disabled=true;review.replaceChildren();dirty=JSON.stringify(gather())!==JSON.stringify(initial);status.textContent=dirty?"Draft detail changed; preview again before applying.":"";draw();
  }
  function draw(){
    const bp=draftPlate();let centres=null;
    if(bp.n_bolts!=null&&bp.edge_dist_mm!=null){try{centres=existingBoltCentres(bp.plate_B_mm,bp.plate_L_mm,bp.edge_dist_mm,bp.n_bolts);}catch(e){geometry.replaceChildren(dom(doc,'p',e.message));drawDemand();return;}}
    geometry.replaceChildren(baseplateDrawing(doc,bp,centres));drawDemand();
  }
  card.append(form,geometry,stage,review,confirmLabel,apply,status,demand);host.append(card);draw();
}
