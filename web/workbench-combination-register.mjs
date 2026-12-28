import {actionCaseIds} from "./workbench-load-cases.mjs";

// Staging only: no model mutation, no implicit design combinations or factors.
const fail=m=>{throw Error(m);};
export function actualActionCases(model) {
  const cases = actionCaseIds(model);
  for (const [id, row] of Object.entries(model.load_cases ?? {})) {
    if (row.zero || id === "D" && model.members?.length && model.metadata?.include_self_weight !== false) cases.add(id);
  }
  return [...cases].sort();
}
export function stageSeparateCaseFactors({model,cases,ulsFactor,slsFactor,existingRows=[]}) {
  const available=new Set(actualActionCases(model));
  if(!Array.isArray(cases)||!cases.length||new Set(cases).size!==cases.length||cases.some(c=>!available.has(c)))fail('Select at least one declared action case.');
  const factors=[['ULS',ulsFactor],['SLS',slsFactor]].flatMap(([group,raw])=>{
    if(raw===''||raw==null)return [];
    if(typeof raw==='boolean'||typeof raw==='string'&&!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/u.test(raw.trim()))fail(group+' factor must be an explicit finite nonzero number.');
    const value=Number(raw);if(!Number.isFinite(value)||value===0)fail(group+' factor must be an explicit finite nonzero number.');return [[group,value]];
  });
  if(!factors.length)fail('Enter a factor for ULS and/or SLS; blank groups are not staged.');
  const staged=[];
  for(const [group,factor] of factors)for(const caseName of cases){
    const name=group+'_'+caseName, sameName=existingRows.filter(r=>r.name===name);
    if(sameName.length){
      if(sameName.length===1&&sameName[0].group===group&&sameName[0].caseName===caseName&&Number(sameName[0].factor)===factor)continue;
      fail('Combination '+name+' already exists with different factors or identity. Existing rows remain unchanged.');
    }
    staged.push({group,name,caseName,factor});
  }
  return staged;
}

/** Explicit staging for reserved imported absolute PCD_ cases; never infer a factor.
 * D adds the existing steel self-weight basis once, not a pipe reaction.
 * Other reviewed structural cases may be added manually using the register.
 */
