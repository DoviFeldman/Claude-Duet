# Power — known bugs

### P1. Random resets/brownouts (ESP32 "Brownout detector was triggered")
- **Reproduce:** ESP32 on USB from a laptop, start WiFi + one servo → reset loop.
- **Cause:** WiFi TX spikes ~500 mA; servo/motor inrush; thin USB cable; AMS1117 dropout.
- **Fix:** 5 V ≥ 1 A supply; 470–1000 µF + 100 nF near the 3.3 V/5 V pin; servos on separate
  rail; good cable. Do **not** just disable the brownout detector (corrupts flash writes).
- **Verify:** scope 3.3 V rail: dips stay above 3.0 V during WiFi connect + motor start.

### P2. Arduino resets when servo moves (powered from Arduino 5 V)
- **Cause:** USB 500 mA limit / onboard reg; servo stall 0.65–2.5 A.
- **Fix:** external 5–6 V supply for servos, common GND.

### P3. Buck converter fried the board on first power-up
- **Reproduce:** connect LM2596 out-of-box: output ≈ input (e.g. 12 V into a 5 V MCU).
- **Fix:** adjust with no load first, measure, then connect. Lock pot with a dab of glue.

### P4. Buck converter output fine at no load, collapses under motor load
- **Cause:** module over-rated ("3 A" = 1.5 A realistic), input voltage too close to output
  (dropout ~1.5 V for LM2596), undersized input wires.
- **Fix:** XL4015 / 10 A module; keep Vin ≥ Vout + 2 V; derate to 50–70 %.

### P5. Battery shows full voltage but robot dies when motors start
- **Cause:** high internal resistance (AA alkaline, old cells, 9 V battery, cheap "9900 mAh"
  18650 fakes), BMS over-current cutoff on inrush.
- **Fix:** real Li-ion (Samsung/LG/Molicel) or LiPo with C-rating; BMS rated ≥ total stall;
  measure voltage **under load**.

### P6. Everything works on USB, nothing on battery (or vice versa)
- **Cause:** no common ground between battery-side and logic-side; Vin pin needs ≥ 7 V (Uno);
  power switch in the wrong leg; backfeeding USB.
- **Fix:** common GND; correct input pin; diode-OR if both sources.

### P7. Strange sensor behaviour only when motors run (ground bounce)
- **Cause:** motor current returns through sensor/logic ground wires.
- **Fix:** star ground; heavy motor return wire straight to battery; logic ground connected
  at one point.

### P8. AMS1117 / 7805 too hot to touch
- **Cause:** linear loss (Vin−Vout)·I. 12 → 3.3 V at 300 mA = 2.6 W.
- **Fix:** buck pre-regulate to 5 V, or a buck 3.3 V module.

### P9. TP4056 charges forever / battery never "full"
- **Cause:** load connected while charging pulls current → termination never reached;
  Rprog set too high for cell.
- **Fix:** load-sharing circuit (P-MOSFET + Schottky) or disconnect load while charging.

### P10. Raspberry Pi lightning-bolt / throttling
- **Cause:** < 4.75 V at the board (cable drop).
- **Fix:** 5.1–5.2 V supply, short thick cable, feed 5 V on GPIO pins 2/4 from a buck set to
  5.15 V (no polyfuse protection then).

### P11. Reverse-polarity battery connection kills everything
- **Fix (design-in):** keyed connectors (XT60/JST), P-MOSFET reverse protection, fuse.

### P12. Long motor-power wires → voltage spikes destroy drivers
- **Fix:** bulk electrolytic directly at the driver (100–470 µF), low-ESR, voltage rating ≥ 1.5× supply.
