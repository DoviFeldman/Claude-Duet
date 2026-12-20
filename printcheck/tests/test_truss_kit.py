"""The design kit must refuse every joint defect. Run: PYTHONPATH=. python3 tests/test_truss_kit.py"""
from printcheck.designkit.truss import Truss, TrussError, box


def expect_error(t, phrase, **kw):
    try:
        t.build(**kw)
    except TrussError as e:
        assert phrase in str(e), f"expected '{phrase}' in:\n{e}"
        return
    raise AssertionError(f"build() accepted a truss with: {phrase}")


plate = box((0, -10, 0), (60, 10, 4))

# dead end: a strut from an anchored node to nowhere
t = Truss(); t.solids = [plate]
t.strut((10, 0, 2), (10, 0, 30)); t.strut((50, 0, 2), (10, 0, 30)); t.strut((10, 0, 30), (25, 0, 45))
t.anchor_inside_solids()
expect_error(t, "dead end", radius=1.5)
assert t.prune() == 1 and not t.problems(1.5), t.problems(1.5)

# floating group
t = Truss(); t.solids = [plate]
t.strut((10, 0, 2), (30, 0, 30)); t.strut((50, 0, 2), (30, 0, 30))
t.strut((10, 0, 40), (30, 0, 50)); t.strut((30, 0, 50), (50, 0, 40)); t.strut((50, 0, 40), (10, 0, 40))
t.anchor_inside_solids()
expect_error(t, "floating group", radius=1.5)

# near miss: a strut passing 1 mm (surface to surface) from a post without a shared node
t = Truss(); t.solids = [plate]
t.strut((10, 0, 2), (10, 0, 40)); t.strut((50, 0, 2), (50, 0, 40)); t.strut((10, 0, 40), (50, 0, 40))
t.strut((14, -8, 2), (14, 8, 30)); t.strut((14, 8, 30), (50, 0, 40)); t.strut((14, 8, 30), (10, 0, 40))
t.anchor_inside_solids()
expect_error(t, "nearly touch", radius=1.5)

# a clean triangle frame builds into one watertight body
t = Truss(); t.solids = [plate]
t.strut((10, 0, 2), (30, 0, 30)); t.strut((50, 0, 2), (30, 0, 30)); t.strut((10, 0, 2), (50, 0, 2))
t.anchor_inside_solids()
m = t.build(radius=1.5)
assert m.is_watertight and len(m.split()) == 1
print("truss kit: all defect checks OK")
