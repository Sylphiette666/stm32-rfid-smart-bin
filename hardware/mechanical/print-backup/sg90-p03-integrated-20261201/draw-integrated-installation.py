"""Draw the integrated SG90 mount from its assembly STEP and checked linkage coordinates."""
import argparse
import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import cadquery as cq
import numpy as np

INK = "#152c42"
MUTED = "#465d70"
RULE = "#dce5ec"
BRACKET = "#26877d"
SERVO = "#347cc0"
SERVO_INK = "#224f77"
ROD = "#276548"
LID_ARM = "#d38437"
HERE = Path(__file__).resolve().parent


def load_renderer():
    path = HERE.parent / "sg90-p03-adapter-20261130" / "draw-sg90.py"
    spec = spec_from_file_location("smartbin_servo_drawing", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HEIGHT = 1690
    return module


def triangles_from_step(path):
    shape = cq.importers.importStep(str(path)).val()
    vertices, indices = shape.tessellate(0.14, 0.14)
    points = np.asarray([point.toTuple() for point in vertices])
    return points[np.asarray(indices)]


def draw_bracket(drawing, helper, model, report):
    drawing.section(112, "一体支架外形", "P03、P04、A01 和 A02 合为一件")
    # The assembly Y axis points outward. The base renderer views from -Y.
    for x, mesh, description in (
        (76, model * [-1, -1, 1], "桶外看 · 白轴与舵盘一侧"),
        (826, model, "桶身侧看 · 蓝壳伸入一侧"),
    ):
        panel = helper.render_model(mesh, BRACKET, (618, 387))
        drawing.image.paste(panel, (x, 176), panel)
        drawing.text(x + 309, 559, description, 30, MUTED, anchor="ma")
    a, b = report["mounting_holes_xy_mm"]
    spacing = b[0] - a[0]
    travel = report["mounting_travel_y_mm"][1]
    drawing.text(66, 616, f"底脚直装 P02 原有两孔（{a[0]:g}，{a[1]:g}）和（{b[0]:g}，{b[1]:g}） · 孔距 {spacing:g} mm", 34, INK, bold=True)
    drawing.text(66, 659, f"两套 M3×16 加平垫和螺母 · 底脚长孔可向桶内外各调 {travel:g} mm", 29, MUTED)


def draw_insertion(drawing):
    drawing.section(719, "SG90 从桶外装入", "安装耳高度处的俯视剖面")
    d = drawing
    d.text(155, 795, "桶外 / 舵盘侧", 31, MUTED, anchor="ma")
    d.text(1365, 795, "桶身侧", 31, MUTED, anchor="ma")
    d.arrow((284, 823), (1285, 823), RULE)
    d.box((622, 856, 672, 918), BRACKET)
    d.box((622, 981, 672, 1039), BRACKET)
    d.box((622, 920, 1016, 979), SERVO, "#245a90", 5)
    d.box((605, 893, 622, 1005), SERVO, "#245a90", 3)
    d.box((567, 934, 605, 952), "#ffffff", "#56758c", 3)
    d.box((548, 908, 565, 975), "#ffffff", "#56758c", 4)
    d.callout("白轴和舵盘留在桶外侧", (72, 863), (413, 905), (552, 935), SERVO_INK)
    d.callout("安装耳贴在窗口的外侧", (945, 853), (940, 891), (613, 897), SERVO_INK)
    d.arrow((1018, 949), (1289, 949), SERVO)
    d.text(1035, 906, "蓝壳穿过窗口", 31, SERVO_INK, bold=True)
    d.text(1035, 970, "两耳各用一套 M2", 29, MUTED)
    d.text(647, 1052, "一体支架窗口", 29, "#216e66", anchor="ma")
    d.text(66, 1088, "M2 用机牙螺丝、小平垫和螺母。按实物确认螺丝长度。", 28, MUTED)


def draw_closed_linkage(drawing, report):
    drawing.section(1141, "合盖时两轴平齐，连杆斜放", "L01 平盖位置 · 桶盖画在右侧")
    servo_x, servo_z = report["servo_axis_xz_mm"]
    hinge_x, hinge_z = report["lid_hinge_axis_xz_mm"]
    pose = next(item for item in report["sampled_poses"] if item["lid_deg"] == 0)

    def project(x, z):
        return 301 + (x-servo_x)*10.6, 1454 - (z-servo_z)*10.6

    shaft = project(servo_x, servo_z)
    hinge = project(hinge_x, hinge_z)
    a = project(pose["servo_ball_mm"][0], pose["servo_ball_mm"][2])
    b = project(pose["lid_ball_mm"][0], pose["lid_ball_mm"][2])
    d = drawing
    d.box((hinge[0], hinge[1]-13, 1400, hinge[1]+13), "#e7edf1", "#a6b7c3", 4)
    d.box((b[0]-65, hinge[1]-36, b[0]+65, hinge[1]-13), LID_ARM)
    d.pen.polygon(
        [(b[0]-53, hinge[1]-35), (b[0]-6, b[1]), (b[0]+6, b[1]),
         (b[0]+53, hinge[1]-35)], fill=LID_ARM,
    )
    for x in range(int(shaft[0]), int(hinge[0])-12, 20):
        d.line([(x, shaft[1]), (x+10, shaft[1])], "#acbdc9", 2)
    d.line([shaft, a], SERVO, 21)
    d.line([a, b], ROD, 11)
    d.dot(*shaft, 19, "#ffffff", SERVO)
    d.dot(*hinge, 19, "#ffffff", "#6a8497")
    d.dot(*a, 13, "#ffffff", ROD)
    d.dot(*b, 13, "#ffffff", ROD)
    d.text(64, 1288, f"闭盖舵臂约 {pose['servo_arm_deg']:.1f}°", 29, SERVO_INK, bold=True)
    d.text(64, 1332, "舵臂外孔离轴约 20 mm", 28, SERVO_INK)
    d.text(829, 1244, "双球头中心距约 50 mm", 31, ROD, bold=True, anchor="ma")
    d.text(829, 1285, f"连杆向桶盖侧下斜约 {abs(pose['rod_deg']):.1f}°", 29, ROD, anchor="ma")
    d.text(1010, 1332, "L03 竖耳横孔", 31, "#885017", bold=True)
    d.text(1232, 1479, "L01 桶盖", 29, MUTED, anchor="ma")
    d.line([(shaft[0], 1492), (shaft[0], 1520),
            (hinge[0], 1520), (hinge[0], 1492)], "#8ea2b2")
    d.text((shaft[0]+hinge[0])/2, 1528, f"两轴水平相距 {hinge_x-servo_x:g} mm",
           29, MUTED, anchor="ma")
    d.text(66, 1586, "白轴与合页轴同高、平行。沿桶内外方向微调支架，让两球头处在同一运动平面。", 29, INK)
    d.text(66, 1633, "断电脱杆试装，空载定好舵盘，再断电扣上球杯。", 29, INK)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=HERE / "integrated-installation.png")
    args = parser.parse_args()
    renderer = load_renderer()
    report = json.loads((HERE / "cad-check.json").read_text())
    picture = renderer.Drawing()
    picture.text(66, 33, "SG90 一体支架安装", 60, bold=True)
    draw_bracket(picture, renderer, triangles_from_step(HERE / "P03_SG90_INTEGRATED.step"), report)
    draw_insertion(picture)
    draw_closed_linkage(picture, report)
    picture.image.save(args.output, optimize=True)


if __name__ == "__main__":
    main()
