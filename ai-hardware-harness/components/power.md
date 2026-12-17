# Power — cells, packs, connectors, regulators

Numbers: `data/components.json → power`.

## Choosing a supply
| Robot | Battery | Why |
|---|---|---|
| TT/N20 small bot | 2× 18650 (2S, 7.4 V nom, 8.4 V full) | Plenty of current; 4× AA sags under motor load |
| Servo-heavy (hexapod, arm) | 2S LiPo + 5–6 V **high-current** BEC/buck (≥ 5 A per 6 MG996R) | Servos need amps |
| NEMA17 machines | 12/24 V PSU | 24 V gives better high-speed torque |
| Pi-based | 2S/3S + 5 V 3–5 A buck | Pi undervoltage is silent and nasty |

**Never 9 V PP3 batteries for motors.**

## Cells
- 18650: Ø18.3 × 65.0 mm (protected cells 67.5–70 mm!). Holder pitch 21 mm. Design printed
  holders for 70 mm + spring, or specify unprotected cells with a BMS.
- Use voltage cutoff ≥ 3.0 V/cell (MCU monitors with divider into ADC).
- LiPo: puncture/crush danger → enclosure needs strap, no sharp edges, vented, accessible.

## Regulators
| Module | In | Out | Cont. | Use |
|---|---|---|---|---|
| LM2596 | 4.5–40 V | 1.25–37 | 2 A | Logic rail, small servos |
| MP1584 | 4.5–28 | 0.8–20 | 2 A | Tiny logic rail |
| XL4015 | 8–36 | 1.25–36 | 4 A | Servo rail (≤ 4 MG996R) |
| 20 A buck (e.g. 300 W) | 6–40 | 1.2–36 | 12–15 A | Hexapods |
| MT3608 boost | 2–24 | ≤ 28 | ~1 A in | Lightweight only |
| AMS1117-3.3 | ≤ 15 | 3.3 | 0.8 | P = (Vin−3.3)·I heat; from 12 V max ~0.15 A |
| 7805 | 7–35 | 5 | 1 | Inefficient; heatsink |

- **Buck modules ship with random output voltage.** Adjust (multi-turn pot, often 10+ turns,
  CCW to lower on LM2596) with no load, measure, then connect.
- Derate cheap modules to 50–70 % of label rating.
- Rail separation: Motors/servos on their own rail; logic from a separate regulator;
  join grounds at one star point near the battery.

## Connectors & wire
| Current | Wire | Connector |
|---|---|---|
| < 1 A | 26–24 AWG | Dupont / JST-XH 2.5 |
| 1–3 A | 22–20 AWG | JST-XH (3 A), screw terminal |
| 3–10 A | 18–16 AWG | XT30 (15 A), Deans |
| 10–30 A | 14–12 AWG | XT60 (30 A), XT90 |

Dupont jumper wires: ~0.1–0.3 Ω round trip each and 1–2 A max; a major cause of servo
brownouts. Breadboard power rails: ≤ 1 A, contacts oxidise.

## Chargers
- TP4056: 1 A default (Rprog 1.2 kΩ); with protection version wire load to OUT+/OUT−.
  It cannot charge and load simultaneously reliably (load confuses termination).
- 2S/3S: use balance chargers or BMS + CC/CV charger.
