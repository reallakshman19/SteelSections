import {mountBatchSizing} from "./workbench-batch-sizing-panel.mjs";
import {deflectionReceipt,equilibriumReceipt} from "./engineering-status.mjs";
// Browser-only, explicitly bounded studies of intact repository-shaped support recipes.
// The existing engineering worker runs every candidate; no capacity interpolation.
import {listParametricRecipes,planParametricStudy,applyParametricCandidate,MAX_PARAMETRIC_CANDIDATES} from "./workbench-parametric-study.mjs";
import {mountSupportApplicability,evaluateSupportApplicability} from "./support-applicability.mjs";
import {buildWorkbenchSchedules} from "./workbench-report-schedule.mjs";
import {supportStripContext} from "./support-local-strip.mjs";

export function enumerateStudyVariants(values,sectionRole="",names=[]){
  let rows=[{}];
  for(const [key,raw] of Object.entries(values)){
    const pieces=String(raw).split(",").map(s=>s.trim());
    if(!pieces.length||pieces.some(s=>!s||!Number.isFinite(Number(s))||Number(s)<=0))throw Error("Enter positive finite "+key+" values in mm separated by commas.");
    const unique=[...new Set(pieces.map(Number))];
    if(rows.length*unique.length>MAX_PARAMETRIC_CANDIDATES)throw Error("Study exceeds "+MAX_PARAMETRIC_CANDIDATES+" candidates; reduce the values.");
    rows=rows.flatMap(row=>unique.map(v=>({...row,[key]:v})));
  }
  const alternatives=[...new Set(names.filter(Boolean))];
  if(sectionRole&&alternatives.length){
    if(rows.length*(alternatives.length+1)>MAX_PARAMETRIC_CANDIDATES)throw Error("Study exceeds "+MAX_PARAMETRIC_CANDIDATES+" candidates; reduce section alternatives.");
    rows=rows.flatMap(row=>[row,...alternatives.map(name=>({...row,sections:{[sectionRole]:name}}))]);
  }
  return rows.map((r,i)=>({id:"Study-"+(i+1),...r}));
}

export function studySummary(raw,model,sectionRows){
  const r=raw?.result??raw??{};
  const eq=equilibriumReceipt(r),deflection=deflectionReceipt(r);
  const finite=x=>typeof x==="number"&&Number.isFinite(x);
  const quantities=buildWorkbenchSchedules(model,sectionRows).totals;
  const mass=quantities.completeMass?quantities.knownMass:null;
  return {frame:r.frame_analysis_status??r.analysis_status??"NOT_EVALUATED",
    components:r.component_design?.status??"NOT_EVALUATED",steel:r.steel_design?.status??"NOT_EVALUATED",
    maxUr:finite(r.steel_design?.max_ur)?r.steel_design.max_ur:null,
    maxDefl:finite(r.max_defl_mm)?r.max_defl_mm:null,deflLimit:finite(r.defl_limit_mm)?r.defl_limit_mm:null,
    equilibrium:eq.status,eqCount:eq.combination_count,deflection:deflection.status,deflectionCoverageComplete:deflection.coverage_complete,mass};
}

export function studyCoverage(row){
  if(row.status!=="SOLVED")return {rank:3,label:"Not solved / held"};
  const s=row.summary??{}, statuses=[s.frame,s.steel,s.components,s.equilibrium,...(s.deflection?[s.deflection]:[])];
  const local=Object.values(row.localReceipt??{}).map(v=>v.status);
  if(statuses.includes("FAIL")||local.some(x=>["ABOVE_ENTERED_MAXIMUM","BELOW_ENTERED_MINIMUM","GEOMETRIC_CONFLICT","FAIL"].includes(x)))return {rank:2,label:"Failed screen / criterion"};
  if(s.deflectionCoverageComplete===false||statuses.some(x=>!["PASS","REVIEW"].includes(x))||!local.length||local.some(x=>!["PASS","MEETS_ENTERED_LIMIT","MEETS_ENTERED_MINIMUM"].includes(x)))return {rank:1,label:"Incomplete / not evaluated"};
  return {rank:0,label:"Screen reviewed — not approval"};
}
const fmt=v=>v===null||v===undefined?"—":typeof v==="number"?String(Number(v.toPrecision(6))):String(v);

