# Controller boards (brief — dimensions & enclosure details)

Numbers: `data/components.json → boards`.

## Arduino Uno R3 — enclosure drawing in words
- PCB 68.6 × 53.3 mm (2.7" × 2.1"), 1.6 mm thick.
- Holes Ø3.2 (M3) at, from lower-left corner (USB/DC jack on the LEFT edge):
  (13.97, 2.54), (15.24, 50.8), (66.04, 7.62), (66.04, 35.56).
  Note: the hole near the headers at (15.24, 50.8) is cramped — use M2.5 or skip it.
- USB-B overhangs left edge by ~6.4 mm, y 31.8–43.8, 10.9 mm tall.
- DC jack overhangs ~1.9 mm, y 3.3–12.2, 11 mm tall.
- Female headers top 8.5 mm above PCB. Shields add ~12 mm per layer.
- Enclosure: standoffs ≥ 3 mm (solder joints underneath), USB & jack cut-outs +1 mm
  each side, lid clearance ≥ 20 mm with jumper wires.
- Electrical: 20 mA per pin (40 abs max), 200 mA total; 5 V reg ~500 mA from VIN 7–12 V
  (hot above 9 V with load). USB 500 mA polyfuse.

## Arduino Nano
- 43.18 × 17.78 mm, rows 15.24 mm apart (0.6"), 4× Ø1.8 corner holes. Clones: CH340 USB,
  "old bootloader" setting needed for upload on many.

## Mega 2560 — Uno holes + (90.17, 50.8), (96.52, 2.54); 101.6 × 53.3 mm.

## ESP32 (quick reference only)
- DevKitC 38-pin: 54.4 × 27.9, rows 25.4 mm apart (does not fit one breadboard).
  DOIT 30-pin: 51.5 × 28.3, rows 22.86 mm.
- Avoid for general IO: GPIO 6–11 (flash), 0/2/12/15 (strapping), 34–39 input-only no
  pull-ups, ADC2 unusable with WiFi. Peripherals: LEDC (PWM), MCPWM (motors),
  PCNT (encoders) — use them.
- ESP32-CAM: 27 × 40.5 mm; needs 5 V ≥ 1 A; camera ribbon ~21 mm; antenna end keep plastic thin,
  no metal.

## Raspberry Pi 4/5
- 85 × 56 mm, 3 mm radius corners. 4× Ø2.75 (M2.5) on **58 × 49 mm**, 3.5 mm from the left
  and bottom edges (GPIO header on the top long edge).
- Pi 5 needs 5 V 5 A for full USB power; under-voltage throttles silently.
- GPIO 3.3 V only, not 5 V tolerant.

## Pi Zero 2 W — 65 × 30, holes 58 × 23 at 3.5 inset.
## Pi Pico — 51 × 21, holes Ø2.1 on 47 × 11.4 mm, rows 17.78 mm apart.
## Wemos D1 mini — 34.2 × 25.6 mm. XIAO — 21 × 17.8 mm.
