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
    return r
