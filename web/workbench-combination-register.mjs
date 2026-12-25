// Staging only: no model mutation, no implicit design combinations or factors.
const fail=m=>{throw Error(m);};
export function actualActionCases(model) {
  return [...new Set([...(model.interface_loads??[]),...(model.member_line_loads??[])].flatMap(l=>Object.keys(l.actions_by_case??{})))].sort();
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
