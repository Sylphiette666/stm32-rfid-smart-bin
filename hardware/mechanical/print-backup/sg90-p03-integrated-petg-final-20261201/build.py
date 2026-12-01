"""Stiffen the P02-to-SG90 mount in the direction normal to the lid linkage."""

from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import cadquery as cq


OUT = Path(__file__).resolve().parent
BASELINE = OUT.parent / "sg90-p03-integrated-20261201"


def load_baseline():
    spec = spec_from_file_location("sg90_integrated", BASELINE / "build.py")
    model = module_from_spec(spec)
    spec.loader.exec_module(model)
    model.OUT = OUT
    return model


def loft_xz_sections(sections):
    wires = [
        cq.Wire.makePolygon([(x, y, z) for x, z in profile], close=True)
        for y, profile in sections
    ]
    return cq.Solid.makeLoft(wires, ruled=True)


def yz_prism(x0, x1, profile):
    wire = cq.Wire.makePolygon([(x0, y, z) for y, z in profile], close=True)
    return cq.Solid.extrudeLinear(wire, [], cq.Vector(x1-x0, 0, 0))


def build(model):
    original = model.build()
    # Turn the rear mast into an I-shaped section. The thinner web joins the
    # forward flange to the existing rear flange on the same printing face.
    web_profile = [(34, 12), (39, 12), (33.2, 173), (28.2, 173)]
    wide_profile = [(30.3, 29), (42.4, 29), (36, 170), (24.7, 173)]
    narrow_profile = [(33.4, 24), (38.3, 24), (33.2, 171), (28.1, 173)]
    web = model.xz_prism(web_profile, 177, 189)
    flange = loft_xz_sections([
        (174.5, wide_profile), (178.5, wide_profile), (184.5, narrow_profile),
    ])

    # Carry the front flange down into the outboard edge of the screw pad.
    # The lower pad still has a 5 mm grip under the M3 washer.
    front_toe = model.box(30.7, 173.5, 5, 36.5, 191, 10)
    root_return = yz_prism(31.0, 35.3, [
        (173.8, 9), (173.8, 32), (179.0, 45), (188.8, 43), (194.5, 9),
    ])
    root_web = model.xz_prism([(34, 9), (41, 9), (40, 34), (32, 41)],
                              178.5, 188.9)

    # Deepen the diagonal through its middle and tie its head into both
    # mast flanges. Its root and the two screw drives remain accessible.
    brace = model.xz_prism([(68.7, 14), (74.7, 14), (32.7, 162), (27.4, 163)],
                           184.5, 192)
    brace_root = yz_prism(71.0, 76.2, [
        (181.0, 9), (181.0, 21), (187.6, 32), (195, 29), (195, 9),
    ])
    joined = original.fuse(web, flange, front_toe, root_return, root_web, brace, brace_root)
    clearances = []
    for x in model.BASE_HOLES:
        clearances.append(model.box(x-4.5, 178, 10, x+4.5, 182, 31))
        clearances.extend(model.cylinder((x, y, 10), 9, 21, (0, 0, 1)) for y in (178, 182))
        clearances.append(model.base_slot(x))
    return joined.cut(*clearances).clean()


def main():
    model = load_baseline()
    mount = build(model)
    report = model.verify(mount)
    report.update(model.export(mount))
    report["variant"] = "PETG FINAL"
    report["reinforcements"] = ["I-section mast", "front foot return", "deeper diagonal"]
    report["baseline_unreinforced_volume_mm3"] = round(model.build().Volume(), 1)
    (OUT / "cad-check.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
