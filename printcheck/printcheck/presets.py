"""Resolve OrcaSlicer system presets (with their `inherits` chains) into flat JSON files the CLI
loads directly, with any setting overrides applied on top."""
import json, os, pathlib

def _index(profiles_dir):
    idx = {}
    for p in pathlib.Path(profiles_dir).rglob("*.json"):
        if p.parent.name not in ("machine", "process", "filament"):
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        if isinstance(d, dict) and "name" in d:
            # vendor-local names win over other vendors' identical names
            idx.setdefault((p.parent.parent.name, d["name"]), p)
            idx.setdefault((None, d["name"]), p)
    return idx

_IDX = {}
def index(profiles_dir):
    profiles_dir = str(profiles_dir)
    if profiles_dir not in _IDX:
        _IDX[profiles_dir] = _index(profiles_dir)
    return _IDX[profiles_dir]

def find(profiles_dir, kind, name, vendor=None):
    idx = index(profiles_dir)
    p = idx.get((vendor, name)) or idx.get((None, name))
    if p is None:
        # fuzzy: case-insensitive substring among that kind
        cands = sorted({str(v) for (vd, n), v in idx.items() if pathlib.Path(v).parent.name == kind
                        and name.lower() in n.lower() and (vendor is None or vd == vendor)})
        raise KeyError(f"no {kind} preset named {name!r}. Close matches: {cands[:15]}")
    return p

def resolve(profiles_dir, path):
    """Flattened dict of a preset file with its whole inherits chain merged in."""
    path = pathlib.Path(path)
    d = json.loads(path.read_text())
    vendor = path.parent.parent.name
    chain = [d]
    while chain[-1].get("inherits"):
        parent = find(profiles_dir, path.parent.name, chain[-1]["inherits"], vendor)
        chain.append(json.loads(parent.read_text()))
    flat = {}
    for layer in reversed(chain):
        flat.update(layer)
    flat.pop("inherits", None)
    flat["name"] = d["name"]
    return flat

def write_flat(profiles_dir, path, overrides, out_path):
    flat = resolve(profiles_dir, path)
    for k, v in (overrides or {}).items():
        if isinstance(flat.get(k), list) and not isinstance(v, list):
            v = [str(v)] * max(1, len(flat[k]))
        elif not isinstance(v, list):
            v = str(v)
        flat[k] = v
    flat["from"] = "system" if not overrides else "User"
    if overrides:
        flat["name"] = flat["name"] + " (printcheck)"
    pathlib.Path(out_path).write_text(json.dumps(flat, indent=1))
    return out_path
