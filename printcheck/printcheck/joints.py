"""Joint audit: rebuild the part as voxels from the slicer's own cross sections and look for members that are
meant to meet but don't:

- near misses: two members pass within a couple of millimetres of each other but are not joined there
  (locally separate solids across a thin air gap), whether or not they are joined somewhere else;
- dangling ends: slender members (struts, posts, ribs) that end in mid-air instead of at another member or plate.

Input: plate_N.slices.json written by the patched OrcaSlicer (--export-diagnostics), or any list of layers of
polygons. All lengths in mm, coordinates in bed coordinates."""
import json
import numpy as np
from scipy import ndimage as ndi


def load_slices(path):
    d = json.load(open(path))
    objs = []
    for o in d["objects"]:
        layers = []
        for L in o["layers"]:
            isl = [[np.asarray(r, float).reshape(-1, 2) for r in rings] for rings in L["islands"]]
            layers.append((L["z"], L["height"], isl))
        objs.append({"name": o["name"], "layers": layers})
    return objs


def voxelize(layers, pitch=0.4):
    """Solid occupancy grid (z, y, x) with cubic cells of `pitch`, sampled from the layer stack."""
    from matplotlib.path import Path
    pts = [r for _, _, isl in layers for rings in isl for r in rings]
    if not pts:
        return None
    allp = np.vstack(pts)
    x0, y0 = allp.min(0) - 2 * pitch
    x1, y1 = allp.max(0) + 2 * pitch
    nx, ny = int(np.ceil((x1 - x0) / pitch)), int(np.ceil((y1 - y0) / pitch))
    ztop = max(z for z, _, _ in layers)
    nz = int(np.ceil(ztop / pitch)) + 2
    xs = x0 + (np.arange(nx) + 0.5) * pitch
    ys = y0 + (np.arange(ny) + 0.5) * pitch
    XY = np.c_[np.repeat(xs[None], ny, 0).ravel(), np.repeat(ys[:, None], nx, 1).ravel()]
    zs = np.array([z for z, _, _ in layers])
    bottoms = np.array([z - h for z, h, _ in layers])
    cache = {}
    grid = np.zeros((nz, ny, nx), bool)
    for k in range(nz):
        zc = (k + 0.5) * pitch
        li = np.nonzero((bottoms <= zc) & (zs >= zc))[0]
        if len(li) == 0:
            continue
        li = int(li[0])
        if li not in cache:
            m = np.zeros(len(XY), bool)
            for rings in layers[li][2]:
                c = rings[0]
                bb = (XY[:, 0] >= c[:, 0].min()) & (XY[:, 0] <= c[:, 0].max()) & (XY[:, 1] >= c[:, 1].min()) & (XY[:, 1] <= c[:, 1].max())
                if not bb.any():
                    continue
                idx = np.nonzero(bb)[0]
                inside = Path(c).contains_points(XY[idx])
                for h in rings[1:]:
                    inside &= ~Path(h).contains_points(XY[idx])
                m[idx[inside]] = True
            cache[li] = m.reshape(ny, nx)
        grid[k] = cache[li]
    return {"grid": grid, "origin": (x0, y0, 0.0), "pitch": pitch}


def _ball(r_vox):
    r = int(np.ceil(r_vox))
    z, y, x = np.mgrid[-r:r + 1, -r:r + 1, -r:r + 1]
    return (x * x + y * y + z * z) <= r_vox * r_vox + 1e-9


def _to_mm(vox, idx):
    x0, y0, z0 = vox["origin"]; p = vox["pitch"]
    k, j, i = idx
    return [round(float(x0 + (i + 0.5) * p), 2), round(float(y0 + (j + 0.5) * p), 2), round(float(z0 + (k + 0.5) * p), 2)]


