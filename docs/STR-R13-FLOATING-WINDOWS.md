# STR-R13 — Unified floating tools and zoom rendering

The previous data dock had a hard-coded allowlist and was a bottom flex item, while the separate floating control moved only one selected tool. Replace both with a unified non-modal window manager for every inspector submenu. Each open window uses the original control nodes, stable return anchors, an independent resize/drag surface, a unique accessible title, and a stacking order on pointer/focus. All windows remain above the workbench including canvas-focus mode. Return or Escape restores original controls; the Files window also carries its editable JSON panel. No solver defaults, model records, results or source identifiers are modified.

The SVG fast wheel transform was using a cache of paths clipped to the preceding viewport. A previously offscreen member could reenter the viewport but would be absent until the settled redraw. Reuse a projection only if all geometry was included in the base cache and no result layer requires viewport-specific sampling. Otherwise reconstruct paths in the normal frame-coalesced renderer. Prevent browser native SVG text-range selection while preserving CAD pointer/keyboard interaction and application-specific label clicks.

## Actual browser falsifier

A three-member front view is zoomed to 1.5 with one member in view, then zoomed out to the fitted view. The previous exact renderer paints one path on the initial wheel frame (then three on settle). The corrected renderer paints all three in the first wheel frame and on settle. The same browser test loads the existing T1 rack, drags over its SVG, verifies no native text range and no model mutation. Civil desktop replay also passed at 1440x900, 1152x720 and 960x600, including resize, return and keyboard shortcuts. Hosted engineering regression and full desktop receipts remain distinct release gates.

Release status: draft; no change to deployed app.
