# Motors — specs, geometry, behaviour

Source of truth for numbers: `data/components.json → motors`. This file adds geometry
descriptions, selection guidance and behaviour you must design around.

## Selection guide
| Need | Pick | Why |
|---|---|---|
| Small 2WD toy / learning bot | TT motor 1:48 + 65 mm wheel | Cheap, fits everything, ~0.3 m/s |
| Compact, precise small bot | N20 (100–300 rpm) + encoder | Tiny, metal gears |
| 1–5 kg rover | JGA25-370 or JGB37-520 + encoder | Real torque, metal gearbox, encoders |
| Positioning (CNC, printer, camera slider) | NEMA17 + TMC2209 | Open-loop precision, silent |
| Slow precise low-torque (dial, valve, blinds) | 28BYJ-48 + ULN2003 | Cheap, self-locking-ish gearbox |
| Joint, 0–180° | SG90 (≤1.5 kg·cm) / MG996R (≤7 kg·cm real) / DS3218 (≤18) | Built-in position loop |
| Fast spin (prop, wheel 5000+ rpm, flywheel) | BLDC 2212/2207 + ESC | Power density |
| Smooth direct-drive (gimbal, balancing) | Gimbal 2804 + SimpleFOC + AS5600 | No gearbox backlash |

## Steppers

### NEMA17 (most common)
- Face: 42.3 mm square, chamfered corners. 4× M3 tapped holes on a **31.0 mm square**,
  ~4.5 mm deep. Pilot boss **Ø22.0 × 2.0 mm** — make the plate hole Ø22.4 for location.
- Shaft Ø5 mm with D-flat (0.5 mm deep), ~24 mm long from face. Body length 20–60 mm.
- Wires: 4 used. **Coil pairs differ by vendor.** Find pairs with a multimeter (≈1–4 Ω between
  pair ends) or by shorting two wires — shaft gets hard to turn = same coil.
- Torque vs speed: holding torque is at 0 rpm. Usable torque drops sharply above
  ~300–600 rpm (at 12 V) — higher supply voltage (24 V) extends the curve.
  Rule: size for **40–50 % of holding torque** at your working speed.
- Microstepping improves smoothness, **not** usable resolution under load; incremental torque
  per microstep at 1/16 is ~10 % of full step.
- Mounting plate: ≥3 mm thick PLA/PETG, 5 mm for belt tension loads. Slot the holes
  (±3 mm) if a belt is tensioned by moving the motor.

### NEMA14 / NEMA23
- NEMA14: 35.2 mm, M3 on 26 mm, boss Ø22. Light-duty extruders, small arms.
- NEMA23: 56.4 mm, Ø5 through holes on 47.14 mm, boss Ø38.1 × 1.6. Needs 3–4 A driver
  (TB6600/DM542), not A4988.

### 28BYJ-48 (geared, 5 V unipolar)
- Ø28 × 19 mm can, two tabs with Ø4.2 holes **35 mm apart**. Shaft is **offset 8 mm** from can
  centre toward the tab side opposite the wire box. Shaft Ø5 with two flats (3.0 mm across),
  ~10 mm long, on a Ø9 boss.
- Wire box sticks out ~17 × 15 mm on one side → leave clearance in housings.
- 2038 full steps/rev (gear 63.68:1, **not exactly 64**: clocks drift if you assume 2048).
- Real max ~15 rpm; faster → it hums and stalls. Stepping order for ULN2003: IN1-IN3-IN2-IN4
  in the Arduino `Stepper` library (wrong order = vibrates/one direction only).
- Can be converted to bipolar (cut the red-wire trace) for ~2× torque with an A4988.

## Servos

### Geometry pattern (all "standard" and "micro" hobby servos)
```
        horn ──┐  ← shaft offset toward one end ("shaft_from_end")
   ┌───────────o────┐
 ══╪════════════════╪══   ← mounting tabs (flange), holes at tab_hole_spacing
   │                │      tab_bottom_from_base = height from case bottom to tab underside
   │    case body   │
   └────────────────┘
```
- Mounting cut-out for a panel mount: body L + 0.4 × W + 0.4; holes at tab spacing.
- SG90: body 22.8 × 12.2 mm (clones 22.2–23.0), tab holes 27.8 mm apart, Ø2.0 (use M2 self-tap
  → print Ø1.7), shaft 5.9 mm from end, 21-tooth spline (MG90S: 20T, not interchangeable).