// A rejected proposal has no candidate geometry. Preserve the submitted
// criteria separately, but never calculate or export a candidate result.
export function studyRowLocalReceipt(row,shape,criteriaSnapshot,recipeId,sectionRows){
  if(row.error || !row.model){
    const reason="NOT EVALUATED — candidate not built";
    return {local:reason,localShort:reason,localReceipt:{}};
  }
  const candidateRecipe=row.model.metadata?.parametric_recipes?.find(x=>x.id===recipeId);
  const local=evaluateSupportApplicability(shape,row.params,criteriaSnapshot,candidateRecipe?supportStripContext(row.model,candidateRecipe,sectionRows):{});
  const checks=Object.entries(local?.checks??{});
  const label=checks.map(([key,value])=>key.replaceAll("_"," ")+": "+value.status+(value.value_mm===undefined?"":" ("+fmt(value.value_mm)+" mm)")+(value.stress_mpa===undefined?"":" ("+fmt(value.stress_mpa)+" MPa"+(value.ur===undefined?"":", UR "+fmt(value.ur))+")")).join(" · ");
  const activeChecks=checks.filter(([,x])=>x.status!=="NOT_EVALUATED");
  const localShort=[...activeChecks.map(([,x])=>x.status+(x.ur===undefined?"":" UR "+fmt(x.ur))),checks.length-activeChecks.length?(checks.length-activeChecks.length)+" not evaluated":""].filter(Boolean).join(" · ");
  return {local:label||"Not evaluated",localReceipt:local?.checks??{},localShort:localShort||"Not evaluated"};
}

