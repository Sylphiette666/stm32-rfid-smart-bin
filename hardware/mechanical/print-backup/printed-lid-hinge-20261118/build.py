"""Build the replacement hinge and sweep it against the original CAD.
Dependencies: cadquery and trimesh. All dimensions are in millimetres.
"""
import json
from pathlib import Path

import cadquery as cq
import trimesh

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
AXIS_X, AXIS_Z = 46.5, 185.0
CENTRES_Y = (63.0, 127.0)
BARREL_RADIUS = 3.2
PIN_BORE = 3.35
EAR_SPANS = ((-9.0, -4.9), (2.9, 7.0))
INNER_SPAN = (-4.5, 2.5)


def box(x, y, z, dx, dy, dz):
    return cq.Solid.makeBox(dx, dy, dz, cq.Vector(x, y, z))


def tube(y0, y1, radius):
    return cq.Solid.makeCylinder(radius, y1-y0, cq.Vector(0, y0, 0), cq.Vector(0, 1, 0))


def hole(radius, height, origin, direction):
    return cq.Solid.makeCylinder(radius, height, cq.Vector(*origin), cq.Vector(*direction))


def union(base, additions):
    for addition in additions:
        base = base.fuse(addition)
    return base.clean()


def fixed_leaf():
    # Flat mounting face at X=3.5; the extra thickness projects away from the wall.
    plate = box(-1.1, -10, -12.0, 4.6, 20, 8.3)
    for start, end in EAR_SPANS:
        bridge = box(0.8, start, -4.4, 2.7, end-start, 2.8)
        plate = union(plate, [bridge, tube(start, end, BARREL_RADIUS)])
    # The same leaf fits both mounts. The two reliefs clear their different
    # rear-wall vertical ribs while leaving the other contact surfaces flat.
    for start, end in ((5.25, 8.35), (-10.5, -7.65)):
        plate = plate.cut(box(1.25, start, -12.5, 3.0, end-start, 6.75))
    for y in (-6, 6):
        plate = plate.cut(hole(1.4, 6, (-1.5, y, -7), (1, 0, 0)))
    return plate.cut(tube(-10, 8, PIN_BORE/2)).clean()


def moving_leaf():
    # Base is the old 2.1 mm leaf mating plane on top of L02.
    plate = box(2.6, -10, 2.1, 8.1, 20, 2.6)
    start, end = INNER_SPAN
    bridge = box(1.4, start, 2.1, 2.5, end-start, 2.6)
    plate = union(plate, [bridge, tube(start, end, BARREL_RADIUS)])
    for y in (-6, 6):
        plate = plate.cut(hole(1.2, 5, (7, y, 1), (0, 0, 1)))
    return plate.cut(tube(-5, 3, PIN_BORE/2)).clean()


def pin():
    # The cut below makes an uninterrupted build-plate face along the pin.
    # The neck is outside the bearing span. The radial clip engages this neck.
    pin_shape = union(tube(-10.6, -9, 2.18),
                      [tube(-9, 7.15, 1.50), tube(7.15, 8.65, 1.08),
                       tube(8.65, 9.75, 1.50)])
    return pin_shape.cut(box(-4, -12, -4, 8, 24, 2.85)).clean()


def clip():
    # Slide onto the neck from the side. The entry throat is narrower than
    # the circular seat. The 1.2 mm thickness fits inside the 1.5 mm groove.
    outer = tube(7.3, 8.5, 2.2)
    seat = tube(7.0, 8.8, 1.17)
    throat = box(0, 7, -.97, 3, 2, 1.94)
    opening = cq.Workplane("XZ", origin=(0, 9, 0)).polyline(
        [(1.5, -.97), (2.6, -1.4), (2.6, 1.4), (1.5, .97)]
    ).close().extrude(2).val()
    return outer.cut(seat).cut(throat).cut(opening).clean()


def oriented(part, name):
    # Lay the mounting plate down and support the overhanging knuckle from the bed.
    if name == "H01_wall_leaf":
        part = part.rotate((0, 0, 0), (0, 1, 0), 90)
    elif name == "H02_lid_leaf":
        part = part.rotate((0, 0, 0), (1, 0, 0), 180)
    elif name == "H04_retaining_clip":
        part = part.rotate((0, 0, 0), (1, 0, 0), 90)
    bounds = part.BoundingBox()
    return part.translate((-bounds.xmin, -bounds.ymin, -bounds.zmin))


def export_part(name, part):
    assert part.isValid() and len(part.Solids()) == 1, name
    cq.exporters.export(part, str(OUT / f"{name}.step"))
    file = OUT / f"{name}.stl"
    cq.exporters.export(oriented(part, name), str(file), tolerance=.015, angularTolerance=.08)
    mesh = trimesh.load_mesh(file, process=True)
    assert mesh.is_watertight and mesh.is_winding_consistent and len(mesh.split()) == 1, name
    assert abs(mesh.volume / part.Volume() - 1) < .01, name
    assert abs(mesh.bounds[0][2]) < .001
    return {"print_extent_mm": mesh.extents.round(3).tolist(), "volume_mm3": round(part.Volume(), 3)}


