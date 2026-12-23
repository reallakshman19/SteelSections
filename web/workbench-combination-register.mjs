// Staging only: no model mutation, no implicit design combinations or factors.
const fail=m=>{throw Error(m);};
export function actualActionCases(model) {
  return [...new Set((model.interface_loads??[]).flatMap(l=>Object.keys(l.actions_by_case??{})))].sort();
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
