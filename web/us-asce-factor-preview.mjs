// Read-only exact worker values. No factor recomputation in the UI.
export function showASCEFactorMatrix(host,rows){
 host.replaceChildren();if(!Array.isArray(rows)||!rows.length)return;
 const label=document.createElement("p");label.textContent=rows.length+" exact worker combination rows · full matrix and source receipt available to download";
 const scroll=document.createElement("div");scroll.style.maxHeight="240px";scroll.style.overflow="auto";
 const table=document.createElement("table");table.className="wb-data-table";table.style.tableLayout="fixed";table.style.width="100%";table.style.minWidth="0";
 const head=table.createTHead().insertRow();
 for(const [name,width] of [["Combination","35%"],["Source","23%"],["Factors","42%"]]){const th=document.createElement("th");th.scope="col";th.textContent=name;th.style.width=width;th.style.whiteSpace="normal";th.style.overflowWrap="anywhere";head.append(th);}
 const body=table.createTBody();
 for(const r of rows){const row=body.insertRow();row.dataset.asceFactorRow=r.case_id;for(const v of [r.case_id,[...new Set(r.origins.map(x=>x.clause))].join(", "),Object.entries(r.factors).map(([k,f])=>k+" × "+f).join("; ")]){const td=row.insertCell();td.style.textAlign="left";td.style.whiteSpace="normal";td.style.overflowWrap="anywhere";td.textContent=v;}}
 scroll.append(table);host.append(label,scroll);
}
