// Hash-versioned Service Worker for static-page SteelSections engineering workbench.
// Caches immutable WASM/wheel/bundle assets cache-first and keeps UI shell network-first.
const CACHE_VERSION = "steelsections-static-v135-str135";
const SHELL_ASSETS = [
  "./rust-solver.mjs",
  "./workbench-r3.css",
  "./staad-import-panel.css",
  "./staad-import-panel.mjs",
  "./workbench-load-cases.mjs",
  "./workbench-banded-wind.mjs",
  "./workbench-nodal-loads.mjs",
  "./workbench-context-dependencies.mjs",
  "./workbench-reviewed-load-plan.mjs",
  "./workbench-reviewed-load-schedule.mjs",
  "./workbench-reviewed-schedule-library.mjs",
  "./workbench-reviewed-schedule-library-ui.mjs",
  "./workbench-joint-connection-plan.mjs",
  "./workbench-reviewed-native-batch.mjs",
  "./workbench-reviewed-native-plan.mjs",
  "./workbench-reviewed-native-library.mjs",
  "./workbench-reviewed-native-library-ui.mjs",
  "./workbench-native-batch-portable.mjs",
  "./workbench-native-batch-portable-ui.mjs",
  "./workbench-selection-cache.mjs",
  "./workbench-source-library-ui.mjs",
  "./workbench-source-library.mjs",
  "./workbench-source-record-core.mjs",
  "./workbench-feature-registry.mjs",
  "./workbench-ui-shell.mjs",
  "./workbench-quick-routes.mjs",
  "./workbench-source-draft.mjs",
  "./workbench-source-records.mjs",
  "./workbench-reviewed-batch.mjs",
  "./workbench-source-adapters.mjs",
  "./workbench-member-selection.mjs",
  "./index.html",
  "./structframe-icon.svg",
  "./reference-catalogue.html",
  "./research-overlay.html",
  "./section-catalogue-table.mjs",
  "./styles.css",
  "./app.mjs",
  "./analysis-worker.mjs",
  "./aisc-benchmark-sections.mjs",
  "./bentley-benchmark-panel.mjs",
  "./industrial-benchmark-panel.mjs",
  "./industrial-qualification-panel.mjs",
  "../data/industrial_qualification_r24.json",
  "./workbench-floating-panel.mjs",
  "../data/industrial_benchmarks_r01.json",
  "../data/benchmarks/IND-RACK-T1-frame-only.json",
  "../data/benchmarks/IND-EQUIPMENT-T3-frame-only.json",
  "../data/bentley_benchmarks_r01.json",
  "../data/benchmarks/B5-01-public-model.json",
  "../data/benchmarks/B5-02-public-model.json",
  "../data/benchmarks/B5-03-public-model.json",
  "../data/benchmarks/B5-04-public-model.json",
  "../data/benchmarks/B5-05-public-model.json",
  "../data/aisc_benchmark_manifest.json",
  "./design-fields.mjs",
  "./db-catalog.mjs",
  "./case-catalog.mjs",
  "./context-menu.mjs",
  "./workbench-entity-inspector.mjs",
  "./workbench-load-editor.mjs",
  "./workbench-line-loads.mjs",
  "./workbench-area-loads.mjs",
  "./foundation-resistance-panel.mjs",
  "./foundation-stability-panel.mjs",
  "./sleeper-reaction-transfer.mjs",
  "./workbench-material-basis.mjs",
  "./workbench-connection-freshness.mjs",
  "./environmental-code-profile.mjs",
  "./workbench-environmental-loads.mjs",
  "./environmental-wind.mjs",
  "./workbench-environmental-wind.mjs",
  "./environmental-seismic.mjs",
  "./environmental-floor-distribution.mjs",
  "./workbench-environmental-seismic.mjs",
  "./environmental-external-actions.mjs",
  "./workbench-environmental-external.mjs",
  "./environmental-combination-review.mjs",
  "./environmental-results-review.mjs",
  "./workbench-environmental-review.mjs",
  "./workbench-bulk-load-register.mjs",
  "./workbench-pipe-reactions.mjs",
  "./workbench-pipe-custody.mjs",
  "./workbench-raw-contract.mjs",
  "./workbench-combination-register.mjs",
  "./workbench-health.mjs",
  "./workbench-joint-editor.mjs",
  "./workbench-connection-detail.mjs",
  "./workbench-joint-templates.mjs",
  "./workbench-results-explorer.mjs",
  "./member-diagram-fields.mjs",
  "./engineering-status.mjs",
  "./workbench-clause-explorer.mjs",
  "./us-tension-panel.mjs",
  "./us-flexure-panel.mjs",
  "./us-eg-panel.mjs",
  "./us-h-panel.mjs",
  "./us-joint-limits-panel.mjs",
  "./us-aci-base-panel.mjs",
  "./us-aci-pad-panel.mjs",
  "./us-h-binding-panel.mjs",
  "./us-aci-breakout-panel.mjs",
  "./us-aci-group-binding-panel.mjs",
  "./us-aci-product-panel.mjs",
  "./us-asce-basic-panel.mjs",
  "./us-asce-factor-preview.mjs",
  "./us-asce-seismic-panel.mjs",
  "./us-asce-directional-panel.mjs",
  "./us-asce-wind-panel.mjs",
  "./us-g2-binding-panel.mjs",
  "./us-member-binding-panel.mjs",
  "./us-section-intake.mjs",
  "./us-f3-f6-e4-panel.mjs",
  "./workbench-utilization-overlay.mjs",
  "./workbench-component-heat.mjs",
  "./workbench-heat-export.mjs",
  "./workbench-assembly-library.mjs",
  "./workbench-geometry-preview.mjs",
  "./workbench-site-detail.mjs",
  "./workbench-support-templates.mjs",
  "./workbench-canvas-authoring.mjs",
  "./workbench-canvas-geometry.mjs",
  "./generic-support-shapes.mjs",
  "./workbench-build-calculate.mjs",
  "./workbench-build-card.mjs",
  "./workbench-parametric-study.mjs",
  "./workbench-study-panel.mjs",
  "./workbench-batch-sizing.mjs",
  "./workbench-batch-sizing-panel.mjs",
  "./support-applicability.mjs",
  "./support-local-strip.mjs",
  "../data/generic_support_shapes_r01.json",
  "../data/generic_support_shapes_r02.json",
  "./workbench-report-schedule.mjs",
  "./workbench-physical-stub.mjs",
  "./workbench-attachment.mjs",
  "./array-section-picker.mjs",
  "../data/bs_sections_catalog.csv",
  "../data/materials_catalog.json",
  "../data/materials_ec3_s235.json",
  "../data/staad_european_authoring.json",
  "../data/material_stiffness_reference.json",
  "../data/published_supplement_r01.json",
  "../data/published_supplement_r02.json",
  "../data/published_us_reference_r01.json",
  "./published-supplement.mjs",
  "../data/anchors_eta_catalog.json",
  "../data/examples/R16_aci_coupled_anchor.json",
  "../data/examples/R18_ACI_combined_anchor.json",
  "../data/examples/R16_coupled_resistance.json",
  "../data/examples/R19_coupled_stability.json",
  "../data/examples/R21_channel_shear.json",
  "../data/examples/R21_round_hss_shear.json",
  "../data/examples/R23_ASCE_orthogonal_rack.json",
  "../data/examples/R15D_coupled_portal.json",
  "../data/examples/R15D_coupled_spatial_rack.json",
  "../data/examples/T1_2Tier_Rack_BS5950.json",
  "../data/examples/T2_Mixed_Sleeper_Corridor_EC3.json",
  "../data/examples/T3_Equipment_Combined_Footing_Plate2D_EC3.json",
  "../data/examples/AUDIT_A5_native_member_diagrams.json",
  "../data/sample_batch_supports.csv",
  "./plate-view.mjs",
  "./svg-structure.mjs",
  "./workbench-panel.mjs",
  "./trench-review.mjs",
  "./trench-shell-panel.mjs",
  "./trench-rc-combined-panel.mjs",
  "./trench-rc-detailing-panel.mjs",
  "./uxml/structural-xml.mjs",
  "./uxml/structural-contract.mjs",
  "./uxml/structural-compat.mjs",
  "./uxml/structural-panel.mjs",
  "./uxml/structural-draft.mjs",
  "./uxml/structural-ga.mjs",
  "./uxml/structural-details.mjs",
  "./uxml/structural-detail-panel.mjs",
  "./uxml/structural-civil.mjs",
  "./uxml/structural-civil-panel.mjs",
  "./uxml/structural-steel.mjs",
  "./uxml/structural-quantity.mjs",
  "./uxml/structural-steel-panel.mjs",
  "./uxml/workbench-exchange.mjs",
  "./uxml/engineering-result-metadata.mjs",
  "./uxml/workbench-exchange-panel.mjs",
  "./uxml/workbench-native-drawing.mjs",
  "./uxml/structural-datum-panel.mjs",
  "./uxml/workbench-exchange-worker.mjs",
  "./uxml/uxml-transport.mjs",
  "./uxml/uxml-handover.mjs",
  "./uxml/attachment-panel.mjs",
  "./uxml/structural-schema.mjs",
  "./uxml/schema/uxml-topology-v2.1.schema.json",
  "./uxml/schema/uxml-topology-v2.1.xsd",
  "../data/examples/UXML_structural_small_v21.uxml",
  "../data/examples/UXML_structural_draft_nodes_v21.uxml",
  "../data/examples/UXML_structural_detail_v21.uxml",
  "./workbench-spatial.mjs",
  "./workbench-overlay-links.mjs",
  "./workbench-overlay-config.mjs",
  "./workbench-ur-heatmap.mjs",
  "./workbench-signed-heatmap.mjs",
  "./workbench-component-overlay.mjs",
  "./workbench-overlay-export.mjs",
  "./workbench-result-metrics.mjs",
  "./workbench-store.mjs",
  "./local-store.mjs",
  "./runtime-config.json",
  "./runtime-manifest.json"
];

