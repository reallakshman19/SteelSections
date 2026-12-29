import {mountSourceDraft,sourceField} from "./workbench-source-draft.mjs";
import {knownLoadCaseIds,mountLoadCaseSuggestions,loadCaseName} from "./workbench-load-cases.mjs";
import {isBandedWindLine} from "./workbench-banded-wind.mjs";
// Canonical force-per-length records. The visual/editor layer never expands to point loads.
const fail=m=>{throw Error(m)};
const finite=x=>typeof x==="number"&&Number.isFinite(x);
const vector=v=>Array.isArray(v)&&v.length===3&&v.every(finite);
const text=x=>typeof x==="string"&&x.length>0&&x.trim()===x;
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const reserved=x=>/^(PCD[-_]|ENV[WSR]_)/.test(x);
export function validateLineLoads(model){
  const rows=Object.hasOwn(model,"member_line_loads")?model.member_line_loads:[];
  if(!Array.isArray(rows))fail("Member line loads must be an explicit array.");
  const ids=new Set((model.interface_loads??[]).map(l=>l.id)),members=new Set((model.members??[]).map(m=>m.id));
  for(const r of rows){
    if(!r||Object.keys(r).sort().join(",")!=="actions_by_case,axes,end_ratio,id,member_id,start_ratio")fail("Line-load record fields are invalid.");
    if(!text(r.id)||reserved(r.id)||ids.has(r.id))fail("Line load needs a unique nonreserved ID.");
    ids.add(r.id);
    if(!members.has(r.member_id))fail("Line load "+r.id+" references a missing member.");
    if(!finite(r.start_ratio)||!finite(r.end_ratio)||r.start_ratio<0||r.end_ratio>1||r.start_ratio>=r.end_ratio)fail("Line load interval must be explicit and nonzero.");
    if(!["local","global"].includes(r.axes))fail("Select real local or global axes.");
    if(!r.actions_by_case||typeof r.actions_by_case!=="object"||Array.isArray(r.actions_by_case)||!Object.keys(r.actions_by_case).length)fail("Provide a nonempty named line-load case register.");
    for(const [c,v] of Object.entries(r.actions_by_case)){
      if(!text(c)||reserved(c)||!v||Object.keys(v).sort().join(",")!=="end_kn_m,start_kn_m"||!vector(v.start_kn_m)||!vector(v.end_kn_m))fail("Line loads need explicit finite start/end XYZ kN/m vectors and a nonreserved case.");
      if(model.load_cases?.[c]?.zero)fail("Line load references explicit zero-load case "+c+".");
    }
  }
  return rows;
}
export function splitLineLoads(model,memberId,cuts,newIds){
  const rows=validateLineLoads(model),used=new Set([...rows,...(model.interface_loads??[])].map(l=>l.id)),out=[];
  for(const r of rows){
    if(r.member_id!==memberId){out.push(structuredClone(r));continue;}
    let first=true;
    for(let k=0;k<newIds.length;k++){
      const s=cuts[k],e=cuts[k+1],a=Math.max(s,r.start_ratio),b=Math.min(e,r.end_ratio);
      if(b<=a)continue;
      let id=r.id;
      if(!first){let n=1;while(used.has(r.id+"_S"+n))n++;id=r.id+"_S"+n;used.add(id)}
      first=false;
      const cases=Object.fromEntries(Object.entries(r.actions_by_case).map(([c,v])=>{
        const at=x=>{const t=(x-r.start_ratio)/(r.end_ratio-r.start_ratio);return v.start_kn_m.map((w,i)=>(1-t)*w+t*v.end_kn_m[i])};
        return [c,{start_kn_m:at(a),end_kn_m:at(b)}];
      }));
      out.push({...r,id,member_id:newIds[k],start_ratio:(a-s)/(e-s),end_ratio:(b-s)/(e-s),actions_by_case:cases});
    }
  }
  return out;
}
export function assertLineLoadEdit(before,after,reason){
  if(!before.member_line_loads?.length&&!after.member_line_loads?.length)return;
  validateLineLoads(after);
  const cases=knownLoadCaseIds(after);
  for(const group of Object.values(after.load_combinations??{}))for(const factors of Object.values(group))for(const c of Object.keys(factors))
    if(!cases.has(c))fail("Named combination still uses undeclared case "+c+". Review combinations first.");
  if(["json_edit","member_line_load_edit","canvas_member_split","banded_wind_apply","banded_wind_remove"].includes(reason))return;
  const old=before.member_line_loads??[],next=after.member_line_loads??[];
  if(!same(old,next))fail("Line-load records cannot be silently added or removed by this action. Edit their dedicated register first.");
  for(const l of old){
    const a=before.members.find(m=>m.id===l.member_id),b=after.members.find(m=>m.id===l.member_id);
    if(!a||!b)fail("Remove or reassign line load "+l.id+" before deleting its member.");
    const d=m=>["x","y","z"].map(k=>m[k+"j_m"]-m[k+"i_m"]);
    if(a.ni_port!==b.ni_port||a.nj_port!==b.nj_port||d(a).some((v,k)=>Math.abs(v-d(b)[k])>1e-8)||a.rotation_deg!==b.rotation_deg)
      fail("Loaded member geometry/axes changed. Explicitly review line load "+l.id+" before applying this geometry edit.");
  }
}
// Single canonical authoring route shared by the native editor and reviewed schedules.
export function saveMemberLineLoad(model,memberId,draft,oldId=null){
  const member=(model.members??[]).find(m=>m.id===memberId);
  if(!member)fail("Line load references a missing member: "+memberId);
  const L=Math.hypot(...["x","y","z"].map(k=>member[k+"j_m"]-member[k+"i_m"]))*1000;
  if(!finite(L)||L<=0)fail("Loaded member must have finite nonzero length.");
  const list=structuredClone(model.member_line_loads??[]);
  const index=oldId===null?-1:list.findIndex(x=>x.id===oldId&&x.member_id===memberId);
  const old=index<0?null:list[index];
  if(oldId!==null&&(!old||draft.id!==oldId))fail("Exact line load and member must match; load ID is immutable.");
  if(!finite(draft.start_mm)||!finite(draft.end_mm))fail("Supply explicit finite start and end stations in mm.");
  const ratio=(mm,k)=>old&&mm===old[k]*L?old[k]:mm/L;
  const row={id:draft.id,member_id:memberId,start_ratio:ratio(draft.start_mm,"start_ratio"),
    end_ratio:ratio(draft.end_mm,"end_ratio"),axes:draft.axes,actions_by_case:structuredClone(draft.actions_by_case)};
  if(old)list[index]=row;else list.push(row);
  const next=structuredClone(model);next.member_line_loads=list;
  validateLineLoads(next);return next;
}
export function renderLineLoadEditor(host,{model,member,getModel,onCommit,onStatus}){
  const doc=host.ownerDocument,box=doc.createElement("details");box.className="wb-load-editor";box.dataset.lineLoadEditor="true";
  function el(tag,value){const x=doc.createElement(tag);if(value!==undefined)x.textContent=value;return x}
  const rows=(model.member_line_loads??[]).filter(l=>l.member_id===member.id),L=Math.hypot(...["x","y","z"].map(k=>member[k+"j_m"]-member[k+"i_m"]))*1000;
  box.open=rows.length>0;box.append(el("summary","Native member line loads · "+rows.length),el("p","UDL / partial UDL / trapezoid · actual kN/m along member. Global or member local axes; no projected or eccentric moment-density loads."));
  const form=el("div"),status=el("p");status.setAttribute("role","status");
  const say=m=>{status.textContent=m;onStatus(m)};
  const safe=f=>()=>{try{f()}catch(e){say(e.message)}};
  function button(label,f){const b=el("button",label);b.type="button";b.onclick=safe(f);return b}
  function currentRows(){if(getModel()!==model)fail("Model changed. Reopen line-load editor.");return structuredClone(model.member_line_loads??[])}
  function commit(list,msg){const next=structuredClone(model);if(list.length)next.member_line_loads=list;else delete next.member_line_loads;validateLineLoads(next);onCommit(next,"member_line_load_edit");say(msg+" Re-run analysis.")}
  for(const r of rows){
    const summary=el("p",r.id+" · "+(r.start_ratio*L).toFixed(2)+"–"+(r.end_ratio*L).toFixed(2)+" mm · "+r.axes+" · "+Object.keys(r.actions_by_case).map(c=>loadCaseName(model,c)).join(", "));
    if(isBandedWindLine(r.id)){summary.append(" · Edit under Wind actions");box.append(summary);continue;}
    const target=el("select");target.setAttribute("aria-label","Copy line "+r.id+" to member");
    target.append(el("option","Choose target member"));
    for(const m of model.members.filter(v=>v.id!==member.id)){const o=el("option",m.id);o.value=m.id;target.append(o)}
    summary.append(button("Edit line "+r.id,()=>edit(r)),button("Delete line "+r.id,()=>commit(currentRows().filter(l=>l.id!==r.id),"Deleted "+r.id)),target,button("Copy line "+r.id,()=>{
      if(!model.members.some(m=>m.id===target.value)||target.value===member.id)fail("Choose a different target member.");
      const ls=currentRows(),used=new Set([...ls,...model.interface_loads].map(v=>v.id));let i=1;while(used.has(r.id+"_C"+i))i++;
      ls.push({...structuredClone(r),id:r.id+"_C"+i,member_id:target.value});commit(ls,"Copied intensity and fractional interval to "+target.value+"; total force follows new actual member length.");
    }));box.append(summary);
  }
  function edit(old=null){
    form.replaceChildren();
    const used=new Set([...(model.member_line_loads??[]),...(model.interface_loads??[])].map(l=>l.id));let i=1;while(used.has("LL-"+i))i++;
    const field=(parent,label,value,type="text")=>{const w=el("label",label),inp=el("input");inp.type=type;if(type==="number")inp.step="any";inp.value=value;inp.setAttribute("aria-label",label);w.append(inp);parent.append(w);return inp};
    const id=field(form,"Line load ID",old?.id??"LL-"+i);id.disabled=!!old;
    const from=field(form,"Line start (mm)",String((old?.start_ratio??0)*L),"number"),to=field(form,"Line end (mm)",String((old?.end_ratio??1)*L),"number");
    const unitBox=el("label","Station input units"),stationUnit=el("select");stationUnit.setAttribute("aria-label","Station input units");for(const u of ["mm","m"]){const o=el("option",u);o.value=u;stationUnit.append(o);}unitBox.append(stationUnit);form.append(unitBox);let scale=1;
    const axes=el("select");axes.setAttribute("aria-label","Line load axes");for(const v of ["global","local"]){const q=el("option",v);q.value=v;axes.append(q)}axes.value=old?.axes??"global";form.append(axes);
    const cases=el("div"),entries=[];let nextCaseIndex=1;
    const caseOptions=mountLoadCaseSuggestions(form,model);
    const ns="http://www.w3.org/2000/svg",preview=doc.createElementNS(ns,"svg");preview.setAttribute("viewBox","0 0 310 56");preview.setAttribute("width","100%");preview.setAttribute("role","img");preview.setAttribute("aria-label","Draft loaded interval along selected member");
    const cue=doc.createElementNS(ns,"line");for(const [k,v] of Object.entries({x1:10,y1:28,x2:300,y2:28,stroke:"#334155","stroke-width":3}))cue.setAttribute(k,v);preview.append(cue);
    const band=doc.createElementNS(ns,"line");for(const [k,v] of Object.entries({y1:28,y2:28,stroke:"#0f766e","stroke-width":10,opacity:.65}))band.setAttribute(k,v);preview.append(band);
    const label=doc.createElementNS(ns,"text");label.setAttribute("x",10);label.setAttribute("y",14);label.setAttribute("font-size",10);preview.append(label);
    const update=()=>{const a=Number(from.value)*scale,b=Number(to.value)*scale;const valid=from.value!==""&&to.value!==""&&Number.isFinite(a)&&Number.isFinite(b)&&a>=0&&b<=L&&a<b;band.setAttribute("visibility",valid?"visible":"hidden");if(valid){band.setAttribute("x1",10+290*a/L);band.setAttribute("x2",10+290*b/L)}label.textContent=valid?"Loaded interval "+(b-a).toFixed(2)+" mm (actual member length)":"Invalid interval";};from.addEventListener("input",update);to.addEventListener("input",update);update();form.append(preview);
    stationUnit.onchange=()=>{const next=stationUnit.value==="m"?1000:1;for(const [f,t] of [[from,"Line start"],[to,"Line end"]]){if(f.value!==""&&Number.isFinite(Number(f.value)))f.value=String(Number(f.value)*scale/next);const text=t+" ("+stationUnit.value+")";f.setAttribute("aria-label",text);f.parentElement.firstChild.textContent=text;}scale=next;update();};
    form.append(button("Set full span",()=>{from.value="0";to.value=String(L/scale);update()}));
    const add=(name="",value={start_kn_m:[0,0,0],end_kn_m:[0,0,0]})=>{
      const row=el("fieldset");row.append(el("legend","Distributed force kN/m"));
      const c=field(row,"Line case",name);
      c.setAttribute("list",caseOptions);
      const start=["X","Y","Z"].map((k,i)=>field(row,"Line start "+k+" (kN/m)",String(value.start_kn_m[i]),"number"));
      const end=["X","Y","Z"].map((k,i)=>field(row,"Line end "+k+" (kN/m)",String(value.end_kn_m[i]),"number"));
      row.append(button("Set uniform intensity",()=>end.forEach((e,i)=>{e.value=start[i].value})));
      const obj={c,start,end,row,sourceIndex:nextCaseIndex++};entries.push(obj);row.append(button("Remove line case",()=>{entries.splice(entries.indexOf(obj),1);row.remove()}));cases.append(row);
    };
    const number=inp=>{if(!inp.value.trim()||!finite(Number(inp.value)))fail("Enter every explicit finite intensity and station.");return Number(inp.value)};
    if(old)for(const [c,v] of Object.entries(old.actions_by_case))add(c,v);else add("D");
    // Source schedule uses the currently displayed station units explicitly.
    // Case row numbers refer to the visible native case groups, not inferred cases.
    const fields=()=>{
      const schema={start:sourceField(from),end:sourceField(to),axes:sourceField(axes)};
      if(!old)schema.line_id=sourceField(id);
      entries.forEach(row=>{const k="case_"+row.sourceIndex+"_";schema[k+"name"]=sourceField(row.c);
        for(const [j,axis] of ["x","y","z"].entries()){schema[k+"start_"+axis+"_kn_m"]=sourceField(row.start[j]);schema[k+"end_"+axis+"_kn_m"]=sourceField(row.end[j]);}});
      return schema;
    };
    mountSourceDraft(form,{target:member.id+"/"+(old?old.id:"new-line"),fields,
      isCurrent:()=>getModel()===model&&form.isConnected,
      recordContext:{model,feature:"native-line-load"},before:form.firstChild,
      validate:()=>{if(stationUnit.value!=="mm")fail("Set station input units to mm before populating the source schedule.");},
      onPopulate:update,
      description:"Paste explicit start/end distances in mm and signed intensities in kN/m. Case keys are assigned when rows open or are created, and are never reused within this draft. See the current field schema. Omitted fields remain unchanged."});
    form.append(cases,button("Add line case",()=>add()),button("Apply line load",()=>{
      if(getModel()!==model)fail("Model changed. Reopen line-load editor.");
      const actions={};for(const row of entries){if(Object.hasOwn(actions,row.c.value))fail("Duplicate line case.");Object.defineProperty(actions,row.c.value,{value:{start_kn_m:row.start.map(number),end_kn_m:row.end.map(number)},enumerable:true})}
      const draft={id:id.value,start_mm:number(from)*scale,end_mm:number(to)*scale,axes:axes.value,actions_by_case:actions};
      const next=saveMemberLineLoad(model,member.id,draft,old?.id??null);
      if(onCommit(next,"member_line_load_edit")===false)fail("The model did not accept this line-load change.");
      say("Saved line "+id.value+" Re-run analysis.");
    }),button("Cancel line edit",()=>form.replaceChildren()));
  }
  const open=button("Add native line load",()=>edit());open.dataset.openLineSource="true";
  box.append(open,form,status);host.append(box);
}
