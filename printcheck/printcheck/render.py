"""Render sliced layers and overviews from parsed G-code paths, with problem regions marked."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import Rectangle

COLORS = {
    "Outer wall": "#ff7f0e", "Inner wall": "#ffd27f", "Overhang wall": "#1f3cff", "Sparse infill": "#b22222",
    "Internal solid infill": "#c8508c", "Top surface": "#e8463c", "Bottom surface": "#7d7d00", "Bridge": "#4fa3d9",
    "Internal Bridge": "#8ec5e8", "Gap infill": "#ffffff", "Support": "#2ca02c", "Support interface": "#145a14",
    "Support transition": "#5fbf5f", "Brim": "#2a9d8f", "Skirt": "#2a9d8f", "Ironing": "#ffb0b0",
    "Prime tower": "#777777", "Custom": "#999999",
}


def _segments(layer, scale_width=True):
    segs, cols, widths = [], [], []
    for feat, x0, y0, x1, y1, area in layer["paths"] or []:
        segs.append([(x0, y0), (x1, y1)])
        cols.append(COLORS.get(feat, "#aaaaaa"))
        widths.append(1.0)
    return segs, cols, widths


def layer_png(layers, idx, out, marks=(), title=None, zoom=None):
    L = layers[idx]
    fig, ax = plt.subplots(figsize=(8, 8), dpi=110)
    ax.set_facecolor("#202020")
    if idx > 0:
        s, _, _ = _segments(layers[idx - 1])
        ax.add_collection(LineCollection(s, colors="#555555", linewidths=0.8))
    s, c, w = _segments(L)
    ax.add_collection(LineCollection(s, colors=c, linewidths=1.2))
    for m in marks:
        x0, y0, x1, y1 = m["bbox"]
        pad = 1.0
        ax.add_patch(Rectangle((x0 - pad, y0 - pad), x1 - x0 + 2 * pad, y1 - y0 + 2 * pad, fill=False,
                               ec=m.get("color", "#ff00ff"), lw=2, ls="--"))
        ax.text(x0 - pad, y1 + pad + 0.5, m.get("label", ""), color=m.get("color", "#ff00ff"), fontsize=8)
    if zoom:
        ax.set_xlim(zoom[0], zoom[2]); ax.set_ylim(zoom[1], zoom[3])
    else:
        bb = L["bbox"]
        if bb[0] != float("inf"):
            p = 5
            ax.set_xlim(bb[0] - p, bb[2] + p); ax.set_ylim(bb[1] - p, bb[3] + p)
    ax.set_aspect("equal")
    used = sorted({p[0] for p in L["paths"] or []})
    handles = [plt.Line2D([], [], color=COLORS.get(u, "#aaaaaa"), lw=3, label=u) for u in used]
    if handles:
        ax.legend(handles=handles, loc="upper right", fontsize=7, facecolor="#333333", labelcolor="white")
    ax.set_title(title or f"layer {idx}  z={L['z']:.2f}  (grey = layer below)", fontsize=10)
    fig.tight_layout(); fig.savefig(out); plt.close(fig)
    return out


def overview_png(layers, out, marks=()):
    """Side elevations (X-Z and Y-Z): each extrusion shown at its layer height, colored by feature."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 6), dpi=100)
    for ax, axis in zip(axes, ("x", "y")):
        ax.set_facecolor("#202020")
        segs, cols = [], []
        for L in layers:
            for feat, x0, y0, x1, y1, _ in L["paths"] or []:
                a0, a1 = (x0, x1) if axis == "x" else (y0, y1)
                segs.append([(a0, L["z"]), (a1, L["z"])])
                cols.append(COLORS.get(feat, "#aaaaaa"))
        ax.add_collection(LineCollection(segs, colors=matplotlib.colors.to_rgba_array(cols), linewidths=0.8, antialiased=False))
        ax.autoscale(); ax.set_aspect("equal")
        for m in marks:
            a = m["at"][0] if axis == "x" else m["at"][1]
            ax.plot([a], [m["at"][2]], marker="x", color=m.get("color", "#ff00ff"), ms=12, mew=3)
            ax.annotate(m.get("label", ""), (a, m["at"][2]), color=m.get("color", "#ff00ff"), fontsize=8,
                        xytext=(5, 5), textcoords="offset points")
        ax.set_xlabel(f"{axis.upper()} (mm)"); ax.set_ylabel("Z (mm)")
        ax.set_title(f"side view looking along {'Y' if axis == 'x' else 'X'}")
    fig.tight_layout(); fig.savefig(out); plt.close(fig)
    return out


