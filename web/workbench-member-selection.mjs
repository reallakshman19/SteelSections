// Exact member IDs only; never infer from labels, numeric prefixes or geometry.
export function exactMemberSet(text,members){
  const ids=[...new Set(String(text).split(/\r?\n/).map(x=>x.trim()).filter(Boolean))];
  const known=new Set(members.map(m=>m.id));
  return {ids:ids.filter(id=>known.has(id)),missing:ids.filter(id=>!known.has(id))};
}
export function mountExactMemberSet(host,{getModel,onSelect,onStatus}){
  const doc=host.ownerDocument,box=doc.createElement("details"),summary=doc.createElement("summary");
  box.className="wb-set-lookup";summary.textContent="Select member IDs";box.append(summary);
  const label=doc.createElement("label");label.textContent="Exact member IDs (one per line)";
  const input=doc.createElement("textarea");input.rows=3;input.spellcheck=false;label.append(input);
  const button=doc.createElement("button");button.type="button";button.className="secondary";button.textContent="Select exact member set";button.dataset.memberSetSelect="true";
  const receipt=doc.createElement("output");receipt.setAttribute("aria-live","polite");
  button.onclick=()=>{
    const {ids,missing}=exactMemberSet(input.value,getModel().members);
    if(missing.length||!ids.length){receipt.textContent=missing.length?"REVIEW · Unknown member IDs: "+missing.join(", ")+". Existing selection unchanged.":"Enter one or more exact member IDs.";return;}
    onSelect(ids);receipt.textContent=ids.length+" exact members selected.";onStatus(receipt.textContent);
    box.open=false;
  };
  box.append(label,button,receipt);host.append(box);return box;
}
