"""Pre-slice mesh checks: integrity, units, bed fit, overhang facets, wall thickness by ray casting."""
import numpy as np
import trimesh


def load(path):
    m = trimesh.load(path, force="mesh")
    if isinstance(m, trimesh.Scene):
        m = m.dump(concatenate=True)
    return m


def _cluster_points(pts, radius):
    """Greedy clustering so findings are reported per location, not per sample."""
    clusters = []
    for p in pts:
        for c in clusters:
            if np.linalg.norm(c["center"] - p[:3]) < radius:
                c["n"] += 1
                c["min"] = min(c["min"], p[3])
                break
        else:
            clusters.append({"center": p[:3].copy(), "n": 1, "min": p[3]})
    return clusters


def wall_thickness(mesh, samples=4000, seed=0):
    """Local thickness at sampled surface points: distance from the point, going inward along the
    normal, to the next surface. Returns array rows (x, y, z, thickness)."""
    if len(mesh.faces) == 0:
        return np.zeros((0, 4))
    pts, fidx = trimesh.sample.sample_surface_even(mesh, samples, seed=seed) if hasattr(trimesh.sample, "sample_surface_even") else trimesh.sample.sample_surface(mesh, samples)
    normals = mesh.face_normals[fidx]
    origins = pts - normals * 1e-4
    dirs = -normals
    try:
        from trimesh.ray.ray_triangle import RayMeshIntersector
        inter = RayMeshIntersector(mesh)
        locs, ray_idx, _ = inter.intersects_location(origins, dirs, multiple_hits=False)
    except Exception:
        return np.zeros((0, 4))
    out = np.full(len(pts), np.nan)
    d = np.linalg.norm(locs - origins[ray_idx], axis=1)
    out[ray_idx] = d
    ok = ~np.isnan(out)
    return np.column_stack([pts[ok], out[ok]])


def analyze(path, line_width=0.42, layer_height=0.2, bed=None, max_height=None, overhang_deg=45):
    m = load(path)
    r = {"file": str(path)}
    ext = m.extents if len(m.vertices) else np.zeros(3)
    r["bbox_size"] = [round(float(x), 3) for x in ext]
    r["triangles"] = int(len(m.faces))
    r["watertight"] = bool(m.is_watertight)
    r["winding_consistent"] = bool(m.is_winding_consistent)
    r["volume_mm3"] = round(float(m.volume), 2) if m.is_watertight else None
    r["volume_negative"] = bool(m.is_watertight and m.volume < 0)
    r["surface_area_mm2"] = round(float(m.area), 2)
    edges = m.edges_sorted
    _, counts = np.unique(edges, axis=0, return_counts=True)
    r["boundary_edges"] = int((counts == 1).sum())
    r["nonmanifold_edges"] = int((counts > 2).sum())
    r["degenerate_faces"] = int((m.area_faces < 1e-10).sum())
    try:
        bodies = m.split(only_watertight=False)
        r["bodies"] = len(bodies)
    except Exception:
        r["bodies"] = None

    # Units sanity.
    mx = float(ext.max()) if len(ext) else 0
    r["units_suspect"] = None
    if mx < 3:
        r["units_suspect"] = f"largest dimension is {mx:.2f} mm: model may be in cm/inches/meters (scale x10 / x25.4 / x1000?)"
    if bed is not None:
        bx, by = bed
        fits = (ext[0] <= bx and ext[1] <= by) or (ext[1] <= bx and ext[0] <= by)
        r["fits_bed"] = bool(fits)
        if mx > 3 * max(bx, by):
            r["units_suspect"] = f"largest dimension is {mx:.0f} mm, far beyond the bed: model may be in microns or 0.1mm"
    if max_height is not None:
        r["fits_height"] = bool(ext[2] <= max_height)

    # Facet orientation (as placed in the file; the slicer may re-place it on the bed).
    zmin = m.bounds[0][2] if len(m.vertices) else 0
    nz = m.face_normals[:, 2] if len(m.faces) else np.zeros(0)
    fz = m.triangles_center[:, 2] if len(m.faces) else np.zeros(0)
    on_bed = (fz - zmin) < layer_height * 0.5
    thr = -np.cos(np.radians(overhang_deg))
    down = (nz < thr) & ~on_bed
    r["bed_contact_area_mm2"] = round(float(m.area_faces[on_bed & (nz < -0.99)].sum()), 2) if len(m.faces) else 0
    r["overhang_facet_area_mm2"] = round(float(m.area_faces[down].sum()), 2) if len(m.faces) else 0
    flat_down = (nz < -0.99) & ~on_bed
    r["flat_ceiling_area_mm2"] = round(float(m.area_faces[flat_down].sum()), 2) if len(m.faces) else 0
    hist = {}
    for lo, hi in [(45, 60), (60, 75), (75, 90.1)]:
        ang = np.degrees(np.arccos(np.clip(-nz, -1, 1)))  # 0 = facing straight down
        sel = (~on_bed) & (nz < 0) & (90 - ang >= lo) & (90 - ang < hi)
        hist[f"{lo}-{int(hi)}deg_from_vertical"] = round(float(m.area_faces[sel].sum()), 2)
    r["overhang_histogram_mm2"] = hist
    if ext[2] > 0 and r["bed_contact_area_mm2"] > 0:
        r["height_to_base_ratio"] = round(float(ext[2] / np.sqrt(r["bed_contact_area_mm2"])), 2)

    # Wall thickness.
    th = wall_thickness(m) if r["watertight"] or r["boundary_edges"] < 50 else np.zeros((0, 4))
    if len(th):
        t = th[:, 3]
        r["thickness"] = {
            "min": round(float(t.min()), 3),
            "p1": round(float(np.percentile(t, 1)), 3),
            "p5": round(float(np.percentile(t, 5)), 3),
            "median": round(float(np.median(t)), 3),
            "samples": int(len(t)),
            "frac_below_1_line": round(float((t < line_width).mean()), 4),
            "frac_below_2_lines": round(float((t < 2 * line_width).mean()), 4),
        }
        thin = th[t < 2 * line_width]
        cl = _cluster_points(thin, radius=5.0)
        cl.sort(key=lambda c: c["min"])
        r["thin_spots"] = [{"at": [round(float(x), 2) for x in c["center"]], "min_thickness": round(float(c["min"]), 3),
                            "samples": c["n"]} for c in cl[:15]]
    # Members poking through plates, flat bottoms lifted off the bed.
    try:
        r["plates"] = plate_checks(m)
    except Exception as ex:
        r["plates"] = {"error": str(ex)}
    return r