- MG996R: 40.7 × 19.7 × 42.9 mm, tabs 54.5 mm long, 4 holes on 49.5 × 10 mm, Ø4.5, 25T spline.
  Same footprint: MG995, DS3218, most "standard" servos.

### Behaviour
- Stall current: SG90 ~0.65 A, MG996R ~2.5 A, DS3218 ~3 A **each** — at power-on all servos jump
  to position simultaneously → sum of stall currents → brownout (see troubleshooting/power.md).
- Pulse 500–2500 µs at 50 Hz. Many SG90s hit end-stops beyond ~550/2350 µs and buzz →
  calibrate per servo, store min/max.
- Holding a load = continuous current. A servo arm at stall for > a few seconds heats and
  dies; design so that rest poses are low-torque.
- Torque spec is at the spline: for an arm of length L (cm) carrying mass m (kg), required
  torque ≈ m·L + arm_mass·L/2 (kg·cm). Keep ≤ 60 % of rated stall (≤ 50 % for clones).
- Continuous-rotation (360°) servos: 1500 µs = stop, but true stop point drifts; trim the pot.

## DC gearmotors

### TT "yellow" motor
- Plastic gearbox ~70 × 22.5 × 18.8 mm, dual output shaft (both sides), **double-D shaft
  5.4 mm across round / 3.7 mm across flats**.
- Two Ø3 through holes for M3 × 30 screws; small alignment peg. Hole positions vary by
  vendor — use the `tt_motor` module and measure (`verify`).
- 1:48 → ~200 rpm @ 6 V no load, ~0.8 kg·cm stall. On 2× AA it is ~60 % of that.
- Speeds between two "identical" TT motors differ 10–20 % → robot curves; needs encoders or
  closed-loop compensation if straight driving matters.

### N20
- Gearbox 12 × 10 mm, motor can 12 × 10 (flatted round) × 15 mm, 3 mm D-shaft 10 mm.
  2× M1.6 holes on gearbox face 9 mm apart. With encoder: +8.5 mm length, 6-pin JST-SH/1.25.
- Ratio set per rpm option; motor-side encoder 7 PPR (or 14) × ratio × 4 for quadrature.

### JGA25-370 / JGB37-520
- JGA25: Ø25 gearbox, centred 4 mm D-shaft, 2× M3 on 17 mm. Light rover.
- JGB37-520: Ø37 gearbox, **offset** 6 mm D-shaft (7 mm off centre), 6× M3 on 31 mm PCD.
  Encoder: 11 PPR motor side → output counts = 11 × ratio × 4 (e.g. 1:30 → 1320 counts/rev).
- Use a clamp or L-bracket that supports the gearbox, not just the face screws, under
  side-load from heavy wheels.

## BLDC
- 2212 outrunner: M3 on 16 × 19 mm, 3.17 mm shaft (prop adapter). **Bell rotates** — leave
  ≥1 mm radial clearance around Ø28 bell and route wires away.
- Needs ESC + arming sequence; ESC brakes/beeps if throttle not at min on power-up.
- Gimbal motors (high phase resistance) are run with FOC drivers (SimpleFOC mini,
  DRV8313) for robotics; not with drone ESCs.

## Electrical behaviour to design around (all brushed DC)
- **Stall current ≈ V / R_winding**, drawn at every start and every direction reversal.
- **Back-EMF and brush noise** reset MCUs → 100 nF ceramic across terminals (+ 2× 100 nF to
  case for noisy motors), twisted leads, separate supply rail.
- Speed ∝ voltage; torque ∝ current. PWM 15–25 kHz is silent; low frequency (490 Hz Arduino
  default) whines but gives better low-speed torque on cheap drivers.
