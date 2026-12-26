import {inspectStructuralDocument} from './structural-contract.mjs';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'})[c]);
const f=x=>Number.isFinite(x)?Number(x.toFixed(3)):'?';
const near=(x,y)=>Math.abs(x-y)<=1e-6;
const vector=x=>Array.isArray(x)&&x.length===3&&x.every(Number.isFinite);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const norm=x=>Math.hypot(...x);
const unit=x=>vector(x)&&norm(x)>0?x.map(v=>v/norm(x)):null;
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
// Surface elevation from physical source frame, insertion and actual I-section
// contour. A centroidal I-section has both extreme flange corners. No guessed
// D/2 for asymmetric, rolled-without-axes or unverified insertion cases.
export function sourceTOS(member,section,station=.5){
 if(section?.profileShape!=='I_SECTION'||member.insertionPoint!=='CENTROID'||!Number.isFinite(section.D_mm)||!Number.isFinite(section.B_mm)||section.D_mm<=0||section.B_mm<=0||station<0||station>1)return null;
 const frame=member.localFrame,major=unit(frame?.majorAxis),web=unit(frame?.webPlaneAxis),axis=unit(frame?.memberAxis),chord=unit(member.endMm.map((v,i)=>v-member.startMm[i]));
 if(!major||!web||!axis||!chord||Math.abs(dot(axis,chord)-1)>1e-8||Math.abs(dot(major,web))>1e-8||Math.abs(dot(cross(axis,major),web)-1)>1e-8)return null;
 return member.startMm[2]+station*(member.endMm[2]-member.startMm[2])+section.D_mm/2*Math.abs(web[2])+section.B_mm/2*Math.abs(major[2]);
}
function viewSpec(doc,members){
 const grid=doc.GridSystem,levels=grid?.levels??[];
 const configured=(doc.DrawingContract?.sheets??[]).flatMap(s=>s.views??[]).filter(v=>['PLAN','ELEVATION'].includes(v.kind));
 if(configured.length)return configured;
 const zs=[...new Set(members.filter(m=>near(m.startMm[2],m.endMm[2])).map(m=>m.startMm[2]))].sort((a,b)=>b-a);
 return [...(zs.length?zs:[Math.max(...members.flatMap(m=>[m.startMm[2],m.endMm[2]]))]).map((z,i)=>({viewId:'P'+(i+1),kind:'PLAN',levelZMm:z,scale:'AUTO'})),{viewId:'E1',kind:'ELEVATION',planeAxis:'Y',planeMm:Math.min(...members.flatMap(m=>[m.startMm[1],m.endMm[1]])),scale:'AUTO'},{viewId:'E2',kind:'ELEVATION',planeAxis:'X',planeMm:Math.max(...members.flatMap(m=>[m.startMm[0],m.endMm[0]])),scale:'AUTO'}];
}
const line=(x,y,X,Y,cls='m')=>`<line x1="${f(x)}" y1="${f(y)}" x2="${f(X)}" y2="${f(Y)}" class="${cls}"/>`;
const label=(x,y,t,cls='t',anchor='start')=>`<text x="${f(x)}" y="${f(y)}" class="${cls}" text-anchor="${anchor}">${esc(t)}</text>`;
const box=(x,y,w,h,cls='proxy')=>`<rect x="${f(x)}" y="${f(y)}" width="${f(w)}" height="${f(h)}" class="${cls}"/>`;
function dim(x,y,X,Y,value){return line(x,y,X,Y,'dim')+line(x-.8,y+.8,x+.8,y-.8,'dim')+line(X-.8,Y+.8,X+.8,Y-.8,'dim')+label((x+X)/2+(near(x,X)?-2:0),(y+Y)/2-1,value,'small','middle')}
export function buildSourceGA(source,{maxViews=12}={}){
 const review=inspectStructuralDocument(source);if(!review.geometryValid||!review.members.length)throw Error('Valid selected steel geometry required for GA');
 const members=review.members,secs=new Map((source.SectionCatalog??[]).map(s=>[s.sectionId,s])),anchorById=new Map(source.Anchors.map(a=>[a.id,a.point])),refSet=new Set(review.referenceIds);
 const referenceLines=source.Components.filter(c=>refSet.has(c.id)).flatMap(c=>{const pts=c.anchorIds.map(id=>anchorById.get(id)).filter(Boolean);return pts.length===2?[{mark:c.draftingRole?.memberMark??c.rawAttributes?.['STEEL-MARK']??c.id,start:[pts[0].x,pts[0].y,pts[0].z],end:[pts[1].x,pts[1].y,pts[1].z]}]:[];});
 const allViews=viewSpec(source,members),limit=Math.max(1,Math.min(24,Number.isInteger(maxViews)?maxViews:12)),views=allViews.slice(0,limit),pageCount=Math.max(1,Math.ceil(views.length/4));
 const grid=source.GridSystem,levels=grid?.levels??[],gx=grid?.xGrids??[],gy=grid?.yGrids??[];
 const xvals=members.flatMap(m=>[m.startMm[0],m.endMm[0]]),yvals=members.flatMap(m=>[m.startMm[1],m.endMm[1]]),zvals=members.flatMap(m=>[m.startMm[2],m.endMm[2]]);
 const xmin=Math.min(...xvals),xmax=Math.max(...xvals),ymin=Math.min(...yvals),ymax=Math.max(...yvals),zmin=Math.min(...zvals),zmax=Math.max(...zvals);
 const out=[`<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="${297*pageCount}mm" viewBox="0 0 420 ${297*pageCount}"><style>text{font-family:Arial,sans-serif;fill:#193249}.title{font-size:5px;font-weight:bold}.head{font-size:3.1px;font-weight:bold}.t{font-size:2.5px}.small{font-size:2.1px}.hold{fill:#a64917;font-size:2.5px;font-weight:bold}.m{stroke:#253e55;stroke-width:.55;fill:none}.grid{stroke:#9eacb7;stroke-width:.2;stroke-dasharray:2 1}.dim{stroke:#647481;stroke-width:.25;fill:none}.ref{stroke:#82754a;stroke-width:.35;stroke-dasharray:2 1;fill:none}.proxy{stroke:#253e55;stroke-width:.35;fill:#e4edf5}</style>`];
 const pageHeader=()=>[`<rect x="2" y="2" width="416" height="293" fill="white" stroke="#35495c" stroke-width=".5"/>`,
 label(9,10,(source.Header?.projectId||'STRUCTURAL MODEL')+' — SOURCE GA','title'),label(411,10,'GEOMETRY DRAFT / NOT FOR CONSTRUCTION','hold','end'),label(9,15,'Source snapshots • workpoint projection • analysis NOT RUN • physical contours only where qualified','small')];
 const receipts=[];
 const footer=page=>{
   out.push(line(207,18,207,252,'dim'),line(6,133,414,133,'dim'),line(6,253,414,253,'dim'),label(9,260,'HOLDS / DRAWING BASIS','head'));
   const sourceHolds=(source.HoldLedger??[]).filter(h=>h.status!=='RESOLVED');for(let i=0;i<Math.min(5,sourceHolds.length);i++)out.push(label(9,266+i*4,sourceHolds[i].holdId+' '+String(sourceHolds[i].description??'Unresolved source hold').slice(0,160),'small'));
   if(!sourceHolds.length)out.push(label(9,266,'No authoritative structural fixity, loads, or analysis approval supplied. Resolve source geometry and design inputs.','hold'));
   out.push(label(9,288,Math.max(0,allViews.length-views.length)+' optional views withheld; '+Math.max(0,sourceHolds.length-5)+' additional source holds in receipt.','small'),label(411,291,'SHT-01 | '+page+' / '+pageCount+' | source projection | DRAFT','small','end'),'</g>');
 };
 views.forEach((v,i)=>{
   if(i%4===0){if(i>0)footer(i/4);out.push('<g transform="translate(0 '+(Math.floor(i/4)*297)+')">',...pageHeader());}
   const col=i%2,row=Math.floor(i%4/2),x0=col*207+9,y0=row*115+23;
   let used=[],draw='',name=v.kind,vertical=false,hmin,hmax,vmin,vmax,P,gridSpec=[],planZ=null,planeAxis=null,planeValue=null;
   if(v.kind==='PLAN'){
     let level=levels.find(l=>l.id===v.levelId);const z=v.levelZMm??level?.nominalZMm;
     if(!Number.isFinite(z)){receipts.push({id:v.viewId,status:'HOLD_MISSING_LEVEL'});return;}
     used=members.filter(m=>near(m.startMm[2],z)&&near(m.endMm[2],z)||near(m.startMm[0],m.endMm[0])&&near(m.startMm[1],m.endMm[1])&&z>=Math.min(m.startMm[2],m.endMm[2])-1e-6&&z<=Math.max(m.startMm[2],m.endMm[2])+1e-6);
     planZ=z;hmin=xmin;hmax=xmax;vmin=ymin;vmax=ymax;name='PLAN '+(level?.name??'EL '+f(z));
     gridSpec=[['x',gx],['y',gy]];
     const reportedTOS=used.filter(m=>near(m.startMm[2],z)&&near(m.endMm[2],z)).map(m=>sourceTOS(m,secs.get(m.section))).filter(Number.isFinite);const tos=reportedTOS.length?Math.max(...reportedTOS):null;
     receipts.push({id:v.viewId,kind:v.kind,levelMm:z,derivedMaxTosMm:tos,memberIds:used.map(m=>m.id),status:'SOURCE_DRAFT'});
   }else{
     let axis=v.planeAxis,plane=v.planeMm;
     if(!axis){axis=Math.abs(v.lookDir?.[1]??0)>=Math.abs(v.lookDir?.[0]??0)?'Y':'X';plane=(axis==='Y'?gy:gx).find(g=>g.label===v.gridLabel)?.coordMm;}
     if(!Number.isFinite(plane)){receipts.push({id:v.viewId,status:'HOLD_MISSING_GRID'});return;}
     const k=axis==='Y'?1:0;planeAxis=axis;planeValue=plane;vertical=true;used=members.filter(m=>near(m.startMm[k],plane)&&near(m.endMm[k],plane));hmin=k===1?xmin:ymin;hmax=k===1?xmax:ymax;vmin=zmin;vmax=zmax;name='ELEVATION '+(v.gridLabel?'GRID '+v.gridLabel:axis+' '+f(plane));
     receipts.push({id:v.viewId,kind:v.kind,planeAxis:axis,planeMm:plane,memberIds:used.map(m=>m.id),status:'SOURCE_DRAFT'});
   }
   const asked=/^1:(\d+(?:\.\d+)?)$/.exec(v.scale??''),fit=Math.max((hmax-hmin)/170,(vmax-vmin)/78,1),denom=asked&&Number(asked[1])>=fit?Number(asked[1]):Math.ceil(fit/5)*5;
   const w=(hmax-hmin)/denom,h=(vmax-vmin)/denom,X=x0+14,Y=y0+13;
   P=(a,b)=>[X+(a-hmin)/denom,Y+(vmax-b)/denom];
   draw+=label(x0,y0,name,'head')+label(x0,y0+5,'1:'+f(denom)+(asked&&denom!==Number(asked[1])?' (fit adjusted)':'')+' • '+(vertical?'local grid plane':'source level; TOS not approved'),'small');
   for(const [axis,gs] of gridSpec)for(const g of gs){if(!Number.isFinite(g.coordMm))continue;if(axis==='x'){const [x,y]=P(g.coordMm,vmin);draw+=line(x,y+3,x,y-h-3,'grid')+label(x,y+6,g.label,'small','middle')}else{const [x,y]=P(hmin,g.coordMm);draw+=line(x-3,y,x+w+3,y,'grid')+label(x-4,y+1,g.label,'small','middle')}}
   for(const m of used){
     const xy=p=>vertical?P(v.planeAxis==='Y'||(!v.planeAxis&&Math.abs(v.lookDir?.[1]??0)>=Math.abs(v.lookDir?.[0]??0))?p[0]:p[1],p[2]):P(p[0],p[1]);
     const a=xy(m.startMm),b=xy(m.endMm),s=secs.get(m.section);
     // Distinct physical mark per source piece; section proxy only where declared.
     if(!vertical&&near(a[0],b[0])&&near(a[1],b[1])){
       const major=unit(m.localFrame?.majorAxis),web=unit(m.localFrame?.webPlaneAxis);
       if(s?.profileShape==='I_SECTION'&&m.insertionPoint==='CENTROID'&&major&&web&&Number.isFinite(s.D_mm)&&Number.isFinite(s.B_mm)){
         const corners=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,w])=>P(m.startMm[0]+u*s.B_mm/2*major[0]+w*s.D_mm/2*web[0],m.startMm[1]+u*s.B_mm/2*major[1]+w*s.D_mm/2*web[1]));
         draw+='<polygon class="proxy" points="'+corners.map(p=>p.map(f).join(',')).join(' ')+'"/>'+label(a[0]+2,a[1]-2,m.mark,'small');
       }else draw+='<circle cx="'+f(a[0])+'" cy="'+f(a[1])+'" r="1" fill="#253e55"/>'+label(a[0]+2,a[1]-2,m.mark+' WP','small');
     }else{
       draw+=line(...a,...b,'m')+label((a[0]+b[0])/2+(near(a[0],b[0])?2:0),(a[1]+b[1])/2-1,m.mark,'small',near(a[0],b[0])?'start':'middle');
       if(vertical&&near(m.startMm[2],m.endMm[2])){const tos=sourceTOS(m,s);if(tos!==null)draw+=label(Math.max(a[0],b[0])+2,Math.min(a[1],b[1])-2,'TOS '+f(tos),'small');}
       if(vertical&&near(a[0],b[0])){const support=(source.Supports??[]).find(x=>x.componentId===m.id);if(support)draw+=label(a[0]+2,Math.max(a[1],b[1])-1,support.detailRef+' HOLD','hold');}
     }
   }
   for(const support of source.Supports??[]){const p=support.anchorPointMm;if(!p||![p.x,p.y,p.z].every(Number.isFinite))continue;
     if(!vertical&&near(p.z,planZ)||vertical&&near(planeAxis==='Y'?p.y:p.x,planeValue)){
       const q=vertical?P(planeAxis==='Y'?p.x:p.y,p.z):P(p.x,p.y);
       draw+=box(q[0]-1,q[1]-1,2,2)+label(q[0]+2,q[1]+3,support.detailRef??support.id,'small');
     }
   }
   if(!vertical&&near(planZ,zmax))for(const ref of referenceLines){const a=P(ref.start[0],ref.start[1]),b=P(ref.end[0],ref.end[1]);draw+=line(...a,...b,'ref')+label((a[0]+b[0])/2+(near(a[0],b[0])?-3:0),(a[1]+b[1])/2+3,ref.mark+' REF','small',near(a[0],b[0])?'end':'middle');}
   if(w>0)draw+=dim(X,Y+h+8,X+w,Y+h+8,f(hmax-hmin));
   if(h>0)draw+=dim(X-7,Y+h,X-7,Y,f(vmax-vmin));
   if(vertical){const zs=[...new Set(used.flatMap(m=>[m.startMm[2],m.endMm[2]]))].sort((a,b)=>a-b);for(let j=1;j<zs.length;j++)if(zs.length>2){const a=P(hmin,zs[j-1]),b=P(hmin,zs[j]);draw+=dim(X-12,a[1],X-12,b[1],f(zs[j]-zs[j-1]));}}
   if(!vertical&&receipts.at(-1).derivedMaxTosMm!==null)draw+=label(X,Y+h+13,'Derived max source TOS '+f(receipts.at(-1).derivedMaxTosMm)+' mm (HOLD if source provisional)','small');
   out.push(draw);
 });
 footer(pageCount);out.push('</svg>');
 return {svg:out.join(''),receipt:{schema:'steel-sections/ga-source-draft-v1',sourceSchema:source.schemaVersion,sourceOnly:true,analysis:'NOT_RUN',physicalMarks:members.length,referenceCount:review.referenceIds.length,views:receipts,pageCount,sourceHolds:source.HoldLedger??[],withheldViews:Math.max(0,allViews.length-views.length),issues:review.issues}};
}
