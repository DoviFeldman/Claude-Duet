"""Trusses and lattices that are connected by construction.

Model a lattice as a graph (nodes + struts), never as loose cylinders placed by eye. `Truss.build()` refuses to
produce a mesh unless:

  * every strut runs node-to-node (no strut ends anywhere but on a node),
  * every node is joined to >= 2 struts, or is an anchor buried in a solid (plate, boss),
  * every anchor is really inside a solid by >= the strut radius,
  * the whole graph plus solids is ONE connected piece,
  * no two struts that do not share a node come closer than `min_clearance` (default 3 mm surface gap; either
    give them a common node or keep them apart),
and then unions everything (nodes as spheres, struts as cylinders, solids) with manifold3d into one watertight
body. Use `prune()` after clipping a lattice to a region: it removes struts left hanging at the cut.

    from printcheck.designkit.truss import Truss, octet_lattice, box
    plates = [box((0,-18,0),(140,18,5)), box((0,-18,0),(6,18,140))]
    t = octet_lattice(origin=(6,-12,5), size=(100,24,100), cell=12, inside=lambda p: p[0]-6 + p[2]-5 <= 100)
    t.solids += plates
    t.anchor_inside_solids(); t.prune()
    mesh = t.build(radius=2.0)          # raises TrussError listing every defect, with coordinates
"""
import itertools
import numpy as np


class TrussError(ValueError):
    pass


def box(lo, hi):
    """Axis-aligned solid block, as a manifold3d Manifold."""
    from manifold3d import Manifold
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    return Manifold.cube(list(hi - lo)).translate(list(lo))


