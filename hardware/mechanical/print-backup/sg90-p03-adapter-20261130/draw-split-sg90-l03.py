"""Draw the fitted P03/P04 and A01/A02 linkage from the pre-integration design."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from itertools import chain
from math import acos, atan2, cos, hypot, radians, sin
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw
import trimesh

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHARED = ROOT / "sg90-p03-integrated-20261201" / "draw-sg90-l03-assembly.py"
SPEC = spec_from_file_location("sg90_illustration", SHARED)
drawing = module_from_spec(SPEC)
SPEC.loader.exec_module(drawing)

P03 = "#498478"
P04 = "#767f9d"
A01 = "#55949f"
A02 = "#9e89bb"


class View(drawing.View):
    def __init__(self, direction, center, origin, zoom):
        vector = np.array(direction)
        self.forward = vector / np.linalg.norm(vector)
        right = np.cross(self.forward, (0, 0, 1))
        right /= np.linalg.norm(right)
        up = np.cross(right, self.forward)
        self.basis = np.stack([right, -up, self.forward]).T
        self.center = np.array(center)
        self.origin = np.array([*origin, 0])
        self.scale = np.array([zoom, zoom, 1])


class InstalledPrintMesh:
    def __init__(self, file, offset):
        mesh = trimesh.load_mesh(file)
        # Undo the 90 degree print rotation and origin shift, then flip
        # the local inward axis to world Y. Reflection reverses the winding.
        vertices = mesh.vertices[:, [0, 2, 1]] * [1, -1, -1] + offset
        self.vertices = [cq.Vector(*vertex) for vertex in vertices]
        self.faces = mesh.faces[:, [0, 2, 1]]

    def tessellate(self, *_):
        return self.vertices, self.faces


def bolt(point, direction, radius, height):
    return drawing.cylinder(point, direction, radius, height), "#aebcc7"


def old_stack():
    folder = ROOT / "step"
    stand = cq.importers.importStep(str(folder / "P03_servo_adjustable_stand.step")).val()
    tray = cq.importers.importStep(str(folder / "P04_servo_adjustable_tray.step")).val()
    base = InstalledPrintMesh(HERE / "A01_P03_offset_base.stl", (-21, 186, 177))
    seat = InstalledPrintMesh(HERE / "A02_SG90_sliding_seat.stl", (-16.5, 169, 196))
    return stand.translate((0, 186, 10)), tray.translate((0, 170, 5)), base, seat


def geometry():
    # Nominal closed pose from the pre-integration adapter design.
    shaft_x, shaft_z, ear_plane, ball_plane = 5, 185, 169, 179
    lid_x = 46.5 + 20*cos(radians(20))
    lid_z = shaft_z + 20*sin(radians(20))
    dx, dz = lid_x-shaft_x, lid_z-shaft_z
    distance = hypot(dx, dz)
    theta = atan2(dz, dx) + acos((distance**2 + 20**2 - 50**2)/(40*distance))
    a = (shaft_x + 20*cos(theta), ball_plane, shaft_z + 20*sin(theta))
    b = (lid_x, ball_plane, lid_z)
    return {
        "servo_axis_xz_mm": (shaft_x, shaft_z),
        "servo_ear_plane_y_mm": ear_plane,
        "servo_housing_mm": (22.7, 12.2),
        "assumed_shaft_offset_from_housing_center_mm": -5.8,
        "sampled_poses": [{"lid_deg": 0, "servo_ball_mm": a, "lid_ball_mm": b}],
    }


def overview_parts(stand, tray, base, seat):
    yield stand, P03
    yield tray, P04
    yield base, A01
    yield seat, A02
    for x in (15, 45):
        yield bolt((x, 191, 169), (0, 1, 0), 2.8, 1.2)
    for x in (20, 50):
        yield bolt((x, 198, 15), (0, 0, 1), 2.8, 1.2)
    for x in (40, 70):
        yield bolt((x, 180, 10), (0, 0, 1), 2.8, 1.2)


def closeup_parts(stand, base, seat):
    # The P03 top would hide the horn from this direction. Keep its lower
    # strip in view and show the full stand in the adjacent overview.
    yield stand.intersect(drawing.box((-.1, 185.9, 144), (60.1, 191.1, 166))), P03
    yield base, A01
    yield seat, A02
    for x in (-9.5, 34.5):
        yield bolt((x, 162.5, 167), (0, 0, 1), 2.8, 1.4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "split-sg90-l03-assembly.png")
    args = parser.parse_args()
    stand, tray, base, seat = old_stack()
    report = geometry()
    pose = report["sampled_poses"][0]
    a = np.array(pose["servo_ball_mm"])
    b = np.array(pose["lid_ball_mm"])

    overall = View((.28, -.86, .31), (23, 178, 105), (250, 485), 2.40)
    close = View((.27, .87, .39), (34, 174, 177), (1044, 465), 6.70)
    canvas = Image.new("RGB", drawing.SIZE, drawing.PAPER)
    pen = ImageDraw.Draw(canvas)
    pen.rounded_rectangle((49, 143, 426, 757), radius=22, fill="#eaf0f5")
    pen.rounded_rectangle((444, 143, 1631, 757), radius=22, fill="#eaf0f5")
    canvas = drawing.raster_parts(canvas, overall, overview_parts(stand, tray, base, seat))
    canvas = drawing.raster_parts(canvas, close, chain(
        closeup_parts(stand, base, seat), drawing.linkage_parts(ROOT, report)))
    pen = ImageDraw.Draw(canvas)

    drawing.label(pen, (54, 39), "分体支架的 SG90 舵盘与 L03 连杆装配", 52, drawing.INK, True)
    drawing.label(pen, (59, 105), "P03 立柱 + P04 托片 + A01 底座 + A02 舵机座", 26, drawing.MUTED)
    drawing.label(pen, (71, 164), "支架全貌 · 从桶身侧看", 25, drawing.INK, True)
    drawing.label(pen, (467, 164), "闭盖局部 · 从桶外斜上方看", 25, drawing.INK, True)
    def note(view, label, at, elbow, to, color=drawing.INK):
        drawing.callout(pen, view, label, at, elbow, to, color)

    note(overall, "P03 双槽立柱", (68, 442), (207, 489), (45, 186, 113))
    note(overall, "P04 托片", (73, 650), (159, 695), (10, 186, 10))
    note(close, "① 舵盘外孔球销", (482, 248), (758, 299), a, drawing.BLUE)
    note(close, "M2 双球头连杆", (1053, 235), (1190, 279), (a+b)/2, drawing.TEAL)
    note(close, "② L03 竖耳横孔", (1324, 293), (1400, 341), b, drawing.OCHRE)
    note(close, "A02 舵机座", (480, 475), (648, 494), (-8, 169, 174), "#614b84")
    note(close, "A01 底座", (484, 667), (667, 709), (-13, 173, 159), "#226472")
    note(close, "SG90 白轴朝 P03", (480, 349), (720, 395), (5, 176.6, 185), drawing.BLUE)
    note(close, "P03 局部剖开", (985, 660), (1058, 702), (32, 191, 160), "#2c6159")
    note(close, "L01 桶盖", (1429, 588), (1502, 620), (100, 148, 185.56), drawing.MUTED)
    drawing.label(pen, (1350, 686), "桶外 / P03 侧", 27, drawing.TEAL, True)
    drawing.arrow(pen, (1328, 701), (1261, 733), drawing.TEAL, 4, 14)
    drawing.fastening_section(pen)
    canvas.save(args.output, optimize=True)


if __name__ == "__main__":
    main()
