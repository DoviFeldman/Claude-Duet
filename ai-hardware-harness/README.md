# AI Hardware Harness

A shareable knowledge pack that lets an AI assistant (or a person) design robots,
enclosures and mounts around popular hobby motors, drivers, sensors, boards and
power parts **with correct dimensions, print tolerances, wiring rules and known-bug fixes**.

## How to use it with an AI
- **Claude Code**: drop this folder into your project (or open it as the working dir).
  `CLAUDE.md` loads automatically and tells the AI how to use everything.
- **Claude.ai / ChatGPT / other**: upload `CLAUDE.md`, `data/components.json`,
  `cad/harness.scad` and the relevant `troubleshooting/*.md` file, then ask.
  Example prompt: *"Using the harness, design a 2WD robot with 2× TT motors, L298N,
  HC-SR04 and an ESP32, printable on a 220×220 bed."*

## How to use it yourself
- Look up a part: `components/*.md` (tables) or `python3 tools/robot_calc.py part nema17`
- Size motors: `python3 tools/robot_calc.py drive --mass 1.5 --wheel-d 65 --speed 0.5 --slope 10 --motors 2`
- Check servo load: `python3 tools/robot_calc.py servo --mass 0.2 --arm 120 --servo mg996r`
- Battery/regulator: `python3 tools/robot_calc.py power --help`
- CAD: open `cad/examples/*.scad` in OpenSCAD; your own files do `include <harness.scad>`.
- First thing to print: `cad/examples/tolerance_test.scad` — tune `TOL` in your designs to it.

## Contents
```
CLAUDE.md                      AI operating instructions (start here)
data/components.json           all dimensions & specs, machine-readable
components/
  motors.md                    steppers, servos, DC gearmotors, BLDC
  drivers.md                   stepper/DC/servo drivers, ESCs, MOSFET/relay
  sensors.md                   distance, IMU, env, encoders, line, current, etc.
  boards.md                    Arduino, ESP32 (brief), Pi, Pico, displays
  power.md                     cells, packs, connectors, regulators, chargers
  mechanical.md                fasteners, inserts, bearings, belts, shafts, wheels
design-rules/
  3d-printing.md               clearances, inserts, nut traps, orientation, materials
  electrical.md                grounding, decoupling, levels, wire gauge, noise
  electromechanical.md         torque/speed/power formulas, sizing rules
  bring-up.md                  power-on order that finds faults safely
troubleshooting/
  motors-drivers.md            steppers, servos, DC, BLDC/ESC issues
  sensors-i2c.md               sensor + I2C/SPI/UART issues
  power.md                     brownouts, regulators, batteries, grounding
  mcu-firmware.md              Arduino/ESP32/Pi firmware & boot issues
  printing-fit.md              print/fit/mechanical failures
cad/
  harness.scad                 OpenSCAD part library (mounts, cutouts, bodies)
  examples/                    2WD TT chassis, NEMA17 L-bracket, servo mount, tolerance coupon
  stl/                         ready-to-print exports of every example part
  renders/                     preview images
tools/robot_calc.py            sizing & lookup calculator (Python 3, no deps)
```

## Verified so far
- Every `.scad` example renders to a manifold STL in OpenSCAD 2021.01 (`Simple: yes`).
- The 2WD chassis assembly was checked visually: wheels and caster touch the same floor
  plane, sensor cone clears the chassis, boards don't collide.
- `robot_calc.py` subcommands all run (Python 3, no dependencies).

## Accuracy note
Dimensions are nominal values for the common (often clone) versions of each part.
Entries flagged `verify` vary between vendors — measure your part and adjust the
parameter. Always print the tolerance coupon first.

License: CC0 / public domain — share freely.
