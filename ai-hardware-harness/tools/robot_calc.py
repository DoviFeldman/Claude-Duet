#!/usr/bin/env python3
"""AI Hardware Harness calculator — sizing checks before you model anything.

Subcommands
  part NAME              dump a part from data/components.json (fuzzy match)
  list                   list all part keys
  drive ...              wheeled-robot motor torque / speed / current check
  servo ...              servo joint torque check
  stepper ...            stepper axis steps/mm and torque check
  power ...              battery runtime + regulator check
  tip ...                tipping-angle / acceleration stability check
  caster ...             caster height for a level chassis

Formulas: design-rules/electromechanical.md. No third-party deps.
"""
import argparse, json, math, os, sys

G = 9.81
KGCM = 0.0980665  # N*m per kg*cm
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data", "components.json")

# Builtin motor performance table for drive checks (stall kg*cm, no-load rpm, stall A) @ nominal V
DRIVE_MOTORS = {
    "tt_1_48":      {"stall_kgcm": 0.8,  "rpm": 200, "stall_A": 1.0, "V": 6},
    "tt_1_120":     {"stall_kgcm": 1.8,  "rpm": 90,  "stall_A": 1.0, "V": 6},
    "n20_100rpm":   {"stall_kgcm": 2.0,  "rpm": 100, "stall_A": 0.7, "V": 6},
    "n20_300rpm":   {"stall_kgcm": 0.8,  "rpm": 300, "stall_A": 0.7, "V": 6},
    "jga25_200rpm": {"stall_kgcm": 4.5,  "rpm": 200, "stall_A": 1.5, "V": 12},
    "jga25_100rpm": {"stall_kgcm": 8.0,  "rpm": 100, "stall_A": 1.5, "V": 12},
    "jgb37_1_30":   {"stall_kgcm": 12.0, "rpm": 330, "stall_A": 3.0, "V": 12},
    "jgb37_1_90":   {"stall_kgcm": 30.0, "rpm": 110, "stall_A": 3.0, "V": 12},
}
SERVOS = {  # design (derated real-world) stall torque kg*cm, stall A
    "sg90": (1.5, 0.65), "mg90s": (2.0, 0.7), "mg996r": (7.0, 2.5), "ds3218": (18.0, 3.0),
}


def load():
    with open(DATA) as f:
        return json.load(f)


def flat_parts(d):
    out = {}
    for cat, items in d.items():
        if cat.startswith("_") or not isinstance(items, dict):
            continue
        for k, v in items.items():
            out[k] = (cat, v)
    return out


def ok(flag):
    return "PASS" if flag else "FAIL"


def cmd_list(a):
    for k, (cat, _) in sorted(flat_parts(load()).items(), key=lambda x: (x[1][0], x[0])):
        print(f"{cat:12s} {k}")


def cmd_part(a):
    parts = flat_parts(load())
    q = a.name.lower().replace("-", "").replace(" ", "")
    hits = [k for k in parts if q in k.lower().replace("_", "")]
    if not hits:
        sys.exit(f"no part matching '{a.name}'. Try: robot_calc.py list")
    for k in hits:
        cat, v = parts[k]
        print(f"## {cat}.{k}")
        print(json.dumps(v, indent=2))


