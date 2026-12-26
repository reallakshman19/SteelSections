import { canvasSectionRows } from "./workbench-canvas-authoring.mjs";

// Source owners publish replacement arrays when a catalogue is refreshed.
// This caches only the latest assembled catalogue, never a historical model.
export function memoizeCatalogueSources(assemble) {
  let sourceRefs = null, result;
  return (...sources) => {
    if (!sourceRefs || sources.length !== sourceRefs.length || sources.some((s, i) => s !== sourceRefs[i])) {
      result = assemble(...sources);
      sourceRefs = sources;
    }
    return result;
  };
}

// Canonical snapshots are replaced on commit/undo/redo. A different global
// catalogue is likewise an invalidation, including newly loaded supplements.
export function createCanvasSectionChoices() {
  let priorCatalogue, priorModel, choices = [];
  return (catalogue, model) => {
    if (catalogue !== priorCatalogue || model !== priorModel) {
      choices = canvasSectionRows(catalogue, model).filter(r => !r.conflict);
      priorCatalogue = catalogue;
      priorModel = model;
    }
    return choices;
  };
}

// Keep large native option inventories mounted/reusable. The quick selector
// retains the original selected-section-first order (including unavailable
// existing sections); brace authoring retains an explicit blank choice.
export function createSectionMenu(label, blankLabel, { pinCurrent = false } = {}) {
  const select = document.createElement("select");
  select.setAttribute("aria-label", label);
  let priorRows, options, pinned, pinnedNext, fallback;
  let current;
  function restorePinned() {
    if (fallback) { fallback.remove(); fallback = null; }
    if (pinned) { select.insertBefore(pinned, pinnedNext); pinned = null; pinnedNext = null; }
  }
  return (rows, value = "") => {
    if (priorRows !== rows) {
      priorRows = rows;
      options = new Map(rows.map(r => [r.name, new Option(r.name, r.name)]));
      select.replaceChildren(...(!pinCurrent ? [new Option(blankLabel, "")] : []), ...options.values());
      pinned = null; pinnedNext = null; fallback = null; current = undefined;
    }
    if (pinCurrent && current !== value) {
      restorePinned();
      pinned = options.get(value);
      if (pinned) {
        pinnedNext = pinned.nextSibling;
        if (pinned !== select.firstChild) select.prepend(pinned);
      } else {
        fallback = new Option(value || blankLabel, value);
        select.prepend(fallback);
      }
      current = value;
    }
    select.value = pinCurrent || options.has(value) ? value : "";
    return select;
  };
}
