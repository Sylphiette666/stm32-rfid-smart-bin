"""Draw the PETG SG90 bracket from its release CAD and linkage check."""
import argparse
import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_DIR = HERE.parent / "sg90-p03-integrated-20261201"
BRACKET = "#236e68"
REINFORCEMENT = "#8b4f20"


def load_basis(path):
    spec = spec_from_file_location("smartbin_integrated_drawing", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def draw_presentation(drawing, helper, base, model, report):
    drawing.section(112, "一体支架和底脚固定", "P03、P04、A01 和 A02 合为一件")
    for x, mesh, description in (
        (76, model * [-1, -1, 1], "桶外看 · 白轴与舵盘一侧"),
        (826, model, "桶身侧看 · 蓝壳伸入一侧"),
    ):
        panel = helper.render_model(mesh, BRACKET, (618, 387))
        drawing.image.paste(panel, (x, 176), panel)
        drawing.text(x+309, 559, description, 30, base.MUTED, anchor="ma")
    drawing.callout("工字形立柱", (525, 315), (516, 354), (393, 373), REINFORCEMENT)
    drawing.callout("前翼缘接到底脚", (525, 443), (516, 481), (380, 512), REINFORCEMENT)
    drawing.callout("加深斜撑", (1257, 347), (1247, 383), (1175, 390), REINFORCEMENT)
    a, b = report["mounting_holes_xy_mm"]
    spacing = b[0]-a[0]
    travel = report["mounting_travel_y_mm"][1]
    drawing.text(
        66, 616,
        f"底脚直装 P02 两孔（{a[0]:g}，{a[1]:g}）和（{b[0]:g}，{b[1]:g}） · 孔距 {spacing:g} mm",
        34, base.INK, bold=True,
    )
    drawing.text(
        66, 659,
        f"两套 M3×16 加平垫和螺母 · 底脚长孔可向桶内外各调 {travel:g} mm",
        29, base.MUTED,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=HERE / "petg-installation.png")
    args = parser.parse_args()

    base = load_basis(BASE_DIR / "draw-integrated-installation.py")
    helper = base.load_renderer()
    picture = helper.Drawing()
    report = json.loads((HERE / "cad-check.json").read_text())
    picture.text(66, 33, "SG90 PETG 加固支架安装", 60, bold=True)
    draw_presentation(picture, helper, base, base.triangles_from_step(HERE / "P03_SG90_INTEGRATED.step"), report)
    base.draw_insertion(picture)
    base.draw_closed_linkage(picture, report)
    picture.image.save(args.output, optimize=True)


if __name__ == "__main__":
    main()
