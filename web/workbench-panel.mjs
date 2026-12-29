import {mountStaadImport} from "./staad-import-panel.mjs";
import {openReviewedLoadSchedule} from "./workbench-reviewed-load-schedule.mjs";
import {mountSchedulePicker} from "./workbench-reviewed-schedule-library-ui.mjs";
import {planJointConnection,geometryType,jointParams,usJointType} from "./workbench-joint-connection-plan.mjs";
import {openContextDependencies} from "./workbench-context-dependencies.mjs";
import {openNativeBatch} from "./workbench-reviewed-native-batch.mjs";
import {mountNativeBatchPicker} from "./workbench-reviewed-native-library-ui.mjs";
import {openReviewedBatch} from "./workbench-reviewed-batch.mjs";
import {mountSourceDraft,sourceField} from "./workbench-source-draft.mjs";
import {mountStubSource,mountJointSource,mountRebarSource} from "./workbench-source-adapters.mjs";
import {mountExactMemberSet} from "./workbench-member-selection.mjs";
import {workflow,findFeatures,featureContext} from "./workbench-feature-registry.mjs";
import {mountToolDirectory, mountExampleSearch, createLatestRequest, createRecovery, lazyPanel, mountDisplayDisclosure} from "./workbench-ui-shell.mjs";
import {renderSleeperTransfer} from "./sleeper-reaction-transfer.mjs";
import {mountTrenchReview} from "./trench-review.mjs";
import {loadStiffnessReferences,declaredStiffnessBasis} from "./workbench-material-basis.mjs";
import {renderLineLoadEditor} from "./workbench-line-loads.mjs";
import {knownLoadCaseIds,loadCaseName,mountLoadCaseSuggestions,renderLoadCaseRegister} from "./workbench-load-cases.mjs";
import {bandedWindIssues} from "./workbench-banded-wind.mjs";
import {renderNodalLoadEditor} from "./workbench-nodal-loads.mjs";
import {codeBasisDisplay} from "./design-fields.mjs";
import {deflectionReceipt,equilibriumReceipt,equilibriumStatusText} from "./engineering-status.mjs";
import { mountUSACIPadPanel, mountUSACISleeperPanel } from "./us-aci-pad-panel.mjs";
import { mountUSACIBasePanel } from "./us-aci-base-panel.mjs";
import { mountUSJointLimitPanel } from "./us-joint-limits-panel.mjs";
import { mountUSExtraMemberPanel } from "./us-f3-f6-e4-panel.mjs";
import { mountUSHBindingPanel } from "./us-h-binding-panel.mjs";
import { mountUSHPanel } from "./us-h-panel.mjs";
import { mountUSEGPanel, mountR21ShearPanel } from "./us-eg-panel.mjs";
import { mountUSACIProductPanel } from "./us-aci-product-panel.mjs";
import { mountUSACIGroupBindingPanel } from "./us-aci-group-binding-panel.mjs";
import {mountBentleyBenchmarkPanel} from "./bentley-benchmark-panel.mjs";
import {mountIndustrialBenchmarkPanel} from "./industrial-benchmark-panel.mjs";
import {mountIndustrialQualificationPanel} from "./industrial-qualification-panel.mjs";
import {createFloatingPanel} from "./workbench-floating-panel.mjs";
import { mountUSMemberBindingPanel } from "./us-member-binding-panel.mjs";
import { mountUSG2BindingPanel } from "./us-g2-binding-panel.mjs";
import { mountUSASCEWindPanel } from "./us-asce-wind-panel.mjs";
import { mountUSACIBreakoutPanel } from "./us-aci-breakout-panel.mjs";
import { mountUSASCEBasicPanel } from "./us-asce-basic-panel.mjs";
import { mountUSASCESeismicPanel } from "./us-asce-seismic-panel.mjs";
import { mountUSASCEDirectionalPanel } from "./us-asce-directional-panel.mjs";
import { mountUSFlexurePanel } from "./us-flexure-panel.mjs";
import { mountUSTensionPanel } from "./us-tension-panel.mjs";
import {isAiscReference,readAiscBenchmarkCSV,mergeAiscProjectSections} from "./aisc-benchmark-sections.mjs";
import {annotationIdentity,annotatedSVG,annotatedPNG} from "./workbench-overlay-export.mjs";
import {COMPONENT_MODES,COMPONENT_METRICS,componentCaseGroup,componentSourceIdentity,componentCaption,componentLink,buildComponentView} from "./workbench-component-overlay.mjs";
import {SIGNED_MODES,SIGNED_STYLES,signedMetrics,namedResultCombos,buildSignedView,signedSampleIdentity,signedSampleCaption,signedSourceLink,signedLegend} from "./workbench-signed-heatmap.mjs";
import {UR_METRICS,UR_DEFAULT_BANDS,UR_STYLES,validateURBands,validateURRange,urLegend,reportedURMetric,availableURMetrics,criticalURRows,urResultLink,urLabel} from "./workbench-ur-heatmap.mjs";
import {LABEL_GROUPS,OVERLAY_PRESETS,normalizeLabelConfig} from "./workbench-overlay-config.mjs";
import {resolveOverlayTarget,targetForControl} from "./workbench-overlay-links.mjs";
import {renderEnvironmentalFactorStaging,renderEnvironmentalResultReview} from "./workbench-environmental-review.mjs";
import {appendCombinationReview} from "./environmental-combination-review.mjs";
import {mountEnvironmentalExternal} from "./workbench-environmental-external.mjs";
import {externalTransferIssues} from "./environmental-external-actions.mjs";
import {environmentalSeismicIssues} from "./environmental-seismic.mjs";
import {environmentalWindIssues} from "./environmental-wind.mjs";
import {mountEnvironmentalLoads} from "./workbench-environmental-loads.mjs";
import {inspectRawWorkbench,assertRawWorkbench,previewRawRepair,applyRawRepair} from "./workbench-raw-contract.mjs";
import { planPortMove, planSectionReassignment, memberPropertyOwner, markMemberPropertyOverride, adjacentFamilySection, planMemberSplit, planBatchMemberReleases, planBatchMemberRotation, selectSimilarMembers, planCopyJointReleases, planBayBracing } from "./workbench-canvas-geometry.mjs";
import { readGenericSupportShapes, generateGenericSupportShape } from "./generic-support-shapes.mjs";
import {recordParametricRecipe} from "./workbench-parametric-study.mjs";
import {mountBuildCalculationCard} from "./workbench-build-card.mjs";
import {mountStudyPanel} from "./workbench-study-panel.mjs";
import {mountSupportApplicability} from "./support-applicability.mjs";
import {supportStripContext} from "./support-local-strip.mjs";
import { canvasSectionRows, resolveCanvasSection, exactCanvasTarget, axisEndpoint, checkVerticalBeamHint } from "./workbench-canvas-authoring.mjs";
import { createCanvasSectionChoices, createSectionMenu, createLatestMemberIndex, createMultiMemberCommandStrip } from "./workbench-selection-cache.mjs";
import { createSupportTemplatePanel } from "./workbench-support-templates.mjs";
import { createSpatialView, findSpatialEntity } from "./workbench-spatial.mjs";
import { openContextMenu, closeContextMenu } from "./context-menu.mjs";
import { renderWorkbenchEntityInspector,patchWorkbenchEntity } from "./workbench-entity-inspector.mjs";
import {renderFoundationDetail,renderSleeperDetail,matKeys,topKeys,starterKeys,patchFoundationRebar,sleeperFaces,sleeperFaceLayout,patchSleeperFaces,availableSiteSupports,stageIsolatedPads,stageLinkedGroundSleeper} from "./workbench-site-detail.mjs";
import { renderMemberLoadEditor } from "./workbench-load-editor.mjs";
import { renderBulkLoadRegister } from "./workbench-bulk-load-register.mjs";
import { renderPipeReactionImport } from "./workbench-pipe-reactions.mjs";
import { actualActionCases, stageSeparateCaseFactors, stagePipeCaseFactors, stageReviewedGravityPair, GRAVITY_PAIR_BASIS, gravityPairMatches } from "./workbench-combination-register.mjs";
import { renderWorkbenchHealth } from "./workbench-health.mjs";
import { renderResultsExplorer,workbenchResultBody,utilizationFor,resultOverlayModes,resultOverlayCombinations,setResultExplorerOverlay,UTILIZATION_KEYS } from "./workbench-results-explorer.mjs";
import {renderOneWayFloorLoads,renderTributaryAreaLoads} from "./workbench-area-loads.mjs";
import {loadCoverageNotice} from "./workbench-result-metrics.mjs";
import {heatExportSource,heatExportPng} from "./workbench-heat-export.mjs";
import {stageArrayGeometry,renderArrayReview,geometryDiff,renderGeometryDiagram} from "./workbench-geometry-preview.mjs";
import { renderAssemblyLibrary } from "./workbench-assembly-library.mjs";
import { renderScheduleReport, canonicalWorkbenchJSON, workbenchSnapshotDigest } from "./workbench-report-schedule.mjs";
import { previewPhysicalStub,applyPhysicalStub,removePhysicalStub,PHYSICAL_STUB_BASIS } from "./workbench-physical-stub.mjs";
import { renderJointContext, incidentJointEnds, jointMemberAxes, renderJointReleasePreview } from "./workbench-joint-editor.mjs";
import { renderJointTemplates,jointTemplateBasis,sameJointTemplateBasis } from "./workbench-joint-templates.mjs";
import { mountFaceGeometryCanvas, renderFaceDemand, renderBaseplateDetail, parsePlateOutline } from "./workbench-connection-detail.mjs";
import { attachMember, attachmentHostOwner, ATTACHMENT_BASIS } from "./workbench-attachment.mjs";
import { memberStation, createMemberLoad } from "./workbench-load-editor.mjs";
import { ARRAY_SECTION_LIMIT, collectArraySections, arraySectionDetails } from "./array-section-picker.mjs";
import { createWorkbenchStore, createEmptyWorkbench, deriveWorkbenchGrid, arrayTemplateChoices, existingTieBasis, savedArrayTopologyId, isParametricSnapshot, arrayStationPortIds, convertedArrayRebuildMessage } from "./workbench-store.mjs";
import {mountSectionCatalogue} from "./section-catalogue-table.mjs";
import {publishedBindings,validateSavedBindings} from "./published-supplement.mjs";
import { saveWorkbenchLocal, listWorkbenchesLocal, loadWorkbenchLocal, deleteWorkbenchLocal } from "./local-store.mjs";

const ROLES = ["column", "post", "hanger", "beam", "girder", "brace", "sleeper", "tie"];
const REL_LABELS = ["Rxi", "Ryi", "Rzi", "Rxj", "Ryj", "Rzj"];
const REL_IDX = [3, 4, 5, 3, 4, 5];
const ENTITY_LABELS = { members: "Member", foundations: "Foundation", sleepers: "Sleeper", supports: "Support",
                        joint_ports: "Joint port", interface_loads: "Load" };
const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
})[c]);

export function attachWorkbenchPanel(host, { getTemplate, start, call, cancel = () => {}, getSections = () => [], getReportSections = getSections, getSectionStatus = () => "", openSectionAuthoring }) {
  const q = (id) => host.querySelector(`[data-wb="${id}"]`);
  const store = createWorkbenchStore(createEmptyWorkbench());
  let shearReceipt=null,shearBusy=false,shearEpoch=0,shearInputRev=-1;

  host.innerHTML = `<h3>3D structural workbench (XYZ)</h3>
  <p class="wb-desktop-help">Click to select · Shift+click or Alt+drag multi-select · drag to orbit · Shift+drag to pan · wheel to zoom · right-click for actions</p>
  <div class="wb-tools">
    <button type="button" data-wb="new-model" class="secondary">New blank model</button>
    <button type="button" data-wb="convert">Convert current template</button>
    <label>Examples <select data-wb="example">
      <option value="">— Industrial prototypes —</option>
      <option value="T1_2Tier_Rack_BS5950">T1: 2-Tier Rack + Overrides/Detach (BS 5950)</option>
      <option value="T2_Mixed_Sleeper_Corridor_EC3">T2: Mixed Sleeper Corridor (EC3/EC2)</option>
      <option value="T3_Equipment_Combined_Footing_Plate2D_EC3">T3: Combined Footing + 2D Plate (EC3/EC2)</option>
      <option value="AUDIT_A5_native_member_diagrams">A5: signed BMD/SFD and displacement benchmark (test)</option>
      <optgroup label="US source benchmarks (test models, not approved designs)">
      <option value="US_F3_W21x48_F3B">F3-1: W21x48 flange local buckling (F.3B)</option>
      <option value="US_F6_W12x58_F5">F6-1: W12x58 minor yielding (F.5)</option>
      <option value="US_E4_WT7x34_E7">E4: WT7x34 axial compression (E.7)</option>
      <option value="US_C1A_DAM_first_order">Chapter C: C.1A first-order reference</option>
      <option value="US_C1A_DAM_second_order">Chapter C: C.1A second-order diagnostic</option>
      <option value="US_H1_interior_maximum">H1: exact interior failure (analytical witness)</option>
      <option value="US_H3_round_HSS_handcheck">H3.1: round HSS torsion (analytical witness)</option>
      <option value="US_H3_combined_high_torque">H3.2: combined round HSS high torsion (test)</option>
      <option value="US_H3_combined_low_torque">H3.2: low torsion H1 branch (test)</option>
      <option value="US_J2_longitudinal_fillet">J2: longitudinal fillet J.1 (test)</option>
      <option value="US_J3_single_bearing_bolt">J3: bearing bolt J.3 (test)</option>
      <option value="US_ACI_square_bearing">ACI 22.8: square bearing hand-check (test)</option>
      <option value="US_ACI_anchor_interaction">ACI 17.8: interaction hand-check (test)</option>
      <option value="US_ACI_square_pad">ACI 13/22: isolated square pad hand-check (test)</option>
      <option value="US_ACI_RC_sleeper">ACI RC simply supported sleeper (test)</option>
      <option value="US_H1_paired_demand_integrity">H1: named-case equilibrium guard (test)</option>
      </optgroup>
    </select></label>
    <label>Open model <input data-wb="file" type="file" accept=".json,application/json"></label>
    <button type="button" data-wb="render">Update view</button>
    <label>Method <select data-wb="method"><option value="linear">Linear Elastic</option><option value="timoshenko">Linear Timoshenko + EC3</option><option value="p_delta">Second-Order P-Delta</option></select></label>
    <label>Frame solver <select data-wb="solver-backend"><option value="python">Python</option><option value="rust">Rust</option></select></label>
    <label>Soil solver <select data-wb="soil-backend"><option value="python">Python</option><option value="rust">Rust</option></select></label>
    <button type="button" data-wb="solve">Solve workbench</button>
    <button type="button" data-wb="cancel" class="secondary">Cancel</button>
    <button type="button" data-wb="save">Export JSON</button>
    <button type="button" data-wb="staad-import-open" class="secondary">Import STAAD (.std)</button>
    <button type="button" data-wb="staad-open" class="secondary">Export STAAD (.std)</button>
    <span class="wb-project-basis" data-wb="project-basis" role="status"></span>
    <button type="button" data-wb="undo" class="secondary" disabled>Undo</button>
    <button type="button" data-wb="redo" class="secondary" disabled>Redo</button>
  </div>
  <details data-wb="shear-panel" class="wb-inspector">
    <summary>Shear-flexible frame · experimental comparison</summary>
    <p data-wb="shear-status" class="wb-health-summary" role="status" aria-live="polite">No comparison.</p>
    <p>3D linear/two-step methods use reviewed shear areas and releases. Corotational methods distinguish rigid joints, one-axis hinges/springs, and explicit biaxial/spherical pins. EB omits shear deformation. Modal/spectrum uses explicit mass and reviewed curves. Review only; no code design qualification.</p>
    <label>Candidate method <select data-wb="shear-method"><option value="linear_shear">XY linear Timoshenko</option><option value="two_step_reference">XY two-step reference</option><option value="corotational">XY corotational equilibrium (meshed)</option><option value="corotational_eb">XY corotational Euler–Bernoulli (no shear deformation)</option><option value="linear_shear_3d">3D linear Timoshenko + releases</option><option value="two_step_reference_3d">3D two-step reference + releases</option><option value="corotational_3d">3D corotational shear-flexible (rigid joint)</option><option value="corotational_eb_3d">3D corotational Euler–Bernoulli (rigid joints)</option><option value="corotational_eb_joints_3d">3D corotational EB + one-axis hinges / rotational springs</option><option value="corotational_eb_pins_3d">3D EB · biaxial / spherical pins</option><option value="spatial_stability_preflight">3D EB · initial stability preflight (pins / eccentric dead force)</option><option value="modal_spectrum_3d">3D modal / project response spectrum</option></select></label>
    <label>Named combination <select data-wb="shear-combination"><option value="">Select explicit combination</option></select></label>
    <label>Mesh subdivisions <select data-wb="shear-subdivisions"><option>1</option><option selected>2</option><option>4</option><option>8</option><option>16</option></select> (corotational / modal mesh)</label>
    <label data-wb="offset-law-label" hidden>Interface load-transfer hypothesis <select data-wb="offset-law"><option value="">Legacy rotating hypothesis (not source-verified)</option><option value="rotating_material_arm">Material arm rotates with member</option><option value="fixed_global_wrench">Fixed global equivalent wrench at target</option></select></label>
    <details data-wb="offset-law-overrides" hidden><summary>Per-interface load-transfer overrides</summary><div data-wb="offset-law-rows"></div></details>
    <p data-wb="shear-area-note">Supply effective areas in mm² with a source. No missing area is guessed.</p>
    <label data-wb="shear-aisc-label"><input data-wb="shear-aisc" type="checkbox"> Use reviewed Bentley W shear areas from source geometry: d×tw (major); 2/3 × 2bf×tf (minor, 3D only)</label>
    <details data-wb="shear-manual"><summary>Manual section area overrides (reviewed source)</summary><div data-wb="shear-area-rows"></div><button type="button" data-wb="save-shear-areas" class="secondary">Save areas for Workbench analysis</button></details>
    <fieldset data-wb="modal-options" hidden><legend>Reviewed mass and response spectrum</legend>
      <label><input type="checkbox" data-wb="modal-steel"> Include section self mass (lumped)</label>
      <label>Modal formulation <select data-wb="modal-formulation"><option value="timoshenko">Timoshenko (reviewed shear areas required)</option><option value="euler_bernoulli">Euler-Bernoulli (explicitly omit shear deformation)</option></select></label>
      <label>Additional nodal mass kg, JSON by exact joint ID<textarea data-wb="modal-masses" rows="3" placeholder='{"joint-id": 1000}'>{}</textarea></label>
      <label>Additional member-station mass records (kg, exact member ID and source)<textarea data-wb="modal-station-masses" rows="4" placeholder='[{"id":"seat-1","member_id":"M1","station_ratio":0.5,"mass_kg":500,"source":"reviewed equipment schedule"}]'>[]</textarea></label>
      <label>Reviewed mass / spectrum source<input type="text" data-wb="modal-source"></label>
      <label>Maximum modes <input data-wb="modal-count" type="number" min="1" max="60" step="1" value="12"></label>
      <label>Participation target (fraction) <input data-wb="modal-target" type="number" min="0.01" max="1" step=".01" value=".9"></label>
      <label>Response spectra JSON by X/Y/Z, [period_s, Sa_m/s²] pairs<textarea data-wb="modal-spectra" rows="4" placeholder='{"X":[[0,0],[1,2]]}'>{}</textarea></label>
      <label>Damping ratio (required for spectrum)<input data-wb="modal-damping" type="number" min="0" max="1" step=".01"></label>
      <label>Modal combination <select data-wb="modal-combine"><option>SRSS</option><option>CQC</option></select></label>
      <label>Direction combination <select data-wb="modal-direction"><option>SRSS</option><option>100/30</option></select></label>
      <p>Empty spectra = frequencies only. Static combination is geometry context, never applied as mass. No missing mass correction, code factors or signed design combinations.</p>
    </fieldset>
    <div class="wb-tools"><button type="button" data-wb="shear-refresh" class="secondary">Refresh model inputs</button><button type="button" data-wb="shear-run">Run comparison</button><button type="button" data-wb="shear-download" disabled>Download comparison JSON</button><button type="button" data-wb="shear-std" disabled>Download shear-enabled STAAD .std</button><button type="button" data-wb="shear-staad-map" disabled>Download STAAD comparison map</button></div>
    <pre data-wb="shear-summary" style="white-space:pre-wrap"></pre>
    <label data-wb="modal-mode-label" hidden>Mode <select data-wb="modal-mode"></select></label>
    <details data-wb="modal-peak-panel" hidden><summary>Unsigned directional support/member peaks</summary><p>Component maxima only; never concurrent signed loads or code design actions. Review spectrum status above.</p><label>Support <select data-wb="modal-support-peak"></select></label><pre data-wb="modal-support-result" style="white-space:pre-wrap"></pre><label>Member <select data-wb="modal-member-peak"></select></label><pre data-wb="modal-member-result" style="white-space:pre-wrap"></pre></details>
    <label>Inspect joint <select data-wb="shear-node"><option value="">Select result joint</option></select></label><pre data-wb="shear-node-result" style="white-space:pre-wrap"></pre>
  </details>
  <details data-wb="uxml-panel" class="wb-inspector"><summary>Structural UXML exchange · source preview</summary><div data-wb="uxml-preview"></div></details>
  <details data-wb="uxml-current-panel" class="wb-inspector"><summary>Current model UXML &amp; analysis metadata</summary><div data-wb="uxml-current"></div></details>
  <details data-wb="uxml-steel-panel" class="wb-inspector"><summary>Steel handover &amp; member schedule</summary><div data-wb="uxml-steel"></div></details>
  <details data-wb="uxml-civil-panel" class="wb-inspector"><summary>Civil handover &amp; baseplate plan</summary><div data-wb="uxml-civil"></div></details>
  <details data-wb="staad-panel" class="wb-inspector">
    <summary>STAAD.Pro analytical export · configurable</summary>
    <p>Frame input only. No STAAD run or code design verification. Configure the output and review any limitations before download.</p>
    <div class="wb-tools">
      <label>Scope <select data-wb="staad-scope"><option value="frame">Frame + loads + combinations (linear)</option><option value="geometry">Geometry, properties and restraints only</option></select></label>
      <label>Second-order source <select data-wb="staad-method"><option value="linear_snapshot">Linear snapshot with warning</option><option value="linear_only">Require linear source</option></select></label>
      <label>Directional springs <select data-wb="staad-springs"><option value="bilateral_snapshot">Bilateral snapshot with warning</option><option value="preserve">Require bilateral source</option></select></label>
      <label>Numeric precision <select data-wb="staad-precision"><option value="roundtrip">Full roundtrip</option><option value="engineering">Engineering (12 significant figures)</option></select></label>
      <label><input type="checkbox" data-wb="staad-print" checked> Include STAAD reactions / forces / displacement print commands</label>
    </div>
    <div class="wb-tools"><button type="button" data-wb="staad-preview">Preview export</button><button type="button" data-wb="staad-close" class="secondary">Close</button></div>
    <p data-wb="staad-status" role="status" aria-live="polite">No preview.</p>
    <pre data-wb="staad-review" style="white-space:pre-wrap"></pre>
    <div data-wb="staad-downloads" hidden>
      <label><input type="checkbox" data-wb="staad-ack"> I reviewed the export scope, warnings and any differences.</label>
      <div class="wb-tools"><button type="button" data-wb="staad-download" disabled>Download .std</button><button type="button" data-wb="staad-map" disabled>Download reconciliation map (.json)</button><button type="button" data-wb="staad-results" disabled>Download matching SteelSections results (.json)</button></div>
      <details><summary>Command file preview (first 80 lines)</summary><pre data-wb="staad-text"></pre></details>
    </div>
  </details>
  <div class="wb-tools" data-wb="view-tools">
    <label>View <select data-wb="view"><option>iso</option><option>rear_iso</option><option>front</option><option>back</option><option>left</option><option>right</option><option>top</option><option>bottom</option></select></label>
    <label>Result <select data-wb="canvas-result-overlay" aria-label="Canvas result overlay" disabled><option value="off">Model</option></select></label>
    <label>Labels <select data-wb="canvas-ur-labels" aria-label="Canvas utilization labels" disabled><option value="priority">Selected + top 10</option><option value="all">All visible</option><option value="off">Off</option></select></label>
    <button data-wb="heat-svg" type="button" disabled class="secondary" aria-label="Export utilization view SVG">UR SVG</button><button data-wb="heat-png" type="button" disabled class="secondary" aria-label="Export utilization view PNG">UR PNG</button>
    <button data-wb="fit" type="button">Fit</button>
    <button data-wb="plus" type="button">Zoom +</button>
    <button data-wb="minus" type="button">Zoom −</button>
    <button data-wb="dual-toggle" type="button" class="secondary">Split Ortho View</button>
    <button data-wb="view-actions" type="button" class="secondary" aria-haspopup="menu">View actions</button>
    <button data-wb="overlay-toggle" type="button" class="secondary" aria-expanded="false" aria-controls="wb-overlay-controls" title="Show or hide overlay controls; display choices remain active">Overlays ▾</button>
    <label>Shared slice <select data-wb="slice-axis"><option value="all">All</option><option value="Z">Z station</option><option value="Y">Y elev</option><option value="X">X grid</option></select></label>
    <select data-wb="slice-station" aria-label="Shared slice station" disabled><option value="">—</option></select>
    <label>Load arrows <select data-wb="load-case"><option value="">Off</option></select></label>
    <label><input type="checkbox" data-wb="show-grid"> Grid</label>
    <label><input type="checkbox" data-wb="input-labels"> Input labels</label>
    <label><input type="checkbox" data-wb="show-flanges" title="Nominal verified repository UB/UC section outlines only; unsupported shapes are omitted"> Flanges</label>
  </div>
  <div class="wb-tools">
    <label>Tool <select data-wb="tool"><option value="select">Select / Pick</option><option value="add-member">Add Member (Snap)</option><option value="connect-ports">Connect Ports</option><option value="add-support">Add Fixed Support</option><option value="move-port">Move port</option><option value="add-load">Add point load</option><option value="inspect-joint">Joint / restraint</option><option value="attach-member">Attach at station</option><option value="physical-stub">Physical stub datum</option></select></label>
    <label>Workplane <select data-wb="plane"><option value="XZ">XZ Plan (Y=off)</option><option value="XY">XY Elev (Z=off)</option><option value="YZ">YZ Sect (X=off)</option></select></label>
    <label>Offset (m) <input data-wb="plane-offset" type="number" step="0.1" value="0" style="width:70px"></label>
    <label>Snap (m) <input data-wb="snap-step" type="number" step="0.05" min="0.01" value="0.1" style="width:70px"></label>
    <button type="button" data-wb="cancel-tool" class="secondary">Clear Pending</button>
  </div>
  <div class="wb-canvas-brush" data-wb="draw-tools">
    <div class="wb-tools"><strong>Draw section</strong>
      <input data-wb="draw-filter" type="search" aria-label="Filter draw sections" placeholder="Filter sections…" style="width:125px">
      <select data-wb="draw-section" aria-label="Active draw section"><option value="">Select exact section</option></select>
      <label>Role <select data-wb="draw-role"><option>beam</option><option>column</option><option>post</option><option>hanger</option><option>girder</option><option>brace</option><option>sleeper</option><option>tie</option></select></label>
      <span class="wb-role-pills" data-wb="draw-role-pills" role="group" aria-label="Quick member role"><button type="button" class="secondary" data-role-pill="column" aria-pressed="false">Column</button><button type="button" class="secondary" data-role-pill="beam" aria-pressed="true">Beam</button><button type="button" class="secondary" data-role-pill="brace" aria-pressed="false">Brace</button><button type="button" class="secondary" data-role-pill="tie" aria-pressed="false">Tie</button></span>
      <label>Rotation ° <input data-wb="draw-rotation" type="number" value="0" step="any" style="width:60px"></label>
      <span data-wb="draw-source" class="muted" role="status"></span>
    </div>
    <div class="wb-tools">
      <button type="button" class="secondary" data-wb="draw-origin">Start at plane origin</button>
      <label>Axis <select data-wb="draw-axis"><option>X+</option><option>X-</option><option>Y+</option><option>Y-</option><option>Z+</option><option>Z-</option></select></label>
      <label>Length mm <input data-wb="draw-length" type="number" min="20" step="any" placeholder="1000" style="width:84px"></label>
      <button type="button" data-wb="draw-exact">Draw exact length</button>
      <label><input type="checkbox" data-wb="draw-chain" checked> Continue from end</label>
    </div>
    <div class="wb-tools" data-wb="support-tools" hidden><label>Analytical restraint <select data-wb="support-intent"><option value="fixed">Fixed (all 6 DOFs)</option><option value="pin">Pin (3 translations)</option></select></label><label>Host orientation <select data-wb="support-orientation"><option value="floor_post">Floor</option><option value="wall_bracket">Wall</option><option value="overhead_hanger">Overhead</option></select></label><span class="muted">Click explicit port; local resistance is not implied.</span></div>
    <div class="wb-tools" data-wb="move-tools" hidden><label>Load datum <select data-wb="move-datum"><option value="">Not chosen / no loads</option><option value="member-i">Keep distance from i</option><option value="member-j">Keep distance from j</option><option value="fraction">Keep span fraction</option><option value="follow-port">Follow port load</option></select></label><label>XYZ mm <input data-wb="move-xyz" placeholder="0, 1000, 0" style="width:130px"></label><button data-wb="move-apply" type="button">Move selected port</button></div>
    <div class="wb-tools" data-wb="draw-snap-choice" hidden><label>Overlapping port <select data-wb="draw-snap" aria-label="Choose explicit snap target"></select></label><button data-wb="draw-confirm-snap" type="button">Use this point</button></div>
  </div>
  <div data-wb="mini-toolbar" class="wb-mini-toolbar" role="toolbar" aria-label="Selection quick actions" hidden></div>
  <div data-wb="heat-legend" class="wb-heat-legend" aria-label="Utilization heat map legend" hidden></div>
  <div class="wb-viewports">
    <div data-wb="canvas" class="wb-canvas-main"></div>
    <div data-wb="canvas2-wrap" class="wb-canvas-side is-tab-hidden">
      <div class="wb-tools" style="margin:.25rem 0">
        <strong>Ortho Reference · Shared slice</strong>
        <select data-wb="view2"><option value="top" selected>top (XZ)</option><option value="front">front (XY)</option><option value="left">left (YZ)</option><option value="iso">iso</option></select>
      </div>
      <div data-wb="canvas2"></div>
    </div>
  </div>
  <div class="wb-status-bar">
    <p data-wb="selection">Select an analytical member or component.</p>
    <span data-wb="hover-coord" class="muted"></span>
  </div>
  <div class="wb-tools">
    <label>Entity type <select data-wb="entity-kind"><option value="">Any</option>${Object.entries(ENTITY_LABELS).map(([key,label])=>`<option value="${key}">${label}</option>`).join("")}</select></label>
    <label>Exact entity ID <input type="text" data-wb="entity-id" autocomplete="off"></label>
    <button type="button" data-wb="find-entity" class="secondary">Select and inspect</button>
  </div>
  <p class="muted" data-wb="glyph-help">Circle: joint port · triangle: support · diamond: target. Arrows: selected-case force direction, not magnitude scaled. Dense projected cues are reduced visually; exact point actions remain in the load register. Purple ring: signed input moment (not rotation direction). Select or zoom for detail.</p>
  <p data-wb="status" role="status">No workbench model loaded.</p>
  <details data-wb="inspector-box">
    <summary>Entity Inspector &amp; 6-DOF Releases</summary>
    <div data-wb="inspector" class="wb-inspector">No entity selected.</div>
    <button type="button" data-wb="related-records" class="secondary">Review related engineering records</button>
  </details>
  <details data-wb="settings-box">
    <summary>Project settings and load combinations</summary>
    <div data-wb="project-settings" class="wb-inspector"></div>
  </details>
  <details data-wb="environmental-loads-box">
    <summary>Environmental loads · wind and seismic</summary>
    <div class="actions wb-env-tabs" role="group" aria-label="Environmental load tools"><button type="button" class="secondary" data-wb="env-basis-tab" aria-pressed="true">Project basis</button><button type="button" class="secondary" data-wb="env-wind-tab" aria-pressed="false">Wind actions</button><button type="button" class="secondary" data-wb="env-seismic-tab" aria-pressed="false">Seismic mass &amp; actions</button><button type="button" class="secondary" data-wb="env-external-tab" aria-pressed="false">External support actions</button></div>
    <div data-wb="environmental-loads" class="wb-inspector"></div>
    <div data-wb="environmental-wind" class="wb-inspector" hidden></div>
    <div data-wb="environmental-seismic" class="wb-inspector" hidden></div>
    <div data-wb="environmental-external" class="wb-inspector" hidden></div>
  </details>
  <details data-wb="bulk-load-box">
    <summary>Pipe-load register · import reactions / paste Excel / CSV</summary>
    <div data-wb="pipe-reaction-import" class="wb-inspector"></div>
    <div data-wb="bulk-load-register" class="wb-inspector"></div>
  </details>
  <details data-wb="health-box">
    <summary>Visual model health · exact port graph</summary>
    <div data-wb="health-register" class="wb-inspector"></div>
  </details>
  <details data-wb="member-loads-box">
    <summary>Member loads · add, duplicate, edit</summary>
    <button type="button" data-wb="review-load-schedule" class="secondary">Review multi-target load schedule</button>
    <div data-wb="member-loads" class="wb-inspector">Select a member to author loads.</div>
  </details>
  <details data-wb="generic-shape-box"><summary>Repository quick shape · exact geometry</summary><div data-wb="generic-shape-editor" class="wb-inspector">Choose a shape from the library.</div></details>
  <details data-wb="study-box"><summary>Parametric H/L and section study</summary><div data-wb="study-editor" class="wb-inspector"></div></details>
  <details data-wb="create-member-box">
    <summary>Create member · exact XYZ and section</summary>
    <div data-wb="create-member-editor" class="wb-inspector"></div>
  </details>
  <details data-wb="physical-stub-box">
    <summary>Physical-offset stub · equivalent first-order actions</summary>
    <button type="button" class="secondary" data-wb="review-native-stub">Review native engineering batch</button>
    <div data-wb="physical-stub-editor" class="wb-inspector"></div>
  </details>
  <details data-wb="support-templates-box">
    <summary>Support templates and additional source criteria</summary>
    <div data-wb="support-templates" class="wb-inspector"></div>
  </details>
  <details data-wb="assembly-library-box">
    <summary>Reusable assemblies · copy, mirror, repeat</summary>
    <div data-wb="assembly-library" class="wb-inspector"></div>
  </details>
  <details data-wb="schedule-report-box">
    <summary>Member schedule, quantities and engineering report</summary>
    <div data-wb="schedule-report" class="wb-inspector"></div>
  </details>
  <details data-wb="attach-box">
    <summary>Attach a member · exact station and length</summary>
    <div data-wb="attach-editor" class="wb-inspector">Select a host member.</div>
  </details>
  <details data-wb="joint-context-box">
    <summary>Joint connectivity and end behaviour</summary>
    <div data-wb="joint-context" class="wb-inspector">Select a joint or member end.</div>
    <div data-wb="baseplate-detail" class="wb-inspector"></div>
  </details>
  <details data-wb="section-catalogue-box">
    <summary>Section catalogue (repository) — use in member / array</summary>
    <p class="muted">Select a row, then choose the target. Member assignment is an undoable edit; array fields are staged until Build / Update Array. Project grade and design settings are unchanged.</p>
    <div class="wb-tools"><label>Import AISC v16 W benchmark profiles (local CSV) <input data-wb="aisc-source-file" type="file" accept=".csv,text/csv"></label></div>
    <p class="muted">13 exact W-profiles, elastic analysis only. Use the <a href="https://github.com/cmccomb/structural-shapes/tree/afacff69cc69fb098d8eee6a26b11022a81a5c50/data" target="_blank" rel="noopener noreferrer">pinned third-party extract</a>. Data stays in this project; no AISC design qualification or automatic source refresh.</p>
    <p data-wb="aisc-import-status" role="status"></p>
    <div data-wb="section-catalogue"></div>
  </details>
  <details data-wb="arrays-box">
    <summary>2D Section Array Builder (Irregular Stations, Ties, Overrides &amp; Detach)</summary>
    <div class="wb-array-grid">
      <label>Array ID <input data-wb="arr-id" value="RACK1"></label>
      <label style="grid-column:span 2">Array topology <select data-wb="arr-template">${arrayTemplateChoices.map(([id,label]) => '<option value="' + id + '">' + label + '</option>').join("")}</select></label>
      <label>Plane <select data-wb="arr-plane"><option value="XY">XY (extrude Z)</option><option value="YZ">YZ (extrude X)</option><option value="XZ">XZ (extrude Y)</option></select></label>
      <label>Height (m) <input data-wb="arr-height" type="number" step="0.1" value="3.0"></label>
      <label>Width (m) <input data-wb="arr-width" type="number" step="0.1" value="2.4"></label>
      <label>Tiers <input data-wb="arr-tiers" type="number" min="1" max="6" value="1"></label>
      <label style="grid-column:span 2">Goalpost tier elevations (m; comma-separated; blank = equal)<input data-wb="arr-tier-heights" placeholder="e.g. 3, 5.5"></label>
      <label>Section family filter <select data-wb="arr-section-family"><option value="">All families</option></select></label>
      <label style="grid-column:span 2">Post / hanger section <input data-wb="arr-post" list="wb-array-section-list" value="UC 152x152x30" aria-describedby="wb-array-post-note"><small class="muted" id="wb-array-post-note" data-wb="arr-post-note"></small></label>
      <label style="grid-column:span 2">Beam / arm section <input data-wb="arr-beam" list="wb-array-section-list" value="UB 203x133x25" aria-describedby="wb-array-beam-note"><small class="muted" id="wb-array-beam-note" data-wb="arr-beam-note"></small></label>
      <datalist id="wb-array-section-list" data-wb="arr-section-list"></datalist>
      <p class="muted" style="grid-column:1 / -1" data-wb="arr-catalog-status" aria-live="polite"></p>
      <p class="muted" style="grid-column:1 / -1">Wall arm uses width as its span and XY only. Floor and overhead layouts use XY or YZ so Y remains vertical. Existing XZ arrays are retained as legacy geometry, not qualified templates. Use a new Array ID to change topology or reorient a legacy XZ array.</p>
      <label style="grid-column:span 2">Stations (comma m) <input data-wb="arr-stations" value="0, 4.5, 10, 14"></label>
      <label class="check"><input type="checkbox" data-wb="arr-ties" checked> Longitudinal Ties</label>
      <label style="grid-column:span 2">New ties section (optional) <input data-wb="arr-tie-section" list="wb-array-section-list" placeholder="Use compatible saved basis / beam for new array"></label>
      <label style="grid-column:span 2">New ties end policy <select data-wb="arr-tie-mode"><option value="auto">Use compatible saved basis / pinned for new array</option><option value="pinned">Explicit pinned tie</option><option value="rigid">Explicit rigid tie</option></select></label>
      <p class="muted" style="grid-column:1 / -1" data-wb="arr-tie-basis">New array: ties use current beam section and pinned ends unless changed. Existing exact tie properties are retained; changes apply to new ties only.</p>
      <label class="check"><input type="checkbox" data-wb="arr-brace"> Knee Braces</label>
      <label style="grid-column:span 2">Knee brace section <input data-wb="arr-brace-section" list="wb-array-section-list" value="EA 75x75x8"></label><label>Knee offset (m) <input data-wb="arr-brace-offset" type="number" step="any" value="0.45"></label>
      <div class="actions"><button type="button" class="secondary" data-wb="arr-load-settings">Load saved array settings</button><button type="button" class="secondary" data-wb="arr-preview">Preview exact array</button><button type="button" data-wb="arr-build">Build / Update Array</button></div>
    </div>
    <section data-wb="arr-review" class="wb-geometry-review" aria-live="polite" hidden></section><button type="button" data-wb="arr-apply-preview" hidden disabled>Apply reviewed array</button>
    <div data-wb="arr-instances" class="saved-list" style="margin-top:.5rem"></div>
  </details>
  <details data-wb="sleeper-box"><summary>Sleeper endpoint restraints (local axes)</summary>
    <button type="button" class="secondary" data-wb="review-native-sleeper">Review native engineering batch</button>
    <p class="muted">Left = P1; right = P2. Axial and torsion: rigid restraint at selected ends. Transverse: both simple pins or none. Legacy unspecified is not verified. Vertical support is unchanged; no hold-down or warping resistance implied.</p>
    <div data-wb="sleeper-create"></div><div data-wb="sleeper-selector"></div><div data-wb="sleeper-detail" class="wb-site-detail"></div><details><summary>Selected sleeper · dimensions and soil</summary><div data-wb="sleeper-site-inputs"></div></details><div data-wb="sleeper-restraints"></div><div data-wb="sleeper-rebar"></div><div data-wb="sleeper-transfer"></div>
  </details>
  <details data-wb="foundation-rebar-box"><summary>Foundation reinforcement and pedestal starter bars</summary>
    <button type="button" class="secondary" data-wb="review-native-foundation">Review native engineering batch</button>
    <p class="muted">Blank groups remain unspecified. All dimensions mm. Bottom mat values are used for punching; starter bars define a symmetric perimeter layout. Development, links, shear and torsion still require separate assessment.</p>
    <div data-wb="trench-review"></div><div data-wb="trench-shell"></div><div data-wb="foundation-create"></div><div data-wb="foundation-selector"></div><div data-wb="foundation-detail" class="wb-site-detail"></div><details><summary>Selected foundation · dimensions and soil</summary><div data-wb="foundation-site-inputs"></div></details><div data-wb="foundation-rebar"></div>
  </details>
  <details data-wb="joint-box"><summary>Non-baseplate connection groups</summary>
    <button type="button" class="secondary" data-wb="review-native-joint">Review native engineering batch</button>
    <p class="muted">Select a member end at an internal joint. Normal/u/v are successive right-handed axes in the end-local system (i: x/y/z; j: -x/y/-z). Coordinates and face offsets in mm. Enter only actual effective weld lines or bolt centres and documented capacities; no assumed geometry or stiffness.</p>
    <div class="wb-tools">
      <label>Member ID <input data-wb="joint-member" list="wb-joint-members"></label><datalist id="wb-joint-members"></datalist>
      <button type="button" data-wb="joint-use-selected">Use selected member</button>
      <label>End <select data-wb="joint-end"><option>i</option><option>j</option></select></label>
      <button type="button" data-wb="joint-load">Load connection</button>
      <span data-wb="joint-bound" class="muted"></span>
    </div>
    <div class="wb-tools">
      <label>Type <select data-wb="joint-type"><option value="">Select</option><option value="weld">Fillet weld group</option><option value="bolt">Bolt group</option><option value="us_longitudinal_fillet">AISC J2 · two longitudinal fillets</option><option value="us_single_bearing_bolt">AISC J3 · single Group 120 N bolt</option><option value="us_eccentric_bearing_group">AISC J3 · eccentric planar bolt group</option><option value="us_eccentric_fillet_group">AISC J2 · eccentric planar weld group</option></select></label>
      <label>Plane normal <select data-wb="joint-plane"><option value="">Select</option><option value="x">End face x</option><option value="y">Side y</option><option value="z">Side z</option></select></label>
      <label>Offset n,u,v (mm) <input data-wb="joint-offset" placeholder="e.g. 0,0,0"></label>
      <label>Resistance reference <input data-wb="joint-reference"></label>
    </div>
    <div data-wb="joint-demand"></div>
    <details data-wb="joint-plate-outline"><summary>Documented plate outline (optional)</summary>
      <p class="muted" data-wb="joint-plate-scope">Actual plate edges relative to the selected face force origin. Display only; no edge, spacing, plate or web resistance inferred.</p>
      <div class="wb-entity-fields">
        <label>u minimum (mm)<input type="number" step="any" data-wb="joint-plate-umin"></label>
        <label>u maximum (mm)<input type="number" step="any" data-wb="joint-plate-umax"></label>
        <label>v minimum (mm)<input type="number" step="any" data-wb="joint-plate-vmin"></label>
        <label>v maximum (mm)<input type="number" step="any" data-wb="joint-plate-vmax"></label>
        <label>Plate outline reference<input data-wb="joint-plate-reference"></label>
      </div>
    </details>
    <div data-wb="joint-templates"></div>
    <div data-wb="joint-template-review" hidden><label><input type="checkbox" data-wb="joint-template-confirm"> I reviewed the actual effective geometry, declared outline and face datum; resistance values have a documented basis. For AISC J2/J3 I confirm the selected sole load path, actual connection conditions and material references.</label><button type="button" data-wb="joint-template-discard" class="secondary">Discard staged geometry</button></div>
    <div data-wb="joint-geometry-table"></div>
    <details><summary>Advanced: geometry coordinate text</summary><label data-wb="joint-geometry-label">Effective geometry rows<textarea data-wb="joint-geometry" rows="4" placeholder="Each line: u1,v1,u2,v2 (weld) or u,v (bolt)"></textarea></label></details>
    <div data-wb="joint-parameters" class="wb-tools"></div>
    <label data-wb="joint-bearing-wrap" hidden>Optional connected-part bearing capacities (kN): part, u+, u-, v+, v-. Blank directional capacity stays unspecified. Review every connected section above before applying; geometry or grade changes require reconfirmation.
      <textarea data-wb="joint-bearing" rows="3" placeholder="one connected part per row; capacities from design reference"></textarea>
    </label>
    <button type="button" data-wb="joint-apply">Apply / reconfirm connection</button>
    <button type="button" data-wb="joint-remove" class="secondary">Remove assignment</button>
    <div data-wb="joint-list" class="wb-inspector"></div>
  </details>
  <details data-wb="local-box">
    <summary>Local Workbench Models (v2)</summary>
    <div class="wb-tools">
      <button type="button" data-wb="save-local" class="secondary">Save Workbench Locally</button>
      <button type="button" data-wb="save-revision" class="secondary">Keep separate revision snapshot</button>
      <p class="muted">Save updates the named project slot. Keep separate revision snapshot retains an independent exact model.</p>
      <button type="button" data-wb="export-storage-recovery" class="secondary" hidden>Export current model JSON</button>
    </div>
    <p data-wb="storage-status" role="status" class="muted"></p>
    <div data-wb="saved-list" class="saved-list"></div>
  </details>
  <details data-wb="json-box"><summary>Editable canonical model JSON</summary><p class="muted">Optional Eurocode column-base compression inputs: edit each support's <code>baseplate.ec3_compression</code>. Supply fck_mpa, plate_fy_mpa, grout_fck_mpa, grout_thickness_mm, alpha_cc, gamma_c, gamma_m0, sqrt_ac1_ac0 and basis_reference. This does not assess anchors, shear transfer or welds.</p><textarea data-wb="json" rows="14" aria-label="Workbench model JSON"></textarea><div data-wb="raw-repair-review"></div></details>
  <details open data-wb="results-box"><summary>Analysis results and domain coverage</summary><p data-wb="result-headline" class="wb-health-summary">No current analysis.</p><section data-wb="component-source" class="wb-ur-source" tabindex="0" aria-label="Read-only component result source" hidden></section><section data-wb="signed-source" class="wb-ur-source" tabindex="0" aria-label="Read-only signed result source" hidden></section><section data-wb="ur-source" class="wb-ur-source" tabindex="0" aria-label="Read-only reported UR source" hidden></section><div data-wb="results-explorer" class="wb-results-explorer"></div><details data-wb="environmental-result-details"><summary>Environmental concurrent results · signed base actions &amp; connection demands</summary><div data-wb="environmental-result-review" class="wb-inspector"></div></details><details><summary>Full engineering coverage (Equilibrium · Steel · Connections · Foundations · Sleepers)</summary><div data-wb="coverage-summary" class="wb-inspector" style="margin:.4rem 0">No analysis run yet.</div></details><div class="actions"><button type="button" data-wb="show-raw" hidden>Show raw analysis JSON</button><button type="button" data-wb="download-result" hidden>Download full analysis JSON</button></div><pre data-wb="result"></pre></details>`;

  // Reparent the single existing controls into a bounded desktop workspace,
  // rather than duplicate editors or create divergent state.
  const hud = document.createElement("aside");
  hud.className = "wb-hud"; hud.setAttribute("aria-label", "Contextual engineering inspector");
  const hudHeader=document.createElement("div");hudHeader.className="wb-hud-head";
  hudHeader.innerHTML='<div class="wb-hud-title"><strong>Context inspector</strong><span class="wb-hud-size"><button type="button" data-wb="hud-wide" class="secondary" aria-pressed="false" aria-label="Widen inspector">Wide</button><button type="button" data-wb="hud-collapse" class="secondary" aria-expanded="true" aria-label="Collapse context inspector to right" title="Collapse inspector to right">Hide ▶</button></span></div><nav class="wb-workflow-nav" aria-label="Engineering workflow"></nav><div class="wb-workflow-tools"><span class="wb-workflow-caption" data-wb="workflow-caption">Model tools</span><button type="button" class="secondary wb-tools-prev" aria-label="Scroll to earlier tools">◀</button><nav class="wb-hud-nav" aria-label="Inspector sections" tabindex="0"></nav><button type="button" class="secondary wb-tools-next" aria-label="Scroll to more tools">▶</button></div>';
  const hudBody=document.createElement("div");hudBody.className="wb-hud-body";
  const stage=document.createElement("div");stage.className="wb-stage";
  const workspace=document.createElement("div");workspace.className="wb-desktop-workspace";
  const palette=document.createElement("aside");palette.className="wb-brush-palette";palette.setAttribute("aria-label","Section and quick shape library");
  palette.innerHTML='<div class="wb-palette-title"><strong>Section library</strong><button type="button" class="secondary" data-wb="palette-hide" aria-expanded="true" aria-label="Collapse section library to left" title="Collapse library to left">◀</button></div><div data-wb="palette-picker"></div><div data-wb="palette-cards"></div><button type="button" data-wb="brush-draw" class="secondary">Draw with selected section</button><button type="button" data-wb="brush-apply-selected" class="secondary">Apply brush to selected member</button><hr><strong>Quick shapes</strong><div data-wb="generic-shapes" class="wb-inspector">Loading repository shapes…</div>';
  const nodes=Array.from(host.children);
  host.classList.add("wb-r3");
  const projectBar=nodes.find(node=>node.classList.contains("wb-tools"));
  projectBar.classList.add("wb-project-toolbar");
  const viewport=q("canvas").closest(".wb-viewports");
  const toolBar=q("tool").closest(".wb-tools");
  const finder=q("entity-kind").closest(".wb-tools");
  const resultBox=q("results-box");
  const lookup=document.createElement("details");lookup.className="wb-lookup";
  lookup.innerHTML="<summary>Find entity by ID</summary>"; lookup.open=true;
  lookup.append(finder);
  hudHeader.append(q("selection"), lookup);
  // At compact desktop viewports the leading solve action stays visible and
  // remaining controls are explicitly scrollable rather than silently clipped.
  // Solve, active method and cancel never depend on the project scroll position.
  const analysisActions=document.createElement("div");analysisActions.className="wb-pinned-analysis";analysisActions.setAttribute("role","group");analysisActions.setAttribute("aria-label","Analysis and viewport");
  const methodLabel=q("method").closest("label");
  const canvasFocusButton=document.createElement("button");canvasFocusButton.type="button";canvasFocusButton.className="secondary";canvasFocusButton.dataset.wb="canvas-focus";canvasFocusButton.textContent="Focus canvas";canvasFocusButton.setAttribute("aria-pressed","false");
  const benchmarkButton=document.createElement("button");
  benchmarkButton.type="button";benchmarkButton.className="secondary wb-benchmark-icon";benchmarkButton.dataset.wb="benchmark-icon";
  benchmarkButton.title="Engineering benchmark library";benchmarkButton.setAttribute("aria-label","Open benchmark library");
  benchmarkButton.innerHTML='<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 21V5h14v16H5Z M8 15l3-3 3 2 3-5 M8 18h9 M9 3h6v4H9Z"/></svg><span>Benchmarks</span>';
  analysisActions.append(q("solve"),q("cancel"),methodLabel,benchmarkButton,canvasFocusButton,q("staad-import-open"));
  benchmarkButton.onclick=()=>{showHud("settings-box");const panel=q("project-settings").querySelector("[data-bentley-register]");if(panel){const heading=panel.querySelector("summary");heading?.scrollIntoView({block:"start",inline:"nearest"});heading?.focus({preventScroll:true});panel.openBenchmark();}};
  let canvasFocused=false;
  function setCanvasFocus(value){canvasFocused=Boolean(value);host.classList.toggle("wb-canvas-focus",canvasFocused);canvasFocusButton.setAttribute("aria-pressed",String(canvasFocused));canvasFocusButton.textContent=canvasFocused?"Restore workspace":"Focus canvas";}
  canvasFocusButton.onclick=()=>setCanvasFocus(!canvasFocused);
  for(const [id,short] of [["new-model","New model"],["convert","Convert template"],["staad-open","Export STAAD"]]){
    const b=q(id);b.setAttribute("aria-label",b.textContent);b.title=b.textContent;b.textContent=short;
  }
  projectBar.tabIndex=0;projectBar.setAttribute("aria-label","Project and analysis actions");
  function toolStrip(node,label){
    const wrap=document.createElement("div");wrap.className="wb-tool-strip";
    node.setAttribute("aria-label",label);wrap.append(node);return wrap;
  }
  const projectBasisNode=q("project-basis");mountExampleSearch(q("example"));q("file").closest("label").classList.add("wb-compact-file"); // Capture before toolStrip detaches the toolbar.
  const projectStrip=toolStrip(projectBar,"project controls");projectStrip.classList.add("wb-project-strip");
  const projectContext=document.createElement("div");projectContext.className="wb-project-context";
  const projectStatus=document.createElement("span");projectStatus.dataset.wb="workspace-state";projectStatus.setAttribute("role","status");
  projectContext.append(projectBasisNode,projectStatus);projectStrip.prepend(projectContext,analysisActions);host.append(projectStrip);
  const overlayBar=document.createElement("div");overlayBar.className="wb-overlay-bar";overlayBar.id="wb-overlay-controls";overlayBar.hidden=true;
  q("overlay-toggle").onclick=()=>{const show=overlayBar.hidden;overlayBar.hidden=!show;q("overlay-toggle").setAttribute("aria-expanded",String(show));q("overlay-toggle").textContent=show?"Overlays ▴":"Overlays ▾";if(!show){q("overlay-settings").open=false;q("signed-case-details").open=false;}};
  overlayBar.innerHTML=`<div class="wb-overlay-strip"><button type="button" class="secondary wb-overlay-scroll" data-wb="overlay-scroll-left" aria-label="Scroll overlay controls left">◀</button><div class="wb-overlay-main">
    <label>Overlay preset <select data-wb="overlay-preset" aria-label="Overlay preset"><option value="custom">Custom</option><option value="model">Model</option><option value="loads">Loads</option><option value="strength">Strength</option><option value="strength-ur">Strength · numeric UR</option><option value="service">Serviceability</option><option value="actions">Actions · station</option><option value="service-values">Service · nodal values</option><option value="support-values">Support · signed values</option><option value="connections">Connections · model</option><option value="connection-results">Connections · results</option></select></label>
    <label>Result layer <select data-wb="overlay-mode" aria-label="Canvas result layer"><option value="off">Off</option></select></label>
    <label data-wb="component-metric-wrap" hidden>Component metric <select data-wb="component-metric" aria-label="Component result metric"></select></label><label data-wb="signed-metric-wrap" hidden>Metric <select data-wb="signed-metric" aria-label="Signed result metric"></select></label><label data-wb="signed-direction-wrap" hidden>Direction <select data-wb="signed-direction" aria-label="Signed reaction direction"><option value="structure">Support on structure</option><option value="support">Load on support</option></select></label>
    <div data-wb="signed-envelope-options" class="wb-signed-envelope-controls" hidden><label>Envelope <select data-wb="signed-envelope" aria-label="Sampled envelope type"><option value="minmax">Sampled min/max</option><option value="absolute">Sampled max absolute</option></select></label><details data-wb="signed-case-details" class="wb-overlay-settings"><summary>ULS cases</summary><div class="wb-overlay-settings-panel wb-signed-cases-popover"><fieldset data-wb="signed-case-list"><legend>Named ULS combinations in envelope</legend></fieldset></div></details></div>
    <label data-wb="ur-metric-wrap" hidden>UR metric <select data-wb="ur-metric" aria-label="Reported UR metric"></select></label><div data-wb="ur-nav" class="wb-ur-nav" hidden><button type="button" data-wb="ur-prev" class="secondary" aria-label="Previous critical member">◀</button><button type="button" data-wb="ur-next" class="secondary" aria-label="Next critical member">Critical ▶</button><span data-wb="ur-count"></span></div>
    <label data-wb="overlay-combo-wrap" hidden>Combo <select data-wb="overlay-combo" aria-label="Canvas overlay combination"></select></label>
    <label data-wb="overlay-scale-wrap" hidden>Scale <select data-wb="overlay-scale" aria-label="Canvas displacement scale"><option value="1">1×</option><option value="10">10×</option><option value="25">25×</option><option value="50">50×</option><option value="100">100×</option></select></label>
    <details data-wb="overlay-settings" class="wb-overlay-settings"><summary>Labels &amp; filters</summary><div class="wb-overlay-settings-panel">
      <label>Scope <select data-wb="overlay-scope" aria-label="Label scope"><option value="selected">Selected</option><option value="visible">Visible overview</option><option value="critical">Reported critical</option></select></label>
      <label>Font <select data-wb="overlay-font" aria-label="Label font size"><option value="9">Small</option><option value="11" selected>Normal</option><option value="13">Large</option></select></label>
      <label>Density <select data-wb="overlay-density" aria-label="Label density limit"><option value="24">Sparse (24)</option><option value="48" selected>Normal (48)</option><option value="72">Dense (72)</option></select></label>
      <fieldset><legend>Independent label groups</legend><label><input type="checkbox" data-wb="overlay-group-model" checked> Model</label><label><input type="checkbox" data-wb="overlay-group-restraints" checked> Restraints / releases</label><label><input type="checkbox" data-wb="overlay-group-loads" checked> Loads</label><label><input type="checkbox" data-wb="overlay-group-sources" checked> Environmental sources</label><label><input type="checkbox" data-wb="overlay-group-connections" checked> Joint IDs</label><label><input type="checkbox" data-wb="overlay-group-results" checked> Reported result labels</label></fieldset>
      <fieldset data-wb="ur-options" hidden><legend>UR display only</legend><label>Blue ≤ <input type="number" data-wb="ur-band-0" aria-label="Blue upper UR band" step=".01" value=".5"></label><label>Teal ≤ <input type="number" data-wb="ur-band-1" aria-label="Teal upper UR band" step=".01" value=".8"></label><label>Yellow ≤ <input type="number" data-wb="ur-band-2" aria-label="Yellow upper UR band" step=".01" value=".95"></label><p class="muted">Orange ≤ 1; red &gt; 1. Engineering status is unchanged.</p><label>Display window <select data-wb="ur-range" aria-label="UR display window"><option value="auto">Auto</option><option value="fixed">Fixed range</option></select></label><label>From <input data-wb="ur-min" type="number" step="any" min="0" value="0" aria-label="UR display minimum"></label><label>To <input data-wb="ur-max" type="number" step="any" min="0" value="1" aria-label="UR display maximum"></label><p class="muted">Outside window is grey; engineering failure / review patterns retained. Exact values are never clipped.</p></fieldset>
      <fieldset data-wb="signed-options" hidden><legend>Sample display only</legend><label>Display scale <select data-wb="signed-scale" aria-label="Signed display scale"><option value="auto">Auto max magnitude</option><option value="fixed">Fixed max magnitude</option></select></label><label>Fixed maximum <input type="number" min="0" step="any" value="1" data-wb="signed-max" aria-label="Signed display maximum"></label><label><input type="checkbox" data-wb="signed-absolute"> Absolute color scale (labels remain signed)</label><p class="muted">Only returned samples. Fixed scales clip color bins, never reported signed values.</p></fieldset>
      <fieldset><legend>Annotated view export</legend><label>Canvas appearance <select data-wb="canvas-theme" aria-label="Canvas appearance"><option value="light">Light</option><option value="dark">Dark</option></select></label><label>Export viewport <select data-wb="annotation-viewport" aria-label="Annotation viewport"><option value="primary">Main canvas</option><option value="secondary">Secondary canvas (when split)</option></select></label><div class="wb-ur-nav"><button type="button" class="secondary" data-wb="annotation-svg">Export SVG</button><button type="button" class="secondary" data-wb="annotation-png">Export PNG</button></div><p class="muted">Current visible canvas, exact metadata and legend; PNG at 2×. No model changes.</p></fieldset>
      <label>Arrow range <select data-wb="overlay-range" aria-label="Reaction arrow range"><option value="auto">Auto</option><option value="fixed">Fixed max kN</option></select></label><label>Max kN <input data-wb="overlay-range-max" aria-label="Reaction arrow maximum kN" type="number" min="0" step="any" placeholder="Positive kN"></label>
      <p class="muted">Overview shows representative labels; select for complete fields. Fixed arrow range clips visual lengths only; numeric heatmap ranges follow quantitative result layers.</p>
    </div></details>
    <span data-wb="overlay-notice" class="wb-overlay-notice" role="status">Solve for result layers</span>
  </div><button type="button" class="secondary wb-overlay-scroll" data-wb="overlay-scroll-right" aria-label="Scroll overlay controls right">▶</button></div><div class="wb-overlay-legend" data-wb="overlay-legend" aria-label="Canvas result legend" hidden></div>`;
  const heatLegend=q("heat-legend"),heatDisclosure=document.createElement("details"),heatSummary=document.createElement("summary");heatDisclosure.className="wb-heat-disclosure";heatDisclosure.dataset.wb="heat-disclosure";heatDisclosure.open=true;heatDisclosure.hidden=true;heatSummary.textContent="Heat-map legend / filters (collapse to enlarge canvas)";heatDisclosure.append(heatSummary,heatLegend);
  new MutationObserver(()=>{heatDisclosure.hidden=heatLegend.hidden;}).observe(heatLegend,{attributes:true,attributeFilter:["hidden"]});
  stage.append(toolStrip(q("view-tools"),"view controls"),toolStrip(toolBar,"model tools"),overlayBar,q("draw-tools"),q("mini-toolbar"),heatDisclosure,viewport,q("glyph-help"),q("hover-coord"),q("status"));
  for(const node of nodes) if(node.tagName==="DETAILS") hudBody.append(node);
  for(const node of nodes) if(node.classList.contains("wb-status-bar")) node.remove();
  const restore=document.createElement("button");
  restore.className="secondary wb-hud-reopen wb-side-reopen";restore.type="button";restore.textContent="◀ Context inspector";
  restore.setAttribute("aria-label","Expand context inspector from right");restore.title="Expand inspector from right";restore.dataset.wb="hud-restore";
  restore.hidden=true;workspace.append(restore);
  hud.append(hudHeader,hudBody);workspace.append(palette,stage,hud);host.append(workspace);
  // All inspector tools use the same non-modal window manager. Original
  // controls move with stable return anchors; multiple tools may stay open.
  const dockButton=document.createElement("button");
  dockButton.type="button";dockButton.className="secondary";dockButton.dataset.wb="dock-toggle";
  dockButton.setAttribute("aria-label","Float active inspector panel");dockButton.title="Open active tool as always-on-top popup (D)";
  hudHeader.querySelector(".wb-hud-size").prepend(dockButton);
  const resize=document.createElement("div");resize.className="wb-hud-resize";resize.tabIndex=0;resize.setAttribute("role","separator");resize.setAttribute("aria-label","Resize context inspector");resize.setAttribute("aria-orientation","vertical");workspace.append(resize);
  const popups=new Map();let clauseDockMode=false,windowZ=1400;
  function syncDockButton(){
    const open=popups.has(activeHudKey);dockButton.setAttribute("aria-pressed",String(open));dockButton.textContent=open?"↙ Return":"↗ Popup";
  }
  function syncInspectorVisibility(){
    for(const child of Array.from(hudBody.children)){
      const key=child.dataset.wb;
      const visible=key===activeHudKey||activeHudKey==="local-box"&&key==="json-box"||
        clauseDockMode&&activeHudKey==="results-box"&&popups.has("results-box")&&key==="inspector-box";
      child.classList.toggle("wb-hud-panel-hidden",!visible);
      // Files has a separate advanced JSON disclosure; preserve its user-controlled state.
      if(visible&&key!=="json-box")child.open=true;
    }
  }
  function setDock(open,key=activeHudKey,automatic=false){
    const existing=popups.get(key);
    if(!open){existing?.close();return;}
    if(existing){existing.focus();return;}
    const box=q(key);if(!box||box.parentElement!==hudBody)return;
    if(key!==activeHudKey){
      if(key==="member-loads-box")refreshMemberLoadContext(store.getModel());
      if(key==="attach-box")refreshAttachContext(store.getModel());
      if(key==="joint-context-box")renderJointCurrent();
    }
    const nodes=[box];if(key==="local-box"&&q("json-box")?.parentElement===hudBody)nodes.push(q("json-box"));
    const anchors=nodes.map(node=>{const anchor=document.createComment("popup return "+node.dataset.wb);node.before(anchor);return anchor;});
    const popup=createFloatingPanel(host,{key,offset:popups.size*24,automatic,onRaise:panel=>panel.style.zIndex=String(++windowZ),onReturn:()=>{
      nodes.forEach((node,i)=>anchors[i].replaceWith(node));popups.delete(key);
      if(key==="results-box")clauseDockMode=false;
      syncInspectorVisibility();syncDockButton();if(activeHudKey===key&&!canvasFocused){collapseHud(false);dockButton.focus({preventScroll:true});}
    }});
    popups.set(key,popup);popup.open(nodes,box.querySelector("summary")?.textContent||"Engineering tool");
    syncInspectorVisibility();syncDockButton();
    if(clauseDockMode&&key==="results-box"){syncInspectorClauseHighlights();queueTraceClearance();}
  }
  dockButton.onclick=()=>setDock(!popups.has(activeHudKey));
  const sizeHud=px=>workspace.style.setProperty("--ir-hud-manual",Math.max(280,Math.min(Math.floor(workspace.clientWidth*.48),Math.round(px)))+"px");
  resize.addEventListener("pointerdown",e=>{resize.setPointerCapture(e.pointerId);e.preventDefault();});
  resize.addEventListener("pointermove",e=>{if(resize.hasPointerCapture(e.pointerId))sizeHud(workspace.getBoundingClientRect().right-e.clientX);});
  resize.addEventListener("keydown",e=>{if(["ArrowLeft","ArrowRight"].includes(e.key)){e.preventDefault();sizeHud(hud.getBoundingClientRect().width+(e.key==="ArrowLeft"?20:-20));}});
  const palettePicker=q("palette-picker");palettePicker.append(q("draw-filter"),q("draw-section"),q("draw-source"));
  const family=document.createElement("select");family.setAttribute("aria-label","Section family");family.dataset.wb="draw-family";palettePicker.prepend(family);
  const openPalette=document.createElement("button");openPalette.type="button";openPalette.className="secondary wb-palette-reopen wb-side-reopen";openPalette.textContent="Section library ▶";openPalette.setAttribute("aria-label","Expand section library from left");openPalette.title="Expand library from left";openPalette.dataset.wb="palette-restore";openPalette.hidden=true;workspace.prepend(openPalette);
  function collapsePalette(collapsed){workspace.classList.toggle("wb-palette-hidden",collapsed);openPalette.hidden=!collapsed;q("palette-hide").setAttribute("aria-expanded",String(!collapsed));}
  q("palette-hide").onclick=()=>{collapsePalette(true);openPalette.focus();};
  openPalette.onclick=()=>{collapsePalette(false);q("palette-hide").focus();};
  const layoutButton=document.createElement("button");layoutButton.type="button";layoutButton.className="secondary";
  layoutButton.dataset.wb="layout-profile";layoutButton.title="Switch between standard and canvas-first working layouts";analysisActions.append(layoutButton);
  const displayDisclosure=mountDisplayDisclosure(q("view-tools"),[q("heat-svg"),q("heat-png"),q("slice-axis").closest("label"),q("slice-station"),q("load-case").closest("label"),q("show-grid").closest("label"),q("input-labels").closest("label"),q("show-flanges").closest("label")]);
  let compactLayout=false,paletteWasCollapsed=false;
  // Preserve a single direct set of file controls, with the less frequent
  // template conversion and STAAD export reachable together at tight widths.
  const projectDisclosure=mountDisplayDisclosure(projectBar,[q("convert"),q("staad-open")],"Project tools");
  const narrowProject=matchMedia("(max-width:1000px)");
  const syncProjectDensity=()=>projectDisclosure.setCompact(narrowProject.matches);
  narrowProject.addEventListener("change",syncProjectDensity);syncProjectDensity();
  const narrowDisplay=matchMedia("(max-width:1155px)");
  const syncDisplayDensity=()=>displayDisclosure.setCompact(compactLayout||narrowDisplay.matches,compactLayout?8:4);
  narrowDisplay.addEventListener("change",syncDisplayDensity);
  function setLayoutProfile(compact,{remember=true}={}){
    if(compact!==compactLayout){
      if(compact){paletteWasCollapsed=workspace.classList.contains("wb-palette-hidden");collapsePalette(true);}
      else collapsePalette(paletteWasCollapsed);
      compactLayout=compact;
    }
    syncDisplayDensity();host.classList.toggle("wb-canvas-first",compactLayout);
    layoutButton.setAttribute("aria-pressed",String(compactLayout));layoutButton.textContent=compactLayout?"Standard layout":"Canvas-first";
    if(remember)try{localStorage.setItem("steelsections-workbench-layout-r3",compactLayout?"canvas-first":"standard");}catch{}
  }
  let preferredLayout=false;try{preferredLayout=localStorage.getItem("steelsections-workbench-layout-r3")==="canvas-first";}catch{}
  setLayoutProfile(preferredLayout,{remember:false});
  layoutButton.onclick=()=>setLayoutProfile(!compactLayout);
  // Workflow stages route to the *same* single inspector controls. All
  // existing tools remain keyboard-accessible in a searchable vertical directory; no model data or analysis policy lives in this presentation layer.
  const sections=workflow.flatMap(([,,items])=>items);
  const groupByPanel=new Map(workflow.flatMap(([id,label,items])=>items.map(([key])=>[key,{id,label}])));
  const nav=hudHeader.querySelector(".wb-hud-nav");
  const flowNav=hudHeader.querySelector(".wb-workflow-nav");
  const caption=q("workflow-caption");
  const prevTool=hudHeader.querySelector(".wb-tools-prev"),nextTool=hudHeader.querySelector(".wb-tools-next");
  prevTool.remove();nextTool.remove();
  const directory=mountToolDirectory(nav,findFeatures);
  const syncToolArrows=()=>directory.refresh();
  const lastTool=new Map();
  for(const [id,label,items] of workflow){
    const b=document.createElement("button");
    b.type="button";b.className="secondary";b.dataset.uxStage=id;b.textContent=label;
    b.setAttribute("aria-pressed","false");
    b.onclick=()=>{directory.selectGroup(id);showHud(lastTool.get(id)||items[0][0],{focus:true});};
    flowNav.append(b);
  }
  let hudCollapsed=false,activeHudKey="inspector-box",hudWide=false;
  let stagedArray=null;
  const geometryPreviews=new Map();
  function setGeometryGhost(owner,spec){
    if(spec)geometryPreviews.set(owner,{spec,model:store.getModel()});else geometryPreviews.delete(owner);
    if(activeHudKey===owner){view.setGeometryPreview(spec);view2.setGeometryPreview(spec);}
  }
  function clearGeometryPreviews(){
    if(!geometryPreviews.size&&!stagedArray)return;
    geometryPreviews.clear();stagedArray=null;view.setGeometryPreview(null);view2.setGeometryPreview(null);
    q("arr-review").hidden=true;q("arr-apply-preview").hidden=true;q("arr-apply-preview").disabled=true;
    for(const p of host.querySelectorAll("[data-geometry-stage]"))p.hidden=true;
    for(const b of host.querySelectorAll("[data-geometry-apply]"))b.disabled=true;
  }
  function collapseHud(collapsed){
    hudCollapsed=collapsed;workspace.classList.toggle("wb-hud-hidden",collapsed);restore.hidden=!collapsed;
    q("hud-collapse").setAttribute("aria-expanded",String(!collapsed));
  }
  q("hud-collapse").onclick=()=>{collapseHud(true);restore.focus();};
  q("hud-wide").onclick=()=>{hudWide=!hudWide;workspace.classList.toggle("wb-hud-wide",hudWide);q("hud-wide").setAttribute("aria-pressed",String(hudWide));q("hud-wide").textContent=hudWide?"Normal":"Wide";q("hud-wide").setAttribute("aria-label",hudWide?"Return inspector to normal width":"Widen inspector");};

  restore.onclick=()=>{collapseHud(false);q("hud-collapse").focus();};
  function showHud(key,{focus=false,keepCanvasFocus=false}={}){
    const box=q(key);if(!box)return;
    if(canvasFocused&&!keepCanvasFocus)setCanvasFocus(false);
    if(hudCollapsed)collapseHud(false);
    const priorHudKey=activeHudKey;
    activeHudKey=key;syncDockButton();
    if(popups.has(key))popups.get(key).focus();
    if(key==="shear-panel"&&priorHudKey!==key)refreshShearInputs();
    lazyFeatures.get(key)?.open();
    if(priorHudKey!==key&&(geometryPreviews.has(priorHudKey)||geometryPreviews.has(key))){
      const p=geometryPreviews.get(key),spec=p?.model===store.getModel()&&!jsonEdited?p.spec:null;
      view.setGeometryPreview(spec);view2.setGeometryPreview(spec);
    }
    // Member-bound editors follow the current selection when opened. Hidden
    // editors are not rebuilt on each canvas pick; floating windows continue
    // to refresh because they are visible independent of the active dock.
    if(priorHudKey!==key&&key==="member-loads-box")refreshMemberLoadContext(store.getModel());
    if(priorHudKey!==key&&key==="attach-box")refreshAttachContext(store.getModel());
    if(priorHudKey==="member-loads-box"||key==="member-loads-box"){
      const spec=key==="member-loads-box"?memberLoadPreviewSpec:null;
      view.setGhostLoad(spec);if(secondaryEnabled)view2.setGhostLoad(spec);
    }
    lookup.hidden=key==="support-templates-box"||key==="generic-shape-box"||key==="study-box"||key==="environmental-loads-box"||key==="shear-panel";
    hud.classList.remove("wb-quick-card");
    workspace.classList.toggle("wb-study-hud",key==="study-box");
    syncInspectorVisibility();
    for(const b of nav.querySelectorAll("[data-hud]"))b.setAttribute("aria-pressed",String(b.dataset.hud===key));
    const group=groupByPanel.get(key);
    if(group){
      caption.textContent=group.label+" tools";
      for(const b of flowNav.querySelectorAll("[data-ux-stage]"))b.setAttribute("aria-pressed",String(b.dataset.uxStage===group.id));
      lastTool.set(group.id,key);directory.setActive(group.id,key);
      syncToolArrows();
    }
    hudBody.scrollTop=0;
    if(key==="health-box")renderHealthCurrent(true);
    if(key==="results-box")refreshResultExplorer();
    if(key==="joint-context-box")renderJointCurrent();
    if(key==="joint-box")refreshJointDemand();
    if(key==="foundation-rebar-box")renderSiteContext("foundation");
    if(key==="sleeper-box")renderSiteContext("sleeper");
    if(key==="physical-stub-box")renderPhysicalStubCurrent();
    if(key==="support-templates-box")supportTemplatePanel?.refresh();
    if(key==="assembly-library-box"&&!q("assembly-library").childElementCount)renderAssemblyCurrent();
    if(key==="schedule-report-box")renderReportCurrent();
    if(key==="study-box")studyPanel?.refresh({rebuild:false});

    if(focus)box.querySelector("summary")?.focus({preventScroll:true});
  }
  for(const [key,label] of sections){
    const b=document.createElement("button");b.type="button";b.dataset.hud=key;
    b.className="secondary";b.textContent=label;b.dataset.workflowGroup=groupByPanel.get(key).id;b.setAttribute("aria-pressed",String(key==="inspector-box"));
    b.onclick=()=>showHud(key,{focus:true});nav.append(b);
  }
  directory.refresh();
  const structuralExchange=lazyPanel(q("uxml-preview"),()=>import("./uxml/structural-panel.mjs").then(({mountStructuralExchange})=>mountStructuralExchange(q("uxml-preview"),{getModel:()=>store.getModel(),onApplyDraft:model=>{if(jsonEdited)throw Error("Apply or discard pending JSON edits before replacing the workbench.");assertRawWorkbench(model);store.applyCanonicalEdit(model,"uxml_geometry_draft");state("UXML geometry draft imported — structural mechanics unresolved; analysis held.");}})));
  const currentExchange=lazyPanel(q("uxml-current"),()=>import("./uxml/workbench-exchange-panel.mjs").then(({mountWorkbenchExchange})=>mountWorkbenchExchange(q("uxml-current"),{getModel:()=>{if(jsonEdited)throw Error("Apply or discard pending JSON edits before exchange.");return canonicalSnapshot();},getSections,getStudies:()=>{if(jsonEdited)return [];const model=canonicalSnapshot(),rows=[];if(shearReceipt&&shearReceipt.token===rev){try{if(shearReceipt.config===JSON.stringify(shearOptions()))rows.push({model:shearReceipt.model,receipt:shearReceipt.reply,options:JSON.parse(shearReceipt.config)});}catch{}}for(const study of trenchReview?.getExchangeStudies()??[])rows.push({...study,model});return rows;},getBoundResult:()=>!jsonEdited&&currentResult&&currentResultModel&&lastSolvedRevision===rev?{model:currentResultModel,payload:currentResult}:null,onRestore:model=>{if(jsonEdited)throw Error("Apply or discard pending JSON edits first.");assertRawWorkbench(model);store.applyCanonicalEdit(model,"uxml_analysis_inputs");state("Editable analytical inputs restored; local solve required.");}})));
  const civilPanel=lazyPanel(q("uxml-civil"),()=>import("./uxml/structural-civil-panel.mjs").then(({mountCivilHandover})=>mountCivilHandover(q("uxml-civil"),{getModel:()=>{if(jsonEdited)throw Error("Apply or discard pending JSON edits before civil reporting.");return canonicalSnapshot();},getBoundResult:()=>!jsonEdited&&currentResult&&currentResultModel&&lastSolvedRevision===rev?{model:currentResultModel,payload:currentResult}:null})));
  const steelHandover=lazyPanel(q("uxml-steel"),()=>import("./uxml/structural-steel-panel.mjs").then(({mountSteelHandover})=>mountSteelHandover(q("uxml-steel"),{getModel:()=>{if(jsonEdited)throw Error("Apply or discard pending JSON edits before steel reporting.");return canonicalSnapshot();},getSections:getReportSections,getBoundResult:()=>!jsonEdited&&currentResult&&currentResultModel&&lastSolvedRevision===rev?{model:currentResultModel,payload:currentResult}:null})));
  const lazyFeatures=new Map([["uxml-panel",structuralExchange],["uxml-civil-panel",civilPanel],["uxml-steel-panel",steelHandover],["uxml-current-panel",currentExchange]]);
  showHud("inspector-box");

  let selectedId = null;
  let selectedKind = null;
  let selectedIds = [];
  let siteDraft=null;const siteChoice={foundation:null,sleeper:null};
  let jointContextSelection=null;
  let rev = 0;
  let pendingStart = null;
  let pendingChoice = null;
  let pendingLoadPick=null;
  let memberLoadPreviewSpec=null;
  const loadFilterByMember=new Map();
  let pendingAttachPick=null;
  let pendingStubPick=null;
  let pendingExactPick=null;
  let exactMemberEditor=null;
  let activeAxisLock=null;
  let typedLengthBuf="";
  let activeViewport=null;
  let genericCatalogue=null;
  let studyPanel=null,workbenchSolving=false;
  let secondaryEnabled = false;
  let activeSlice = { axis: "all", station: 0, tol: 0.05 };
  let currentResult = null;
  let currentResultModel = null;
  let clauseFocus=null,clauseFocusCounter=0,clauseInputSelection=[];
  let lastSolvedRevision = null;
  let catalogueTable = null;
  const memberIndex = createLatestMemberIndex();

  const state = (msg) => {
    q("status").textContent = msg;
  };

  function updateSelectionText() {
    directory.setContext(selectedKind,selectedIds.length);
    catalogueTable?.updateTarget();
    if (selectedKind === "members" && selectedIds.length > 1) {
      const preview = selectedIds.slice(0, 5).join(", ") + (selectedIds.length > 5 ? ` (+${selectedIds.length - 5} more)` : "");
      q("selection").textContent = `Selected ${selectedIds.length} members: ${preview}`;
    } else if (!selectedId) {
      q("selection").textContent = "Select an analytical member or component.";
    } else {
      const scope = view.isEntityInSlice(selectedId, selectedKind) ? "" : " (outside shared slice or no drawable geometry)";
      q("selection").textContent = `Selected entity: ${selectedId} · ${ENTITY_LABELS[selectedKind] || "Entity"}${scope}`;
    }
    renderMiniToolbar();
  }

  function handleMultiSelect(ids) {
    const model = store.getModel();
    const memberSet = memberIndex(model.members);
    const valid = [...new Set((ids || []).filter((id) => memberSet.has(id)))];
    if (!valid.length) { handleSelection(null); return; }
    if (valid.length === 1) { handleSelection(valid[0], "members"); return; }
    selectedIds = valid;
    selectedId = valid[0];
    selectedKind = "members";
    jointContextSelection = null;
    view.setSelectedIds(valid, "members");
    if (secondaryEnabled) view2.setSelectedIds(valid, "members");
    q("entity-id").value = valid[0];
    q("entity-kind").value = "members";
    updateSelectionText();
    renderInspector();
    refreshContextEditors();
  }

  function applySectionToMembers(name, memberIds) {
    if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
    const model = store.getModel(), chosen = resolveCanvasSection(getSections(), model, name);
    let base = model;
    if (chosen.customSection) { base = structuredClone(model); base.custom_sections = [...(base.custom_sections || []), chosen.customSection]; }
    const spanSet = new Set();
    for (const id of memberIds) {
      const m = base.members.find((x) => x.id === id);
      if (!m) throw Error("Select an actual member.");
      spanSet.add(m.physical_span_id || m.id);
    }
    const expandedIds = base.members.filter((x) => spanSet.has(x.physical_span_id || x.id)).map((x) => x.id);
    const r = planSectionReassignment(base, { memberIds: expandedIds, section: chosen.section, sections: canvasSectionRows(getSections(), base), sectionBinding: chosen.sectionBinding, instanceOverride:true });
    commitContext(r.model, "canvas_section_reassign");
    if (expandedIds.length > 1) handleMultiSelect(expandedIds);
    else handleSelection(expandedIds[0], "members");
    state(`Assigned ${name} to ${expandedIds.length} segment(s); ${r.warnings.join(" ")}`);
  }

  function stepMemberSize(direction, explicitIds = null) {
    const ids = explicitIds ?? (selectedKind === "members" ? (selectedIds.length ? selectedIds : [selectedId]) : []);
    if (!ids.length) throw Error("Select at least one member first.");
    const model = store.getModel();
    const first = model.members.find((m) => m.id === ids[0]);
    if (!first) throw Error("Selected member no longer exists.");
    const spans = new Set(model.members.filter(m => ids.includes(m.id)).map(m => m.physical_span_id || m.id));
    const affected = model.members.filter(m => spans.has(m.physical_span_id || m.id));
    if (affected.some(m => m.section !== first.section || m.section_binding_sha256 !== first.section_binding_sha256))
      throw Error("Size stepping requires identical sections across the selected physical spans. Use the section dropdown for an explicit common assignment.");
    const rows = canvasSectionRows(getSections(), model);
    const nextRow = adjacentFamilySection(rows, first.section, direction);
    if (!nextRow) throw Error(`No ${direction > 0 ? "heavier" : "lighter"} section in ${first.section} family.`);
    applySectionToMembers(nextRow.name, ids);
  }

  function reviewMemberBatch(){
    openReviewedBatch({document,getModel:()=>store.getModel(),
      getIds:()=>selectedKind==="members"?(selectedIds.length?selectedIds.slice():selectedId?[selectedId]:[]):[],
      select:ids=>handleMultiSelect(ids),commit:commitContext,canEdit:()=>!jsonEdited,onStatus:state});
  }

  function applyBatchRelease(mode, explicitIds = null) {
    if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
    const ids = explicitIds ?? (selectedKind === "members" ? (selectedIds.length ? selectedIds : [selectedId]) : []);
    if (!ids.length) throw Error("Select at least one member first.");
    const model=store.getModel();
    if(mode==="truss"){
      const next=structuredClone(model);
      for(const id of new Set(ids)){
        const member=next.members.find(row=>row.id===id);
        if(!member||member.role==="sleeper")throw Error(`Choose a frame member for truss assignment: ${id}`);
        const owner=memberPropertyOwner(model,id);
        member.pinned=true;
        member.releases_i=[false,false,false,true,true,true];
        member.releases_j=[false,false,false,false,true,true];
        markMemberPropertyOverride(next,id,owner);
        member.provenance={...member.provenance,analysis_member_kind:"TRUSS"};
      }
      commitContext(next,"canvas_batch_release");
      state(`Assigned ${ids.length} axial truss member(s). Member forces are transferred to their end joints.`);
    }else{
      const legacy=model.members.filter(m=>ids.includes(m.id)&&m.pinned);
      if(legacy.length&&!window.confirm("Convert the selected axial members to frame elements with explicit local releases? "+legacy.map(m=>m.id).join(", ")))return;
      const result=planBatchMemberReleases(model,{memberIds:ids,mode,instanceOverride:true,convertLegacyPins:!!legacy.length});
      for(const member of result.model.members)if(ids.includes(member.id)&&member.provenance?.analysis_member_kind==="TRUSS")delete member.provenance.analysis_member_kind;
      commitContext(result.model,"canvas_batch_release");
      state(`Applied ${mode} to ${ids.length} member(s). ${result.warnings.join(" ")}`);
    }
    if (ids.length > 1) handleMultiSelect(ids);
    else handleSelection(ids[0], "members");
  }

  function applyBatchRotate(deltaDeg = 90, explicitIds = null) {
    if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
    const ids = explicitIds ?? (selectedKind === "members" ? (selectedIds.length ? selectedIds : [selectedId]) : []);
    if (!ids.length) throw Error("Select at least one member first.");
    const r = planBatchMemberRotation(store.getModel(), { memberIds: ids, deltaDeg, instanceOverride:true });
    commitContext(r.model, "canvas_batch_rotate");
    if (ids.length > 1) handleMultiSelect(ids);
    else handleSelection(ids[0], "members");
    state(`Rotated ${ids.length} member(s) by ${deltaDeg}°. ${r.warnings.join(" ")}`);
  }

  function selectSimilarFor(memberId, criterion) {
    const model = store.getModel();
    let uMap = null;
    if (criterion === "failing") {
      const body = workbenchResultBody(currentResult);
      if (!body) { state("Run analysis first to select failing members."); return; }
      uMap = new Map((model.members || []).map((m) => [m.id, utilizationFor(body, m.id).category]));
    }
    const hits = selectSimilarMembers(model, memberId, criterion, uMap);
    if (!hits.length) { state(`No members matched '${criterion}'.`); return; }
    handleMultiSelect(hits);
    state(`Selected ${hits.length} member(s) matching '${criterion}'.`);
  }

  function splitMemberQuick(memberId, opts = { mode: "midspan" }) {
    if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
    const r = planMemberSplit(store.getModel(), { memberId, ...opts });
    commitContext(r.model, "canvas_member_split");
    handleMultiSelect(r.memberIds);
    state(`Split ${memberId} into ${r.memberIds.length} segments (ports: ${r.portIds.join(", ")}). ${r.warnings.join(" ")}`);
  }

  function applyBayBracingFromSelection(pattern, memberIds, {section,pinned,kneeOffsetMm}={}) {
    if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
    const model = store.getModel();
    const portSet = new Set();
    for (const id of memberIds) {
      const m = (model.members || []).find((x) => x.id === id);
      if (m) { portSet.add(m.ni_port); portSet.add(m.nj_port); }
    }
    const portIds = [...portSet].filter(Boolean);
    if (portIds.length !== 4) throw Error("Select bay members spanning exactly 4 corner ports (e.g. 2 columns or bay perimeter).");
    const secName = section;
    if(!secName)throw Error("Choose the actual brace section in the contextual toolbar.");
    if(typeof pinned!=="boolean")throw Error("Choose explicit brace bending-end intent.");
    if(pattern==="knee-brace"&&(!Number.isFinite(kneeOffsetMm)||kneeOffsetMm<50))throw Error("Enter actual knee offset from corner (at least 50 mm).");
    const chosen = resolveCanvasSection(getSections(), model, secName);
    let base = model;
    if (chosen.customSection) { base = structuredClone(model); base.custom_sections = [...(base.custom_sections || []), chosen.customSection]; }
    const r = planBayBracing(base, { portIds, pattern, section: chosen.section, sections: canvasSectionRows(getSections(), base), sectionBinding: chosen.sectionBinding, kneeOffsetMm, pinned });
    commitContext(r.model, "canvas_bay_bracing");
    handleMultiSelect(r.memberIds);
    state(`${pattern} applied (${r.memberIds.join(", ")}). ${r.warnings.join(" ")}`);
  }

  const toolbarSectionChoices = createCanvasSectionChoices();
  const quickSectionMenu = createSectionMenu("Quick assign section", "Section…", { pinCurrent: true });
  const braceSectionMenu = createSectionMenu("Brace section", "Brace section…");
  const ordinaryMultiToolbar = createMultiMemberCommandStrip();
  function renderMiniToolbar() {
    const bar = q("mini-toolbar");
    if (!bar) return;
    const model = store.getModel();
    if (q("tool").value !== "select" || !selectedId || !["members", "joint_ports"].includes(selectedKind)) {
      bar.hidden = true;
      bar.replaceChildren();
      return;
    }
    bar.hidden = false;
    // The ordinary multi-member toolbar has invariant controls. Only its
    // count, selected section, and exact action callbacks change. Preserve
    // mounted command nodes to reduce subsequent layout/paint work. Bay tools
    // deliberately use the existing render path with fresh bay inputs.
    if (selectedKind === "members" && selectedIds.length > 1) {
      const ids = selectedIds.slice(), index = memberIndex(model.members);
      const primary = index.get(ids[0]);
      const ports = new Set();
      for (const id of ids) {
        const member = index.get(id);
        if (member) { ports.add(member.ni_port); ports.add(member.nj_port); }
      }
      if (primary && ports.size !== 4) {
        const rows = toolbarSectionChoices(getSections(), model);
        const secSel = quickSectionMenu(rows, primary.section || "");
        const error = e => state(String(e.message || e));
        secSel.onchange = () => { if (secSel.value) try { applySectionToMembers(secSel.value, ids); } catch (e) { error(e); } };
        ordinaryMultiToolbar({ host: bar, sectionMenu: secSel, caption: `${ids.length} members`,
          commands: [["Size ↓", () => stepMemberSize(-1, ids)], ["Size ↑", () => stepMemberSize(1, ids)],
            ["Rot 90°", () => applyBatchRotate(90, ids)], ["Pin i", () => applyBatchRelease("pin-i", ids)],
            ["Pin j", () => applyBatchRelease("pin-j", ids)], ["Pin both", () => applyBatchRelease("pin-both", ids)],
            ["Fix both", () => applyBatchRelease("fix-both", ids)], ["Assign truss", () => applyBatchRelease("truss", ids)], ["Review batch", reviewMemberBatch]],
          onSimilar: value => selectSimilarFor(primary.id, value), onError: error });
        return;
      }
    }
    // Do not detach the large native section menu on every member pick.
    // Rebuild the small context commands around the still-mounted select.
    const retainedQuick=selectedKind==="members"?bar.querySelector('select[aria-label="Quick assign section"]'):null;
    if(retainedQuick){for(const child of Array.from(bar.children))if(child!==retainedQuick)child.remove();}
    else bar.replaceChildren();
    const mkBtn = (label, fn, cls = "secondary") => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = cls;
      b.textContent = label;
      b.onclick = () => { try { fn(); } catch (e) { state(String(e.message || e)); } };
      return b;
    };

    if (selectedKind === "members") {
      const ids = selectedIds.length ? selectedIds : [selectedId];
      const primary = (model.members || []).find((m) => m.id === ids[0]);
      if (!primary) { bar.hidden = true; bar.replaceChildren(); return; }
      const badge = document.createElement("strong");
      badge.className = "wb-mini-badge";
      badge.textContent = ids.length > 1 ? `${ids.length} members` : `${primary.id} · ${primary.section}`;
      bar.insertBefore(badge,retainedQuick);

      const rows = toolbarSectionChoices(getSections(), model);
      const secSel = quickSectionMenu(rows, primary.section || "");
      secSel.onchange = () => { if (secSel.value) try { applySectionToMembers(secSel.value, ids); } catch (e) { state(String(e.message || e)); } };
      if(secSel.parentNode!==bar)bar.append(secSel);

      bar.append(
        mkBtn("Size ↓", () => stepMemberSize(-1, ids)),
        mkBtn("Size ↑", () => stepMemberSize(1, ids)),
        mkBtn("Rot 90°", () => applyBatchRotate(90, ids)),
        mkBtn("Pin i", () => applyBatchRelease("pin-i", ids)),
        mkBtn("Pin j", () => applyBatchRelease("pin-j", ids)),
        mkBtn("Pin both", () => applyBatchRelease("pin-both", ids)),
        mkBtn("Fix both", () => applyBatchRelease("fix-both", ids)),
        mkBtn("Assign truss", () => applyBatchRelease("truss", ids))
      );
      if (ids.length > 1) bar.append(mkBtn("Review batch", reviewMemberBatch));

      if (ids.length === 1) {
        bar.append(mkBtn("+ Load", () => { handleSelection(primary.id, "members"); showHud("member-loads-box"); }));
        const splitWrap = document.createElement("span");
        splitWrap.className = "wb-mini-split-wrap";
        const splitPop = document.createElement("span");
        splitPop.className = "wb-mini-split-pop";
        splitPop.hidden = true;
        const countInp = document.createElement("input");
        countInp.type = "number"; countInp.min = "2"; countInp.max = "20"; countInp.value = "2"; countInp.style.width = "48px";
        countInp.setAttribute("aria-label", "Equal split count");
        const distInp = document.createElement("input");
        distInp.type = "number"; distInp.min = "20"; distInp.placeholder = "mm from i"; distInp.style.width = "76px";
        distInp.setAttribute("aria-label", "Split distance mm from i");
        splitPop.append(
          mkBtn("Midspan", () => splitMemberQuick(primary.id, { mode: "midspan" })),
          countInp,
          mkBtn("Equal", () => splitMemberQuick(primary.id, { mode: "equal", count: Number(countInp.value) })),
          distInp,
          mkBtn("At mm", () => splitMemberQuick(primary.id, { mode: "distance", distanceMm: Number(distInp.value) }))
        );
        const splitToggle = mkBtn("Split ▾", () => { splitPop.hidden = !splitPop.hidden; });
        splitWrap.append(splitToggle, splitPop);
        bar.append(splitWrap);
      }

      if (ids.length >= 2) {
        const bayPorts = new Set();
        for (const mid of ids) {
          const mm = (model.members || []).find((x) => x.id === mid);
          if (mm) { bayPorts.add(mm.ni_port); bayPorts.add(mm.nj_port); }
        }
        if (bayPorts.size === 4) {
          const braceSection=braceSectionMenu(rows,q("draw-section").value);
          const ends=document.createElement("select");ends.setAttribute("aria-label","Brace bending-end intent");
          ends.append(new Option("Brace ends: bending pins (Ry/Rz)","pin"),new Option("Brace ends: rigid bending","rigid"));
          const knee=document.createElement("input");knee.type="number";knee.min="50";knee.step="any";knee.placeholder="Knee mm";knee.setAttribute("aria-label","Knee offset from corner (mm)");knee.style.width="80px";
          const brOpts=()=>({section:braceSection.value,pinned:ends.value==="pin",kneeOffsetMm:knee.value.trim()===""?NaN:Number(knee.value)});
          bar.append(braceSection,ends,
            mkBtn("X-brace", () => applyBayBracingFromSelection("x-brace", ids, brOpts())),
            mkBtn("Chevron V", () => applyBayBracingFromSelection("k-brace", ids, brOpts())),
            knee, mkBtn("Knee 45°", () => applyBayBracingFromSelection("knee-brace", ids, brOpts()))
          );
        }
      }

      const simSel = document.createElement("select");
      simSel.setAttribute("aria-label", "Select similar members");
      for (const [val, lbl] of [["", "Select similar…"], ["section", "Same section"], ["role", "Same role"], ["elevation", "Same elevation Y"], ["failing", "Failing (UR > 1)"]]) {
        simSel.append(new Option(lbl, val));
      }
      simSel.onchange = () => { const c = simSel.value; simSel.value = ""; if (c) selectSimilarFor(primary.id, c); };
      bar.append(simSel);
      return;
    }

    if (selectedKind === "joint_ports") {
      const port = (model.joint_ports || []).find((p) => p.id === selectedId);
      if (!port) { bar.hidden = true; return; }
      const badge = document.createElement("strong");
      badge.className = "wb-mini-badge";
      badge.textContent = `Port ${port.id} · (${port.xyz_m.map((v) => Math.round(v * 1000)).join(", ")}) mm`;
      bar.append(badge);
      const hasSup = (model.supports || []).some((s) => s.port_id === port.id);
      if (!hasSup) {
        bar.append(
          mkBtn("+ Fixed Support", () => {
            if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
            const sup = store.addSupportAt(port.id, { restraint_6dof: [true, true, true, true, true, true] });
            handleSelection(sup.id, "supports");
            state(`Fixed support ${sup.id} attached at ${port.id}.`);
          }),
          mkBtn("+ Pin Support", () => {
            if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
            const sup = store.addSupportAt(port.id, { restraint_6dof: [true, true, true, false, false, false] });
            handleSelection(sup.id, "supports");
            state(`Pinned support ${sup.id} attached at ${port.id}.`);
          })
        );
      }
      bar.append(
        mkBtn("Move XYZ", () => { changeTool("move-port"); q("move-xyz")?.focus(); }),
        mkBtn("Releases / Joint", () => { showHud("joint-context-box"); })
      );
    }
  }

  function highlightLabelControl(target,{focus=false}={}){
    for(const node of host.querySelectorAll(".wb-linked-input"))node.classList.remove("wb-linked-input");
    if(target?.field==="result_component"){
      const row=currentComponentRow(target.sampleKey),source=q("component-source");
      if(!row||source.hidden||activeHudKey!=="results-box"||source.dataset.componentKey!==target.sampleKey)return false;
      if(focus){source.focus({preventScroll:true});source.scrollIntoView({block:"nearest"});}source.classList.add("wb-linked-input");return true;
    }
    if(target?.field==="result_signed"){
      const row=currentSignedRow(target.sampleKey),source=q("signed-source");
      if(!row||source.hidden||activeHudKey!=="results-box"||source.dataset.signedKey!==target.sampleKey)return false;
      if(focus){source.focus({preventScroll:true});source.scrollIntoView({block:"nearest"});}source.classList.add("wb-linked-input");return true;
    }
    if(target?.field==="result_ur"){
      const row=currentURRow(target.id);const source=q("ur-source");
      if(!row||selectedId!==target.id||activeHudKey!=="results-box"||target.component!==row.metric||(target.caseId??null)!==row.source||source.hidden)return false;
      if(focus){source.focus({preventScroll:true});source.scrollIntoView({block:"nearest"});}source.classList.add("wb-linked-input");return true;
    }
    const link=resolveOverlayTarget(store.getModel(),target);
    if(!link||selectedId!==link.target.id||selectedKind!==link.target.kind||link.route!=="move-port"&&activeHudKey!==link.route)return false;
    const control=q(link.field.control);
    if(!control||!host.contains(control))return false;
    control.classList.add("wb-linked-input");
    if(focus){control.focus({preventScroll:true});control.scrollIntoView({block:"nearest",inline:"nearest"});}
    return true;
  }
  function activateInputLabel(target){
    if(target?.field==="result_component"){
      const row=currentComponentRow(target.sampleKey);if(!row||row.kind!==target.kind||row.id!==target.id||row.metric!==target.component||row.caseId!==target.caseId||q("tool").value!=="select")return state("Component source no longer current.");
      openComponentRow(target.sampleKey);return;
    }
    if(target?.field==="result_signed"){
      const row=currentSignedRow(target.sampleKey);if(!row||row.id!==target.id||row.caseId!==target.caseId||row.component!==target.component||q("tool").value!=="select")return state("Signed source no longer current.");
      openSignedSample(target.sampleKey);return;
    }
    if(target?.field==="result_ur"){
      const row=currentURRow(target.id);if(!row||target.component!==row.metric||(target.caseId??null)!==row.source||q("tool").value!=="select")return state("Result label no longer current.");
      openURMember(target.id);return;
    }
    const link=resolveOverlayTarget(store.getModel(),target);
    if(!link)return state("Label target no longer available.");
    if(q("tool").value!=="select"&&!(link.route==="move-port"&&q("tool").value==="move-port"))return;
    if(selectedId!==link.target.id||selectedKind!==link.target.kind)handleSelection(link.target.id,link.target.kind);
    if(link.route==="move-port"){changeTool("move-port");q("move-xyz").value=String(link.value);}else showHud(link.route);
    if(highlightLabelControl(link.target,{focus:true})){
      view.setLabelHighlight(link.target);view2.setLabelHighlight(link.target);
    }
  }
  function hoverInputLabel(target){
    if(!q("input-labels").checked)return;
    // An activated result source owns the keyboard focus. SVG labels can be
    // rebuilt or move under the pointer as the selected member toolbar changes.
    // A transient blur/pointerleave must not erase the focused exact source.
    if(activeHudKey==="results-box"){
      const focus=document.activeElement,component=q("component-source"),signed=q("signed-source"),ur=q("ur-source");
      if(focus===component&&!component.hidden){
        const row=currentComponentRow(component.dataset.componentKey);
        if(row)target=componentLink(row).target;
      }else if(focus===signed&&!signed.hidden){
        const row=currentSignedRow(signed.dataset.signedKey),entity=row&&signedEntity(row);
        if(entity)target=signedSourceLink(entity,row).target;
      }else if(focus===ur&&!ur.hidden){
        const row=currentURRow(selectedId),m=store.getModel().members.find(v=>v.id===selectedId);
        if(row&&m)target=urResultLink(m,row).target;
      }
    }
    highlightLabelControl(target);view.setLabelHighlight(target);view2.setLabelHighlight(target);
  }
  function handleSelection(id, kind = null) {
    const actual = findSpatialEntity(store.getModel(), id, kind);
    if(actual?.id!==selectedId||actual?.kind!==selectedKind){siteDraft=null;view.clearLabelPreview();view2.clearLabelPreview();}
    selectedId = actual?.id ?? null;
    selectedKind = actual?.kind ?? null;
    selectedIds = actual?.kind === "members" ? [actual.id] : [];
    jointContextSelection=null;
    if(selectedKind==="joint_ports"){const p=store.getModel().joint_ports.find(x=>x.id===selectedId);if(p)q("move-xyz").value=p.xyz_m.map(x=>Math.round(x*1000*1000)/1000).join(", ");}
    view.selectId(selectedId, selectedKind);
    if (secondaryEnabled) view2.selectId(selectedId, selectedKind);
    if (actual) {
      q("entity-id").value = actual.id;
      q("entity-kind").value = actual.kind;
      showHud(actual.kind==="foundations"?"foundation-rebar-box":actual.kind==="sleepers"?"sleeper-box":activeHudKey==="results-box"&&["members","supports","joint_ports"].includes(actual.kind)?"results-box":actual.kind==="joint_ports"?"joint-context-box":actual.kind==="members"&&["member-loads-box","attach-box","joint-context-box","physical-stub-box","assembly-library-box"].includes(activeHudKey)?activeHudKey:"inspector-box",{keepCanvasFocus:true});
    }
    updateSelectionText();
    renderInspector();
    refreshContextEditors();
  }

  function openContextSource(entity,route,selector,target,activation=null){
    handleSelection(entity.id,entity.kind);showHud(route);
    const root=q(selector);
    if(activation){
      if(lockedLoadMember&&lockedLoadMember!==entity.id){state("Load target locked to "+lockedLoadMember+". Follow selection or unlock before opening this source.");return;}
      const button=root.querySelector(activation);if(button){const details=button.closest("details");if(details)details.open=true;button.click();}
    }
    const source=[...root.querySelectorAll("[data-source-draft]")].find(e=>e.dataset.sourceDraft===target);
    if(source){source.open=true;source.querySelector("summary").focus({preventScroll:true});source.scrollIntoView({block:"nearest"});}
    else state("Choose the exact engineering target and type in this editor, then paste source fields.");
  }

  function reviewRelated(kind=selectedKind,id=selectedId){
    if(!kind||!id){state("Select an exact engineering entity first.");return;}
    openContextDependencies({document,getModel:()=>store.getModel(),kind,id,
      getState:()=>({revision:store.getModel().revision??null,resultState:jsonEdited?"RAW DRAFT":
        currentResult&&currentResultModel&&lastSolvedRevision===rev?"SOLVED":lastSolvedRevision!==null?"STALE":"UNSOLVED"}),
      onOpen:target=>{
        handleSelection(target.id,target.kind);showHud(target.route);
        if(target.envTab)q("env-"+target.envTab+"-tab").click();
        if(target.lineId){
          if(lockedLoadMember&&lockedLoadMember!==target.id){state("Load target locked to "+lockedLoadMember+". Follow selection to open "+target.lineId+".");return;}
          const button=[...q("member-loads").querySelectorAll("button")].find(b=>b.textContent==="Edit line "+target.lineId);
          if(button){const details=button.closest("details");if(details)details.open=true;button.click();}
        }
      }});
  }
  q("related-records").onclick=()=>reviewRelated();
  const scheduleOptions={document,getModel:()=>store.getModel(),commit:commitContext,canEdit:()=>!jsonEdited,onStatus:state};
  const savedSchedulePicker=mountSchedulePicker({anchor:q("example").closest("label"),getModel:scheduleOptions.getModel,onStatus:state,
    open:(savedName,storage)=>openReviewedLoadSchedule({...scheduleOptions,savedName,storage,onLibraryChange:()=>savedSchedulePicker.refresh()})});
  store.subscribe(()=>savedSchedulePicker.refresh());
  const reviewLoadSchedule=()=>openReviewedLoadSchedule({...scheduleOptions,onLibraryChange:()=>savedSchedulePicker.refresh()});
  q("review-load-schedule").onclick=reviewLoadSchedule;
  function menuForView({event, entity = null, owner = null}) {
    const items = [];
    if (entity) items.push({ label: "Select and inspect", action: () => handleSelection(entity.id, entity.kind) },
      {label:"Review related engineering records",action:()=>reviewRelated(entity.kind,entity.id)});
    if(entity?.kind==="members") items.push(
      {label:"Member loads",action:()=>{handleSelection(entity.id,entity.kind);showHud("member-loads-box");}},
      {label:"Review multi-target load schedule",action:reviewLoadSchedule},
      {label:"Paste point load source",action:()=>openContextSource(entity,"member-loads-box","member-loads",entity.id+"/add-point","[data-open-point-source]")},
      {label:"Paste native line load source",action:()=>openContextSource(entity,"member-loads-box","member-loads",entity.id+"/new-line","[data-open-line-source]")},
      {label:"Paste physical stub source",action:()=>openContextSource(entity,"physical-stub-box","physical-stub-editor",entity.id)},
      {label:"Paste weld / bolt source",action:()=>{handleSelection(entity.id,entity.kind);showHud("joint-box");q("joint-use-selected").click();const target=entity.id+"/"+q("joint-end").value+"/"+q("joint-type").value;const box=[...q("joint-box").querySelectorAll("[data-source-draft]")].find(e=>e.dataset.sourceDraft===target);if(box){box.open=true;box.scrollIntoView({block:"nearest"});}else state("Choose the explicit connection type and end before pasting source fields.");}},
      {label:"Attach member at station",action:()=>{handleSelection(entity.id,entity.kind);showHud("attach-box");}},
      {label:"Connections",action:()=>{handleSelection(entity.id,entity.kind);showHud("joint-context-box");}},
      {label:"Size ↑ (next heavier)",action:()=>{try{stepMemberSize(1,[entity.id]);}catch(e){state(String(e.message||e));}}},
      {label:"Size ↓ (next lighter)",action:()=>{try{stepMemberSize(-1,[entity.id]);}catch(e){state(String(e.message||e));}}},
      {label:"Pin both ends (Ry, Rz)",action:()=>{try{applyBatchRelease("pin-both",[entity.id]);}catch(e){state(String(e.message||e));}}},
      {label:"Fix both ends",action:()=>{try{applyBatchRelease("fix-both",[entity.id]);}catch(e){state(String(e.message||e));}}},
      {label:"Split member at midspan",action:()=>{try{splitMemberQuick(entity.id,{mode:"midspan"});}catch(e){state(String(e.message||e));}}},
      {label:"Select all with same section",action:()=>selectSimilarFor(entity.id,"section")},
      {label:"Select all with same role",action:()=>selectSimilarFor(entity.id,"role")});
    if(entity?.kind==="foundations")items.push({label:"Paste foundation reinforcement source",action:()=>openContextSource(entity,"foundation-rebar-box","foundation-rebar",entity.id)});
    if(entity?.kind==="sleepers"&&store.getModel().sleepers.find(s=>s.id===entity.id)?.sleeper_type!=="pedestal_steel")
      items.push({label:"Paste sleeper reinforcement source",action:()=>openContextSource(entity,"sleeper-box","sleeper-rebar",entity.id+"/reinforcement")});
    for(const route of featureContext(entity?.kind)){
      if(["member-loads-box","attach-box","joint-context-box"].includes(route)&&entity.kind==="members"||route==="joint-context-box"&&entity.kind==="joint_ports"||route==="inspector-box")continue;
      const feature=sections.find(([id])=>id===route);
      if(feature)items.push({label:feature[1],action:()=>{handleSelection(entity.id,entity.kind);showHud(route);}});
    }
    if(entity?.kind==="members"&&selectedIds.includes(entity.id)&&selectedIds.length>1){
      const ids=selectedIds.slice();
      items.push({label:"Review selected member batch",action:reviewMemberBatch});
      items.push({label:"Pin both ends • selected "+ids.length+" members",action:()=>{try{applyBatchRelease("pin-both",ids);}catch(e){state(e.message);}}});
    }
    if(entity?.kind==="joint_ports")items.push({label:"Joint connections",action:()=>{handleSelection(entity.id,entity.kind);showHud("joint-context-box");}});
    if(entity?.kind==="joint_ports"&&!store.getModel().supports.some(s=>s.port_id===entity.id))
      items.push({label:"Add fixed support at this explicit port",action:()=>{try{if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");const sup=store.addSupportAt(entity.id);handleSelection(sup.id,"supports");state("Fixed restraint attached at "+entity.id+"; edit restraint DOFs in inspector.");}catch(e){state(e.message||String(e));}}});

    if(selectedId)items.push({label:"Clear selection",action:()=>handleSelection(null)});
    items.push({ label: "Fit viewports", action: () => q("fit").click() },
      { label: "Select tool", action: () => changeTool("select") },
      { label: "Add member tool", action: () => changeTool("add-member") },
      { label: "Connect ports tool", action: () => changeTool("connect-ports") },
      { label: "Add fixed support tool", action: () => changeTool("add-support") },
      { label: "Clear pending start", disabled: !pendingStart, action: () => q("cancel-tool").click() });
    openContextMenu({event, owner, items, label: entity ? `${ENTITY_LABELS[entity.kind]} ${entity.id}` : "Workbench view actions"});
  }
  function changeTool(value) {
    if (value === q("tool").value) return;
    q("tool").value = value;
    q("tool").onchange();
  }
  function selectExactId() {
    const id = q("entity-id").value.trim(), kind = q("entity-kind").value;
    const model = store.getModel();
    if (!id) { state("Enter an exact entity ID."); return; }
    const hits = kind ? [findSpatialEntity(model, id, kind)].filter(Boolean) :
      Object.keys(ENTITY_LABELS).map(k => findSpatialEntity(model, id, k)).filter(Boolean);
    if (hits.length > 1) { state("That ID is shared by multiple entity types; select its type first."); return; }
    if (!hits.length) { state(`Entity not found: ${id}`); return; }
    handleSelection(hits[0].id, hits[0].kind);
  }

  function clearDrawChoice(){
    pendingChoice=null;q("draw-snap-choice").hidden=true;q("draw-snap").replaceChildren();
    q("draw-tools").hidden=!["add-member","connect-ports","move-port","add-support"].includes(q("tool").value);
  }
  function setDrawStart(snap){
    pendingStart=snap;activeAxisLock=null;typedLengthBuf="";
    view.setPendingStart(snap);view2.setPendingStart(snap);
    view.setAxisLock(null);view2.setAxisLock(null);view.setTypedLength("");view2.setTypedLength("");
    q("draw-exact").disabled=!snap;
  }
  function refreshDrawBrush(){
    const model=store.getModel(),rows=canvasSectionRows(getSections(),model);
    const picker=q("draw-section"),prior=picker.value,filter=q("draw-filter").value.trim().toLowerCase();
    const fp=q("draw-family"),old=fp.value,families=[...new Set(rows.map(r=>r.section_type||"Other"))].sort();
    fp.replaceChildren(new Option("All section families",""),...families.map(x=>new Option(x,x)));fp.value=families.includes(old)?old:"";
    const visible=rows.filter(r=>r.name===prior||((!fp.value||(r.section_type||"Other")===fp.value)&&(!filter||r.name.toLowerCase().includes(filter)||String(r.section_type??"").toLowerCase().includes(filter))));
    picker.replaceChildren(new Option("Select exact section",""),...visible.map(r=>{
      const o=new Option(r.name+(r.conflict?" · CONFLICT":isAiscReference(r.name)?" · AISC elastic":r.custom?" · custom":""),r.name);o.disabled=!!r.conflict;return o;
    }));
    picker.value=visible.some(r=>r.name===prior&&!r.conflict)?prior:"";
    const row=rows.find(r=>r.name===picker.value);
    const cards=q("palette-cards");cards.replaceChildren(...visible.slice(0,80).map(r=>{
      const b=document.createElement("button");b.type="button";b.className="wb-section-brush-card secondary";b.textContent=r.name+(isAiscReference(r.name)?" · AISC elastic":r.custom?" · custom":"");b.title=r.conflict?"Conflicting source name":r.published_supplement?"Pinned published supplement":r.custom?"Explicit custom property record":"Repository catalogue";b.disabled=!!r.conflict;b.draggable=!r.conflict;
      b.setAttribute("aria-pressed",String(r.name===picker.value));b.onclick=()=>{picker.value=r.name;refreshDrawBrush();};
      b.ondragstart=e=>{e.dataTransfer.setData("application/x-steelsections-brush",r.name);e.dataTransfer.effectAllowed="copy";};
      return b;
    }));
    if(visible.length>80){const n=document.createElement("p");n.textContent="Filter to see remaining "+(visible.length-80)+" sections.";cards.append(n);}
    q("draw-source").textContent=row?(isAiscReference(row.name)?"AISC v16 · source-bound elastic reference; worker verifies on solve":row.custom?"Model/custom · properties unverified":row.published_supplement?"Published supplement · pinned"+(row.elastic_reference_only?" · ELASTIC REFERENCE only (capacity not evaluated)":""):"Repository DB"):"Select a section; no substitute.";
    syncExactMemberSection();
  }
  function chooseDrawSnap(snap,toolMode,event=null){
    if(snap.kind!=="ambiguous")return false;
    pendingChoice={snap,toolMode,model:store.getModel()};
    const options=snap.candidates.map(x=>new Option(x.portId+" · "+x.xyz.map(n=>Math.round(n*1000)).join(", ")+" mm",x.portId));
    if(snap.independent&&toolMode==="add-member")options.push(new Option("New independent workplane point","__independent__"));
    q("draw-snap").replaceChildren(new Option("Choose exact target",""),...options);q("draw-snap-choice").hidden=false;q("draw-tools").hidden=false;
    if(event){
      const items=snap.candidates.map(x=>({
        label:`Port ${x.portId} · (${x.xyz.map(n=>Math.round(n*1000)).join(", ")}) mm`,
        action:()=>handleWorkplaneAction(x,{toolMode})
      }));
      if(snap.independent&&toolMode==="add-member"){
        items.push({label:"New independent workplane point",action:()=>handleWorkplaneAction(snap.independent,{toolMode})});
      }
      openContextMenu({event,owner:q("canvas"),items,label:"Overlapping ports — choose exact target"});
    }
    state("Multiple projected ports: choose explicit identity, or a new independent workplane point.");
    return true;
  }
  function handleWorkplaneAction(snap, { toolMode, event = null }) {
    if (jsonEdited) { state("Apply or discard pending canonical JSON edits first."); return; }
    clearDrawChoice();
    if(chooseDrawSnap(snap,toolMode,event))return;
    if(pendingExactPick){
      const pick=pendingExactPick; pendingExactPick=null;
      if(snap.kind==="port"){
        pick.port.value=snap.portId;
        pick.coords.forEach(c=>{c.value="";c.disabled=true;});
        state(`Picked existing port ${snap.portId} for exact member ${pick.end}-end.`);
      } else if(Array.isArray(snap.xyz)){
        pick.port.value="";
        pick.coords.forEach((c,idx)=>{c.disabled=false;c.value=String(Math.round(snap.xyz[idx]*1e6)/1e6*pick.scale());});
        state(`Picked XYZ (${snap.xyz.map(v=>Math.round(v*1e6)/1e6*pick.scale()).join(", ")}) ${pick.units.value} for exact member ${pick.end}-end.`);
      }
      showHud("create-member-box");
      return;
    }
    try{
      if(snap.kind==="midpoint"||snap.kind==="perpendicular"){
        if(toolMode!=="add-member")throw Error("Split snap is only available while drawing a member.");
        resolveCanvasSection(getSections(),store.getModel(),q("draw-section").value);
        if(q("draw-rotation").value.trim()===""||!Number.isFinite(Number(q("draw-rotation").value)))throw Error("Enter a finite section rotation before splitting.");
        const ok=window.confirm(`Split member ${snap.memberId} at ${snap.kind} (${snap.distanceMm} mm from i) to create an explicit canonical port?`);
        if(!ok){state("Cancelled member split snap.");return;}
        const splitRes=planMemberSplit(store.getModel(),snap.kind==="midpoint"?{memberId:snap.memberId,mode:"midspan"}:{memberId:snap.memberId,mode:"distance",distanceMm:snap.distanceMm});
        commitContext(splitRes.model,"canvas_snap_split");
        const newPortId=splitRes.portIds[0];
        const newPort=store.getModel().joint_ports.find(p=>p.id===newPortId);
        snap={kind:"port",portId:newPortId,xyz:[...newPort.xyz_m]};
      }
      const model=store.getModel(),target=exactCanvasTarget(snap,model);
      if(toolMode==="move-port"){if(typeof target!=="string")throw Error("Choose an existing exact port to move.");handleSelection(target,"joint_ports");state("Selected port "+target+"; drag it or enter exact XYZ.");return;}
      if(toolMode==="inspect-joint"){if(typeof target!=="string")throw Error("Select an exact joint port.");handleSelection(target,"joint_ports");showHud("joint-context-box");lookup.open=true;state("Joint "+target+" selected; edit member ends and physical detail independently.");return;}
      if(toolMode==="add-support"){
        if(typeof target!=="string")throw Error("Support requires an explicit existing port; no orphan or proximity attachment.");
        const fixed=q("support-intent").value==="fixed",sup=store.addSupportAt(target,{orientation:q("support-orientation").value,restraint_6dof:[true,true,true,fixed,fixed,fixed]});handleSelection(sup.id,"supports");
        state((fixed?"Fixed":"Pinned")+" support "+sup.id+" at "+sup.port_id+"; edit actual restraint intent in inspector.");return;
      }
      if(!["add-member","connect-ports"].includes(toolMode))return;
      if(toolMode==="connect-ports"&&typeof target!=="string")throw Error("Connect Ports requires explicit existing port identities.");
      const chosen=resolveCanvasSection(getSections(),model,q("draw-section").value);
      if(!pendingStart){setDrawStart(snap);state("Start: "+(snap.portId||snap.xyz.map(v=>Math.round(v*1000)).join(", ")+" mm")+" · pick end, press X/Y/Z to lock axis, or type length + Enter.");return;}
      const a=exactCanvasTarget(pendingStart,model),rotation=Number(q("draw-rotation").value);
      if(q("draw-rotation").value.trim()===""||!Number.isFinite(rotation))throw Error("Enter a finite section rotation.");
      const role=toolMode==="connect-ports"?"tie":q("draw-role").value;
      if(!ROLES.includes(role))throw Error("Select a member role.");
      const m=store.addMemberFromCoordsOrPorts(a,target,{...chosen,role,rotation_deg:rotation,explicitPortsOnly:true,source:"canvas_authoring"});
      const end=store.getModel().joint_ports.find(p=>p.id===m.nj_port);
      const chain=toolMode==="add-member"&&q("draw-chain").checked;
      setDrawStart(chain?{kind:"port",portId:end.id,xyz:[...end.xyz_m]}:null);
      handleSelection(m.id,"members");
      const vHint=checkVerticalBeamHint([m.xi_m,m.yi_m,m.zi_m],[m.xj_m,m.yj_m,m.zj_m],m.role);
      state("Created "+m.id+" · "+m.section+" · "+m.role+(chain?" · continue from "+end.id:"")+"; re-solve required."+(vHint?" "+vHint:""));
    }catch(e){state(String(e.message||e));}
  }
  function drawAtOrigin(){
    if(q("tool").value!=="add-member")changeTool("add-member");
    const axes={XY:2,YZ:0,XZ:1},p=[0,0,0],off=Number(q("plane-offset").value);
    if(!Number.isFinite(off)||q("plane-offset").value.trim()==="")throw Error("Workplane offset must be finite.");
    p[axes[q("plane").value]]=off;
    clearDrawChoice();setDrawStart(null);handleWorkplaneAction({kind:"workplane",portId:null,xyz:p},{toolMode:"add-member"});
    if(pendingStart)q("canvas").querySelector("svg")?.focus({preventScroll:true});
  }
  function applyBrushToMember(name,id){
    if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
    const model=store.getModel(),chosen=resolveCanvasSection(getSections(),model,name);
    let base=model;
    if(chosen.customSection){base=structuredClone(model);base.custom_sections=[...(base.custom_sections||[]),chosen.customSection];}
    const m=base.members.find(x=>x.id===id);if(!m)throw Error("Select an actual member.");
    const span=m.physical_span_id||m.id,ids=base.members.filter(x=>(x.physical_span_id||x.id)===span).map(x=>x.id);
    const r=planSectionReassignment(base,{memberIds:ids,section:chosen.section,sections:canvasSectionRows(getSections(),base),sectionBinding:chosen.sectionBinding,instanceOverride:true});
    commitContext(r.model,"canvas_section_reassign");handleSelection(id,"members");state("Assigned "+name+" to "+ids.length+" segment(s); "+r.warnings.join(" "));
  }
  function handleSectionDrop({name,entity,snap,ambiguous}){
    try{
      resolveCanvasSection(getSections(),store.getModel(),name);
      q("draw-filter").value="";refreshDrawBrush();q("draw-section").value=name;refreshDrawBrush();
      if(ambiguous)throw Error("Overlapping members: select the exact target and use Apply brush to selected member.");
      if(entity?.kind==="members"){applyBrushToMember(name,entity.id);return;}
      if(!snap)throw Error("Drop on a visible member or valid workplane point.");
      changeTool("add-member");setDrawStart(null);handleWorkplaneAction(snap,{toolMode:"add-member"});
    }catch(e){state(e.message||String(e));}
  }
  function performPortMove(portId,xyzM){
    if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
    const r=planPortMove(store.getModel(),{portId,xyzM,loadDatum:q("move-datum").value||undefined});
    commitContext(r.model,"canvas_port_move");handleSelection(portId,"joint_ports");
    state("Moved "+portId+" · "+r.memberIds.length+" incident members and "+r.loadIds.length+" loads. "+r.warnings.join(" "));
  }
  function handlePortMove({portId,xyzM}){
    try{performPortMove(portId,xyzM);}catch(e){
      const msg=String(e.message||e);
      state(msg);
      if(/datum|distance|fraction/i.test(msg)){
        q("move-tools").hidden=false;q("draw-tools").hidden=false;
        q("move-xyz").value=xyzM.map(x=>Math.round(x*1000*1000)/1000).join(", ");
        q("move-datum")?.focus();
      }
    }
  }
  function handleMemberPoint({memberId,stationMm,ambiguous,toolMode="add-load"}){
    if(ambiguous){state("Overlapping or edge-on members: change view or select the exact member and use its load editor.");return;}
    if(!memberId||!Number.isFinite(stationMm)){state("Pick a visible member station.");return;}
    if(toolMode==="attach-member"){
      pendingAttachPick={memberId,stationMm};handleSelection(memberId,"members");showHud("attach-box");lookup.open=true;
      state("Centreline attachment station staged at "+stationMm.toFixed(1)+" mm; choose actual stub section, axis and length.");return;
    }
    if(toolMode==="physical-stub"){
      handleSelection(memberId,"members");pendingStubPick={memberId,stationMm};showHud("physical-stub-box");pendingStubPick=null;lookup.open=true;
      state("Physical stub host station staged at "+stationMm.toFixed(1)+" mm; confirm actual flange/physical datum and signed loads. Equivalent first-order actions only.");return;
    }
    pendingLoadPick={memberId,stationMm};handleSelection(memberId,"members");showHud("member-loads-box");lookup.open=true;
    state("Load station staged at "+stationMm.toFixed(1)+" mm from member i-end; enter the actual signed actions.");
  }
  const sectionDimsFor = (name) => {
    if (!name) return null;
    const row = canvasSectionRows(getSections(), store.getModel()).find((r) => r.name === name);
    const aisc=isAiscReference(name);
    if (!row || row.conflict || (!aisc&&(row.custom || row.case_custom || row.published_supplement)) ||
      !["UB","UC"].includes(row.section_type) || (!aisc&&!name.startsWith(row.section_type+" "))) return null;
    // Repository CSV D and B are metres, never infer missing dimensions.
    const h_mm = Number(row.D) * 1000, b_mm = Number(row.B) * 1000;
    return Number.isFinite(h_mm) && h_mm > 0 && Number.isFinite(b_mm) && b_mm > 0
      ? {h_mm,b_mm,family:row.section_type,sectionName:name,faceBasis:aisc?"aisc-v16-elastic-centreline":"rolled-symmetric-centreline",source:aisc?"pinned-project-aisc":"repository-catalogue"} : null;
  };
  function handleHeatPoint(d){
    if(d.receiptId){
      if(!currentResultModel||jsonEdited||lastSolvedRevision!==rev)return;
      clauseFocus={memberId:d.entityId??d.id,entityKind:d.kind==="joint_end"?"member_end":null,selectId:d.selectId??d.id,receiptId:d.receiptId,token:++clauseFocusCounter};
      handleSelection(d.selectId??d.id,d.kind==="joint_end"?"members":d.kind??"members");showHud("results-box");clauseDockMode=true;if(!popups.has("results-box"))setDock(true,"results-box",true);else{q("inspector-box").classList.remove("wb-hud-panel-hidden");q("inspector-box").open=true;}refreshResultExplorer();
      requestAnimationFrame(()=>q("results-explorer").querySelector("[data-clause-register]")?.scrollIntoView({block:"nearest"}));
      return;
    }
    if(d.kind==="joint_end"){
      const m=store.getModel().members.find(v=>v.id===d.selectId);
      if(!m||!["i","j"].includes(d.end))return;
      handleSelection(m.id,"members");jointContextSelection={memberId:m.id,end:d.end,portId:d.end==="i"?m.ni_port:m.nj_port};showHud("joint-context-box");
    }
  }
  const view = createSpatialView(q("canvas"), {
    onResultSelect:handleHeatPoint,
    onSelect: handleSelection,
    onLabelActivate:activateInputLabel,onLabelHover:hoverInputLabel,
    onMultiSelect: handleMultiSelect,
    onContext: menuForView,
    onHover: (snap) => {
      q("hover-coord").textContent = snap ? `${snap.portId ? `[${snap.portId}] ` : ""}(${snap.xyz.map((v) => v.toFixed(2)).join(", ")})` : "";
    },
    onStatus: state,
    onViewChange: (pose) => { if (q("view")) q("view").value = pose; },
    getSectionDims: sectionDimsFor,
    onWorkplaneClick: handleWorkplaneAction,onSectionDrop:handleSectionDrop,onPortMove:handlePortMove,onMemberPoint:handleMemberPoint,
  });

  const view2 = createSpatialView(q("canvas2"), {
    onResultSelect:handleHeatPoint,
    yaw: 0,
    pitch: 90,
    width: 480,
    height: 360,
    onSelect: handleSelection,
    onLabelActivate:activateInputLabel,onLabelHover:hoverInputLabel,
    onMultiSelect: handleMultiSelect,
    onContext: menuForView,
    onHover: (snap) => {
      q("hover-coord").textContent = snap ? `${snap.portId ? `[${snap.portId}] ` : ""}(${snap.xyz.map((v) => v.toFixed(2)).join(", ")})` : "";
    },
    onStatus: state,
    onViewChange: (pose) => { if (q("view2") && Array.from(q("view2").options).some((o) => o.value === pose)) q("view2").value = pose; },
    getSectionDims: sectionDimsFor,
    onWorkplaneClick: handleWorkplaneAction,onSectionDrop:handleSectionDrop,onPortMove:handlePortMove,onMemberPoint:handleMemberPoint,
  });

  // Settings may wrap to the left edge of the canvas toolbar. Keep each
  // popover inside the actual stage rather than beneath the library/inspector.
  function fitOverlayPopover(details){
    if(!details?.open)return;
    const panel=details.querySelector(".wb-overlay-settings-panel");if(!panel)return;
    const sb=stage.getBoundingClientRect(),ab=details.getBoundingClientRect();
    panel.style.maxWidth=Math.max(100,sb.width-8)+"px";
    const w=panel.getBoundingClientRect().width;
    const left=Math.max(sb.left+4,Math.min(ab.right-w,sb.right-w-4));
    const fixed=getComputedStyle(panel).position==="fixed";
    panel.style.left=(fixed?left:left-ab.left)+"px";panel.style.right="auto";
    const top=fixed?(sb.bottom-ab.bottom<110?sb.top+4:Math.max(sb.top+4,ab.bottom)):ab.bottom;
    panel.style.top=fixed?top+"px":"";
    panel.style.maxHeight=Math.max(100,Math.min(550,sb.bottom-top-5))+"px";
  }
  // A native details toggle event is queued asynchronously. At browser tab
  // zoom the fixed popover's initial top:100% would otherwise be below the
  // viewport until that event arrives. Open and fit together in the activating
  // click (including keyboard-generated clicks); then refit after scroll/layout.
  for(const k of ["overlay-settings","signed-case-details"]){
    const details=q(k),summary=details.querySelector("summary");
    summary.addEventListener("click",e=>{
      e.preventDefault();
      details.open=!details.open;
      fitOverlayPopover(details);
      if(details.open)requestAnimationFrame(()=>fitOverlayPopover(details));
    });
    details.addEventListener("toggle",()=>fitOverlayPopover(details));
  }
  const refitOverlayPopovers=()=>{for(const k of ["overlay-settings","signed-case-details"])fitOverlayPopover(q(k));};
  const overlayMain=overlayBar.querySelector(".wb-overlay-main");
  q("overlay-scroll-left").onclick=()=>overlayMain.scrollBy({left:-Math.max(120,overlayMain.clientWidth*.7),behavior:"smooth"});
  q("overlay-scroll-right").onclick=()=>overlayMain.scrollBy({left:Math.max(120,overlayMain.clientWidth*.7),behavior:"smooth"});
  overlayMain.addEventListener("scroll",refitOverlayPopovers,{passive:true});
  window.addEventListener("resize",refitOverlayPopovers,{passive:true});
  window.visualViewport?.addEventListener("resize",refitOverlayPopovers,{passive:true});
  if(typeof ResizeObserver==="function"){const ro=new ResizeObserver(refitOverlayPopovers);ro.observe(stage);}
  let overlaySelection={mode:"off"},legendFilter=null;
  let urMetric="Gov. UR",urBands=[...UR_DEFAULT_BANDS],urWindow=null,urRows=new Map(),urCritical=[];
  let signedState=null,signedMetric=null,signedMode="auto",signedMax=null,signedAbsolute=false,signedCases=[],signedResultRef=null,signedEnvelope="minmax",signedDirection="structure",activeSignedKey=null;
  let componentState=null,componentMetric=null,componentMode=null,activeComponentKey=null;
  // One bounded snapshot per result family. Cache by immutable model & solved
  // result identity plus display options, never by entity ID alone.
  const overlayCache=new Map();let overlayAnalysisBody=null;
  function cachedOverlay(family,model,result,key,build){
    const prior=overlayCache.get(family);if(prior?.model===model&&prior.result===result&&prior.key===key)return prior.value;
    const value=build();overlayCache.set(family,{model,result,key,value});return value;
  }
  function currentComponentRow(key){
    if(!COMPONENT_MODES.includes(overlaySelection.mode)||currentResultModel!==store.getModel()||jsonEdited||lastSolvedRevision!==rev)return null;
    return componentState?.byKey.get(key)??null;
  }
  function selectedComponentRows(){
    if(!componentState)return [];
    if(selectedKind==="joint_ports")return componentState.rows.filter(r=>r.portId===selectedId);
    return componentState.byEntity.get(selectedKind+"\u0000"+selectedId)??[];
  }
  function openComponentInputs(row){
    if(!currentComponentRow(componentSourceIdentity(row)))return state("Component source no longer current.");
    handleSelection(row.id,row.kind);
    if(row.end){
      jointContextSelection={memberId:row.id,end:row.end,portId:row.portId};
      q("joint-member").value=row.id;q("joint-end").value=row.end;jointDemandCase=row.caseId??"";loadJointSelection();showHud("joint-box");
    }else if(row.kind==="supports")showHud("joint-context-box");
    else showHud(row.kind==="foundations"?"foundation-rebar-box":"sleeper-box");
  }
  function updateComponentSource(){
    const box=q("component-source"),samples=selectedComponentRows();
    let row=samples.find(s=>componentSourceIdentity(s)===activeComponentKey)??samples[0];
    if(!row||!currentComponentRow(componentSourceIdentity(row))){box.hidden=true;box.replaceChildren();return;}
    const key=componentSourceIdentity(row);activeComponentKey=key;box.hidden=false;box.replaceChildren();
    Object.assign(box.dataset,{componentKey:key,componentEntity:row.id,componentEnd:row.end??"",componentPort:row.portId??"",componentCase:row.caseId??"",componentMetric:row.metric,componentValue:row.value===null?"":String(row.value),componentStatus:row.status,componentOverall:row.overallStatus});
    const add=(tag,text)=>{const e=document.createElement(tag);e.textContent=text;box.append(e);return e;};
    add("strong",row.id+(row.end?"/"+row.end:"")+" · read-only component source");
    add("p",componentCaption(row));add("p","Reported overall component status: "+row.overallStatus+(row.structuralStatus?" · Structural: "+row.structuralStatus:""));
    add("p",row.basis??"No reported source");if(row.reason)add("p",row.reason);
    if(row.portId)add("p","Canonical port: "+row.portId);
    if(row.end){
      add("p","Face plane: "+(row.face??"Not reported")+" · offset n/u/v mm: "+(row.offset_nuv_mm?.join(", ")??"Not reported")+" · marker at port");
      if(row.faceActions){const names=["Fn","Fu","Fv","Mn","Mu","Mv"];add("p",row.faceActions.map((v,i)=>names[i]+" "+(v??"N/R")+" "+(i<3?"kN":"kN·m")).join(" · "));}
    }
    if(samples.length>1){const l=document.createElement("label");l.textContent="Exact component source ";const select=document.createElement("select");select.setAttribute("aria-label","Exact component source");select.append(...samples.map(r=>new Option(componentCaption(r),componentSourceIdentity(r))));select.value=key;select.onchange=()=>openComponentRow(select.value);l.append(select);box.append(l);}
    const btn=document.createElement("button");btn.type="button";btn.className="secondary";btn.textContent=row.end?"Open exact joint end":"Open component inputs";btn.onclick=()=>openComponentInputs(row);box.append(btn);
  }
  function openComponentRow(key){
    const row=currentComponentRow(key);if(!row)return;
    activeComponentKey=key;handleSelection(row.id,row.kind);showHud("results-box");updateComponentSource();
    const t=componentLink(row).target;highlightLabelControl(t,{focus:true});view.setLabelHighlight(t);view2.setLabelHighlight(t);
  }
  q("component-source").addEventListener("focusin",()=>{const r=currentComponentRow(activeComponentKey);if(r){const t=componentLink(r).target;view.setLabelHighlight(t);view2.setLabelHighlight(t);}});
  function syncComponentState(config,body){
    const on=COMPONENT_MODES.includes(config.mode)&&!!body;q("component-metric-wrap").hidden=!on;
    if(!on){componentState=null;componentMode=null;activeComponentKey=null;return;}
    const metrics=COMPONENT_METRICS[config.mode];
    if(componentMode!==config.mode||!metrics.some(([k])=>k===componentMetric)){componentMode=config.mode;componentMetric=metrics[0][0];}
    q("component-metric").replaceChildren(...metrics.map(([k,l])=>new Option(l,k)));q("component-metric").value=componentMetric;
    const group=componentCaseGroup(config.mode,componentMetric);
    q("overlay-combo-wrap").hidden=!group;
    const opts={mode:config.mode,metric:componentMetric,caseId:group&&config.group===group?config.combo:null,bands:urBands};
    componentState=cachedOverlay("component",store.getModel(),config.result??body,JSON.stringify(opts),()=>buildComponentView(store.getModel(),config.result??body,opts));
    if(!componentState?.byKey.has(activeComponentKey))activeComponentKey=null;
    const shown=componentState.rows.filter(r=>r.anchor).length;
    q("overlay-notice").textContent="Current solved revision "+rev+" · "+shown+"/"+componentState.rows.length+" component source markers · no cross-family capacity comparison";
  }
  function paintComponentLegend(legend){
    const c=componentState;if(!c)return;
    const status=c.metric==="status"||c.metric==="case-status";
    const options=c.mode==="joint-face"?signedLegend(c.scale,c.rows.find(r=>r.unit)?.unit??"").map(x=>[x.key,x.label,x.stroke,x.interval]):status?Object.entries(UTILIZATION_KEYS).map(([k,v])=>[k,v.label,v.stroke]):[
      ...urLegend(urBands).filter(x=>x.id!=="red").map(x=>[x.id,x.label,x.stroke]),
      ...["fail","review","missing"].map(k=>[k,UR_STYLES[k].label,UR_STYLES[k].stroke])];
    for(const [k,l,stroke,interval] of options){const b=document.createElement("button");b.type="button";b.className="secondary";b.dataset.overlayLegend=k;b.textContent=l;if(interval){b.title=interval;b.setAttribute("aria-label",l+" · "+interval);}b.style.borderColor=stroke;b.setAttribute("aria-pressed",String(legendFilter===k));b.onclick=()=>{legendFilter=legendFilter===k?null:k;applyOverlayLayer(overlaySelection);};legend.append(b);}
    const note=document.createElement("span");note.className="wb-ur-legend-note";
    note.textContent=c.mode==="joint-face"?"Named "+(c.caseId??"unavailable")+" · signed ±"+Number(c.scale.maxAbs.toPrecision(4))+" "+(c.rows.find(r=>r.unit)?.unit??"")+" · port markers, exact face in source":status?"Scope-specific reported status":"Reported check only · numeric colors when evaluated; failure/review/no-evaluation retained";
    legend.append(note);
  }
  q("component-metric").onchange=()=>{componentMetric=q("component-metric").value;legendFilter=null;applyOverlayLayer(overlaySelection);};
  function currentSignedRow(key){
    if(!SIGNED_MODES.includes(overlaySelection.mode)||currentResultModel!==store.getModel()||jsonEdited||lastSolvedRevision!==rev)return null;
    return signedState?.byKey.get(key)??null;
  }
  function signedEntity(row){const kind=row.quantity==="station"?"members":"joint_ports";return (store.getModel()[kind]??[]).find(v=>v.id===row.id);}
  function selectedSignedSamples(){
    if(!signedState)return [];
    const kind=selectedKind==="members"?"members":"joint_ports";
    const port=selectedKind==="supports"?store.getModel().supports.find(s=>s.id===selectedId)?.port_id:selectedId;
    if(!["members","joint_ports","supports"].includes(selectedKind)||!port)return [];
    return signedState.byEntity.get(kind+"\u0000"+port)??[];
  }
  function updateSignedSource(){
    const box=q("signed-source"),samples=selectedSignedSamples();
    let row=samples.find(s=>signedSampleIdentity(s)===activeSignedKey);
    if(!row&&samples.length)row=samples.reduce((a,b)=>a.value===null&&b.value!==null||Math.abs(b.value??0)>Math.abs(a.value??0)?b:a);
    if(!row||!currentSignedRow(signedSampleIdentity(row))){box.hidden=true;box.replaceChildren();return;}
    const key=signedSampleIdentity(row);activeSignedKey=key;box.hidden=false;box.replaceChildren();
    box.dataset.signedKey=key;box.dataset.signedEntity=row.id;box.dataset.signedCase=row.caseId;box.dataset.signedMetric=row.component;box.dataset.signedValue=row.value===null?"":String(row.value);box.dataset.signedStation=row.station??"";box.dataset.signedDirection=row.direction??"";
    const heading=document.createElement("strong");heading.textContent=row.id+" · read-only signed solver source";
    const summary=document.createElement("p");summary.textContent=signedSampleCaption(row);
    const basis=document.createElement("p");basis.className="muted";basis.textContent=row.basis;
    const origin=document.createElement("p");origin.textContent="Source coordinate (global XYZ m): "+(row.anchor?row.anchor.join(", "):"Not reported");
    box.append(heading,summary,basis,origin);
    if(row.coverage&&!row.coverage.complete){const warning=document.createElement("p");warning.textContent="PARTIAL sampled envelope · missing cases "+(row.coverage.missingCases.join(", ")||"none")+" · missing components "+row.coverage.missingComponents+" · rejected stations "+row.coverage.rejectedStations;box.append(warning);}
    if(row.supportIds){const p=document.createElement("p");p.textContent="Support IDs at this solver port: "+row.supportIds.join(", ");box.append(p);}
    if(samples.length>1){const label=document.createElement("label");label.textContent="Exact returned source ";const select=document.createElement("select");select.setAttribute("aria-label","Exact signed source sample");select.append(...samples.map(s=>new Option(signedSampleCaption(s),signedSampleIdentity(s))));select.value=key;select.onchange=()=>openSignedSample(select.value);label.append(select);box.append(label);}
    if(row.quantity==="station"){const btn=document.createElement("button");btn.type="button";btn.className="secondary";btn.textContent="Open member inputs";btn.onclick=()=>{handleSelection(row.id,"members");showHud("inspector-box");};box.append(btn);}
  }
  function openSignedSample(key){
    const row=currentSignedRow(key);if(!row)return;
    const entity=signedEntity(row);if(!entity)return state("No current exact model entity for this source.");
    activeSignedKey=key;handleSelection(row.id,row.quantity==="station"?"members":"joint_ports");showHud("results-box");updateSignedSource();
    const t=signedSourceLink(entity,row).target;highlightLabelControl(t,{focus:true});view.setLabelHighlight(t);view2.setLabelHighlight(t);
  }
  q("signed-source").addEventListener("focusin",()=>{const row=currentSignedRow(activeSignedKey),entity=row&&signedEntity(row);if(row&&entity){const t=signedSourceLink(entity,row).target;view.setLabelHighlight(t);view2.setLabelHighlight(t);}});
  function syncSignedState(config,body){
    const on=SIGNED_MODES.includes(config.mode)&&!!body;
    const scopeOption=Array.from(q("overlay-scope").options).find(o=>o.value==="critical");if(scopeOption)scopeOption.textContent=on?"Peak sampled magnitude":"Reported critical";
    q("signed-metric-wrap").hidden=!on;q("signed-options").hidden=!on;
    q("signed-direction-wrap").hidden=!on||config.mode!=="reaction-values";
    q("signed-envelope-options").hidden=!on||config.mode!=="station-envelope";if(config.mode!=="station-envelope")q("signed-case-details").open=false;
    if(!on){signedState=null;activeSignedKey=null;return;}
    const result=config.result??body,metrics=signedMetrics(config.mode);
    if(!metrics.some(m=>m.key===signedMetric))signedMetric=metrics[0].key;
    q("signed-metric").replaceChildren(...metrics.map(m=>new Option(m.label+" ("+m.unit+")",m.key)));q("signed-metric").value=signedMetric;
    const available=namedResultCombos(result,"ULS");
    if(result!==signedResultRef){signedResultRef=result;signedCases=available.slice();}
    else signedCases=signedCases.filter(c=>available.includes(c));
    const list=q("signed-case-list");list.replaceChildren();
    const title=document.createElement("legend");title.textContent="Named ULS combinations in envelope";list.append(title);q("signed-case-details").querySelector("summary").textContent="ULS cases ("+signedCases.length+")";
    if(config.mode==="station-envelope")for(const name of available){const wrap=document.createElement("label"),input=document.createElement("input");input.type="checkbox";input.checked=signedCases.includes(name);input.dataset.signedCase=name;input.onchange=()=>{signedCases=available.filter(c=>Array.from(list.querySelectorAll("input")).some(i=>i.dataset.signedCase===c&&i.checked));legendFilter=null;applyOverlayLayer(overlaySelection);};wrap.append(input,document.createTextNode(name));list.append(wrap);}
    q("signed-max").disabled=signedMode!=="fixed";
    const opts={mode:config.mode,group:config.group,caseId:config.combo,component:signedMetric,caseIds:signedCases,envelope:signedEnvelope,direction:signedDirection,scaleMode:signedMode,scaleMax:signedMax,absolute:signedAbsolute};
    signedState=cachedOverlay("signed",store.getModel(),result,JSON.stringify(opts),()=>buildSignedView(store.getModel(),result,opts));
    if(!signedState?.byKey.has(activeSignedKey))activeSignedKey=null;
    if(config.mode==="station-envelope"&&!signedCases.length)q("overlay-notice").textContent="Select named ULS cases for sampled envelope";
  }
  function paintSignedLegend(legend){
    if(!signedState)return;
    const v=signedState,unit=signedMetrics(v.mode).find(m=>m.key===v.component)?.unit??"";
    for(const item of signedLegend(v.scale,unit)){const key=item.key,b=document.createElement("button");b.type="button";b.className="secondary";b.dataset.overlayLegend=key;b.textContent=item.label;b.title=item.interval;b.setAttribute("aria-label",item.label+" · "+item.interval);b.style.borderColor=item.stroke;b.setAttribute("aria-pressed",String(legendFilter===key));b.onclick=()=>{legendFilter=legendFilter===key?null:key;applyOverlayLayer(overlaySelection);};legend.append(b);}
    const note=document.createElement("span");note.className="wb-ur-legend-note";
    const f=x=>String(Number(x.toPrecision(4))),max=v.scale.maxAbs;
    const scale=v.scale.absolute?"0…"+f(max):"±"+f(max);
    const type=v.mode==="station-envelope"?"Sampled scalar envelope of "+v.caseIds.join(", ")+(v.partialEntities?" · PARTIAL "+v.partialEntities+" members":""):v.mode==="station"?"Exact returned local cut samples":v.mode==="displacement"?"Exact nodal values (not interior shape)":"Exact global port reactions · "+(v.direction==="support"?"load on support":"support on structure");
    note.textContent=type+" · "+v.scale.mode+" "+scale+" "+unit+" · bins max/3, 2max/3 · "+v.scale.finiteCount+" numeric samples · "+v.missingEntities+" entities without numeric source"+(v.scale.mode==="fixed"?" · colors clipped only":"");
    note.title="Actual maximum absolute reported value "+v.scale.observedMaxAbs+" "+unit+"; critical label scope ranks magnitude, not capacity.";
    legend.append(note);
  }
  q("signed-metric").onchange=()=>{signedMetric=q("signed-metric").value;legendFilter=null;applyOverlayLayer(overlaySelection);};
  q("signed-direction").onchange=()=>{signedDirection=q("signed-direction").value;legendFilter=null;applyOverlayLayer(overlaySelection);};
  q("signed-envelope").onchange=()=>{signedEnvelope=q("signed-envelope").value;legendFilter=null;applyOverlayLayer(overlaySelection);};
  for(const key of ["signed-scale","signed-max","signed-absolute"])q(key).addEventListener("change",()=>{
    const mode=q("signed-scale").value,max=Number(q("signed-max").value);
    q("signed-max").disabled=mode!=="fixed";
    if(mode==="fixed"&&(!Number.isFinite(max)||max<=0)){q("overlay-notice").textContent="Enter a positive fixed maximum; previous valid scale retained.";return;}
    signedMode=mode;signedMax=mode==="fixed"?max:null;signedAbsolute=q("signed-absolute").checked;legendFilter=null;applyOverlayLayer(overlaySelection);
  });
  function currentURRow(id){
    if(overlaySelection.mode!=="ur"||!currentResultModel||currentResultModel!==store.getModel()||jsonEdited||lastSolvedRevision!==rev)return null;
    return urRows.get(id)??null;
  }
  function updateURSource(){
    const box=q("ur-source"),row=selectedKind==="members"?currentURRow(selectedId):null;
    box.hidden=!row;box.replaceChildren();if(!row)return;
    box.dataset.urMember=row.id;box.dataset.urMetric=row.metric;box.dataset.urCase=row.source??"";box.dataset.urValue=row.value===null?"":String(row.value);
    const heading=document.createElement("strong");heading.textContent=row.id+" · read-only reported check";
    const text=document.createElement("p");text.textContent=urLabel(row);
    const basis=document.createElement("p");basis.className="muted";basis.textContent=row.scope+" · overall governing UR "+(row.overallUR===null?"not reported":(row.overallLowerBound?"≥ ":"")+row.overallUR);
    box.append(heading,text,basis);
    if(row.warning){const warn=document.createElement("p");warn.textContent=row.warning;box.append(warn);}
    const btn=document.createElement("button");btn.type="button";btn.className="secondary";btn.textContent="Open member inputs";btn.onclick=()=>{handleSelection(row.id,"members");showHud("inspector-box");};box.append(btn);
  }
  function openURMember(id){
    const row=currentURRow(id);if(!row)return;
    handleSelection(id,"members");showHud("results-box");updateURSource();
    const m=store.getModel().members.find(v=>v.id===id);if(!m)return;
    const t=urResultLink(m,row).target;highlightLabelControl(t,{focus:true});view.setLabelHighlight(t);view2.setLabelHighlight(t);
  }
  function navigateUR(step){
    if(!urCritical.length)return;const i=urCritical.findIndex(r=>r.id===selectedId);
    const n=i<0?(step>0?0:urCritical.length-1):(i+step+urCritical.length)%urCritical.length;
    openURMember(urCritical[n].id);
  }
  function paintURLegend(legend){
    const button=(key,item)=>{
      const b=document.createElement("button");b.type="button";b.className="secondary";b.dataset.overlayLegend=key;const short={fail:"FAIL / exhausted",review:"REVIEW",lower:"Lower bound",missing:"Not reported",outside:"Outside window"};b.textContent=item.symbol+" "+(short[key]??item.label);b.setAttribute("aria-label",item.label);
      b.style.borderColor=item.stroke;b.setAttribute("aria-pressed",String(legendFilter===key));b.title=item.label+" · Filter this visual band or status pattern; geometry remains visible";
      b.onclick=()=>{legendFilter=legendFilter===key?null:key;applyOverlayLayer(overlaySelection);};legend.append(b);
    };
    for(const item of urLegend(urBands))button(item.id,item);
    for(const key of ["fail","review","lower","missing",...(urWindow?["outside"]:[])])button(key,UR_STYLES[key]);
    const values=[...urRows.values()].map(r=>r.value).filter(v=>v!==null);
    const note=document.createElement("span");note.className="wb-ur-legend-note";
    const min=values.length?Math.min(...values):null,max=values.length?Math.max(...values):null;const f=v=>String(Number(v.toPrecision(4)));
    note.textContent=(urWindow?"Fixed display "+urWindow.join("–"):"Auto display "+(values.length?f(min)+"–"+f(max):"no numeric values"))+" · "+urMetric+" · status patterns retained";note.title=values.length?"Actual reported range "+min+"–"+max+"; engineering status unchanged.":"No numeric values reported.";
    legend.append(note);
  }
  function updateURDisplay(){
    q("ur-min").disabled=q("ur-range").value!=="fixed";q("ur-max").disabled=q("ur-range").value!=="fixed";
    let nextBands,nextWindow;
    try{
      nextBands=validateURBands([0,1,2].map(i=>Number(q("ur-band-"+i).value)).concat(1));
      const mode=q("ur-range").value;
      nextWindow=validateURRange(mode,q("ur-min").value.trim()?Number(q("ur-min").value):NaN,q("ur-max").value.trim()?Number(q("ur-max").value):NaN);
    }catch(e){q("overlay-notice").textContent=e.message;return;}
    urBands=nextBands;urWindow=nextWindow;legendFilter=null;applyOverlayLayer(overlaySelection);
  }
  q("ur-prev").onclick=()=>navigateUR(-1);q("ur-next").onclick=()=>navigateUR(1);
  q("ur-source").addEventListener("focusin",()=>{const row=currentURRow(selectedId),m=store.getModel().members.find(v=>v.id===selectedId);if(row&&m){const t=urResultLink(m,row).target;view.setLabelHighlight(t);view2.setLabelHighlight(t);}});
  q("ur-metric").addEventListener("change",()=>{urMetric=q("ur-metric").value;legendFilter=null;applyOverlayLayer(overlaySelection);});
  for(const key of ["ur-band-0","ur-band-1","ur-band-2","ur-range","ur-min","ur-max"])q(key).addEventListener("change",updateURDisplay);
  const fixedArrowMax=()=>{const n=Number(q("overlay-range-max").value);return q("overlay-range").value==="fixed"&&Number.isFinite(n)&&n>0?n:null;};
  const comboKey=({group,combo})=>JSON.stringify([group,combo]);
  function currentLabelConfig(){
    return normalizeLabelConfig({groups:LABEL_GROUPS.filter(g=>q("overlay-group-"+g).checked),scope:q("overlay-scope").value,font:Number(q("overlay-font").value),density:Number(q("overlay-density").value)});
  }
  function applyLabelConfig(custom=true){
    if(custom)q("overlay-preset").value="custom";
    const config=currentLabelConfig();view.setLabelConfig(config);view2.setLabelConfig(config);
  }
  function syncOverlayToolbar(config){
    const last=overlaySelection;
    if(config.mode!==last.mode||config.result!==last.result)legendFilter=null;
    overlaySelection=config;
    const body=workbenchResultBody(currentResultModel===store.getModel()&&!jsonEdited&&lastSolvedRevision===rev?currentResult:null);
    if(!body)overlayCache.clear();
    if(body!==overlayAnalysisBody){overlayAnalysisBody=body;view.setAnalysisResult(body);view2.setAnalysisResult(body);}
    const modes=resultOverlayModes(body);
    const select=q("overlay-mode");select.replaceChildren(...modes.map(([v,l])=>new Option(l,v)));select.value=config.mode;
    const combos=resultOverlayCombinations(body,config.mode),comb=q("overlay-combo");
    comb.replaceChildren(...combos.map(v=>new Option(v.group+" · "+v.combo,comboKey(v))));
    if(config.group&&config.combo)comb.value=comboKey(config);
    q("overlay-combo-wrap").hidden=!["reactions","deflection","station","displacement","reaction-values"].includes(config.mode);
    q("overlay-scale-wrap").hidden=config.mode!=="deflection";q("overlay-scale").value=String(config.scale??1);
    q("overlay-range").disabled=config.mode!=="reactions";q("overlay-range-max").disabled=config.mode!=="reactions"||q("overlay-range").value!=="fixed";
    q("overlay-notice").textContent=body?"Current solved revision "+rev:"No current result · solve first";
    const isUR=config.mode==="ur"&&body;
    q("ur-metric-wrap").hidden=!isUR;q("ur-options").hidden=!isUR;q("ur-nav").hidden=!isUR;
    if(isUR){
      const available=availableURMetrics(config.result??body);if(!available.some(([k])=>k===urMetric))urMetric="Gov. UR";
      q("ur-metric").replaceChildren(...available.map(([v,l])=>new Option(l,v)));q("ur-metric").value=urMetric;
      q("ur-min").disabled=q("ur-range").value!=="fixed";q("ur-max").disabled=q("ur-range").value!=="fixed";
      const ur=cachedOverlay("ur",store.getModel(),config.result??body,JSON.stringify([urMetric,urBands]),()=>({rows:new Map((store.getModel().members??[]).map(m=>[m.id,reportedURMetric(config.result??body,m.id,urMetric,urBands)])),critical:criticalURRows(store.getModel(),config.result??body,urMetric,urBands)}));urRows=ur.rows;urCritical=ur.critical;
      const i=urCritical.findIndex(r=>r.id===selectedId);q("ur-count").textContent=(i>=0?(i+1)+"/":"")+urCritical.length+" critical";
      q("ur-prev").disabled=q("ur-next").disabled=!urCritical.length;
    }else{urRows=new Map();urCritical=[];}
    syncSignedState(config,body);syncComponentState(config,body);
    const legend=q("overlay-legend");legend.replaceChildren();
    if(config.mode==="utilization"){
      for(const [key,item]of Object.entries(UTILIZATION_KEYS)){
        const b=document.createElement("button");b.type="button";b.className="secondary";b.dataset.overlayLegend=key;b.textContent=item.symbol+" "+item.label;
        b.style.borderColor=item.stroke;b.setAttribute("aria-pressed",String(legendFilter===key));b.title="Show only this result category; geometry remains visible";
        b.onclick=()=>{legendFilter=legendFilter===key?null:key;applyOverlayLayer(overlaySelection);};legend.append(b);
      }
    }else if(config.mode==="ur")paintURLegend(legend);
    else if(SIGNED_MODES.includes(config.mode))paintSignedLegend(legend);
    else if(COMPONENT_MODES.includes(config.mode))paintComponentLegend(legend);
    else if(config.mode==="reactions")legend.textContent="Signed support-on-structure force arrows · kN · "+(fixedArrowMax()!=null?"fixed 0–"+fixedArrowMax()+" kN (above max clipped)":q("overlay-range").value==="fixed"?"auto until positive fixed max supplied":"auto range")+" · moments not drawn";
    else if(config.mode==="deflection")legend.textContent="Solid: recovered native linear displacement · dashed: nodal fallback · "+(config.scale??1)+"× display only";
    legend.hidden=config.mode==="off";
  }
  // Re-evaluate only after changed overlay paint, not during manual drags.
  // The original SVG labels remain actual click targets, not cloned controls.
  function queueTraceClearance(){
    const popup=popups.get("results-box");if(!popup)return;
    requestAnimationFrame(()=>{
      const stageRect=stage.getBoundingClientRect();
      const labels=Array.from(stage.querySelectorAll('svg [data-ur-label-member],svg [data-other-clause-failure-member],svg [data-overlay-field]'))
        .map(x=>x.getBoundingClientRect()).filter(r=>r.width>0&&r.height>0);
      popup.avoidLabels(labels,stageRect);
    });
  }
  function applyOverlayLayer(config){
    syncOverlayToolbar(config);refitOverlayPopovers();
    const layer={...config,statusFilter:legendFilter,reactionMax:fixedArrowMax(),metric:urMetric,urBands,urRange:urWindow,signedState,componentState};view.setResultOverlay(layer);view2.setResultOverlay(layer);updateURSource();updateSignedSource();updateComponentSource();queueTraceClearance();
  }
  function requestCanvasOverlay(mode,group=null,combo=null,scale=null){
    // Update existing inspector state, not a second independent result mode.
    refreshResultExplorer();
    const ok=setResultExplorerOverlay(q("results-explorer"),{mode,group,combo,scale});
    if(ok)refreshResultExplorer();
    else q("overlay-notice").textContent=mode==="off"?"No current result":"Mode unavailable for the current result · solve or review";
  }
  for(const key of ["scope","font","density",...LABEL_GROUPS.map(g=>"group-"+g)])q("overlay-"+key).addEventListener("change",()=>applyLabelConfig());
  q("overlay-preset").addEventListener("change",()=>{
    const p=OVERLAY_PRESETS[q("overlay-preset").value];if(!p)return;
    for(const g of LABEL_GROUPS)q("overlay-group-"+g).checked=p.groups.includes(g);
    q("overlay-scope").value=p.scope;if(p.density)q("overlay-density").value=String(p.density);q("input-labels").checked=true;q("input-labels").dispatchEvent(new Event("change"));
    applyLabelConfig(false);const preferred=q("overlay-preset").value==="connection-results"&&!Array.from(q("overlay-mode").options).some(o=>o.value===p.mode)?["joint-status","foundation","sleeper","joint-face"].find(m=>Array.from(q("overlay-mode").options).some(o=>o.value===m))??p.mode:p.mode;requestCanvasOverlay(preferred);
    if(q("overlay-preset").value==="connections")q("overlay-notice").textContent="Joint IDs/restraints · use Connections · results for reported checks";
  });
  q("overlay-mode").addEventListener("change",()=>{const mode=q("overlay-mode").value;q("overlay-preset").value="custom";requestCanvasOverlay(mode);});
  q("overlay-combo").addEventListener("change",()=>{const [g,c]=JSON.parse(q("overlay-combo").value);requestCanvasOverlay(overlaySelection.mode,g,c);});
  q("overlay-scale").addEventListener("change",()=>requestCanvasOverlay(overlaySelection.mode,overlaySelection.group,overlaySelection.combo,Number(q("overlay-scale").value)));
  for(const key of ["overlay-range","overlay-range-max"])q(key).addEventListener("change",()=>applyOverlayLayer(overlaySelection));
  for (const [canvas, viewport] of [[q("canvas"), view], [q("canvas2"), view2]]) {
    canvas.addEventListener("pointerenter",()=>{activeViewport=viewport;});
    canvas.addEventListener("pointermove",()=>{activeViewport=viewport;});
    canvas.addEventListener("pointerleave",()=>{if(activeViewport===viewport)activeViewport=null;});
    canvas.addEventListener("focusin",()=>{activeViewport=viewport;});
  }

  function syncWorkplaneToViews() {
    const plane = q("plane").value;
    const offset = Number(q("plane-offset").value || 0);
    const snap = Number(q("snap-step").value || 0.1);
    view.setWorkplane(plane, offset, snap);
    view2.setWorkplane(plane, offset, snap);
  }

  function setSharedSlice(axis, station = 0) {
    activeSlice = { axis, station, tol: 0.05 };
    view.setSlice(activeSlice);
    if (secondaryEnabled) view2.setSlice(activeSlice);
    updateSelectionText();
  }

  function populateSliceStations(model) {
    const axis = q("slice-axis").value;
    const sel = q("slice-station");
    if (axis === "all") {
      sel.innerHTML = `<option value="">All stations</option>`;
      sel.disabled = true;
      setSharedSlice("all");
      return;
    }
    const g=deriveWorkbenchGrid(model);
    const vals = axis === "X" ? (g.x_stations_m || []) : axis === "Y" ? (g.y_elevations_m || []) : (g.z_stations_m || []);
    const old = sel.value;
    // Cap rendered <option> DOM nodes at 160 sampled evenly across 10k+ stations to prevent select-box reflow stall
    const step = vals.length > 160 ? Math.ceil(vals.length / 160) : 1;
    const sampled = step > 1 ? vals.filter((_, idx) => idx % step === 0) : vals;
    // If editing elsewhere changes the sampled station grid, keep an already
    // selected station whenever it still exists, without exceeding the cap.
    if (old !== "" && vals.some(v => String(v) === old) && !sampled.some(v => String(v) === old)) {
      if (sampled.length === 160) sampled.pop();
      sampled.push(Number(old));
      sampled.sort((a, b) => a - b);
    }
    const frag = document.createDocumentFragment();
    for (const v of sampled) {
      const opt = document.createElement("option");
      opt.value = String(v);
      opt.textContent = `${axis} = ${Number(v).toFixed(2)} m`;
      frag.append(opt);
    }
    sel.replaceChildren(frag);
    sel.disabled = !sampled.length;
    if (sampled.length) {
      sel.value = sampled.some((v) => String(v) === old) ? old : String(sampled[0]);
      setSharedSlice(axis, Number(sel.value));
    } else {
      setSharedSlice("all");
    }
  }

  function renderArrayInstances(model) {
    const box = q("arr-instances");
    const insts = model.array_instances || [];
    if (!insts.length) {
      box.innerHTML = `<span class="muted">No array instances yet.</span>`;
      return;
    }
    box.replaceChildren(
      ...insts.map((inst) => {
        const row = document.createElement("div");
        row.className = "saved-row";
        const ovKeys = Object.keys(inst.override_ownership || {});
        const lbl = document.createElement("span");
        const arrayDef = model.array_defs.find(d => d.id === inst.array_def_id);
        const shownTopology = arrayDef && arrayTemplateChoices.find(
          ([id]) => id === savedArrayTopologyId(model, arrayDef))?.[1];
        const converted = isParametricSnapshot(model, arrayDef);
        const legacyXZ = String(arrayDef?.plane).toUpperCase() === "XZ";
        lbl.textContent = `${inst.id} @ (${inst.station_xyz_m.map((v) => Number(v).toFixed(2)).join(", ")}) · ${inst.detached ? "DETACHED" : "LINKED"}${shownTopology ? " · " + shownTopology : ""}${converted ? " · converted source snapshot " + arrayDef.id + " (no generic rebuild)" : ""}${legacyXZ ? " · legacy XZ geometry" : ""}${ovKeys.length ? ` · overrides:${ovKeys.length}` : ""}`;
        row.append(lbl);

        const acts = document.createElement("div");
        acts.className = "actions";
        if (!inst.detached) {
          const def = model.array_defs.find(d=>d.id===inst.array_def_id);
          const axis = {XY:2,YZ:0,XZ:1}[def?.plane?.toUpperCase()];
          const stationInput = document.createElement("input");
          stationInput.type="number"; stationInput.step="0.1"; stationInput.value=String(inst.station_xyz_m[axis]);
          stationInput.setAttribute("aria-label", `New station ${inst.id} (m)`); stationInput.dataset.wbInstStation=inst.id;
          let linkedPorts, stationBindingError;
          try { linkedPorts=arrayStationPortIds(model,inst.id); }
          catch(e) { linkedPorts=new Set();stationBindingError=String(e.message||e); }
          const hasFooting=model.supports.some(s=>linkedPorts.has(s.port_id)&&s.foundation_id);
          let footingPolicy=null;
          if(hasFooting){
            footingPolicy=document.createElement("select"); footingPolicy.setAttribute("aria-label", `Foundation datum for ${inst.id}`);
            for(const [value,label] of [["","Foundation datum"],["keep","Keep footing fixed"],["move","Move whole footing"]]){
              const option=document.createElement("option");option.value=value;option.textContent=label;footingPolicy.append(option);
            }
          }
          const moveBtn=document.createElement("button"); moveBtn.type="button"; moveBtn.className="secondary";
          moveBtn.dataset.wbInstMove=inst.id; moveBtn.textContent="Move station";
          if(stationBindingError) {
            moveBtn.disabled=true;
            const note=document.createElement("span");note.className="muted";note.textContent=stationBindingError;
            acts.append(note);
          }
          moveBtn.onclick=()=>{
            try {
              store.moveArrayStation(inst.id,stationInput.value,{foundationPolicy:footingPolicy?.value||null});
              const current=store.getModel();
              if(q("arr-id").value.trim()===inst.array_def_id) q("arr-stations").value=current.array_instances.filter(i=>i.array_def_id===inst.array_def_id).map(i=>i.station_xyz_m[axis]).sort((a,b)=>a-b).join(", ");
              state(`Moved ${inst.id}; member IDs, actions, supports and overrides retained. Review changed spans and re-solve.`);
            } catch(e) { state(String(e.message||e)); }
          };
          acts.append(stationInput); if(footingPolicy) acts.append(footingPolicy); acts.append(moveBtn);
          const ovBtn = document.createElement("button");
          ovBtn.type = "button";
          ovBtn.className = "secondary";
          ovBtn.dataset.wbInstOverride = inst.id;
          ovBtn.textContent = "Edit selected instance member";
          const memberSelect = document.createElement("select");
          memberSelect.dataset.wbInstMember = inst.id;
          memberSelect.setAttribute("aria-label", `Select member in ${inst.id}`);
          memberSelect.append(new Option("Select actual member", ""));
          for(const owned of model.members.filter(m => m.provenance?.array_instance_id === inst.id)) {
            memberSelect.append(new Option(`${owned.id} · ${owned.role} · ${owned.section}`, owned.id));
          }
          ovBtn.disabled = true;
          memberSelect.onchange = () => { ovBtn.disabled = !memberSelect.value; };
          ovBtn.onclick = () => {
            const current = store.getModel().members.find(m => m.id === memberSelect.value && m.provenance?.array_instance_id === inst.id);
            if (!current) { state("Select an actual member in this array instance."); return; }
            handleSelection(current.id,"members");
            state(`Inspect ${current.id}. Apply Member Edit to create its explicit instance override; selection alone changes nothing.`);
          };

          const detBtn = document.createElement("button");
          detBtn.type = "button";
          detBtn.className = "secondary";
          detBtn.dataset.wbInstDetach = inst.id;
          detBtn.textContent = "Detach";
          detBtn.onclick = () => {
            store.detachArrayInstance(inst.id);
            state(`Detached ${inst.id} from parent ArrayDef.`);
          };
          acts.append(memberSelect, ovBtn, detBtn);
        }
        row.append(acts);
        return row;
      })
    );
  }

  function commitContext(nextModel,reason,options){
    if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
    store.applyCanonicalEdit(nextModel,reason,options);
    hudBody.scrollTop=0;
    return true;
  }
  const supportTemplatePanel=createSupportTemplatePanel(q("support-templates"),{getModel:()=>store.getModel(),onStatus:state,onCommit:commitContext,onLoad:m=>{
    if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
    validateSavedBindings([...(m.members||[]).map(x=>x.section),...(m.sleepers||[]).map(x=>x.section)],m.metadata?.published_section_bindings);
    store.applyCanonicalEdit(m,"support_template_load");handleSelection(null);showHud("support-templates-box");
  }});
  const ui=(tag,label)=>{const el=document.createElement(tag);if(label!==undefined)el.textContent=label;return el;};
  function inputField(parent,label,{value="",options=null,type="text"}={}){
    const wrap=ui("label",label),input=ui(options?"select":"input");
    if(options)input.append(...options.map(([v,l])=>new Option(l,v)));
    else {input.type=type;if(type==="number")input.step="any";}
    if(value!=="")input.value=value;input.setAttribute("aria-label",label);wrap.append(input);parent.append(wrap);return input;
  }
  function sectionInput(parent,model,current=""){
    const rows=getSections(), names=[...new Set([...rows.map(r=>r.name),...(model.custom_sections||[]).map(r=>r.name)])].sort();
    const section=inputField(parent,"Section designation",{options:[["","Select exact section"],...names.map(n=>[n,n])],value:current});
    return {section,names};
  }
  function finiteInput(input,label){if(input.value.trim()===""||!Number.isFinite(Number(input.value)))throw Error("Supply "+label+" as a finite number.");return Number(input.value);}
  function syncExactMemberSection(){
    const editor=exactMemberEditor;
    if(!editor)return;
    editor.catalogue=getSections();
    const rows=canvasSectionRows(editor.catalogue,store.getModel());
    const brushSection=q("draw-section").value;
    const brushAvailable=rows.some(row=>row.name===brushSection&&!row.conflict);
    editor.follow.disabled=!brushAvailable;
    if(!brushAvailable)editor.follow.checked=false;
    const requested=editor.follow.checked?brushSection:editor.overrideName;
    const row=rows.find(r=>r.name===requested);
    const options=[new Option("Select exact section",""),...rows.map(r=>{
      const option=new Option(r.name+(r.conflict?" · CONFLICT":isAiscReference(r.name)?" · AISC elastic":r.custom?" · custom":r.published_supplement?" · published":""),r.name);
      option.disabled=!!r.conflict;return option;
    })];
    if(requested&&!row){const missing=new Option(requested+" · unavailable",requested);missing.disabled=true;options.push(missing);}
    editor.section.replaceChildren(...options);
    editor.section.value=requested;
    editor.add.disabled=!row||!!row.conflict;
    const basis=!requested?"Choose an exact section; no substitute.":!row||row.conflict?"Section identity unavailable/conflicting; choose another exact section.":isAiscReference(row.name)?"AISC v16 · elastic only; worker validates source":row.custom?"Model/custom · properties unverified":row.published_supplement?"Published supplement · pinned"+(row.elastic_reference_only?" · ELASTIC REFERENCE only (capacity not evaluated)":""):"Repository DB";
    editor.source.textContent=(editor.follow.checked?"Active drawing section: ":"Exact member override: ")+(requested?requested+" · ":"")+basis;
  }
  function buildExactMemberEditor(model){
    if(exactMemberEditor){
      const modelChanged=exactMemberEditor.model!==model;
      if(!modelChanged&&exactMemberEditor.catalogue===getSections())return;
      exactMemberEditor.model=model;
      if(modelChanged)for(const ep of exactMemberEditor.endpoints)ep.list.replaceChildren(...model.joint_ports.slice(0,200).map(p=>new Option(p.xyz_m.map(x=>Number((x*exactMemberEditor.scale()).toPrecision(9))).join(",")+" "+exactMemberEditor.units.value,p.id)));
      syncExactMemberSection();
      return;
    }
    const host=q("create-member-editor"),form=ui("div");form.className="wb-author-form";host.replaceChildren();
    const endpoints=[];
    const note=ui("p","Enter exact global XYZ in the selected units or choose an existing port. Coincident coordinates without the same port stay independent; no automatic connection.");note.className="muted";
    const units=inputField(form,"Coordinate input units",{options:[["mm","Millimetres (mm)"],["m","Metres (m)"]],value:"mm"});const scale=()=>units.value==="m"?1:1000;let priorScale=1000;
    const box=ui("div");box.className="wb-entity-fields";
    const endpoint=(end)=>{
      const wrap=ui("fieldset");wrap.append(ui("legend",end==="i"?"Start (i)":"Finish (j)"));
      const port=inputField(wrap,end+" existing port ID (blank = new XYZ)");
      const list=ui("datalist");list.id="wb-exact-port-"+end;
      list.append(...model.joint_ports.slice(0,200).map(p=>new Option(p.xyz_m.map(x=>Number((x*1000).toPrecision(9))).join(",")+" mm",p.id)));
      port.setAttribute("list",list.id);port.autocomplete="off";wrap.append(list);
      const coords=["X","Y","Z"].map(axis=>inputField(wrap,end+" "+axis+" (mm)",{type:"number"}));
      port.oninput=()=>coords.forEach(input=>input.disabled=Boolean(port.value.trim()));
      const pickBtn=ui("button","Pick "+end+" from canvas");pickBtn.type="button";pickBtn.className="secondary";
      pickBtn.onclick=()=>{pendingExactPick={end,port,coords,scale,units};if(q("tool").value==="select")changeTool("add-member");state("Click a port or workplane point on the canvas for exact "+end+"-end.");};
      wrap.append(pickBtn);
      box.append(wrap);
      endpoints.push({end,port,coords,list});
      return ()=>port.value.trim()||coords.map((x,i)=>finiteInput(x,end+" "+"XYZ"[i])/scale());
    };
    const i=endpoint("i"),j=endpoint("j");
    const followLabel=ui("label","Follow active drawing section"),follow=ui("input");follow.type="checkbox";follow.checked=true;
    follow.setAttribute("aria-label","Follow active drawing section");followLabel.prepend(follow);form.append(followLabel);
    const {section}=sectionInput(form,model,q("draw-section").value);
    const source=ui("p");source.className="muted";source.setAttribute("role","status");source.dataset.wb="exact-section-source";form.append(source);
    units.onchange=()=>{const k=scale();for(const ep of endpoints){ep.coords.forEach((c,i)=>{if(c.value!==""&&Number.isFinite(Number(c.value)))c.value=String(Number(c.value)/priorScale*k);const text=ep.end+" "+"XYZ"[i]+" ("+units.value+")";c.setAttribute("aria-label",text);c.parentElement.firstChild.textContent=text;});ep.list.replaceChildren(...store.getModel().joint_ports.slice(0,200).map(p=>new Option(p.xyz_m.map(x=>Number((x*k).toPrecision(9))).join(",")+" "+units.value,p.id)));}priorScale=k;};
    const add=ui("button","Create exact member");add.type="button";
    const editor={model,follow,section,source,endpoints,units,scale,add,overrideName:""};
    exactMemberEditor=editor;
    follow.onchange=()=>{if(!follow.checked)editor.overrideName=section.value;syncExactMemberSection();};
    section.onchange=()=>{editor.overrideName=section.value;follow.checked=false;syncExactMemberSection();};
    syncExactMemberSection();
    const role=inputField(form,"Role",{options:ROLES.map(r=>[r,r]),value:q("draw-role").value||"beam"});
    const rotation=inputField(form,"Section rotation (°)",{type:"number",value:q("draw-rotation").value||0});
    add.onclick=()=>{try{
      if(exactMemberEditor!==editor||store.getModel()!==editor.model)throw Error("Model changed; select or reopen the editor.");
      if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
      syncExactMemberSection();
      const chosen=resolveCanvasSection(getSections(),editor.model,section.value);
      const m=store.addMemberFromCoordsOrPorts(i(),j(),{...chosen,role:role.value,rotation_deg:finiteInput(rotation,"section rotation"),explicitPortsOnly:true,source:"exact_canvas_authoring"});
      // Preserve intended section/role for a repeated member, but never repeat coordinates accidentally.
      for(const ep of endpoints){ep.port.value="";ep.coords.forEach(input=>{input.value="";input.disabled=false;});}
      pendingExactPick=null;
      handleSelection(m.id,"members");state("Created "+m.id+" · "+m.section+" from exact coordinates. Add supports and independent loads before solving.");
    }catch(e){state(e.message||String(e));}};
    host.append(note,box,form,add);
  }
  function buildAttachEditor(model,member){
    const host=q("attach-editor");
    if(!member){host.textContent="Select a host member. To start from scratch use New member.";return;}
    let owner;
    try{owner=attachmentHostOwner(model,member.id);}catch(e){host.textContent=e.message||String(e);return;}
    if(owner&&!owner.detached){
      const note=ui("p","Host is owned by linked array station "+owner.instanceId+". Detach this individual station explicitly before custom attachment. Its current geometry, loads and source identity are retained; later array rebuilds will not regenerate this station.");
      note.className="muted";
      const detach=ui("button","Detach this station for custom modelling");detach.type="button";
      detach.onclick=()=>{try{if(jsonEdited)throw Error("Apply or discard pending JSON edits first.");if(store.getModel()!==model)throw Error("Model changed; reselect the host.");store.detachArrayInstance(owner.instanceId);state("Station "+owner.instanceId+" detached. Choose the exact host and attach; Undo restores linked ownership.");}catch(e){state(e.message||String(e));}};
      host.replaceChildren(note,detach);return;
    }
    const note=ui("p","Host "+member.id+" · "+ATTACHMENT_BASIS+" Load flange eccentricity is separate and entered in the new member's load editor.");
    note.className="muted";
    const form=ui("div");form.className="wb-author-form wb-entity-fields";
    const where=inputField(form,"Attachment location",{options:[["station","Along host (from i)"],["i","Existing i joint"],["j","Existing j joint"]],value:"station"});
    const station=inputField(form,"Host station (mm)",{type:"number",value:pendingAttachPick?.memberId===member.id?pendingAttachPick.stationMm:""});
    const direction=inputField(form,"Stub direction (global)",{options:[["","Select direction"],["+Y","+Y · up"],["-Y","−Y · down"],["+X","+X"],["-X","−X"],["+Z","+Z"],["-Z","−Z"]],value:"+Y"});
    const length=inputField(form,"Stub length from analytical base (mm)",{type:"number"});
    const {section,names}=sectionInput(form,model,q("draw-section").value);
    const rotation=inputField(form,"Section rotation (°)",{type:"number",value:0});
    const basis=inputField(form,"Attachment basis",{options:[["","Select datum"],["centreline","Shared host centreline · ideal rigid node"]],value:"centreline"});
    const preview=ui("p");preview.className="wb-load-position";preview.setAttribute("aria-live","polite");
    const show=()=>{station.disabled=where.value!=="station";try{
      const pt=memberStation(member,where.value==="j"?"j":"i",where.value==="station"?finiteInput(station,"host station"):0);
      const dirs={"+X":[1,0,0],"-X":[-1,0,0],"+Y":[0,1,0],"-Y":[0,-1,0],"+Z":[0,0,1],"-Z":[0,0,-1]},d=dirs[direction.value];
      const h=finiteInput(length,"stub length");
      if(!d||h<=0)throw Error("Choose a positive length and direction.");
      const a=pt.xyz_m.map(v=>v*1000),b=a.map((v,i)=>v+d[i]*h),fmt=v=>v.map(x=>Number(x.toPrecision(9))).join(", ");
      preview.textContent="Host length "+Number(pt.length_mm.toPrecision(9))+" mm · base XYZ ("+fmt(a)+") · tip XYZ ("+fmt(b)+") mm.";
    }catch(e){preview.textContent=e.message||String(e);}};
    for(const input of [where,station,direction,length])input.addEventListener(input===where||input===direction?"change":"input",show);
    show();
    const create=ui("button","Attach member and edit loads");create.type="button";
    create.onclick=()=>{try{
      if(store.getModel()!==model)throw Error("Model changed; reselect the host.");
      if(!Array.from(section.options).some(o=>o.value&&o.value===section.value))throw Error("Select an exact existing section.");
      if(basis.value!=="centreline")throw Error("Choose explicit centreline attachment basis.");
      const result=attachMember(model,{hostId:member.id,location:where.value,stationMm:where.value==="station"?finiteInput(station,"host station"):0,
        heightMm:finiteInput(length,"stub length"),direction:direction.value,section:section.value,rotationDeg:finiteInput(rotation,"section rotation"),sections:getSections()});
      commitContext(result.model,"attach_member");
      handleSelection(result.memberId,"members");showHud("member-loads-box");
      state("Created "+result.memberId+" at "+result.jointPortId+". "+result.warnings.join(" "));
    }catch(e){state(e.message||String(e));}};
    host.replaceChildren(note,form,preview,create);
  }
  function renderProjectSettings(model){
    const host=q("project-settings"),fields=ui("div");fields.className="wb-entity-fields";
    const hint=ui("p","Project choices are explicit. Changing code does not replace saved material properties, connection resistance or other inputs. Review separately; applying changes invalidates results.");hint.className="muted";
    const US="AISC360_ASCE7_ACI318";
    const code=inputField(fields,"Design basis",{options:[["BS5950_BS8110_LEGACY","BS 5950 / BS 8110"],["EUROCODE_EN1993_EN1992","EN 1993 / EN 1992"],[US,"US code development: AISC 360-22 / ASCE 7-22 / ACI 318-19"]],value:model.code_basis});
    const oldGrades=[["S275","S275"],["S355","S355"]];
    const usGrades=["PROJECT_UNVERIFIED","ASTM A36","ASTM A992","ASTM A572 Gr.50","ASTM A500 Gr.C"].map(x=>[x,x]);
    const gradeOptions=basis=>[["","Select grade"],...(basis===US?usGrades:
      basis==="EUROCODE_EN1993_EN1992"?[["S235","S235"],...oldGrades]:oldGrades)];
    const grade=inputField(fields,"Steel grade",{options:gradeOptions(model.code_basis),value:model.grade});
    const usPanel=ui("div");usPanel.className="wb-entity-fields";
    const prevUS=model.design_opts?.us_code_basis??{};
    usPanel.append(ui("p","US code development only: 360-22 / 7-22 / 318-19 coordinated reference basis; current LRFD workbench. Confirm jurisdiction and combination source. Full ASCE and ACI and general AISC resistance beyond explicitly qualified scope is NOT_EVALUATED. Existing geometry is not automatically an ASTM/AISC product."));
    const boundMemberIds=new Set(["us_member_bindings","us_tension_bindings","us_g2_bindings","us_h_bindings"].flatMap(k=>Object.keys(model.design_opts?.[k]??{})));
    const sourceW=model.members.filter(m=>isAiscReference(m.section)||m.section.startsWith("SUP-US01 | ")).length;
    const declaredChecks=model.members.filter(m=>boundMemberIds.has(m.id)).length;
    usPanel.append(ui("p",`AISC model readiness: ${sourceW} / ${model.members.length} members use W reference geometry; ${declaredChecks} / ${model.members.length} have explicit member check records. Records require current source/grade, demand and applicable clause validation. UK geometry and elastic-only W references do not establish resistance; absent checks remain NOT_EVALUATED.`));
    const jurisdiction=inputField(usPanel,"US jurisdiction / project design basis",{value:prevUS.jurisdiction??""});
    const adoption=inputField(usPanel,"Declared adoption reference",{options:[["","Not declared — review only"],["PROJECT_SPECIFIED","Project-specific governing basis"],["IBC_2024_REFERENCE","2024 IBC reference editions (review)"],["OMAN_BUILDING_CODE_2025","2025 Oman Building Code — edition mismatch"]],value:prevUS.adoption_reference??""});
    const adoptionNote=ui("p","");adoptionNote.setAttribute("role","status");
    const renderAdoptionNote=()=>{adoptionNote.textContent=adoption.value==="OMAN_BUILDING_CODE_2025"?
      "EDITION_MISMATCH: 2025 Oman Building Code Ch. 35 references AISC 360-16 / ASCE 7-16 + Supplement 1 / ACI 318-19. The current US development profile is not that adopted basis. Elastic analysis with explicit loads remains available; US resistance is NOT_EVALUATED.":
      "Declared adoption is a reference, not project compliance. No jurisdiction is inferred.";
    };adoption.onchange=renderAdoptionNote;renderAdoptionNote();usPanel.append(adoptionNote);

    const comboReference=inputField(usPanel,"US load combination reference",{value:prevUS.combination_reference??""});
    const independentActions=inputField(usPanel,"Independent source action sets reference (optional; review only)",{value:prevUS.independent_action_sets_reference??""});
    usPanel.append(ui("p","Only for independent already-combined source ULS and service action sets. All cases must be covered by separate unity-factor groups; no inferred conversion or generated factors."));
    fields.append(usPanel);
    grade.dataset.wb="overlay-project-grade";
    const propertyDefs=[["elastic_modulus_mpa","Elastic modulus (MPa)"],["poisson_ratio","Poisson ratio"],["gravity_m_s2","Gravity (m/s²)"],["cantilever_deflection_ratio","Cantilever L / δ limit"],["portal_deflection_ratio","Portal L / δ limit"]];
    const properties=Object.fromEntries(propertyDefs.map(([key,label])=>[key,inputField(fields,label,{type:"number",value:model.analysis?.[key]??""})]));
    const elasticNote=ui("p","Material stiffness reference loading; existing values remain unchanged.");
    elasticNote.setAttribute("role","note");fields.append(elasticNote);
    const ESource=inputField(fields,"Elastic modulus project source / override reason",{value:""});
    const adoptE=ui("button","Use displayed elastic reference E");adoptE.type="button";adoptE.className="secondary";adoptE.disabled=true;fields.append(adoptE);
    let stiffnessRefs={},acceptedE=false;
    const refreshE=()=>{
      const r=stiffnessRefs[code.value],actual=Number(properties.elastic_modulus_mpa.value);
      adoptE.disabled=!r;
      elasticNote.textContent=r?"Actual E "+actual+" MPa · reference "+r.E_mpa+" MPa · "+(actual===r.E_mpa?"matches reference":"differs; verify retained or project-defined stiffness")+" · "+r.source+(acceptedE?" · explicitly selected, Apply project settings to commit":""):"Reference unavailable; retained existing E, no automatic substitution.";
    };
    adoptE.onclick=()=>{const r=stiffnessRefs[code.value];if(!r)return;properties.elastic_modulus_mpa.value=String(r.E_mpa);acceptedE=true;ESource.value="";refreshE();};
    properties.elastic_modulus_mpa.addEventListener("input",()=>{acceptedE=false;refreshE()});
    ESource.addEventListener("input",()=>{acceptedE=false;refreshE()});
    loadStiffnessReferences().then(r=>{stiffnessRefs=r;refreshE()}).catch(()=>refreshE());
    const weight=inputField(fields,"Include self-weight",{options:[["yes","Yes"],["no","No"]],value:model.metadata?.include_self_weight===false?"no":"yes"});
    const combinationMode=inputField(fields,"Load combination basis",{options:[["default","Existing generated policy"],["explicit","Explicit combination register"]],value:model.load_combinations?.ULS&&model.load_combinations?.SLS?"explicit":"default"});
    combinationMode.dataset.wb="combination-mode";
    const table=ui("table");table.className="wb-joint-geometry-grid";
    const header=table.createTHead().insertRow();for(const name of ["Group","Combination","Case","Factor","Remove"]){header.append(ui("th",name));}
    const body=table.createTBody();
    const caseOptions=mountLoadCaseSuggestions(fields,model,{includeZero:true});
    const addRow=(g="",c="",k="",f="")=>{
      const row=body.insertRow();
      const grp=inputField(row.insertCell(),"Group",{options:[["","Choose"],["ULS","ULS"],["SLS","SLS"]],value:g});grp.setAttribute("aria-label","Combination group");
      const combo=inputField(row.insertCell(),"Name",{value:c});combo.setAttribute("aria-label","Combination name");
      const lc=inputField(row.insertCell(),"Case",{value:k});lc.setAttribute("aria-label","Combination case");
      lc.setAttribute("list",caseOptions);
      const factor=inputField(row.insertCell(),"Factor",{type:"number",value:f});factor.setAttribute("aria-label","Combination factor");
      const button=ui("button","×");button.type="button";button.className="secondary";button.setAttribute("aria-label","Remove combination factor");button.onclick=()=>row.remove();row.insertCell().append(button);
    };
    for(const [g,entries] of Object.entries(model.load_combinations||{}))for(const [combo,factors] of Object.entries(entries))for(const [k,f] of Object.entries(factors))addRow(g,combo,k,f);
    let pendingEnvironmentalReviews=[],pendingGravityPair=null;
    const comboWrap=ui("div");comboWrap.append(ui("p","Enter one factor per case in each named combination. Both ULS and SLS are required in explicit mode."));
    const policyNote=ui("p","");policyNote.setAttribute("role","note");fields.append(policyNote);
    const gravityButton=ui("button","Stage reviewed D + L gravity pair");gravityButton.type="button";gravityButton.className="secondary";gravityButton.dataset.wb="gravity-pair-stage";
    const gravityStatus=ui("p","");gravityStatus.setAttribute("role","status");gravityStatus.dataset.wb="gravity-pair-status";
    gravityButton.onclick=()=>{try{
      if(store.getModel()!==model)throw Error("Model changed; reopen project settings.");
      const basis=GRAVITY_PAIR_BASIS[code.value];if(!basis)throw Error("Choose BS or Eurocode basis; US ASCE staging is separate.");
      const confirmed=window.confirm(basis.clause+". Confirm D = permanent and L = one leading imposed action; adverse gravity only. No wind/thermal/seismic/other effects or full code qualification. "+basis.source);
      if(!confirmed)return;
      const existingRows=Array.from(body.rows,row=>{const [g,cn,lc,f]=Array.from(row.querySelectorAll("select,input"));return {group:g.value,name:cn.value.trim(),caseName:lc.value.trim(),factor:f.value};});
      const plan=stageReviewedGravityPair({model,codeBasis:code.value,includeSteelWeight:weight.value==="yes",confirmed,existingRows});
      for(const row of plan.rows)addRow(row.group,row.name,row.caseName,row.factor);pendingGravityPair=plan.receipt;combinationMode.value="explicit";update();
      gravityStatus.replaceChildren(document.createTextNode("Staged adverse gravity pair only. Apply project settings after review. "+(plan.receipt.other_active_cases.length?"Other actual cases require explicit reviewed combinations: "+plan.receipt.other_active_cases.join(", ")+". ":"")));
      const link=ui("a",basis.source);link.href=basis.url;link.target="_blank";link.rel="noopener noreferrer";gravityStatus.append(link);
    }catch(e){gravityStatus.textContent=e.message||String(e);}};
    fields.append(gravityButton,gravityStatus);
    const staging=ui("details");staging.dataset.wb="combination-staging";staging.append(ui("summary","Stage separate checks from actual load cases"));
    const cases=actualActionCases(model), picks=[];
    staging.append(ui("p","Available cases have assigned loads or an explicit zero-load declaration. Each selected case gets its own combination. Enter the project factors and apply the settings."));
    const caseList=ui("div");
    for(const name of cases){const label=ui("label"),check=ui("input");check.type="checkbox";check.setAttribute("aria-label","Stage case "+name);label.append(check,document.createTextNode(" "+loadCaseName(model,name)));caseList.append(label);picks.push({name,check});}
    const pickAll=ui("button","Select all actual cases");pickAll.type="button";pickAll.className="secondary";pickAll.disabled=!cases.length;pickAll.onclick=()=>picks.forEach(p=>p.check.checked=true);
    const factorFields=ui("div");factorFields.className="wb-entity-fields";
    const u=inputField(factorFields,"Separate ULS factor",{type:"number",value:""}),v=inputField(factorFields,"Separate SLS factor",{type:"number",value:""});
    const stage=ui("button","Stage selected separate combinations");stage.type="button";stage.className="secondary";stage.disabled=!cases.length;
    const stageStatus=ui("p");stageStatus.setAttribute("role","status");
    stage.onclick=()=>{try{
      if(store.getModel()!==model)throw Error("Model changed; reopen project settings.");
      const existingRows=Array.from(body.rows,row=>{const [g,cn,lc,f]=Array.from(row.querySelectorAll("select,input"));return {group:g.value,name:cn.value.trim(),caseName:lc.value.trim(),factor:f.value};});
      const rows=stageSeparateCaseFactors({model,cases:picks.filter(p=>p.check.checked).map(p=>p.name),ulsFactor:u.value,slsFactor:v.value,existingRows});
      for(const row of rows)addRow(row.group,row.name,row.caseName,row.factor);
      stageStatus.textContent=rows.length+" separate combinations staged; review and Apply project settings. No model changes yet.";
    }catch(e){stageStatus.textContent=e.message||String(e);}};
    staging.append(caseList,pickAll,factorFields,stage,stageStatus);
    if(cases.some(c=>c.startsWith("PCD_"))){
      const pipeFields=ui("div");pipeFields.className="wb-entity-fields";
      staging.append(ui("p","Imported absolute cases: use the two explicit pipe ULS/SLS factors above, plus a separate D factor for each group if steel self-weight is ON. D must not include duplicate pipe dead actions. No code factors are assumed."),pipeFields);
      const du=inputField(pipeFields,"Steel D ULS factor",{type:"number",value:""}),ds=inputField(pipeFields,"Steel D SLS factor",{type:"number",value:""});
      const pipeStage=ui("button","Stage imported absolute cases separately");pipeStage.type="button";pipeStage.className="secondary";
      pipeStage.onclick=()=>{try{
        if(store.getModel()!==model)throw Error("Model changed; reopen project settings.");
        const existingRows=Array.from(body.rows,row=>{const [g,cn,lc,f]=Array.from(row.querySelectorAll("select,input"));return {group:g.value,name:cn.value.trim(),caseName:lc.value.trim(),factor:f.value};});
        const rows=stagePipeCaseFactors({model,ulsFactor:u.value,slsFactor:v.value,steelUlsFactor:du.value,steelSlsFactor:ds.value,includeSteelWeight:weight.value==="yes",existingRows});
        for(const row of rows)addRow(row.group,row.name,row.caseName,row.factor);
        stageStatus.textContent=rows.length+" explicit imported-case factor rows staged; review and Apply project settings. No model changes yet.";
      }catch(e){stageStatus.textContent=e.message||String(e);}};
      staging.append(pipeStage);
    }
    const envStaging=ui("details");envStaging.dataset.wb="environmental-factor-staging";envStaging.append(ui("summary","Stage reviewed wind / seismic concurrent combinations"));const envHost=ui("div");envStaging.append(envHost);
    renderEnvironmentalFactorStaging(envHost,{model,getSteelWeight:()=>weight.value==="yes",getExistingRows:()=>Array.from(body.rows,row=>{const [g,cn,lc,f]=Array.from(row.querySelectorAll("select,input"));return {group:g.value,name:cn.value.trim(),caseName:lc.value.trim(),factor:f.value};}),onStage:plan=>{if(store.getModel()!==model)throw Error("Stale project settings");for(const row of plan.rows)addRow(row.group,row.name,row.caseName,row.factor);pendingEnvironmentalReviews.push(plan.receipt);},onDiscard:()=>{pendingEnvironmentalReviews=[];}});
    comboWrap.append(staging,envStaging,table);
    const add=ui("button","Add combination factor");add.type="button";add.className="secondary";add.onclick=()=>addRow();comboWrap.append(add);
    const update=()=>{comboWrap.hidden=combinationMode.value!=="explicit";usPanel.hidden=code.value!==US;gravityButton.hidden=!GRAVITY_PAIR_BASIS[code.value];policyNote.textContent=combinationMode.value==="default"?"Legacy generated factors (D/T/W/H/E only): not code-specific. Live L and custom cases require explicit combinations; omitted actions remain unassessed.":"Explicit project factors: source and completeness must be reviewed for the selected code.";};
    combinationMode.onchange=update;
    code.onchange=()=>{acceptedE=false;refreshE();const g=grade.value;grade.replaceChildren(...gradeOptions(code.value).map(([v,l])=>new Option(l,v)));grade.value=g;if(code.value===US){combinationMode.value="explicit";}update();};
    update();
    const apply=ui("button","Apply project settings");apply.type="button";
    apply.onclick=()=>{try{
      if(store.getModel()!==model)throw Error("Model changed; reopen project settings.");
      const values=Object.fromEntries(propertyDefs.map(([key,label])=>[key,finiteInput(properties[key],label)]));
      if(values.elastic_modulus_mpa<=0||values.gravity_m_s2<=0||values.poisson_ratio<=-1||values.poisson_ratio>=.5||values.cantilever_deflection_ratio<=0||values.portal_deflection_ratio<=0)throw Error("E, gravity, and deflection ratios must be positive; −1 < ν < 0.5.");
      if(!code.value||!grade.value)throw Error("Select an explicit design basis and grade.");
      let combos=null;
      if(combinationMode.value==="explicit"){
        combos={ULS:Object.create(null),SLS:Object.create(null)};
        const allowed=knownLoadCaseIds(model);
        for(const row of body.rows){
          const [g,cn,lc,f]=Array.from(row.querySelectorAll("select,input"));
          const group=g.value,combo=cn.value.trim(),k=lc.value.trim();
          if(!Object.hasOwn(combos,group)||!combo||!allowed.has(k))throw Error("Select ULS or SLS, a combination name, and a declared case.");
          const entry=combos[group][combo]??=Object.create(null);if(Object.hasOwn(entry,k))throw Error("Duplicate case "+k+" in "+combo);
          entry[k]=finiteInput(f,"combination factor");
        }
        if(!Object.keys(combos.ULS).length||!Object.keys(combos.SLS).length)throw Error("Supply at least one ULS and one SLS combination.");
        if(Object.keys(combos.ULS).some(c=>Object.hasOwn(combos.SLS,c)))throw Error("ULS and SLS combination names must be distinct.");
      }
      let next=structuredClone(model);next.code_basis=code.value;next.grade=grade.value;next.analysis={...next.analysis,...values};
      next.metadata={...next.metadata,include_self_weight:weight.value==="yes"};next.load_combinations=combos;
      const eb=declaredStiffnessBasis({code:code.value,E:values.elastic_modulus_mpa,previousCode:model.code_basis,previousE:model.analysis.elastic_modulus_mpa,old:model.metadata?.elastic_modulus_basis,reference:stiffnessRefs[code.value],accepted:acceptedE,reason:ESource.value});
      if(eb)next.metadata.elastic_modulus_basis=eb;
      const gravityReceipt=pendingGravityPair??model.metadata?.reviewed_gravity_pair;
      if(gravityReceipt&&gravityPairMatches(gravityReceipt,code.value,combos))next.metadata.reviewed_gravity_pair=gravityReceipt;
      else {delete next.metadata.reviewed_gravity_pair;if(pendingGravityPair)throw Error("Staged gravity source factors were edited or code changed. Restage the reviewed pair or reopen settings to use independent project factors.");}
      if(code.value===US){
        if(!combos||!jurisdiction.value.trim()||!comboReference.value.trim())throw Error("US development requires explicit project load combinations, jurisdiction and combination reference.");
        next.design_opts={...next.design_opts,us_code_basis:{aisc:"360-22",asce:"7-22",aci:"318-19",method:"LRFD",jurisdiction:jurisdiction.value.trim(),combination_reference:comboReference.value.trim(),...(adoption.value?{adoption_reference:adoption.value}:{}),...(independentActions.value.trim()?{independent_action_sets_reference:independentActions.value.trim()}:{})}};
        if(next.analysis.combinations_json?.trim())throw Error("Review and clear legacy analysis.combinations_json in the explicit model before selecting US code.");
      }
      for(const receipt of pendingEnvironmentalReviews)next=appendCombinationReview(next,receipt,{confirmed:true});
      commitContext(next,"project_settings");state("Project settings applied; re-solve and review connection/capacity basis.");
    }catch(e){state(e.message||String(e));}};
    host.replaceChildren();
    renderLoadCaseRegister(host,{model,getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state});
    host.append(hint,fields,comboWrap,apply);
    const benchmarkNav=ui("div");benchmarkNav.className="wb-tools wb-benchmark-nav";benchmarkNav.dataset.benchmarkNav="true";benchmarkNav.setAttribute("aria-label","Benchmark shortcuts");
    for(const [label,selector] of [["Bentley references","[data-bentley-register]"],["Industrial references","[data-industrial-register]"],["Independent industrial qualification","[data-industrial-qualification]"]]){
      const b=ui("button",label);b.type="button";b.onclick=()=>{const target=host.querySelector(selector);target?.openBenchmark();target?.querySelector("summary")?.scrollIntoView({block:"start",inline:"nearest"});};benchmarkNav.append(b);
    }
    const coupledBenchmark=ui("button","Coupled sleeper FEA reference");coupledBenchmark.type="button";coupledBenchmark.title="Load synthetic two-seat portal; no project approval";
    coupledBenchmark.onclick=async()=>{if(!window.confirm("Load synthetic coupled portal benchmark as current draft? Save your model first. No analysis is run."))return;try{const token=replacement.begin();const res=await fetch(new URL("../data/examples/R15D_coupled_portal.json",import.meta.url));if(!res.ok)throw Error("Benchmark file unavailable");const raw=await res.json();if(replacement.current(token))load(raw,"Draft model loaded; R15D synthetic coupled portal, solve separately.");}catch(err){state(err.message);}};
    benchmarkNav.append(coupledBenchmark);
    const spatialCoupled=ui("button","Coupled spatial rack reference");spatialCoupled.type="button";spatialCoupled.title="Load synthetic four-seat rack with two coupled sleepers";
    spatialCoupled.onclick=async()=>{if(!window.confirm("Load synthetic simultaneous two-sleeper rack as current draft? Save your model first. No analysis is run."))return;try{const token=replacement.begin();const res=await fetch(new URL("../data/examples/R15D_coupled_spatial_rack.json",import.meta.url));if(!res.ok)throw Error("Benchmark file unavailable");const raw=await res.json();if(replacement.current(token))load(raw,"Draft model loaded; R15D synthetic coupled spatial rack, solve separately.");}catch(err){state(err.message);}};
    benchmarkNav.append(spatialCoupled);
    const foundationResistance=ui("button","Foundation resistance reference");foundationResistance.type="button";foundationResistance.title="Load synthetic bearing, sliding and seat-tension falsifiers";
    foundationResistance.onclick=async()=>{if(!window.confirm("Load synthetic foundation resistance benchmark as current draft? Save your model first. No analysis is run."))return;try{const token=replacement.begin();const res=await fetch(new URL("../data/examples/R16_coupled_resistance.json",import.meta.url));if(!res.ok)throw Error("Benchmark file unavailable");const raw=await res.json();if(replacement.current(token))load(raw,"Draft model loaded; R16 synthetic resistance control, solve separately.");}catch(err){state(err.message);}};
    benchmarkNav.append(foundationResistance);
    const foundationStability=ui("button","Foundation stability reference");foundationStability.type="button";foundationStability.title="Load synthetic same-case contact and local friction-wrench falsifiers";
    foundationStability.onclick=async()=>{if(!window.confirm("Load synthetic stability benchmark as current draft? Save your model first. No analysis is run."))return;try{const token=replacement.begin();const res=await fetch(new URL("../data/examples/R19_coupled_stability.json",import.meta.url));if(!res.ok)throw Error("Benchmark unavailable");const raw=await res.json();if(replacement.current(token))load(raw,"Draft model loaded; R19 synthetic contact stability, solve separately.");}catch(err){state(err.message);}};
    benchmarkNav.append(foundationStability);
    const aciSeat=ui("button","ACI coupled anchor reference");aciSeat.type="button";aciSeat.title="Load actual uplift portal and source-specific ESR2691 diagnostic";
    aciSeat.onclick=async()=>{if(!window.confirm("Load synthetic ACI coupled anchor reference as current draft? Save your model first. No analysis is run."))return;try{const token=replacement.begin();const res=await fetch(new URL("../data/examples/R16_aci_coupled_anchor.json",import.meta.url));if(!res.ok)throw Error("Benchmark file unavailable");const raw=await res.json();if(replacement.current(token))load(raw,"Draft model loaded; R16 synthetic ACI anchor control, solve separately.");}catch(err){state(err.message);}};
    benchmarkNav.append(aciSeat);
    const esrGroup=ui("button","ACI combined anchor group reference");esrGroup.type="button";esrGroup.title="Load actual concurrent uplift and edge shear, source-derived group limits";
    esrGroup.onclick=async()=>{if(!window.confirm("Load synthetic ESR2691 combined anchor reference as current draft? No analysis is run."))return;try{const token=replacement.begin();const res=await fetch(new URL("../data/examples/R18_ACI_combined_anchor.json",import.meta.url));if(!res.ok)throw Error("Benchmark file unavailable");const raw=await res.json();if(replacement.current(token))load(raw,"Draft model loaded; R18 synthetic combined anchor control, solve separately.");}catch(err){state(err.message);}};
    benchmarkNav.append(esrGroup);
    for(const [label,file] of [["R21 channel shear reference","R21_channel_shear.json"],["R21 round HSS shear reference","R21_round_hss_shear.json"]]){
      const btn=ui("button",label);btn.type="button";btn.onclick=async()=>{if(!window.confirm("Load current R21 scoped source reference model? Save the current draft first. No analysis is run."))return;try{const token=replacement.begin();const r=await fetch(new URL("../data/examples/"+file,import.meta.url));if(!r.ok)throw Error("Benchmark unavailable");const raw=await r.json();if(replacement.current(token))load(raw,"Draft model loaded; R21 source-scope shear control, solve separately.");}catch(err){state(err.message);}};benchmarkNav.append(btn);
    }
    const r23Reference=ui("button","ASCE directional rack reference");r23Reference.type="button";r23Reference.title="Load synthetic actual signed X/Z, separate accidental torque and explicit service register";
    r23Reference.onclick=async()=>{if(!window.confirm("Load synthetic R23 directional reference as current draft? Preview/apply exact factors separately. No analysis is run."))return;try{const token=replacement.begin();const res=await fetch(new URL("../data/examples/R23_ASCE_orthogonal_rack.json",import.meta.url));if(!res.ok)throw Error("Benchmark unavailable");const raw=await res.json();if(replacement.current(token))load(raw,"Draft model loaded; R23 synthetic directional rack. Preview/apply separately before solve.");}catch(err){state(err.message);}};
    benchmarkNav.append(r23Reference);
    for(const [label,file] of [["R22 eccentric bolt reference","R22_eccentric_bolt.json"],["R22 eccentric weld reference","R22_eccentric_weld.json"]]){
      const btn=ui("button",label);btn.type="button";btn.onclick=async()=>{if(!window.confirm("Load independent synthetic planar connection reference? No analysis is run."))return;try{const token=replacement.begin();const r=await fetch(new URL("../data/examples/"+file,import.meta.url));if(!r.ok)throw Error("Benchmark unavailable");const raw=await r.json();if(replacement.current(token))load(raw,"Draft model loaded; R22 planar connection reference, solve separately.");}catch(err){state(err.message);}};benchmarkNav.append(btn);
    }
    host.append(benchmarkNav);
    const captureProject=()=>[store.getModel(),jsonEdited?q("json").value:null];
    const projectUnchanged=stamp=>{const now=captureProject();return now[0]===stamp[0]&&now[1]===stamp[1];};
    mountBentleyBenchmarkPanel(host,{call,captureProject,projectUnchanged,onLoad:(raw,c)=>{
      if(!window.confirm("Load "+c.id+" public benchmark as the current draft? Save your current model first if needed. No analysis is run."))return false;
      load(raw.model??raw,"Draft model loaded; "+c.id+" public benchmark, solve separately.");
      return true;
    }});
    mountIndustrialBenchmarkPanel(host,{call,captureProject,projectUnchanged,canRun:()=>!workbenchSolving&&!shearBusy&&!staadBusy&&!studyPanel?.isRunning(),runReference:async payload=>{
      if(workbenchSolving||shearBusy||staadBusy||studyPanel?.isRunning())throw Error("Finish the other analysis/export first.");
      shearBusy=true;
      try{await start();return await call("design",{payload});}finally{shearBusy=false;}
    },onLoad:(raw,c)=>{
      if(!window.confirm("Load "+c.id+" frame-only review fixture as the current draft? Save your current model first if needed. No analysis is run."))return false;
      load(raw,"Draft model loaded; "+c.id+" review fixture, select analysis separately.");return true;
    }});
    mountIndustrialQualificationPanel(host,{call,captureProject,projectUnchanged,canRun:()=>!workbenchSolving&&!shearBusy&&!staadBusy&&!studyPanel?.isRunning(),runReference:async payload=>{
      if(workbenchSolving||shearBusy||staadBusy||studyPanel?.isRunning())throw Error("Finish the other analysis/export first.");
      shearBusy=true;try{await start();return await call("design",{payload});}finally{shearBusy=false;}
    },onLoad:(raw,c)=>{if(!window.confirm("Load "+c.title+" source-frame review fixture as current draft? Civil/soil excluded. Save model first. No analysis is run."))return false;load(raw,"Draft model loaded; independent source-frame review fixture, solve separately.");return true;}});
    if(model.code_basis===US){const ben=ui("div");host.append(ben);mountUSTensionPanel(ben,call);mountUSFlexurePanel(ben,call);mountUSEGPanel(ben,call);mountR21ShearPanel(ben,call);mountUSACIBreakoutPanel(ben,call);mountUSACIProductPanel(ben,call);mountUSASCEWindPanel(ben,call);mountUSASCEBasicPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state});mountUSASCESeismicPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state});mountUSASCEDirectionalPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state});mountUSHPanel(ben,call);mountUSJointLimitPanel(ben,call);mountUSExtraMemberPanel(ben,call);mountUSHBindingPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state,selectedId});mountUSG2BindingPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state,selectedId});mountUSMemberBindingPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state,selectedId});mountUSACIGroupBindingPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state,selectedId});mountUSACIBasePanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state,selectedId});mountUSACIPadPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state,selectedId});mountUSACISleeperPanel(ben,{model,call,getModel:()=>store.getModel(),commit:commitContext,state,selectedId});}
  }
  function refreshResultExplorer(){
    const current=currentResultModel&&!jsonEdited&&lastSolvedRevision===rev?currentResult:null;
    const result=workbenchResultBody(current),qhead=q("result-headline");
    const revisionLabel=result?"Current result · model revision "+rev:
      lastSolvedRevision!==null?"STALE — previous solved revision "+lastSolvedRevision+"; current model revision "+rev+". Previous calculations removed from this review; re-solve.":"No current analysis; solve this model.";
    qhead.textContent=result?"Overall screening: "+(result.analysis_status||"NOT_REPORTED")+" · frame "+(result.frame_analysis_status||"NOT_REPORTED")+" · component "+(result.component_design?.status||"NOT_EVALUATED")+" — not design qualification."+(result.environmental_assessment?" · Project-input environmental screening; no code qualification.":"")+(loadCoverageNotice(result.load_case_coverage)?" · "+loadCoverageNotice(result.load_case_coverage):""):revisionLabel;
    const envDetails=q("environmental-result-details"),envReview=q("environmental-result-review");
    const showReview=()=>renderEnvironmentalResultReview(envReview,{model:store.getModel(),result:current,selectedId,selectedKind,onConnection:(id,end,combo)=>{q("joint-member").value=id;q("joint-end").value=end;jointDemandCase=combo;loadJointSelection();showHud("joint-box");}});
    envDetails.ontoggle=()=>{if(envDetails.open)showReview();};if(envDetails.open)showReview();else envReview.replaceChildren();
    renderResultsExplorer(q("results-explorer"),{
      model:store.getModel(),result:current,selectedId,selectedKind,revisionLabel,clauseFocus,
      onClauseSelection:(refs,identity)=>{clauseInputSelection=identity===current?.input_sha256?refs:[];syncInspectorClauseHighlights();},
      onClauseBenchmark:group=>{
        if(/^bentley-b5-0[2-5]$/.test(group)&&store.getModel().code_basis==="AISC360_ASCE7_ACI318"){
          showHud("settings-box");const panel=q("project-settings").querySelector("[data-bentley-register]");
          if(!panel){state("Bentley public reference workspace unavailable.");return;}
          panel.openBenchmark(group.slice("bentley-".length).toUpperCase());panel.querySelector("summary")?.scrollIntoView({block:"start",inline:"nearest"});return;
        }
        // Existing isolated diagnostic panels own the actual source inputs and
        // calculations. No benchmark overwrites the project or applies settings.
        if(store.getModel().code_basis!=="AISC360_ASCE7_ACI318"||!["tension","flexure","eg","h","f3-f6-e4","aci-breakout","aci-product","asce-wind","joint-limits"].includes(group)){state("No registered benchmark workspace for this profile.");return;}
        showHud("settings-box");
        const panel=q("project-settings").querySelector('[data-us-benchmark="'+group+'"]');
        if(!panel){state("Benchmark workspace unavailable.");return;}
        panel.open=true;panel.scrollIntoView({block:"nearest"});
      },
      canvasControls:{mode:q("canvas-result-overlay"),labels:q("canvas-ur-labels"),legend:q("heat-legend"),svg:q("heat-svg"),png:q("heat-png")},
      onSelect:(id,kind)=>handleSelection(id,kind),onStatus:state,
      onSelectJoint:(id,end)=>{
        const m=store.getModel().members.find(v=>v.id===id);
        if(!m||!["i","j"].includes(end))return;
        handleSelection(id,"members");
        jointContextSelection={memberId:id,end,portId:end==="i"?m.ni_port:m.nj_port};
        showHud("joint-context-box");
      },
      onOverlay:applyOverlayLayer
    });
    clauseFocus=null;
  }
  function renderHealthCurrent(announce=false){
    return renderWorkbenchHealth(q("health-register"),{model:store.getModel(),result:currentResultModel&&!jsonEdited&&lastSolvedRevision===rev?currentResult:null,
      draftPending:jsonEdited,onSelect:(id,kind)=>handleSelection(id,kind),onResults:()=>showHud("results-box"),onStatus:announce?state:()=>{}});
  }
  function renderAssemblyCurrent(){
    renderAssemblyLibrary(q("assembly-library"),{model:store.getModel(),selectedId:selectedKind==="members"?selectedId:null,getSelectedId:()=>selectedKind==="members"?selectedId:null,getModel:()=>{
      if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");return store.getModel();
    },onCommit:commitContext,onSelect:(id,kind)=>handleSelection(id,kind),onStatus:state,sections:getSections(),onPreview:spec=>setGeometryGhost("assembly-library-box",spec)});
  }
  function renderReportCurrent(){
    renderScheduleReport(q("schedule-report"),{
      model:store.getModel(),result:()=>currentResult&&currentResultModel?{payload:currentResult,model:currentResultModel}:null,
      sections:getReportSections,getModel:()=>{if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits before reporting.");return canonicalSnapshot();},
      onStatus:state,getSvg:()=>q("canvas").querySelector("svg")
    });
  }
  function renderPhysicalStubCurrent(){
    const model=store.getModel(),host=q("physical-stub-editor"),member=selectedKind==="members"?model.members.find(m=>m.id===selectedId):null;
    host.replaceChildren();
    const warning=ui("p",PHYSICAL_STUB_BASIS);warning.className="wb-health-warning wb-health-issue";host.append(warning);
    // Stored geometry is shown as declared, not as a solved local result.
    // Only independently recomputed current worker receipts are displayed.
    const records=model.metadata?.physical_stubs??{},result=workbenchResultBody(currentResult)?.physical_stubs??{};
    const fmt=a=>Array.isArray(a)?a.map(x=>Number.isFinite(x)?Number(x.toPrecision(7)):"—").join(", "):"—";
    for(const [id,r] of Object.entries(records)){
      const card=ui("section");card.className="wb-health-issue";card.append(ui("strong",id+" · "+r.stub_section),ui("p","Host "+r.host_id+" · station "+r.host_station_mm+" mm · H "+r.height_mm+" mm"),ui("p","Declared base / tip XYZ (m): "+fmt(r.base_xyz_m)+" / "+fmt(r.tip_xyz_m)));
      const solved=result[id];
      if(solved?.status==="REVIEW")for(const [name,d] of Object.entries(solved.by_case||{}))card.append(ui("p",name+" · transmitted host Mxyz = "+fmt(d.host_moment_global_knm)+" kN·m · local relative tip δxyz = "+fmt(d.relative_tip_axial_bending_mm)+" mm · nominal elastic stress components = "+fmt(d.nominal_stress_components_mpa)+" MPa."));
      else card.append(ui("p","Local current result NOT_EVALUATED; solve linear model or review stale receipt."));
      const remove=ui("button","Remove physical stub and equivalent load "+id);remove.type="button";remove.className="secondary";
      remove.onclick=()=>{try{commitContext(removePhysicalStub(store.getModel(),id),"remove_physical_stub");state("Removed "+id+" and its equivalent load.");}catch(e){state(e.message||String(e));}};
      card.append(remove);host.append(card);
    }
    if(!member){host.append(ui("p","Select the analytical host member to create a physical-offset stub."));return;}
    const form=ui("div");form.className="wb-entity-fields";
    host.append(ui("h4","Host "+member.id+" · physical datum"),form);
    const station=inputField(form,"Physical stub station from host i (mm)",{type:"number",value:pendingStubPick?.memberId===member.id?pendingStubPick.stationMm:""});
    const faceMode=inputField(form,"Base face datum",{options:[["top_flange_center","Verified horizontal UB/UC top flange"],["explicit","Measured global XYZ"]],value:"top_flange_center"});
    const face=["X","Y","Z"].map(a=>inputField(form,"Measured base "+a+" (mm)",{type:"number"}));
    const dirs=["+X","-X","+Y","-Y","+Z","-Z"].map(x=>[x,x]);
    const axis=inputField(form,"Physical stub axis",{options:dirs,value:"+Y"});
    const majorAxis=inputField(form,"Signed major bending axis",{options:dirs,value:"+X"});
    const height=inputField(form,"Physical base-to-tip height (mm)",{type:"number"});
    const {section}=sectionInput(form,model);
    const forceMode=inputField(form,"Actual force point",{options:[["tip","Physical stub tip centre"],["measured","Measured tip-face XYZ"]],value:"tip"});
    const point=["X","Y","Z"].map(a=>inputField(form,"Measured force "+a+" (mm)",{type:"number"}));
    const available=new Set((model.interface_loads||[]).map(l=>l.id));let seq=1;while(available.has("PH-STUB-"+seq)||Object.hasOwn(records,"PH-STUB-"+seq))seq++;
    const id=inputField(form,"Equivalent load ID",{value:"PH-STUB-"+seq});
    const ownLabel=ui("label","Explicitly exclude stub self-weight (enter separate actions if required)"),own=ui("input");own.type="checkbox";ownLabel.prepend(own);host.append(ownLabel);
    const cases=ui("div");cases.className="wb-physical-cases";host.append(cases);
    let rawCaseIndex=0;
    const addCase=(key="")=>{
      const fs=ui("fieldset");fs.rawCaseIndex=++rawCaseIndex;fs.append(ui("legend","Raw signed global actions"));
      const row=ui("div");row.className="wb-entity-fields";const name=inputField(row,"Physical stub case",{value:key});
      const action=Object.fromEntries(["FX","FY","FZ","MX","MY","MZ"].map(k=>[k,inputField(row,k+" ("+(k[0]==="F"?"kN":"kN·m")+")",{type:"number"})]));
      fs.append(row);const rm=ui("button","Remove raw case");rm.type="button";rm.className="secondary";rm.onclick=()=>fs.remove();fs.append(rm);
      fs.readCase=()=>{const key=name.value.trim();if(!key)throw Error("Enter a named raw case.");const data={};for(const [k,c] of Object.entries(action))if(c.value.trim()!=="")data[k]=finiteInput(c,k);if(!Object.keys(data).length)throw Error("Enter at least one explicit signed action in "+key+".");return [key,data];};fs.sourceFields={case:name,...action};cases.append(fs);return fs.sourceFields;
    };
    addCase("D");const another=ui("button","Add raw case");another.type="button";another.className="secondary";another.onclick=()=>addCase();host.append(another);
    const update=()=>{for(const p of face)p.closest("label").hidden=faceMode.value!=="explicit";for(const p of point)p.closest("label").hidden=forceMode.value!=="measured";};
    faceMode.onchange=update;forceMode.onchange=update;update();
    mountStubSource(host,{model,target:member.id,current:()=>store.getModel()===model&&!jsonEdited&&selectedKind==="members"&&selectedId===member.id,
      controls:{station_mm:station,face_mode:faceMode,base_x_mm:face[0],base_y_mm:face[1],base_z_mm:face[2],axis,major_axis:majorAxis,
        height_mm:height,section,force_mode:forceMode,force_x_mm:point[0],force_y_mm:point[1],force_z_mm:point[2],load_id:id,exclude_self_weight:own},
      caseControls:()=>Object.fromEntries([...cases.children].flatMap(fs=>Object.entries(fs.sourceFields).map(([k,v])=>[fs.rawCaseIndex===1?k:"case_"+fs.rawCaseIndex+"_"+k,v]))),update:()=>{update();preview.replaceChildren();},before:form});
    const preview=ui("div");preview.className="wb-health-issue";host.append(preview);
    for(const el of [form,cases,own]){el.addEventListener("input",()=>preview.replaceChildren());el.addEventListener("change",()=>preview.replaceChildren());}
    const opts=()=>{if(store.getModel()!==model)throw Error("Model changed; reselect the host before applying.");
      const actionsByCase=Object.create(null);for(const fs of cases.children){const [name,terms]=fs.readCase();if(Object.hasOwn(actionsByCase,name))throw Error("Duplicate raw case "+name+".");actionsByCase[name]=terms;}
      return {hostId:member.id,stationMm:finiteInput(station,"host station"),faceMode:faceMode.value,facePointMm:faceMode.value==="explicit"?face.map((x,i)=>finiteInput(x,"base "+"XYZ"[i])):undefined,
        axis:axis.value,majorAxis:majorAxis.value,heightMm:finiteInput(height,"physical height"),section:section.value,sections:getReportSections(),loadId:id.value.trim(),actionsByCase,
        tipPointMm:forceMode.value==="measured"?point.map((x,i)=>finiteInput(x,"force "+"XYZ"[i])):undefined,selfWeightMode:own.checked?"excluded":""};
    };
    const show=ui("button","Preview physical stub");show.type="button";show.className="secondary";show.onclick=()=>{try{
      const {receipt:r}=previewPhysicalStub(model,opts());preview.replaceChildren(ui("p","Analytical host / physical base / tip / force point XYZ (m): "+fmt(r.host_xyz_m)+" / "+fmt(r.base_xyz_m)+" / "+fmt(r.tip_xyz_m)+" / "+fmt(r.force_xyz_m)));
      for(const [name,v] of Object.entries(r.by_case))preview.append(ui("p",name+" · host Mxyz = "+fmt(v.host_moment_global_knm)+" kN·m · relative tip δxyz = "+fmt(v.relative_tip_axial_bending_mm)+" mm. Preview only."));
    }catch(e){preview.textContent=e.message||String(e);state(preview.textContent);}};
    const apply=ui("button","Apply physical stub equivalent load");apply.type="button";apply.onclick=()=>{try{const r=applyPhysicalStub(model,opts());commitContext(r.model,"physical_stub_equivalent");state("Applied "+r.load.id+" equivalent force and moment; no FE stub stiffness added. Re-run linear analysis.");}catch(e){state(e.message||String(e));}};
    host.append(show,apply);
  }
  let loadEditorBinding=null, attachEditorBinding=null, projectSettingsModel=null, lockedLoadMember=null;
  const loadBindingRow=ui("div");loadBindingRow.className="wb-load-binding";
  const loadBindingLabel=ui("span","Follow canvas selection"),loadBindingButton=ui("button","Lock load target");loadBindingButton.type="button";loadBindingButton.className="secondary";
  loadBindingRow.append(loadBindingLabel,loadBindingButton);q("member-loads").before(loadBindingRow);
  loadBindingButton.onclick=()=>{lockedLoadMember=lockedLoadMember?null:loadEditorBinding?.id||null;refreshContextEditors();};
  const siteBindings=new Map();
  function refreshMemberLoadContext(model){
    const member=selectedKind==="members"?model.members.find(m=>m.id===selectedId):null;
    // Members own named station loads; for a selected load its existing
    // inspector still shows the record, and the member load list is accessible.
    const loaded=selectedKind==="interface_loads"?model.interface_loads.find(l=>l.id===selectedId):null;
    if(lockedLoadMember&&!model.members.some(m=>m.id===lockedLoadMember))lockedLoadMember=null;
    const loadMember=lockedLoadMember?model.members.find(m=>m.id===lockedLoadMember):member||model.members.find(m=>loaded?.target_type==="member"&&m.id===loaded.target_id);
    const portId=selectedKind==="joint_ports"?selectedId:loaded?.target_type==="port"?loaded.target_id:null;
    const loadPort=lockedLoadMember?null:model.joint_ports.find(p=>p.id===portId);
    const memberIds=lockedLoadMember?[lockedLoadMember]:selectedKind==="members"&&selectedIds.length?selectedIds.slice():loadMember?[loadMember.id]:[];
    const loadScope=JSON.stringify(memberIds);
    loadBindingLabel.textContent=lockedLoadMember?"Locked load target: "+lockedLoadMember:"Follow canvas selection";
    loadBindingButton.textContent=lockedLoadMember?"Follow selection":"Lock load target";
    loadBindingButton.disabled=!loadMember&&!lockedLoadMember;
    const catalogue=getSections();
    const sameLoad=loadEditorBinding?.model===model&&loadEditorBinding?.catalogue===catalogue&&loadEditorBinding?.id===loadMember?.id&&loadEditorBinding?.portId===loadPort?.id&&loadEditorBinding?.scope===loadScope&&!pendingLoadPick;
    if(!sameLoad){
    loadEditorBinding={model,catalogue,id:loadMember?.id,portId:loadPort?.id,scope:loadScope};
    if(loadPort){
      memberLoadPreviewSpec=null;view.setGhostLoad(null);if(secondaryEnabled)view2.setGhostLoad(null);
      renderNodalLoadEditor(q("member-loads"),{model,port:loadPort,getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state});
    }else if(!loadMember||!renderMemberLoadEditor(q("member-loads"),{
      model,member:loadMember,initialStationMm:pendingLoadPick?.memberId===loadMember?.id?pendingLoadPick.stationMm:undefined,getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state,
      onSelect:id=>handleSelection(id,"interface_loads"),
      sectionDims:sectionDimsFor(loadMember?.section),
      onWiden:()=>{if(!hudWide)q("hud-wide").click();},
      initialFilterCase:loadFilterByMember.get(loadMember?.id)||"",
      onFilterCase:caseId=>{if(loadMember?.id)loadFilterByMember.set(loadMember.id,caseId);const select=q("load-case");if(caseId&&Array.from(select.options).some(o=>o.value===caseId)){select.value=caseId;select.dispatchEvent(new Event("change"));}},
      onPreview:spec=>{memberLoadPreviewSpec=spec;const visible=activeHudKey==="member-loads-box"?spec:null;view.setGhostLoad(visible);if(secondaryEnabled)view2.setGhostLoad(visible);}
    })){memberLoadPreviewSpec=null;view.setGhostLoad(null);if(secondaryEnabled)view2.setGhostLoad(null);q("member-loads").textContent="Select a steel member or a joint port to edit its loads.";}
    if(loadMember){
      const host=q("member-loads"),shared={model,memberIds,getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state};
      renderLineLoadEditor(host,{...shared,member:loadMember});
      renderTributaryAreaLoads(host,shared);
      renderOneWayFloorLoads(host,{...shared,onPreview:async (workbench,floor)=>{
        await start();return call("design",{payload:{command:"workbench_oneway_floor_preview",workbench,floor}});
      }});
    }
    }
    pendingLoadPick=null;
  }
  function refreshAttachContext(model){
    const member=selectedKind==="members"?model.members.find(m=>m.id===selectedId):null;
    const catalogue=getSections();
    if(attachEditorBinding?.model!==model||attachEditorBinding?.id!==member?.id||attachEditorBinding?.catalogue!==catalogue||pendingAttachPick){
      buildAttachEditor(model,member);
      attachEditorBinding={model,id:member?.id,catalogue};
    }
    pendingAttachPick=null;
  }
  function refreshContextEditors(){
    const model=store.getModel(),basis=codeBasisDisplay(model.code_basis)+" · "+(model.grade||"Grade unspecified");
    const basisTitle=basis+" · Project "+(model.project_id&&model.project_id!=="null"?model.project_id:"Workbench"),contextTitle=basis+" · "+projectStatus.textContent;
    // A selection must not replace the identical live project-basis text node
    // or rewrite unchanged tooltip attributes; model/status changes still refresh.
    if(projectBasisNode.textContent!==basis)projectBasisNode.textContent=basis;
    if(projectBasisNode.title!==basisTitle)projectBasisNode.title=basisTitle;
    if(projectContext.title!==contextTitle)projectContext.title=contextTitle;
    if(activeHudKey==="member-loads-box"||popups.has("member-loads-box"))refreshMemberLoadContext(model);
    if(activeHudKey==="attach-box"||popups.has("attach-box"))refreshAttachContext(model);
    buildExactMemberEditor(model);
    if(projectSettingsModel!==model){renderProjectSettings(model);projectSettingsModel=model;}
    if(activeHudKey==="health-box")renderHealthCurrent();
    if(activeHudKey==="results-box")refreshResultExplorer();
    if(activeHudKey==="physical-stub-box")renderPhysicalStubCurrent();
    if(activeHudKey==="schedule-report-box")renderReportCurrent();
    if(activeHudKey==="foundation-rebar-box")renderSiteContext("foundation");
    if(activeHudKey==="sleeper-box")renderSiteContext("sleeper");
    if(activeHudKey==="joint-context-box"||popups.has("joint-context-box"))renderJointCurrent();
  }
  function renderJointCurrent(){
    const model=store.getModel();
    const member=selectedKind==="members"?model.members.find(m=>m.id===selectedId):null;
    let port=selectedKind==="joint_ports"?selectedId:selectedKind==="supports"?model.supports.find(s=>s.id===selectedId)?.port_id:member?.ni_port;
    let jsel=jointContextSelection;
    if(jsel&&model.joint_ports.some(p=>p.id===jsel.portId))port=jsel.portId;
    if(!port||!renderJointContext(q("joint-context"),{
      model,port,memberId:jsel?.memberId??member?.id,end:jsel?.end??"i",getModel:()=>store.getModel(),
      result:currentResultModel&&!jsonEdited?workbenchResultBody(currentResult):null,
      onReviewOwnership:()=>showHud("arrays-box"),
      onBaseplate:()=>q("baseplate-detail").scrollIntoView({block:"start"}),
      onCommit:commitContext,onStatus:state,
      onSelect:(memberId,end,portId)=>{
        // Keep the chosen shared port AND selected member/end in context;
        // highlight the same exact member on the live structural canvas.
        jointContextSelection={memberId,end,portId};
        selectedId=memberId;selectedKind="members";selectedIds=[memberId];
        q("entity-id").value=memberId;q("entity-kind").value="members";
        view.selectId(memberId,"members");if(secondaryEnabled)view2.selectId(memberId,"members");
        updateSelectionText();renderInspector();
        if(activeHudKey==="member-loads-box"||popups.has("member-loads-box"))refreshMemberLoadContext(store.getModel());
        if(activeHudKey==="attach-box"||popups.has("attach-box"))refreshAttachContext(store.getModel());
        if(portId!==port)renderJointCurrent();
      },
      onFurtherAssessment:(memberId,end)=>{
        q("joint-member").value=memberId;q("joint-end").value=end;loadJointSelection();showHud("joint-box");
      },
      onCopyToSimilar:(sourceMemberId,sourceEnd)=>{
        try{
          if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
          const curModel=store.getModel(), srcM=curModel.members.find(m=>m.id===sourceMemberId);
          if(!srcM)throw Error("Source member not found.");
          const box=q("joint-context");
          box.querySelector("[data-copy-targets]")?.remove();
          const chooser=ui("fieldset");chooser.dataset.copyTargets="true";
          chooser.append(ui("legend", "Select specific comparable ends"));
          chooser.append(ui("p", "Copy rotational releases only. Welds, bolts and resistance remain separate at each joint."));
          const list=ui("div");list.className="wb-copy-targets";
          const picked=[];
          for(const m of curModel.members){
            if(m.section!==srcM.section)continue;
            for(const end of ["i","j"]){
              if(m.id===sourceMemberId&&end===sourceEnd)continue;
              const label=ui("label"), tick=ui("input");tick.type="checkbox";
              label.append(tick,document.createTextNode(m.id+" · "+end+"-end · "+(m["n"+end+"_port"]??"port")+" · "+m.role+" · roll "+(m.rotation_deg??0)+"°"));
              list.append(label);picked.push({tick,memberId:m.id,end});
            }
          }
          if(!picked.length){state("No other matching section member ends.");return;}
          chooser.append(list);
          const review=ui("div");review.className="wb-joint-batch-preview";let stagedCopy=null;
          const apply=ui("button","Apply releases to selected ends");apply.type="button";apply.disabled=true;
          const invalidate=()=>{stagedCopy=null;apply.disabled=true;review.replaceChildren();};
          list.addEventListener("change",invalidate);
          const preview=ui("button","Preview comparable end releases");preview.type="button";preview.className="secondary";
          preview.onclick=()=>{
            invalidate();
            try{
              if(jsonEdited||store.getModel()!==curModel)throw Error("Model changed; reopen this joint.");
              if(!jointMemberAxes(srcM))throw Error("Source local axes unavailable; review the member orientation.");
              const targetEnds=picked.filter(p=>p.tick.checked).map(({memberId,end})=>({memberId,end}));
              const r=planCopyJointReleases(curModel,{sourceMemberId,sourceEnd,targetEnds,includeConnectionCheck:false});
              const changes=r.applied.map(target=>{
                const before=incidentJointEnds(curModel,target.portId).find(x=>x.member.id===target.memberId&&x.end===target.end);
                const after=incidentJointEnds(r.model,target.portId).find(x=>x.member.id===target.memberId&&x.end===target.end);
                if(!before||!after||!jointMemberAxes(before.member))throw Error("Target local axes unavailable; review "+target.memberId);
                return {...target,before:before.release,after:after.release};
              });
              renderJointReleasePreview(review,changes);stagedCopy=r;
              apply.disabled=!changes.some(c=>c.before.some((v,k)=>v!==c.after[k]));
              state("Comparable end preview ready; model unchanged. Existing physical checks remain separate.");
            }catch(e){state(String(e.message||e));}
          };
          apply.onclick=()=>{
            try{
              if(jsonEdited||store.getModel()!==curModel||!stagedCopy)throw Error("Model or selection changed; preview comparable ends again.");
              commitContext(stagedCopy.model,"copy_joint_releases");state(stagedCopy.warnings.join(" "));
            }catch(e){state(String(e.message||e));}
          };
          const close=ui("button","Cancel");close.type="button";close.className="secondary";close.onclick=()=>chooser.remove();
          chooser.append(preview,review,apply,close);box.append(chooser);chooser.scrollIntoView({block:"nearest"});
        }catch(e){state(String(e.message||e));}
      }
    }))q("joint-context").textContent="Select a joint or a connected member to inspect its ends.";
    if(port&&!model.supports.some(s=>s.port_id===port)){
      const support=ui("button","Add fixed support at "+port);support.type="button";support.className="secondary";
      support.onclick=()=>{try{if(jsonEdited)throw Error("Apply or discard pending JSON edits first.");if(store.getModel()!==model)throw Error("Model changed; reselect joint.");const sup=store.addSupportAt(port);handleSelection(sup.id,"supports");state("Fixed support at "+port+". Edit its six explicit restraint DOFs.");}catch(e){state(e.message||String(e));}};
      q("joint-context").append(support);
    }
    const baseSupport=model.supports.find(s=>s.port_id===port);
    if(baseSupport)renderBaseplateDetail(q("baseplate-detail"),{model,supportId:baseSupport.id,result:currentResultModel&&!jsonEdited?workbenchResultBody(currentResult):null,
      getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state,onHost:id=>{handleSelection(id,"members");showHud("inspector-box");}});
    else q("baseplate-detail").replaceChildren();
  }
  let inspectorMember = null;
  // Hash the static catalogue itself (same CRLF→LF identity as Python), not
  // an unversioned section-name list. The worker independently checks it.
  let sectionsDigest=null;
  let sectionsDigestPending=null;
  function loadBearingCatalog() {
    if (sectionsDigest) return Promise.resolve(sectionsDigest);
    if (!sectionsDigestPending) sectionsDigestPending=(async()=>{
      const resp=await fetch("../data/bs_sections_catalog.csv");
      if(!resp.ok) throw Error("Section catalogue unavailable; bearing capacities cannot be reconfirmed.");
      const bytes=new TextEncoder().encode((await resp.text()).replace(/\r\n/g,"\n"));
      const hashed=await crypto.subtle.digest("SHA-256",bytes);
      sectionsDigest=Array.from(new Uint8Array(hashed),b=>b.toString(16).padStart(2,"0")).join("");
      return sectionsDigest;
    })().finally(()=>{sectionsDigestPending=null;});
    return sectionsDigestPending;
  }
  function bearingContext(model, port) {
    const published=new Map(getSections().filter(r=>r.published_supplement).map(r=>[r.name,r.supplement_sha256]));
    const p=(model.joint_ports||[]).find(j=>j.id===port);
    if (!p) return null;
    const custom=new Map((model.custom_sections||[]).map(c=>[c.name,c]));
    const members=(model.members||[]).filter(m=>m.ni_port===port||m.nj_port===port).map(m=>({
      member_id:m.id,end:m.ni_port===port?"i":"j",other_port_id:m.ni_port===port?m.nj_port:m.ni_port,
      section:m.section,custom_section:custom.get(m.section)??null,
      ...(published.has(m.section)?{published_section_sha256:published.get(m.section)}:{}),
      rotation_deg:Number(m.rotation_deg||0),rotated_90:Boolean(m.rotated_90),
      chord_xyz_m:[m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m]
    })).sort((a,b)=>a.member_id<b.member_id?-1:a.member_id>b.member_id?1:0);
    return {version:2,sections_sha256:sectionsDigest,code_basis:model.code_basis,grade:model.grade??"S275",port_id:port,
      port_offset_xyz_m:p.eccentric_offset_xyz_m??[0,0,0],port_kind:p.connection_kind??"welded_moment",port_spec:p.spec??"",members};
  }
  const nativeOptions={document,getModel:()=>store.getModel(),getSections:getReportSections,commit:commitContext,
    canEdit:()=>!jsonEdited,onStatus:state,loadBearingCatalog,bearingContext};
  const nativePicker=mountNativeBatchPicker({anchor:q("example").closest("label"),getModel:nativeOptions.getModel,onStatus:state,
    open:(name,storage)=>openNativeBatch({...nativeOptions,initialSavedName:name,storage,onLibraryChange:()=>nativePicker.refresh()})});
  store.subscribe(()=>nativePicker.refreshForProject());
  for(const key of ["stub","joint","foundation","sleeper"])q("review-native-"+key).onclick=()=>openNativeBatch({
    ...nativeOptions,storage:nativePicker.storage,onLibraryChange:()=>nativePicker.refresh()
  });
  function sameBearingBasis(a,b) {
    if (typeof a==="number"&&typeof b==="number") return Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=1e-8;
    if (a===b) return true;
    if (!a||!b||typeof a!=="object"||typeof b!=="object"||Array.isArray(a)!==Array.isArray(b)) return false;
    const keys=Object.keys(a);return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&sameBearingBasis(a[k],b[k]));
  }
  const bearingStale=(model,spec)=>spec?.type==="bolt"&&Array.isArray(spec.bearing_parts)&&spec.bearing_parts.length>0&&
    !sameBearingBasis(spec.bearing_context,bearingContext(model,spec.port_id));
  const outlineKeys=["joint-plate-umin","joint-plate-umax","joint-plate-vmin","joint-plate-vmax"];
  const jointOutline=()=>parsePlateOutline(outlineKeys.map(k=>q(k).value),q("joint-plate-reference").value);
  let jointGeometryCanvas=null,loadedJointSignature=null,jointDemandCase="";
  function jointSignature(){
    return JSON.stringify(["joint-member","joint-end","joint-type","joint-plane","joint-offset","joint-reference","joint-geometry","joint-bearing",...outlineKeys,"joint-plate-reference"].map(k=>q(k).value)
      .concat(Array.from(q("joint-parameters").querySelectorAll("input"),e=>[e.dataset.jointParam,e.value])));
  }
  const jointDraftChanged=()=>loadedJointSignature===null||jointSignature()!==loadedJointSignature;
  function refreshJointDemand(){
    renderFaceDemand(q("joint-demand"),{model:store.getModel(),result:currentResultModel&&!jsonEdited?workbenchResultBody(currentResult):null,
      memberId:q("joint-member").value.trim(),end:q("joint-end").value,plane:q("joint-plane").value,offset:q("joint-offset").value,
      dirty:jointDraftChanged(),draftReference:q("joint-reference").value,selectedCase:jointDemandCase,onCase:c=>jointDemandCase=c});
  }
  function markJointDraft(){
    q("joint-template-confirm").checked=false;
    q("joint-template-review").hidden=!jointDraftChanged()&&!stagedJointBasis;
    refreshJointDemand();
  }
  function renderJointGeometryControls(){
    const area=q("joint-geometry-table"),type=geometryType(q("joint-type").value);
    area.replaceChildren();jointGeometryCanvas=null;
    if(!["weld","bolt"].includes(type))return;
    const n=type==="weld"?4:2,headers=type==="weld"?["u1 mm","v1 mm","u2 mm","v2 mm"]:["u mm","v mm"];
    const preview=document.createElement("div"),table=document.createElement("table");table.className="wb-joint-geometry-grid";
    const header=table.createTHead().insertRow();headers.forEach(t=>{const th=document.createElement("th");th.textContent=t;header.append(th);});
    const th=document.createElement("th");th.textContent="Select / remove";header.append(th);
    const body=table.createTBody();
    const raw=q("joint-geometry").value;
    const rows=raw.trim()?raw.split(/\r?\n/).map(line=>line.split(",").map(x=>x.trim())):[];
    if(rows.some(r=>r.length!==n)){const warning=document.createElement("p");warning.className="wb-health-warning";warning.textContent="Geometry row shape does not match the selected group. Correct the advanced coordinate text before using graphical handles; nothing is truncated.";area.append(warning);return;}
    const collect=()=>Array.from(body.rows).map(row=>Array.from(row.querySelectorAll("input")).map(x=>x.value));
    const sync=()=>{const rr=collect();q("joint-geometry").value=rr.map(v=>v.join(",")).join("\n");jointGeometryCanvas.setRows(rr);markJointDraft();state("Draft geometry updated; review actual coordinates.");};
    const add=(vals=[])=>{const row=body.insertRow();for(let i=0;i<n;i++){const cell=row.insertCell(),input=document.createElement("input");input.type="number";input.step="any";input.value=vals[i]??"";input.setAttribute("aria-label",headers[i]);input.addEventListener("input",sync);cell.append(input);}
      const pick=document.createElement("button");pick.type="button";pick.className="secondary";pick.textContent="Select";pick.setAttribute("aria-label","Select effective geometry row");pick.onclick=()=>jointGeometryCanvas.selectRow(Array.from(body.rows).indexOf(row));
      const remove=document.createElement("button");remove.type="button";remove.className="secondary";remove.textContent="×";remove.setAttribute("aria-label","Remove effective geometry row");remove.onclick=()=>{row.remove();jointGeometryCanvas.selectRow(null);sync();};row.insertCell().append(pick,remove);};
    for(const r of rows)add(r);
    jointGeometryCanvas=mountFaceGeometryCanvas(preview,{type,getOutline:jointOutline,onRows:rr=>{body.replaceChildren();for(const row of rr)add(row);sync();},onStatus:state,onSelection:index=>Array.from(body.rows).forEach((row,i)=>row.classList.toggle("wb-face-row-selected",i===index))});
    const btn=document.createElement("button");btn.type="button";btn.className="secondary";btn.textContent=type==="weld"?"Add actual weld line":"Add bolt centre";btn.onclick=()=>{if(body.rows.length>=200){state("At most 200 actual geometry rows.");return;}add();sync();};
    const hint=document.createElement("p");hint.className="muted";hint.textContent="Actual effective geometry in face-local millimetres. Graphical handles and typed rows share the same draft; only Apply commits.";
    area.append(hint,preview,table,btn);jointGeometryCanvas.setRows(collect());
  }
  q("joint-geometry").addEventListener("input",()=>{renderJointGeometryControls();markJointDraft();});
  function renderJointParams(spec={}) {
    const box=q("joint-parameters");box.replaceChildren();
    q("joint-plate-scope").textContent=["us_eccentric_bearing_group","us_eccentric_fillet_group"].includes(q("joint-type").value)?"Required actual R22 plate edges and separate physical reference: capacity and geometry check use these declared bounds. For bolts this is ply 1; ply 2 is independently declared below. No fabrication approval.":"Actual plate edges relative to the selected face force origin. Display only; no edge, spacing, plate or web resistance inferred.";
    q("joint-bearing-wrap").hidden=q("joint-type").value!=="bolt";
    q("joint-bearing").value=(Array.isArray(spec.bearing_parts)?spec.bearing_parts:[]).map(p=>[p.name,p.u_pos??"",p.u_neg??"",p.v_pos??"",p.v_neg??""].join(",")).join("\n");
    if(usJointType(q("joint-type").value)){
      const info=document.createElement("p");info.textContent=q("joint-type").value==="us_eccentric_bearing_group"?
        "Two explicit flat contacting plies. Primary plate outline is ply 1, independent ply 2 outline below; standard 3/4 inch Group120 N, one plane, deformation considered. Confirm actual sole planar load path and both plate references. No slip, prying, block/net section or full joint.":
        q("joint-type").value==="us_eccentric_fillet_group"?"Continuous equal-leg effective lines on declared plate perimeter; in-plane eccentric elastic group, kds=1. Base plate resistance and fabrication held.":
        q("joint-type").value==="us_longitudinal_fillet"?
        "AISC 360-22 J2. Two equal longitudinal lines parallel to v and centred on face datum. US-customary dimensional thresholds; connected plates share the declared Fu. No eccentricity, fatigue, full joint or plate design.":
        "AISC 360-22 J3. Exactly one bolt at (0,0), Group 120, thread condition N, one shear plane, 3/4 inch. No prying, bearing, tearout, slip or full joint design.";
      box.append(info);
    }
    for(const [key,label] of jointParams(q("joint-type").value,store.getModel().code_basis)) {
      const wrap=document.createElement("label");wrap.textContent=label+" ";
      const i=document.createElement("input");i.type="number";if(!/^ply2_[uv](min|max)$/.test(key))i.min="0";i.step="any";i.dataset.jointParam=key;i.setAttribute("aria-label",label);i.addEventListener("input",markJointDraft);i.style.width="90px";i.value=spec[key]??(key==="ply1_t"?spec.plate_plies?.[0]?.thickness_mm:key==="ply1_fu"?spec.plate_plies?.[0]?.fu_mpa:key==="ply2_t"?spec.plate_plies?.[1]?.thickness_mm:key==="ply2_fu"?spec.plate_plies?.[1]?.fu_mpa:/^ply2_[uv](min|max)$/.test(key)?spec.plate_plies?.[1]?.bounds_uv_mm?.[["ply2_umin","ply2_umax","ply2_vmin","ply2_vmax"].indexOf(key)]:null)??"";
      wrap.append(i);box.append(wrap);
    }
    refreshJointSource();
  }
  function refreshJointSource(){
    const box=q("joint-parameters"),model=store.getModel(),member=q("joint-member").value.trim(),end=q("joint-end").value,type=q("joint-type").value;
    const parent=box.parentElement;parent.querySelector(":scope > .wb-source-draft")?.remove();
    if(!type||!model.members.some(m=>m.id===member))return;
    const fields={plane:q("joint-plane"),offset_nuv_mm:q("joint-offset"),reference:q("joint-reference"),geometry:q("joint-geometry"),
      plate_umin_mm:q(outlineKeys[0]),plate_umax_mm:q(outlineKeys[1]),plate_vmin_mm:q(outlineKeys[2]),plate_vmax_mm:q(outlineKeys[3]),plate_reference:q("joint-plate-reference")};
    if(type==="bolt")fields.bearing=q("joint-bearing");
    const parameters=Object.fromEntries([...box.querySelectorAll("[data-joint-param]")].map(e=>[e.dataset.jointParam,e]));
    mountJointSource(parent,{model,target:member+"/"+end+"/"+type,current:()=>store.getModel()===model&&!jsonEdited&&q("joint-member").value.trim()===member&&q("joint-end").value===end&&q("joint-type").value===type,
      controls:fields,parameters,update:()=>{renderJointGeometryControls();markJointDraft();refreshJointTemplates();}});
    const source=parent.querySelector(":scope > .wb-source-draft");
    if(source)parent.insertBefore(source,q("joint-demand"));
  }
  function refreshJointList(model) {
    const datalist=host.querySelector("#wb-joint-members");
    if(q("joint-box").open) {
      const options=model.members.slice(0,500).map(m=>{const o=document.createElement("option");o.value=m.id;return o;});
      datalist.replaceChildren(...options);
    }
    const list=q("joint-list");list.replaceChildren();
    for(const spec of Array.isArray(model.design_opts?.joint_connection_checks)?model.design_opts.joint_connection_checks:[]) {
      const row=document.createElement("div");row.textContent=spec&&typeof spec==="object"?spec.member_id+" / "+spec.end+" / "+spec.type+" / "+spec.port_id+(spec.reconfirm_required?" — Physical connection: RECONFIRM REQUIRED":"")+(bearingStale(model,spec)?" — Bearing: RECONFIRM REQUIRED":""):"Invalid connection assignment; correct canonical JSON.";list.append(row);
    }
    if(!list.childElementCount)list.textContent="No non-baseplate connections assigned. Member forces are not connection capacities.";
  }
  let stagedJointBasis=null;
  const currentJointTemplateOptions=()=>({model:store.getModel(),member:q("joint-member").value.trim(),end:q("joint-end").value,plane:q("joint-plane").value,offset:q("joint-offset").value,sections:getSections()});
  function clearJointStage(){stagedJointBasis=null;q("joint-template-review").hidden=true;q("joint-template-confirm").checked=false;}
  function refreshJointTemplates(){
    if(store.getModel().code_basis==="AISC360_ASCE7_ACI318"){q("joint-templates").replaceChildren();return;}
    renderJointTemplates(q("joint-templates"),{...currentJointTemplateOptions(),getCurrent:currentJointTemplateOptions,onStatus:state,onStage:(type,rows,basis)=>{
      if(q("joint-type").value!==type){q("joint-type").value=type;q("joint-reference").value="";renderJointParams();}
      q("joint-geometry").value=rows.map(r=>r.join(",")).join("\n");
      stagedJointBasis=basis;q("joint-template-review").hidden=false;q("joint-template-confirm").checked=false;
      renderJointGeometryControls();markJointDraft();
    }});
  }
  q("joint-template-discard").onclick=()=>{clearJointStage();loadJointSelection();state("Staged geometry discarded; saved connection restored.");};
  q("joint-plane").addEventListener("change",()=>{markJointDraft();refreshJointTemplates();});
  // Update while editing, not on blur: refreshing the template panel on blur
  // can move the geometry button between pointer-down and pointer-up.
  q("joint-offset").addEventListener("input",()=>{markJointDraft();refreshJointTemplates();});
  for(const k of ["joint-reference","joint-bearing"])q(k).addEventListener("input",markJointDraft);
  for(const k of [...outlineKeys,"joint-plate-reference"])q(k).addEventListener("input",()=>{jointGeometryCanvas?.redraw();markJointDraft();});
  function loadJointSelection() {
    clearJointStage();
    const m=store.getModel().members.find(m=>m.id===q("joint-member").value.trim()),e=q("joint-end").value;
    if(!m){q("joint-bound").textContent="Enter a valid member ID.";loadedJointSignature=null;refreshJointTemplates();refreshJointDemand();return;}
    const port=e==="i"?m.ni_port:m.nj_port;
    const model=store.getModel(),ctx=bearingContext(model,port);
    const checks=model.design_opts?.joint_connection_checks;
    const spec=(Array.isArray(checks)?checks:[]).find(s=>s?.member_id===m.id&&s?.end===e)||{};
    q("joint-bound").textContent=port+" / "+(ctx?.members||[]).map(p=>p.member_id+" · "+p.section+" · "+p.rotation_deg+"°"+(p.rotated_90?" +90°":"")).join("; ")+" / "+(ctx?.grade??"")+(spec.reconfirm_required?" — Physical connection: RECONFIRM REQUIRED.":"")+(bearingStale(model,spec)?" — Bearing capacities no longer confirmed. Review and reconfirm.":"");
    q("joint-type").value=spec.type||"";q("joint-plane").value=spec.plane||"";
    q("joint-offset").value=spec.offset_nuv_mm?.join(",")||"";
    q("joint-reference").value=spec.reference||"";
    outlineKeys.forEach((k,i)=>q(k).value=spec.detail_plate_bounds_uv_mm?.[i]??"");q("joint-plate-reference").value=spec.detail_plate_reference||"";
    q("joint-geometry").value=(spec.segments_uv_mm||spec.bolts_uv_mm||[]).map(v=>v.join(",")).join("\n");
    renderJointParams(spec);
    renderJointGeometryControls();
    refreshJointTemplates();
    loadedJointSignature=jointSignature();
    if(spec.reconfirm_required){q("joint-template-review").hidden=false;q("joint-template-confirm").checked=false;}
    refreshJointDemand();
  }
  q("joint-box").addEventListener("toggle",()=>{if(q("joint-box").open){refreshJointList(store.getModel());
    // Refresh the list once the catalogue hash is available; do not reset
    // any edits the user has started in the connection input fields.
    loadBearingCatalog().then(()=>refreshJointList(store.getModel())).catch(()=>{});
  }});
  q("joint-use-selected").onclick=()=>{
    if (selectedKind !== "members" || !selectedId) { state("Select a member before opening its connection."); return; }
    q("joint-member").value=selectedId;if(jointContextSelection?.memberId===selectedId)q("joint-end").value=jointContextSelection.end;loadJointSelection();
  };
  q("joint-load").onclick=loadJointSelection;
  q("joint-member").onchange=loadJointSelection;q("joint-end").onchange=loadJointSelection;
  q("joint-type").onchange=()=>{clearJointStage();q("joint-geometry").value="";q("joint-reference").value="";renderJointParams();renderJointGeometryControls();markJointDraft();refreshJointTemplates();};
  q("joint-apply").onclick=async()=>{
    try {
      if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
      const model=store.getModel();
      if(stagedJointBasis){
        if(!sameJointTemplateBasis(stagedJointBasis,jointTemplateBasis(currentJointTemplateOptions())))throw Error("Staged geometry belongs to a changed face or section. Restage or discard it.");
        if(!q("joint-template-confirm").checked)throw Error("Review the candidate coordinates as actual effective weld/bolt geometry before applying.");
      }
      const signature=jointSignature(),confirmed=q("joint-template-confirm").checked;
      const result=await planJointConnection(model,{
        memberId:q("joint-member").value.trim(),end:q("joint-end").value,type:q("joint-type").value,plane:q("joint-plane").value,
        reference:q("joint-reference").value,offset:q("joint-offset").value,geometry:q("joint-geometry").value,
        outlineValues:outlineKeys.map(k=>q(k).value),plateReference:q("joint-plate-reference").value,
        parameters:Object.fromEntries([...q("joint-parameters").querySelectorAll("[data-joint-param]")].map(e=>[e.dataset.jointParam,e.value])),
        bearing:q("joint-bearing").value,confirmed,requiresConfirmation:jointDraftChanged()
      },{loadBearingCatalog,bearingContext,isCurrent:()=>store.getModel()===model&&!jsonEdited&&jointSignature()===signature&&q("joint-template-confirm").checked===confirmed});
      store.applyCanonicalEdit(result.model,"joint_connection");q("status").textContent="Connection saved. Rerun analysis.";
    }catch(e){q("status").textContent=String(e.message||e);}
  };
  q("joint-remove").onclick=()=>{
    if(jsonEdited){q("status").textContent="Apply or discard pending canonical JSON edits first.";return;}
    const copy=structuredClone(store.getModel());copy.design_opts ||= {};
    copy.design_opts.joint_connection_checks=(Array.isArray(copy.design_opts.joint_connection_checks)?copy.design_opts.joint_connection_checks:[]).filter(s=>s?.member_id!==q("joint-member").value.trim()||s?.end!==q("joint-end").value);
    store.applyCanonicalEdit(copy,"joint_connection");loadJointSelection();q("status").textContent="Connection removed; rerun analysis.";
  };
  function siteId(kind,model){
    const k=kind==="foundation"?"foundations":"sleepers";
    if(selectedKind===k&&model[k]?.some(x=>x.id===selectedId))return selectedId;
    if(kind==="foundation"&&selectedKind==="supports"){
      const hit=(model.foundations||[]).filter(f=>(f.support_ids||[]).includes(selectedId));
      return hit.length===1?hit[0].id:null;
    }
    return model[k]?.some(x=>x.id===siteChoice[kind])?siteChoice[kind]:model[k]?.[0]?.id||null;
  }
  function siteDraftFor(kind,id,build){
    const base=store.getModel();
    try{siteDraft={kind,id,base,model:build(),label:"Draft geometry / inputs — not applied"};}
    catch(e){siteDraft={kind,id,base,model:base,label:"Incomplete/invalid draft; saved geometry shown. "+e.message};}
    renderSiteVisual(kind,id);
  }
  function renderSiteVisual(kind,id){
    const base=store.getModel(),d=siteDraft?.kind===kind&&siteDraft.id===id&&siteDraft.base===base?siteDraft:null;
    const current=!d&&!jsonEdited&&currentResultModel&&lastSolvedRevision===rev?workbenchResultBody(currentResult):null;
    const stale=!d&&!current&&lastSolvedRevision!==null,draftLabel=d?.label||(jsonEdited?"Raw JSON draft pending; saved canonical geometry shown.":"");
    const host=q(kind+"-detail");
    if(!id){
      host.replaceChildren();
      if(kind==="foundation"&&selectedKind==="supports"){const s=base.supports.find(x=>x.id===selectedId);host.append(ui("p",s?s.id+" · "+s.orientation+" · no unique explicitly linked floor foundation. Do not infer a footing from geometry.":"Previous support no longer exists in the current model. Choose an exact foundation."));}
      else host.append(ui("p","No selected "+kind+"."));
      return;
    }
    const args={model:d?.model||base,id,result:current,draftLabel,stale,onChange:()=>renderSiteVisual(kind,id)};
    if(kind==="foundation")renderFoundationDetail(host,{...args,onSupport:sid=>handleSelection(sid,"supports")});
    else renderSleeperDetail(host,args);
  }
  function renderSiteCreation(kind,model){
    const host=q(kind+"-create"),supports=availableSiteSupports(model);host.replaceChildren();
    const details=ui("details");details.append(ui("summary",kind==="foundation"?"+ Create isolated pad(s) at exact floor supports":"+ Create linked ground sleeper geometry"));
    host.append(details);if(!supports.length){details.append(ui("p","No unlinked exact floor supports. Existing site links are not overwritten."));return;}
    details.append(ui("p",kind==="foundation"?"Enter actual project dimensions/material; optional soil values remain unspecified if blank. New pads retain original analytical restraints and baseplates.":"Geometry reference only: linked support reactions are not transferred; coupled analysis remains NOT_EVALUATED."));
    const choices=ui("div"),checks=[];
    for(const sp of supports){const label=ui("label",sp.id+" · "+sp.xyz_m.map(x=>Number(x.toPrecision(6))).join(", ")+" m");const c=ui("input");c.type=kind==="foundation"?"checkbox":"radio";if(kind==="sleeper")c.name="new-linked-sleeper-support";c.value=sp.id;c.checked=selectedKind==="supports"&&selectedId===sp.id;label.prepend(c);choices.append(label);checks.push(c);}
    choices.className="wb-review-table-scroll";details.append(choices);
    if(kind==="foundation"){const all=ui("button","Select all eligible floor supports");all.type="button";all.className="secondary";all.onclick=()=>{checks.forEach(c=>c.checked=true);invalidate();};details.append(all);}
    const fields=ui("div");fields.className="wb-entity-fields";details.append(fields);
    const defs=kind==="foundation"?[["B_m","Pad width X (mm)",.001],["L_m","Pad length Z (mm)",.001],["h_m","Pad thickness (mm)",.001],["pedestal_m","Square pedestal width (mm)",.001],["pedestal_h_m","Pedestal height (mm)",.001],["overburden_m","Overburden (mm)",.001],["soil_gamma_kn_m3","Soil unit weight (kN/m³)",1]]:
      [["length_m","Sleeper length (mm)",.001],["width_m","Sleeper width (mm)",.001],["depth_m","Sleeper depth (mm)",.001],["below_support_m","Centreline below support (mm)",.001]];
    defs.push(["fcu_mpa","Concrete strength fcu (MPa)",1],["fy_mpa","Rebar grade fy (MPa)",1],["cover_mm","Concrete cover (mm)",1],["q_allow_kpa","Allowable bearing q (kPa), optional",1,true],["soil_k_kn_m3","Soil stiffness k (kN/m³), optional",1,true],["mu_soil","Soil friction, optional",1,true]);
    if(kind==="sleeper")defs.push(["concrete_E_mpa","Concrete modulus (MPa), optional",1,true],["unit_weight_kn_m3","Concrete unit weight (kN/m³), optional",1,true]);
    const values={};for(const [key,label] of defs)values[key]=inputField(fields,label,{type:"number",value:""});
    const axis=kind==="sleeper"?inputField(fields,"Sleeper axis",{options:[["","Select direction"],["X","Global X"],["Z","Global Z"]],value:""}):null;
    const ref=inputField(fields,"Project geometry/material reference",{value:""});
    const preview=ui("button",kind==="foundation"?"Preview exact pads":"Preview linked sleeper");preview.type="button";const review=ui("div");review.className="wb-geometry-review";
    const apply=ui("button","Apply reviewed site geometry");apply.type="button";apply.disabled=true;details.append(preview,review,apply);
    let staged=null;function invalidate(){staged=null;apply.disabled=true;review.replaceChildren();}
    details.addEventListener("input",invalidate);details.addEventListener("change",invalidate);
    preview.onclick=()=>{try{
      if(jsonEdited||store.getModel()!==model)throw Error("Model changed; reopen site creation.");
      const input={reference:ref.value};for(const [key,label,mult,optional] of defs){const e=values[key];if(optional&&!e.value.trim()){input[key]=null;continue;}input[key]=finiteInput(e,label)*mult;}
      if(axis)input.axis=axis.value;
      const selected=checks.filter(c=>c.checked).map(c=>c.value);
      staged=kind==="foundation"?stageIsolatedPads(model,{supportIds:selected,input}):stageLinkedGroundSleeper(model,{supportId:selected[0],input});
      review.replaceChildren(ui("strong",staged.ids.join(", ")));for(const w of staged.warnings)review.append(ui("p","REVIEW · "+w));
      const first=staged.ids[0],visual=ui("div");review.append(visual);
      if(kind==="foundation")renderFoundationDetail(visual,{model:staged.model,id:first,draftLabel:"Staged only · no solver result"});
      else renderSleeperDetail(visual,{model:staged.model,id:first,draftLabel:"Staged geometry link · coupled analysis not evaluated"});
      apply.disabled=false;state("Exact site preview ready; no canonical changes.");
    }catch(e){invalidate();state(String(e.message||e));}};
    apply.onclick=()=>{try{if(!staged||store.getModel()!==model||jsonEdited)throw Error("Preview stale; stage current site geometry again.");const id=staged.ids[0];commitContext(staged.model,"create_site_geometry");handleSelection(id,kind==="foundation"?"foundations":"sleepers");state("Created "+staged.ids.length+" explicit site record(s); solve and review actual engineering coverage.");}catch(e){state(String(e.message||e));}};
  }
  function renderSiteContext(kind){
    const model=store.getModel(),k=kind==="foundation"?"foundations":"sleepers",id=siteId(kind,model);siteChoice[kind]=id;
    const prior=siteBindings.get(kind);
    if(prior?.model===model&&prior.id===id&&prior.result===currentResult&&prior.jsonEdited===jsonEdited){renderSiteVisual(kind,id);return;}
    siteBindings.set(kind,{model,id,result:currentResult,jsonEdited});
    renderSiteCreation(kind,model);
    const picker=q(kind+"-selector");picker.replaceChildren();
    const field=inputField(picker,"Selected "+kind,{options:[["","Choose exact "+kind],...(model[k]||[]).map(x=>[x.id,x.id])],value:id||""});
    field.onchange=()=>{siteDraft=null;siteBindings.delete(kind);siteChoice[kind]=field.value||null;if(field.value)handleSelection(field.value,k);else{renderSiteVisual(kind,null);q(kind+"-site-inputs").replaceChildren();if(kind==="foundation")q("foundation-rebar").replaceChildren();else{q("sleeper-restraints").replaceChildren();q("sleeper-rebar").replaceChildren();q("sleeper-transfer").replaceChildren();}}};
    renderSiteVisual(kind,id);
    const inputs=q(kind+"-site-inputs");inputs.replaceChildren();
    if(id)renderWorkbenchEntityInspector(inputs,model,id,{collection:k,getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state,showRelated:false,
      onDraft:dirty=>siteDraftFor(kind,id,()=>{if(store.getModel()!==model)throw Error("Model changed; reopen selected inputs.");return patchWorkbenchEntity(model,k,id,dirty);})});
    if(kind==="foundation"){if(id)renderFoundationRebar(model,id);else q("foundation-rebar").textContent="Choose exact foundation before editing.";}
    else {if(id)renderSleeperRestraints(model,id);else q("sleeper-restraints").textContent="Choose exact sleeper before editing.";renderSleeperRebar(model,id);renderSleeperTransfer(q("sleeper-transfer"),{model,id,getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state,currentResult:!jsonEdited&&currentResultModel&&lastSolvedRevision===rev?workbenchResultBody(currentResult):null});}
  }
  function renderFoundationRebar(model,onlyId=null) {
    const box=q("foundation-rebar");box.replaceChildren();
    for(const f of (model.foundations||[]).filter(x=>!onlyId||x.id===onlyId)){
      const panel=ui("div");panel.className="wb-inspector";panel.append(ui("strong",f.id+" · explicit reinforcement"));
      const groups={};
      for(const [name,key,keys,source,labels] of [
        ["Bottom mat","bottom",matKeys,f.rebar_layout||{},["X bar","X spacing","Z bar","Z spacing"]],
        ["Top mat","top",topKeys,f.rebar_layout||{},["Top X bar","Top X spacing","Top Z bar","Top Z spacing"]],
        ["Starter layout","starter",starterKeys,f.rebar_layout?.starter_layout||{},["Bar count (4/8/12)","Bar diameter","Cover","Link diameter"]]
      ]){
        const row=ui("div");row.className="wb-tools";row.append(ui("span",name));const fields={};
        keys.forEach((k,i)=>{const wrap=ui("label",labels[i]+" "),val=ui("input");val.type="number";val.step="any";val.min="0";val.style.width="80px";val.value=source[k]??"";val.setAttribute("aria-label",f.id+" "+labels[i]);fields[k]=val;wrap.append(val);row.append(wrap);});
        groups[key]=fields;panel.append(row);
      }
      const values=()=>Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,Object.fromEntries(Object.entries(v).map(([a,b])=>[a,b.value]))]));
      const build=()=>{if(jsonEdited||store.getModel()!==model)throw Error("Model changed; review the selected foundation again.");if(Object.values(groups).some(g=>Object.values(g).some(v=>v.validity.badInput)))throw Error("Correct invalid numeric entry; not an explicit blank.");return patchFoundationRebar(model,f.id,values());};
      const refreshDraft=()=>{if(activeHudKey==="foundation-rebar-box"&&siteChoice.foundation===f.id)siteDraftFor("foundation",f.id,build);};
      panel.addEventListener("input",e=>{if(e.target.closest(".wb-source-draft"))return;refreshDraft();});
      mountRebarSource(panel,{model,target:f.id,current:()=>store.getModel()===model&&!jsonEdited&&siteChoice.foundation===f.id,groups,update:refreshDraft,before:panel.children[1]});
      const btn=ui("button","Apply reinforcement");btn.type="button";btn.dataset.foundation=f.id;
      btn.onclick=()=>{try{commitContext(build(),"foundation_rebar");state("Reinforcement updated; rerun analysis and review development.");}catch(e){state(e.message||String(e));}};
      panel.append(btn);box.append(panel);
    }
    if(!box.childElementCount)box.textContent="No selected foundation.";
  }
  function renderSleeperRestraints(model,onlyId=null) {
    const box=q("sleeper-restraints");box.replaceChildren();
    for(const s of (model.sleepers||[]).filter(x=>!onlyId||x.id===onlyId)){
      if(!["pedestal_rc","pedestal_steel"].includes(s.sleeper_type))continue;
      const row=ui("div");row.className="wb-tools";row.append(ui("strong",s.id+" · endpoint restraints"));
      const fields={};
      for(const [key,choices]of [["axial",["none","left","right","both"]],["transverse",["none","both"]],["torsion",["none","left","right","both"]]]){
        const wrap=ui("label",key+" "),sel=ui("select");sel.dataset.restraint=key;sel.setAttribute("aria-label",s.id+" "+key);
        for(const val of ["",...choices])sel.append(new Option(val||"Unspecified",val));
        sel.value=s.pedestal_restraints?.[key]||"";fields[key]=sel;wrap.append(sel);row.append(wrap);
      }
      const build=()=>{if(jsonEdited||store.getModel()!==model)throw Error("Model changed; review the selected sleeper again.");
        const values=Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value]));
        if(Object.values(values).some(Boolean)&&!Object.values(values).every(Boolean))throw Error("Choose all three directions, or leave all unspecified.");
        const copy=structuredClone(model),target=copy.sleepers.find(x=>x.id===s.id);
        if(Object.values(values).every(Boolean))target.pedestal_restraints=values;else delete target.pedestal_restraints;return copy;};
      row.addEventListener("change",()=>{if(activeHudKey==="sleeper-box"&&siteChoice.sleeper===s.id)siteDraftFor("sleeper",s.id,build);});
      const apply=ui("button","Apply restraints");apply.type="button";apply.dataset.sleeper=s.id;
      apply.onclick=()=>{try{commitContext(build(),"sleeper_restraints");state("Sleeper restraints updated; rerun analysis.");}catch(e){state(e.message||String(e));}};
      row.append(apply);box.append(row);
    }
    if(!box.childElementCount)box.textContent="No discrete pedestal sleeper selected.";
  }
  function renderSleeperRebar(model,id){
    const box=q("sleeper-rebar");box.replaceChildren();const s=model.sleepers?.find(x=>x.id===id);
    if(!s||s.sleeper_type==="pedestal_steel")return;
    box.append(ui("h4","Explicit RC face reinforcement"),ui("p","Blank face = not supplied; count 0 is explicit zero steel. Blank face cover uses the declared sleeper cover. No bar arrangement or verified resistance inferred."));
    const fields={},edits=new Set();
    for(const face of sleeperFaces){
      const row=ui("div");row.className="wb-tools";row.append(ui("strong",face));fields[face]={};
      const old=sleeperFaceLayout(s,face)||{};
      for(const [k,label]of [["bar_mm","Bar diameter (mm)"],["count","Count"],["cover_mm","Face cover (mm)"]]){
        const v=inputField(row,s.id+" "+face+" "+label,{value:old[k]??"",type:"number"});fields[face][k]=v;v.oninput=()=>{edits.add(face);siteDraftFor("sleeper",id,build);};
      }box.append(row);
    }
    const build=()=>{if(jsonEdited||store.getModel()!==model)throw Error("Selected sleeper changed; review inputs again.");if(Object.values(fields).some(g=>Object.values(g).some(v=>v.validity.badInput)))throw Error("Correct invalid numeric entry; not an explicit blank.");return patchSleeperFaces(model,id,Object.fromEntries([...edits].map(face=>[face,Object.fromEntries(Object.entries(fields[face]).map(([k,v])=>[k,v.value]))])));};
    const sourceFields=Object.fromEntries(Object.entries(fields).flatMap(([face,group])=>Object.entries(group)
      .map(([k,v])=>[face+"_"+k,sourceField(v,{allowBlank:true})])));
    mountSourceDraft(box,{target:id+"/reinforcement",fields:sourceFields,
      isCurrent:()=>!jsonEdited&&store.getModel()===model&&siteChoice.sleeper===id,
      recordContext:{model,feature:"sleeper-reinforcement"},before:box.children[2],
      onPopulate:staged=>{for(const [key] of staged.entries)for(const face of sleeperFaces)if(key.startsWith(face+"_"))edits.add(face);siteDraftFor("sleeper",id,build);}});
    const apply=ui("button","Apply RC face reinforcement");apply.type="button";apply.onclick=()=>{try{if(!edits.size){state("No face changes.");return;}commitContext(build(),"sleeper_rebar");state("RC reinforcement saved; rerun analysis and review coverage.");}catch(e){state(e.message||String(e));}};box.append(apply);
  }

  function syncInspectorClauseHighlights(){
    const valid=currentResultModel&&!jsonEdited&&lastSolvedRevision===rev;
    for(const b of q("inspector")?.querySelectorAll("[data-clause-form-field]")??[]){
      const active=!!valid&&clauseInputSelection.some(x=>x.entity_kind===selectedKind&&x.owner_id===selectedId&&x.owner_kind===b.dataset.clauseFormOwner&&x.field===b.dataset.clauseFormField&&(!b.dataset.clauseFormCase||x.case_id===b.dataset.clauseFormCase));
      b.classList.toggle("clause-linked",active);b.setAttribute("aria-pressed",String(active));
    }
  }
  function traceInputLabel(label,owner,field,caseId=null){
    const b=ui("button",label);b.type="button";b.className="secondary clause-ref";
    b.dataset.clauseFormOwner=owner;b.dataset.clauseFormField=field;if(caseId)b.dataset.clauseFormCase=caseId;b.setAttribute("aria-pressed","false");
    b.onclick=()=>{
      if(!currentResultModel||jsonEdited||lastSolvedRevision!==rev){state("No current clause result; solve before tracing this input.");return;}
      clauseFocus={memberId:selectedId,owner,field,caseId,token:++clauseFocusCounter};
      showHud("results-box");clauseDockMode=true;if(!popups.has("results-box"))setDock(true,"results-box",true);else{q("inspector-box").classList.remove("wb-hud-panel-hidden");q("inspector-box").open=true;}refreshResultExplorer();
      requestAnimationFrame(()=>q("results-explorer").querySelector("[data-clause-register]")?.scrollIntoView({block:"nearest"}));
    };
    return b;
  }
  function renderD2BindingInspector(box,model,m){
    let panel=box.querySelector("[data-d2-binding-inspector]");
    const binding=model.code_basis==="AISC360_ASCE7_ACI318"?model.design_opts?.us_tension_bindings?.[m.id]:null;
    if(!binding){panel?.remove();return;}
    const signature=JSON.stringify([m.id,m.section,model.grade,binding]);
    if(panel?.dataset.signature===signature&&panel.clauseModel===model){syncInspectorClauseHighlights();return;}
    panel?.remove();panel=ui("section");panel.dataset.d2BindingInspector="true";panel.dataset.signature=signature;panel.clauseModel=model;
    panel.append(ui("h4","Declared D2 tension inputs"),ui("p","Click labels to trace the current clause. Edits require explicit source review and a new solve; H1 model-bound receipts may become stale."));
    const fields={},refs={};
    for(const [k,label,unit] of [["ag_mm2","Gross area Ag","mm²"],["an_mm2","Net area An","mm²"],["U","Shear lag U","1"],["fy_mpa","Yield strength Fy","MPa"],["fu_mpa","Tensile strength Fu","MPa"]]){
      const line=ui("div");line.className="wb-tools";
      const b=traceInputLabel(label,"D2_BINDING",k);
      const v=ui("input");v.type="number";v.step="any";v.value=binding[k]??"";v.setAttribute("aria-label",label+" ("+unit+")");fields[k]=v;line.append(b,v,ui("span",unit));panel.append(line);
    }
    for(const [k,label] of [["section_reference","Section reference"],["material_reference","Material reference"],["net_area_reference","Net area and shear lag reference"]]){
      const wrap=ui("label",label);const v=ui("input");v.type="text";v.value=binding[k]??"";wrap.append(v);panel.append(wrap);refs[k]=v;
    }
    const wrap=ui("label","Confirm updated D2 section, material and connection input references");const confirm=ui("input");confirm.type="checkbox";wrap.prepend(confirm);panel.append(wrap);
    const apply=ui("button","Apply declared D2 edits");apply.type="button";apply.onclick=()=>{
      try{
        if(jsonEdited||store.getModel()!==model||selectedId!==m.id)throw Error("Model or selection changed; reopen the current binding.");
        if(!confirm.checked)throw Error("Confirm the updated physical product and input source references.");
        if(binding.section!==m.section||binding.grade!==model.grade)throw Error("Section or grade mismatches this binding; replace the declared product record explicitly.");
        const v={};for(const [k,input] of Object.entries(fields)){const n=Number(input.value);if(input.value.trim()===""||input.validity.badInput||!Number.isFinite(n)||n<=0)throw Error("Invalid positive D2 value "+k);v[k]=n;}
        if(v.an_mm2>v.ag_mm2||v.U>1||v.fy_mpa>v.fu_mpa)throw Error("Require An ≤ Ag, U ≤ 1 and Fy ≤ Fu.");
        const rr={};for(const [k,input] of Object.entries(refs)){if(!input.value.trim())throw Error("Provide source reference "+k);rr[k]=input.value.trim();}
        const next=structuredClone(model);
        next.design_opts.us_tension_bindings[m.id]={...binding,...v,...rr,section_product_verified:true};
        commitContext(next,"edit_us_d2_binding");state("Declared D2 inputs updated; previous results stale. Re-solve and rebind H1 if required.");
      }catch(e){state(e.message||String(e));}
    };panel.append(apply);box.append(panel);syncInspectorClauseHighlights();
  }
  function renderACIGroupInspector(box,model){
    if(selectedKind!=="supports"||model.code_basis!=="AISC360_ASCE7_ACI318")return;
    const records=model.design_opts?.us_aci_breakout_bindings?.[selectedId];if(!records||typeof records!=="object")return;
    const panel=ui("section");panel.dataset.aciSupportInspector="true";panel.append(ui("h5","Source-declared ACI support group · exact clause links"));
    for(const [caseId,b]of Object.entries(records)){
      if(!b?.geometry)continue;
      const c=ui("details");c.open=true;c.append(ui("summary",caseId+" · "+b.mode+" · "+b.product_id));
      for(const [k,label]of [["edge_mm","Near edge (mm)"],["spacing_mm","Anchor spacing (mm)"],["side_edge_mm","Remote side edge (mm)"],["opposite_edge_mm","Opposite edge (mm)"],["thickness_mm","Host thickness (mm)"],["surface_y_m","Group transfer plane Y (m)"]]){
        const row=ui("div");row.className="clause-input-row";row.append(traceInputLabel(label,"ACI_HOST","ACI."+k,caseId),ui("span",String(b.geometry[k])));c.append(row);
      }
      c.append(ui("p","Declared independent host; no whole anchor qualification. Re-solve after source/model edits."));panel.append(c);
    }
    box.append(panel);syncInspectorClauseHighlights();
  }
  q("input-labels").addEventListener("change",()=>{
    host.classList.toggle("wb-input-labels-enabled",q("input-labels").checked);
    view.setInputLabels(q("input-labels").checked);view2.setInputLabels(q("input-labels").checked);
    if(!q("input-labels").checked)highlightLabelControl(null);
  });
  const inputTarget=e=>selectedId&&e.target?.dataset?.wb
    ?targetForControl(store.getModel(),selectedId,e.target.dataset.wb,selectedKind):null;
  host.addEventListener("focusin",e=>{const target=inputTarget(e);if(target&&q("input-labels").checked)hoverInputLabel(target);});
  host.addEventListener("focusout",e=>{if(inputTarget(e))hoverInputLabel(null);});
  host.addEventListener("pointerover",e=>{const target=inputTarget(e);if(target&&q("input-labels").checked)hoverInputLabel(target);});
  host.addEventListener("pointerout",e=>{if(inputTarget(e)&&document.activeElement!==e.target)hoverInputLabel(null);});
  for(const event of ["input","change"])host.addEventListener(event,e=>{
    const target=inputTarget(e);if(!target||!q("input-labels").checked)return;
    const link=resolveOverlayTarget(store.getModel(),target);if(link?.field.readOnly)return;
    const value=e.target.type==="checkbox"?e.target.checked:e.target.value;
    view.setLabelPreview(target,value);view2.setLabelPreview(target,value);
  });
  host.addEventListener("keydown",e=>{
    if(e.key==="Escape"&&inputTarget(e)&&q("input-labels").checked){
      const link=resolveOverlayTarget(store.getModel(),inputTarget(e));
      if(link&&!link.field.readOnly){
        if(e.target.type==="checkbox")e.target.checked=Boolean(link.value);else e.target.value=String(link.value);
        // Existing entity inspector owns a dirty patch; keep it synchronized.
        if(["supports","interface_loads"].includes(link.target.kind))e.target.dispatchEvent(new Event(e.target.type==="checkbox"||e.target.tagName==="SELECT"?"change":"input",{bubbles:true}));
        view.setLabelPreview(link.target,undefined);view2.setLabelPreview(link.target,undefined);hoverInputLabel(null);e.preventDefault();e.stopPropagation();
      }
    }
  });
  function renderMemberTemperature(box,model,member){
    let panel=box.querySelector("[data-member-temperature]");
    if(model.metadata?.analysis_method!=="timoshenko"){panel?.remove();return;}
    if(panel?.temperatureModel===model&&panel.dataset.memberId===member.id)return;
    const open=panel?.open??false;
    panel?.remove();panel=ui("details");panel.open=open;panel.dataset.memberTemperature="";
    panel.dataset.memberId=member.id;panel.temperatureModel=model;
    panel.append(ui("summary","Member temperature loads"));
    const records=model.design_opts?.timoshenko_temperature_loads??[];
    const saved=Array.isArray(records)?records.filter(row=>row.member_id===member.id):[];
    const caseOptions=Object.keys(model.load_cases??{}).map(id=>[id,id+" · "+model.load_cases[id].name]);
    if(!caseOptions.length){
      panel.append(ui("p","Add a named primary case before assigning a member temperature load."));
      box.append(panel);return;
    }
    const choice=inputField(panel,"Temperature load",{options:[["","New temperature load"],...saved.map(row=>[row.id,row.case_id+" · "+row.id])]});
    const loadCase=inputField(panel,"Temperature load case",{options:caseOptions});
    const alpha=inputField(panel,"Thermal expansion coefficient per degree",{type:"number"});
    const delta=inputField(panel,"Uniform temperature change",{type:"number",value:0});
    const gradientY=inputField(panel,"Local Y temperature difference (+Y to −Y)",{type:"number",value:0});
    const gradientZ=inputField(panel,"Local Z temperature difference (+Z to −Z)",{type:"number",value:0});
    panel.append(ui("p","Use the same temperature unit for the expansion coefficient and all differences."));
    const apply=ui("button","Save member temperature load");apply.type="button";
    const remove=ui("button","Remove temperature load");remove.type="button";remove.className="secondary";remove.disabled=true;
    function edit(){
      const row=saved.find(load=>load.id===choice.value);
      loadCase.value=row?.case_id??caseOptions[0][0];alpha.value=row?.alpha??"";
      delta.value=row?.delta??0;gradientY.value=row?.gradient_y??0;gradientZ.value=row?.gradient_z??0;
      remove.disabled=!row;
    }
    choice.onchange=edit;
    function commit(row){
      if(store.getModel()!==model||selectedKind!=="members"||selectedId!==member.id)throw Error("Select the member again before editing its temperature loads.");
      const next=structuredClone(model);
      next.design_opts??={};
      const loads=records.filter(load=>load.id!==choice.value);
      if(row){loads.push(row);next.load_cases[row.case_id].zero=false;}
      if(loads.length)next.design_opts.timoshenko_temperature_loads=loads;
      else delete next.design_opts.timoshenko_temperature_loads;
      commitContext(next,"edit_member_temperature_load");
      state("Member temperature load updated. Solve again for current results.");
    }
    apply.onclick=()=>{
      try{
        const coefficient=finiteInput(alpha,"thermal expansion coefficient");
        const differences=[finiteInput(delta,"uniform temperature"),finiteInput(gradientY,"local Y temperature difference"),
          finiteInput(gradientZ,"local Z temperature difference")];
        if(coefficient<=0||!differences.some(Boolean))throw Error("Enter a positive expansion coefficient and at least one nonzero temperature difference.");
        if(member.provenance?.analysis_member_kind==="TRUSS"&&differences.slice(1).some(Boolean))throw Error("Temperature gradients require a frame member.");
        const taken=new Set(records.map(load=>load.id));
        let number=records.length+1;
        while(taken.has("TEMP-"+number))number++;
        commit({id:choice.value||"TEMP-"+number,member_id:member.id,case_id:loadCase.value,alpha:coefficient,
          delta:differences[0],gradient_y:differences[1],gradient_z:differences[2]});
      }catch(error){state(error.message);}
    };
    remove.onclick=()=>{try{commit(null);}catch(error){state(error.message);}};
    panel.append(apply,remove);box.append(panel);
  }
  function renderEc3MemberSettings(box,model,member){
    let panel=box.querySelector("[data-ec3-member-settings]");
    if(model.code_basis!=="EUROCODE_EN1993_EN1992"||model.metadata?.analysis_method!=="timoshenko"){
      panel?.remove();return;
    }
    if(panel?.settingsModel===model&&panel.dataset.memberId===member.id)return;
    const open=panel?.open??false;
    panel?.remove();panel=ui("details");panel.open=open;panel.dataset.ec3MemberSettings="";panel.dataset.memberId=member.id;
    panel.settingsModel=model;
    panel.append(ui("summary","STAAD EC3 member settings"));
    const register=model.design_opts?.staad_ec3_member_settings??{};
    const saved=Object.hasOwn(register,member.id)?register[member.id]:null;
    const namedCases=Object.keys(model.load_combinations?.ULS??{});
    const options=saved?.options??{};
    const fields=ui("fieldset");fields.disabled=!namedCases.length;
    fields.append(ui("legend","Strength screening"));
    const casesUi=ui("select");casesUi.multiple=true;casesUi.size=Math.min(Math.max(namedCases.length,2),6);
    casesUi.setAttribute("aria-label","EC3 strength combinations");
    for(const name of namedCases){
      const choice=new Option(name,name);choice.selected=!saved||saved.cases?.includes(name);casesUi.append(choice);
    }
    const caseLabel=ui("label","ULS strength combinations");caseLabel.append(casesUi);fields.append(caseLabel);
    const torsion=inputField(fields,"TORSION",{value:options.torsion??0,options:[
      ["0","0 · basic checks under torsion"],["1","1 · basic stress check without warping"],["3","3 · omit torsion checks"],
    ]});
    const c1=inputField(fields,"C1",{type:"number",value:options.c1??1.132});
    const major=inputField(fields,"Cm major fallback",{type:"number",value:options.cm_major??1});
    const minor=inputField(fields,"Cm minor fallback",{type:"number",value:options.cm_minor??1});
    const limit=inputField(fields,"RATIO utilization limit",{type:"number",value:saved?.limit??1});
    const beam=inputField(fields,"BEAM station setting",{value:options.beam??3,options:[
      ["1","1 · maximum local Mz"],["2","2 · member ends and maximum local Mz"],["3","3 · 14 equally spaced stations"],
    ]});
    fields.append(ui("p","Resolved end restraints and a linear moment diagram can override the Cm fallback values."));
    panel.append(fields);
    if(!namedCases.length)panel.append(ui("p","Define explicit ULS combinations to save these settings."));
    const apply=ui("button","Save EC3 member settings");apply.type="button";apply.disabled=!namedCases.length;
    const reset=ui("button","Restore Workbench screening");reset.type="button";reset.disabled=!saved;reset.className="secondary";
    const commit=profile=>{
      if(store.getModel()!==model||selectedKind!=="members"||selectedId!==member.id)throw Error("Select the member again before saving its EC3 settings.");
      const next=structuredClone(model);
      next.design_opts??={};
      const profiles=next.design_opts.staad_ec3_member_settings??={};
      if(profile)Object.defineProperty(profiles,member.id,{value:profile,configurable:true,enumerable:true,writable:true});
      else delete profiles[member.id];
      if(!Object.keys(profiles).length)delete next.design_opts.staad_ec3_member_settings;
      commitContext(next,"edit_staad_ec3_member_settings");
      state("EC3 member screening updated. Solve again for current results.");
    };
    apply.onclick=()=>{
      try{
        const cases=Array.from(casesUi.selectedOptions,option=>option.value);
        if(!cases.length)throw Error("Select at least one ULS strength combination.");
        const ratio=finiteInput(limit,"RATIO");
        const values={c1:finiteInput(c1,"C1"),cm_major:finiteInput(major,"Cm major"),cm_minor:finiteInput(minor,"Cm minor")};
        if(ratio<=0||Object.values(values).some(value=>value<=0))throw Error("C1, Cm factors and RATIO must be positive.");
        const settings={...options,torsion:Number(torsion.value),...values};
        if(beam.value==="3")delete settings.beam;
        else settings.beam=Number(beam.value);
        commit({cases,limit:ratio,options:settings});
      }catch(error){state(error.message);}
    };
    reset.onclick=()=>{try{commit(null);}catch(error){state(error.message);}};
    panel.append(apply,reset);box.append(panel);
  }
  function renderInspector() {
    const box = q("inspector");
    const model = store.getModel();
    const m = selectedKind === "members" ? findSpatialEntity(model, selectedId, "members")?.entity : null;
    if (!m) {
      inspectorMember = null;
      if (selectedId && renderWorkbenchEntityInspector(box, model, selectedId, {
        collection: selectedKind,
        getModel: () => store.getModel(),
        onCommit: (raw, reason) => {
          if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
          store.applyCanonicalEdit(raw, reason);
        },
        onStatus: state,
        onRelated: kind => {
          const key = { joint_ports: "joint-context-box", supports:"joint-context-box", foundations: "foundation-rebar-box", sleepers: "sleeper-box" }[kind];
          if (!key) return;
          const target = q(key);
          showHud(key);
        },
      })) {renderACIGroupInspector(box,model);return;}
      box.textContent = "No entity selected.";
      return;
    }
    if (inspectorMember && q("edit-sec") && q("inspector-member-title")) {
      // Same member-form schema for all members. Retarget it without replacing
      // large suggestion lists or creating new event handlers on each pick.
      q("inspector-member-title").textContent=m.id;
      q("inspector-member-ends").textContent=` (${m.ni_port} → ${m.nj_port})`;
      q("overlay-member-id").value=m.id;
      q("overlay-member-length").value=String(Math.hypot(m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m));
      q("edit-sec").value = m.section;
      q("edit-role").value = m.role;
      q("edit-rot").value = Number(m.rotation_deg || 0);
      REL_LABELS.forEach((label, i) => {
        const end = i < 3 ? m.releases_i : m.releases_j;
        q(`rel-${label}`).checked = Boolean(end?.[REL_IDX[i]]);
      });
      const list = box.querySelector("datalist");
      const names = getSections().slice(0, 120).map(section => section.name);
      if (!names.includes(m.section)) names.unshift(m.section);
      const wanted = names.slice(0, 120);
      if (list.options.length !== wanted.length || wanted.some((name, i) => list.options[i].value !== name)) {
        list.replaceChildren(...wanted.map(name => {
          const option = document.createElement("option");
          option.value = name;
          return option;
        }));
      }
      inspectorMember = m;
      renderD2BindingInspector(box,model,m);renderEc3MemberSettings(box,model,m);renderMemberTemperature(box,model,m);syncInspectorClauseHighlights();
      return;
    }
    inspectorMember = m;
    const secNames = getSections().slice(0, 120).map((s) => s.name);
    if (!secNames.includes(m.section)) secNames.unshift(m.section);
    box.innerHTML = `
      <div class="wb-overlay-model-reference"><label>Member ID (read only) <input data-wb="overlay-member-id" readonly value="${escapeHtml(m.id)}"></label><label>Centreline length (m; derived) <input data-wb="overlay-member-length" readonly value="${Math.hypot(m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m)}"></label></div>
      <div class="wb-tools" style="margin:.25rem 0">
        <strong data-wb="inspector-member-title">${escapeHtml(m.id)}</strong><span data-wb="inspector-member-ends"> (${escapeHtml(m.ni_port)} → ${escapeHtml(m.nj_port)})</span>
        <label>Section <input data-wb="edit-sec" list="wb-sec-list" value="${escapeHtml(m.section)}"></label>
        <button type="button" data-wb="insp-size-down" class="secondary" title="Next lighter section in family">Size ↓</button>
        <button type="button" data-wb="insp-size-up" class="secondary" title="Next heavier section in family">Size ↑</button>
        <datalist id="wb-sec-list">${secNames.slice(0, 120).map((s) => `<option value="${escapeHtml(s)}">`).join("")}</datalist>
        <label>Role <select data-wb="edit-role">${ROLES.map((r) => `<option${r === m.role ? " selected" : ""}>${r}</option>`).join("")}</select></label>
        <label>Rot° <input data-wb="edit-rot" type="number" step="5" value="${Number(m.rotation_deg || 0)}" style="width:64px"></label>
      </div>
      <div class="wb-tools" style="margin:.25rem 0">
        <span>End Releases:</span>
        ${REL_LABELS.map((lbl, idx) => {
          const endArr = idx < 3 ? m.releases_i : m.releases_j;
          const checked = endArr?.[REL_IDX[idx]] ? " checked" : "";
          return `<label class="check"><input type="checkbox" data-wb="rel-${lbl}"${checked}> ${lbl}</label>`;
        }).join("")}
        <button type="button" data-wb="assign-truss"${m.provenance?.analysis_member_kind==="TRUSS"?" disabled":""}>${m.provenance?.analysis_member_kind==="TRUSS"?"Axial truss":"Assign axial truss"}</button>
        <button type="button" data-wb="apply-edit">Apply Member Edit</button>
        <button type="button" data-wb="delete-selected" class="secondary">Delete Member</button>
      </div>`;

    const secInput=q("edit-sec");
    const secLabel=secInput?.closest("label");
    if(secLabel){const b=traceInputLabel("Trace section","MODEL","section");secLabel.after(b);}
    const lengthFields=ui("div");lengthFields.className="wb-entity-fields";
    const lengths=[['Le_x_m','Major-axis buckling length (m)'],['Le_y_m','Minor-axis buckling length (m)'],['L_ltb_m','Lateral-torsional buckling length (m)']];
    const lengthInputs=lengths.map(([key,label])=>{
      const input=inputField(lengthFields,label,{type:"number",value:m[key]??""});
      input.placeholder="Member span";input.step="any";input.setAttribute("aria-label",label);
      return [key,input];
    });
    box.append(lengthFields);
    renderD2BindingInspector(box,model,m);renderEc3MemberSettings(box,model,m);renderMemberTemperature(box,model,m);syncInspectorClauseHighlights();
    const inspectorTarget=()=>{
      if(selectedKind!=="members"||!inspectorMember||inspectorMember.id!==selectedId)throw Error("Select the current member first.");
      return inspectorMember.id;
    };
    q("insp-size-down").onclick = () => { try { stepMemberSize(-1, [inspectorTarget()]); } catch (e) { state(String(e.message || e)); } };
    q("insp-size-up").onclick = () => { try { stepMemberSize(1, [inspectorTarget()]); } catch (e) { state(String(e.message || e)); } };
    q("assign-truss").onclick=()=>{try{applyBatchRelease("truss",[inspectorTarget()]);}catch(e){state(e.message||String(e));}};
    q("apply-edit").onclick = () => {
      try {
        if (jsonEdited) throw Error("Apply or discard pending canonical JSON edits first.");
        const target=inspectorTarget(),current=store.getModel().members.find(member=>member.id===target);
        if(!current)throw Error("Member no longer exists.");
        const ri = [...(current.releases_i||[false,false,false,false,false,false])];
        const rj = [...(current.releases_j||[false,false,false,false,false,false])];
        for(const [idx,label] of REL_LABELS.entries())(idx<3?ri:rj)[REL_IDX[idx]]=q(`rel-${label}`).checked;
        if((ri[0]&&rj[0])||(ri[3]&&rj[3]))throw Error("Double axial/torsional release is prohibited");
        const rotation=q("edit-rot");
        if(rotation.validity.badInput||rotation.value.trim()===""||!Number.isFinite(Number(rotation.value)))throw Error("Enter a finite section rotation; blank is not zero.");
        const section=q("edit-sec").value.trim();if(!section)throw Error("Select a section explicitly.");
        const patch={section,role:q("edit-role").value,rotation_deg:Number(rotation.value),releases_i:ri,releases_j:rj};
        for(const [key,input] of lengthInputs){
          if(input.validity.badInput||input.value!==""&&(!Number.isFinite(Number(input.value))||Number(input.value)<=0)){
            throw Error("Enter positive effective lengths or leave them blank to use the member span.");
          }
          if(input.value!==""||current[key]!=null)patch[key]=input.value===""?null:Number(input.value);
        }
        const releaseChanged=JSON.stringify(ri)!==JSON.stringify(current.releases_i)||JSON.stringify(rj)!==JSON.stringify(current.releases_j);
        if(releaseChanged&&current.pinned){
          if(!window.confirm("This member is legacy axial-only. Convert to frame member with explicit end releases?")){state("Legacy axial-only member retained; no changes.");return;}
          patch.pinned=false;
        }
        if(Object.entries(patch).every(([key,value])=>JSON.stringify(value)===JSON.stringify(current[key]))) {state("No member changes.");return;}
        const model=store.getModel(),owner=memberPropertyOwner(model,current.id);
        let next=structuredClone(model);
        if(section!==current.section){
          const chosen=resolveCanvasSection(getSections(),next,section);
          if(chosen.customSection)next.custom_sections=[...(next.custom_sections??[]),chosen.customSection];
          const span=current.physical_span_id||current.id,ids=next.members.filter(x=>(x.physical_span_id||x.id)===span).map(x=>x.id);
          next=planSectionReassignment(next,{memberIds:ids,section:chosen.section,sections:canvasSectionRows(getSections(),next),sectionBinding:chosen.sectionBinding,instanceOverride:true}).model;
        }
        // A bending release on a frame is not the legacy axial-only preset.
        const edited=next.members.find(x=>x.id===current.id);
        Object.assign(edited,patch);markMemberPropertyOverride(next,current.id,owner);
        if(patch.pinned===false&&edited.provenance?.analysis_member_kind==="TRUSS")delete edited.provenance.analysis_member_kind;
        commitContext(next,"member_properties");state(owner&&!owner.detached?`Updated ${current.id}; explicit instance override persists across array rebuilds. Re-solve required.`:`Updated member ${current.id}; re-solve required.`);
      } catch (e) {
        state(String(e.message || e));
      }
    };
    q("delete-selected").onclick = () => {
      if (jsonEdited) { state("Apply or discard pending canonical JSON edits first."); return; }
      try{const target=inspectorTarget();store.deleteEntity(target);handleSelection(null);state(`Deleted member ${target}; re-solve required.`);}
      catch(e){state(String(e.message||e));}
    };
  }

  function renderCoverageSummary(payload) {
    const box = q("coverage-summary");
    if (!box) return;
    if (!payload) {
      box.textContent = "No analysis run yet.";
      return;
    }
    const r = payload.result || payload;
    const rows = [];
    const addRow = (title, text) => {
      const div = document.createElement("div");
      const b = document.createElement("strong");
      b.textContent = title + ": ";
      div.append(b, document.createTextNode(text));
      rows.push(div);
    };
    if (r.analysis_status) addRow("Overall screening", r.analysis_status + " — not design qualification");
    if (r.frame_analysis_status) addRow("Frame analysis status", r.frame_analysis_status);
    if (r.timoshenko_scope) {
      addRow("Analysis method", `${r.analysis_method} · ${r.timoshenko_scope.named_combinations} named cases`);
      addRow("Design handoff", r.timoshenko_scope.member_screening);
      const {area_sets:areas=[],area_set_count:count}=r.timoshenko_scope;
      if(areas.length){
        const details=document.createElement("details"), heading=document.createElement("summary");
        heading.textContent="Elastic shear areas in member local axes";
        details.append(heading);
        const list=document.createElement("ul");
        for(const row of areas){
          const li=document.createElement("li");
          const fmt=v=>Number((v*1e6).toPrecision(6));
          li.textContent=row.Ay_m2==null?`${row.section} · axial only`:
            `${row.section} · Ay ${fmt(row.Ay_m2)} mm² · Az ${fmt(row.Az_m2)} mm² · ${row.basis}`;
          list.append(li);
        }
        details.append(list);
        if(count>areas.length)details.append(document.createTextNode("The full result includes every member's shear area basis."));
        rows.push(details);
      }
    }
    const df=deflectionReceipt(r);addRow("Deflection check",df.status+" · "+(df.reason??""));
    if(r.environmental_assessment)addRow("Environmental scope",r.environmental_assessment.basis);
    const componentsStatus=r.component_design_status??r.component_design?.status;
    if (componentsStatus) addRow("Component screening status", componentsStatus);
    const eqEntries = Object.entries(r.equilibrium_by_combo || {});
    if (eqEntries.length) {
      const eq=equilibriumReceipt(r),fmtResidual=v=>v==null?"not evaluated":v.toExponential(2);
      addRow(r.p_delta_active ? "Displaced Frame Equilibrium" : "Frame Equilibrium",
        equilibriumStatusText(r)+`; evaluated max |dF|=${fmtResidual(eq.max_evaluated_force_norm_kn)} kN, |dM|=${fmtResidual(eq.max_evaluated_moment_norm_knm)} kNm`);
      if (r.p_delta_active) {
        const conv = Object.values(r.p_delta_convergence_by_combo || {});
        const tangentCount = conv.filter(v => v.tangent_stiffness_status === "VERIFIED_POSITIVE").length;
        const restrainedCount = conv.filter(v => v.tangent_stiffness_status === "NO_FREE_DOFS").length;
        const summary = [`${conv.filter(v => v.status === "CONVERGED").length}/${eqEntries.length} converged`];
        if (tangentCount) summary.push(`${tangentCount} positive tangents verified`);
        if (restrainedCount) summary.push(`${restrainedCount} fully restrained with no free DOFs`);
        summary.push("Physical balance checked separately");
        addRow("P-Delta algebraic convergence", conv.length ? summary.join(" · ") : "Not reported");
      }
    }
    if(r.material_stiffness_basis) addRow("Material stiffness basis",r.material_stiffness_basis.actual_E_mpa+" MPa · "+r.material_stiffness_basis.status+(r.material_stiffness_basis.matches_reference?" · matches reference":" · differs from reference"));
    if(r.load_case_coverage) addRow("Load case coverage",r.load_case_coverage.status+(r.load_case_coverage.omitted_from_all.length?" · omitted: "+r.load_case_coverage.omitted_from_all.join(", "):" · transport only, not code-complete"));
    if(r.deflection_status) addRow("Combined deflection screening",r.deflection_status+" · absolute movement "+Number(r.max_defl_mm).toFixed(3)+" mm; review physical spans");
    if (r.elastic_stability) {
      const ac = r.elastic_stability.alpha_cr;
      const st = r.elastic_stability;
      const stiffness = {NEGATIVE: "FAIL: negative stiffness", VERIFIED_POSITIVE: "verified positive", NOT_VERIFIED: "NOT VERIFIED"};
      const modal = {NOT_RUN: "not run", NOT_VERIFIED: "NOT VERIFIED (all combinations failed)",
        INCOMPLETE: "incomplete (one or more combinations failed)", COMPLETE: "complete"};
      const factorLabel = ac == null ? "N/A" : Number(ac).toFixed(3) + (st.coverage_complete === false ? " (evaluated combinations only)" : "");
      addRow("Stability & Method", `${r.p_delta_active ? "Second-Order P-Delta" : "Linear Elastic"}; alpha_cr=${factorLabel} (${st.status || "?"})`);
      addRow("Elastic stiffness", (stiffness[st.stiffness_status] || "not reported") + (st.message ? " — " + st.message : ""));
      addRow("Buckling modes", modal[st.modal_status] || "not reported");
      if (st.modal_status === "NOT_VERIFIED" || st.modal_status === "INCOMPLETE") {
        addRow("Unverified combinations", Object.entries(st.cases || {}).filter(([, v]) => v.modal_status === "NOT_VERIFIED")
          .map(([name, v]) => `${name}: ${v.message || "modal solve not verified"}`).join("; "));
      }
    }
    if (r.steel_design) {
      const sd = r.steel_design;
      const nMem = sd.member_count ?? Object.keys(sd.members || {}).length;
      const ur=sd.hard_resistance_failure_count?sd.hard_resistance_failure_count+" hard resistance failure(s); no comparable governing ratio":sd.max_ur==null||sd.status==="NOT_EVALUATED"||sd.status==="ERROR"?"not evaluated":Number(sd.max_ur).toFixed(3);
      addRow("Steel Members", `${sd.code_basis || ""} ${sd.grade || ""} — ${nMem} members, max UR=${ur} (${sd.status || "?"})`);
    }
    if (r.component_counts) {
      for (const [group, counts] of Object.entries(r.component_counts)) {
        if (Object.keys(counts).length) addRow(group, Object.entries(counts).map(([status,n]) => `${n} ${status}`).join("; "));
      }
    }
    const comp = r.component_design || {};
    const conns = Object.entries(comp.connections || {});
    if (comp.status) addRow("Component assessment", comp.status);
    if (conns.length) {
      const summary = conns.map(([id, c]) => {
        const scoped = c.compression_screen;
        const ur = scoped ? `compression UR=${Number(scoped.ur).toFixed(2)} only` :
          c.gov_ur != null ? `UR=${Number(c.gov_ur).toFixed(2)}` : "UR not assessed";
        return `${id} [${c.status}; ${ur}${c.reason ? "; "+c.reason : c.advisory ? "; "+c.advisory : ""}]`;
      }).join(" | ");
      addRow("Connections (Baseplates)", summary);
    }
    const joints=comp.joint_connections||r.joint_connection_summary;
    if(joints) {
      addRow("Internal connection coverage",joints.reason||joints.screened+"/"+joints.candidate_internal_member_ends+" member ends screened; "+joints.status);
      for(const c of joints.checks||[]) {
        const rows=Object.entries(c.cases||{}).map(([name,v])=>name+": "+v.status+" UR "+(v.ur==null?"not evaluated":Number(v.ur).toFixed(3))+"; joint balance "+(v.joint_balance?.status||"not evaluated")+(v.bearing?"; bearing "+v.bearing.status+" "+(v.bearing.parts||[]).map(p=>p.name+" "+p.status).join(", "):""));
        addRow(c.member_id+"/"+c.end,c.status+" · "+(c.bearing_basis_status==="RECONFIRM_REQUIRED"?"Bearing: reconfirm required. ":"")+(c.reason||rows.join(" | ")));
      }
    }
    const founds = Object.entries(comp.foundations || {});
    if (founds.length) {
      const summary = founds.map(([id, f]) => {
        const res = f.structural_design?.strip_force_residual_kn;
        const kind = f.foundation_type || f.code_basis || "pad";
        return `${id}[${kind}:${f.status}${res != null ? ` res=${Number(res).toExponential(1)}kN` : ""}]`;
      }).join("; ");
      addRow("Foundations", summary);
      for(const [id,f] of founds) {
        const a=f.control_line_audit;
        if(!a) continue;
        const lines=[];
        for(const [combo,entries] of Object.entries(a.cases||{})) {
          for(const [sid,r] of Object.entries(entries)) {
            if(!r.control_lines) continue;
            const face=r.control_lines[0],other=r.control_lines.slice(1).filter(x=>x.v_mean_mpa!=null);
            const peak=other.reduce((a,b)=>!a||b.v_mean_mpa>a.v_mean_mpa?b:a,null);
            const fmt=n=>n==null?"—":Number(n).toFixed(3);
            lines.push(combo+"/"+sid+": face "+fmt(face.v_mean_mpa)+" MPa; outer mean max "+fmt(peak?.v_mean_mpa)+" MPa; pedestal "+r.pedestal_base.status+"; "+r.status);
          }
        }
        addRow(id+" punching / pedestal",lines.join(" | ")||a.reason||a.status);
      }
    }
    const sleepers = Object.entries(comp.sleepers || {});
    if (sleepers.length) {
      const summary = sleepers.map(([id, s]) => `${id}[${s.sleeper_type || (s.basis || "").split(" ")[0] || "sleeper"}:${s.status}]`).join("; ");
      addRow("Sleepers", summary);
      for(const [id,s] of sleepers) {
        const parts=Object.entries(s.cases||{}).map(([name,c])=>{
          const ax=c.axial_path,tx=c.torsion_path;
          if(!ax||!tx) return name+": "+(c.reason||c.status);
          const fmt=r=>r.reactions ? r.reactions.map(n=>Number(n).toFixed(3)).join("/") : r.status;
          return name+": axial R1/R2 "+fmt(ax)+" kN; torque R1/R2 "+fmt(tx)+" kNm; transverse "+(c.lateral_restraint_basis||"not evaluated")+"; "+c.status;
        });
        addRow(id+" restraint demands",parts.join(" | "));
      }
    }
    if (!rows.length) {
      box.textContent = "Result received (inspect raw JSON below).";
    } else {
      box.replaceChildren(...rows);
    }
  }

  function storageState(message, offerExport = false) {
    q("storage-status").textContent = message;
    q("export-storage-recovery").hidden = !offerExport;
    state(message);
  }

  function exportWorkbenchModel(m) {
    const blob = new Blob([JSON.stringify(m, null, 2)], { type: "application/json" });
    const href = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = href;
    a.download = "workbench-v2.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(href), 2000);
  }

  let savedComparisonRows=[];
  function updateSavedComparison(){
    if(!savedComparisonRows.length)return;
    const exact=canonicalWorkbenchJSON(store.getModel());
    for(const {snapshot,label} of savedComparisonRows)label.textContent=snapshot===exact?(jsonEdited?"Exact canonical model; pending JSON edits not applied":"Exact current model"):"Different from current model";
  }
  async function refreshSavedWorkbenches() {
    const listBox = q("saved-list");
    const rows = await listWorkbenchesLocal();
    savedComparisonRows=[];
    const unavailable = rows.storage_scope === "temporary";
    const notice = unavailable ? "Browser storage unavailable. Any temporary drafts below disappear when this tab is closed; previously saved records may be inaccessible." : "";
    if (!rows.length) {
      listBox.textContent = notice || "No saved workbenches yet.";
      return;
    }
    listBox.replaceChildren();
    if (notice) {
      const warning = document.createElement("p"); warning.textContent=notice; listBox.append(warning);
    }
    listBox.append(...rows.map((r) => {
        const row = document.createElement("div");
        row.className = "saved-row";
        const span = document.createElement("span");
        const temporary = r.storage_scope === "temporary";
        span.textContent = `${r.meta?.revision_snapshot?r.project_id+" · separate revision":r.id} (${r.member_count} members, ${r.array_count} arrays)${temporary ? " · TEMPORARY / NOT SAVED" : " · IndexedDB"}`;
        const custody=document.createElement("div");custody.className="muted wb-saved-custody";
        custody.textContent="Revision "+(r.model?.revision??"not supplied")+" · "+(r.model?.code_basis??"code not supplied")+" · "+(r.model?.grade??"grade not supplied")+" · "+(r.updated_at??"time not supplied")+" · "+(r.meta?.snapshot_sha256?"SHA-256 "+r.meta.snapshot_sha256:"Legacy record / digest not recorded");
        const comparison=document.createElement("p");custody.append(comparison);savedComparisonRows.push({snapshot:canonicalWorkbenchJSON(r.model),label:comparison});
        const btns = document.createElement("div");
        btns.className = "actions";
        const loadBtn = document.createElement("button");
        loadBtn.type = "button";
        loadBtn.className = "secondary";
        loadBtn.dataset.wbLoadId = r.id;
        loadBtn.textContent = "Reopen";
        loadBtn.onclick = async () => {
          try {
            const token=replacement.begin();
            const rec = await loadWorkbenchLocal(r.id);
            if (!rec?.model) { storageState("Saved record not accessible; try again or open an exported JSON.", true); return; }
            if(rec.meta?.snapshot_sha256&&await workbenchSnapshotDigest(rec.model)!==rec.meta.snapshot_sha256)throw Error("Stored model digest did not verify");
            validateSavedBindings([...(rec.model.members||[]).map(x=>x.section),...(rec.model.sleepers||[]).map(x=>x.section)],rec.model.metadata?.published_section_bindings);
            if(!replacement.current(token))return;
            checkpoint();replacement.invalidate();store.replaceModel(rec.model, "load_local");
            q("result").textContent = "";
            const temp = rec.storage_scope === "temporary";
            storageState(temp ? `Reopened temporary workbench ${r.id} (NOT saved to IndexedDB). Export JSON to keep it.` : `Reopened workbench ${r.id} from IndexedDB; solve separately.`, temp);
          } catch (e) { storageState(`Reopen failed: ${e.message || e}. Current editor retained.`, true); }
        };
        const exportBtn = document.createElement("button");
        exportBtn.type = "button";
        exportBtn.className = "secondary";
        exportBtn.textContent = "Export JSON";
        // Export this retained snapshot rather than whichever model is open.
        exportBtn.onclick = () => exportWorkbenchModel(r.model);
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "secondary";
        delBtn.textContent = temporary ? "Discard temporary" : "Delete";
        delBtn.onclick = async () => {
          try { await deleteWorkbenchLocal(r.id); await refreshSavedWorkbenches(); }
          catch (e) { storageState(`Delete failed: ${e.message || e}`, true); }
        };
        btns.append(loadBtn, exportBtn, delBtn);
        row.append(span, custody, btns);
        return row;
      })
    );
    updateSavedComparison();
  }

  const readJsonField = () => {
    const raw = JSON.parse(q("json").value);
    const m = raw.model ?? raw;
    if (m.schema !== "steel-sections/workbench-v2") throw Error("Expected workbench-v2 model JSON");
    return m;
  };

  const jsonDetails = q("json").closest("details");
  let rawRepairPreview=null;
  function renderRawRepair(){
    const host=q("raw-repair-review");host.replaceChildren();rawRepairPreview=null;
    const original=store.getModel(),findings=inspectRawWorkbench(original);
    if(!findings.length)return;
    const heading=document.createElement("strong");heading.textContent="Raw input HOLD — explicitly resolve missing or invalid fields";host.append(heading);
    const list=document.createElement("ul");
    for(const item of findings.slice(0,30)){const row=document.createElement("li");row.textContent=item.path+": "+item.detail;list.append(row);}host.append(list);
    const note=document.createElement("p");note.textContent="Edit the JSON above using reviewed engineering values. No missing restraint, grade, code, unit, axis, action or factor is inferred.";host.append(note);
    const preview=document.createElement("button");preview.type="button";preview.textContent="Preview explicit raw input repair";const stage=document.createElement("div");host.append(preview,stage);
    preview.onclick=run(()=>{const proposed=readJsonField(),changes=previewRawRepair(original,proposed);rawRepairPreview={original,proposed};const tab=document.createElement("pre");tab.textContent=JSON.stringify(changes,null,2);
      const reason=document.createElement("input");reason.setAttribute("aria-label","Raw repair engineering reason");reason.placeholder="Engineering basis for corrected values";
      const confirm=document.createElement("input");confirm.type="checkbox";confirm.setAttribute("aria-label","Confirm reviewed raw input correction");const label=document.createElement("label");label.append(confirm," Confirm explicitly reviewed values");
      const apply=document.createElement("button");apply.type="button";apply.textContent="Apply reviewed input repair";
      apply.onclick=run(()=>{if(!rawRepairPreview||store.getModel()!==original||JSON.stringify(readJsonField())!==JSON.stringify(proposed))throw Error("Inputs changed; preview the correction again.");const next=applyRawRepair(original,proposed,{confirmed:confirm.checked,reason:reason.value});store.applyCanonicalEdit(next,"raw_input_repair");state("Reviewed raw input repair applied; solve separately.");});
      stage.replaceChildren(tab,reason,label,apply);
    });
  }
  let jsonDirty = false;
  let jsonEdited = false;
  function refreshWorkspaceState(){
    const model=store.getModel(),status=jsonEdited?"RAW DRAFT":(inspectRawWorkbench(model).length||model.metadata?.staad_import_draft||model.metadata?.uxml_geometry_draft||model.joint_ports?.some(p=>p.connection_kind==="uxml_unresolved"))?"INPUT HOLD":currentResult&&currentResultModel&&lastSolvedRevision===rev?"SOLVED":lastSolvedRevision!==null?"STALE":"UNSOLVED";
    const outcome=status==="SOLVED"?(workbenchResultBody(currentResult)?.analysis_status??"REVIEW"):null;
    const diagnostic=status==="SOLVED"&&loadCoverageNotice(workbenchResultBody(currentResult)?.load_case_coverage);
    projectStatus.textContent=status+(outcome?" · "+outcome:"")+(diagnostic?" · LOAD BASIS HOLD":"")+" · r"+(model.revision??"?");
    projectStatus.dataset.state=status;projectStatus.dataset.outcome=outcome??"";
    projectContext.title=q("project-basis").textContent+" · "+projectStatus.textContent+(diagnostic?" · "+diagnostic:"");
  }
  const syncJsonBox = (model) => {
    jsonEdited = false;
    renderRawRepair();refreshWorkspaceState();
    const n = model.members?.length || 0;
    if (n > 2000 && !jsonDetails?.open) {
      jsonDirty = true;
      return;
    }
    q("json").value = n > 1200 ? JSON.stringify(model) : JSON.stringify(model, null, 2);
    jsonDirty = false;
  };
  if (jsonDetails) {
    jsonDetails.addEventListener("toggle", () => {
      if (jsonDetails.open && jsonDirty) syncJsonBox(store.getModel());
    });
  }

  function refreshLoadCases(model){
    const selector=q("load-case"),prior=selector.value;
    const cases=actualActionCases(model);
    const wasEmpty=selector.options.length===1;
    selector.replaceChildren(new Option("Off",""),...cases.map(c=>new Option(c,c)));
    selector.value=cases.includes(prior)?prior:wasEmpty?(cases.includes("D")?"D":cases[0]||""):"";
    view.setLoadCase(selector.value,!!selector.value);
    if(secondaryEnabled)view2.setLoadCase(selector.value,!!selector.value);
  }
  q("load-case").onchange=()=>{view.setLoadCase(q("load-case").value,!!q("load-case").value);if(secondaryEnabled)view2.setLoadCase(q("load-case").value,!!q("load-case").value);};

  store.subscribe(({ model, reason, memberChange, canUndo, canRedo }) => {
    siteDraft=null;clearGeometryPreviews();
    rev++;
    invalidateShear("Model or analysis changed; refresh and run again.");
    if(activeHudKey==="shear-panel")refreshShearInputs();
    if(activeHudKey==="staad-panel")invalidateStaad("Model or analysis changed; preview again.");
    studyPanel?.markChanged();
    closeContextMenu();
    q("undo").disabled = !canUndo;
    q("redo").disabled = !canRedo;
    if (["undo","redo","move_array_station","load"].includes(reason)) {
      const d=model.array_defs.find(d=>d.id===q("arr-id").value.trim());
      if(d) {
        const axis={XY:2,YZ:0,XZ:1}[d.plane.toUpperCase()];
        q("arr-stations").value=model.array_instances.filter(i=>i.array_def_id===d.id).map(i=>i.station_xyz_m[axis]).sort((a,b)=>a-b).join(", ");
      }
    }
    syncJsonBox(model);
    renderSleeperRestraints(model);
    renderFoundationRebar(model);
    refreshJointList(model);
    if(q("joint-box").open)loadJointSelection();
    const method = String(model.metadata?.analysis_method ?? "linear").toLowerCase();
    q("method").value = ["p_delta_second_order","p-delta"].includes(method) ? "p_delta" : method;
    resetResult();
    const fresh = reason === "load" || reason === "convert" || reason === "load_local" || reason === "support_template_load" || reason==="new_blank_model";
    if(fresh){exactMemberEditor=null;pendingExactPick=null;lockedLoadMember=null;}
    clearDrawChoice();
    if(fresh||reason==="undo"||reason==="redo")setDrawStart(null);
    refreshDrawBrush();
    if(q("section-catalogue-box").open&&catalogueTable&&["undo","redo","load","load_local","aisc_benchmark_import","new_blank_model"].includes(reason))refreshSectionCatalogue();
    if (memberChange && view.applyMemberChange(model, memberChange)) {
      if (secondaryEnabled && !view2.applyMemberChange(model, memberChange)) view2.setModel(model);
    } else {
      view.setModel(model, !fresh);
      if (secondaryEnabled) view2.setModel(model, !fresh);
      if (fresh) {
        pendingStart = null;
        view.setPendingStart(null);
        view2.setPendingStart(null);
      }
      if (selectedId && (fresh || !view.hasEntity(selectedId, selectedKind))) {
        selectedId = null;
        selectedKind = null;
        selectedIds = [];
        jointContextSelection=null;
        q("entity-id").value = "";
        q("entity-kind").value = "";
        view.selectId(null);
        if (secondaryEnabled) view2.selectId(null);
      }
      populateSliceStations(model);
      renderArrayInstances(model);
    }
    refreshLoadCases(model);
    renderInspector();
    refreshContextEditors();
    if(activeHudKey==="support-templates-box")supportTemplatePanel.refresh();
  });

  const replacement=createLatestRequest(()=>[store.getModel(),q("json").value,rev]);
  const recovery=createRecovery();
  const recoveryButton=document.createElement("button");recoveryButton.type="button";recoveryButton.className="secondary";recoveryButton.textContent="Recover";recoveryButton.setAttribute("aria-label","Recover previous model");recoveryButton.title="Recover previous model and raw draft";recoveryButton.hidden=true;projectBar.append(recoveryButton);
  function checkpoint(){
    lockedLoadMember=null;
    recovery.save(store.getModel(),jsonEdited?q("json").value:null);
    recoveryButton.hidden=false;
  }
  recoveryButton.onclick=()=>{const prior=recovery.take();if(!prior)return;lockedLoadMember=null;replacement.invalidate();store.replaceModel(prior.model,"load");if(prior.raw!==null){q("json").value=prior.raw;q("json").oninput();}recoveryButton.hidden=true;state("Previous model recovered.");};
  const load = (m, msg = "Draft model loaded; solve separately.", options) => {
    validateSavedBindings([...(m.members||[]).map(x=>x.section),...(m.sleepers||[]).map(x=>x.section)],m.metadata?.published_section_bindings);
    checkpoint();replacement.invalidate();store.replaceModel(m, "load", options);
    state(msg);
  };
  const run = (fn) => async () => {
    try {
      await fn();
    } catch (e) {
      const msg = String(e.message || e);
      state(msg === "Cancelled by user" ? "Analysis cancelled; ready for edit or fresh solve." : msg);
    }
  };

  const resetResult = () => {
    steelHandover.invoke("invalidate");civilPanel.invoke("invalidate");
    currentResult = null;
    currentResultModel=null;
    q("result").textContent = "";
    q("show-raw").hidden = q("download-result").hidden = true;
    currentExchange.invoke("invalidatePreview");renderCoverageSummary(null);
    view.setAnalysisResult(null);view.setResultOverlay({mode:"off"});if(secondaryEnabled){view2.setAnalysisResult(null);view2.setResultOverlay({mode:"off"});}
    refreshResultExplorer();
    if(activeHudKey==="joint-context-box")renderJointCurrent();
    if(activeHudKey==="joint-box")refreshJointDemand();
    if(activeHudKey==="foundation-rebar-box")renderSiteVisual("foundation",siteChoice.foundation);
    if(activeHudKey==="sleeper-box")renderSiteVisual("sleeper",siteChoice.sleeper);
  };
  const clearAnalysis = () => {
    rev++;
    studyPanel?.markChanged();
    resetResult();refreshWorkspaceState();
  };
  async function saveHeatView(format){
    if(!currentResult||!currentResultModel||jsonEdited||lastSolvedRevision!==rev)throw Error("Solve the current model before exporting a utilization overlay.");
    const token=rev,receipt=currentResult,identity=receipt.input_sha256;
    const snapshot=view.getHeatExport();
    const source=heatExportSource(snapshot,store.getModel(),identity,rev);
    const blob=format==="png"?await heatExportPng(source):new Blob([source.source],{type:"image/svg+xml;charset=utf-8"});
    if(token!==rev||receipt!==currentResult||jsonEdited)throw Error("Result changed during export; no stale view delivered.");
    const link=document.createElement("a"),url=URL.createObjectURL(blob);
    link.href=url;link.download="SteelSections-utilization-"+identity.slice(0,8)+"."+format;
    link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    state("Current scoped utilization "+format.toUpperCase()+" exported with fixed legend and exact model identity.");
  }
  q("heat-svg").onclick=run(()=>saveHeatView("svg"));q("heat-png").onclick=run(()=>saveHeatView("png"));
  q("show-raw").onclick = () => {
    if (currentResult) q("result").textContent = JSON.stringify(currentResult,null,2);
    q("show-raw").hidden = true;
  };
  q("download-result").onclick = () => {
    if (!currentResult) return;
    const blob = currentResult.resultExport?.blob ?? new Blob([JSON.stringify(currentResult)],{type:"application/json"});
    const href=URL.createObjectURL(blob);
    const link=document.createElement("a");
    link.href=href;
    link.download="workbench-analysis.json";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(href),2000);
  };
  const canonicalSnapshot = () => {
    if (jsonEdited) {if(inspectRawWorkbench(store.getModel()).length)throw Error("Raw workbench input HOLD: preview and apply the reviewed raw input repair in Editable canonical model JSON.");store.applyCanonicalEdit(readJsonField());}
    const m=store.getModel();
    const names=[...(m.members||[]).map(x=>x.section),...(m.sleepers||[]).map(x=>x.section)];
    const old=m.metadata?.published_section_bindings;
    const published=publishedBindings(names,getSections(),old);
    if(!Object.keys(published).length&&!old)return m;
    const metadata={...m.metadata};
    if(Object.keys(published).length)metadata.published_section_bindings=published;
    else delete metadata.published_section_bindings;
    return {...m,metadata};
  };
  q("json").oninput = () => {
    siteDraft=null;clearGeometryPreviews();
    jsonEdited = true;
    invalidateShear("Canonical JSON draft changed; apply or discard before comparing.");
    refreshWorkspaceState();updateSavedComparison();
    clearAnalysis();
    state("Model edited; update view and re-solve.");
  };
  q("method").onchange = run(() => {
    const choice = q("method").value;
    const m = canonicalSnapshot();
    store.applyCanonicalEdit({ ...m, metadata: { ...m.metadata, analysis_method:choice } }, "method_edit");
    state("Analysis method changed; re-solve required.");
  });
  q("render").onclick = run(() => {
    canonicalSnapshot();
    state("Draft view updated.");
  });
  q("new-model").onclick = run(()=> {
    if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits before starting a blank model.");
    const old=store.getModel();
    const hasProjectData=["members","joint_ports","supports","foundations","sleepers","interface_loads","member_line_loads","array_defs","array_instances","custom_sections"].some(k=>(old[k]??[]).length)||Object.keys(old.design_opts??{}).length||Object.keys(old.load_cases??{}).length||old.load_combinations;
    if(hasProjectData&&!window.confirm("Start a blank model? Existing geometry, loads and project settings will be removed from this workspace. Export first if needed. Undo restores the complete previous snapshot."))return;
    lockedLoadMember=null;replacement.invalidate();store.resetModel({confirmed:true});
    handleSelection(null);showHud("create-member-box");
    state("Blank workbench. Create an exact member, then connect supports and loads.");
  });
  q("convert").onclick = run(async () => {
    const snapshot = getTemplate();
    const token = replacement.begin();
    state("Converting template…");
    await start();
    const m = await call("design", { payload: { ...snapshot, command: "convert_to_workbench_v2" } });
    if (replacement.current(token)) load(m);
  });
  q("example").onchange = run(async () => {
    const name = q("example").value;
    if (!name) return;
    const token=replacement.begin();
    state(`Loading prototype ${name}…`);
    const resp = await fetch(`../data/examples/${name}.json`);
    if (!resp.ok) throw new Error(`Failed to fetch example ${name} (HTTP ${resp.status})`);
    const raw = await resp.json();
    if(!replacement.current(token))return;
    load(raw.model ?? raw, name.startsWith("AUDIT_")?`Loaded engineering benchmark ${name}; test model, solve separately.`:name.startsWith("US_")?`Loaded US source benchmark ${name}; test model, solve separately.`:`Loaded industrial prototype ${name}; solve separately.`);
  });
  q("file").onchange = run(async () => {
    const input = q("file");
    const f = input.files[0];
    if (!f) return;
    const token=replacement.begin();
    try {
      const raw = JSON.parse(await f.text());
      if(!replacement.current(token))return;
      load(raw.model ?? raw);
      if (q("example")) q("example").value = "";
    } finally {
      // Clear after success or failure so an unchanged file can be selected again.
      input.value = "";
    }
  });
  q("solve").onclick = run(async () => {
    if(studyPanel?.isRunning())throw Error("Finish or cancel the H/L study before solving the current model.");
    if(workbenchSolving||shearBusy)throw Error("Current model solve is already running.");
    workbenchSolving=true;
    const solverSelect = q("solver-backend");
    const soilSelect = q("soil-backend");
    solverSelect.disabled = soilSelect.disabled = true;
    try{
    const m = canonicalSnapshot();
    assertRawWorkbench(m);
    const rustSelected = solverSelect.value === "rust";
    const rustSoilSelected = soilSelect.value === "rust";
    if (rustSelected && !m.members?.length) {
      throw Error("Rust frame analysis needs steel members. Use the soil selector for component-only review.");
    }
    if(m.metadata?.staad_import_draft)throw Error("STAAD import draft: use source elastic review; project design admission held.");
    if(m.metadata?.uxml_geometry_draft||m.joint_ports?.some(p=>p.connection_kind==="uxml_unresolved"))throw Error("UXML geometry draft: structural intent unresolved; review connections, supports, loads and material basis before analysis.");
    const windIssues=environmentalWindIssues(m,{requireCombinations:true});if(windIssues.length)throw Error(windIssues[0].detail);
    const bandIssues=bandedWindIssues(m,{requireCombinations:true});if(bandIssues.length)throw Error(bandIssues[0]);
    const seismicIssues=environmentalSeismicIssues(m,{requireCombinations:true});if(seismicIssues.length)throw Error(seismicIssues[0].detail);
    const externalIssues=externalTransferIssues(m,{requireCombinations:true});if(externalIssues.length)throw Error(externalIssues[0].detail);
    clearAnalysis();
    const token = rev;
    state("Analysing…");
    await start();
    const result = await call(
      "design",
      { payload: { command: m.members?.length ? "workbench_solve" : "workbench_component_screen", workbench: m,
                   diagram_member_ids:selectedKind==="members"&&selectedId?[selectedId]:[],
                   ...(rustSelected ? {solver_backend: "rust"} : {}),
                   ...(rustSoilSelected ? {soil_backend: "rust"} : {}) } },
      (phase) => { if (token === rev) state(phase); }
    );
    if (token !== rev) return;
    steelHandover.invoke("invalidate");civilPanel.invoke("invalidate");
    currentResult=result;
    currentResultModel=m;
    lastSolvedRevision=token;refreshWorkspaceState();
    const solvedBody=workbenchResultBody(result);
    view.setAnalysisResult(solvedBody);if(secondaryEnabled)view2.setAnalysisResult(solvedBody);
    if (result.resultExport) q("result").textContent = "Full verified results are available through Download full analysis JSON.";
    else q("show-raw").hidden = false; // keep engineering summary prominent; raw data is opt-in
    q("download-result").hidden = false;
    currentExchange.invoke("invalidatePreview");renderCoverageSummary(result);
    showHud("results-box");
    const soilReceipt = solvedBody?.soil_solver ?? result.soil_solver;
    const rustSoilUsed = Boolean(soilReceipt?.operations?.length);
    const frameLabel = result.solver?.backend === "rust" ? "Rust analysis returned. " : "";
    const soilLabel = rustSoilSelected ?
      (rustSoilUsed ? "Rust soil review returned. " : "Rust soil selected. No supported soil result returned. ") : "";
    state((frameLabel + soilLabel || "Analysis returned. ") +
      (loadCoverageNotice(solvedBody?.load_case_coverage) || "Review equilibrium, stability, and component coverage; not a design approval."));
    }finally{workbenchSolving=false;solverSelect.disabled=soilSelect.disabled=false;}
  });
  q("cancel").onclick = () => {
    studyPanel?.cancel({terminate:false});
    invalidateShear("Comparison cancelled.");
    clearAnalysis();
    cancel("Cancelled by user");
    state("Analysis cancelled; ready for edit or fresh solve.");
  };
  // Separate opt-in comparison; never replaces currentResult or canonical model.
  function invalidateShear(message="Run comparison again."){
    shearReceipt=null;shearEpoch++;
    q("shear-download").disabled=q("shear-std").disabled=q("shear-staad-map").disabled=true;q("shear-summary").textContent="";
    q("modal-mode-label").hidden=true;q("modal-mode").replaceChildren();
    q("modal-peak-panel").hidden=true;q("modal-support-peak").replaceChildren();q("modal-member-peak").replaceChildren();q("modal-support-result").textContent="";q("modal-member-result").textContent="";
    q("shear-node").replaceChildren(new Option("Select result joint",""));
    q("shear-node-result").textContent="";q("shear-status").textContent=message;
  }
  function refreshShearInputs(){
    const m=store.getModel(), combo=q("shear-combination"), sameRevision=shearInputRev===rev, prior=sameRevision?combo.value:"";
    if(!sameRevision){q("offset-law").value="";q("shear-aisc").checked=false;q("modal-steel").checked=false;q("modal-masses").value="{}";q("modal-station-masses").value="[]";q("modal-formulation").value="timoshenko";q("modal-source").value="";q("modal-spectra").value="{}";q("modal-damping").value="";}
    shearInputRev=rev;
    const lawParent=q("offset-law-rows"),priorLaws=new Map(Array.from(lawParent.querySelectorAll("select")).map(v=>[v.dataset.loadId,v.value]));
    lawParent.replaceChildren();
    for(const ld of (m.interface_loads||[]).filter(ld=>ld.action_reference==="interface"&&(ld.eccentricity_xyz_m||[]).some(Boolean))){
      const l=document.createElement("label"),sel=document.createElement("select");l.textContent=(ld.label||ld.id)+" · "+ld.id+" ";
      sel.dataset.loadId=ld.id;sel.replaceChildren(new Option("Use global hypothesis",""),new Option("Material arm rotates","rotating_material_arm"),new Option("Fixed global wrench","fixed_global_wrench"));
      sel.value=sameRevision?(priorLaws.get(ld.id)||""):"";sel.addEventListener("change",()=>invalidateShear("Interface load law changed; run again."));
      l.append(sel);lawParent.append(l);
    }
    const names=Object.keys({...m.load_combinations?.ULS,...m.load_combinations?.SLS});
    combo.replaceChildren(new Option("Select explicit combination",""),...names.map(n=>new Option(n,n)));
    if(names.includes(prior))combo.value=prior;
    const parent=q("shear-area-rows"), old=new Map(Array.from(parent.querySelectorAll("[data-shear-section]")).map(row=>[row.dataset.shearSection,
      Array.from(row.querySelectorAll("input"),v=>v.value)]));
    parent.replaceChildren();
    const sections=Array.from(new Set((m.members||[]).map(v=>v.section))).sort();
    if(!sameRevision)q("shear-manual").open=sections.some(n=>!isAiscReference(n));
    for(const name of sections){
      const row=document.createElement("fieldset");row.dataset.shearSection=name;
      const title=document.createElement("legend");title.textContent=name;row.append(title);
      for(const [idx,label] of ["Major-plane effective area (mm²)","Minor-plane effective area (mm²)","Source / reviewed basis"].entries()){
        const l=document.createElement("label");l.textContent=label+" ";
        const inp=document.createElement("input");inp.type=idx===2?"text":"number";
        if(idx<2){inp.min="0";inp.step="any";}
        const saved=m.design_opts?.timoshenko_shear_areas?.[name];
        inp.value=sameRevision?(old.get(name)?.[idx]||""):(saved?.[["major_mm2","minor_mm2","source"][idx]]??"");
        inp.addEventListener("input",()=>invalidateShear("Effective area changed; run again."));l.append(inp);row.append(l);
      } parent.append(row);
    }
    if(!sameRevision&&q("shear-method").value==="modal_spectrum_3d")q("shear-method").onchange();
    invalidateShear(names.length?"Select a named combination and source area basis.":"Create explicit ULS/SLS combinations first.");
  }
  function shearOptions(){
    const rows={};
    for(const row of q("shear-area-rows").querySelectorAll("[data-shear-section]")){
      const [major,minor,source]=Array.from(row.querySelectorAll("input"),v=>v.value);
      if(major||minor||source)Object.defineProperty(rows,row.dataset.shearSection,{value:{
        major_mm2:major===""?null:Number(major),minor_mm2:minor===""?null:Number(minor),source},enumerable:true});
    }
    const method=q("shear-method").value,eb=["corotational_eb","corotational_eb_3d","corotational_eb_joints_3d","corotational_eb_pins_3d","spatial_stability_preflight"].includes(method)||(method==="modal_spectrum_3d"&&q("modal-formulation").value==="euler_bernoulli");
    const opts={method,combination:q("shear-combination").value,
      subdivisions:Number(q("shear-subdivisions").value),use_aisc_gross_web:!eb&&q("shear-aisc").checked,shear_areas:eb?{}:rows};
    if(["corotational_eb_joints_3d","corotational_eb_pins_3d","spatial_stability_preflight"].includes(method)){
      if(q("offset-law").value)opts.interface_offset_law=q("offset-law").value;
      const entries=Array.from(q("offset-law-rows").querySelectorAll("select")).filter(v=>v.value).map(v=>[v.dataset.loadId,v.value]);
      if(entries.length)opts.interface_offset_laws=Object.fromEntries(entries);
    }
    if(opts.method==="modal_spectrum_3d")opts.modal={formulation:q("modal-formulation").value,member_station_masses:JSON.parse(q("modal-station-masses").value),include_steel_mass:q("modal-steel").checked,additional_masses:JSON.parse(q("modal-masses").value),source:q("modal-source").value,mode_count:Number(q("modal-count").value),participation_target:Number(q("modal-target").value),spectra:JSON.parse(q("modal-spectra").value),damping_ratio:q("modal-damping").value===""?null:Number(q("modal-damping").value),modal_combination:q("modal-combine").value,directional_combination:q("modal-direction").value};
    return opts;
  }
  q("save-shear-areas").onclick=run(()=>{
    const model=canonicalSnapshot();
    const areas={};
    for (const row of q("shear-area-rows").querySelectorAll("[data-shear-section]")) {
      const [major,minor,source]=Array.from(row.querySelectorAll("input"),input=>input.value.trim());
      if (!major&&!minor&&!source) continue;
      if (![major,minor].every(value=>Number.isFinite(Number(value))&&Number(value)>0)||!source) {
        throw Error("Enter both positive shear areas and their source for "+row.dataset.shearSection+".");
      }
      Object.defineProperty(areas,row.dataset.shearSection,
        {value:{major_mm2:Number(major),minor_mm2:Number(minor),source},enumerable:true});
    }
    store.applyCanonicalEdit({...model,design_opts:{...model.design_opts,timoshenko_shear_areas:areas}},"shear_areas_edit");
    state("Saved elastic shear areas to this Workbench model.");
  });
  q("shear-refresh").onclick=()=>refreshShearInputs();
  q("shear-method").onchange=()=>{
    const method=q("shear-method").value,eb=["corotational_eb","corotational_eb_3d","corotational_eb_joints_3d","corotational_eb_pins_3d","spatial_stability_preflight"].includes(method)||(method==="modal_spectrum_3d"&&q("modal-formulation").value==="euler_bernoulli");
    q("offset-law-overrides").hidden=q("offset-law-label").hidden=!["corotational_eb_joints_3d","corotational_eb_pins_3d","spatial_stability_preflight"].includes(method);
    q("modal-options").hidden=method!=="modal_spectrum_3d";
    q("shear-aisc-label").hidden=q("shear-manual").hidden=eb;
    q("shear-area-note").textContent=method==="modal_spectrum_3d"&&eb?"Explicit Euler-Bernoulli modal hypothesis: no inferred shear areas; no shear deformation.":method==="spatial_stability_preflight"?"Review-only initial eigenvalue diagnostic. Compare rotating-arm tangent against axial-only sensitivity; neither a solved displacement nor a design resistance. Foundation/sleeper domains are unsupported.":eb?(method==="corotational_eb_pins_3d"?"Spatial EB pin review: local MY then MZ ordered finite rotations; spherical independent member directors; legacy pinned override spherical i / biaxial j (beam, not pure truss). Retain physical torsional restraint; unresolved mechanisms held.":method==="corotational_eb_joints_3d"?"Spatial EB hinge/spring review: one explicit rotational release per end, bilateral global rotation-vector spring energy (kNm/rad); no inferred shear, multi-axis/pinned or directional spring qualification.":method==="corotational_eb_3d"?"Spatial Euler–Bernoulli: shear deformation omitted; rigid joints, reviewed rotating interface offsets and bilateral translational springs. No release, rotational spring or design qualification.":"Euler–Bernoulli hypothesis: shear deformation omitted. Elastic plane-frame comparison only, not AISC DAM."):"Supply effective areas in mm² with a source. No missing area is guessed.";
    const restrict=method==="corotational_3d"||method==="modal_spectrum_3d";
    const mesh=q("shear-subdivisions");
    for(const option of mesh.options)if(option.value==="16"){option.disabled=restrict;option.hidden=restrict;}
    if(restrict&&mesh.value==="16")mesh.value="8";
    invalidateShear("Options changed; run again.");
  };
  q("modal-formulation").onchange=()=>q("shear-method").onchange();
  for(const k of ["offset-law","shear-combination","shear-subdivisions","shear-aisc","modal-steel","modal-combine","modal-direction"])q(k).onchange=()=>invalidateShear("Options changed; run again.");
  for(const k of ["modal-masses","modal-station-masses","modal-source","modal-spectra","modal-count","modal-target","modal-damping"])q(k).oninput=()=>invalidateShear("Modal input changed; run again.");
  q("shear-run").onclick=run(async()=>{
    if(shearBusy||workbenchSolving||studyPanel?.isRunning()||staadBusy)throw Error("Finish the other analysis/export first.");
    if(jsonEdited)throw Error("Apply or discard pending JSON edits before comparison.");
    const m=canonicalSnapshot();assertRawWorkbench(m);
    const token=rev,options=shearOptions(),config=JSON.stringify(options);
    if(!options.combination)throw Error("Select an explicit named combination.");
    invalidateShear("Running candidate comparison…");
    const epoch=shearEpoch;shearBusy=true;
    try{
      await start();
      const reply=await call("design",{payload:{command:options.method==="spatial_stability_preflight"?"workbench_spatial_stability_preflight":"workbench_shear_frame",workbench:m,options}},phase=>{
        if(token===rev)q("shear-status").textContent=phase;
      });
      if(token!==rev||epoch!==shearEpoch||config!==JSON.stringify(shearOptions())||jsonEdited){invalidateShear("Model or options changed; run again.");return;}
      if(reply.schema==="steel-sections/spatial-stability-preflight/v1"&&!reply.solved&&!reply.engineering_qualified){
        shearReceipt={reply,token,config,model:m};
        q("shear-status").textContent=reply.status+" · INITIAL STABILITY PREFLIGHT · not solved · legacy unchanged";
        const fmt=v=>v.elastic_load_factor?.toFixed(6)??v.status;
        q("shear-summary").textContent=[reply.basis,
          "Selected load-law factor: "+fmt(reply.initial_screen),
          "Axial-only tangent sensitivity: "+fmt(reply.axial_only_diagnostic),
          "Rotating interface loads: "+(reply.rotating_offset_load_ids.join(", ")||"none"),
          ...(reply.interface_offset_load_laws||[]).map(v=>v.load_id+": "+v.law+" ("+v.selection+")"),
          "Mesh: "+reply.mesh.nodes+" nodes · "+reply.mesh.elements+" elements",
          "Input SHA-256: "+reply.input_sha256,"Analysis options SHA-256: "+reply.analysis_input_sha256].join("\n");
        q("shear-download").disabled=false;
        state("Initial stability diagnostic returned. No displacement or design result.");return;
      }
      if(reply.schema==="steel-sections/modal-spectrum-candidate/v1"&&reply.status==="REVIEW_ONLY"){
        shearReceipt={reply,token,config,model:m};
        q("shear-status").textContent="REVIEW ONLY · "+reply.spectrum_qualification+" · "+reply.modes.length+" modes · legacy unchanged";
        q("shear-summary").textContent=[reply.scope,"Total mass: "+reply.mass.total_kg.toFixed(3)+" kg · mesh "+reply.mass.mesh_nodes,
          ...(reply.mass.station_mass_records||[]).map(r=>r.id+" · "+r.member_id+" @ "+(100*r.station_ratio).toFixed(3)+"% = "+r.mass_kg.toFixed(3)+" kg · "+r.source),
          ...(reply.mode_selection?["Requested "+reply.mode_selection.requested_count+" / retained "+reply.mode_selection.retained_count+" of "+reply.mode_selection.available_count+" modes; complete cutoff cluster: "+(reply.mode_selection.cutoff_complete?"YES":"HOLD - increase requested modes to retain the full repeated cluster"),...reply.mode_selection.clusters.filter(c=>c.retained_count>0).map(c=>"Repeated modes "+c.first_mode+"-"+c.last_mode+"; retained "+c.retained_count+"; "+(c.cutoff_splits_cluster?"spectral peaks withheld":"complete cluster")),reply.mode_selection.basis]:[]),
          ...reply.modes.map(m=>"Mode "+m.number+" · "+m.frequency_hz.toFixed(5)+" Hz · T "+m.period_s.toFixed(5)+" s"),
          ...Object.entries(reply.participation).map(([axis,v])=>axis+" participation "+(v.cumulative_fraction===null?"N/A":(100*v.cumulative_fraction).toFixed(2)+"%")+" · "+v.status),
          ...Object.entries(reply.spectrum_directions).map(([axis,v])=>axis+" "+(v.peak_qualification==="DIAGNOSTIC_ONLY_BASIS_DEPENDENT_SRSS"?"DIAGNOSTIC ":"")+"unsigned base shear "+v.base_shear_peak_kn.toFixed(5)+" kN · per-mode equilibrium |ΔF|max "+Number(v.modal_force_balance_max_kn).toExponential(2)+" kN, |ΔM|max "+Number(v.modal_moment_balance_max_knm).toExponential(2)+" kN·m"),
          "Input SHA-256: "+reply.input_sha256,...(reply.analysis_input_sha256?["Model + comparison options SHA-256: "+reply.analysis_input_sha256]:[])].join("\n");
        q("modal-mode-label").hidden=false;
        q("modal-mode").replaceChildren(...reply.modes.map(m=>new Option("Mode "+m.number,String(m.number))));
        q("shear-node").replaceChildren(...Object.keys(reply.modes[0].node_shape_mass_normalized).map(n=>new Option(n,n)));
        q("shear-node").onchange();q("shear-download").disabled=false;
        const peak=reply.directional_peak||{},sp=peak.support_peak_kn_knm||{},mp=peak.member_end_peak_local_kn_knm||{};
        q("modal-peak-panel").hidden=!Object.keys(sp).length&&!Object.keys(mp).length;
        q("modal-support-peak").replaceChildren(...Object.keys(sp).map(n=>new Option(n,n)));q("modal-member-peak").replaceChildren(...Object.keys(mp).map(n=>new Option(n,n)));
        q("modal-support-peak").onchange();q("modal-member-peak").onchange();
        state("Modal/spectrum comparison returned. Legacy analysis unchanged.");return;
      }
      if(!["steel-sections/shear-frame-candidate/v1","steel-sections/shear-frame-candidate/v2"].includes(reply.schema)||reply.status!=="REVIEW_ONLY")throw Error("Invalid comparison response");
      shearReceipt={reply,token,config,model:m};
      const ds=Object.entries(reply.node_displacements_m_rad),spatial=reply.schema.endsWith("/v2"),n=spatial?3:2;
      ds.sort((a,b)=>Math.hypot(...b[1].slice(0,n))-Math.hypot(...a[1].slice(0,n)));
      const vmax=ds[0];
      const meshPeak=reply.convergence.mesh_displacement_peak;
      q("shear-status").textContent="REVIEW ONLY · physical equilibrium "+reply.equilibrium.status+" · "+(meshPeak?"max mesh translation "+meshPeak.max_mm.toFixed(3):"max translation "+(Math.hypot(...vmax[1].slice(0,n))*1000).toFixed(3))+" mm · legacy analysis unchanged";
      q("shear-summary").textContent=[reply.scope,reply.method+" · "+reply.convergence.status,
        ...(reply.interface_offset_load_laws||[]).map(v=>v.load_id+": "+v.law+" ("+v.selection+")"),
        "Largest "+(meshPeak?"original joint ":"")+"translation: "+(Math.hypot(...vmax[1].slice(0,n))*1000).toFixed(5)+" mm · joint "+vmax[0],
        ...(meshPeak?["Largest mesh-node translation: "+meshPeak.max_mm.toFixed(5)+" mm · "+meshPeak.member_stations.map(v=>v.member_id+" @ "+(100*v.station_ratio).toFixed(3)+"%").join("; ")+" · nodal mesh only, not a continuous recovered peak"]:[]),
        "Signed equilibrium residual "+(spatial?"FX, FY, FZ, MX, MY, MZ: ":"FX, FY, MZ: ")+(spatial?reply.equilibrium.residual_fx_fy_fz_mx_my_mz:reply.equilibrium.residual_fx_fy_mz).map(v=>v.toExponential(4)).join(", "),
        "Basis: "+reply.equilibrium.basis,
        ...(reply.convergence.hinge_witness?["Physical released-axis moments: "+reply.convergence.hinge_witness.filter(h=>h.status==="PASS").length+"/"+reply.convergence.hinge_witness.length+" PASS",...reply.convergence.hinge_witness.map(h=>h.member_id+" "+h.end+": "+(h.joint_law?h.joint_law+" · "+h.coordinate_basis+" "+h.coordinate_rad.toFixed(6):h.relative_angle_rad.toFixed(6))+" rad · released-axis M "+h.released_axis_moment_knm.toExponential(3)+" kNm")]:[]),
        ...(reply.convergence.support_spring_witness?["Support springs: "+reply.convergence.support_spring_witness.length+" explicit bilateral energy-law receipts",...reply.convergence.support_spring_witness.map(h=>h.support_id+": physical spring moment "+h.spatial_reaction_kn_knm.slice(3).map(v=>v.toFixed(5)).join(", ")+" kNm")]:[]),
        ...(reply.engineering_status?["Service displacement check: "+reply.engineering_status.deflection.status+" (comparison only; no qualified continuous service-limit assessment)"]:[]),
        "Tolerances: "+(spatial?reply.equilibrium.tolerance_fx_fy_fz_mx_my_mz:reply.equilibrium.tolerance_fx_fy_mz).map(v=>v.toExponential(4)).join(", "),
        ...(reply.convergence.mesh_nodes?["Mesh: "+reply.convergence.mesh_nodes+" nodes · "+reply.convergence.mesh_elements+" elements"]:[]),
        ...(reply.convergence.linearized_buckling_screen?["Linearized buckling screen: "+reply.convergence.linearized_buckling_screen.status+" · "+(reply.convergence.linearized_buckling_screen.elastic_load_factor?.toFixed(4)??"n/a")]:[]),
        ...(spatial?["STAAD comparison: "+(reply.staad_comparison?.mapping?.status||reply.staad_comparison?.reason||"Unavailable"),"Inactive unloaded rotation gauges: "+reply.convergence.inactive_unloaded_rotation_gauges.length]:[]),
        "Input SHA-256: "+reply.input_sha256,...(reply.analysis_input_sha256?["Model + comparison options SHA-256: "+reply.analysis_input_sha256]:[])].join("\n");
      q("shear-node").replaceChildren(...Object.keys(reply.node_displacements_m_rad).map(n=>new Option(n,n)));
      q("shear-node").value=vmax[0];q("shear-node").onchange();
      q("shear-download").disabled=false;
      q("shear-std").disabled=q("shear-staad-map").disabled=!reply.staad_comparison?.std_text;
      state("Shear-flexible comparison returned. Legacy analysis unchanged.");
    }catch(e){
      const lines=String(e.message||e).trim().split(/\r?\n/);
      const msg=lines.reverse().find(line=>line.includes("ValueError:"))?.split("ValueError:").at(-1)?.trim()||lines[0];
      invalidateShear(msg);state("Shear comparison held: "+msg);
    }finally{shearBusy=false;}
  });
  q("shear-node").onchange=()=>{
    if(!shearReceipt)return;
    const r=shearReceipt.reply,n=q("shear-node").value;
    if(r.schema==="steel-sections/modal-spectrum-candidate/v1"){
      const mode=r.modes.find(m=>String(m.number)===q("modal-mode").value)||r.modes[0];
      const v=mode.node_shape_mass_normalized[n];
      const peak=r.directional_peak?.node_peak_m_rad?.[n];
      q("shear-node-result").textContent="Normalized mode shape: "+v.map(x=>x.toExponential(5)).join(", ")+(peak?"\nUnsigned combined peak m/rad: "+peak.map(x=>x.toExponential(5)).join(", "):"");
      return;
    }
    if(r.schema==="steel-sections/spatial-stability-preflight/v1"){q("shear-node-result").textContent="No solved displacement.";return;}
    const v=r.node_displacements_m_rad[n];
    q("shear-node-result").textContent=v?(v.length===6?["UX","UY","UZ"].map((s,i)=>s+" "+(v[i]*1000).toFixed(6)+" mm").join(" · ")+" · "+["RX","RY","RZ"].map((s,i)=>s+" "+v[i+3].toExponential(7)+" rad").join(" · "):"UX "+(v[0]*1000).toFixed(6)+" mm · UY "+(v[1]*1000).toFixed(6)+" mm · RZ "+v[2].toExponential(7)+" rad"):"";
    if(r.node_rotation_status?.[n]?.status==="CHART_ONLY")q("shear-node-result").textContent+=" · Joint rotation chart only (not a physical director); use member-end receipt.";
  };
  q("modal-mode").onchange=()=>q("shear-node").onchange();
  const peakLabels=["Fx","Fy","Fz","Mx","My","Mz"];
  const fmtPeak=(v)=>v?peakLabels.map((k,i)=>k+" "+v[i].toPrecision(6)+(i<3?" kN":" kNm")).join(" · "):"";
  q("modal-support-peak").onchange=()=>{const v=shearReceipt?.reply?.directional_peak?.support_peak_kn_knm?.[q("modal-support-peak").value];q("modal-support-result").textContent=fmtPeak(v);};
  q("modal-member-peak").onchange=()=>{const v=shearReceipt?.reply?.directional_peak?.member_end_peak_local_kn_knm?.[q("modal-member-peak").value];q("modal-member-result").textContent=v?"Local end i: "+fmtPeak(v.slice(0,6))+"\nLocal end j: "+fmtPeak(v.slice(6)):"";};
  q("shear-download").onclick=()=>{
    if(!shearReceipt||shearReceipt.token!==rev||jsonEdited||shearReceipt.config!==JSON.stringify(shearOptions())){invalidateShear("Stale comparison; run again.");return;}
    staadDownload(new Blob([JSON.stringify(shearReceipt.reply,null,2)],{type:"application/json"}),"SteelSections-shear-frame-comparison.json");
  };
  function currentShearStaad(){
    if(!shearReceipt||shearReceipt.token!==rev||jsonEdited||shearReceipt.config!==JSON.stringify(shearOptions())){invalidateShear("Stale comparison; run again.");return null;}
    return shearReceipt.reply.staad_comparison;
  }
  q("shear-std").onclick=()=>{const r=currentShearStaad();if(r?.std_text)staadDownload(new Blob([r.std_text],{type:"text/plain"}),"SteelSections-shear-enabled.std");};
  q("shear-staad-map").onclick=()=>{const r=currentShearStaad();if(r?.mapping)staadDownload(new Blob([JSON.stringify(r.mapping,null,2)],{type:"application/json"}),"SteelSections-shear-STAAD-map.json");};
  // Independent STAAD input exporter: preview never applies model edits or changes solver defaults.
  let staadPreview=null,staadBusy=false,staadReturnHud="results-box";
  function invalidateStaad(message="Preview required."){
    staadPreview=null;q("staad-downloads").hidden=true;q("staad-ack").checked=false;
    q("staad-download").disabled=q("staad-map").disabled=q("staad-results").disabled=true;
    q("staad-review").textContent=q("staad-text").textContent="";q("staad-status").textContent=message;
  }
  function staadConfig(){
    return {scope:q("staad-scope").value,source_method:q("staad-method").value,
      unilateral:q("staad-springs").value,precision:q("staad-precision").value,print_results:q("staad-print").checked};
  }
  function staadCurrent(){
    if(!staadPreview||staadPreview.token!==rev||jsonEdited||JSON.stringify(staadConfig())!==staadPreview.config){
      invalidateStaad("Model or options changed; preview again.");return false;
    }
    return true;
  }
  function staadDownload(blob,name){
    const href=URL.createObjectURL(blob),a=document.createElement("a");a.href=href;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(href),2000);
  }
  function matchingResult(){
    return !!(staadPreview?.reply.mapping.reconciliation.comparison_eligible&&currentResult&&currentResultModel&&lastSolvedRevision===rev&&currentResult.input_sha256===staadPreview.reply.mapping.source_input_sha256);
  }
  function refreshStaadButtons(){
    const allowed=!!staadPreview&&q("staad-ack").checked;
    q("staad-download").disabled=q("staad-map").disabled=!allowed;
    q("staad-results").disabled=!allowed||!matchingResult();
  }
  mountStaadImport(host,{trigger:q("staad-import-open"),getModel:()=>store.getModel(),
    benchmark:async(case_id)=>{if(jsonEdited||workbenchSolving||shearBusy||studyPanel?.isRunning()||staadBusy)throw Error("Finish current edits or analysis before benchmark preview.");await start();return call("design",{payload:{command:"workbench_staad_import_benchmark",case_id}});},
    preview:async(source_text,basis,progress)=>{if(jsonEdited||workbenchSolving||shearBusy||studyPanel?.isRunning()||staadBusy)throw Error("Finish current edits or analysis before preview.");await start();return call("design",{payload:{command:"workbench_staad_import_preview",source_text,basis}},progress);},
    solve:async(source_text,source_sha256,progress)=>{if(workbenchSolving||shearBusy||studyPanel?.isRunning()||staadBusy)throw Error("Finish current analysis first.");await start();return call("design",{payload:{command:"workbench_staad_import_solve",source_text,source_sha256}},progress);},
    rebuild:async(source_text,source_sha256)=>{if(jsonEdited||workbenchSolving||shearBusy||studyPanel?.isRunning()||staadBusy)throw Error("Finish current edits or analysis before rebuilding.");await start();return call("design",{payload:{command:"workbench_staad_rebuild",source_text,source_sha256}});},
    onRebuild:model=>{if(jsonEdited)throw Error("Apply or discard pending JSON edits first.");assertRawWorkbench(model);load(model,"Editable EC3 assembly built. Review settings and select Solve.",{undoable:true});},
    onApply:model=>{if(jsonEdited)throw Error("Apply or discard pending JSON edits first.");assertRawWorkbench(model);load(model,"STAAD source draft imported; design analysis held.",{undoable:true});}});
  q("staad-open").onclick=()=>{if(activeHudKey!=="staad-panel")staadReturnHud=activeHudKey;showHud("staad-panel");invalidateStaad();};
  q("staad-close").onclick=()=>{invalidateStaad();showHud(staadReturnHud);};
  for(const name of ["staad-scope","staad-method","staad-springs","staad-precision","staad-print"])
    q(name).onchange=()=>invalidateStaad("Options changed; preview again.");
  q("staad-ack").onchange=()=>{if(staadCurrent())refreshStaadButtons();};
  q("staad-preview").onclick=run(async()=>{
    if(staadBusy||workbenchSolving||shearBusy||studyPanel?.isRunning())throw Error("Finish the current analysis or study before requesting a STAAD export.");
    if(jsonEdited)throw Error("Apply or discard pending JSON edits before export preview.");
    invalidateStaad("Preparing analytical input…");staadBusy=true;
    const token=rev,options=staadConfig(),config=JSON.stringify(options);
    try{
      const m=canonicalSnapshot();assertRawWorkbench(m);
      await start();
      const reply=await call("design",{payload:{command:"workbench_staad_export",workbench:m,options}},phase=>{
        if(token===rev)q("staad-status").textContent=phase;
      });
      if(token!==rev||config!==JSON.stringify(staadConfig())||activeHudKey!=="staad-panel"){invalidateStaad("Model or export options changed; preview again.");return;}
      if(reply?.schema!=="steel-sections/staad-frame-export/v1"||typeof reply.std_text!=="string"||!reply.mapping)throw Error("Invalid STAAD export response.");
      // Verify the emitted bytes before enabling download. Result JSON is a
      // separate existing actual solve artifact bound to the identical hash.
      const bytes=new TextEncoder().encode(reply.std_text);
      const sha=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");
      if(sha!==reply.mapping.std_sha256||token!==rev)throw Error("STAAD export checksum or revision mismatch.");
      staadPreview={token,config,reply};
      const mp=reply.mapping;
      q("staad-review").textContent=[
        mp.status+" · "+mp.external_validation,
        mp.nodes.length+" joints · "+mp.members.length+" members · "+mp.supports.length+" support records",
        mp.primary_cases.length+" primary cases · "+mp.combinations.length+" combinations",
        ...mp.configuration_differences,...mp.warnings,
        "Omitted inactive markers: "+mp.omitted.inactive_ports.length+"; separate foundations: "+mp.omitted.foundations.length+"; sleepers: "+mp.omitted.sleepers.length+"; sleeper load rows: "+mp.omitted.sleeper_loads.length,
        "Source model SHA-256: "+mp.source_input_sha256,
        "STD SHA-256: "+mp.std_sha256
      ].join("\n");
      q("staad-text").textContent=reply.std_text.split(/\r?\n/).slice(0,80).join("\n");
      q("staad-status").textContent=matchingResult()?"Preview ready; identical existing SteelSections results available for reconciliation.":"Preview ready; matching results not available or configuration differs. Solve separately for comparison.";
      q("staad-downloads").hidden=false;refreshStaadButtons();
    }catch(e){invalidateStaad(String(e.message||e));throw e;}finally{staadBusy=false;}
  });
  q("staad-download").onclick=()=>{if(staadCurrent()&&q("staad-ack").checked)staadDownload(new Blob([staadPreview.reply.std_text],{type:"text/plain;charset=utf-8"}),"SteelSections-frame.std");};
  q("staad-map").onclick=()=>{if(staadCurrent()&&q("staad-ack").checked)staadDownload(new Blob([JSON.stringify(staadPreview.reply.mapping,null,2)],{type:"application/json"}),"SteelSections-STAAD-map.json");};
  let annotationBusy=false;
  q("canvas-theme").onchange=()=>{const theme=q("canvas-theme").value;view.setCanvasTheme(theme);view2.setCanvasTheme(theme);};
  async function exportAnnotation(format){
    if(annotationBusy)return;
    annotationBusy=true;try{
      const secondary=q("annotation-viewport").value==="secondary";
      if(secondary&&!secondaryEnabled)throw Error("Enable Split Ortho View or select the main canvas.");
      const v=secondary?view2:view,model=store.getModel(),token=rev,config=overlaySelection,raw=currentResult,
        solved=!!raw&&currentResultModel===model&&!jsonEdited&&lastSolvedRevision===rev;
      const draft=jsonEdited||q("tool").value!=="select"||q("canvas").querySelector(".wb-svg-label-draft")!==null;
      const modelDigest=await workbenchSnapshotDigest(model);
      const inputDigest=solved?raw.input_sha256:null;
      let resultDigest=null;
      if(solved){if(raw.resultExport)resultDigest=raw.resultExport.sha256;else{const bytes=new TextEncoder().encode(JSON.stringify(raw));resultDigest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");}}
      if(token!==rev||model!==store.getModel()||config!==overlaySelection||raw!==currentResult)throw Error("View or revision changed while identifying the snapshot. Export again.");
      const svg=v.flushSnapshot(),cam=v.getCamera(),slice=v.getSlice(),theme=q("canvas-theme").value,legend=q("overlay-legend");
      const entries=Array.from(legend.querySelectorAll("button")).map(btn=>{const path=svg.querySelector('[data-result-kind="'+btn.dataset.overlayLegend+'"]'),style=path?getComputedStyle(path):null;return {label:btn.getAttribute("aria-label")||btn.textContent+(btn.title&&btn.title!==btn.textContent?" · "+btn.title:""),color:style?.stroke??btn.style.borderColor,dash:style?.strokeDasharray??"none"};});
      for(const note of legend.querySelectorAll(".wb-ur-legend-note"))entries.push({label:note.textContent,color:null});
      if(!entries.length&&!legend.hidden&&legend.textContent.trim())entries.push({label:legend.textContent,color:null});
      const metric=config.mode==="ur"?urMetric:SIGNED_MODES.includes(config.mode)?q("signed-metric").selectedOptions[0]?.textContent:COMPONENT_MODES.includes(config.mode)?q("component-metric").selectedOptions[0]?.textContent:null;
      const caseLabel=["ur","utilization"].includes(config.mode)?"Reported governing combination per member; not a concurrent case":config.mode==="station-envelope"?"Explicit ULS: "+signedCases.join(", "):config.mode==="baseplate"&&componentMetric==="governing"?"Reported governing case per baseplate":COMPONENT_MODES.includes(config.mode)&&!componentCaseGroup(config.mode,componentMetric)?null:config.group&&config.combo?config.group+" "+config.combo:null;
      const scaleLabel=SIGNED_MODES.includes(config.mode)?(signedAbsolute?"Absolute colors; signed labels":"Signed colors")+" · "+signedMode+" max "+(signedState?.scale?.maxAbs??"N/R"):config.mode==="ur"?"UR bands "+urBands.join(", ")+" · "+(urWindow?"fixed "+urWindow.join(" to "):"auto"):config.mode==="deflection"?config.scale+"×":config.mode==="reactions"?("force arrows · "+(fixedArrowMax()??"auto")+" kN"):null;
      const meta=annotationIdentity({projectId:model.project_id,revision:rev,modelDigest,inputDigest,resultDigest,resultCurrent:solved,mode:config.mode,metric,caseLabel,scaleLabel,slice:slice.axis==="all"?"All":slice.axis+" · "+JSON.stringify(slice),view:(secondary?"Secondary":"Main")+" yaw "+cam.yaw+"°, pitch "+cam.pitch+"°, zoom "+Number(cam.zoom.toPrecision(6))+" · pan "+cam.pan.map(x=>Number(x.toPrecision(5))).join(", "),theme,pendingDraft:draft,labels:{...currentLabelConfig(),enabled:q("input-labels").checked},legendFilter});
      if(config.mode!=="off"&&meta.state!=="CURRENT SOLVED RESULT")throw Error("Current result layer has draft or unverified identity. Finish or cancel the draft, or choose Result layer Off to export a model view.");
      const snap=annotatedSVG(svg,meta,{legend:meta.mode==="off"?[]:entries});
      const blob=format==="png"?await annotatedPNG(snap):new Blob([snap.text],{type:"image/svg+xml;charset=utf-8"});
      staadDownload(blob,"SteelSections-view-r"+token+"."+format);state("Exported annotated "+format.toUpperCase()+" · "+meta.state+".");
    }finally{annotationBusy=false;}
  }
  q("annotation-svg").onclick=run(()=>exportAnnotation("svg"));q("annotation-png").onclick=run(()=>exportAnnotation("png"));
  q("staad-results").onclick=()=>{if(staadCurrent()&&q("staad-ack").checked&&matchingResult())staadDownload(currentResult.resultExport?.blob??new Blob([JSON.stringify(currentResult)],{type:"application/json"}),"SteelSections-reference-results.json");};
  q("save").onclick = run(() => exportWorkbenchModel(canonicalSnapshot()));
  q("export-storage-recovery").onclick = q("save").onclick;
  q("undo").onclick = () => {
    if (store.undo()) state("Undid last workbench edit; re-solve required.");
  };
  q("redo").onclick = () => {
    if (store.redo()) state("Redid workbench edit; re-solve required.");
  };
  q("view").onchange = () => view.view(q("view").value);
  q("view2").onchange = () => view2.view(q("view2").value);
  q("fit").onclick = () => {
    view.fit();
    if (secondaryEnabled) view2.fit();
  };
  q("plus").onclick = () => view.zoom(1.25);
  q("minus").onclick = () => view.zoom(0.8);
  q("dual-toggle").onclick = () => {
    secondaryEnabled = !secondaryEnabled;
    q("canvas2-wrap").classList.toggle("is-tab-hidden", !secondaryEnabled);
    if (secondaryEnabled) {
      view2.setModel(store.getModel(), false);
      view2.setSlice(activeSlice);
      if (selectedKind === "members" && selectedIds.length > 1) view2.setSelectedIds(selectedIds, "members");
      else view2.selectId(selectedId, selectedKind);
      view2.setPendingStart(pendingStart);
      view2.setLoadCase(q("load-case").value,!!q("load-case").value);
      view2.setGhostLoad(activeHudKey==="member-loads-box"?memberLoadPreviewSpec:null);
      view2.setGridVisible(q("show-grid").checked);
      view2.setFlangeOutline(q("show-flanges").checked);
      view2.setSupportPreviewKind(q("support-intent").value);
      view2.setAnalysisResult(workbenchResultBody(currentResult));
      view2.view(q("view2").value);
      if(currentResult)refreshResultExplorer();
    }
  };
  q("view-actions").textContent="Actions";
  q("view-actions").onclick = event => menuForView({event, owner: q("view-actions"),entity: selectedId?{id:selectedId,kind:selectedKind}:null});
  q("view-tools").oncontextmenu = event => {
    if (event.target.closest("select,input,textarea")) return;
    menuForView({event,owner:q("view-actions")});
  };
  q("find-entity").onclick = selectExactId;
  mountExactMemberSet(q("find-entity").parentElement,{getModel:()=>store.getModel(),onSelect:handleMultiSelect,onStatus:state});
  q("entity-id").onkeydown = e => {
    if (e.key === "Enter") { e.preventDefault(); selectExactId(); }
  };
  q("slice-axis").onchange = () => populateSliceStations(store.getModel());
  q("slice-station").onchange = () => {
    if (q("slice-station").value !== "") setSharedSlice(q("slice-axis").value, Number(q("slice-station").value));
  };
  q("tool").onchange = () => {
    setDrawStart(null);clearDrawChoice();
    syncWorkplaneToViews();
    q("move-tools").hidden=q("tool").value!=="move-port";
    const isDraw=["add-member","connect-ports"].includes(q("tool").value);
    q("support-tools").hidden=q("tool").value!=="add-support";
    q("draw-tools").hidden=!isDraw&&!["move-port","add-support"].includes(q("tool").value);
    for(const row of q("draw-tools").querySelectorAll(":scope > .wb-tools"))if(![q("move-tools"),q("support-tools"),q("draw-snap-choice")].includes(row))row.hidden=!isDraw;
    view.setTool(q("tool").value);
    view2.setTool(q("tool").value);
    renderMiniToolbar();
  };
  q("plane").onchange = syncWorkplaneToViews;
  q("plane-offset").onchange = syncWorkplaneToViews;
  q("snap-step").onchange = syncWorkplaneToViews;
  q("cancel-tool").onclick = () => {
    setDrawStart(null);clearDrawChoice();
    state("Cleared pending connection start point.");
  };
  q("brush-apply-selected").onclick=run(()=>{if(selectedKind!=="members")throw Error("Select an actual member first.");applyBrushToMember(q("draw-section").value,selectedId);});
  q("move-apply").onclick=run(()=>{if(selectedKind!=="joint_ports")throw Error("Select an explicit port first.");const xyz=q("move-xyz").value.split(",").map(x=>x.trim()===""?NaN:Number(x)/1000);performPortMove(selectedId,xyz);});
  q("draw-tools").hidden=true;
  q("draw-role").value="beam";
  q("draw-exact").disabled=true;
  q("draw-filter").oninput=refreshDrawBrush;
  q("draw-family").onchange=refreshDrawBrush;
  q("draw-section").onchange=()=>refreshDrawBrush();
  q("brush-draw").onclick=run(()=>{if(!q("draw-section").value)throw Error("Select a section before entering Draw Member mode.");changeTool("add-member");});
  q("draw-origin").onclick=run(drawAtOrigin);
  q("draw-exact").onclick=run(()=>{
    if(q("tool").value!=="add-member"||!pendingStart)throw Error("Pick the start point first in Draw Member mode.");
    if(!q("draw-length").value.trim())throw Error("Enter length in mm.");
    handleWorkplaneAction(axisEndpoint(pendingStart.xyz,q("draw-axis").value,Number(q("draw-length").value)),{toolMode:"add-member"});
  });
  q("draw-length").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();q("draw-exact").click();}};
  q("draw-confirm-snap").onclick=run(()=>{
    if(!pendingChoice||pendingChoice.model!==store.getModel()||pendingChoice.toolMode!==q("tool").value)throw Error("Snap selection changed; pick again.");
    const {snap,toolMode}=pendingChoice,id=q("draw-snap").value;
    const chosen=id==="__independent__"?snap.independent:snap.candidates.find(x=>x.portId===id);
    if(!chosen)throw Error("Choose an explicit snap target.");
    handleWorkplaneAction(chosen,{toolMode});
  });
  q("show-grid").onchange=()=>{const on=q("show-grid").checked;view.setGridVisible(on);if(secondaryEnabled)view2.setGridVisible(on);};
  q("show-flanges").onchange=()=>{const on=q("show-flanges").checked;view.setFlangeOutline(on);if(secondaryEnabled)view2.setFlangeOutline(on);};
  q("support-intent").onchange=()=>{const kind=q("support-intent").value;view.setSupportPreviewKind(kind);view2.setSupportPreviewKind(kind);};
  const syncRolePills=()=>{
    const cur=q("draw-role").value;
    for(const b of q("draw-role-pills").querySelectorAll("[data-role-pill]")){
      b.setAttribute("aria-pressed",String(b.dataset.rolePill===cur));
    }
  };
  q("draw-role").addEventListener("change",syncRolePills);
  for(const b of q("draw-role-pills").querySelectorAll("[data-role-pill]")){
    b.onclick=()=>{q("draw-role").value=b.dataset.rolePill;syncRolePills();};
  }
  syncRolePills();
  host.addEventListener("keydown",e=>{
    if(e.key==="ContextMenu"||(e.shiftKey&&e.key==="F10")){e.preventDefault();menuForView({event:e,owner:q("view-actions"),entity:selectedId?{id:selectedId,kind:selectedKind}:null});return;}
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){
      e.preventDefault();setCanvasFocus(false);collapseHud(false);lookup.hidden=false;lookup.open=true;q("entity-id").focus();q("entity-id").select();return;
    }
    if(e.target?.closest?.("input,textarea,select,[contenteditable=true]"))return;
    if(e.key!=="Escape"&&e.target?.closest?.("button,a,summary"))return;
    if(!e.ctrlKey&&!e.metaKey&&!e.altKey&&q("tool").value==="select"){
      if(e.key.toLowerCase()==="f"){e.preventDefault();lookup.open=true;q("entity-id").focus();return;}
      if(e.key.toLowerCase()==="l"&&selectedKind==="members"){e.preventDefault();changeTool("add-load");state("Pick the exact selected member station to place a point load.");return;}
      if(e.key.toLowerCase()==="d"){e.preventDefault();setDock(!popups.has(activeHudKey));return;}
    }
    if(e.key==="Escape"){
      if(pendingExactPick){pendingExactPick=null;state("Cancelled canvas coordinate pick.");e.preventDefault();return;}
      if(q("tool").value==="select")return;
      e.preventDefault();
      if(activeAxisLock||typedLengthBuf){
        activeAxisLock=null;typedLengthBuf="";
        view.setAxisLock(null);view2.setAxisLock(null);view.setTypedLength("");view2.setTypedLength("");
        state("Cleared axis lock and typed length.");
      }else if(pendingStart||pendingChoice){q("cancel-tool").click();}
      else{changeTool("select");state("Returned to Select tool.");}
      return;
    }
    if(q("tool").value==="add-member"&&pendingStart&&!e.ctrlKey&&!e.metaKey&&!e.altKey){
      const k=e.key;
      if(/^[xyzXYZ]$/.test(k)){
        e.preventDefault();
        const ax=k.toUpperCase();
        activeAxisLock=activeAxisLock===ax?null:ax;
        view.setAxisLock(activeAxisLock);view2.setAxisLock(activeAxisLock);
        state(activeAxisLock?`Axis lock: ${activeAxisLock} (press ${activeAxisLock} again or Esc to clear).`:"Axis lock cleared.");
        return;
      }
      if(/^[0-9.]$/.test(k)){
        e.preventDefault();
        if(k==="."&&typedLengthBuf.includes("."))return;
        typedLengthBuf+=k;
        view.setTypedLength(typedLengthBuf);view2.setTypedLength(typedLengthBuf);
        state(`Exact length: ${typedLengthBuf} mm — press Enter to place${activeAxisLock?` along ${activeAxisLock}`:""}.`);
        return;
      }
      if(k==="Backspace"&&typedLengthBuf){
        e.preventDefault();
        typedLengthBuf=typedLengthBuf.slice(0,-1);
        view.setTypedLength(typedLengthBuf);view2.setTypedLength(typedLengthBuf);
        state(typedLengthBuf?`Exact length: ${typedLengthBuf} mm — press Enter to place.`:"Cleared typed length.");
        return;
      }
      if(k==="Enter"&&typedLengthBuf){
        e.preventDefault();
        const lenMm=Number(typedLengthBuf);
        typedLengthBuf="";
        view.setTypedLength("");view2.setTypedLength("");
        if(!Number.isFinite(lenMm)||lenMm<20){state("Typed length must be at least 20 mm.");return;}
        const hover=activeViewport && (activeViewport!==view2 || secondaryEnabled) ? activeViewport.getLastHoverSnap() : null;
        let targetSnap=null;
        if(activeAxisLock){
          const idx="XYZ".indexOf(activeAxisLock);
          const delta=hover?.xyz?.[idx]-pendingStart.xyz[idx];
          const chosenAxis=q("draw-axis").value;
          const sign=Number.isFinite(delta)&&Math.abs(delta)>1e-6?(delta<0?"-":"+"):(chosenAxis[0]===activeAxisLock?chosenAxis[1]:"+");
          targetSnap=axisEndpoint(pendingStart.xyz,activeAxisLock+sign,lenMm);
        }else if(hover&&Array.isArray(hover.xyz)){
          const d=hover.xyz.map((v,i)=>v-pendingStart.xyz[i]);
          const mag=Math.hypot(...d);
          if(mag>1e-6){
            const endXyz=pendingStart.xyz.map((v,i)=>Math.round((v+(d[i]/mag)*(lenMm/1000))*1e6)/1e6);
            targetSnap={kind:"workplane",portId:null,xyz:endXyz};
          }
        }
        if(!targetSnap)targetSnap=axisEndpoint(pendingStart.xyz,q("draw-axis").value,lenMm);
        handleWorkplaneAction(targetSnap,{toolMode:"add-member"});
      }
    }
  });
  refreshDrawBrush();
  studyPanel=mountStudyPanel(q("study-editor"),{
    getModel:()=>{if(jsonEdited)throw Error("Apply or discard pending JSON edits first.");return store.getModel();},
    getRevision:()=>rev,getCatalogue:()=>genericCatalogue,getSections,getSelectedMembers:()=>selectedKind==="members"?(selectedIds.length?[...selectedIds]:selectedId?[selectedId]:[]):[],
    onCommit:(m,reason)=>{commitContext(m,reason);view.fit();if(secondaryEnabled)view2.fit();},
    solveCandidate:async(m,onProgress,shouldStop)=>{
      if(workbenchSolving)throw Error("Current workbench analysis is already running.");
      await start();
      if(shouldStop())throw Error("Cancelled by user");
      return await call("design",{payload:{command:"workbench_solve",workbench:m}},onProgress);
    },cancel,canRun:()=>!workbenchSolving&&!shearBusy&&!staadBusy,onStatus:state
  });
  async function loadGenericShapes(){
    const box=q("generic-shapes");
    try{genericCatalogue=await readGenericSupportShapes();
      const picker=document.createElement("select");picker.setAttribute("aria-label","Repository quick shape");picker.append(new Option("Select quick shape",""),...genericCatalogue.shapes.map(x=>new Option(x.label,x.id)));
      const fields=q("generic-shape-editor");fields.classList.add("wb-generic-fields");
      let buildCard=null;
      const form=()=>{setGeometryGhost("generic-shape-box",null);buildCard?.dispose();buildCard=null;fields.replaceChildren();const shape=genericCatalogue.shapes.find(x=>x.id===picker.value);if(!shape){fields.textContent="Choose a repository quick shape.";return;}
        fields.append(ui("h4",shape.label),ui("p",shape.description));changeTool("select");showHud("generic-shape-box");
        const p={},roles={};for(const k of shape.parameters)p[k.id]=inputField(fields,k.label+" (mm)",{type:"number"});
        const criteriaHost=ui("div"),criteria=mountSupportApplicability(criteriaHost);
        const mapped=()=>Object.fromEntries(Object.entries(p).map(([k,v])=>[k,v.value.trim()===""?null:Number(v.value)]));
        const refreshCriteria=()=>criteria.setShape(shape,mapped(),supportStripContext(store.getModel(),{sections:Object.fromEntries(Object.entries(roles).map(([k,v])=>[k,v.value]))},getSections()));
        Object.values(p).forEach(v=>v.addEventListener("input",refreshCriteria));refreshCriteria();
        const rows=canvasSectionRows(getSections(),store.getModel()).filter(r=>!r.conflict);
        for(const role of shape.sectionRoles){const choice=inputField(fields,role.label,{options:[["","Select section"],...rows.map(r=>[r.name,r.name])]});if(rows.some(x=>x.name===q("draw-section").value))choice.value=q("draw-section").value;roles[role.id]=choice;choice.addEventListener("change",refreshCriteria);}refreshCriteria();
        const direction=inputField(fields,"Direction",{options:["X+","X-","Z+","Z-"].map(x=>[x,x]),value:"X+"});
        const restraint=inputField(fields,"Host idealization",{options:[["","Choose host intent"],["fixed","Fixed analytical hosts"],["geometry-only","Geometry only"]]});
        const braceEnds=shape.explicitBraceEnds?inputField(fields,"Brace bending-end intent",{options:[["","Choose explicit brace intent"],["rigid","Rigid analytical brace ends"],["bending-pinned","Release both bending rotations at both ends"]]}):null;
        const origin=inputField(fields,"Origin XYZ (mm)",{value:"0,0,0"});
        const readShapeOptions=()=>{
          if(jsonEdited)throw Error("Apply or discard pending JSON edits first.");
          const model=store.getModel(),sectionRows=getSections(),selected=Object.fromEntries(Object.entries(roles).map(([k,v])=>[k,v.value]));
          const customSections=Object.values(selected).filter((name,i,a)=>a.indexOf(name)===i).map(name=>resolveCanvasSection(sectionRows,model,name).customSection).filter(Boolean);
          return {shapeId:shape.id,params:Object.fromEntries(Object.entries(p).map(([k,v])=>[k,finiteInput(v,k)])),sections:selected,sectionRows,customSections,baseModel:model,originMm:origin.value.split(",").map(x=>x.trim()===""?NaN:Number(x)),direction:direction.value,restraint:restraint.value,...(braceEnds?{braceEndIntent:braceEnds.value}:{})};
        };
        const buildHost=ui("section");buildHost.className="wb-build-calculate";buildHost.setAttribute("data-wb","build-calculation-card");fields.append(buildHost);
        buildCard=mountBuildCalculationCard(buildHost,{shape,catalogue:genericCatalogue,getModel:()=>store.getModel(),getShapeOptions:readShapeOptions,getCriteria:()=>criteria.getSnapshot(),isBusy:()=>workbenchSolving||studyPanel?.isRunning(),onStatus:state,onCommit:r=>{
          commitContext(r.model,"build_calculate_support");changeTool("select");handleSelection(r.memberIds[0],"members");view.fit();if(secondaryEnabled)view2.fit();
          studyPanel.select(r.recipeId);q("solve").click();
        }});
        for(const field of [...Object.values(p),...Object.values(roles),direction,restraint,origin,...(braceEnds?[braceEnds]:[])]){field.addEventListener("input",()=>buildCard?.refresh());field.addEventListener("change",()=>buildCard?.refresh());}
        const loadBox=ui("div");loadBox.className="wb-quick-shape-loads";loadBox.append(ui("h5","Optional actual point loads · signed global FY"));
        const rowsWrap=ui("div");const loadRows=[];
        const addDraftLoad=()=>{
          const row=ui("div");row.className="wb-quick-shape-load-row";const beams=shape.members.filter(m=>m.role==="beam");
          const member=inputField(row,"Target member",{options:[["","Choose target"],...shape.members.map(m=>[m.id,m.id+" ("+m.i+" → "+m.j+")"])],value:beams.length===1?beams[0].id:shape.members.length===1?shape.members[0].id:""});
          const station=inputField(row,"Station from i (mm)",{type:"number"});
          const fy=inputField(row,"FY (kN)",{type:"number"});const cname=inputField(row,"Case",{value:"D"});
          const entry={member,station,fy,cname};loadRows.push(entry);
          const rm=ui("button","Remove row");rm.type="button";rm.className="secondary";rm.onclick=()=>{loadRows.splice(loadRows.indexOf(entry),1);row.remove();clearShapePreview();};row.append(rm);rowsWrap.append(row);
        };addDraftLoad();const extra=ui("button","+ Point load");extra.type="button";extra.className="secondary";extra.onclick=()=>{addDraftLoad();clearShapePreview();};
        loadBox.append(ui("p","Blank station and force = no load. Supply actual station and signed FY; other components are not supplied. Analytical target, zero offset. Advanced cases/offsets can be added in the member load editor."),rowsWrap,extra);
        const shapePreview=ui("div");shapePreview.className="wb-geometry-review";shapePreview.dataset.geometryStage="quick-shape";shapePreview.hidden=true;fields.append(shapePreview);
        const clearShapePreview=()=>{shapePreview.hidden=true;setGeometryGhost("generic-shape-box",null);};
        fields.oninput=clearShapePreview;fields.onchange=clearShapePreview;
        const stageShape=()=>{
          const model=store.getModel(),opts=readShapeOptions();
          const r=generateGenericSupportShape(genericCatalogue,opts);
          let next=r.model;const used=new Set((next.interface_loads??[]).map(x=>x.id)),loadDatumById={};let serial=1;
          for(const l of loadRows){
            if(l.station.value.trim()===""&&l.fy.value.trim()==="")continue;
            const idx=shape.members.findIndex(m=>m.id===l.member.value);if(idx<0)throw Error("Select the actual target member for each point load.");
            while(used.has("PL-"+serial))serial++;const id="PL-"+serial++;used.add(id);
            next=createMemberLoad(next,r.memberIds[idx],{id,label:"Point load "+id,end:"i",station_mm:finiteInput(l.station,"station"),interface_kind:"shoe",action_reference:"target",eccentricity_xyz_mm:[0,0,0],actions_by_case:{[l.cname.value.trim()]:{FY:finiteInput(l.fy,"FY")}}});
            loadDatumById[id]="member-i";
          }
          const recorded=recordParametricRecipe({...r,model:next},opts);
          next=recorded.model;const recipe=next.metadata.parametric_recipes.find(x=>x.id===recorded.recipeId);
          recipe.applicability=criteria.getSnapshot();recipe.loadDatumById=loadDatumById;
          return {model,next,r,recorded,opts};
        };
        const previewShape=ui("button","Preview exact quick shape");previewShape.type="button";previewShape.className="secondary";
        previewShape.onclick=run(()=>{const d=stageShape(),diff=geometryDiff(d.model,d.next);shapePreview.hidden=false;
          shapePreview.replaceChildren(ui("h4","Quick shape · draft actual geometry"),ui("p",d.r.memberIds.length+" generated members · "+diff.changes.interface_loads.added.length+" explicit loads · no model edit."));
          const v=ui("div");shapePreview.append(v);renderGeometryDiagram(v,diff.lines,{axes:d.opts.direction.startsWith("Z")?[2,1]:[0,1],label:"Exact quick shape geometry",markers:diff.markers});
          for(const [role,section]of Object.entries(d.opts.sections)){const m=d.next.members.find(x=>d.r.memberIds.includes(x.id)&&x.section===section),src=m?.provenance?.section_identity;shapePreview.append(ui("p",role+": "+section+" · "+(src?.identity||"source not reported")+" · "+(src?.reference||"reference not reported")));}
          setGeometryGhost("generic-shape-box",diff);state("Quick shape preview only; review explicit dimensions and section source.");
        });
        const create=async(solveNow)=>{
          const {model,next,r,recorded}=stageShape();
          commitContext(next,"generic_support_create");changeTool("select");handleSelection(r.memberIds[0],"members");showHud("inspector-box");view.fit();if(secondaryEnabled)view2.fit();state("Created "+r.memberIds.length+" connected members. "+(next.interface_loads.length-model.interface_loads.length)+" explicit point loads. "+r.warnings.join(" "));
          studyPanel.select(recorded.recipeId);
          if(solveNow===true)q("solve").click();
          else if(solveNow==="study")showHud("study-box");
        };
        const make=ui("button","Create editable support");make.type="button";make.onclick=run(()=>create(false));
        const solve=ui("button","Create & solve");solve.type="button";solve.onclick=run(()=>create(true));
        const study=ui("button","Create & study H/L");study.type="button";study.className="secondary";study.onclick=run(()=>create("study"));
        fields.append(loadBox,previewShape,make,solve,study,criteriaHost);
      };picker.onchange=form;box.replaceChildren(picker);
    }catch(e){box.textContent=e.message||String(e);}
  }
  loadGenericShapes();
  function refreshArrayCatalogue() {
    let catalog;
    try { catalog = getSections(); } catch { catalog = []; }
    if (!Array.isArray(catalog)) catalog = [];
    const catalogueReady = catalog.some(item => item && !item.custom && typeof item.name === "string" && item.name.trim());
    const model = store.getModel();
    const rows = collectArraySections(catalog, model.custom_sections);
    const filter = q("arr-section-family");
    const family = filter.value;
    const families = [...new Set(rows.map(row => row.family))];
    if (families.join("|") !== Array.from(filter.options).slice(1).map(o => o.value).join("|")) {
      filter.replaceChildren(new Option("All families", ""), ...families.map(f => new Option(f, f)));
      filter.value = families.includes(family) ? family : "";
    }
    const filtered = rows.filter(row => !filter.value || row.family === filter.value);
    const shown = filtered.slice(0, ARRAY_SECTION_LIMIT);
    const list = q("arr-section-list");
    const labels = shown.map(row => arraySectionDetails(row));
    if (shown.length !== list.options.length || shown.some((row,i) =>
        row.name !== list.options[i].value || labels[i] !== list.options[i].label)) {
      list.replaceChildren(...shown.map((row,i) => {
        const o = document.createElement("option");
        o.value = row.name;
        o.label = labels[i];
        return o;
      }));
    }
    q("arr-catalog-status").textContent = catalogueReady
      ? shown.length + " of " + filtered.length + " matching suggestions. Filter or type an exact name. Material grade is unchanged."
      : "Section catalogue unavailable or still loading. Exact entries are kept; no automatic substitution.";
    for (const part of ["post","beam"]) {
      const value = q("arr-" + part).value;
      const row = rows.find(item => item.name === value);
      q("arr-" + part + "-note").textContent = row ? arraySectionDetails(row)
        : !value.trim() ? "Enter an exact section name; no automatic substitution."
        : catalogueReady ? "Not in the loaded catalogue or Workbench custom definitions; name retained, not verified."
        : "Catalogue not loaded; name retained, not verified.";
    }
  }
  q("arrays-box").addEventListener("toggle", () => { if (q("arrays-box").open) refreshArrayCatalogue(); });
  q("arr-section-family").onchange = refreshArrayCatalogue;
  for (const part of ["post","beam"]) {
    q("arr-" + part).addEventListener("focus", refreshArrayCatalogue);
    q("arr-" + part).addEventListener("input", refreshArrayCatalogue);
  }

  catalogueTable = mountSectionCatalogue(q("section-catalogue"),{
    actions:[{id:"draw",label:"Use as active drawing section"},{id:"member",label:"Apply to selected member"},{id:"post",label:"Use for array post / hanger"},{id:"beam",label:"Use for array beam / arm"}],
    getTarget:()=>selectedKind==="members"&&store.getModel().members.some(m=>m.id===selectedId)?selectedId:"",
    onUse:(target,record)=>{
      if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
      const model=store.getModel();
      if(!isAiscReference(record.name)&&model.custom_sections?.some(r=>r.name===record.name))throw Error("A model-embedded custom definition has this name. Resolve the explicit identity first.");
      if(target==="draw"){q("draw-filter").value="";refreshDrawBrush();q("draw-section").value=record.name;refreshDrawBrush();changeTool("add-member");return "Drawing brush: "+record.name+". Click a start and finish or enter axis length.";}
      if(target==="member"){
        const member=selectedKind==="members"?model.members.find(m=>m.id===selectedId):null;
        if(!member)throw Error("Select an actual member.");
        if(member.section===record.name)return "Member already uses this section.";
        applyBrushToMember(record.name,member.id);
        // Catalogue assignment shares the exact source-bound mutation path.
        showHud("section-catalogue-box");
        state(`Updated ${member.id}; re-solve required.`);
        return `Assigned ${record.name} to ${member.id}. Material grade unchanged; re-solve required.`;
      }
      q("arr-"+target).value=record.name;
      refreshArrayCatalogue();
      showHud("arrays-box");
      return "Section staged in the array builder. Build / Update Array to apply.";
    }
  });
  function refreshSectionCatalogue(){
    const rows=[...getSections(),...(store.getModel().custom_sections??[]).filter(r=>isAiscReference(r.name))];
    catalogueTable.setRows(rows,getSectionStatus() || (rows.some(r=>!r.custom)
      ?"Repository sections loaded automatically; project grade unchanged."
      :"Repository catalogue unavailable or still loading. No substitution."));
    refreshArrayCatalogue();
    refreshDrawBrush();
    for(const box of [q("attach-editor")]){
      const picker=Array.from(box.querySelectorAll("select")).find(x=>x.options[0]?.text==="Select exact section");
      if(picker){const value=picker.value,names=[...new Set([...rows.map(r=>r.name),...(store.getModel().custom_sections||[]).map(r=>r.name)])].sort();picker.replaceChildren(new Option("Select exact section",""),...names.map(n=>new Option(n,n)));picker.value=value;}
    }
    // Catalogue loading must not reset a pending member inspector edit.
    const list=q("inspector").querySelector("datalist");
    if(list && q("edit-sec")){
      const value=q("edit-sec").value;
      const names=getSections().slice(0,120).map(r=>r.name);
      if(value&&!names.includes(value))names.unshift(value);
      list.replaceChildren(...names.slice(0,120).map(name=>new Option(name,name)));
    }
    if(selectedKind==="members"&&selectedId)renderMiniToolbar();
  }
  if (openSectionAuthoring) {
    const author = document.createElement("button");
    author.type = "button";
    author.className = "secondary";
    author.textContent = "Author a shared section";
    author.onclick = openSectionAuthoring;
    q("section-catalogue").before(author);
  }
  q("section-catalogue-box").addEventListener("toggle",()=>{if(q("section-catalogue-box").open)refreshSectionCatalogue();});
  q("aisc-source-file").onchange=async()=>{
    const input=q("aisc-source-file"),status=q("aisc-import-status"),file=input.files?.[0],original=store.getModel();
    if(!file)return;
    try{
      if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
      if(file.size>1e6)throw Error("AISC CSV exceeds the bounded source size.");
      const res=await fetch(new URL("../data/aisc_benchmark_manifest.json",import.meta.url));
      if(!res.ok)throw Error("AISC source manifest unavailable.");
      const rows=await readAiscBenchmarkCSV(await file.arrayBuffer(),await res.json());
      if(original!==store.getModel()||jsonEdited)throw Error("Model changed during import. Select the CSV again.");
      const next=mergeAiscProjectSections(original,rows);
      if(next.custom_sections.length!==(original.custom_sections??[]).length)
        store.applyCanonicalEdit(next,"aisc_benchmark_import");
      refreshSectionCatalogue();
      status.textContent="13 pinned W profiles available in this project · ELASTIC REFERENCE ONLY.";
    }catch(e){status.textContent=e.message||String(e);}
    finally{input.value="";}
  };

  const targetArrayId = () => q("arr-id").value.trim() || "RACK1";
  let loadedArraySettings = null;
  const arraySettingsToken = (model, definition) => JSON.stringify([model.project_id, definition]);
  store.subscribe(({ reason }) => {
    if (["load", "load_local", "convert", "undo", "redo"].includes(reason)) loadedArraySettings = null;
  });
  q("arr-load-settings").onclick = run(() => {
    invalidateArrayPreview();
    const model = store.getModel();
    const saved = model.array_defs.find(d => d.id === targetArrayId());
    if (!saved) throw Error("No saved array found for that Array ID.");
    q("arr-template").value = savedArrayTopologyId(model, saved);
    q("arr-plane").value = saved.plane.toUpperCase();
    const parameters = saved.parameters || {};
    q("arr-height").value = parameters.height_m ?? 2.5;
    q("arr-width").value = parameters.width_m ?? 2;
    q("arr-tiers").value = parameters.tiers ?? 1;
    q("arr-tier-heights").value=Array.isArray(parameters.tier_heights_m)?parameters.tier_heights_m.join(", "):"";
    q("arr-brace-section").value=parameters.brace_section??"EA 75x75x8";q("arr-brace-offset").value=parameters.brace_offset_m??.45;
    q("arr-post").value = parameters.post_section ?? "UC 152x152x30";
    q("arr-beam").value = parameters.beam_section ?? "UB 203x133x25";
    q("arr-brace").checked = Boolean(parameters.use_knee_brace);
    const axis = { XY: 2, YZ: 0, XZ: 1 }[saved.plane.toUpperCase()];
    q("arr-stations").value = model.array_instances.filter(i => i.array_def_id === saved.id)
      .map(i => i.station_xyz_m[axis]).sort((a,b) => a-b).join(", ");
    const ties = model.members.filter(m => m.role === "tie" && m.provenance?.array_def_id === saved.id);
    q("arr-ties").checked = ties.length > 0;
    const basis=existingTieBasis(ties);
    q("arr-tie-section").value=basis.section??"";q("arr-tie-mode").value=basis.pinned===null?"auto":basis.pinned?"pinned":"rigid";
    q("arr-tie-basis").textContent=basis.count?`Retain ${basis.count} existing exact ties: ${basis.sections.join(", ")} · ${basis.modes.join(", ")}. New ties only use the chosen section/end policy; mixed or custom bases require explicit selection for additions.`:"No existing ties; new ties use current beam section and pinned ends unless changed.";
    refreshArrayCatalogue();
    loadedArraySettings = arraySettingsToken(model, saved);
    state(isParametricSnapshot(model,saved) ? convertedArrayRebuildMessage(saved.id)
      : "Loaded existing array settings for " + saved.id + "; its saved topology identity is unchanged.");
  });
  const arraySignature=()=>JSON.stringify(["arr-id","arr-template","arr-plane","arr-height","arr-width","arr-tiers","arr-tier-heights","arr-brace-section","arr-brace-offset","arr-post","arr-beam","arr-stations","arr-tie-section","arr-tie-mode"].map(k=>q(k).value).concat(q("arr-ties").checked,q("arr-brace").checked));
  function invalidateArrayPreview(){
    stagedArray=null;q("arr-review").hidden=true;q("arr-apply-preview").hidden=true;q("arr-apply-preview").disabled=true;setGeometryGhost("arrays-box",null);
  }
  for(const el of q("arrays-box").querySelectorAll(".wb-array-grid input,.wb-array-grid select"))el.addEventListener("input",invalidateArrayPreview);
  function buildArrayStage(){
    const fields = q("arr-stations").value.split(",").map(s => s.trim());
    if (fields.some(s => !s || !Number.isFinite(Number(s)))) throw Error("Enter only comma-separated finite stations.");
    const stations = fields.map(Number);
    if(jsonEdited)throw Error("Apply or discard pending canonical JSON edits first.");
    const source = store.getModel();
    const saved = source.array_defs.find(d => d.id === targetArrayId());
    if (isParametricSnapshot(source,saved)) throw Error(convertedArrayRebuildMessage(targetArrayId()));
    if (saved && loadedArraySettings !== arraySettingsToken(source, saved)) {
      throw Error("Load saved array settings before updating this Array ID.");
    }
    const post = q("arr-post").value;
    const beam = q("arr-beam").value;
    if (!beam.trim() || (!post.trim() && q("arr-template").value !== "wall_cantilever")) {
      throw Error("Enter an exact name for each required section; no automatic substitution.");
    }
    const params={...(saved?.parameters||{})};delete params.tier_heights_m;
    const tierText=q("arr-tier-heights").value.trim(),tierHeights=tierText?tierText.split(",").map(v=>v.trim()):[];
    if(tierHeights.some(v=>!v||!Number.isFinite(Number(v))))throw Error("Enter finite comma-separated tier elevations or leave blank for equal spacing.");
    if(tierHeights.length&&q("arr-template").value!=="floor_goalpost")throw Error("Explicit tier elevations apply to floor goalpost arrays only.");
    if(q("arr-brace").checked&&(!q("arr-brace-section").value.trim()||!Number.isFinite(Number(q("arr-brace-offset").value))||!q("arr-brace-offset").value.trim()))throw Error("Choose exact knee brace section and actual offset.");
    const stage = stageArrayGeometry(source,
      {
        id: targetArrayId(),
        template_id: q("arr-template").value,
        plane: q("arr-plane").value,
        parameters: {
          ...params,...(tierHeights.length?{tier_heights_m:tierHeights.map(Number)}:{}),
          height_m: Number(q("arr-height").value || 3),
          width_m: Number(q("arr-width").value || 2.4),
          tiers: Number(q("arr-tiers").value || 1),
          post_section: post,
          beam_section: beam,
          use_knee_brace: q("arr-brace").checked,
          brace_section:q("arr-brace-section").value.trim(),brace_offset_m:finiteInput(q("arr-brace-offset"),"Knee offset"),
        },
      },
      stations,
      { connect_ties:q("arr-ties").checked, tie_section:q("arr-tie-section").value.trim()||undefined,
        pinned_ties:q("arr-tie-mode").value==="auto"?undefined:q("arr-tie-mode").value==="pinned",
        sectionCatalogue:getSections() }
    );
    return {...stage,signature:arraySignature()};
  }
  function showArrayStage(stage){
    stagedArray=stage;const box=q("arr-review");box.hidden=false;renderArrayReview(box,stage);
    const note=ui("p","Post section: "+q("arr-post-note").textContent+" · Beam section: "+q("arr-beam-note").textContent);note.className="muted";box.append(note,ui("p",q("arr-tie-basis").textContent));
    q("arr-apply-preview").hidden=false;q("arr-apply-preview").disabled=stage.blocked.length>0;
    setGeometryGhost("arrays-box",stage.diff);
    state(stage.blocked.length?"Array preview BLOCKED — "+stage.blocked.length+" custody issue(s); no canonical change.":"Exact array candidate ready for review; no canonical change.");
  }
  function applyArrayStage(stage){
    if(!stage||stage.base!==store.getModel()||stage.signature!==arraySignature()||jsonEdited)throw Error("Array preview stale; preview current settings again.");
    if(stage.blocked.length){showArrayStage(stage);return;}
    const id=stage.id;commitContext(stage.model,"build_array");
    const current=store.getModel();loadedArraySettings=arraySettingsToken(current,current.array_defs.find(d=>d.id===id));
    invalidateArrayPreview();
    state("Built Section Array "+id+" ("+stage.instances.length+" stations); reviewed geometry only, solve separately.");
  }
  q("arr-preview").onclick=run(()=>{invalidateArrayPreview();showArrayStage(buildArrayStage());});
  q("arr-apply-preview").onclick=run(()=>applyArrayStage(stagedArray));
  q("arr-build").onclick=run(()=>{
    // Existing direct Build is retained for safe non-removal edits. New
    // dangling custody or removals require a visible preview and separate review.
    const stage=stagedArray&&stagedArray.base===store.getModel()&&stagedArray.signature===arraySignature()?stagedArray:buildArrayStage();
    if(stage.blocked.length||stage.requiresReview){showArrayStage(stage);return;}
    applyArrayStage(stage);
  });
  async function saveCurrentWorkbench(separate){
    const buttons=[q("save-local"),q("save-revision")];
    buttons.forEach(b=>b.disabled=true);
    let saved;
    try {
      const m = structuredClone(canonicalSnapshot());
      const token=rev;
      storageState("Saving workbench; waiting for browser storage commit…");
      const digest=await workbenchSnapshotDigest(m);
      if(separate&&!digest)throw Error("Exact revision snapshots require SHA-256; export JSON instead.");
      const project=m.project_id||"WB-01", id=separate?project+" · revision "+(m.revision??"unknown")+" · "+digest:project;
      saved = await saveWorkbenchLocal(id, m,{snapshot_sha256:digest,revision_snapshot:separate});
      const temporary=saved.storage_scope !== "indexeddb";
      const savedLabel=separate?project+" · revision "+(m.revision??"unknown"):saved.id;
      const changed=token!==rev ? " Saved snapshot only; current edits are newer." : "";
      storageState(temporary
        ? `NOT saved to IndexedDB (${saved.storage_reason}). Temporary workbench ${savedLabel} for this tab only; export JSON to keep it.${changed}`
        : `Saved workbench ${savedLabel} locally to IndexedDB (transaction committed).${changed}`, temporary);
      try { await refreshSavedWorkbenches(); }
      catch (e) { q("storage-status").textContent += ` Saved-list refresh failed: ${e.message || e}`; }
    } catch (e) {
      storageState(`Local save failed; NOT saved to IndexedDB. Current editable model retained. Export JSON to keep it. ${e.message || e}`, true);
    } finally { buttons.forEach(b=>b.disabled=false); }
  }
  q("save-local").onclick=()=>saveCurrentWorkbench(false);
  q("save-revision").onclick=()=>saveCurrentWorkbench(true);
  store.subscribe(()=>updateSavedComparison());
  syncWorkplaneToViews();
  const pipeImport=renderPipeReactionImport(q("pipe-reaction-import"),{getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state,onSelect:id=>handleSelection(id,"interface_loads"),getSelectedMember:()=>selectedKind==="members"?selectedId:null,onReviewCombinations:choice=>{
    showHud("settings-box");
    if(choice?.direct){const mode=q("combination-mode"),staging=q("combination-staging");
      if(mode&&staging){mode.value="explicit";mode.dispatchEvent(new Event("change"));staging.open=true;state("Imported source actions: explicit combination review opened. Enter reviewed factors and Apply settings; no factors assumed.");}
    }
  }});
  store.subscribe(()=>pipeImport.refresh());
  const environmentalLoads=mountEnvironmentalLoads(q("environmental-loads"),{getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state});
  store.subscribe(()=>environmentalLoads.refresh());
  const environmentalWind=lazyPanel(q("environmental-wind"),()=>import("./workbench-environmental-wind.mjs").then(({mountEnvironmentalWind})=>mountEnvironmentalWind(q("environmental-wind"),{
    getModel:()=>store.getModel(),getSections:()=>canvasSectionRows(getSections(),store.getModel()),getSelectedMemberIds:()=>selectedIds.slice(),onCommit:commitContext,onStatus:state,
    onPreviewProfile:async (model,profile)=>{await start();return call("design",{payload:{command:"workbench_banded_wind_preview",workbench:model,profile}});},
    onOpenCases:()=>{showHud("settings-box");q("load-case-register").open=true;q("load-case-register").querySelector("input")?.focus();},
    onReviewCombinations:()=>{showHud("settings-box");const mode=q("combination-mode");if(mode){mode.value="explicit";mode.dispatchEvent(new Event("change"));}},
    onShowCase:caseId=>{const selector=q("load-case");if(Array.from(selector.options).some(o=>o.value===caseId)){selector.value=caseId;selector.dispatchEvent(new Event("change"));}},
  })));
  store.subscribe(()=>environmentalWind.invoke("refresh"));
  const environmentalSeismic=lazyPanel(q("environmental-seismic"),()=>import("./workbench-environmental-seismic.mjs").then(({mountEnvironmentalSeismic})=>mountEnvironmentalSeismic(q("environmental-seismic"),{getModel:()=>store.getModel(),getSections:()=>canvasSectionRows(getSections(),store.getModel()),getSelectedMemberIds:()=>selectedIds.slice(),onCommit:commitContext,onStatus:state,onReviewCombinations:()=>{showHud("settings-box");const mode=q("combination-mode");if(mode){mode.value="explicit";mode.dispatchEvent(new Event("change"));}},onShowCase:caseId=>{const selector=q("load-case");if(Array.from(selector.options).some(o=>o.value===caseId)){selector.value=caseId;selector.dispatchEvent(new Event("change"));}}})));
  store.subscribe(()=>{environmentalSeismic.invoke("refresh");currentExchange.invoke("invalidatePreview");});
  const trenchReview=mountTrenchReview(q("trench-review"),{getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state,shellHost:q("trench-shell"),
    canRunShell:()=>!workbenchSolving&&!shearBusy&&!staadBusy&&!studyPanel?.isRunning(),
    solveShell:async(geometry,shell,onProgress,command="trench_shell_solve")=>{
      if(workbenchSolving||shearBusy||staadBusy||studyPanel?.isRunning())throw Error("Finish the current analysis or study first.");
      workbenchSolving=true;
      try{await start();return await call("design",{payload:{command,geometry,shell}},onProgress);}finally{workbenchSolving=false;}
    }});
  store.subscribe(()=>trenchReview.refresh());
  const environmentalExternal=mountEnvironmentalExternal(q("environmental-external"),{getModel:()=>store.getModel(),getSelectedMemberIds:()=>selectedIds.slice(),onCommit:commitContext,onStatus:state,onReviewCombinations:()=>{showHud("settings-box");const mode=q("combination-mode");if(mode){mode.value="explicit";mode.dispatchEvent(new Event("change"));}}});
  store.subscribe(()=>{if(!q("environmental-external").hidden)environmentalExternal.refresh();});
  const showEnvironmentalTool=tool=>{for(const [key,panel] of [["basis","environmental-loads"],["wind","environmental-wind"],["seismic","environmental-seismic"],["external","environmental-external"]]){q(panel).hidden=tool!==key;q("env-"+key+"-tab").setAttribute("aria-pressed",String(tool===key));}if(tool==="wind")environmentalWind.open();if(tool==="seismic")environmentalSeismic.open();if(tool==="external")environmentalExternal.refresh();hudBody.scrollTop=0;};
  for(const key of ["basis","wind","seismic","external"])q("env-"+key+"-tab").onclick=()=>showEnvironmentalTool(key);
  renderBulkLoadRegister(q("bulk-load-register"),{model:store.getModel(),getModel:()=>store.getModel(),onCommit:commitContext,onStatus:state,onSelect:id=>handleSelection(id,"interface_loads")});
  refreshContextEditors();
  refreshSavedWorkbenches().catch(e => { q("storage-status").textContent=`Saved-list read failed: ${e.message || e}`; q("export-storage-recovery").hidden=false; });

  return {
    getStore: () => store,
    refreshSectionCatalogue,
    getView: () => view,
    getView2: () => view2,
  };
}
