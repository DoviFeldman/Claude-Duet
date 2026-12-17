# Bring-up order (give this to the user with every design)

Power each subsystem separately so a fault damages one part and is identified immediately.

1. **Test-fit print**: tolerance coupon + one motor mount + one PCB standoff set. Adjust
   `TOL` before printing the full chassis.
2. **Dry wiring check** (no battery): continuity of GND network; no short between each
   rail and GND (multimeter > 100 Ω typical).
3. **Regulators alone**: battery → each buck, no load. Set and measure outputs
   (logic 5.0–5.2 V, servo 5.0–6.0 V). Label them.
4. **MCU alone** on logic rail: upload blink + serial print of battery ADC.
5. **I2C scan** with all I2C modules connected — compare addresses to the expected list.
6. **Each sensor** with its own minimal test sketch; record readings at known distances/angles.
7. **Motor driver without motors**: measure OUT voltages with PWM sweep.
   Steppers: set Vref now (motor disconnected — and never connect/disconnect under power).
8. **One motor**, wheels off the ground, slow PWM, forward/reverse; confirm direction
   convention. Swap leads in software map, not with re-soldering.
9. **All motors simultaneously** with full-speed reversal: watch MCU for resets
   (brownout) — scope/multimeter on logic rail. If it resets → see troubleshooting/power.md.
10. **Servos**: one at a time with centre (1500 µs) before attaching horns; mount horn at
    centre; set software limits before attaching linkages.
11. **On the ground**: low speed, then full routine. Log battery voltage under load.
