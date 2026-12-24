# BV08 hosted desktop offline-startup correction

PR65 first exact hosted desktop attempt 51646733883 timed out waiting for
PyNite ready during the existing warmed-offline source-reaction replay, after
the new shear-frame browser replay had passed. Native, Pages build and STAAD
mapping jobs passed. Reproduced the same timeout locally before correction
on a subsequent candidate build, with the content-addressed solver bundle
absent from service-worker cache after online solver ready (runtime/wheel
assets present). Depending on Chromium HTTP cache could make a short offline
reload appear to work, so controller presence alone is insufficient.

Cause: the auto-started worker could fetch the bundle before the asynchronously
registered service worker claimed the page. Initial SW install cached shell
only; cache writes for subsequently looked-up immutable assets were not
awaited. Correction: warm exact built runtime and bundle from the build
manifest during installation, wait boundedly for SW control before initial
worker fetch, make engine startup single-flight across concurrent clicks,
and await cache writes without blocking online fallback on quota errors.
Source preview with no built bundle retains its original path. Cancellation
invalidates the old in-flight startup epoch. No engineering/default changes.

Verification: strengthened the actual existing browser replay to require
the exact configured bundle present in CacheStorage before disconnect and
reload; no timeout relaxed. Corrected PR65 local built replay passed actual
offline reload, restored original source receipt solve, independently
verified signed existing actions, and reported zero page errors. This is a
SteelSections-only regression, not a change to any upstream pipe project.
