# DB-01 reference overlay (desktop)

Open **Reference catalogue ↗** from the workbench header; this launches a separate tab so current unsaved model state is retained. Select a locally staged JSON file, choose one of the dataset tabs from the selector, search, and inspect record details. Use Clear reference or close the page to discard it. No network request or writes to the model/custom catalogue are made by the overlay.

Prepare an owner-local reference from a DB-01 source ZIP with the full SHA256SUMS manifest:
```sh
python scripts/stage_reference_catalogue.py SteelSections_DB01_v2.zip reference.json
```
This is a **reference-only** staging tool, not a solver-import adapter. It checks the archive manifest, preserves supplied lexical CSV values (blank -> null, not zero), separates candidate extensions, source register, and protected baseline reference rows. Matched display names only indicate possible nominal correspondence; they do not establish engineering identity or approved substitution. The published web page ships with no embedded research dataset. Candidate research stays with its owner until they choose to load it. User-supplied source status remains an assertion, not a verification seal.

Do not replace data files, change the runtime loader, enable candidate values as solver defaults, or treat this as engineering qualification. Future source-backed activation requires a distinct applicable data contract. Synthetic guards check missing values, corrupt data, source binding and isolation. The optional desktop browser replay uses the actual private overlay and a generated offline portable copy; the solver is deliberately unavailable for this replay.
