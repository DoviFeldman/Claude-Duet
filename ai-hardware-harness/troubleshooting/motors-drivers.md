# Motors & drivers — known bugs

Format: **Symptom · Reproduce · Cause · Fix · Verify**

## Steppers

### S1. Stepper vibrates/buzzes but doesn't rotate (or random direction)
- **Reproduce:** swap one wire of coil A with one of coil B (e.g. order 1A-2A-1B-2B).
- **Cause:** coil pairs mismatched. Also: step rate too high without acceleration; Vref ~0.
- **Fix:** find pairs (resistance a few Ω within a pair, open between pairs); wire pair 1 to
  1A/1B, pair 2 to 2A/2B. Start at 200 steps/s with `AccelStepper::setAcceleration()`.
- **Verify:** smooth rotation at 1 rev/s; reversing one pair reverses direction.

### S2. Motor doesn't move at all, driver cold (A4988/DRV8825)
- **Reproduce:** leave RST floating, or EN high, or no VMOT (USB only).
- **Cause:** RST/SLP not tied; EN pulled high; VMOT missing (logic power alone does nothing);
  no common GND with MCU.
- **Fix:** jumper RST↔SLP, EN → GND (or MCU LOW), VMOT 12 V with 100 µF cap, common GND.
- **Verify:** motor shaft hard to turn by hand when powered (holding torque) = coils energised.

