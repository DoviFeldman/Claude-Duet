# Truss brackets from the 3D design factory, checked and repaired

Checked with printcheck (Bambu Lab A1 mini, 0.4 nozzle, Generic PLA, tree supports on). The sources of these
designs were not available, so the factory's preview meshes (decimated to ~40k triangles) were used.

| Model | Joint defects found | After repair | Files here |
|---|---|---|---|
| T2 octet truss (batch 2) | lattice not attached at all (26% of the part floating 4 mm off the bracket), 6 dead-end struts, dome on wall face | fixed joints; 2 small node bottoms still start mid-air | rebuild: `T2_octet_truss_rebuilt.stl` |
| T2 octet truss (batch 3) | 4-6 diagonal struts stop short of their nodes, 1.6 mm dome on the wall-mount face | **printable with caveats** (3.8 h, 67 g) | `batch3_T2_truss.fixed.stl` |
| T2 rebuilt with `designkit.truss` | none (connected by construction, screw holes kept clear) | **printable with caveats** (5.1 h, 87 g with supports; 4.0 h, 71 g without) | `T2_octet_truss_rebuilt.stl` |
| T1 bone (batch 2 and 3) | dome bulging 1.6 mm out of the wall-mount face | **printable with caveats** (2.9 h, 70 g) | `batch2_T1_bone.fixed.stl`, `batch3_T1_bone.fixed.stl` |
| T4 foam (batch 2) | 33 dead-end struts, 7 member gaps, 2 loose pieces, wall-face dome | dead ends + loose pieces fixed; 2 gaps and paper-thin walls left | needs regeneration |
| T4 foam (batch 3) | 7 dead-end struts, wall-face dome | joints fixed; 1 node bottom starts mid-air | needs a support blocker or regeneration |
| T5 bone-foam B (batch 3) | 1 dead end, 1 member gap, 6 bumps on the wall face | dead end + bumps fixed; 2 floating node bottoms, 1 cantilever | needs regeneration |
| T3 rib (batch 2) | 50 dead ends on paper-thin fins (decimation garbage) | not repairable from the preview mesh | needs regeneration |
| Bone-foam shelf brackets A/B | 1 dead end each | joints fixed; a layer of lost thin geometry at z~17 | needs regeneration |

The dome on the wall face was in every bracket: the bracket would rock on the wall instead of sitting flat.
Regenerate the rest from source with the rules in `../CLAUDE.md` ("Designing trusses, lattices and frames").