def placed(shape, y):
    return shape.translate((AXIS_X, y, AXIS_Z))


def open_lid(shape, degrees):
    return shape.rotate((AXIS_X, 0, AXIS_Z), (AXIS_X, 1, AXIS_Z), -degrees)


def overlap(a, b):
    aa, bb = a.BoundingBox(), b.BoundingBox()
    for axis in "xyz":
        if min(getattr(aa, axis+"max"), getattr(bb, axis+"max")) <= max(
            getattr(aa, axis+"min"), getattr(bb, axis+"min")
        ) + 1e-6:
            return 0
    return a.intersect(b).Volume()


def load_step(path):
    return cq.importers.importStep(str(path)).val()


def verify(fixed, moving, axle, keeper):
    lid_root = ROOT / "lid-fine-20261103" / "step"
    lid = load_step(lid_root / "L01_LIGHT_LID_ASSEMBLY.step")
    shoe = load_step(lid_root / "L02_HINGE_SHOE_ASSEMBLY.step")
    wall = load_step(ROOT / "wall-panels-20261102" / "step" / "W02_REAR.step")
    wall = wall.transformGeometry(cq.Matrix(
        [[0, 0, -1, 53], [-1, 0, 0, 167], [0, 1, 0, 5], [0, 0, 0, 1]]
    ))
    fixed_items = {"rear wall": wall}
    moving_items = {"lid": lid}
    assert overlap(axle, keeper) < .001
    assert overlap(axle, fixed) < .001 and overlap(keeper, fixed) < .001
    assert overlap(axle.translate((0, .2, 0)), fixed) > .01
    assert overlap(axle.translate((0, -.45, 0)), keeper) > .01
    assert overlap(keeper.translate((0, -.45, 0)), fixed) > .01
    for i, y in enumerate(CENTRES_Y):
        fixed_items[f"fixed leaf {i}"] = placed(fixed, y)
        fixed_items[f"printed pin {i}"] = placed(axle, y)
        fixed_items[f"retaining clip {i}"] = placed(keeper, y)
        moving_items[f"moving leaf {i}"] = placed(moving, y)
        moving_items[f"L02 {i}"] = shoe.translate((0, y-CENTRES_Y[0], 0))
        for j, dy in enumerate((-6.0, 6.0)):
            bolt = hole(1.25, 6, (0.6, dy, -7), (1, 0, 0))
            fixed_items[f"wall bolt {i}-{j}"] = placed(bolt, y)
            bolt = hole(1.0, 7.2, (7, dy, 0.6), (0, 0, 1))
            moving_items[f"shoe bolt {i}-{j}"] = placed(bolt, y)
        assert overlap(fixed_items[f"fixed leaf {i}"], wall) < .001
        assert overlap(moving_items[f"moving leaf {i}"], lid) < .001
        assert overlap(moving_items[f"moving leaf {i}"], moving_items[f"L02 {i}"]) < .001
    largest = 0
    pair_count = 0
    for angle in range(0, 71, 2):
        for label_a, shape_a in moving_items.items():
            posed = open_lid(shape_a, angle)
            for label_b, shape_b in fixed_items.items():
                volume = overlap(posed, shape_b)
                assert volume < .001, (angle, label_a, label_b, volume)
                largest = max(largest, volume)
                pair_count += 1
    assembly = cq.Compound.makeCompound([*fixed_items.values(), *moving_items.values()])
    cq.exporters.export(assembly, str(OUT / "two-hinges-with-lid-reference.step"))
    return {"angle_deg": [0, 70, 2], "pairs": pair_count, "max_overlap_mm3": largest}


if __name__ == "__main__":
    fixed, moving, axle, keeper = fixed_leaf(), moving_leaf(), pin(), clip()
    report = {
        "format": "P02 local mm", "axis_xz": [AXIS_X, AXIS_Z], "centres_y": CENTRES_Y,
        "mounting_pitch_mm": 12, "pin_bore_mm": PIN_BORE, "knuckle_od_mm": BARREL_RADIUS*2,
        "printed_pin_diameter_mm": 3, "clip_thickness_mm": 1.2,
        "clearance_between_knuckles_mm": .4,
        "parts": {name: export_part(name, part) for name, part in
                  (("H01_wall_leaf", fixed), ("H02_lid_leaf", moving),
                   ("H03_printed_pin", axle), ("H04_retaining_clip", keeper))},
        "sweep": verify(fixed, moving, axle, keeper),
        "physical_validation": False,
    }
    (OUT / "cad-check.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))
