// Presentation only. Prioritize existing registered routes by exact selection;
// never infer an engineering input or change an entity's model state.
const contextual = Object.freeze({
  members:["physical-stub-box","assembly-library-box","attach-box","member-loads-box","joint-box","results-box","uxml-steel-panel"],
  multi:["assembly-library-box","section-catalogue-box","environmental-loads-box","results-box","schedule-report-box"],
  joint_ports:["joint-box","results-box","inspector-box"],
  interface_loads:["bulk-load-box","member-loads-box","results-box"],
  supports:["results-box","joint-box","schedule-report-box"],
  foundations:["uxml-civil-panel","results-box","schedule-report-box"],
  sleepers:["schedule-report-box","uxml-civil-panel","results-box"],
  none:["uxml-current-panel","health-box","schedule-report-box","bulk-load-box"]
});
export function quickRoutes(kind,count=0){
  return [...(contextual[kind==="members"&&count>1?"multi":kind]??contextual.none)];
}
export function toolOrder({id,group,active,stage,context=[],contextFirst=true}){
  if(id===active)return -100;
  const pos=context.indexOf(id);
  if(contextFirst&&pos>=0)return -90+pos;
  return group===stage?-40:0;
}
