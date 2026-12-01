"""Closed-lid SG90 linkage illustration from the project CAD reference."""

import argparse
import json
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

SIZE = (1680, 1140)
PAPER = "#f6f8fa"
INK = "#172c40"
MUTED = "#455e72"
TEAL = "#176f60"
BLUE = "#185590"
OCHRE = "#92501c"
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def box(low, high):
    return cq.Solid.makeBox(*(np.array(high) - low).tolist(), cq.Vector(*low))


def cylinder(point, direction, radius, length, sides=None):
    if sides is None:
        return cq.Solid.makeCylinder(radius, length, cq.Vector(*point), cq.Vector(*direction))
    x, y, z = point
    points = [(x + radius * np.cos(a), y, z + radius * np.sin(a))
              for a in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
    wire = cq.Wire.makePolygon(points, close=True)
    return cq.Solid.extrudeLinear(wire, [], cq.Vector(*(np.array(direction) * length)))


def tube(point, direction, radius, inside, length, sides=None):
    return cylinder(point, direction, radius, length, sides).cut(
        cylinder(point, direction, inside, length))


def join(start, end, radius):
    step = np.asarray(end) - start
    length = np.linalg.norm(step)
    return cylinder(start, step / length, radius, length)


def cad_parts(directory, report):
    mount = cq.importers.importStep(str(directory / "P03_SG90_INTEGRATED.step")).val()
    yield mount.intersect(box((-12, 155, 164), (40, 199, 215))), "#478279"
    yield from linkage_parts(directory.parent, report)


def linkage_parts(parts_root, report):
    shaft_x, shaft_z = report["servo_axis_xz_mm"]
    ear = report["servo_ear_plane_y_mm"]
    pose = next(p for p in report["sampled_poses"] if p["lid_deg"] == 0)
    a = np.array(pose["servo_ball_mm"])
    b = np.array(pose["lid_ball_mm"])
    inward = np.array([0, -1, 0])
    upward = (0, 0, 1)
    axis = (0, 1, 0)
    lid_folder = parts_root / "lid-fine-20261103" / "step"

    def load(file):
        return cq.importers.importStep(str(file)).val()

    def at_y(point, y):
        return np.array([point[0], y, point[2]])

    lid = load(lid_folder / "L01_LIGHT_LID_ASSEMBLY.step")
    yield lid.intersect(box((45, 133, 182), (111, 180, 190))), "#9cafbf"
    yield load(lid_folder / "L03_LINK_ARM_ASSEMBLY.step"), "#dc8d43"

    # SG90 shell, output boss and horn dimensions are nominal hardware envelopes.
    center_x = shaft_x - report["assumed_shaft_offset_from_housing_center_mm"]
    servo_l, servo_h = report["servo_housing_mm"]
    yield box((center_x-servo_l/2, ear-17, shaft_z-servo_h/2),
              (center_x+servo_l/2, ear+2.0, shaft_z+servo_h/2)), "#397cc0"
    yield box((center_x-15.8, ear, shaft_z-2.2),
              (center_x+15.8, ear+2.1, shaft_z+2.2)), "#397cc0"
    for x in (center_x-13.75, center_x+13.75):
        yield cylinder((x, ear+2.0, shaft_z), axis, 1.65, 1.4), "#8593a0"

    horn_outer = a[1] - 2.6
    horn_inner = horn_outer - 2.7
    shaft = np.array([shaft_x, horn_inner, shaft_z])
    yield cylinder((shaft_x, ear+2, shaft_z), axis, 3.4, horn_inner-ear-1.6), "#d2dfec"
    crank = at_y(a, horn_inner)
    vector = crank - shaft
    perp = np.array([-vector[2], 0, vector[0]]) / np.linalg.norm(vector)
    profile = [shaft+3.15*perp, crank+2.55*perp, crank-2.55*perp, shaft-3.15*perp]
    wire = cq.Wire.makePolygon([cq.Vector(*p) for p in profile], close=True)
    horn = cq.Solid.extrudeLinear(wire, [], cq.Vector(0, 2.7, 0))
    horn = horn.fuse(cylinder(shaft, axis, 4.6, 2.7), cylinder(crank, axis, 2.55, 2.7))
    yield horn, "#e6e8ed"
    yield cylinder((shaft_x, horn_outer, shaft_z), axis, 1.7, .57), "#7d8a97"
    yield box((shaft_x-1.05, horn_outer+.57, shaft_z-.16),
              (shaft_x+1.05, horn_outer+.62, shaft_z+.16)), "#3d4e5f"

    # Both threaded ball studs point inboard. The centers share the same Y.
    for point, inside in [(a, horn_inner), (b, 172.0)]:
        x, y, z = point
        yield cylinder((x, inside-2.4, z), axis, .9, y-inside+2.4), "#909ca8"
        yield tube((x, inside, z), inward, 1.8, 1.0, 0.42), "#b3bdc9"
        yield tube((x, inside-.42, z), inward, 2.0, .92, 1.35, sides=6), "#788899"
        yield tube((x, y-1.55, z), axis, 2.9, 2.03, 3.1), "#277963"
        yield cq.Solid.makeSphere(2.10, cq.Vector(*point), angleDegrees1=-90), "#a8b9c6"
    direction = (b-a) / np.linalg.norm(b-a)
    yield join(a+2.6*direction, b-2.6*direction, .95), "#2d8270"
    for outer, inner in [(a+2.25*direction, a+9.6*direction),
                         (b-2.25*direction, b-9.6*direction)]:
        yield join(outer, inner, 1.65), "#216b58"

    for x in (60.0, 75.0):
        yield cylinder((x, 163.5, 187.56), upward, 2.17, 1.1), "#8e9aa7"
        yield box((x-1.1, 163.34, 188.66), (x+1.1, 163.66, 188.73)), "#46596a"


class View:
    def __init__(self):
        forward = np.array([.33, .86, .47])
        self.forward = forward / np.linalg.norm(forward)
        right = np.cross(self.forward, (0, 0, 1))
        right /= np.linalg.norm(right)
        up = np.cross(right, self.forward)
        self.basis = np.stack([right, -up, self.forward]).T
        self.center = np.array([46, 173, 185])
        self.origin = np.array([800, 475, 0])
        self.scale = np.array([10.25, 10.25, 1])

    def project(self, vertices):
        return (np.asarray(vertices) - self.center) @ self.basis * self.scale + self.origin


def raster_parts(image, view, parts):
    canvas = np.array(image)
    depth = np.full(canvas.shape[:2], -np.inf)
    light = np.array([.12, .38, .92])
    light /= np.linalg.norm(light)
    for part, color in parts:
        vertices, faces = part.tessellate(.13, .20)
        vertices = np.array([v.toTuple() for v in vertices])
        pixels = view.project(vertices)
        color = np.array(ImageColor.getrgb(color))
        for face in np.asarray(faces):
            world = vertices[face]
            normal = np.cross(world[1]-world[0], world[2]-world[0])
            magnitude = np.linalg.norm(normal)
            if magnitude < 1e-8 or normal @ view.forward <= 0:
                continue
            plane = pixels[face]
            x0, y0 = np.maximum(0, np.floor(plane[:, :2].min(axis=0))).astype(int)
            x1, y1 = np.minimum(np.array(SIZE)-1, np.ceil(plane[:, :2].max(axis=0))).astype(int)
            if x1 < x0 or y1 < y0:
                continue
            u, v = plane[1]-plane[0], plane[2]-plane[0]
            determinant = u[0]*v[1]-v[0]*u[1]
            if abs(determinant) < 1e-8:
                continue
            ys, xs = np.ogrid[y0:y1+1, x0:x1+1]
            dx, dy = xs+.5-plane[0, 0], ys+.5-plane[0, 1]
            s = (v[1]*dx-v[0]*dy)/determinant
            t = (u[0]*dy-u[1]*dx)/determinant
            z = plane[0, 2] + u[2]*s + v[2]*t
            patch = depth[y0:y1+1, x0:x1+1]
            mask = (s >= -1e-6) & (t >= -1e-6) & (s+t <= 1.000001) & (z > patch)
            patch[mask] = z[mask]
            shade = .70 + .32 * max(0, normal @ light / magnitude)
            canvas[y0:y1+1, x0:x1+1][mask] = np.minimum(255, color * shade)
    return Image.fromarray(canvas)


def font(size, bold=False):
    return ImageFont.truetype(FONT, size, index=int(bold))


def label(draw, xy, value, size=29, color=INK, bold=False, anchor="la"):
    draw.text(xy, value, fill=color, font=font(size, bold), anchor=anchor)


def arrow(draw, start, end, color, width=4, head=15):
    start, end = np.array(start), np.array(end)
    unit = (end-start) / np.linalg.norm(end-start)
    base = end - head*unit
    cross = .47 * head * np.array([-unit[1], unit[0]])
    draw.line([tuple(start), tuple(base)], fill=color, width=width)
    draw.polygon([tuple(end), tuple(base + cross), tuple(base - cross)], fill=color)


def callout(draw, view, name, anchor, elbow, target, color=INK, alignment="la"):
    point = tuple(view.project(target)[:2])
    tx, ty = anchor
    route = [(tx, ty+42), elbow, point]
    draw.line(route, fill="#ffffff", width=8, joint="curve")
    draw.line(route, fill=color, width=3, joint="curve")
    x, y = point
    draw.ellipse((x-6, y-6, x+6, y+6), fill=color, outline="#ffffff", width=2)
    bounds = draw.textbbox(anchor, name, font=font(30, True), anchor=alignment)
    left, top, right, bottom = bounds
    draw.rounded_rectangle((left-9, top-6, right+9, bottom+6), radius=6, fill="#f5f8fb")
    label(draw, anchor, name, 30, color, True, alignment)


def fastening_section(draw):
    draw.rounded_rectangle((49, 786, 1631, 1093), radius=22, fill="#ffffff", outline="#d3dfe7", width=2)
    label(draw, (83, 811), "① 舵盘外孔 / ② L03 横孔", 35, INK, True)
    label(draw, (83, 864), "带螺纹球销的剖面，五金略拉开", 28, MUTED)
    label(draw, (898, 819), "桶外 / 连杆侧", 28, TEAL, True)
    label(draw, (1538, 819), "桶内方向", 28, MUTED, True, "ra")
    arrow(draw, (1067, 840), (1365, 840), BLUE, 4, 17)
    label(draw, (1208, 801), "球销穿入方向", 25, BLUE, True, "ma")
    # Section across the pivot, horizontally unfolded to keep hardware readable.
    section = (1167, 892, 1209, 986)
    draw.rectangle(section, fill="#e9ac76", outline=OCHRE, width=3)
    draw.rectangle((1165, 927, 1210, 949), fill="#ffffff")
    draw.rounded_rectangle((1004, 929, 1457, 947), radius=5, fill="#9babb9", outline="#586c7a", width=2)
    for x in range(1278, 1449, 12):
        draw.line((x, 930, x+7, 946), fill="#6c7f8d", width=2)
    draw.rectangle((1232, 909, 1246, 968), fill="#bec8d1", outline="#5c7080", width=2)
    draw.polygon([(1280, 919), (1315, 919), (1327, 928), (1327, 949),
                  (1315, 958), (1280, 958), (1271, 949), (1271, 928)],
                 fill="#8394a4", outline="#526776", width=2)
    draw.line((914, 938, 1003, 938), fill=TEAL, width=16)
    draw.ellipse((976, 903, 1046, 973), fill="#e4f0ec", outline=TEAL, width=7)
    draw.ellipse((990, 917, 1032, 959), fill="#a2b5c2", outline="#5b7082", width=2)
    label(draw, (1008, 1003), "球杯扣住球头", 26, TEAL, True, "ma")
    label(draw, (1172, 1032), "舵盘 / 竖耳", 25, OCHRE, True, "ma")
    label(draw, (1298, 994), "平垫 → 螺母", 26, INK, True, "la")
    draw.line([(1240, 969), (1240, 984), (1280, 984), (1289, 1004)], fill=MUTED, width=2)
    draw.line([(1303, 961), (1337, 977)], fill=MUTED, width=2)
    label(draw, (83, 935), "舵盘背面、L03 桶内侧", 30, INK, True)
    label(draw, (83, 982), "先放平垫，再锁螺母。球杯装好后仍能摆动。", 27, MUTED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("sg90-l03-assembly.png"))
    args = parser.parse_args()
    report = json.loads((args.cad_dir / "cad-check.json").read_text())
    view = View()
    image = Image.new("RGB", SIZE, PAPER)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((49, 144, 1631, 757), radius=24, fill="#eaf0f5")
    image = raster_parts(image, view, cad_parts(args.cad_dir, report))
    draw = ImageDraw.Draw(image)
    label(draw, (55, 37), "SG90 舵盘与 L03 双球头连杆装配", 55, INK, True)
    label(draw, (60, 106), "从桶外斜上方看 · 名义闭盖姿态 · 支架与盖板局部", 25, MUTED)

    pose = report["sampled_poses"][0]
    a = pose["servo_ball_mm"]
    b = pose["lid_ball_mm"]
    sx, sz = report["servo_axis_xz_mm"]
    callout(draw, view, "M2 双球头连杆", (656, 181), (837, 237), (40.8, 179, 196.7), TEAL)
    callout(draw, view, "① 舵盘外孔球销", (143, 186), (413, 239), a, BLUE)
    callout(draw, view, "② L03 竖耳横孔", (1446, 202), (1262, 254), b, OCHRE, "ra")
    callout(draw, view, "L03 底脚贴盖顶", (1451, 375), (1303, 425), (77, 163.5, 187.56), OCHRE, "ra")
    callout(draw, view, "SG90 舵盘中心", (139, 566), (431, 610), (sx, a[1]-2.5, sz), BLUE)
    callout(draw, view, "L01 桶盖", (1480, 637), (1340, 658), (100, 148, 185.56), MUTED, "ra")
    label(draw, (853, 667), "桶外 / 连杆侧", 28, TEAL, True)
    arrow(draw, (835, 679), (764, 718), TEAL, 4, 16)
    fastening_section(draw)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    image.save(args.output, optimize=True)


if __name__ == "__main__":
    main()
