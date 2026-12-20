"""Automatic repair of the joint defects printcheck finds, for parts whose CAD source is not at hand.

    python -m printcheck.fix part.stl [--check-dir part.printcheck] [--out part.fixed.stl]

- dead_end_member: each strut that ends in mid-air is extended along its own axis (searching a cone ahead of the
  tip) to the first member or plate it reaches, with a strut of the same radius that overlaps both ends.
- pokes_through_plate: whatever sticks out of a plate's far face (a strut end through a phone face, a dome on a
  wall-mount back) is pressed back flush with that face.

The result is the original mesh plus overlapping connector solids; slicers union overlapping shells of one
object, and printcheck re-checks the fixed file. Prefer fixing the CAD source when you have it: this is for
inherited meshes."""
import argparse, json, pathlib
import numpy as np
import trimesh


def mesh_voxels(m, pitch=0.4):
    """Solid occupancy of a (possibly messy) mesh from horizontal cross sections, in model coordinates."""
    from . import joints
    import shapely
    import shapely.affinity
    z0 = m.bounds[0][2]
    zs = np.arange(z0 + 0.1, m.bounds[1][2], 0.2)
    secs = m.section_multiplane(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1], heights=zs)
    layers = []
    for z, sec in zip(zs, secs):
        isl = []
        if sec is not None:
            for poly in sec.polygons_full:
                isl.append([np.asarray(poly.exterior.coords)] + [np.asarray(h.coords) for h in poly.interiors])
        layers.append((z - z0 + 0.1, 0.2, isl))
    v = joints.voxelize(layers, pitch)
    v["origin"] = (v["origin"][0], v["origin"][1], z0)
    # Targets must be real members, not the slivers and spikes of a decimated mesh: keep solid >= ~1.6 mm thick.
    from scipy import ndimage as ndi
    v["core"] = ndi.binary_opening(v["grid"], structure=joints._ball(2.0))
    return v


def _solid_at(v, p, key="grid"):
    x0, y0, z0 = v["origin"]; s = v["pitch"]; g = v[key]
    i, j, k = int((p[0] - x0) // s), int((p[1] - y0) // s), int((p[2] - z0) // s)
    if 0 <= k < g.shape[0] and 0 <= j < g.shape[1] and 0 <= i < g.shape[2]:
        return bool(g[k, j, i])
    return False


def _cone_dirs(d, max_deg=35, n=240):
    d = d / np.linalg.norm(d)
    a = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(d, a); u /= np.linalg.norm(u); w = np.cross(d, u)
    out = [d]
    gold = np.pi * (3 - np.sqrt(5))
    for k in range(1, n):
        th = np.radians(max_deg) * np.sqrt(k / n)
        ph = k * gold
        out.append(np.cos(th) * d + np.sin(th) * (np.cos(ph) * u + np.sin(ph) * w))
    return np.array(out)


def connect_dead_end(v, tip, node, radius, max_len=None):
    """Find where the strut node->tip was heading: the first solid ahead of the tip inside a 35° cone, preferring
    the strut's own axis. Returns (hit_point, direction, distance) or None."""
    tip, node = np.asarray(tip, float), np.asarray(node, float)
    d = tip - node
    if np.linalg.norm(d) < 1e-6:
        return None
    d /= np.linalg.norm(d)
    max_len = max_len or max(20.0, 5 * np.linalg.norm(tip - node))
    step = v["pitch"] / 2
    best = None
    start = radius + v["pitch"]  # leave the rounded tip of the strut itself
    for u in _cone_dirs(d):
        t = start
        # skip any solid right at the start (the strut's own cap)
        while t < start + 2 * radius and _solid_at(v, tip + u * t):
            t += step
        while t < max_len:
            if _solid_at(v, tip + u * t, "core"):
                cost = t * (1 + 3 * (1 - float(u @ d)))
                if best is None or cost < best[3]:
                    best = (tip + u * t, u, t, cost)
                break
            t += step
    return None if best is None else best[:3]


def strut(a, b, r, sections=24):
    """Capsule from a to b with radius r (watertight)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = float(np.linalg.norm(b - a))
    cap = trimesh.creation.capsule(height=max(L, 1e-3), radius=r, count=[sections, sections])
    # capsule is along +Z centred on the origin
    T = trimesh.geometry.align_vectors([0, 0, 1], (b - a) / max(L, 1e-9))
    cap.apply_transform(T)
    cap.apply_translation((a + b) / 2)
    return cap


def flatten_pokes(m, pokes):
    """Press geometry that sticks out of a plate's far face back onto that face, around each poke."""
    V = m.vertices.copy()
    moved = 0
    for pk in pokes:
        n = np.asarray(pk["plate_normal"], float); n /= np.linalg.norm(n)
        d = pk["plate_offset"]
        s = V @ n - d
        at = np.asarray(pk["at"], float)
        lateral = V - at - np.outer((V - at) @ n, n)
        near = np.linalg.norm(lateral, axis=1) <= pk.get("footprint_radius", 8) + 3
        sel = near & (s > 0)
        V[sel] -= np.outer(s[sel], n)
        moved += int(sel.sum())
    m = m.copy(); m.vertices = V
    return m, moved


def fix(model, check_dir=None, out=None, log=print):
    model = pathlib.Path(model)
    check_dir = pathlib.Path(check_dir or model.with_suffix(".printcheck"))
    out = pathlib.Path(out or model.with_name(model.stem + ".fixed.stl"))
    rep = json.loads((check_dir / "report.json").read_text())
    joints = json.loads((check_dir / "joints.json").read_text()) if (check_dir / "joints.json").exists() else []
    m = trimesh.load(model, force="mesh")
    actions, unresolved = [], []

    pokes = [f for f in rep["findings"] if f["code"] == "pokes_through_plate"]
    if pokes:
        from . import mesh as meshmod
        pt = meshmod.plate_checks(m)["pass_through"]
        m, moved = flatten_pokes(m, pt)
        actions.append(f"flattened {len(pt)} protrusion(s) back onto their plate face ({moved} vertices moved)")

    ends = [d for j in joints for d in j.get("dangling_ends", []) if d["kind"] == "misses_target" and "model_at" in d]
    parts = [m]
    if ends:
        v = mesh_voxels(m)
        for d in ends:
            r = max(d["member_radius"], 0.8)
            hit = connect_dead_end(v, d["model_at"], d["model_joins_at"], r)
            if hit is None:
                unresolved.append(d)
                continue
            p, u, dist = hit
            tip = np.asarray(d["model_at"], float)
            axis = tip - np.asarray(d["model_joins_at"], float); axis /= np.linalg.norm(axis)
            a = tip - axis * r            # start inside the strut
            b = p + u * max(r, 1.0)       # end well inside the member it reaches
            parts.append(strut(a, b, r))
            actions.append(f"extended strut at {np.round(tip, 1).tolist()} by {dist:.1f} mm to {np.round(p, 1).tolist()} (r={r:.2f})")
    fixed = trimesh.util.concatenate(parts)
    fixed.export(out)
    for a in actions:
        log(f"[fix] {a}")
    for d in unresolved:
        log(f"[fix] could not find anything ahead of the strut tip at {d['model_at']}: remove it or connect it by hand")
    log(f"[fix] wrote {out}")
    return out, actions, unresolved


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model"); ap.add_argument("--check-dir"); ap.add_argument("--out")
    a = ap.parse_args(argv)
    fix(a.model, a.check_dir, a.out)


if __name__ == "__main__":
    main()
