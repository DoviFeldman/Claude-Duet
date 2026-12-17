# 3D-printing design rules for parts that must fit first time

Assumes FDM, 0.4 mm nozzle, 0.2 mm layers, calibrated e-steps/flow. Print
`cad/examples/tolerance_test.scad` once per printer/filament and update `TOL`.

## Clearances (per side unless noted → applies to diameter as 2×)
| Fit | Gap per side | Example |
|---|---|---|
| Press (permanent) | 0.05–0.10 | bearing OD in pocket, magnet |
| Snug (hand push) | 0.15 | sensor PCB in slot, servo in pocket |
| Sliding | 0.20–0.25 | lid, drawer, pin in hinge |
| Loose / print-in-place | 0.35–0.50 | print-in-place hinge |

- **Vertical holes print undersized** by ~0.1–0.3 mm on diameter (polygon + over-extrusion).
  The harness module `hole(d)` adds `HOLE_COMP` (default 0.2) and uses `$fn` high enough.
- **Horizontal holes** (axis parallel to bed) sag at the top → use teardrop shapes
  (`teardrop()` module) or orient vertically.
- **Elephant's foot**: first layer squishes out 0.2–0.4 mm → 0.4 × 45° chamfer on bottom
  edges of anything that mates (`chamfer_bottom` option).
- Outer dimensions print ~0.0–0.1 mm oversize; slots ~0.1–0.2 undersize.
- Shrinkage: PLA ~0.2 %, PETG ~0.4 %, ABS/ASA 0.5–0.8 % — matters over 100 mm.

## PCB mounting
- Standoffs: OD = 2.2× screw, height ≥ 3 mm (under-board solder joints ~2 mm).
- Prefer heat-set insert or self-tap holes over loose nuts in tight spaces.
- Snap-fit PCB rails: slot width = PCB thickness (1.6) + 0.3; lip 0.8 mm.
- Keep 1 mm clearance around PCB outline; 2 mm around through-hole parts.
- Connector cut-outs: connector size + 0.5 per side; USB plugs are bigger than the
  socket (USB-C plug overmold ~12.4 × 6.5, micro-B ~11 × 7.5, USB-B plug ~16 × 12).

## Motor & servo mounts
- NEMA17 plate: centre hole Ø22.4 (boss locates), 4× M3 clearance Ø3.4 on 31 mm.
  Plate thickness + washer such that M3 engagement ≤ 4.5 mm.
- Servo pockets: body + 0.3 per side, tab ledge at `tab_bottom_from_base`, screw holes
  pilot (Ø1.7 for SG90, Ø3.6 for MG996R self-tap, or Ø4.5 clearance + nut).
- Servo horns: never print splines — use the metal/plastic horn and screw your part to
  the horn with its supplied screws; print a pocket matching the horn outline (+0.2).
- Motor shafts into printed hubs: D-flat profile + 0.1, plus an M3 set screw in a captive nut.
  Printed press fits on round shafts **will slip**.

## Strength
- Layers are weakest in Z (tension across layers ≈ 50 % of in-plane). Orient so loads put
  layers in compression / shear in-plane, e.g. print motor brackets lying on the side that
  makes the bending load in-plane.
- Load-bearing walls: 4 perimeters (≈ 1.6–1.8 mm) min; infill 30–40 % gyroid; screw bosses
  100 % (or ≥ 5 perimeters).
- Fillet internal corners r ≥ 1 mm on brackets — stress concentrators crack first.
- **PLA creeps** under sustained load and softens at ~55 °C: hot cars, motors (> 60 °C
  under stall), LM2596s under load. Use PETG/ASA near heat.
- Threads printed directly: only ≥ M8; for M3–M6 tap a 'tap_plastic' hole or use inserts.

## Printability checklist
- Overhangs ≤ 45°, bridges ≤ 10 mm (or design sacrificial layer / chamfers instead of
  flat ceilings).
- Minimum wall 1.2 mm (3 lines), minimum feature 0.8 mm, text ≥ 0.6 mm deep & ≥ 5 mm tall.
- Fits the bed: check bounding box against bed (common 220 × 220, 256 × 256 Bambu,
  180 × 180 mini). Split big chassis with dovetails or M3 joints.
- Holes for wires: Ø ≥ 1.5× connector width (Dupont 2.54 × N + 1 mm), or slots.
- Supports: avoid inside cavities (impossible to remove); design flat face down.

## Materials quick pick
| Use | Material |
|---|---|
| Prototype, indoor brackets | PLA |
| Motor mounts, outdoor, snap fits | PETG |
| Hot (> 80 °C), UV | ASA/ABS |
| Tyres, bumpers, vibration mounts | TPU 95A |
| Gears under load | PETG / PA (nylon) / PA-CF |
