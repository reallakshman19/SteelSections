# Audit A4 — viewport-first desktop workbench

Observed root cause in actual A2a 1440×900 browser screenshot: analysis tools scrolled in a single strip with document controls, finder took stacked rows, and eight-column physical-span results panned the entire result surface. Existing workspace has independent SVG views and inspector/data dock, so avoid a second canvas or duplicate controls.

- Reparent original Solve, Cancel and analysis method selector out of the horizontal project-controls scroller. Keep exact code/grade status visible, complete text available and actual solver method explicit. No default changes.
- New Focus canvas action temporarily hides palette, inspector and data dock using layout-only state; same SVG control instances, input, selection, solver results and dock retained. Restore returns exact layout. Explicit label-to-input navigation exits focus; ordinary selection can remain focused.
- Compact exact entity finder with two inputs side-by-side and single action. Physical-span table uses keyboard-accessible local horizontal scrolling; all values and status columns retained.
- No new engineering method or design qualification. Actual desktop replay at 1440×900, 1280×800 and 960×650: fixed Solve/method coordinates under project scroll, increased canvas width, no outer page overflow, exact model byte semantics, actual span table rightmost status reachable, dock restoration. Existing real Chrome page zoom 100/125/150 and full engineering browser parity must pass; hosted exact result pending.
