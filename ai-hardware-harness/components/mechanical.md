# Mechanical hardware

Numbers: `data/components.json → mechanical`.

## Fasteners (metric) — printed-hole sizes
| | Clearance | Self-tap into plastic | Socket head Ø × h | Nut AF × h | Heat insert hole |
|---|---|---|---|---|---|
| M2 | 2.4 | 1.7 | 3.8 × 2 | 4.0 × 1.6 | 3.2 |
| M2.5 | 2.9 | 2.2 | 4.5 × 2.5 | 5.0 × 2.0 | 3.5 |
| M3 | 3.4 | 2.7 | 5.5 × 3 | 5.5 × 2.4 | 4.0 (5.7 long) |
| M4 | 4.5 | 3.6 | 7.0 × 4 | 7.0 × 3.2 | 5.6 |
| M5 | 5.5 | 4.5 | 8.5 × 5 | 8.0 × 4 | 6.4 |
Values are for the **printed CAD diameter** on a calibrated 0.4 mm-nozzle FDM printer. Tune with
`cad/examples/tolerance_test.scad`.

- Counterbore: head Ø + 0.6, depth head h + 0.3.
- Nut trap: hexagon AF + 0.3 (across corners = AF/cos30°), depth h + 0.3. Side-entry slot
  width = AF + 0.3.
- Heat-set inserts: boss wall ≥ 1.6× insert OD, hole depth = insert length + 1 mm.

## Bearings
`[bore, OD, width]`: 623 3/10/4 · 624 4/13/5 · 625 5/16/5 · **608 8/22/7** · 688 8/16/5 ·
6001 12/28/8 · LM8UU 8/15/24.
- Press-fit pocket: OD + 0.05 to + 0.15 (printer dependent). Add a 0.4 mm lead-in chamfer.
- Shaft through printed part: bore + 0.2 (sliding), bore + 0.05 (snug), or use a bearing.
- Never rely on a printed hole as a bearing surface for continuous rotation under load.

## Belts & pulleys (GT2)
- Pitch 2 mm; pitch diameter = teeth × 2 / π (20T = 12.73 mm). Linear travel per rev =
  teeth × 2 mm (20T → 40 mm; steps/mm at 1/16 = 200·16/40 = 80).
- Belt 6 mm wide, 1.38 mm thick. Belt clamp: tooth-profile channel 1.0 deep or a zig-zag
  path; idlers 20T toothed or 3 mm bore smooth Ø ≥ 12 mm.

## Lead screws (T8)
- 8 mm, 4-start, 8 mm lead (some 2 mm lead single-start). Nut: flange Ø22, body Ø10.2,
  4× Ø3.5 on 16 mm PCD. Steps/mm at 1/16 = 3200 / 8 = 400.
- Use a flexible coupler (Ø19 × 25) — rigid couplers with misaligned printed mounts cause
  binding / wobble.

## Wheels
- TT wheel Ø65 × 26. N20 wheel Ø32–43. Ball caster 12 mm (total height ~15) or 1" metal.
- **Design rule (level chassis):** ground clearance of the plate underside =
  wheel radius + (distance the axle sits BELOW the plate underside)
  (subtract instead if the axle is above the underside, e.g. motors on top of the plate). The caster (+ any spacer) must equal
  that clearance. Make the spacer a parameter; `robot_calc.py` and the chassis example
  compute it.