def _seg_dist(p1, q1, p2, q2):
    """Closest distance between segments p1q1 and p2q2."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = d1 @ d1, d2 @ d2, d2 @ r
    if a <= 1e-12 and e <= 1e-12:
        return float(np.linalg.norm(r)), p1, p2
    if a <= 1e-12:
        s, t = 0.0, np.clip(f / e, 0, 1)
    else:
        c = d1 @ r
        if e <= 1e-12:
            t, s = 0.0, np.clip(-c / a, 0, 1)
        else:
            b = d1 @ d2; den = a * e - b * b
            s = np.clip((b * f - c * e) / den, 0, 1) if den > 1e-12 else 0.0
            t = (b * s + f) / e
            if t < 0:
                t, s = 0.0, np.clip(-c / a, 0, 1)
            elif t > 1:
                t, s = 1.0, np.clip((b - c) / a, 0, 1)
    c1, c2 = p1 + d1 * s, p2 + d2 * t
    return float(np.linalg.norm(c1 - c2)), c1, c2


class Truss:
    def __init__(self):
        self.nodes = []        # xyz
        self.edges = set()     # (i, j), i < j
        self.anchors = set()   # node ids that are meant to be buried in a solid
        self.solids = []       # manifold3d Manifolds (plates, bosses...)
        self._index = {}

    def node(self, p, tol=1e-6):
        key = tuple(np.round(np.asarray(p, float) / max(tol, 1e-9)).astype(np.int64))
        if key not in self._index:
            self._index[key] = len(self.nodes)
            self.nodes.append(np.asarray(p, float))
        return self._index[key]

    def strut(self, a, b):
        i = a if isinstance(a, (int, np.integer)) else self.node(a)
        j = b if isinstance(b, (int, np.integer)) else self.node(b)
        if i != j:
            self.edges.add((min(i, j), max(i, j)))
        return i, j

    def degree(self):
        deg = np.zeros(len(self.nodes), int)
        for i, j in self.edges:
            deg[i] += 1; deg[j] += 1
        return deg

    def _inside_solid(self, p, depth):
        """True if p is inside some solid by at least `depth` (all 6 axis probes at +-depth are inside)."""
        from manifold3d import Manifold
        probe = Manifold.cube([2 * depth] * 3).translate(list(np.asarray(p) - depth))
        for s in self.solids:
            if abs((s ^ probe).volume() - probe.volume()) < 1e-6 * max(probe.volume(), 1):
                return True
        return False

    def anchor_inside_solids(self, depth=0.5):
        """Mark every node lying inside a solid as an anchor."""
        for k, p in enumerate(self.nodes):
            if self._inside_solid(p, depth):
                self.anchors.add(k)

    def prune(self):
        """Repeatedly drop struts hanging from nodes with a single strut (unless anchored): the leftovers of
        clipping a lattice to a shape. Returns how many struts were removed."""
        removed = 0
        while True:
            deg = self.degree()
            bad = {k for k in range(len(self.nodes)) if deg[k] == 1 and k not in self.anchors}
            if not bad:
                return removed
            drop = {e for e in self.edges if e[0] in bad or e[1] in bad}
            self.edges -= drop
            removed += len(drop)

    def problems(self, radius, min_clearance=None):
        """Every defect, as human-readable strings with coordinates."""
        out = []
        min_clearance = 2 * radius + 3.0 if min_clearance is None else min_clearance
        deg = self.degree()
        used = {k for e in self.edges for k in e}
        for k in sorted(used):
            if deg[k] < 2 and k not in self.anchors:
                out.append(f"dead end: node {k} at {np.round(self.nodes[k], 2).tolist()} has only one strut")
        for k in sorted(self.anchors & used):
            if self.solids and not self._inside_solid(self.nodes[k], radius):
                out.append(f"anchor node {k} at {np.round(self.nodes[k], 2).tolist()} is not buried >= {radius} mm in a solid")
        # one piece: struts + solids that anchors touch
        parent = list(range(len(self.nodes) + 1))
        def f(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]; a = parent[a]
            return a
        for i, j in self.edges:
            parent[f(i)] = f(j)
        S = len(self.nodes)  # all solids count as one body if they overlap; check that separately
        for k in self.anchors & used:
            parent[f(k)] = f(S)
        roots = {f(k) for k in used}
        if self.solids:
            roots.add(f(S))
        if len(roots) > 1:
            groups = {}
            for k in used:
                groups.setdefault(f(k), []).append(k)
            loose = [g for r, g in groups.items() if r != f(S)] if self.solids else sorted(groups.values(), key=len)[:-1]
            for g in loose:
                out.append(f"floating group of {len(g)} nodes (e.g. {np.round(self.nodes[g[0]], 2).tolist()}) "
                           f"is not connected to the rest")
        if len(self.solids) > 1:
            from manifold3d import Manifold
            u = Manifold.batch_boolean(self.solids, __import__("manifold3d").OpType.Add)
            if len(u.decompose()) > 1:
                out.append(f"the solids form {len(u.decompose())} separate pieces")
        # near misses between struts that share no node
        E = sorted(self.edges)
        P = np.array(self.nodes)
        for (a, b), (c, d) in itertools.combinations(E, 2):
            if len({a, b, c, d}) < 4:
                continue
            lo1, hi1 = np.minimum(P[a], P[b]), np.maximum(P[a], P[b])
            lo2, hi2 = np.minimum(P[c], P[d]), np.maximum(P[c], P[d])
            if np.any(lo1 - min_clearance > hi2) or np.any(lo2 - min_clearance > hi1):
                continue
            dist, c1, c2 = _seg_dist(P[a], P[b], P[c], P[d])
            if dist < min_clearance:
                kind = "cross through each other" if dist < 2 * radius else "nearly touch"
                out.append(f"struts {a}-{b} and {c}-{d} {kind} ({dist - 2 * radius:+.2f} mm surface gap) at "
                           f"{np.round((c1 + c2) / 2, 2).tolist()} without a shared node: add a node there or move them apart")
        return out

    def build(self, radius=2.0, node_radius=None, segments=24, min_clearance=None, allow=()):
        """Union of node spheres, strut cylinders and solids. Raises TrussError on any defect (pass phrases in
        `allow` to accept specific ones knowingly). Returns a trimesh.Trimesh."""
        import manifold3d as m3
        import trimesh
        probs = [p for p in self.problems(radius, min_clearance) if not any(a in p for a in allow)]
        if probs:
            raise TrussError(f"{len(probs)} truss defect(s):\n  " + "\n  ".join(probs[:40])
                             + (f"\n  ... +{len(probs) - 40} more" if len(probs) > 40 else ""))
        nr = node_radius or radius * 1.15
        used = sorted({k for e in self.edges for k in e})
        parts = list(self.solids)
        for k in used:
            parts.append(m3.Manifold.sphere(nr, segments).translate(list(self.nodes[k])))
        for i, j in self.edges:
            a, b = self.nodes[i], self.nodes[j]
            L = float(np.linalg.norm(b - a))
            cyl = m3.Manifold.cylinder(L, radius, radius, segments)
            T = trimesh.geometry.align_vectors([0, 0, 1], (b - a) / L)
            cyl = cyl.transform(T[:3, :4].tolist()) if hasattr(cyl, "transform") else cyl
            parts.append(cyl.translate(list(a)))
        u = m3.Manifold.batch_boolean(parts, m3.OpType.Add)
        pieces = u.decompose()
        if len(pieces) != 1:
            raise TrussError(f"union has {len(pieces)} separate pieces")
        mesh = u.to_mesh()
        return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts), process=True)


def octet_lattice(origin, size, cell, inside=None):
    """Octet-truss lattice (cube corners + face centres, every nearest-neighbour pair joined) filling a box,
    keeping only nodes for which inside(p) is true. Call prune() after adding solids/anchors."""
    t = Truss()
    o = np.asarray(origin, float); n = np.maximum(np.round(np.asarray(size, float) / cell).astype(int), 1)
    pts = []
    for i, j, k in itertools.product(range(n[0] + 1), range(n[1] + 1), range(n[2] + 1)):
        base = o + np.array([i, j, k]) * cell
        pts.append(base)
        for off in ((0.5, 0.5, 0), (0.5, 0, 0.5), (0, 0.5, 0.5)):
            q = base + np.array(off) * cell
            if np.all(q <= o + n * cell + 1e-9):
                pts.append(q)
    pts = [p for p in pts if inside is None or inside(p)]
    P = np.array(pts)
    nn = cell / np.sqrt(2)
    from scipy.spatial import cKDTree
    tree = cKDTree(P)
    for a, b in tree.query_pairs(nn * 1.01):
        t.strut(P[a], P[b])
    return t
