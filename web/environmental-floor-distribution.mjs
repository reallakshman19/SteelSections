// Optional reviewed scalar ELF distribution. Not a hazard or code calculation,
// diaphragm stiffness, structural solve, or automatic lateral load assignment.
export function reviewedFloorDistribution({baseShearKN,exponent,direction,floors}){
  const finite=x=>typeof x==="number"&&Number.isFinite(x);
  if(!finite(baseShearKN)||baseShearKN<=0||!finite(exponent)||exponent<=0||exponent>10||!["+X","-X","+Z","-Z"].includes(direction))
    throw Error("Enter a positive reviewed base shear, explicit exponent (0–10), and signed horizontal direction.");
  if(!Array.isArray(floors)||!floors.length||floors.length>200)throw Error("Enter 1–200 reviewed floor records.");
  const ids=new Set(),heights=new Set();
  const source=floors.map(r=>{
    if(typeof r?.id!=="string"||!r.id.trim()||ids.has(r.id)||!finite(r.heightM)||r.heightM<=0||heights.has(r.heightM)||!finite(r.weightKN)||r.weightKN<=0||
      !finite(r.inherentM)||!finite(r.accidentalM))throw Error("Require unique floor ID/height, positive height and weight, explicit signed inherent and accidental eccentricities.");
    ids.add(r.id);heights.add(r.heightM);return {...r};
  }).sort((a,b)=>a.heightM-b.heightM);
  const maxH=Math.max(...source.map(r=>r.heightM));
  const scores=source.map(r=>r.weightKN*(r.heightM/maxH)**exponent),denom=scores.reduce((a,b)=>a+b,0);
  if(!finite(denom)||denom<=0||scores.some(x=>!finite(x)||x<=0))throw Error("Unrepresentable floor weight distribution.");
  const sign=direction[0]==="+"?1:-1,isX=direction[1]==="X";
  const rows=source.map((r,i)=>{
    const magnitude=baseShearKN*scores[i]/denom, force=sign*magnitude, e=r.inherentM+r.accidentalM;
    const torsion=(isX?1:-1)*force*e;
    return {...r,share:scores[i]/denom,forceKN:force,totalEccentricityM:e,torsionMyKNm:torsion,
      FxKN:isX?force:0,FzKN:isX?0:force,MxKNm:isX?0:force*r.heightM,MzKNm:isX?-force*r.heightM:0};
  });
  if(rows.some(r=>![r.forceKN,r.torsionMyKNm,r.MxKNm,r.MzKNm].every(finite)))throw Error("Unrepresentable signed floor result.");
  return {scope:"REVIEWED_FLOOR_DISTRIBUTION_ONLY_NOT_CODE_OR_DIAPHRAGM_QUALIFIED",baseShearKN,exponent,direction,rows,
    totalForceKN:rows.reduce((s,r)=>s+r.forceKN,0),totalTorsionMyKNm:rows.reduce((s,r)=>s+r.torsionMyKNm,0),
    overturningMxKNm:rows.reduce((s,r)=>s+r.MxKNm,0),overturningMzKNm:rows.reduce((s,r)=>s+r.MzKNm,0)};
}
export function mountFloorDistribution(host){
  const el=(tag,text)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;return e;};
  const details=el("details");details.dataset.floorDistribution="panel";
  details.append(el("summary","Reviewed floor-force distribution · preview only"),
    el("p","Enter independently approved base shear and distribution exponent. For +X, eccentricities are signed global Z distances; for +Z, signed global X. No code coefficient, floor stiffness, accidental eccentricity or load application is inferred."));
  const inputs=el("div");inputs.className="wb-entity-fields";
  function input(parent,key,label){const l=el("label",label+" "),i=el("input");i.type="number";i.step="any";i.dataset.floorDistribution=key;l.append(i);parent.append(l);return i;}
  const base=input(inputs,"base","Reviewed base shear (kN)"),exp=input(inputs,"exponent","Reviewed exponent k");
  const dl=el("label","Direction "),dir=el("select");dir.dataset.floorDistribution="direction";dir.replaceChildren(new Option("Choose explicitly",""),...["+X","-X","+Z","-Z"].map(x=>new Option(x,x)));dl.append(dir);inputs.append(dl);
  const table=el("table"),head=table.createTHead().insertRow();for(const t of ["Floor","Height (m)","Weight (kN)","Inherent e (m)","Accidental e (m)",""])head.append(el("th",t));
  const body=table.createTBody(),status=el("p"),preview=el("pre");status.dataset.floorDistribution="status";status.setAttribute("role","status");preview.dataset.floorDistribution="result";preview.style.whiteSpace="pre-wrap";
  const add=el("button","Add floor"),calc=el("button","Preview signed floor forces");add.type=calc.type="button";
  const change=()=>{preview.textContent="";status.textContent="Inputs changed; preview again.";};
  function addRow(){const tr=body.insertRow();for(const [i,k] of ["id","height","weight","inherent","accidental"].entries()){const cell=tr.insertCell(),v=el("input");v.type=i===0?"text":"number";v.step="any";v.dataset.floorField=k;v.setAttribute("aria-label","Floor "+(body.rows.length)+" "+k);v.addEventListener("input",change);cell.append(v);}const remove=el("button","Remove");remove.type="button";remove.onclick=()=>{tr.remove();change();};tr.insertCell().append(remove);change();}
  add.onclick=addRow;for(const i of [base,exp,dir])i.addEventListener("input",change);
  const number=i=>i.value.trim()===""?NaN:Number(i.value);
  calc.onclick=()=>{try{const floors=Array.from(body.rows,tr=>{const q=k=>tr.querySelector('[data-floor-field="'+k+'"]');return {id:q("id").value.trim(),heightM:number(q("height")),weightKN:number(q("weight")),inherentM:number(q("inherent")),accidentalM:number(q("accidental"))};});
    const r=reviewedFloorDistribution({baseShearKN:number(base),exponent:number(exp),direction:dir.value,floors});
    const fmt=x=>Number(x.toPrecision(7));preview.textContent=r.rows.map(x=>x.id+": F "+fmt(x.forceKN)+" kN; My "+fmt(x.torsionMyKNm)+" kNm").join("\n")+"\nTotal F "+fmt(r.totalForceKN)+" kN; Mx "+fmt(r.overturningMxKNm)+"; Mz "+fmt(r.overturningMzKNm)+" kNm";
    status.textContent="Preview only · reviewed project parameters, no code or diaphragm qualification.";
  }catch(e){preview.textContent="";status.textContent=e.message;}};
  details.append(inputs,table,add,calc,status,preview);host.append(details);addRow();
}
