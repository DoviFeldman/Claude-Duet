# Electrical design rules

## Power architecture (default for any robot)
```
Battery ─┬─ fuse/switch ─┬─ Motor driver VM (+100–470 µF bulk at driver)
         │               ├─ Servo buck 5–6 V (+470–1000 µF at servo bus)
         │               └─ Logic buck 5 V ─ MCU 5V/VIN (MCU's own LDO → 3.3 V)
         └─ GND star point ─ all grounds return here (motor GND heavy wire)
```
1. **Common ground** between every module that shares a signal. Missing ground = #1 cause of
   "motor driver does nothing / random".
2. **Separate rails** for motors/servos and logic. Never power servos/motors from the
   MCU 5 V pin or USB.
3. Decoupling: 100 nF at every IC/module VCC; bulk electrolytic at each motor driver.
4. Fuse at the battery (1.5× expected max continuous). Reverse-polarity: keyed connectors or
   a P-MOSFET ideal diode.
5. Main switch rated for stall current of all motors.

## Logic levels
| From → To | Do |
|---|---|
| 5 V output → 3.3 V input (ESP32, Pi, Pico) | Divider 1 k / 2 k, or 74LVC245 / BSS138 shifter |
| 3.3 V output → 5 V input | Usually OK (5 V TTL VIH = 2.0 V): L298N, TB6612, A4988, relays (opto). **Not OK** for WS2812 at 5 V (use 74AHCT125) and some 5 V CMOS (VIH 3.5 V) |
| I2C mixed 3.3/5 V | BSS138 bidirectional shifter; or pull-ups to 3.3 V only if 5 V devices accept 3.3 V high |

## I2C
- Pull-ups: 4.7 kΩ @ 100 kHz short bus; 2.2 kΩ @ 400 kHz or longer bus. Many modules carry
  their own 10 k/4.7 k — 5+ modules in parallel = too strong (< 1 kΩ) → disable some.
- Bus length ≤ 30 cm on jumper wires; longer → lower speed, twisted pair (SDA+GND, SCL+GND)
  or P82B715/PCA9615 extender. Keep I2C away from motor wires.
- Run an I2C scanner first in every bring-up.

## Wire sizing
| Max A | AWG | mm² |
|---|---|---|
| 1 | 26 | 0.14 |
| 2 | 24 | 0.2 |
| 3.5 | 22 | 0.35 |
| 5 | 20 | 0.5 |
| 10 | 18 | 0.75 |
| 15 | 16 | 1.5 |
| 25 | 14 | 2.0 |
Voltage drop check: V = I × R; copper 22 AWG ≈ 53 mΩ/m. 3 A over 0.5 m round trip of 22 AWG
drops ~0.16 V — fine; the Dupont contacts are worse.

## Noise
- Motors: 100 nF ceramic across terminals (soldered at the motor), twisted motor leads,
  ferrite optional. Flyback diodes are built into H-bridge ICs; needed on relays/solenoids.
- Keep signal wires away from motor/stepper wires; cross at 90°.
- Long sensor lines (> 50 cm): shielded or twisted with GND, RC filter 1 k/100 nF on slow
  signals, Schmitt trigger inputs for encoders/limits.
- Limit switches: wire NC to GND with INPUT_PULLUP (broken wire = triggered = safe).

## ADC
- Battery monitor: divider so V_max → 90 % of ADC range; 100 nF at ADC pin; ESP32 ADC is
  non-linear (use `analogReadMilliVolts`) and ADC2 is blocked by WiFi.

## Safety
- LiPo: low-voltage cutoff in firmware + BMS; never charge unattended; strap down.
- Motors start in a known-off state: set driver pins LOW / enable inactive in `setup()`
  **before** enabling the driver. Steppers: EN high until homed.
- E-stop cuts motor power, not the MCU.