def mesh_marks_png(model_path, marks, out, title=""):
    """Shaded 3D views of the model with each mark circled (marks: [{"at": [x,y,z], "normal": [..], "label": str}]).
    One view looks straight at the first mark's face, the other is an oblique overview."""
    import numpy as np
    import trimesh
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    m = trimesh.load(model_path, force="mesh")
    L = np.array([0.3, -0.5, 0.8]); L /= np.linalg.norm(L)
    sh = 0.35 + 0.65 * np.clip(m.face_normals @ L, 0, 1)
    cols = np.c_[sh * 0.80, sh * 0.62, sh * 0.45, np.ones(len(sh))]
    views = [(25, -60)]
    n = np.array(marks[0].get("normal") or [0, -1, 0], float)
    views.insert(0, (float(np.degrees(np.arcsin(np.clip(n[2], -1, 1)))), float(np.degrees(np.arctan2(n[1], n[0])))))
    fig = plt.figure(figsize=(14, 7), dpi=80)
    lo, hi = m.bounds; c = (lo + hi) / 2; r = (hi - lo).max() / 2
    for i, (el, az) in enumerate(views):
        ax = fig.add_subplot(1, 2, i + 1, projection="3d")
        ax.computed_zorder = False  # draw the marks on top of the model, never hidden behind it
        ax.add_collection3d(Poly3DCollection(m.triangles, facecolors=cols, edgecolor="none", zorder=1))
        for mk in marks:
            p = np.array(mk["at"], float)
            ax.scatter(*p, s=900, facecolors="none", edgecolors="red", linewidths=3, depthshade=False, zorder=10)
            ax.text(*p, "  " + mk.get("label", ""), color="red", fontsize=11, weight="bold", zorder=11)
        ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
        ax.view_init(el, az); ax.set_box_aspect((1, 1, 1))
        ax.set_xlabel("X"); ax.set_ylabel("Y"); ax.set_zlabel("Z")
        ax.set_title(["looking at the flagged face", "overview"][i])
    fig.suptitle(title)
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def pieces_png(layers, obj, out, title=""):
    """3D view of the sliced extrusion paths: the main piece grey, every piece that never joins it in red, so a
    detached lattice / loose part is obvious. Paths are assigned to a piece by the diagnostics' island boxes."""
    import numpy as np
    from mpl_toolkits.mplot3d.art3d import Line3DCollection
    by_layer = {}
    for li, L in enumerate(obj.get("layers") or []):
        boxes = [(i["bbox"], i.get("component", 0)) for i in L.get("islands", [])]
        by_layer[round(L["z"], 2)] = boxes
    main, other = [], []
    for L in layers:
        boxes = by_layer.get(round(L["z"], 2), [])
        for feat, x0, y0, x1, y1, _ in L["paths"] or []:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            comp = 0
            for (bx0, by0, bx1, by1), c in boxes:
                if bx0 - 0.3 <= mx <= bx1 + 0.3 and by0 - 0.3 <= my <= by1 + 0.3:
                    comp = c
                    if c == 0:
                        break
            (main if comp == 0 else other).append([(x0, y0, L["z"]), (x1, y1, L["z"])])
    fig = plt.figure(figsize=(14, 7), dpi=80)
    allp = np.array([p for s in main + other for p in s]) if main or other else np.zeros((1, 3))
    lo, hi = allp.min(0), allp.max(0); c = (lo + hi) / 2; r = max((hi - lo).max() / 2, 1)
    for i, (el, az) in enumerate([(20, -60), (20, 120)]):
        ax = fig.add_subplot(1, 2, i + 1, projection="3d")
        ax.add_collection3d(Line3DCollection(main[::2], colors="#9a9a9a", linewidths=0.4))
        ax.add_collection3d(Line3DCollection(other, colors="#ff2020", linewidths=0.8))
        ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
        ax.view_init(el, az); ax.set_box_aspect((1, 1, 1))
    fig.suptitle(title or "red = pieces that never connect to the main (grey) part")
    fig.tight_layout(); fig.savefig(out); plt.close(fig)
    return out
