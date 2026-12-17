"""Parse OrcaSlicer G-code: embedded config, per-layer extrusion paths by feature type, flow rates,
temperatures, retractions, bed bounds. Keeps the paths so layers can be rendered."""
import math, re
from collections import defaultdict

_num = re.compile(r"([XYZEFIJ])(-?\d*\.?\d+)")


def parse_config(text_tail):
    cfg = {}
    on = False
    for line in text_tail.splitlines():
        if line.startswith("; CONFIG_BLOCK_START"):
            on = True
            continue
        if line.startswith("; CONFIG_BLOCK_END"):
            break
        if on and line.startswith("; ") and " = " in line:
            k, v = line[2:].split(" = ", 1)
            cfg[k.strip()] = v.strip()
    return cfg


def first(v, cast=float, default=None):
    if v is None:
        return default
    try:
        return cast(str(v).split(",")[0].strip().rstrip("%"))
    except ValueError:
        return default


def _wpct(pairs, q):
    pairs = sorted(pairs)
    tot = sum(l for _, l in pairs)
    acc = 0.0
    for v, l in pairs:
        acc += l
        if acc >= q * tot:
            return v
    return pairs[-1][0] if pairs else 0.0


def parse(path, keep_paths=True):
    with open(path, "r", errors="replace") as f:
        lines = f.read().splitlines()
    tail = "\n".join(lines[-3000:]) if len(lines) > 3000 else "\n".join(lines)
    cfg = parse_config(tail)
    if not cfg:
        cfg = parse_config("\n".join(lines))
    fil_d = first(cfg.get("filament_diameter"), default=1.75)
    fil_area = math.pi * (fil_d / 2) ** 2

    x = y = z = e = 0.0
    f = 1500.0
    rel_e = False
    layer = -1
    layer_z = 0.0
    feature = "Unknown"
    layers = []
    cur = None
    temps = {"nozzle": [], "bed": [], "chamber": []}
    fans = []
    retracts = 0
    max_flow = defaultdict(float)  # feature -> mm3/s
    flow_hist = defaultdict(list)  # feature -> [(flow, length)]
    bounds = [math.inf, math.inf, -math.inf, -math.inf]
    header = {}
    in_header = False

    def new_layer(zv):
        nonlocal cur
        cur = {"index": len(layers), "z": zv, "height": None, "paths": [] if keep_paths else None,
               "extrude_len": defaultdict(float), "travel_len": 0.0, "retracts": 0,
               "bbox": [math.inf, math.inf, -math.inf, -math.inf]}
        layers.append(cur)

    for raw in lines:
        if not raw:
            continue
        if raw[0] == ";":
            if raw.startswith("; HEADER_BLOCK_START"):
                in_header = True
            elif raw.startswith("; HEADER_BLOCK_END"):
                in_header = False
            elif in_header and ":" in raw:
                k, v = raw[2:].split(":", 1)
                header[k.strip()] = v.strip()
            elif raw.startswith(";LAYER_CHANGE") or raw.startswith("; CHANGE_LAYER"):
                new_layer(None)
            elif raw.startswith("; Z_HEIGHT:") and cur is not None:
                cur["z"] = float(raw[11:])
            elif raw.startswith("; LAYER_HEIGHT:") and cur is not None:
                cur["height"] = float(raw[15:])
            elif raw.startswith(";Z:") and cur is not None:
                cur["z"] = float(raw[3:])
            elif raw.startswith(";HEIGHT:") and cur is not None:
                cur["height"] = float(raw[8:])
            elif raw.startswith(";TYPE:"):
                feature = raw[6:].strip()
            elif raw.startswith("; FEATURE:"):
                feature = raw[10:].strip()
            continue
        code = raw.split(";", 1)[0].strip()
        if not code:
            continue
        op = code.split(None, 1)[0]
        if op in ("G0", "G1", "G2", "G3"):
            vals = dict((k, float(v)) for k, v in _num.findall(code))
            nx, ny, nz = vals.get("X", x), vals.get("Y", y), vals.get("Z", z)
            if "F" in vals:
                f = vals["F"]
            de = 0.0
            if "E" in vals:
                de = vals["E"] if rel_e else vals["E"] - e
                e = e + de if rel_e else vals["E"]
            dist = math.hypot(nx - x, ny - y)
            if op in ("G2", "G3") and ("I" in vals or "J" in vals):
                cx, cy = x + vals.get("I", 0.0), y + vals.get("J", 0.0)
                rad = math.hypot(x - cx, y - cy)
                a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                sweep = (a1 - a0) if op == "G3" else (a0 - a1)
                sweep %= 2 * math.pi
                if sweep < 1e-9 and dist < 1e-6:
                    sweep = 2 * math.pi
                dist = rad * sweep
            if de < -1e-6 and dist < 1e-6:
                retracts += 1
                if cur is not None:
                    cur["retracts"] += 1
            elif de > 1e-6 and dist > 1e-6 and cur is not None:
                cur["extrude_len"][feature] += dist
                if keep_paths:
                    cur["paths"].append((feature, x, y, nx, ny, de / dist * fil_area))
                t = dist / (f / 60.0) if f > 0 else 0
                if t > 0:
                    flow = de * fil_area / t
                    if flow > max_flow[feature]:
                        max_flow[feature] = flow
                    flow_hist[feature].append((flow, dist))
                bb = cur["bbox"]
                bb[0] = min(bb[0], x, nx); bb[1] = min(bb[1], y, ny)
                bb[2] = max(bb[2], x, nx); bb[3] = max(bb[3], y, ny)
                if feature not in ("Custom", "Wipe", "Prime tower"):
                    bounds[0] = min(bounds[0], x, nx); bounds[1] = min(bounds[1], y, ny)
                    bounds[2] = max(bounds[2], x, nx); bounds[3] = max(bounds[3], y, ny)
            elif cur is not None and dist > 0:
                cur["travel_len"] += dist
            x, y, z = nx, ny, nz
        elif op == "M83":
            rel_e = True
        elif op == "M82":
            rel_e = False
        elif op == "G92":
            vals = dict((k, float(v)) for k, v in _num.findall(code))
            if "E" in vals:
                e = vals["E"]
        elif op in ("M104", "M109"):
            m = re.search(r"S(\d+\.?\d*)", code)
            if m: temps["nozzle"].append(float(m.group(1)))
        elif op in ("M140", "M190"):
            m = re.search(r"S(\d+\.?\d*)", code)
            if m: temps["bed"].append(float(m.group(1)))
        elif op in ("M141", "M191"):
            m = re.search(r"S(\d+\.?\d*)", code)
            if m: temps["chamber"].append(float(m.group(1)))
        elif op == "M106":
            m = re.search(r"S(\d+\.?\d*)", code)
            if m: fans.append(float(m.group(1)))

    for L in layers:
        L["extrude_len"] = dict(L["extrude_len"])
    return {
        "config": cfg,
        "header": header,
        "layers": [L for L in layers if L["z"] is not None],
        "retractions": retracts,
        "max_volumetric_flow": {k: round(v, 2) for k, v in max_flow.items()},
        # flow exceeded by only 5% of the feature's extruded length: ignores single-segment spikes
        "p95_volumetric_flow": {k: round(_wpct(v, 0.95), 2) for k, v in flow_hist.items()},
        "temps": {k: sorted(set(v)) for k, v in temps.items()},
        "fan_values": sorted(set(fans)),
        "extrusion_bounds": None if bounds[0] == math.inf else [round(b, 3) for b in bounds],
    }
