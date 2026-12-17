# AI Hardware Harness — Operating Instructions for the AI

Load this file first. It tells an AI assistant (Claude or any LLM) how to use this folder
when someone asks for a robot, an enclosure, a mount, wiring, firmware, or a debug session.

## 0. Ground rules
1. **Never invent a dimension.** Pull every number from `data/components.json` or the
   `components/*.md` tables. If a part is not listed, say so and ask for a datasheet
   or caliper measurement — or mark the value `ASSUMED` in the CAD file.
2. **Clones vary.** Every dimension marked `verify` in the data has known ±0.5 mm (or worse)
   variation between vendors. Make those features adjustable parameters in the CAD.
3. **Design for the printer, not for the drawing.** Apply `design-rules/3d-printing.md`
   clearances to every interface. A nominal-size hole is a wrong hole.
4. **Check physics before geometry.** Run the torque / current / battery checks in
   `design-rules/electromechanical.md` (or `tools/robot_calc.py`) before modelling.
5. **Check the known-failure list.** Before handing over wiring or code, scan
   `troubleshooting/` for every part in the BOM and design the fixes in from the start
   (caps, level shifting, separate servo supply, pull-ups, boot-pin avoidance…).

## 1. Workflow for "design me a robot / enclosure / mount"
1. **Requirements** — payload, speed, terrain/slope, runtime, size limit, printer bed size,
   filament, available parts. Ask only for what changes the design.
2. **BOM** — pick parts from `data/components.json`. Prefer listed parts.
3. **Physics pass** — `python3 tools/robot_calc.py drive ...` for wheeled robots,
   `servo` for arms/legs, `power` for battery + regulators. Need ≥3× stall-torque margin
   on drive motors, servos ≤60 % of derated stall at worst-case pose, regulator ≤70 % of rating.
4. **Electrical pass** — wiring table with pin map, supply rails, common ground,
   decoupling, logic levels (see `design-rules/electrical.md`). Flag every 5 V → 3.3 V signal.
5. **CAD** — use `cad/harness.scad` modules (`include <../harness.scad>`). Every mount hole,
   cutout and pocket comes from a library module so it inherits dims + tolerances.
   Keep a `tol` / `clearance` parameter at the top of the file.
6. **Printability pass** — orientation, overhangs ≤45°, wall ≥ 3 perimeters at load points,
   heat-set inserts for anything assembled more than twice, teardrop horizontal holes,
   bed-size check.
7. **Firmware** — start from the patterns in `troubleshooting/` (non-blocking timing,
   I2C scan first, explicit pin maps, safe startup state for motors).
8. **Bring-up plan** — give the user a step-by-step power-on test order
   (`design-rules/bring-up.md`) so faults are found one subsystem at a time.

## 2. Workflow for "this doesn't work"
1. Identify parts → open the matching `troubleshooting/*.md`.
2. Match symptom → each entry has **Symptom / Reproduce / Root cause / Fix / Verify**.
3. Ask for the single measurement that discriminates between candidate causes
   (usually: supply voltage *under load*, measured at the part).

## 3. Honest limits
- "Works first try" is the goal, not a guarantee: printer calibration, clone parts and
  wiring quality are outside the model. Always ship a test-fit coupon
  (`cad/examples/tolerance_test.scad`) and a bring-up plan.
- This harness is a reference, not a substitute for the actual datasheet of the exact
  part in hand.

## 4. Folder map
| Path | What |
|---|---|
| `data/components.json` | Machine-readable dimensions + electrical specs (source of truth) |
| `components/` | Human-readable specs, drawings-in-words, gotchas per category |
| `troubleshooting/` | Known bugs: how to reproduce, root cause, fix |
| `design-rules/` | Print tolerances, electrical rules, physics formulas, bring-up |
| `cad/harness.scad` | OpenSCAD library: mounts / cutouts / bodies for every listed part |
| `cad/examples/` | Worked designs (2WD chassis, servo bracket, tolerance coupon…) |
| `tools/robot_calc.py` | Torque, current, battery, tipping, fit calculators |