function isImmutableAsset(pathname) {
  return (
    pathname.endsWith(".wasm") ||
    pathname.endsWith(".whl") ||
    pathname.endsWith(".zip") ||
    pathname.includes("/runtime/") ||
    pathname.includes("/rust-runtime/") ||
    pathname.includes("/wheels/")
  );
}

// First worker startup can beat clients.claim(). Cache the exact built
// runtime and content-addressed bundle during installation too, so a warmed
// offline reload cannot depend on the browser HTTP cache.
async function warmBuiltRuntime(cache) {
  try {
    const cfg=await (await cache.match("./runtime-config.json")).json();
    if(!cfg.bundleURL)return; // source checkout preview has no built bundle
    const response=await fetch(new URL("../build-manifest.json",self.location.href),{cache:"no-cache"});
    if(!response.ok)return;
    const manifest=await response.json(),bundle=new URL(cfg.bundleURL,self.location.href);
    // Every same-origin module/data in the built app must be available
    // before an offline reload. A hardcoded shell list can miss a newly
    // imported panel that loaded before clients.claim() on the first visit.
    const files=Object.keys(manifest).filter(name=>/^(runtime|wheels|web|data)\//.test(name)&&name!=="web/sw.js");
    const root=new URL("../",self.location.href);
    const urls=[bundle.href,...files.map(name=>new URL(name,root).href)].filter(url=>new URL(url).origin===self.location.origin);
    // Avoid launching every runtime + shell fetch simultaneously; check
    // completeness and retry transient misses once before activation.
    const missing=async()=>{const flags=await Promise.all(urls.map(async url=>!(await cache.match(url))));return urls.filter((_,i)=>flags[i]);};
    for(let attempt=0;attempt<2;attempt++){
      const needed=await missing();
      if(!needed.length)break;
      for(let i=0;i<needed.length;i+=8)await Promise.allSettled(needed.slice(i,i+8).map(url=>cache.add(url)));
    }
    const absent=await missing();
    if(absent.length)console.warn("Offline built asset cache incomplete",absent);
  }catch(_){/* online worker may still hydrate and cache individual assets */}
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_VERSION)
      .then(async cache => {await Promise.allSettled(SHELL_ASSETS.map(asset => cache.add(asset)));await warmBuiltRuntime(cache);})
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k.startsWith("steelsections-static-") && k !== CACHE_VERSION).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (isImmutableAsset(url.pathname)) {
    event.respondWith(
      caches.open(CACHE_VERSION).then(async (cache) => {
        const hit = await cache.match(request);
        if (hit) return hit;
        const resp = await fetch(request);
        if (resp && resp.ok) {try {await cache.put(request, resp.clone());} catch (_) {/* quota must not prevent online solve */}}
        return resp;
      })
    );
    return;
  }

  event.respondWith(
    fetch(request)
      .then(async (resp) => {
        if (resp && resp.ok) {
          const cache = await caches.open(CACHE_VERSION);
          try {await cache.put(request, resp.clone());} catch (_) {/* online response remains usable */}
        }
        return resp;
      })
      .catch(async () => {
        const cache = await caches.open(CACHE_VERSION);
        const hit = await cache.match(request);
        return hit || Response.error();
      })
  );
});