export function stagePipeCaseFactors({model,ulsFactor,slsFactor,steelUlsFactor,steelSlsFactor,includeSteelWeight,existingRows=[]}){
  const cases=actualActionCases(model).filter(c=>c.startsWith('PCD_'));
  if(!cases.length)fail('No imported absolute PCD_ cases.');
  const positive=(raw,label)=>{
    if(typeof raw==='boolean'||raw==null||typeof raw==='string'&&!/^[+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/u.test(raw.trim())||!Number.isFinite(Number(raw))||Number(raw)<=0)fail(label+' must be an explicit positive factor.');
    return Number(raw);
  };
  const staged=[];
  for(const [group,pipe,steel] of [['ULS',ulsFactor,steelUlsFactor],['SLS',slsFactor,steelSlsFactor]]){
    const f=positive(pipe,group+' pipe case factor');
    const g=includeSteelWeight?positive(steel,group+' D steel-weight factor'):null;
    for(const c of cases){
      const name=group+'_'+c, desired=[{group,name,caseName:c,factor:f},...(g===null?[]:[{group,name,caseName:'D',factor:g}])];
      const same=existingRows.filter(r=>r.name===name);
      if(same.length){
        if(same.length===desired.length&&desired.every(d=>same.some(r=>r.group===d.group&&r.caseName===d.caseName&&Number(r.factor)===d.factor)))continue;
        fail('Combination '+name+' already exists with different factors or identity. Existing rows remain unchanged.');
      }
      staged.push(...desired);
    }
  }
  return staged;
}


// Reviewed gravity-only example pairs. Source identity belongs to the staged
// rows, not the whole project; never switch from the legacy or explicit basis automatically.
export const GRAVITY_PAIR_BASIS=Object.freeze({
  BS5950_BS8110_LEGACY:{id:"BS5950_GRAVITY_DL",dead:1.4,live:1.6,clause:"BS 5950 / BS 8110 gravity-only example",source:"SCI P287 section 1.5, design basis",url:"https://steelconstruction.info/upload/Wiki-Files/f/fc/SCI_P287.pdf#page=13"},
  EUROCODE_EN1993_EN1992:{id:"EN1990_EQ610_GRAVITY_DL",dead:1.35,live:1.5,clause:"EN 1990 Eq. 6.10 adverse permanent + leading imposed action",source:"JRC Handbook 3, Chapter VII section 5, p.112",url:"https://eurocodes.jrc.ec.europa.eu/sites/default/files/2021-12/handbook3.pdf#page=112"}
});
export function stageReviewedGravityPair({model,codeBasis,includeSteelWeight,confirmed,existingRows=[]}){
  const basis=GRAVITY_PAIR_BASIS[codeBasis];
  if(!basis||confirmed!==true)fail("Explicitly confirm the gravity-only basis and applicable project code/edition first.");
  const nonzero=new Set();
  for(const load of model.interface_loads??[])for(const [c,v] of Object.entries(load.actions_by_case??{}))if(Object.values(v??{}).some(x=>x!==0))nonzero.add(c);
  for(const load of model.member_line_loads??[])for(const [c,v] of Object.entries(load.actions_by_case??{}))if([...(v.start_kn_m??[]),...(v.end_kn_m??[])].some(x=>x!==0))nonzero.add(c);
  if(includeSteelWeight&&(model.members??[]).length)nonzero.add("D");
  if(!nonzero.has("D")||!nonzero.has("L"))fail("This source example requires actual D and L actions; no missing load is inferred.");
  const desired=[{group:"ULS",name:basis.id+"_ULS",caseName:"D",factor:basis.dead},{group:"ULS",name:basis.id+"_ULS",caseName:"L",factor:basis.live},{group:"SLS",name:basis.id+"_SLS",caseName:"D",factor:1},{group:"SLS",name:basis.id+"_SLS",caseName:"L",factor:1}];
  const rows=[];
  for(const name of [...new Set(desired.map(r=>r.name))]){
    const want=desired.filter(r=>r.name===name),old=existingRows.filter(r=>r.name===name);
    if(!old.length){rows.push(...want);continue;}
    if(old.length!==want.length||!want.every(w=>old.some(r=>r.group===w.group&&r.caseName===w.caseName&&Number(r.factor)===w.factor)))fail("Combination "+name+" already exists with conflicting factors; no rows changed.");
  }
  return {rows,receipt:{schema:"steel-sections/reviewed-gravity-pair/v1",code_basis:codeBasis,source:basis.source,source_url:basis.url,clause:basis.clause,scope:"Adverse D + one leading L; characteristic SLS. Not a complete code combination set; favourable effects, accompanying actions, wind, thermal, seismic, uplift and any national annex need separate review.",rows:desired,other_active_cases:[...nonzero].filter(c=>c!=="D"&&c!=="L").sort()}};
}
export function gravityPairMatches(receipt,code,combos){
  const basis=GRAVITY_PAIR_BASIS[code];
  if(!receipt||receipt.schema!=="steel-sections/reviewed-gravity-pair/v1"||receipt.code_basis!==code||!basis||receipt.source_url!==basis.url||!Array.isArray(receipt.rows)||receipt.rows.length!==4)return false;
  const expected=[{group:"ULS",name:basis.id+"_ULS",factors:{D:basis.dead,L:basis.live}},{group:"SLS",name:basis.id+"_SLS",factors:{D:1,L:1}}];
  return expected.every(r=>{
    const actual=combos?.[r.group]?.[r.name];return actual&&Object.keys(actual).length===2&&Object.entries(r.factors).every(([c,v])=>actual[c]===v&&receipt.rows.filter(x=>x?.group===r.group&&x.name===r.name&&x.caseName===c&&x.factor===v).length===1);
  });
}
