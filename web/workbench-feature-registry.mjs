// Stable navigation identifiers shared by the existing editor routes.
// Feature-specific calculation and mutation remain in the original controllers.
export const workflow=[
    ["project","Project",[["settings-box","Settings"],["local-box","Files"]]],
    ["model","Model",[["inspector-box","Geometry / Section"],["create-member-box","New member"],["attach-box","Attach member"],["generic-shape-box","Quick shape"],["support-templates-box","Support templates"],["assembly-library-box","Assemblies"],["arrays-box","Arrays"],["section-catalogue-box","Catalogue"]]],
    ["loads","Loads",[["member-loads-box","Loads"],["bulk-load-box","Load register"],["environmental-loads-box","Environmental loads"],["physical-stub-box","Physical stub"]]],
    ["connections","Connections",[["joint-context-box","Connections"],["joint-box","Weld / bolt capacity"],["foundation-rebar-box","Foundations"],["sleeper-box","Sleepers"]]],
    ["analyze","Analyze",[["health-box","Model health"],["study-box","H/L study"],["shear-panel","Shear-flexible comparison"]]],
    ["review","Review & report",[["results-box","Results"],["schedule-report-box","MTO / Report"],["staad-panel","STAAD export"],["uxml-panel","UXML exchange"],["uxml-civil-panel","Civil handover"],["uxml-steel-panel","Steel handover"],["uxml-current-panel","Current UXML export"]]]
  ];
export const features=Object.freeze(workflow.flatMap(([group,groupLabel,items])=>
  items.map(([id,label])=>Object.freeze({id,label,group,groupLabel}))));
const aliases={"member-loads-box":"point load station distributed load","joint-context-box":"joint port restraint release","uxml-civil-panel":"civil footing handover","results-box":"reaction signed utilization displacement"};
export function findFeatures(query){
 const words=String(query).trim().toLowerCase().split(/\s+/).filter(Boolean);
 return features.filter(f=>words.every(w=>[f.id,f.label,f.groupLabel,aliases[f.id]||""].join(" ").toLowerCase().includes(w)));
}
export function featureContext(kind){
 return ({
  members:["inspector-box","member-loads-box","attach-box","joint-context-box","results-box"],
  joint_ports:["joint-context-box","inspector-box","results-box"],
  interface_loads:["inspector-box","member-loads-box","bulk-load-box"],
  supports:["inspector-box","joint-context-box","results-box"],
  foundations:["foundation-rebar-box","inspector-box","results-box"],
  sleepers:["sleeper-box","inspector-box","results-box"]
 })[kind]||[];
}
