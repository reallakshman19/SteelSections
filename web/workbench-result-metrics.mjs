// Shared solver-returned member-local station field identities.
export const ACTION_STATIONS = [
  ["N_compression_kn","N (+ compression)","kN"],["Fy_kn","Vy","kN"],["Fz_kn","Vz","kN"],
  ["Mx_torsion_knm","T (about local x)","kN·m"],["My_knm","My","kN·m"],["Mz_knm","Mz","kN·m"],
];


// No numerical demand/capacity suppression: label incomplete or legacy case
// envelopes explicitly as diagnostics wherever the current result is shown.
export function loadCoverageNotice(coverage){
  if(!coverage)return "";
  const missing=coverage.omitted_from_all??[];
  if(missing.length)return "DIAGNOSTIC ONLY: excluded actual load cases "+missing.join(", ")+". Review combinations before using URs or signed actions.";
  if(coverage.policy==="LEGACY_GENERATED_POLICY")return "DIAGNOSTIC ONLY: legacy generated combinations are not code-qualified. Review explicit project factors.";
  return "";
}
