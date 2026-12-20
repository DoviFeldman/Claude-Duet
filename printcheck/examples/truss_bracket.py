"""Octet-truss shelf bracket (rebuild of the factory's T2 truss bracket) made with printcheck.designkit.truss, so
every strut ends on a node, the lattice is buried in both plates, and the screw holes stay reachable.

    python examples/truss_bracket.py out.stl [cell_mm] [strut_radius_mm]
"""
import sys
import numpy as np
from manifold3d import Manifold
from printcheck.designkit.truss import Truss, box, octet_lattice

out = sys.argv[1] if len(sys.argv) > 1 else "truss_bracket.stl"
CELL = float(sys.argv[2]) if len(sys.argv) > 2 else 16.0
R = float(sys.argv[3]) if len(sys.argv) > 3 else 2.0
L, W, T_BASE, T_UP = 140.0, 36.0, 5.0, 6.0
HOLE_D, CSK_D = 4.5, 9.0
BASE_HOLES = [43.5, 119.5]   # x of the holes in the base plate
UP_HOLES = [42.0, 118.0]     # z of the holes in the upright
KEEPOUT = 7.0                # clear radius around each screw axis (screwdriver / screw head)

base = box((0, -W / 2, 0), (L, W / 2, T_BASE))
upright = box((0, -W / 2, 0), (T_UP, W / 2, L))


def countersunk(axis_pt, axis, depth):
    """Through hole + 90° countersink opening at the far end of `depth` along +axis."""
    h = Manifold.cylinder(depth + 2, HOLE_D / 2, HOLE_D / 2, 32).translate([0, 0, -1])
    cs = Manifold.cylinder(CSK_D / 2 - HOLE_D / 2 + 0.01, HOLE_D / 2, CSK_D / 2, 32).translate([0, 0, depth - (CSK_D / 2 - HOLE_D / 2)])
    m = h + cs
    if axis == "x":
        m = m.rotate([0, 90, 0])
    return m.translate(list(axis_pt))


holes = [countersunk((x, 0, 0), "z", T_BASE) for x in BASE_HOLES] + [countersunk((0, 0, z), "x", T_UP) for z in UP_HOLES]


def inside(p):
    x, y, z = p
    if (x - T_UP) + (z - T_BASE) > 100 + 1e-6:
        return False
    if any(np.hypot(x - hx, y) < KEEPOUT for hx in BASE_HOLES) or any(np.hypot(z - hz, y) < KEEPOUT for hz in UP_HOLES):
        return False
    return True


# Lattice origin half a strut-and-a-bit inside each plate, so boundary nodes are buried in the plates.
t = octet_lattice(origin=(T_UP - 2.5, -CELL / 2, T_BASE - 2.5), size=(96, CELL, 96), cell=CELL, inside=inside)
t.solids = [base, upright]
t.anchor_inside_solids(depth=0.5)
removed = t.prune()
print(f"lattice: {len(t.nodes)} nodes, {len(t.edges)} struts ({removed} dangling struts pruned), {len(t.anchors)} anchors")
mesh = t.build(radius=R)                       # raises TrussError if anything is wrong
import trimesh
import manifold3d as m3
cut = m3.Manifold.batch_boolean(holes, m3.OpType.Add)
mm = m3.Manifold(m3.Mesh(np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.uint32))) - cut
mo = mm.to_mesh()
res = trimesh.Trimesh(np.asarray(mo.vert_properties)[:, :3], np.asarray(mo.tri_verts))
assert res.is_watertight and len(res.split()) == 1
res.export(out)
print(f"wrote {out}: {len(res.faces)} triangles, volume {res.volume:.0f} mm³, watertight, 1 body")