def cmd_drive(a):
    m, r = a.mass, a.wheel_d / 2000.0
    th = math.radians(a.slope)
    F = m * G * (a.crr * math.cos(th) + math.sin(th)) + m * a.accel
    T = F * r / a.motors              # N*m per motor
    Tk = T / KGCM
    rpm_need = a.speed * 60 / (math.pi * a.wheel_d / 1000)
    print(f"Force at ground         : {F:.2f} N  (slope {a.slope} deg, Crr {a.crr}, a {a.accel} m/s^2)")
    print(f"Torque needed / motor   : {Tk:.2f} kg*cm  ({T:.3f} N*m)")
    print(f"Wheel rpm for {a.speed} m/s : {rpm_need:.0f} rpm")
    print(f"Required: stall >= {3*Tk:.2f} kg*cm (3x), no-load rpm >= {1.3*rpm_need:.0f}")
    print()
    print(f"{'motor':14s} {'stall':>6s} {'rpm':>5s} {'margin':>7s} {'v_loaded':>9s} {'I_est':>6s}  verdict")
    cands = DRIVE_MOTORS if not a.motor else {a.motor: DRIVE_MOTORS[a.motor]}
    for name, p in cands.items():
        margin = p["stall_kgcm"] / Tk if Tk > 0 else 99
        rpm_loaded = p["rpm"] * (1 - Tk / p["stall_kgcm"]) if p["stall_kgcm"] > Tk else 0
        v = rpm_loaded * math.pi * a.wheel_d / 1000 / 60
        i = 0.1 * p["stall_A"] + 0.9 * p["stall_A"] * min(1, Tk / p["stall_kgcm"])
        good = margin >= 3 and rpm_loaded >= rpm_need
        print(f"{name:14s} {p['stall_kgcm']:6.1f} {p['rpm']:5d} {margin:6.1f}x {v:7.2f}m/s {i:5.2f}A  {ok(good)}")
    print("\nSize driver + battery for ALL motors at stall current simultaneously (startup/reversal).")


def cmd_servo(a):
    L = a.arm / 10.0  # cm
    T = a.mass * L + a.link_mass * L / 2 + a.extra
    print(f"Worst-case joint torque (arm horizontal): {T:.2f} kg*cm")
    for name, (st, ia) in SERVOS.items():
        if a.servo and name != a.servo:
            continue
        util = T / st
        print(f"  {name:7s} design stall {st:5.1f} kg*cm  utilisation {util*100:5.1f}%  {ok(util <= 0.6)}  (stall current {ia} A)")
    print("Rule: <= 60 % of (derated) stall. Reduce arm length, add counterweight/spring, or upsize.")


def cmd_stepper(a):
    if a.lead:
        spm = 200 * a.microsteps / a.lead
        T = a.force * (a.lead / 1000) / (2 * math.pi * a.eff)
        kind = f"lead screw {a.lead} mm/rev"
    else:
        spm = 200 * a.microsteps / (a.teeth * 2)
        T = a.force * (a.teeth * 2 / math.pi / 2000)
        kind = f"GT2 {a.teeth}T pulley"
    Tn = T * 100
    print(f"{kind}: {spm:.2f} steps/mm at 1/{a.microsteps}")
    print(f"Torque for {a.force} N: {Tn:.2f} N*cm  -> need holding >= {2*Tn:.1f} N*cm (50 % rule)")
    print("NEMA17 holding: 20mm 13, 34mm 26, 40mm 42, 48mm 55, 60mm 65 N*cm")


def cmd_power(a):
    cap_Ah = a.capacity / 1000
    run_h = 0.8 * cap_Ah / a.avg_current
    burst = a.c_rating * cap_Ah if a.c_rating else None
    print(f"Runtime (80% usable): {run_h*60:.0f} min at {a.avg_current} A average")
    if burst:
        print(f"Battery burst limit : {burst:.1f} A vs peak {a.peak_current} A  {ok(burst >= a.peak_current*1.2)}")
    if a.reg_rating:
        print(f"Regulator load      : {a.reg_load}/{a.reg_rating} A = {a.reg_load/a.reg_rating*100:.0f}%  {ok(a.reg_load <= 0.7*a.reg_rating)} (<=70 %)")
    if a.vin and a.vout and a.linear_current:
        p = (a.vin - a.vout) * a.linear_current
        print(f"Linear reg loss     : {p:.2f} W  {ok(p < 0.8)} (SOT-223/TO-220 no sink ~0.8-1 W)")


