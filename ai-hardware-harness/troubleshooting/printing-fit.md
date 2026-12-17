# Printing, fit & mechanical — known failures

### X1. Screw holes too small / M3 won't go through
- **Cause:** printed holes shrink 0.1–0.3 mm; low `$fn` polygons are inscribed (smaller).
- **Fix:** use harness `hole()` (adds HOLE_COMP, $fn ≥ 48) or design 3.4 mm for M3 clearance;
  drill out 3.2 → 3.5 if needed. Tune with tolerance coupon.

### X2. Bearing/servo/PCB won't fit pocket — elephant's foot on the first layer
- **Fix:** 0.4 × 45° chamfer on bottom inside edges; reduce first-layer squish; or flip part.

### X3. Part fits, but snaps at the mounting tab
- **Cause:** load across layers. **Fix:** reorient print; increase wall count; fillets;
  thicker tab (≥ 3 mm for M3 under load).

### X4. Motor mount deforms after a few hours — PLA creep/heat from stepper (70 °C).
Fix: PETG/ASA, metal spacer between motor face and plastic, lower current.

### X5. Wheel slips on motor shaft
- **Cause:** printed press-fit on D/double-D shaft wears.
- **Fix:** D profile with 0.1 clearance + M3 set screw against flat (captive nut), or metal hub
  bolted to printed wheel; TPU tyre for grip.

### X6. Robot chassis sags / wheels toe-in
- **Cause:** thin plate (≤ 3 mm PLA), motors cantilevered.
- **Fix:** ribs (height 8–10 mm, 2 mm thick) under the plate, motor clamp that supports both
  ends of the gearbox, plate ≥ 4 mm or box section.

### X7. Gears skip / bind
- **Cause:** printed module too small (< 1.0), no backlash, centre distance error.
- **Fix:** module ≥ 1.0 (1.5 better), add 0.1–0.2 mm backlash (centre distance + 0.1),
  herringbone for PLA, mount on bearings not printed holes.

### X8. Lid doesn't close / boxes don't stack — accumulated tolerance; sliding fit 0.25 per side,
and check that cable bundles & connector plugs (bigger than sockets) were modelled.

### X9. Holes for horizontal shafts oval — teardrop profile or print vertically; ream.

### X10. Heat-set inserts crooked / pull out — hole too big or too shallow; boss wall too thin;
use a tip that matches insert size and a flat plate to press it square.

### X11. Overall dimension off on large parts — shrinkage (ABS/ASA 0.5–0.8 %), belt tension /
steps per mm calibration; print a 100 mm calibration bar.

### X12. Sensor sees the chassis (HC-SR04/ToF/IR line sensors)
- **Fix:** keep sensor cone (HC-SR04 ±7.5°, VL53L0X ±12.5°) clear of chassis/wheels — model
  the cone (`sensor_cone()` in harness.scad) and check intersection.
