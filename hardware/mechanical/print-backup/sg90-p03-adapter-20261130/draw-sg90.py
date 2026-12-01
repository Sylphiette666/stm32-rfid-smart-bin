"""Render the printed STL shapes and draw two labeled assembly views."""

import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


INK = "#152c42"
MUTED = "#465d70"
RULE = "#dce5ec"
P03 = "#8a9daa"
A01 = "#26877d"
A02 = "#d38437"
SERVO = "#347cc0"
ROD = "#276548"
FONT_DIR = Path("/System/Library/Fonts")
WIDTH, HEIGHT = 1520, 1610


def mesh(path):
    record = np.dtype([("normal", "<f4", 3), ("points", "<f4", (3, 3)), ("attr", "<u2")])
    return np.frombuffer(path.read_bytes(), dtype=record, offset=84)["points"].astype(float)


def rgb(value):
    return np.array([int(value[k:k+2], 16) for k in (1, 3, 5)], dtype=float)


def unit(vector):
    return vector / np.linalg.norm(vector)


def render_model(triangles, color, size, from_below=False):
    """Orthographic projection with per-pixel depth and solid face shading."""
    width, height = size
    right = unit(np.array([.90, .44, 0.]))
    near = unit(np.array([-.44, .90, -.40] if from_below else [.44, -.90, .68]))
    up = unit(np.array([0., 0., 1.]) - near * near[2])
    xy = triangles @ np.array([right, -up]).T
    lo, hi = xy.min(axis=(0, 1)), xy.max(axis=(0, 1))
    scale = min((width - 28) / (hi[0] - lo[0]), (height - 34) / (hi[1] - lo[1]))
    xy = (xy - (lo + hi) / 2) * scale + np.array([width/2, height/2])
    z = triangles @ near
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    lengths = np.linalg.norm(normal, axis=1)
    valid = lengths > 1e-8
    normal[valid] /= lengths[valid, None]
    light = unit(np.array([-.25, -.45, 1.]))
    shade = .70 + .30 * np.maximum(normal @ light, 0)
    surface = np.full((height, width), -np.inf)
    pixels = np.zeros((height, width, 4), dtype=np.uint8)
    for vs, depth, lightness in zip(xy[valid], z[valid], shade[valid]):
        x0, y0 = np.maximum(np.floor(vs.min(axis=0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(vs.max(axis=0)).astype(int) + 1, (width, height))
        u, v = vs[1] - vs[0], vs[2] - vs[0]
        area = u[0]*v[1] - u[1]*v[0]
        if abs(area) < 1e-8 or x0 >= x1 or y0 >= y1:
            continue
        yy, xx = np.ogrid[y0:y1, x0:x1]
        dx, dy = xx + .5 - vs[0, 0], yy + .5 - vs[0, 1]
        s = (dx*v[1] - dy*v[0]) / area
        t = (u[0]*dy - u[1]*dx) / area
        value = depth[0] + s*(depth[1] - depth[0]) + t*(depth[2] - depth[0])
        target = surface[y0:y1, x0:x1]
        visible = (s >= -1e-7) & (t >= -1e-7) & (s+t <= 1.0000001) & (value > target)
        target[visible] = value[visible]
        pixels[y0:y1, x0:x1][visible] = (*np.round(rgb(color) * lightness).astype(int), 255)
    return Image.fromarray(pixels)


class Drawing:
    def __init__(self):
        self.image = Image.new("RGB", (WIDTH, HEIGHT), "#ffffff")
        self.pen = ImageDraw.Draw(self.image)

    def text(self, x, y, label, size=33, color=INK, bold=False, anchor="la"):
        name = "STHeiti Medium.ttc" if bold else "STHeiti Light.ttc"
        font = ImageFont.truetype(str(FONT_DIR / name), size)
        self.pen.text((x, y), label, font=font, fill=color, anchor=anchor)

    def line(self, points, color=RULE, width=3):
        self.pen.line(points, fill=color, width=width, joint="curve")

    def arrow(self, start, end, color=MUTED, width=4):
        self.line([start, end], color, width)
        angle = math.atan2(end[1]-start[1], end[0]-start[0])
        for spread in (-.52, .52):
            x = end[0] - 17 * math.cos(angle + spread)
            y = end[1] - 17 * math.sin(angle + spread)
            self.line([end, (x, y)], color, width)

    def box(self, bounds, color, outline=None, radius=0):
        self.pen.rounded_rectangle(bounds, radius, fill=color, outline=outline, width=3)

    def dot(self, x, y, r, color, outline=None):
        self.pen.ellipse((x-r, y-r, x+r, y+r), fill=color, outline=outline, width=4)

    def section(self, y, title, subtitle=None):
        self.line([(66, y), (1454, y)])
        self.text(66, y+24, title, 40, bold=True)
        if subtitle:
            self.text(1454, y+29, subtitle, 28, MUTED, anchor="ra")

    def callout(self, label, text_pos, elbow, endpoint, color=INK):
        self.line([elbow, endpoint], color)
        self.dot(*endpoint, 5, color)
        self.text(*text_pos, label, 31, color, bold=True)


def draw_parts(drawing, parts_root):
    folder = parts_root / "sg90-p03-adapter-20261130"
    stand = mesh(parts_root / "stl/design/P03_servo_adjustable_stand.stl")
    base = mesh(folder / "A01_P03_offset_base.stl")
    seat = mesh(folder / "A02_SG90_sliding_seat.stl")
    # Undo the 90° rotation baked into each printed clip STL.
    def upright(part):
        return part[..., [0, 2, 1]] * [1, 1, -1]

    items = (
        (stand, P03, 248, "P03 双槽高支架", "两条竖槽用来调高低"),
        (upright(base), A01, 757, "A01 底座", "立面贴 P03，托台朝桶身"),
        (upright(seat), A02, 1272, "A02 舵机座", "底脚坐在 A01 托台上"),
    )
    for part, color, x, label, detail in items:
        panel = render_model(part, color, (340, 345), from_below=color == A01)
        drawing.image.paste(panel, (x-170, 128), panel)
        drawing.text(x, 485, label, 37, bold=True, anchor="ma")
        drawing.text(x, 538, detail, 28, MUTED, anchor="ma")
    for x in (490, 1010):
        drawing.arrow((x-55, 297), (x+55, 297))
        drawing.text(x, 252, "M3×16 ×2", 26, MUTED, anchor="ma")


def draw_cross_section(drawing):
    drawing.section(606, "SG90 从 P03 一侧穿进 A02", "夹片叠装侧视")
    a = drawing
    a.text(139, 703, "P03 侧", 31, MUTED, anchor="ma")
    a.text(1378, 703, "桶身侧", 31, MUTED, anchor="ma")
    a.arrow((184, 732), (1335, 732), RULE)

    # D increases left-to-right. Ear contact plane of A02 is to the left.
    a.box((198, 769, 242, 1060), P03)
    a.box((242, 928, 282, 1050), A01)
    a.box((242, 1020, 935, 1060), A01)
    a.pen.polygon([(281, 1060), (281, 1100), (474, 1060)], fill=A01)
    a.box((655, 776, 711, 850), A02)
    a.box((655, 920, 711, 1020), A02)
    a.box((655, 979, 898, 1020), A02)
    a.box((655, 853, 999, 917), SERVO, "#245a90", 7)
    a.box((632, 835, 655, 934), SERVO, "#245a90", 3)
    a.box((587, 870, 632, 900), "#ffffff", "#56758c", 3)
    a.box((563, 843, 584, 926), "#ffffff", "#56758c", 4)

    a.callout("白轴与舵盘朝 P03", (295, 790), (536, 836), (575, 881), "#224f77")
    a.callout("安装耳贴在 A02 左面", (980, 770), (976, 810), (645, 834), "#224f77")
    a.arrow((1060, 887), (1300, 887), SERVO)
    a.text(1058, 849, "蓝壳穿过窗口", 30, "#224f77", bold=True)
    a.text(1058, 909, "两耳各一颗 M2", 29, MUTED)
    a.text(220, 1117, "P03", 29, MUTED, anchor="ma")
    a.text(495, 1091, "A01 托台", 31, "#216e66", anchor="ma")
    a.text(730, 1069, "A02 底脚", 31, "#885017", anchor="ma")


def draw_linkage(drawing):
    drawing.section(1174, "连杆两端扣在哪", "从连杆同侧看 · 闭盖位置")
    a = drawing
    a.box((913, 1393, 1375, 1420), "#e7edf1", "#a6b7c3", 4)
    a.box((979, 1375, 1085, 1393), A02)
    a.pen.polygon([(990, 1377), (1020, 1332), (1035, 1332), (1065, 1377)], fill=A02)
    a.line([(364, 1406), (485, 1299)], SERVO, 22)
    a.line([(485, 1299), (1028, 1343)], ROD, 12)
    a.dot(364, 1406, 20, "#ffffff", SERVO)
    a.dot(912, 1406, 20, "#ffffff", "#6a8497")
    a.dot(485, 1299, 14, "#ffffff", ROD)
    a.dot(1028, 1343, 14, "#ffffff", ROD)
    a.text(80, 1286, "舵盘外孔 · 离轴约 20 mm", 30, "#224f77", True)
    a.text(738, 1252, "双球头连杆 · 球心距约 50 mm", 32, ROD, True, "ma")
    a.text(1070, 1300, "L03 竖耳横孔", 34, "#885017", True)
    a.text(1188, 1432, "L01 桶盖", 30, MUTED, anchor="ma")
    a.line([(364, 1445), (364, 1477), (912, 1477), (912, 1445)], "#8ea2b2")
    a.text(636, 1489, "白轴与合页轴同高、平行", 32, MUTED, anchor="ma")
    a.text(66, 1556, "先断电脱杆试装，空载定好舵盘后再断电挂杆。", 30, INK)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--parts-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    drawing = Drawing()
    drawing.text(66, 37, "SG90 舵机怎么装到桶盖机构", 58, bold=True)
    draw_parts(drawing, args.parts_root)
    draw_cross_section(drawing)
    draw_linkage(drawing)
    drawing.image.save(args.output, optimize=True)


if __name__ == "__main__":
    main()
