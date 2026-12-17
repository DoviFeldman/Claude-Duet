# Electromechanical sizing — so it moves the first time

`tools/robot_calc.py` implements every formula here.

## Units
1 kg·cm = 0.0981 N·m = 9.81 N·cm. g = 9.81 m/s².

## 1. Wheeled robot drive
Force needed at the ground (whole robot):
```
F = m·g·(Crr·cosθ + sinθ) + m·a
  Crr ≈ 0.01 hard floor/hard wheel, 0.03 rubber on tile, 0.05–0.1 carpet, 0.1–0.3 grass/gravel
  θ  = max slope, a = desired acceleration (0.3–1 m/s² typical)
```
Torque per driven motor: `T = F · r / n_motors`  (r = wheel radius, m).
**Select a motor whose stall torque ≥ 3·T and rated torque ≥ 1.5·T** (startup, battery sag,
gearbox losses ~ 20–40 % for plastic gearboxes, clone tolerance).

Speed: `v = π · D · rpm / 60` → rpm needed = v·60 / (π·D). Motor no-load rpm should be
≈ 1.3–1.5× the required loaded rpm (rpm falls linearly with torque on DC motors).

Current: DC motor current ≈ I_noload + (I_stall − I_noload)·(T / T_stall). Size drivers
and battery for **stall current** of all motors simultaneously (it happens at every start).

### Example: 1.2 kg 2WD, 65 mm wheels, 10° ramp, 0.3 m/s, a = 0.5
F = 1.2·9.81·(0.03·0.985 + 0.174) + 1.2·0.5 = 2.40 + 0.60 = 3.0 N
T per motor = 3.0 · 0.0325 / 2 = 0.049 N·m = 0.50 kg·cm → TT 1:48 (0.8 kg·cm stall)
**fails the 3× rule** → use 1:120 TT, N20 high ratio, or JGA25.

## 2. Tipping / stability
- Robot tips on a slope when tan θ > (half track or wheelbase) / CoG height. Keep CoG height
  < 0.5 × wheelbase for anything that accelerates hard. Put the battery low and between axles.
- Braking/acceleration tip: a_max = g · (horizontal distance CoG→contact) / CoG height.
- 2-wheel + caster: put CoG 60–75 % toward the drive axle so the drive wheels have traction
  but the caster stays loaded.

## 3. Servo joints (arms, legs)
Static torque at a joint = Σ (mass_i · horizontal distance_i from joint). Worst case is the arm
fully horizontal.
```
T_joint [kg·cm] = m_payload·L + m_link·L/2 + m_nextservo·L_servo
```
Keep T_joint ≤ 0.6 × stall (genuine) / 0.5 × stall (clone, e.g. MG996R → design at ≤ 3.5–4.5 kg·cm).
Lighten: move servos toward the base (belts/linkages), use counterweights or springs,
shorten links.
Hexapod leg: femur servo sees roughly body_mass·g/3 (tripod gait) × horizontal foot offset.

## 4. Steppers
- Linear axis force: F = m·a + friction; torque T = F·lead/(2π·η), η ≈ 0.3–0.4 for T8 brass nut,
  belt: T = F·r_pulley (r = 6.37 mm for 20T GT2).
- Use ≤ 50 % of holding torque at speed. Max useful speed for NEMA17 at 12 V ≈ 600 rpm,
  at 24 V ≈ 1000 rpm (lightly loaded).
- Steps/mm: belt = (200 · µsteps) / (pulley teeth · 2); lead screw = (200 · µsteps) / lead.
- Pulse rate limit: Arduino AccelStepper ~4 kHz reliable on 16 MHz AVR; ESP32 with
  FastAccelStepper ~200 kHz.

## 5. Power budget
```
I_total = Σ I_avg; battery runtime h = 0.8 · capacity_Ah / I_avg
I_peak  = Σ stall currents of motors that can start together + logic
```
- Battery C-rating: max current = C × Ah. 2000 mAh 25C = 50 A burst.
- Regulator: P_loss(linear) = (Vin − Vout) · I. Buck efficiency 85–92 %.
- Servos average 20–30 % of stall while walking (hexapod with 18 MG996R: plan 10–15 A peak,
  4–6 A average at 6 V).

## 6. Typical behaviours (what will actually happen)
| Situation | Behaviour |
|---|---|
| TT motor pair, same PWM | Curves to one side 10–20 cm per metre |
| Brushed motor at < 20 % PWM | Doesn't start (static friction); add min PWM / kick start |
| Servo commanded at power-up | Snaps to position at full speed, current spike |
| Stepper starts too fast | Stalls & buzzes; needs acceleration ramp |
| Plastic gearbox reversal | 2–5° backlash; plan for it in odometry |
| HC-SR04 at angled wall | Reads max range (echo lost) |
| Battery at 20 % SoC | 10–15 % lower speed, more brownout risk under stall |
| Long robot on 2 wheels + caster on carpet | Caster sticks, robot yaws on start |