export function mountStudyPanel(host,options){
  const {getModel,getRevision,getCatalogue,getSections,onCommit,solveCandidate,cancel,canRun=()=>true,onStatus=()=>{}}=options;
  const doc=host.ownerDocument,el=(tag,text)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=String(text);return e;};
  const btn=(text,fn)=>{const b=el("button",text);b.type="button";b.onclick=fn;return b;};
  const field=(parent,label,input)=>{const lab=el("label",label);input.setAttribute("aria-label",label);lab.append(input);parent.append(lab);return input;};
  const option=(value,name)=>new Option(name,value);
  let recipeId="",study=null,rows=[],busy=false,stop=false,pending=false;
  let sortBy="grid",coverageFilter="all",currentShape=null,applicability=null,dimFields={},loadFields={},altNames=[],roleSelect=null,altSelect=null,recipe=null,baseRev=null,formRev=null;
  const recipeSelect=el("select"),notice=el("p"),controls=el("div"),output=el("div"),criterionHost=el("div"),setup=el("details");
  notice.setAttribute("role","status");notice.className="muted";
  setup.open=true;setup.append(el("summary","Study inputs & optional criteria"),controls,criterionHost);
  host.replaceChildren(el("p","Study an intact repository quick shape. Every row is a full-model solve with the same project settings. Results remain separate until one row is applied."),recipeSelect,notice,output,setup);
  recipeSelect.setAttribute("aria-label","Parametric support instance");
  const batch=mountBatchSizing(host,{...options,canRun:()=>!busy&&canRun()});
  const setNotice=s=>{notice.textContent=s;onStatus(s);};
  function controlsDisabled(){
    recipeSelect.disabled=busy;
    for(const input of controls.querySelectorAll("input,select,button"))input.disabled=busy;
  }
  function resetRows(){
    if(busy)return;
    study=null;rows=[];baseRev=null;sortBy="grid";coverageFilter="all";output.replaceChildren();setup.open=true;
  }
  function refreshRecipes({rebuild=true,preferredId}={}){
    let recipes;
    try{recipes=listParametricRecipes(getModel());}catch(e){setNotice(e.message);return;}
    const previous=preferredId??recipeId,selected=recipes.find(r=>r.id===previous)??recipes[0];
    recipeSelect.replaceChildren(option("","Select repository support"),...recipes.map(r=>option(r.id,r.shapeId+" · "+r.ids?.members?.[0])));
    recipeSelect.value=selected?.id??"";
    if(busy){controlsDisabled();return;}
    if(rebuild||recipeId!==selected?.id||(!study&&formRev!==getRevision())||(!recipe&&selected))buildForm(selected);
    else if(study&&baseRev!==getRevision()){setNotice("Model changed; prior study is stale. Run a fresh study.");drawRows();}
  }
  function getDatum(){
    return Object.fromEntries(Object.entries(loadFields).map(([id,input])=>{if(!input.value)throw Error("Choose the explicit station datum for "+id+".");return [id,input.value];}));
  }
  function getCurrentRecipe(){return listParametricRecipes(getModel()).find(r=>r.id===recipeId);}
  function buildForm(r){
    resetRows();recipe=r;recipeId=r?.id??"";formRev=getRevision();controls.replaceChildren();criterionHost.replaceChildren();
    if(!r){setNotice("Create a repository quick shape first. Custom-edited or linked supports require a new intact baseline.");return;}
    currentShape=getCatalogue()?.shapes.find(s=>s.id===r.shapeId);
    if(!currentShape){setNotice("The exact repository shape catalogue is not available.");return;}
    dimFields={};loadFields={};altNames=[];
    const grid=el("div");grid.className="wb-entity-fields";
    for(const p of currentShape.parameters){
      const input=el("input");input.type="text";input.value=String(r.params[p.id]);input.title="Comma-separated exact dimensions in mm";input.oninput=resetRows;
      dimFields[p.id]=field(grid,p.label+" values (mm)",input);
    }
    const quick=btn("3 values ±10% H/L",()=>{
      for(const key of ["H_mm","L_mm"])if(dimFields[key])dimFields[key].value=[.9,1,1.1].map(x=>Number((r.params[key]*x).toPrecision(10))).join(", ");
      resetRows();
    });quick.className="secondary";controls.append(grid,quick);
    const sizeBox=el("details"),sizeControls=el("div");sizeControls.className="wb-entity-fields";
    sizeBox.append(el("summary","Optional section sizing"),el("p","Include the current exact section and selected alternatives for one role; each alternative is solved."),sizeControls);
    roleSelect=field(sizeControls,"Vary section role",el("select"));
    roleSelect.append(option("","No section variation"),...currentShape.sectionRoles.map(x=>option(x.id,x.label+" · "+r.sections[x.id])));
    altSelect=field(sizeControls,"Exact catalogue alternative",el("select"));
    const added=el("p"),renderAlternatives=()=>{added.textContent=altNames.length?altNames.join(" · "):"No alternative selected.";};
    roleSelect.onchange=()=>{altNames=[];resetRows();renderAlternatives();altSelect.replaceChildren(option("","Select exact alternative"),...getSections().filter(x=>x.name!==r.sections[roleSelect.value]).map(x=>option(x.name,x.name)));};
    roleSelect.onchange();
    const addAlt=btn("Add section alternative",()=>{if(!roleSelect.value||!altSelect.value)return;altNames=[...new Set([...altNames,altSelect.value])];renderAlternatives();resetRows();});addAlt.className="secondary";
    const clearAlt=btn("Clear alternatives",()=>{altNames=[];renderAlternatives();resetRows();});clearAlt.className="secondary";sizeBox.append(addAlt,clearAlt,added);controls.append(sizeBox);
    const loads=(getModel().interface_loads??[]).filter(l=>l.target_type==="member"&&r.ids.members.includes(l.target_id)||l.target_type==="port"&&r.ids.joint_ports.includes(l.target_id));
    if(loads.length){
      const loadBox=el("div");loadBox.append(el("strong","Load station datum"));
      for(const l of loads){
        const input=el("select"),saved=r.loadDatumById?.[l.id];
        input.append(option("","Choose station datum"),...(l.target_type==="port"?[option("follow-port","Follow exact port")]:[option("member-i","Fixed distance from i"),option("member-j","Fixed distance from j"),option("fraction","Proportional along member")]));
        if(saved&&Array.from(input.options).some(x=>x.value===saved))input.value=saved;
        input.onchange=resetRows;loadFields[l.id]=field(loadBox,l.id+" · "+l.target_id,input);
      }
      controls.append(loadBox);
    }
    const assess=el("div");assess.addEventListener("input",resetRows);criterionHost.append(assess);
    applicability=mountSupportApplicability(assess);applicability.setShape(currentShape,r.params,supportStripContext(getModel(),r,getSections()));
    applicability.restore?.(r.applicability??getModel().metadata?.support_applicability_by_recipe?.[r.id]??{});
    const saveNotes=btn("Save optional criteria to support",()=>{
      try{
        if(busy)throw Error("Finish or cancel the study first.");
        const baseline=getModel(),next=structuredClone(baseline),record=next.metadata.parametric_recipes.find(x=>x.id===recipeId);
        if(!record)throw Error("Current recipe is unavailable.");
        record.applicability=applicability.getSnapshot();
        onCommit(next,"save_support_criteria");refreshRecipes({preferredId:recipeId});setNotice("Optional criteria saved. No solver inputs or qualification changed.");
      }catch(e){setNotice(e.message);}
    });saveNotes.className="secondary";criterionHost.append(saveNotes);
    const run=btn("Run study",()=>runStudy());controls.append(run);
    notice.textContent="Current "+Object.entries(r.params).map(([k,v])=>k.replace("_mm","")+"="+v+" mm").join(" · ")+"; "+r.restraint+".";
    controlsDisabled();
  }
  recipeSelect.onchange=()=>buildForm(listParametricRecipes(getModel()).find(r=>r.id===recipeSelect.value));
  function drawRows(){
    output.replaceChildren();if(!study)return;
    const stale=baseRev!==getRevision();
    const counts=[0,0,0,0];for(const row of rows)counts[studyCoverage(row).rank]++;
    const info=el("p",(stale?"STALE · Model changed. Apply disabled. ":"")+rows.filter(x=>x.status==="SOLVED").length+"/"+rows.length+" solved; comparisons are not engineering approval. "+counts[0]+" reviewed · "+counts[1]+" incomplete · "+counts[2]+" failed · "+counts[3]+" unsolved.");
    info.className="wb-study-summary";output.append(info);
    const toolbar=el("div");toolbar.className="wb-study-ranking";
    const sort=el("select");sort.append(option("grid","Grid order"),option("coverage","Coverage groups (reviewed first)"),option("mass","Coverage then mass"),option("ur","Coverage then utilisation"),option("defl","Coverage then deflection"));sort.value=sortBy;sort.disabled=busy;
    sort.onchange=()=>{sortBy=sort.value;drawRows();};field(toolbar,"Compare rows by",sort);
    const filter=el("select");filter.append(option("all","All candidates"),...[[0,"Screen reviewed"],[1,"Incomplete"],[2,"Failed screen / criterion"],[3,"Not solved / held"]].map(([rank,label])=>option(String(rank),label)));filter.value=coverageFilter;filter.disabled=busy;filter.onchange=()=>{coverageFilter=filter.value;drawRows();};field(toolbar,"Candidate coverage filter",filter);
    output.append(toolbar);
    const arranged=rows.filter(r=>coverageFilter==="all"||String(studyCoverage(r).rank)===coverageFilter);
    const sortMetric=r=>sortBy==="mass"?r.steelMassKg:sortBy==="ur"?r.summary?.maxUr:r.summary?.maxDefl;
    if(sortBy!=="grid")arranged.sort((a,b)=>studyCoverage(a).rank-studyCoverage(b).rank||(sortMetric(a)??Infinity)-(sortMetric(b)??Infinity));
    const table=el("table");table.className="wb-joint-geometry-grid";const header=table.createTHead().insertRow();
    for(const title of ["Action","Candidate / H,L,O mm","Screen coverage","Frame / steel / components","Local criteria","Max UR","δ / limit mm","Equilibrium","Support / project steel kg","Section alternative"])header.append(el("th",title));
    const body=table.createTBody();
    for(const row of arranged){
      const tr=body.insertRow(),s=row.summary??{};
      const values=[row.id+" · "+Object.values(row.params??{}).map(fmt).join(" / "),
        studyCoverage(row).label,
        row.status==="SOLVED"?[s.frame,s.steel,s.components].join(" / "):row.status+(row.error?" · "+row.error:""),
        row.localShort??"Not evaluated",fmt(s.maxUr),fmt(s.maxDefl)+" / "+fmt(s.deflLimit)+" · "+(s.deflection??"NOT_EVALUATED"),
        s.equilibrium? s.equilibrium+" ("+s.eqCount+")":"—",fmt(row.steelMassKg)+" / "+fmt(s.mass),
        row.sectionAlternative||"Current sections"];
      const apply=btn("Apply",()=>{
        try{
          if(busy||baseRev!==getRevision())throw Error("Study is stale or still running.");
          const next=applyParametricCandidate(study,{candidateId:row.id,model:getModel(),revision:getRevision()});
          const rec=next.metadata.parametric_recipes.find(x=>x.id===recipeId);
          if(rec){rec.applicability=structuredClone(row.criteriaSnapshot??{});rec.loadDatumById=structuredClone(row.datums??{});}
          onCommit(next,"apply_parametric_candidate");refreshRecipes({preferredId:recipeId});setNotice("Applied "+row.id+" in one edit. Re-solve the current model.");
        }catch(e){setNotice(e.message);}
      });apply.setAttribute("aria-label","Apply "+row.id);
      apply.disabled=busy||stale||row.status!=="SOLVED"||row.baseline;tr.insertCell().append(apply);
      for(const [i,value] of values.entries()){
        const cell=tr.insertCell();cell.textContent=value;
        if(i===3)cell.title=row.local??"Not evaluated";
        if(i===values.length-1)cell.title=Object.entries(row.sections??{}).map(([role,name])=>role+": "+name).join(" · ");
      }
    }
    const wrap=el("div");wrap.className="wb-study-scroll";wrap.append(table);output.append(wrap);
    if(busy){const abort=btn("Cancel study",()=>requestCancel());abort.className="secondary";output.append(abort);}
    const save=btn("Export study summary CSV",()=>{
      const csv=[["ID","Dimensions mm","Sections","Status","Screen coverage","Frame","Steel","Components","UR","Deflection mm","Limit mm","Deflection check","Continuous coverage complete","Equilibrium","Support member steel kg","Project member steel kg","Local criteria","Criteria inputs / source","Local calculation receipts","Error"],...rows.map(row=>[row.id,JSON.stringify(row.params),JSON.stringify(row.sections),row.status,studyCoverage(row).label,row.summary?.frame,row.summary?.steel,row.summary?.components,row.summary?.maxUr,row.summary?.maxDefl,row.summary?.deflLimit,row.summary?.deflection,row.summary?.deflectionCoverageComplete,row.summary?.equilibrium,row.steelMassKg,row.summary?.mass,row.local,JSON.stringify(row.criteriaSnapshot??{}),JSON.stringify(row.localReceipt??{}),row.error])].map(r=>r.map(x=>'"'+String(x??"").replaceAll('"','""')+'"').join(",")).join("\n");
      const a=el("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.download=stale?"stale-parametric-study.csv":"parametric-study.csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    });save.className="secondary";save.disabled=busy;output.append(save);
  }
  function requestCancel({terminate=true}={}){
    if(!busy)return;
    stop=true;if(pending&&terminate)cancel("Cancelled by user");
    setNotice("Study cancellation requested; completed rows retained.");
  }
  async function runStudy(){
    if(busy)return;
    try{
      if(!canRun()||batch.isRunning())throw Error("Current workbench analysis or batch sizing is running. Finish it before the study.");
      const model=getModel(),catalogue=getCatalogue(),sectionRows=getSections(),recipe=getCurrentRecipe(),rev=getRevision();
      if(!recipe||!catalogue)throw Error("Select an intact repository support.");
      const values=Object.fromEntries(Object.entries(dimFields).map(([id,input])=>[id,input.value]));
      const variants=enumerateStudyVariants(values,roleSelect.value,altNames),datums=getDatum(),criteriaSnapshot=applicability.getSnapshot?.()??{};
      study=planParametricStudy(catalogue,model,{recipeId,variants,sectionRows,loadDatumById:datums,revision:rev});baseRev=rev;
      rows=study.rows.map((r,i)=>{
        const sections={...recipe.sections,...variants[i].sections};
        const local=studyRowLocalReceipt(r,currentShape,criteriaSnapshot,recipeId,sectionRows);
        const sectionAlternative=Object.entries(variants[i].sections??{}).map(([role,name])=>role+": "+name).join(" · ");
        return {...r,error:r.error||(!r.model?"Candidate model not built.":null),sections,sectionAlternative,criteriaSnapshot,datums,...local,baseline:Object.keys(r.params).every(k=>r.params[k]===recipe.params[k])&&Object.keys(sections).every(k=>sections[k]===recipe.sections[k]),status:r.error||!r.model?"HELD":"QUEUED"};
      });
      busy=true;stop=false;setup.open=false;controlsDisabled();drawRows();
      for(const row of rows){
        if(row.error)continue;
        if(stop||getRevision()!==rev){row.status="NOT_RUN";continue;}
        row.status="RUNNING";setNotice("Solving "+row.id+" ("+(rows.indexOf(row)+1)+"/"+rows.length+")…");drawRows();
        try{pending=true;const ans=await solveCandidate(row.model,phase=>{if(!stop)setNotice(row.id+" · "+phase);},()=>stop||getRevision()!==rev);if(stop||getRevision()!==rev){row.status="NOT_RUN";continue;}row.summary=studySummary(ans,row.model,sectionRows);row.status="SOLVED";}
        catch(e){row.status=stop?"NOT_RUN":"ERROR";row.error=e.message||String(e);}
        finally{pending=false;}
        drawRows();
      }
      setNotice(stop?"Study cancelled.":getRevision()!==rev?"Study stale because model changed.":"Study ended. Review actual row results and unevaluated criteria; apply one variant if required.");
    }catch(e){setNotice(e.message||String(e));}
    finally{busy=false;pending=false;controlsDisabled();drawRows();}
  }
  return {refresh(opts){refreshRecipes(opts);batch.refresh();},isRunning:()=>busy||batch.isRunning(),cancel(opts){requestCancel(opts);batch.cancel(opts);},markChanged(){batch.markChanged();if(busy){stop=true;setNotice("Model changed; stopping study after current solve.");}if(study&&baseRev!==getRevision())drawRows();},select(id){refreshRecipes({preferredId:id});}};
}