def near_misses(vox, max_gap=3.2, context=6.0, min_voxels=2, limit=60):
    """Thin air gaps between members that are not connected to each other near the gap."""
    g = vox["grid"]; p = vox["pitch"]
    r = max_gap / 2 / p
    closed = ndi.binary_closing(g, structure=_ball(r), iterations=1, border_value=0)
    cand = closed & ~g
    lab, n = ndi.label(cand, structure=np.ones((3, 3, 3)))
    if n == 0:
        return []
    sizes = ndi.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
    air_d = ndi.distance_transform_edt(~g) * p
    order = np.argsort(-sizes)
    c = int(np.ceil(context / p))
    slices = ndi.find_objects(lab)
    out = []
    for oi in order[:400]:
        if sizes[oi] < min_voxels:
            break
        sl = slices[oi]
        box = tuple(slice(max(s.start - c, 0), min(s.stop + c, dim)) for s, dim in zip(sl, g.shape))
        sub = g[box]
        cl = lab[box] == oi + 1
        sl_lab, _ = ndi.label(sub, structure=np.ones((3, 3, 3)))
        touch = ndi.binary_dilation(cl, structure=np.ones((3, 3, 3))) & sub
        sides = np.unique(sl_lab[touch])
        sides = sides[sides > 0]
        if len(sides) < 2:
            continue  # both sides are one solid nearby: an inside corner or fillet, not a near miss
        # Keep the two biggest sides that face each other across the gap.
        gap = float(2 * air_d[box][cl].max())
        kk = np.argwhere(cl)
        mid = kk[len(kk) // 2] + np.array([b.start for b in box])
        sz = [int((sl_lab == s).sum()) for s in sides]
        out.append({"at": _to_mm(vox, mid), "gap": round(gap, 2), "gap_volume_mm3": round(float(sizes[oi] * p ** 3), 2),
                    "sides": len(sides), "side_volumes_mm3": sorted([round(v * p ** 3, 1) for v in sz], reverse=True)[:3]})
        if len(out) >= limit:
            break
    return out


def dangling_ends(vox, max_member_radius=3.0, min_branch=4.0, limit=60):
    """Slender members whose skeleton ends in mid-air (not at another member, a plate or the bed)."""
    from skimage.morphology import skeletonize
    g = vox["grid"]; p = vox["pitch"]
    sk = skeletonize(g).astype(bool)
    if not sk.any():
        return []
    nb = ndi.convolve(sk.astype(np.uint8), np.ones((3, 3, 3), np.uint8), mode="constant") - 1
    nb = np.where(sk, nb, 0)
    ends = np.argwhere(sk & (nb == 1))
    junction = sk & (nb >= 3)
    rad = ndi.distance_transform_edt(g) * p
    out = []
    offs = np.argwhere(np.ones((3, 3, 3))) - 1
    offs = offs[np.any(offs != 0, axis=1)]
    for e in ends:
        # Walk from the end towards the first junction.
        path = [tuple(e)]; seen = {tuple(e)}; cur = tuple(e)
        while len(path) < 400:
            nxt = None
            for o in offs:
                q = (cur[0] + o[0], cur[1] + o[1], cur[2] + o[2])
                if q in seen or not (0 <= q[0] < g.shape[0] and 0 <= q[1] < g.shape[1] and 0 <= q[2] < g.shape[2]):
                    continue
                if sk[q]:
                    nxt = q; break
            if nxt is None:
                break
            path.append(nxt); seen.add(nxt); cur = nxt
            if junction[nxt]:
                break
        length = (len(path) - 1) * p
        if length < min_branch:
            continue
        radii = np.array([rad[q] for q in path])
        if np.median(radii) > max_member_radius:
            continue  # a thick region's skeleton spur, not a slender member
        end_mm = _to_mm(vox, e)
        if end_mm[2] <= 1.0:
            continue  # stands on the bed
        jr = rad[path[-1]]
        if jr > 2.5 * np.median(radii) + p:
            # the branch ends at a much thicker body (a plate/hub): a stub sticking out of it
            kind = "stub"
        else:
            kind = "free_end"
        d = {"at": end_mm, "member_radius": round(float(np.median(radii)), 2), "branch_length": round(length, 1),
             "joins_at": _to_mm(vox, path[-1]), "kind": kind}
        if kind == "free_end":
            tgt = aim_target(vox, d["at"], d["joins_at"], d["member_radius"], max(15.0, 2.5 * length))
            if tgt is not None:
                d["kind"] = "misses_target"
                d["target"] = [round(float(x), 2) for x in tgt[0]]
                d["miss_distance"] = round(float(tgt[2]), 2)
        out.append(d)
    out.sort(key=lambda d: -d["branch_length"])
    return out[:limit]


def bed_to_model(layers, model_path):
    """Map bed coordinates of the slices back onto the model file's coordinates. The slicer may move the part and
    turn it about Z (in 90° steps when it arranges it), so try the four turns and keep the one whose cross sections
    match best over several heights (one footprint alone can be symmetric). Returns (R 2x2, t 2, z0, match) with
    model_xy = R @ bed_xy + t."""
    import trimesh
    import shapely
    import shapely.affinity
    from shapely.geometry import Polygon
    m = trimesh.load(model_path, force="mesh")
    z0 = float(m.bounds[0][2])
    pick = sorted(set(np.linspace(0, len(layers) - 1, 7).astype(int)))
    pairs = []
    for li in pick:
        z, h, isl = layers[li]
        if not isl:
            continue
        sec = m.section(plane_origin=[0, 0, z0 + z - h / 2], plane_normal=[0, 0, 1])
        if sec is None:
            continue
        p2, to3 = sec.to_2D()
        mp = shapely.union_all([shapely.affinity.affine_transform(p, [to3[0, 0], to3[0, 1], to3[1, 0], to3[1, 1], to3[0, 3], to3[1, 3]]).buffer(0)
                                for p in p2.polygons_full])
        bp = shapely.union_all([Polygon(r[0], r[1:]).buffer(0) for r in isl])
        pairs.append((mp, bp))
    allb = np.vstack([r[0] for _, _, isl in layers for r in isl])
    best = None
    for k in range(4):
        c, s_ = [(1, 0), (0, 1), (-1, 0), (0, -1)][k]
        R = np.array([[c, -s_], [s_, c]], float)
        rb = allb @ R.T
        t = m.bounds[0][:2] - rb.min(0)
        score = 0.0
        for mp, bp in pairs:
            moved = shapely.affinity.affine_transform(bp, [R[0, 0], R[0, 1], R[1, 0], R[1, 1], t[0], t[1]])
            u = moved.union(mp).area
            score += moved.intersection(mp).area / u if u else 0.0
        score /= max(len(pairs), 1)
        if best is None or score > best[3]:
            best = (R, t, z0, score)
    return best


def _core(vox):
    """Solid at least ~1.6 mm thick (drops slivers and spikes), cached on the voxel dict."""
    if "core" not in vox:
        vox["core"] = ndi.binary_opening(vox["grid"], structure=_ball(2.0))
    return vox["core"]


def _solid_at(vox, p, key="grid"):
    x0, y0, z0 = vox["origin"]; s = vox["pitch"]; g = vox[key]
    i, j, k = int((p[0] - x0) // s), int((p[1] - y0) // s), int((p[2] - z0) // s)
    return bool(0 <= k < g.shape[0] and 0 <= j < g.shape[1] and 0 <= i < g.shape[2] and g[k, j, i])


def _cone_dirs(d, max_deg, n=160):
    d = d / np.linalg.norm(d)
    a = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(d, a); u /= np.linalg.norm(u); w = np.cross(d, u)
    out = [d]
    gold = np.pi * (3 - np.sqrt(5))
    for k in range(1, n):
        th = np.radians(max_deg) * np.sqrt(k / n)
        out.append(np.cos(th) * d + np.sin(th) * (np.cos(k * gold) * u + np.sin(k * gold) * w))
    return np.array(out)


def aim_target(vox, tip, node, radius, max_len, max_deg=30.0):
    """What the member node->tip was heading for: the first real solid ahead of the tip within a cone around its
    axis (preferring the axis). Returns (point, direction, distance) or None if it points at open space."""
    _core(vox)
    tip, node = np.asarray(tip, float), np.asarray(node, float)
    d = tip - node
    if np.linalg.norm(d) < 1e-6:
        return None
    d /= np.linalg.norm(d)
    step = vox["pitch"] / 2
    start = radius + vox["pitch"]
    best = None
    for u in _cone_dirs(d, max_deg):
        t = start
        while t < start + 2 * radius and _solid_at(vox, tip + u * t):
            t += step  # leave the member's own rounded tip
        while t < max_len:
            if _solid_at(vox, tip + u * t, "core"):
                cost = t * (1 + 3 * (1 - float(u @ d)))
                if best is None or cost < best[3]:
                    best = (tip + u * t, u, t, cost)
                break
            t += step
    return None if best is None else best[:3]


def audit(slices_path, pitch=0.4, model_path=None):
    res = []
    for o in load_slices(slices_path):
        vox = voxelize(o["layers"], pitch)
        if vox is None:
            continue
        r = {"name": o["name"], "near_misses": near_misses(vox), "dangling_ends": dangling_ends(vox),
             "voxels": int(vox["grid"].sum()), "pitch": pitch}
        if model_path is not None:
            try:
                R, t, z0, score = bed_to_model(o["layers"], model_path)
                r["bed_to_model"] = {"R": R.tolist(), "t": np.round(t, 3).tolist(), "z0": z0, "footprint_match": round(score, 3)}
                tf = lambda q: [round(float(v), 2) for v in (*(R @ np.array(q[:2]) + t), q[2] + z0)]
                for d in r["dangling_ends"]:
                    d["model_at"] = tf(d["at"]); d["model_joins_at"] = tf(d["joins_at"])
                    if "target" in d:
                        d["model_target"] = tf(d["target"])
                for d in r["near_misses"]:
                    d["model_at"] = tf(d["at"])
            except Exception as ex:
                r["bed_to_model_error"] = str(ex)
        res.append(r)
    return res
