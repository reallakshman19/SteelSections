# H5 physical stub load condensation

## Decision and scope

- The reviewed workbench uses shared translational/rotational nodes, ordinary members with local end releases, active directional supports and a separate direct P-Delta implementation. Port-level eccentric offset is explicitly rejected by the canonical validation. No exact rigid-link/MPC map is exposed through this compiler; inserting an almost-rigid prismatic member would introduce fictitious stiffness, stability and weight. No such workaround is used.
- A one-ended free stub under prescribed static actions is statically determinate independent of elastic section compliance. In first-order kinematics the massless ideal arm maps physical base translation by `u_base = u_host + θ_host × r_base` and rotation by `θ_base = θ_host`. Virtual work gives the transpose transfer `F_host = F`, `M_host = M_force + (x_force − x_host) × F`. The canonical interface-load path performs that cross product **once**. No finite-element edge, spring, constraint equation or duplicate branch load is added.
- The physical face, stub centreline endpoint and force application point are separately exported. Automatic face is the top-flange centre of a source-bound horizontal, unrotated UC/UB: `y_vertical = host centre + D/2` in global Y. Positively surveyed manual alternatives must lie in the selected host cross-section plane within its section envelope, and an explicitly offset end force must be in the stub end plane within its section envelope. Envelope checks are not a contact or weld-fit check.
- Scope is one prismatic, one-ended stub with signed global actions per raw load case. Linear elasticity, ideal fixed-free relative deflection and principal section properties are assumed; no inter-stub, gusset, multiple restraints, follower loads, warping/shear deformation, total displacement, physical local host response, weld resistance, bearing, self-weight, dynamics, second-order or buckling credit. A condensed model can run in linear mode only; remove the equivalent load to run the independent original frame in another method. Keeping the host frame review separate is intentional.
- Browser preview derives local components, but only the fresh solve receipt is current after edits. Native solver independently checks the exact load/station, host section and end coordinates, raw signed loads, geometry, catalogue properties, material and offset before recomputing local outputs. If a paired load is absent, the remaining historical receipt is not active. If an active pair is inconsistent, remove/recreate it rather than silently forcing revised geometry.
- User can remove the equivalent load and its physical receipt together, without touching existing frame members or loads. Do not apply this workflow in addition to already manually applying the same load to a PR12 centreline stub.

## Controls

Exact test inputs: UC 152×152×37 host depth 161.8 mm; load at host station X = 300 mm, base Y = 1,080.9 mm, tip end-force application Z = +20 mm. Force in kN `[2, −5, 1]`, moment in kNm `[0.30, −0.40, 0.60]`.

| Section and physical height | Host moment (kNm) | Stub base moment (kNm) | Fixed host reaction (kN; kNm) |
| --- | --- | --- | --- |
| EA 100×100×10, 75 mm | [0.5559, −0.36, 0.2882] | [0.475, −0.36, 0.45] | [−2, 5, −1; −0.5559, 0.66, 1.2118] |
| UC 152×152×37, 100 mm | [0.5809, −0.36, 0.2382] | [0.500, −0.36, 0.40] | [−2, 5, −1; −0.5809, 0.66, 1.2618] |

Tests independently calculate signed axial and two principal bending deformations, nominal stress components and torsional demand from handbook section data and closed-form beam terms; compare to both Node browser-preview logic and actual native PyNite host execution. Separate tests compare zero **base** offset with the PR12 ordinary connected centreline stub, including remote host node deformation, not merely support reactions. Negative-axis and reversal controls, invalid physical datum, missing/edited load binding, removal and second-order rejection are explicit. Desktop browser interaction is a separate integration replay.