def cmd_tip(a):
    ang = math.degrees(math.atan(a.half_base / a.cog_h))
    amax = G * a.half_base / a.cog_h
    print(f"Tips on slopes steeper than {ang:.1f} deg; max accel/brake before tipping {amax:.2f} m/s^2")
    print(ok(a.cog_h < a.half_base) + " (rule of thumb: CoG height < half the base)")


def cmd_caster(a):
    c = a.wheel_d / 2 + a.axle_below
    print(f"Plate underside to floor = {c:.2f} mm  (axle {a.axle_below} mm below plate underside)")
    for name, h in (("12 mm ball caster (~15 mm)", 15), ("1in metal caster (~35 mm)", 35)):
        print(f"  {name}: spacer {c-h:+.2f} mm")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("list").set_defaults(f=cmd_list)
    q = s.add_parser("part"); q.add_argument("name"); q.set_defaults(f=cmd_part)

    q = s.add_parser("drive", help="wheeled drive sizing")
    q.add_argument("--mass", type=float, required=True, help="total robot mass kg")
    q.add_argument("--wheel-d", type=float, required=True, help="wheel diameter mm")
    q.add_argument("--motors", type=int, default=2, help="number of driven motors")
    q.add_argument("--slope", type=float, default=0, help="max slope deg")
    q.add_argument("--speed", type=float, default=0.3, help="target speed m/s")
    q.add_argument("--accel", type=float, default=0.5, help="target accel m/s^2")
    q.add_argument("--crr", type=float, default=0.03, help="rolling resistance coeff")
    q.add_argument("--motor", choices=list(DRIVE_MOTORS), help="check only this motor")
    q.set_defaults(f=cmd_drive)

    q = s.add_parser("servo", help="servo joint check")
    q.add_argument("--mass", type=float, required=True, help="payload kg at arm end")
    q.add_argument("--arm", type=float, required=True, help="arm length mm (joint to payload)")
    q.add_argument("--link-mass", type=float, default=0.0, help="arm link mass kg")
    q.add_argument("--extra", type=float, default=0.0, help="extra torque kg*cm (e.g. next servo)")
    q.add_argument("--servo", choices=list(SERVOS))
    q.set_defaults(f=cmd_servo)

    q = s.add_parser("stepper", help="stepper axis")
    q.add_argument("--force", type=float, default=10, help="axis force N")
    q.add_argument("--microsteps", type=int, default=16)
    q.add_argument("--teeth", type=int, default=20)
    q.add_argument("--lead", type=float, help="lead screw lead mm (omit for GT2)")
    q.add_argument("--eff", type=float, default=0.35, help="screw efficiency")
    q.set_defaults(f=cmd_stepper)

    q = s.add_parser("power", help="battery/regulator")
    q.add_argument("--capacity", type=float, required=True, help="mAh")
    q.add_argument("--avg-current", type=float, required=True, help="A")
    q.add_argument("--peak-current", type=float, default=0, help="A")
    q.add_argument("--c-rating", type=float, default=0)
    q.add_argument("--reg-rating", type=float, default=0, help="regulator rated A")
    q.add_argument("--reg-load", type=float, default=0, help="regulator load A")
    q.add_argument("--vin", type=float); q.add_argument("--vout", type=float)
    q.add_argument("--linear-current", type=float, help="A through a linear regulator")
    q.set_defaults(f=cmd_power)

    q = s.add_parser("tip", help="stability")
    q.add_argument("--cog-h", type=float, required=True, help="CoG height above ground mm")
    q.add_argument("--half-base", type=float, required=True, help="horizontal CoG-to-contact distance mm")
    q.set_defaults(f=cmd_tip)

    q = s.add_parser("caster", help="caster height for level chassis")
    q.add_argument("--wheel-d", type=float, required=True)
    q.add_argument("--axle-below", type=float, required=True, help="mm axle below plate underside (negative if above)")
    q.set_defaults(f=cmd_caster)

    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
