# Motor drivers, servo controllers, switches

Numbers: `data/components.json → drivers`.

## Choosing a DC motor driver
| Driver | Motor V | Cont. A/ch | Drop | Notes |
|---|---|---|---|---|
| L298N module | 5–35 | 2 | **~2–3 V** | Old BJT; wastes power, gets hot. Fine for teaching. |
| L9110S | 2.5–12 | 0.8 | low | Tiny, weak; OK for TT motors only lightly loaded |
| DRV8833 | 2.7–10.8 | 1.5 | low | Best for TT/N20 on 1–2 Li cells |
| TB6612FNG | 4.5–13.5 | 1.2 (3.2 pk) | low | Best general small-bot driver; STBY pin must be HIGH |
| BTS7960 (IBT-2) | 6–27 | 30+ | low | Big motors (775, wheelchair) |
| Cytron MDD10A | 5–30 | 10 | low | Robust mid-size |

Rule: driver continuous rating ≥ motor **stall** current ÷ 1.5, or add current limiting.

### L298N module geometry & wiring
- 43 × 43 mm PCB, heatsink raises it to ~27 mm; 4× Ø3 holes ~37.5 mm square (verify).
- Screw terminals: OUT1/OUT2 (motor A), OUT3/OUT4 (motor B), +12V (Vmot), GND, +5V.
- 5V-EN jumper: ON → onboard 78M05 makes 5 V from Vmot (only if Vmot ≤ 12 V; output ≤ ~0.5 A
  and you can power an Arduino from the +5V terminal). OFF → you must feed +5V logic.
- ENA/ENB jumpers: remove to PWM speed control through ENA/ENB.
- **Grounds must be common** with the MCU.

### TB6612FNG
- Per motor: IN1, IN2 direction; PWM speed. STBY HIGH to enable. VM = motor, VCC = logic
  (3.3 or 5 V). Bulk 10–47 µF on VM close to the board.
- Truth: IN1=H IN2=L fwd; L/H rev; H/H short brake; L/L coast.

## Stepper drivers (StepStick 15.24 × 20.32 mm, 2 × 8 pins, rows 12.7 mm apart)
| | A4988 | DRV8825 | TMC2208 | TMC2209 |
|---|---|---|---|---|
| Vmot | 8–35 | 8.2–45 | 4.75–29(36) | 4.75–29 |
| Current | 1 A no sink / 2 A cooled | 1.5 / 2.2 A | 1.4 A rms | 2 A rms |
| Microsteps | 16 | 32 | 256 interp. | 256 interp. |
| Noise | loud | loud | silent | silent |
| Vref → I | I = Vref / (8·Rs) | I = 2·Vref | Irms ≈ 0.71·Vref* | same |
\* typical 0.11 Ω boards; check your vendor. Use UART for exact current on TMC.

Current setting procedure (all): motor **disconnected or connected — never connect/disconnect
while powered**; Vmot on; measure Vref between pot wiper (or Vref pad) and GND;
set I to 70–85 % of motor rated phase current.

Mounting: always 100 µF (≥ 35 V for 24 V) electrolytic across VMOT/GND at the driver.
Heatsink on the side where the driver chip is (varies by vendor/board version — look).
DRV8825 vs A4988: same pinout, but the **pot is on the opposite end**, so people insert them
rotated 180° by mistake → always align by the EN / GND pin labels, not by the pot.

### Pin map (StepStick)
```
EN   [ ] [ ] VMOT
MS1  [ ] [ ] GND
MS2  [ ] [ ] 2B
MS3  [ ] [ ] 2A
RST  [ ] [ ] 1A
SLP  [ ] [ ] 1B
STEP [ ] [ ] VDD
DIR  [ ] [ ] GND
```
A4988/DRV8825: tie RST ↔ SLP (floating RST = motor never moves). EN active-LOW (float = enabled).

## Servo controllers
### PCA9685 16-ch
- 62.5 × 25.4 mm, 4× Ø2.5 holes. I2C 0x40 default (also responds to 0x70 all-call — clashes
  with other devices at 0x70, e.g. TCA9548A mux default!).
- Servo power via the **V+ screw terminal**, never via the VCC logic pin. Size the supply
  for N × stall current (or at least N × 1 A for MG996R), 5–6 V, plus a 470–1000 µF cap.
- `setPWMFreq(50)`; the internal oscillator is ±10 % — calibrate with
  `setOscillatorFrequency()` (measure 1500 µs with a scope/logic analyser) or angles are off.

## ESCs (brushless)
- Signal 1000–2000 µs PWM. Arming: send 1000 µs at power-up for 2–3 s.
- Calibrate endpoints once (full throttle at power-up → beeps → min).
- BEC output 5 V can power the MCU, but don't connect two BECs in parallel (remove red wire
  from all but one).

## Switching loads
- Logic-level MOSFETs for 3.3 V drive: AO3400 (SOT-23), IRLZ44N / IRLB8721 (TO-220),
  IRLML6344. Gate resistor 100 Ω, 10 k gate-to-source pull-down, flyback diode on inductive
  loads (1N5819/1N4007).
- **IRF520 "MOSFET modules" are not logic-level** — avoid with 3.3 V MCUs.
- Relay modules: usually active-LOW; their coil needs 5 V/70 mA; 3.3 V MCU can drive the
  input of opto versions but the relay VCC still needs 5 V.