# ---------------------------------------------------------------------------------------------
# Plates: large flat faces, and things that pass through them or stick out of them by mistake.

def planar_patches(m, min_area=150.0, angle_q=20.0, offset_q=0.3):
    """Groups of faces sharing one plane (normal within ~3°, offset within offset_q mm), largest first."""
    n = m.face_normals
    d = np.einsum("ij,ij->i", n, m.triangles_center)
    keys = np.c_[np.round(n * angle_q), np.round(d / offset_q)].astype(np.int64)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.ravel()
    areas = np.bincount(inv, weights=m.area_faces)
    out = []
    for g in np.nonzero(areas >= min_area)[0]:
        f = np.nonzero(inv == g)[0]
        w = m.area_faces[f]
        normal = (n[f] * w[:, None]).sum(0)
        normal /= np.linalg.norm(normal)
        offset = float((d[f] * w).sum() / w.sum())
        out.append({"faces": f, "area": float(areas[g]), "normal": normal, "offset": offset})
    out.sort(key=lambda p: -p["area"])
    return out


def _plane_basis(n):
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(n, a); u /= np.linalg.norm(u)
    return u, np.cross(n, u)


def _grid_clusters(pts2, radius):
    """Connected clusters of 2D points (cells of size `radius`, neighbours joined)."""
    if len(pts2) == 0:
        return []
    cell = np.floor(pts2 / radius).astype(np.int64)
    cells = {}
    for i, c in enumerate(map(tuple, cell)):
        cells.setdefault(c, []).append(i)
    seen, clusters = set(), []
    for c in cells:
        if c in seen:
            continue
        stack, members = [c], []
        seen.add(c)
        while stack:
            cc = stack.pop()
            members += cells[cc]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nb = (cc[0] + dx, cc[1] + dy)
                    if nb in cells and nb not in seen:
                        seen.add(nb); stack.append(nb)
        clusters.append(np.array(members))
    return clusters