### S3. Driver dies / burns ("it worked, I unplugged the motor, now dead")
- **Reproduce:** (don't) disconnect the motor while driver is powered → inductive kick
  destroys the H-bridge. Also: no bulk cap on VMOT with long PSU leads → LC spike over 35/45 V.
- **Fix:** never hot-plug motors; 100 µF low-ESR cap at each driver; plug driver in the right
  orientation (EN pin to EN position); keep VMOT ≤ 80 % of max (24 V on A4988 OK, 35 V not).
- **Verify:** scope VMOT at driver during fast deceleration: overshoot < 20 %.

### S4. Missed steps / position drift
- **Cause:** current too low, too fast/no accel, resonance at mid-band (~1 rev/s on NEMA17),
  mechanical binding, STEP pulse too short (DRV8825 needs ≥ 1.9 µs), driver thermal
  shutdown (cuts out after minutes, comes back when cool).
- **Fix:** Vref to 70–85 % rated; acceleration ramp; microstepping 1/16; TMC StealthChop at
  low speed / SpreadCycle at high; heatsink + fan; `delayMicroseconds(2)` pulse width.
- **Verify:** mark shaft, run 100 back-and-forth moves, mark returns to the same place.

### S5. Stepper very hot (70–80 °C)
- **Normal-ish:** steppers run hot at rated current (up to 80 °C case). PLA mounts deform.
- **Fix:** reduce Vref to 70 %; disable driver (EN high) when idle if no holding needed;
  TMC CoolStep/hold current; PETG/ASA mounts.

### S6. A4988 current wrong even though Vref "correct"
- **Cause:** clone board with Rs = 0.1 or 0.05 Ω instead of 0.068 → formula off by 1.5×.
- **Fix:** read resistor code near chip (R100 = 0.1, R050 = 0.05, R068 = 0.068) → I = Vref / (8·Rs).

### S7. TMC2208/2209 UART not responding
- **Cause:** PDN_UART needs 1 kΩ between TX and RX joined to the pin (single-wire), wrong
  address (2209 MS1/MS2 set address 0–3), or board revision with UART solder bridge open.
- **Fix:** wire RX directly, TX via 1 k, check `driver.test_connection()` (TMCStepper) = 0.

### S8. 28BYJ-48 just hums / only turns one direction
- **Cause:** coil sequence order wrong (Arduino `Stepper(2048, 8, 10, 9, 11)` — note 10 before 9),
  speed > ~15 rpm, or 5 V supply from Arduino pin sagging.
- **Fix:** use the 8-10-9-11 order or AccelStepper HALF4WIRE with pins (8,10,9,11); max speed
  ~700 half-steps/s; separate 5 V supply.

## DC motors

### D1. Motor works on bench, robot slower / doesn't move with L298N
- **Reproduce:** 4× AA (6 V) → L298N → TT motor: motor gets ~3.5–4 V.
- **Cause:** L298N drops ~2–3 V. Battery sag adds more.
- **Fix:** TB6612FNG / DRV8833 (MOSFET), or raise supply (2S Li-ion 7.4 V).
- **Verify:** measure motor terminal voltage under load.

### D2. MCU resets/freezes when motors start or reverse
- **Reproduce:** power MCU and motors from same 4×AA, reverse direction instantly at full PWM.
- **Cause:** stall current sags supply below brownout; brush noise; ground bounce.
- **Fix:** separate logic regulator or battery; 100 nF across motor terminals; 470 µF at
  driver; ramp PWM (soft start/stop over 100–300 ms); brake to stop before reversing;
  heavy GND wire from driver directly to battery.
- **Verify:** log `millis()` at boot → no new boots during a 5 min drive test.

### D3. Motor doesn't start at low PWM, then jumps
- **Cause:** static friction + gearbox; driver deadband; low PWM freq on cheap drivers.
- **Fix:** minimum PWM (map 1..255 → 70..255); kick-start pulse (100 % for 30 ms then target).

### D4. Robot doesn't drive straight
- **Cause:** motor/gearbox variance (10–20 %), wheel diameter, caster drag.
- **Fix:** encoders + PID per wheel, or calibrate a per-motor PWM scale; IMU heading hold.

### D5. TB6612FNG does nothing — **STBY floating/low**. Tie HIGH.
### D6. DRV8833 does nothing — **nSLEEP** (EEP on some boards) must be HIGH.
### D7. L298N one channel dead — ENA/ENB jumper missing or not driven HIGH/PWM.
### D8. L298N regulator/board burns at 24 V — **5V-EN jumper** left on above 12 V.
### D9. Encoder counts wrong/skips
- **Cause:** polling instead of interrupts; noise from motor wires; only one channel on
  interrupt on an Uno (only pins 2 & 3 are external interrupts).
- **Fix:** Encoder library (Paul Stoffregen) with both pins on interrupts; ESP32 PCNT
  (`ESP32Encoder` lib); 10 k pull-ups if open-collector (many hall encoders need them);
  twisted pair, 100 pF–1 nF to GND close to MCU.

## Servos

### V1. Servo jitters / twitches at rest
- **Cause:** noisy/weak supply, software PWM disturbed by interrupts (`Servo` lib on AVR with
  SoftwareSerial/NeoPixel), ESP32 using LEDC with wrong resolution, long unshielded wires.
- **Fix:** dedicated 5–6 V supply ≥ 1 A per servo + 470 µF; PCA9685 for hardware PWM;
  ESP32Servo library; `detach()` servos that don't need to hold.
- **Verify:** scope/logic analyser shows steady 50 Hz pulse; supply ripple < 0.2 V.

### V2. All servos twitch / MCU resets at power-on
- **Reproduce:** 6× MG996R on a 2 A supply → all move to initial position simultaneously.
- **Cause:** inrush = N × stall current.
- **Fix:** power servos from a high-current rail; attach and move servos one at a time with
  200 ms stagger at boot; write the start position **before** `attach()` (`servo.write(pos);
  servo.attach(pin);`) so it doesn't jump to 90°.

### V3. Servo buzzes and heats at end of travel
- **Cause:** commanded beyond mechanical stop (pulse range too wide for that servo).
- **Fix:** calibrate min/max µs per servo (e.g. 550–2350), store in config.

### V4. MG996R weak / "stripped" quickly
- **Cause:** counterfeit (real torque 50–70 % of spec), overload, side load on spline.
- **Fix:** design for ≤ 4 kg·cm, support the output with a bearing on the opposite side of the
  link (clevis/U-bracket), or upgrade to DS3218 / genuine.

### V5. PCA9685 servos all at wrong angle
- **Cause:** internal oscillator off by up to 10 %; `setPWMFreq(50)` gives 46–54 Hz.
- **Fix:** `pwm.setOscillatorFrequency(27000000)` adjusted until 1500 µs measures correct;
  or compute ticks with measured frequency.

### V6. Servo on ESP32 doesn't move
- **Cause:** Arduino `Servo.h` is AVR-only; GPIO 34–39 input-only; brownout.
- **Fix:** ESP32Servo library or LEDC 50 Hz 16-bit; use output-capable pins.

## Brushless / ESC
### B1. ESC beeps continuously, motor won't spin
- **Cause:** not armed (throttle not at minimum at power-up) or not calibrated.
- **Fix:** send 1000 µs for 3 s after power; calibrate once with max-then-min procedure.
### B2. Motor stutters at start / spins wrong way
- **Cause:** one phase wire poor contact (stutter); direction = swap any two phase wires.
### B3. Two ESC BECs in parallel get hot / reset — remove red signal wire from all but one ESC.
