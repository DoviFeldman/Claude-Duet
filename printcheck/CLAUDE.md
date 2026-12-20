# printcheck: slice before you print

Whenever the user asks for something to be 3D designed/printed, do not hand over a model until it
has been sliced and checked with this harness and the report says **READY TO PRINT** (or every
remaining WARN has been consciously accepted and explained to the user).

## Setup (fresh session)

```bash
./setup.sh                       # stock OrcaSlicer + profiles + Python deps (~2 min)
```
The diagnostics-enabled OrcaSlicer (see `orca-patch/`) is used automatically when installed at
`/opt/orca-custom`. `setup.sh` installs it from the `printcheck-bin` branch of this repo. To rebuild it
(e.g. for a newer OrcaSlicer), run `build-tools/build_custom_orca.sh` (2-3 h, in the background).
Without it, printcheck still works with the stock binary but loses the geometric diagnostics
(floating region locations, overhang reach, bridge spans, lost features).

## Design loop

1. Model in code (OpenSCAD `openscad -o part.stl part.scad`, or Python/trimesh/manifold3d).
   Keep the CAD source; units are millimeters.
2. `./printcheck.sh part.stl [--support on|off] [--set key=value ...] [--rotate-x 90]`
3. Read `part.printcheck/report.md`. Look at the images it lists with the Read tool
   (`overview.png` side views, `first_layer.png`, one image per problem layer with the region boxed).
4. Fix the *design* first (thicker walls, chamfers instead of flat overhangs, split parts, better
   orientation), settings second (supports, brim, wall count). Re-run until READY TO PRINT.
5. Deliver: the STL/3MF, the CAD source, the exact printcheck command line (printer/process/
   filament/overrides) and the summary (time, grams, any accepted warnings).

## Printer / material

The user's printer: **Bambu Lab A1 mini, 0.4 nozzle, PLA** (180×180×180 mm bed). This is the default.

Defaults live in `config.json` (`defaults`); put the user's real setup in `config.local.json`
(same keys, overrides config.json). List presets:
`./printcheck.sh --list machine --printer "P1S"`, `--list process --process "0.20mm"`,
`--list filament --filament "PLA"`.

## What gets checked

| Source | Checks |
|---|---|
| Mesh (trimesh) | open/non-manifold edges, inverted normals, units (cm/inch mistakes), bed/height fit, wall thickness by ray casting with thin-spot locations, tall/narrow topple ratio, separate bodies, **members poking through a flat plate** (a strut/peg/ball that comes out the other face, or a bump on a face that must sit flat; `pokes_through_plate.png` circles it), flat bottom lifted off the bed |
| OrcaSlicer result.json/log | slicing errors, slicer warnings (floating regions, etc.), tree support lost branches |
| `plate_1.diagnostics.json` (patched Orca) | **connected pieces**: every part of the print that never joins the main piece (volume, where it starts, gap to the main part; `pieces.png` shows it in red), near misses between pieces (< 1 mm apart but not joined), floating regions with the gap to the model below (where, and whether support catches them), overhangs and how far they reach past the layer below, bridge spans, cross sections with no extrusion (features too thin to exist in the print), fragile slender islands, first-layer contact area |
| Joint audit (`joints.py`, on `plate_1.slices.json` from the patched Orca) | the part rebuilt as 0.4 mm voxels from the slicer's own layers: **dead-end members** (struts that leave a node and end in mid-air, `dead_end_member.png` zooms in), **member gaps** (two members pass < ~3 mm apart without joining there), stubs |
| G-code | extrusion outside the bed, sustained volumetric flow over the filament limit, nozzle temps out of range, warp-prone material without brim |
| statistics.json | print time, filament per feature, support-to-model ratio, cooling slowdown layers |

Severity: BLOCKER (will fail / missing geometry) > ERROR (very likely visible defect) > WARN > INFO.
Exit code: 3 = DO NOT PRINT, 2 = FIX RECOMMENDED, 0 otherwise.

Thresholds are in `config.json` → `thresholds` (mm / mm²).

## Designing trusses, lattices and frames (rules that make joint defects impossible)

Joint defects (struts that stop short of a node, lattices that float next to a plate, members that pass 1 mm
apart) come from placing members by eye. Never do that:

1. **Build lattices as a graph** with `printcheck.designkit.truss` (`Truss`, `octet_lattice`, `box`): nodes +
   struts, every strut node-to-node. Clip to the shape with `inside=`, add the plates as `solids`, call
   `anchor_inside_solids()` then `prune()` (removes struts left hanging by the clip), then `build(radius)`.
   `build` raises `TrussError` listing every dead end, floating group, unburied anchor and near miss with
   coordinates, and returns ONE watertight body (manifold3d union). Example: `examples/truss_bracket.py`.
2. **Bury every joint**: a member that meets a plate or another member must overlap it by >= its radius
   (union, never "touching"). Lattice nodes on a plate go *inside* the plate, not on its surface.
3. **Members either meet or stay >= 3 mm apart (surface to surface).** Nothing in between: the slicer audit flags closer gaps.
4. **Keep screw holes reachable**: leave a clear column over every hole (the original T2 lattice covered two of
   its four screw holes).
5. Run printcheck. `dead_end_member`, `member_gap`, `piece_not_attached` and `pokes_through_plate` must all be
   gone before delivery.

For a mesh without its source (someone else's STL), `./printcheck.sh part.stl --fix` extends each dead-end strut
along its axis to the member it was aimed at, flattens bumps poking through a mounting face, and re-checks (up
to 3 rounds) into `part.fixed.stl`. Struts that point at nothing are listed for you to remove or reroute.

## Reading the "doesn't fit together" findings

- `piece_not_attached` (BLOCKER): a piece starts in mid-air and never joins the rest, e.g. a lattice
  modelled next to the bracket instead of into it. Supports would only hold it until it falls off.
- `separate_piece`: a piece stands on the bed but never joins the main part (fine if you meant two parts).
- `near_miss`: two pieces pass within 1 mm of each other without merging. Make them overlap by 1 mm or more.
- `pokes_through_plate` (ERROR): something sticks out a few mm on the far face of a plate and continues
  behind it, e.g. a support strut whose end comes through the phone face, or a dome on a wall-mount back.
  It is tuned for low, round caps; tall ribs, hooks and lips on a face are treated as designed.
- `dead_end_member` (ERROR): a slender member leaves a node and ends in air - typically a lattice strut aimed at a
  node it never reaches. Each tip is listed in bed and model coordinates (`joints.json`).
- `member_gap` (ERROR <= 2.5 mm, else WARN): two members pass close without joining near that spot.
- Always look at `pieces.png` / `pokes_through_plate.png` / `dead_end_member.png` when they exist: they make these obvious.

## Things printcheck cannot know

Fit between mating parts (check clearances yourself: 0.2-0.3 mm per side for sliding fits on a
0.4 nozzle), load-bearing strength direction (layers are weakest in Z tension), tolerances of
holes (print ~0.1-0.2 mm undersized), and whether the user's printer is calibrated.