def plate_checks(m, max_plate_thickness=15.0, max_poke=25.0, max_cap=6.0):
    """Find (1) members that pass through a plate and stick out a little on its other face, and
    (2) a large flat bottom lifted off the bed by something small underneath."""
    from shapely.geometry import MultiPoint
    import shapely
    res = {"pass_through": [], "lifted_base": None}
    if len(m.faces) == 0:
        return res
    patches = planar_patches(m)
    V = m.vertices
    try:
        from trimesh.ray.ray_triangle import RayMeshIntersector
        rays = RayMeshIntersector(m)
    except Exception:
        rays = None

    for p in patches[:12]:
        n, d = p["normal"], p["offset"]
        u, v = _plane_basis(n)
        tri2 = np.stack([m.triangles[p["faces"]] @ u, m.triangles[p["faces"]] @ v], axis=-1)
        polys = shapely.polygons(tri2)
        # The plate's real face (holes included), not its convex hull: a hull would claim the open space
        # around an L-bracket or under a ledge as "plate". `filled` closes the holes, because whatever comes
        # through the plate sits in one.
        face = shapely.union_all(shapely.buffer(polys[shapely.is_valid(polys)], 0.3)).buffer(-0.3)
        filled = face.convex_hull
        inner = filled.buffer(-1.0)
        if inner.is_empty or inner.area < 50:
            continue
        # Plate thickness: from the face inward to the opposite surface.
        t = None
        if rays is not None:
            fc = m.triangles_center[p["faces"]]
            pick = fc[np.linspace(0, len(fc) - 1, min(25, len(fc))).astype(int)]
            locs, ri, _ = rays.intersects_location(pick - n * 1e-3, np.tile(-n, (len(pick), 1)), multiple_hits=False)
            if len(locs):
                t = float(np.median(np.linalg.norm(locs - (pick[ri] - n * 1e-3), axis=1)))
        if t is None or t > max_plate_thickness or t < 0.8:
            continue  # too thick to be a plate, or a sliver of duplicate faces inside a messy mesh
        # Only outer faces: from a face buried inside another, not-merged body, a ray going outward crosses
        # an odd number of surfaces.
        if rays is not None:
            fc = m.triangles_center[p["faces"]]
            pick = fc[np.linspace(0, len(fc) - 1, min(15, len(fc))).astype(int)] + n * 1e-3
            _, ri = rays.intersects_id(pick, np.tile(n, (len(pick), 1)), multiple_hits=True)[:2]
            hits = np.bincount(ri, minlength=len(pick)) if len(ri) else np.zeros(len(pick), int)
            if np.mean(hits % 2 == 1) > 0.5:
                continue
        sv = V @ n - d
        P2 = np.c_[V @ u, V @ v]
        # Geometry in front of the face: whole triangles, so a sparse (decimated) mesh still gives true footprints.
        sf = sv[m.faces]
        fr = np.nonzero((sf.max(1) > 0.3) & (sf.min(1) > -t - 0.3) & (sf.max(1) < max_poke))[0]
        if len(fr) == 0:
            continue
        fpolys = shapely.polygons(P2[m.faces[fr]])
        okf = shapely.is_valid(fpolys) & (shapely.area(fpolys) > 1e-6)
        fronts = shapely.union_all(shapely.buffer(fpolys[okf], 0.2)).intersection(inner)
        back_mask = sv < -t - 0.3
        back_pts = P2[back_mask]
        if len(back_pts) == 0:
            continue
        for foot in getattr(fronts, "geoms", [fronts]):
            if foot.is_empty or foot.geom_type != "Polygon" or foot.area < 1.0:
                continue
            if foot.area > 0.3 * filled.area:
                continue  # a big feature on the face: a designed wall or boss, not a poke-through
            if not filled.buffer(-3.0).intersects(foot):
                continue  # at the plate's edge: a lip or a joint, not something coming through it
            ring = foot.buffer(10.0).difference(foot.buffer(0.5)).intersection(filled)
            if ring.intersection(face).area < 0.3 * ring.area:
                continue  # hardly any plate face around it, so not coming *through* the plate
            sel = fr[shapely.intersects(foot, shapely.centroid(fpolys))]
            if len(sel) == 0:
                continue
            h = float(sf[sel].max())
            near = shapely.contains_xy(foot.buffer(2.0), back_pts[:, 0], back_pts[:, 1])
            if not near.any():
                continue
            beyond = float((-sv[back_mask][near] - t).max())
            # A member coming through the plate shows as a low, roundish cap with much more of it behind the
            # plate than in front. Taller or long/thin features on a face (ribs, hooks, lips) are designs.
            roundness = 4 * np.pi * foot.area / foot.length ** 2
            if beyond >= max(3 * h, h + 3) and h <= max_cap and roundness >= 0.45:
                vids = np.unique(m.faces[sel])
                c3 = V[vids][sv[vids] > 0.3].mean(0)
                res["pass_through"].append({
                    "at": [round(float(x), 2) for x in c3], "sticks_out": round(h, 2), "plate_offset": round(float(d), 3),
                    "footprint_radius": round(float(np.sqrt(foot.area / np.pi)), 2),
                    "member_length_behind": round(beyond, 1), "plate_area": round(p["area"], 1),
                    "plate_thickness": round(t, 2), "plate_normal": [round(float(x), 2) for x in n],
                    "footprint_mm2": round(foot.area, 1),
                    "roundness": round(roundness, 2)})
    # Lifted base.
    z0 = m.bounds[0][2]
    down = [p for p in patches if p["normal"][2] < -0.98]
    if down:
        base = min(down, key=lambda p: -p["offset"])  # lowest downward face (offset = -z)
        zb = -base["offset"]
        if base["area"] >= 300 and 0.15 < zb - z0 <= 20:
            fz = m.triangles_center[:, 2]
            touching = m.area_faces[(fz - z0) < 0.2].sum()
            if touching < 0.25 * base["area"]:
                low = V[V[:, 2] < zb - 0.1]
                res["lifted_base"] = {"base_area": round(base["area"], 1), "lift": round(float(zb - z0), 2),
                                      "touching_area": round(float(touching), 1),
                                      "culprit_at": [round(float(x), 2) for x in low.mean(0)] if len(low) else None}
    return res
