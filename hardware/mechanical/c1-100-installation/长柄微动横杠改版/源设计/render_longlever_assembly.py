"""Render publication-grade exploded, top-down, cross-section, and wiring assembly diagrams
for the SmartBin C1 100 mm long-lever front bumper (13B / 14B / 15B).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import vtk
from vtk.util.numpy_support import vtk_to_numpy

DEFAULT_STEP = (
    Path(__file__).resolve().parent / "C1_100_长柄微动横杠_装配.step"
)
FONT_PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"

# House palette (consistent with c1-100-upper-integrated & c1-100-lid-and-linkage)
BG = "#f4f7fa"
PANEL_BG = "#ffffff"
BORDER = "#cfdce6"
INK = "#172d40"
MUTED = "#4d6475"
ACCENT = "#1d6b87"
BADGE_BG = "#e6f2f7"
BADGE_EDGE = "#a8cad9"

C_DECK = "#bccad5"
C_FLEX = "#1f847b"
C_BAR = "#b24c5b"
C_SWITCH = "#324658"
C_LEVER = "#8fa5b8"
C_M3 = "#4d6478"
C_M2 = "#2d5f8a"
C_NUT = "#c28d38"
C_WARN = "#c24b2c"
C_WARN_BG = "#fdf1ed"
C_WARN_EDGE = "#e9b5a6"
C_OK = "#1e7a52"
C_OK_BG = "#eaf6f0"
C_LINE = "#d8e3eb"
C_RED = "#c53b4a"
C_BLUE = "#2c6496"
C_GREEN = "#1e7e68"
C_PURPLE = "#6d559e"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size, index=int(bold))


def rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> cq.Solid:
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0))


def load_parts(step_path: Path) -> dict[str, cq.Shape]:
    assy = cq.Assembly.importStep(str(step_path))
    parts = {
        name: obj.obj.moved(obj.loc)
        for name, obj in assy.objects.items()
        if obj.obj is not None
    }
    return parts


def to_polydata(shape: cq.Shape, lin_def: float = 0.12, ang_def: float = 0.20) -> vtk.vtkPolyData:
    pts, faces = shape.tessellate(lin_def, ang_def)
    vtk_pts = vtk.vtkPoints()
    for p in pts:
        vtk_pts.InsertNextPoint(p.x, p.y, p.z)
    cells = vtk.vtkCellArray()
    for f in faces:
        cells.InsertNextCell(3)
        for idx in f:
            cells.InsertCellPoint(idx)
    pd = vtk.vtkPolyData()
    pd.SetPoints(vtk_pts)
    pd.SetPolys(cells)
    clean = vtk.vtkCleanPolyData()
    clean.SetInputData(pd)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputConnection(clean.GetOutputPort())
    normals.AutoOrientNormalsOn()
    normals.ConsistencyOn()
    normals.SetFeatureAngle(42)
    normals.Update()
    return normals.GetOutput()


def render_scene(
    items: list[tuple[cq.Shape, str, bool, float]],
    size: tuple[int, int],
    focus: tuple[float, float, float],
    direction: tuple[float, float, float],
    view_up: tuple[float, float, float],
    parallel_scale: float,
    bg_hex: str = PANEL_BG,
    edge_angle: float = 42.0,
    edge_opacity: float = 0.34,
):
    """Render list of (shape, hex_color, draw_edges, opacity) with parallel projection."""
    ren = vtk.vtkRenderer()
    ren.SetBackground(*rgb(bg_hex))
    ren.SetAutomaticLightCreation(False)

    win = vtk.vtkRenderWindow()
    win.SetSize(size[0], size[1])
    win.SetMultiSamples(8)
    win.OffScreenRenderingOn()
    win.AddRenderer(ren)

    for shape, color_hex, draw_edges, opacity in items:
        pd = to_polydata(shape)
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputData(pd)
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        prop = actor.GetProperty()
        prop.SetColor(*rgb(color_hex))
        prop.SetOpacity(opacity)
        prop.SetInterpolationToPhong()
        prop.SetAmbient(0.28)
        prop.SetDiffuse(0.72)
        prop.SetSpecular(0.16 if not draw_edges else 0.08)
        prop.SetSpecularPower(22)
        ren.AddActor(actor)

        if draw_edges:
            fe = vtk.vtkFeatureEdges()
            fe.SetInputData(pd)
            fe.BoundaryEdgesOff()
            fe.ManifoldEdgesOff()
            fe.NonManifoldEdgesOff()
            fe.FeatureEdgesOn()
            fe.SetFeatureAngle(edge_angle)
            fe.ColoringOff()
            lmap = vtk.vtkPolyDataMapper()
            lmap.SetInputConnection(fe.GetOutputPort())
            lactor = vtk.vtkActor()
            lactor.SetMapper(lmap)
            lactor.GetProperty().SetColor(*rgb("#2f4354"))
            lactor.GetProperty().SetOpacity(edge_opacity * min(1.0, opacity + 0.15))
            lactor.GetProperty().SetLineWidth(1.0)
            ren.AddActor(lactor)

    foc = np.array(focus, dtype=float)
    dvec = np.array(direction, dtype=float)
    dvec = dvec / np.linalg.norm(dvec)

    cam = ren.GetActiveCamera()
    cam.ParallelProjectionOn()
    cam.SetFocalPoint(*foc)
    cam.SetPosition(*(foc + dvec * 500.0))
    cam.SetViewUp(*view_up)
    cam.SetParallelScale(parallel_scale)
    ren.ResetCameraClippingRange()

    # Balanced 3-point lighting relative to camera hemisphere
    up = np.array(view_up, dtype=float)
    up = up - np.dot(up, dvec) * dvec
    up = up / np.linalg.norm(up)
    right = np.cross(up, dvec)
    right = right / np.linalg.norm(right)

    lights = [
        (dvec * 1.1 - right * 0.65 + up * 0.85, 0.72),
        (dvec * 0.5 + right * 0.90 + up * 0.25, 0.42),
        (dvec * 0.8 - right * 0.20 - up * 0.80, 0.24),
    ]
    for ldir, strength in lights:
        light = vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetPosition(*(foc + ldir * 450.0))
        light.SetFocalPoint(*foc)
        light.SetIntensity(strength)
        ren.AddLight(light)

    win.Render()
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(win)
    w2i.ReadFrontBufferOff()
    w2i.Update()
    arr = vtk_to_numpy(w2i.GetOutput().GetPointData().GetScalars())
    img = Image.fromarray(np.flipud(arr.reshape(size[1], size[0], 3)))

    def proj(xyz: tuple[float, float, float], _win=win, _ren=ren) -> tuple[int, int]:
        _ren.SetWorldPoint(xyz[0], xyz[1], xyz[2], 1.0)
        _ren.WorldToDisplay()
        x, y, _ = _ren.GetDisplayPoint()
        return (int(round(x)), int(round(size[1] - y)))

    return img, proj


def part_style(name: str) -> tuple[str, bool, float]:
    if "Deck" in name and not name.startswith("M3_"):
        return C_DECK, True, 0.95
    if "Nut" in name or "Locknut" in name:
        return C_NUT, False, 1.0
    if name.startswith("M2_"):
        return C_M2, False, 1.0
    if name.startswith("M3_"):
        return C_M3, False, 1.0
    if name.startswith("13B_"):
        return C_BAR, True, 1.0
    if name.startswith("14B_") or name.startswith("15B_"):
        return C_FLEX, True, 1.0
    if name.startswith("Long_Lever"):
        return C_LEVER, True, 1.0
    if name.startswith("Switch_Body"):
        return C_SWITCH, True, 1.0
    return "#6b8090", True, 1.0


def rounded_card(draw: ImageDraw.ImageDraw, xy, r=14, fill=PANEL_BG, outline=BORDER, width=2):
    draw.rounded_rectangle(xy, radius=r, fill=fill, outline=outline, width=width)


def draw_header(draw: ImageDraw.ImageDraw, w: int, subtitle: str, title: str, badge: str):
    draw.text((40, 22), subtitle, font=font(20, True), fill=MUTED)
    draw.text((40, 50), title, font=font(38, True), fill=INK)
    bf = font(20, True)
    bbox = draw.textbbox((0, 0), badge, font=bf)
    bw = bbox[2] - bbox[0] + 34
    bx1 = w - 40
    bx0 = bx1 - bw
    draw.rounded_rectangle((bx0, 48, bx1, 90), radius=10, fill=BADGE_BG, outline=BADGE_EDGE, width=2)
    draw.text(((bx0 + bx1) // 2, 69), badge, anchor="mm", font=bf, fill=ACCENT)
    draw.line((40, 108, w - 40, 108), fill=BORDER, width=2)


def draw_footer(draw: ImageDraw.ImageDraw, w: int, h: int, left: str, right: str):
    draw.line((40, h - 46, w - 40, h - 46), fill=BORDER, width=1)
    draw.text((40, h - 24), left, anchor="lm", font=font(17), fill=MUTED)
    draw.text((w - 40, h - 24), right, anchor="rm", font=font(17, True), fill=MUTED)


def dashed_line(draw: ImageDraw.ImageDraw, p0, p1, color, width=2, dash=8, gap=6):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = (dx * dx + dy * dy) ** 0.5
    if dist < 1e-3:
        return
    ux, uy = dx / dist, dy / dist
    t = 0.0
    while t < dist:
        t_end = min(dist, t + dash)
        a = (p0[0] + ux * t, p0[1] + uy * t)
        b = (p0[0] + ux * t_end, p0[1] + uy * t_end)
        draw.line((a, b), fill=color, width=width)
        t += dash + gap


def arrow_head(draw: ImageDraw.ImageDraw, p0, p1, color, length=12, half_w=5):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = (dx * dx + dy * dy) ** 0.5
    if dist < 1e-3:
        return
    ux, uy = dx / dist, dy / dist
    base = (p1[0] - ux * length, p1[1] - uy * length)
    pts = [
        p1,
        (base[0] - uy * half_w, base[1] + ux * half_w),
        (base[0] + uy * half_w, base[1] - ux * half_w),
    ]
    draw.polygon(pts, fill=color)


def dashed_arrow(draw: ImageDraw.ImageDraw, p0, p1, color, width=2, dash=7, gap=5, head=11):
    dashed_line(draw, p0, p1, color, width=width, dash=dash, gap=gap)
    arrow_head(draw, p0, p1, color, length=head, half_w=head * 0.44)


def double_arrow(draw: ImageDraw.ImageDraw, p0, p1, color, width=2, head=10):
    draw.line((p0, p1), fill=color, width=width)
    arrow_head(draw, p1, p0, color, length=head, half_w=head * 0.44)
    arrow_head(draw, p0, p1, color, length=head, half_w=head * 0.44)


def draw_multiline_anchored(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: str,
    anchor_x: str = "l",
    anchor_y: str = "t",
    line_gap: int = 4,
):
    lines = text.split("\n")
    sizes = [draw.textbbox((0, 0), ln, font=fnt) for ln in lines]
    heights = [b[3] - b[1] for b in sizes]
    widths = [b[2] - b[0] for b in sizes]
    total_h = sum(heights) + line_gap * max(0, len(lines) - 1)
    y = xy[1] if anchor_y == "t" else (xy[1] - total_h // 2 if anchor_y == "m" else xy[1] - total_h)
    max_w = max(widths) if widths else 0
    for ln, b, lh, lw in zip(lines, sizes, heights, widths):
        x = xy[0] if anchor_x == "l" else (xy[0] - lw // 2 if anchor_x == "m" else xy[0] - lw)
        draw.text((x - b[0], y - b[1]), ln, font=fnt, fill=fill)
        y += lh + line_gap
    x0 = xy[0] if anchor_x == "l" else (xy[0] - max_w // 2 if anchor_x == "m" else xy[0] - max_w)
    y0 = xy[1] if anchor_y == "t" else (xy[1] - total_h // 2 if anchor_y == "m" else xy[1] - total_h)
    return (x0, y0, x0 + max_w, y0 + total_h)


def callout(
    draw: ImageDraw.ImageDraw,
    target: tuple[int, int],
    label_xy: tuple[int, int],
    title: str,
    subtitle: str = "",
    color: str = ACCENT,
    align: str = "l",
    elbow: tuple[int, int] | None = None,
    badge_num: str | None = None,
    title_size: int = 19,
    sub_size: int = 15,
    halo: str = PANEL_BG,
):
    lx, ly = label_xy
    if badge_num is not None:
        r = 14
        bx = lx + r if align == "l" else lx - r
        by = ly
        tx = lx + 2 * r + 8 if align == "l" else lx - 2 * r - 8
    else:
        tx = lx

    tf = font(title_size, True)
    sf = font(sub_size, False)
    tb = draw.textbbox((tx, ly - 1 if subtitle else ly), title, font=tf,
                       anchor=("lb" if (align == "l" and subtitle) else ("rb" if (align == "r" and subtitle) else ("lm" if align == "l" else "rm"))))
    if subtitle:
        lines = subtitle.split("\n")
        s_sizes = [draw.textbbox((0, 0), ln, font=sf) for ln in lines]
        s_w = max(b[2] - b[0] for b in s_sizes)
        s_h = sum(b[3] - b[1] for b in s_sizes) + 3 * max(0, len(lines) - 1)
        sx0 = tx if align == "l" else tx - s_w
        sy0 = ly + 3
        x0 = min(tb[0], sx0) - 4
        y0 = min(tb[1], sy0) - 2
        x1 = max(tb[2], sx0 + s_w) + 4
        y1 = max(tb[3], sy0 + s_h) + 2
    else:
        x0, y0, x1, y1 = tb[0] - 4, tb[1] - 2, tb[2] + 4, tb[3] + 2

    # Start leader line cleanly from the INNER edge of the label (never crosses text or badge!)
    start = (x1 + 6, ly) if align == "l" else (x0 - 6, ly)
    pts = [start, elbow, target] if elbow is not None else [start, target]
    draw.line(pts, fill=halo, width=6, joint="curve")
    draw.line(pts, fill=color, width=2, joint="curve")
    draw.ellipse(
        (target[0] - 5, target[1] - 5, target[0] + 5, target[1] + 5),
        fill=color,
        outline=halo,
        width=2,
    )

    draw.rounded_rectangle((x0, y0, x1, y1), radius=4, fill=halo)
    if badge_num is not None:
        draw.ellipse((bx - r, by - r, bx + r, by + r), fill=color, outline=halo, width=2)
        draw.text((bx, by), badge_num, anchor="mm", font=font(16, True), fill="white")

    if subtitle:
        draw.text((tx, ly - 1), title, font=tf, fill=INK, anchor=("lb" if align == "l" else "rb"))
        draw_multiline_anchored(draw, (tx, ly + 3), subtitle, sf, MUTED, anchor_x=align, anchor_y="t", line_gap=3)
    else:
        draw.text((tx, ly), title, font=tf, fill=INK, anchor=("lm" if align == "l" else "rm"))


def build_diagram_1_exploded(parts: dict[str, cq.Shape], out_path: Path):
    """Diagram 1: Exploded 3D assembly + Top-down orthographic orientation & dimensions."""
    W, H = 1920, 1200
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)

    draw_header(
        draw,
        W,
        "SmartBin C1 100 mm  ·  13B / 14B / 15B 长直柄微动碰撞横杠",
        "前碰撞杠爆炸装配总图与装车方向辨认",
        "爆炸沿 Z/X 展开 · 复用原底板 4 孔",
    )

    # Panel cards
    p1_rect = (36, 126, 1208, 1136)
    p2_rect = (1232, 126, 1884, 1136)
    rounded_card(draw, p1_rect)
    rounded_card(draw, p2_rect)

    draw.text((62, 148), "一、全套零件爆炸装配关系（俯斜视 · 先看清每颗螺母藏在哪）", font=font(24, True), fill=INK)
    draw.text((62, 180), "注意：M2 螺母藏在 14B/15B 底面凹槽，锁到底板前必装；触发用普通 M3 螺母从顶槽放入", font=font(17), fill=MUTED)

    draw.text((1258, 148), "二、装好后顶视图（站在车头正面看）", font=font(24, True), fill=INK)
    draw.text((1258, 180), "正面看左=14B (Y=60)，右=15B (Y=161 舵机侧)", font=font(17), fill=MUTED)

    # --- Build Exploded 3D Scene ---
    exploded_offsets: dict[str, tuple[float, float, float]] = {}
    items_exp: list[tuple[cq.Shape, str, bool, float]] = []

    deck_crop = parts["Original_Deck_Front"].intersect(box(242, 280.1, 14, 207, -0.2, 5.2))
    items_exp.append((deck_crop, C_DECK, True, 0.90))

    for name, shp in parts.items():
        if name == "Original_Deck_Front":
            continue
        dx, dy, dz = 0.0, 0.0, 0.0
        if name.startswith("14B_") or name.startswith("15B_"):
            dz = 28.0
        elif name.startswith("M2_Switch_Nut"):
            dz = 11.0
        elif name.startswith("Switch_Body") or name.startswith("Long_Lever"):
            dz = 56.0
        elif name.startswith("M2_Switch_"):
            dz = 78.0
        elif name.startswith("M3_Deck_Locknut"):
            dz = -22.0
        elif name.startswith("M3_Deck_"):
            dz = 90.0
        elif name.startswith("13B_"):
            dz = 66.0
        elif name.startswith("M3_Link_Locknut"):
            dz = -22.0
        elif name.startswith("M3_Link_"):
            dz = 96.0
        elif name.startswith("M3_Trigger_Nut"):
            dz = 96.0
        elif name.startswith("M3_Trigger_"):
            dx, dz = 46.0, 66.0

        exploded_offsets[name] = (dx, dy, dz)
        c, ed, op = part_style(name)
        items_exp.append((shp.translate(cq.Vector(dx, dy, dz)), c, ed, op))

    # Render Panel 1 (3D exploded)
    img1_size = (1140, 888)
    img1, f1 = render_scene(
        items_exp,
        img1_size,
        focus=(282.0, 110.5, 42.0),
        direction=(0.76, -0.52, 0.72),
        view_up=(0.0, 0.0, 1.0),
        parallel_scale=92.0,
        bg_hex=PANEL_BG,
        edge_opacity=0.35,
    )
    o1 = (52, 212)
    canvas.paste(img1, o1)
    p1 = lambda xyz: (f1(xyz)[0] + o1[0], f1(xyz)[1] + o1[1])

    # Exploded vertical / horizontal dashed guide arrows
    # Deck M3 guide (14B front & rear, 15B front & rear)
    for y in (60.0, 161.0):
        for x in (257.0, 275.0):
            dashed_arrow(draw, p1((x, y, 100.0)), p1((x, y, 39.0)), C_M3, width=2, head=9)
            dashed_line(draw, p1((x, y, 0.0)), p1((x, y, -21.0)), C_NUT, width=2)

    # M2 switch guides (Left Y=59, 49.5; Right Y=162, 171.5)
    for y in (59.0, 49.5, 162.0, 171.5):
        dashed_arrow(draw, p1((263.0, y, 99.0)), p1((263.0, y, 79.0)), C_M2, width=2, head=8)
        dashed_arrow(draw, p1((263.0, y, 22.0)), p1((263.0, y, 36.0)), C_NUT, width=2, head=8)

    # Link M3x18 guides
    for y in (20.2, 200.8):
        for x in (288.0, 296.0):
            dashed_arrow(draw, p1((x, y, 114.0)), p1((x, y, 86.0)), C_M3, width=2, head=8)
            dashed_line(draw, p1((x, y, 32.0)), p1((x, y, -16.0)), C_NUT, width=2)

    # Trigger nut drop-in (from above into top slot of 13B)
    for y in (33.5, 187.5):
        dashed_arrow(draw, p1((278.6, y, 110.0)), p1((278.6, y, 92.5)), C_NUT, width=3, head=10)
        # Trigger socket screw horizontal insertion along -X through front tool bore
        dashed_arrow(draw, p1((321.0, y, 84.2)), p1((304.0, y, 84.2)), C_WARN, width=3, head=10)

    # Callouts on Panel 1 (placed cleanly around margins; zero leader crossing!)
    callout(draw, p1((257.0, 60.0, 102.0)), (62, 248), "4× M3×16 固定到底板", "后孔(257)先预穿，避焊脚挡扳手", C_M3, "l", badge_num="2", title_size=17, sub_size=13)
    callout(draw, p1((263.0, 49.5, 99.5)), (62, 330), "4× M2×14 固定微动", "孔距 9.5 mm，前后可微调", C_M2, "l", badge_num="1", title_size=17, sub_size=13)
    callout(draw, p1((265.0, 52.0, 74.0)), (62, 412), "长直柄微动 ×2", "焊脚朝车尾，长柄朝外侧", C_SWITCH, "l", title_size=17, sub_size=13)
    callout(draw, p1((263.0, 49.5, 20.5)), (62, 502), "4× M2 六角螺母（易漏!）", "先藏入座底凹槽，再锁底板", C_NUT, "l", badge_num="1", title_size=17, sub_size=13)
    callout(draw, p1((288.0, 20.2, 114.0)), (62, 610), "4× M3×18 锁横杠耳", "从上往下穿，悬空处锁母", C_M3, "l", badge_num="3", title_size=17, sub_size=13)
    callout(draw, p1((296.0, 20.2, 39.0)), (62, 720), "14B 弹性座 (Y=60 侧)", "正面看在左，并排双弹片", C_FLEX, "l", title_size=17, sub_size=13)
    callout(draw, p1((258.0, 30.0, 2.5)), (62, 855), "下平台车头前缘", "复用原 4 孔 (257/275, 60/161)", "#63798c", "l", title_size=17, sub_size=13)
    callout(draw, p1((257.0, 60.0, -21.0)), (62, 976), "底面平垫+防松螺母", "底板下4套(M3×16)+悬空4套(M3×18)", C_NUT, "l", title_size=17, sub_size=13)

    # Right column callouts inside Panel 1
    callout(draw, p1((278.6, 187.5, 115.0)), (1180, 248), "2× 普通 M3 螺母", "顶槽垂直投入（防松母塞不进）", C_NUT, "r", badge_num="4", title_size=17, sub_size=13)
    callout(draw, p1((308.0, 110.5, 90.0)), (1180, 344), "13B 长柄碰撞横杠", "宽 189 mm，前伸至 X=311.5", C_BAR, "r", title_size=17, sub_size=13)
    callout(draw, p1((326.0, 187.5, 84.2)), (1180, 444), "2× M3×10/12 内六角", "从正面 Φ6.28 水滴孔水平拧入", C_WARN, "r", badge_num="4", title_size=17, sub_size=13)
    callout(draw, p1((296.0, 162.0, 44.0)), (1180, 560), "15B 弹性座 (Y=161 侧)", "正面看在右（靠近舵机侧）", C_FLEX, "r", title_size=17, sub_size=13)
    callout(draw, p1((297.5, 161.0, 43.0)), (1180, 646), "固定硬挡块 ×2", "限位行程 2.4 mm，撞击由硬挡承力", C_FLEX, "r", title_size=17, sub_size=13)

    # Cart Front indicator inside Panel 1 bottom right
    f_arr0 = p1((280.0, 110.5, -20.0))
    f_arr1 = p1((322.0, 110.5, -20.0))
    draw.line((f_arr0, f_arr1), fill=C_BAR, width=5)
    arrow_head(draw, f_arr0, f_arr1, C_BAR, length=16, half_w=7)
    draw.text((f_arr1[0] + 16, f_arr1[1] - 4), "车头方向 (+X)", font=font(20, True), fill=C_BAR, anchor="lm")

    # Warning pill at bottom of Panel 1
    rounded_card(draw, (60, 1044, 1184, 1114), r=10, fill=C_WARN_BG, outline=C_WARN_EDGE, width=2)
    draw.text(
        (82, 1079),
        "防返工提醒：先放 4 颗 M2 螺母再锁底板！后孔 M3×16 建议在装微动前先预穿入孔，防止焊脚挡住垂直拧入。",
        font=font(18, True),
        fill=C_WARN,
        anchor="lm",
    )

    # --- Render Panel 2: Top-down Orthographic View (facing front bumper: +X down, +Y right) ---
    items_top: list[tuple[cq.Shape, str, bool, float]] = []
    deck_top = parts["Original_Deck_Front"].intersect(box(242, 280.1, 12, 209, -0.2, 5.1))
    items_top.append((deck_top, C_DECK, True, 0.96))
    for name, shp in parts.items():
        if name == "Original_Deck_Front":
            continue
        c, ed, op = part_style(name)
        items_top.append((shp, c, ed, op))

    img2_size = (612, 530)
    img2, f2 = render_scene(
        items_top,
        img2_size,
        focus=(279.0, 110.5, 13.0),
        direction=(0.0, 0.0, 1.0),
        view_up=(-1.0, 0.0, 0.0),
        parallel_scale=108.0,
        bg_hex=PANEL_BG,
        edge_opacity=0.38,
    )
    o2 = (1252, 212)
    canvas.paste(img2, o2)
    p2 = lambda xyz: (f2(xyz)[0] + o2[0], f2(xyz)[1] + o2[1])

    # Dimension lines on top view
    # 1. Total bumper width 189 mm along front edge
    yl, yr = p2((311.5, 16.0, 25.3)), p2((311.5, 205.0, 25.3))
    y_dim = yl[1] + 28
    draw.line(((yl[0], yl[1] + 4), (yl[0], y_dim + 7)), fill=C_BAR, width=1)
    draw.line(((yr[0], yr[1] + 4), (yr[0], y_dim + 7)), fill=C_BAR, width=1)
    double_arrow(draw, (yl[0], y_dim), (yr[0], y_dim), C_BAR, width=2, head=9)
    mid_x = (yl[0] + yr[0]) // 2
    draw.rounded_rectangle((mid_x - 64, y_dim - 14, mid_x + 64, y_dim + 14), radius=4, fill=PANEL_BG)
    draw.text((mid_x, y_dim), "总宽 189 mm", anchor="mm", font=font(17, True), fill=C_BAR)

    # 2. Deck mount Y spacing 101 mm (Y=60 to Y=161)
    dy0, dy1 = p2((257.0, 60.0, 12.25)), p2((257.0, 161.0, 12.25))
    y_d2 = dy0[1] - 58
    draw.line(((dy0[0], dy0[1] - 12), (dy0[0], y_d2 - 6)), fill=C_M3, width=1)
    draw.line(((dy1[0], dy1[1] - 12), (dy1[0], y_d2 - 6)), fill=C_M3, width=1)
    double_arrow(draw, (dy0[0], y_d2), (dy1[0], y_d2), C_M3, width=2, head=8)
    mx2 = (dy0[0] + dy1[0]) // 2
    draw.rounded_rectangle((mx2 - 80, y_d2 - 13, mx2 + 80, y_d2 + 13), radius=4, fill=PANEL_BG)
    draw.text((mx2, y_d2), "孔距 101 mm (Y=60/161)", anchor="mm", font=font(14, True), fill=C_M3)

    # 3. Left/Right mirror labels directly above flexure mounts
    draw.text((p2((244.0, 42.0, 15.0))[0], y_d2 - 36), "14B 侧（正面看在左）", anchor="mm", font=font(16, True), fill=C_FLEX)
    draw.text((p2((244.0, 179.0, 15.0))[0], y_d2 - 36), "15B 侧（右 · 舵机侧）", anchor="mm", font=font(16, True), fill=C_FLEX)

    # 4. Deck hole X spacing 18 mm (clean pill placed on open grey deck area!)
    hx0, hx1 = p2((257.0, 60.0, 12.25)), p2((275.0, 60.0, 12.25))
    hlabel_xy = (hx0[0] + 44, (hx0[1] + hx1[1]) // 2 + 12)
    draw.line((hx0, (hx0[0] + 32, hx0[1])), fill=C_M3, width=1)
    draw.line((hx1, (hx1[0] + 32, hx1[1])), fill=C_M3, width=1)
    draw.rounded_rectangle((hlabel_xy[0] - 4, hlabel_xy[1] - 20, hlabel_xy[0] + 92, hlabel_xy[1] + 20), radius=4, fill=PANEL_BG, outline=BORDER, width=1)
    draw_multiline_anchored(draw, (hlabel_xy[0], hlabel_xy[1]), "X=257/275\n(孔距 18)", font(12, True), C_M3, anchor_x="l", anchor_y="m", line_gap=2)

    # 5. Terminal direction & Lever direction labels
    draw.text(p2((251.5, 110.5, 22.0)), "↑ 车尾 (-X) · 焊脚朝后 ↑", anchor="mm", font=font(14, True), fill=MUTED)
    draw.text((mid_x, y_dim + 34), "↓ 车头 (+X) · 从正面插内六角扳手 ↓", anchor="mm", font=font(16, True), fill=C_BAR)

    # 6. Hard stop gap marker (zoom note)
    st_pt = p2((299.2, 62.5, 19.0))
    draw.ellipse((st_pt[0] - 11, st_pt[1] - 11, st_pt[0] + 11, st_pt[1] + 11), outline=C_WARN, width=2)
    draw.line((st_pt, (st_pt[0] + 62, st_pt[1] - 24)), fill=C_WARN, width=2)
    draw.rounded_rectangle((st_pt[0] + 62, st_pt[1] - 38, st_pt[0] + 226, st_pt[1] - 10), radius=4, fill=C_WARN_BG, outline=C_WARN_EDGE, width=1)
    draw.text((st_pt[0] + 144, st_pt[1] - 24), "硬挡净隙 2.4 mm", anchor="mm", font=font(14, True), fill=C_WARN)

    # 7. Link holes label on right side (clean white halo above screws!)
    lp = p2((292.0, 200.8, 19.5))
    draw.ellipse((lp[0] - 16, lp[1] - 10, lp[0] + 16, lp[1] + 10), outline=C_M3, width=2)
    lb_x, lb_y = lp[0] - 50, lp[1] - 28
    draw.rounded_rectangle((lb_x - 38, lb_y - 11, lb_x + 38, lb_y + 11), radius=4, fill=PANEL_BG, outline=BORDER, width=1)
    draw.text((lb_x, lb_y), "孔距 8 mm", anchor="mm", font=font(12, True), fill=C_M3)

    # Compact Hardware BOM card inside Panel 2 bottom (fixed vertical spacing!)
    bom_top = 758
    draw.line((1254, bom_top - 10, 1862, bom_top - 10), fill=C_LINE, width=2)
    draw.text((1258, bom_top + 2), "三、所需零件与紧固件核对（断电装配）", font=font(20, True), fill=INK)

    rows = [
        ("件号 / 规格", "数量", "安装位置 / 注意"),
        ("13B / 14B / 15B PETG", "各 1", "拆 brim 清净双弹片缝"),
        ("长直柄三脚微动开关", "2 只", "孔距 9.5 mm，万用表测脚"),
        ("M2×14 螺钉 + M2 螺母", "各 4", "螺母先放座底凹槽！"),
        ("M3×16 + 平垫 + 锁母", "各 4", "装底板 (叠厚 10.6 mm)"),
        ("M3×18 + 平垫 + 锁母", "各 4", "装横杠 (叠厚 12.8 mm)"),
        ("M3×10/12 内六角+普母", "各 2", "顶槽放普母，前孔调行程"),
    ]
    tx0, ty0 = 1256, bom_top + 38
    col_w = [235, 76, 295]
    rh = 36
    for r_i, row in enumerate(rows):
        y = ty0 + r_i * rh
        bg_c = "#e6eff5" if r_i == 0 else (PANEL_BG if r_i % 2 == 1 else "#f5f8fb")
        draw.rectangle((tx0, y, tx0 + sum(col_w), y + rh), fill=bg_c, outline=C_LINE, width=1)
        x = tx0
        for c_i, val in enumerate(row):
            fnt = font(14, True) if r_i == 0 or c_i == 0 else font(14, False)
            col = INK if r_i == 0 else (C_WARN if ("先放" in val or "普母" in val) else MUTED)
            al = "mm" if c_i == 1 else "lm"
            px = x + col_w[c_i] // 2 if c_i == 1 else x + 10
            draw.text((px, y + rh // 2), val, font=fnt, fill=col, anchor=al)
            x += col_w[c_i]

    # Small note under table for older version
    rounded_card(draw, (1256, 1068, 1862, 1114), r=8, fill=BADGE_BG, outline=BADGE_EDGE, width=1)
    draw.text(
        (1272, 1090),
        "如手头是旧版弹簧导杆 13/14/15，请改看手册前文旧版装配图。",
        font=font(15, True),
        fill=ACCENT,
        anchor="lm",
    )

    draw_footer(
        draw,
        W,
        H,
        "图源：C1_100_长柄微动横杠_装配.step（名义 CAD；微动厚度与动作行程以实物通断测量为准，非实物验收）。",
        "SmartBin C1 100 mm  ·  前碰撞杠图 1 / 2",
    )
    canvas.save(out_path, optimize=True)


def build_diagram_2_sections_wiring(parts: dict[str, cq.Shape], out_path: Path):
    """Diagram 2: True CAD cross-sections (fastener stacks & trigger/hard-stop) + 5-step sequence & J24 wiring."""
    W, H = 1920, 1260
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)

    draw_header(
        draw,
        W,
        "SmartBin C1 100 mm  ·  隐藏螺母剖视、2.4 mm 行程调节与 J24 串联接线",
        "前碰撞杠剖视紧固详图与分步接线图",
        "断电操作 · 5 步装好即测",
    )

    # 3 card layout: Top-Left (section A), Top-Right (section B), Bottom (5-step + wiring)
    c1 = (36, 126, 948, 720)
    c2 = (972, 126, 1884, 720)
    c3 = (36, 744, 1884, 1196)
    rounded_card(draw, c1)
    rounded_card(draw, c2)
    rounded_card(draw, c3)

    # ==================== Panel A: True X-Z section through 14B switch & deck screws ====================
    draw.text((62, 146), "一、开关底槽与底板螺钉侧剖（沿 Y=59..60 剖切看内部）", font=font(22, True), fill=INK)
    draw.text((62, 176), "看清：M2 螺母隐藏高度、后孔 M3×16 垂直拧入路径与焊脚净距", font=font(16), fill=MUTED)

    # Slice 14B, deck, and keep rear/front M3 and M2_1 intact for clarity (half-section Y >= 59.0)
    cut_box_a = box(246.0, 286.0, 59.0, 68.0, -5.0, 25.0)
    # Keep M2 screw/nut & M3 screws full, slice deck & flexure at Y=59.0 so pocket opens to camera!
    items_a: list[tuple[cq.Shape, str, bool, float]] = []
    deck_a = parts["Original_Deck_Front"].intersect(cut_box_a)
    flex_a = parts["14B_Left_PETG_Flexure"].intersect(cut_box_a)
    sw_a = parts["Switch_Body_Left"].intersect(box(246.0, 286.0, 59.0, 68.0, 14.0, 25.0))
    items_a.append((deck_a, C_DECK, True, 0.96))
    items_a.append((flex_a, C_FLEX, True, 0.96))
    items_a.append((sw_a, C_SWITCH, True, 0.92))
    # Full fasteners at Y=60 / Y=59 for unmistakable silhouette
    for nm in (
        "M3_Deck_Left_1",
        "M3_Deck_Left_2",
        "M3_Deck_Locknut_Left_1",
        "M3_Deck_Locknut_Left_2",
        "M2_Switch_Left_1",
        "M2_Switch_Nut_Left_1",
    ):
        c, ed, op = part_style(nm)
        items_a.append((parts[nm], c, ed, op))

    # Side orthographic projection looking from -Y toward +Y (so +X right, +Z up)
    sz_a = (868, 490)
    img_a, fa = render_scene(
        items_a,
        sz_a,
        focus=(269.0, 60.0, 9.8),
        direction=(0.0, -1.0, 0.0),
        view_up=(0.0, 0.0, 1.0),
        parallel_scale=17.5,
        bg_hex=PANEL_BG,
        edge_opacity=0.45,
    )
    oa = (58, 210)
    canvas.paste(img_a, oa)
    pa = lambda xyz: (fa(xyz)[0] + oa[0], fa(xyz)[1] + oa[1])

    # Highlight vertical screwdriver path warning at X=257
    w0 = pa((254.35, 60.0, 12.25))
    w1 = pa((259.65, 60.0, 23.0))
    dashed_line(draw, pa((257.0, 60.0, 12.3)), pa((257.0, 60.0, 24.5)), C_WARN, width=2, dash=5, gap=4)
    draw.rectangle((w0[0], w1[1], w1[0], w0[1]), outline=C_WARN, width=2)

    # Stack height bracket for M3x16 (10.6 mm) placed cleanly in WHITE space outside teal foot (X=284.5)
    s_top = pa((284.5, 60.0, 10.6))
    s_bot = pa((284.5, 60.0, 0.0))
    draw.line((pa((280.2, 60.0, 10.6)), (s_top[0] + 5, s_top[1])), fill=C_M3, width=1)
    draw.line((pa((280.2, 60.0, 0.0)), (s_bot[0] + 5, s_bot[1])), fill=C_M3, width=1)
    double_arrow(draw, s_top, s_bot, C_M3, width=2, head=8)
    draw.rounded_rectangle((s_top[0] + 8, (s_top[1] + s_bot[1]) // 2 - 22, s_top[0] + 124, (s_top[1] + s_bot[1]) // 2 + 22), radius=4, fill=PANEL_BG, outline=BORDER, width=1)
    draw_multiline_anchored(draw, (s_top[0] + 14, (s_top[1] + s_bot[1]) // 2), "叠厚 10.6 mm\n(座5.6+板5.0)", font(13, True), C_M3, anchor_x="l", anchor_y="m", line_gap=3)

    # M2 tip-to-deck clearance pill placed cleanly with leader line in high-contrast white pill
    mt = pa((264.6, 59.0, 7.35))
    md = pa((264.6, 59.0, 5.0))
    double_arrow(draw, mt, md, C_OK, width=2, head=6)
    pill_xy = (mt[0] + 44, (mt[1] + md[1]) // 2 + 2)
    draw.line(((mt[0] + 4, (mt[1] + md[1]) // 2 + 2), (pill_xy[0] - 2, pill_xy[1])), fill=PANEL_BG, width=4)
    draw.line(((mt[0] + 4, (mt[1] + md[1]) // 2 + 2), (pill_xy[0] - 2, pill_xy[1])), fill=C_OK, width=2)
    draw.rounded_rectangle((pill_xy[0] - 2, pill_xy[1] - 12, pill_xy[0] + 102, pill_xy[1] + 12), radius=4, fill=C_OK_BG, outline="#8cc9ad", width=1)
    draw.text((pill_xy[0] + 50, pill_xy[1]), "留隙 2.35 mm", font=font(13, True), fill=C_OK, anchor="mm")

    # Callouts on Panel A (left labels align='l', right labels align='r' — zero hooks or crossings!)
    callout(draw, pa((258.0, 60.0, 17.6)), (68, 256), "后孔上方擦到焊脚!", "垂直拧入会被挡，先预穿 M3×16", C_WARN, "l", title_size=15, sub_size=12)
    callout(draw, pa((263.0, 59.0, 22.0)), (830, 240), "M2×14 螺钉从上穿", "确认底端不顶底板 (Z>5)", C_M2, "r", title_size=15, sub_size=12)
    callout(draw, pa((263.0, 59.0, 10.0)), (885, 314), "M2 螺母藏底槽 (Z=9.2~10.8)", "锁底板前必须先放入！", C_NUT, "r", title_size=15, sub_size=12)
    callout(draw, pa((275.0, 60.0, 11.4)), (845, 396), "前孔 M3×16", "上方无遮挡", C_M3, "r", title_size=15, sub_size=12)
    callout(draw, pa((249.0, 60.0, 2.5)), (68, 520), "底板前段 (厚 5.0 mm)", "← 车尾 (-X) · 车头 (+X) →", "#61788a", "l", title_size=14, sub_size=12)
    callout(draw, pa((257.0, 60.0, -1.8)), (68, 622), "底板底面：平垫+M3锁母", "两孔距 18 mm (X=257/275)", C_NUT, "l", title_size=15, sub_size=12)

    # Tiny note for switch orientation
    draw.text((880, 676), "剖面：Y = 59.0 mm（15B 镜像对称）", anchor="rm", font=font(14), fill=MUTED)

    # ==================== Panel B: True X-Z section through Y=33.5 trigger slot & hard stop ====================
    draw.text((998, 146), "二、触发调节螺钉与 2.4 mm 硬挡剖视（沿 Y=33.5 剖切）", font=font(22, True), fill=INK)
    draw.text((998, 176), "看清：顶槽放普通 M3 螺母、前孔插内六角扳手、按到底硬挡承力", font=font(16), fill=MUTED)

    # Slice 13B at Y=33.5 (keep Y >= 33.5 so the trigger arm bore and nut pocket are cut open!)
    # Also include 14B's hard stop (at Y=59.8..65.7, projected transparently behind) as reference!
    items_b: list[tuple[cq.Shape, str, bool, float]] = []
    bar_cut = parts["13B_Front_Bumper_LongLever"].intersect(box(274.0, 314.0, 33.5, 42.0, 10.0, 26.5))
    lever_cut = parts["Long_Lever_Left"].intersect(box(268.0, 280.0, 33.5, 42.0, 14.0, 22.0))
    # Show 14B fixed hard stop block outline translated visually or projected at same X=293..298 (true X!)
    stop_ref = parts["14B_Left_PETG_Flexure"].intersect(box(292.0, 298.5, 59.8, 65.7, 10.6, 19.2))
    items_b.append((bar_cut, C_BAR, True, 0.96))
    items_b.append((lever_cut, C_LEVER, True, 0.98))
    items_b.append((stop_ref, C_FLEX, True, 0.50))  # semi-transparent ref block showing true X=298 stop plane
    for nm in ("M3_Trigger_Left", "M3_Trigger_Nut_Left"):
        c, ed, op = part_style(nm)
        items_b.append((parts[nm], c, ed, op))

    sz_b = (868, 490)
    img_b, fb = render_scene(
        items_b,
        sz_b,
        focus=(293.0, 35.0, 17.5),
        direction=(0.0, -1.0, 0.0),
        view_up=(0.0, 0.0, 1.0),
        parallel_scale=14.6,
        bg_hex=PANEL_BG,
        edge_opacity=0.45,
    )
    ob = (994, 210)
    canvas.paste(img_b, ob)
    pb = lambda xyz: (fb(xyz)[0] + ob[0], fb(xyz)[1] + ob[1])

    # Highlight 2.4 mm hard stop gap (X=298.0 to X=300.4) cleanly inside Panel B!
    g0 = pb((298.0, 33.5, 11.4))
    g1 = pb((300.4, 33.5, 11.4))
    gy = g0[1] + 24
    draw.line(((g0[0], g0[1]), (g0[0], gy + 8)), fill=C_WARN, width=2)
    draw.line(((g1[0], g1[1]), (g1[0], gy + 8)), fill=C_WARN, width=2)
    double_arrow(draw, (g0[0], gy), (g1[0], gy), C_WARN, width=3, head=8)
    draw.rounded_rectangle(((g0[0] + g1[0]) // 2 - 102, gy + 12, (g0[0] + g1[0]) // 2 + 102, gy + 42), radius=6, fill=C_WARN_BG, outline=C_WARN_EDGE, width=1)
    draw.text(((g0[0] + g1[0]) // 2, gy + 27), "名义硬挡行程 2.4 mm", anchor="mm", font=font(14, True), fill=C_WARN)

    # Allen wrench entry arrow along -X inside bore
    aw0 = pb((319.0, 33.5, 18.2))
    aw1 = pb((287.2, 33.5, 18.2))
    dashed_arrow(draw, aw0, aw1, C_WARN, width=3, dash=8, gap=5, head=11)

    # Rest gap 0.4 mm between lever tip and screw tip
    lg0 = pb((274.85, 33.5, 18.2))
    lg1 = pb((275.25, 33.5, 18.2))
    draw.ellipse((lg0[0] - 9, lg0[1] - 9, lg1[0] + 9, lg1[1] + 9), outline=C_OK, width=2)

    # Callouts on Panel B
    callout(draw, pb((278.6, 33.5, 21.0)), (1000, 246), "顶槽投普通 M3 螺母", "槽宽 3.0 mm（防松母太厚塞不进！）", C_NUT, "l", title_size=15, sub_size=12)
    callout(draw, pb((274.85, 33.5, 18.2)), (1000, 336), "长直柄末端", "松手微隙 ~0.4 mm\nCOM–NC 闭合", C_LEVER, "l", title_size=15, sub_size=12)
    callout(draw, pb((285.5, 33.5, 19.8)), (1000, 526), "M3×10/12 内六角", "距前缘 25 mm，用长臂扳手", C_M3, "l", title_size=15, sub_size=12)
    callout(draw, pb((311.5, 33.5, 18.2)), (1860, 256), "Φ6.28 水滴形工具孔", "从车头正前方伸入扳手调节", C_WARN, "r", title_size=15, sub_size=12)
    callout(draw, pb((296.0, 62.5, 14.8)), (1860, 526), "固定硬挡参考面 (X=298)", "半透明绿块示意后侧硬挡位置", C_FLEX, "r", title_size=15, sub_size=12)

    # Mini Inset box on Panel B bottom-left: M3x18 mobile link stack summary
    rounded_card(draw, (1000, 608, 1425, 696), r=8, fill="#f3f7fa", outline=BORDER, width=1)
    draw.text((1016, 628), "附：活动端 4×M3×18 叠厚 (悬空锁母)", font=font(15, True), fill=INK, anchor="lm")
    draw.text((1016, 654), "13B 连接耳 6.4 + 凸台 0.8 + 活动垫 5.6 = 12.8 mm", font=font(14), fill=MUTED, anchor="lm")
    draw.text((1016, 678), "平垫+防松螺母在底板前悬空处，孔距 8 mm (X=288/296)", font=font(13), fill=C_M3, anchor="lm")

    draw.text((1858, 676), "剖面：Y = 33.5 mm（按到底由硬挡承力）", anchor="rm", font=font(14), fill=MUTED)

    # ==================== Panel C: 5-step sequence & Electrical J24 Wiring ====================
    draw.text((62, 766), "三、五步实装顺序（全程断电操作）", font=font(22, True), fill=INK)
    draw.text((996, 766), "四、双微动 COM–NC 串联接 C1 100 mm 主板 J24 示意图", font=font(22, True), fill=INK)
    draw.line((960, 766, 960, 1172), fill=C_LINE, width=2)

    # Left half: 5 compact horizontal step cards (2-line descriptions — zero overflow!)
    steps = [
        ("1", C_M2, "先装微动（勿先锁底板！）", "先往 14B/15B 底面凹槽放 4×M2 螺母，预穿后孔 2×M3×16，\n再平放微动（焊脚朝车尾）用 4×M2×14 拧紧，螺钉端不顶底板。"),
        ("2", C_M3, "锁紧左右弹性座到下平台", "拆净 brim 与弹片缝毛刺。14B (Y=60) 与 15B (Y=161) 对准原 4 孔\n(257/275)，4×M3×16 从上向下穿，底面加平垫与防松螺母。"),
        ("3", C_BAR, "装 13B 横杠到弹片活动端", "将 13B 连接耳压在 14B/15B 外侧活动凸台上，4×M3×18 从上穿下，\n悬空底面加平垫与锁母。轮流轻按左/中/右确认顺畅无卡滞回弹。"),
        ("4", C_NUT, "顶槽放普母 + 调 2.4 mm 触发", "顶槽各投 1 颗普通 M3 螺母，从正面 Φ6.28 孔拧入 M3×10/12 内六角。\n调至松手常闭、轻推先响、压至 2.4 mm 硬挡承力且长柄留有余量。"),
        ("5", C_OK, "断电测通断 → 上电测 PB12", "拔下 J24，先用通断档测线束端（左/中/右按下均断开、松手恢复）。\n插回 J24 并架空驱动轮，确认 RAW PB12 松手=0、按下左/中/右=1。"),
    ]
    sy = 806
    for num, col, stitle, sdesc in steps:
        rounded_card(draw, (60, sy, 932, sy + 72), r=9, fill="#f8fbfd", outline=BORDER, width=1)
        draw.ellipse((74, sy + 18, 110, sy + 54), fill=col)
        draw.text((92, sy + 36), num, anchor="mm", font=font(20, True), fill="white")
        draw.text((126, sy + 18), stitle, font=font(16, True), fill=INK, anchor="lm")
        draw_multiline_anchored(draw, (126, sy + 32), sdesc, font(13), MUTED, anchor_x="l", anchor_y="t", line_gap=3)
        sy += 78

    # Right half: Clean Vector Wiring Diagram (J24 <-> 14B switch <-> 15B switch)
    # J24 Header block
    jx0, jy0, jx1, jy1 = 1002, 846, 1166, 980
    rounded_card(draw, (jx0, jy0, jx1, jy1), r=10, fill="#edf3f8", outline="#8ba5ba", width=2)
    draw.text(((jx0 + jx1) // 2, jy0 + 22), "C1 100 mm 主板", anchor="mm", font=font(16, True), fill=INK)
    draw.text(((jx0 + jx1) // 2, jy0 + 44), "J24 (2P 排针)", anchor="mm", font=font(15, True), fill=ACCENT)
    # Pin 1 square pad (PB12)
    p1_xy = (1142, 916)
    draw.rectangle((p1_xy[0] - 9, p1_xy[1] - 9, p1_xy[0] + 9, p1_xy[1] + 9), fill=C_RED, outline=INK, width=2)
    draw.text((1124, 916), "1: PB12", anchor="rm", font=font(16, True), fill=C_RED)
    # Pin 2 round pad (GND)
    p2_xy = (1142, 954)
    draw.ellipse((p2_xy[0] - 9, p2_xy[1] - 9, p2_xy[0] + 9, p2_xy[1] + 9), fill=C_BLUE, outline=INK, width=2)
    draw.text((1124, 954), "2: GND", anchor="rm", font=font(16, True), fill=C_BLUE)

    # Left Microswitch (14B) box — labels sit cleanly ABOVE terminal dots so wires never cross text!
    def draw_switch_box(x0, y0, title, sub):
        x1, y1 = x0 + 216, y0 + 162
        rounded_card(draw, (x0, y0, x1, y1), r=10, fill="#eef3f7", outline=C_SWITCH, width=2)
        draw.rounded_rectangle((x0 + 14, y0 + 12, x1 - 14, y0 + 68), radius=6, fill=C_SWITCH)
        draw.text(((x0 + x1) // 2, y0 + 28), title, anchor="mm", font=font(15, True), fill="white")
        draw.text(((x0 + x1) // 2, y0 + 50), sub, anchor="mm", font=font(13), fill="#cbd9e4")
        # Clean NC contact bar
        com_x, no_x, nc_x = x0 + 44, x0 + 108, x0 + 172
        draw.line(((com_x, y0 + 88), (nc_x, y0 + 88)), fill=C_OK, width=3)
        draw.rounded_rectangle(((com_x + nc_x) // 2 - 58, y0 + 77, (com_x + nc_x) // 2 + 58, y0 + 99), radius=4, fill=C_OK_BG, outline="#8cc9ad", width=1)
        draw.text(((com_x + nc_x) // 2, y0 + 88), "常态闭合 (NC)", anchor="mm", font=font(12, True), fill=C_OK)
        pins = [("COM", com_x, C_RED), ("NO\n(空)", no_x, "#94a3b0"), ("NC", nc_x, C_GREEN)]
        for pname, px, pcol in pins:
            draw_multiline_anchored(draw, (px, y0 + 122), pname, font(13, True), pcol if not pname.startswith("NO") else MUTED, anchor_x="m", anchor_y="m", line_gap=1)
            if not pname.startswith("NO"):
                draw.line(((px, y0 + 99), (px, y0 + 108)), fill=pcol, width=3)
            draw.line(((px, y0 + 138 if pname.startswith("NO") else y0 + 134), (px, y0 + 155)), fill=pcol, width=3)
            draw.ellipse((px - 7, y0 + 148, px + 7, y0 + 162), fill=pcol, outline=INK, width=1)
        return (com_x, y0 + 162), (nc_x, y0 + 162)

    l_com, l_nc = draw_switch_box(1268, 822, "左微动 (14B)", "Y=60 侧 · 正面左")
    r_com, r_nc = draw_switch_box(1590, 822, "右微动 (15B)", "Y=161 侧 · 正面右")

    # Series wiring paths (clean orthogonal Manhattan routing, zero crossing!)
    # 1. J24.1 (PB12) -> Left COM (coral/red)
    w_pb12 = [(p1_xy[0] + 9, p1_xy[1]), (1222, p1_xy[1]), (1222, 1006), (l_com[0], 1006), (l_com[0], l_com[1])]
    draw.line(w_pb12, fill=C_RED, width=4, joint="curve")
    # 2. Left NC -> Right COM (green/teal)
    w_mid = [(l_nc[0], l_nc[1]), (l_nc[0], 1006), (r_com[0], 1006), (r_com[0], r_com[1])]
    draw.line(w_mid, fill=C_GREEN, width=4, joint="curve")
    draw.rounded_rectangle(((l_nc[0] + r_com[0]) // 2 - 44, 994, (l_nc[0] + r_com[0]) // 2 + 44, 1018), radius=4, fill=PANEL_BG, outline=C_GREEN, width=1)
    draw.text(((l_nc[0] + r_com[0]) // 2, 1006), "串联线", anchor="mm", font=font(13, True), fill=C_GREEN)
    # 3. Right NC -> J24.2 (GND) (blue, routed cleanly underneath!)
    w_gnd = [(r_nc[0], r_nc[1]), (r_nc[0], 1044), (1192, 1044), (1192, p2_xy[1]), (p2_xy[0] + 9, p2_xy[1])]
    draw.line(w_gnd, fill=C_BLUE, width=4, joint="curve")

    # Truth table & safety note below schematic
    rounded_card(draw, (1000, 1068, 1852, 1132), r=8, fill=C_OK_BG, outline="#9fd1b8", width=2)
    draw.text((1020, 1087), "松手（未碰撞）：两开关 COM–NC 导通  →  PB12 被拉低 = 0  (正常通行)", font=font(15, True), fill=C_OK, anchor="lm")
    draw.text((1020, 1113), "按下左 / 中 / 右：任一开关 COM–NC 断开  →  PB12 读高 = 1  (触发碰撞保护)", font=font(15, True), fill=C_WARN, anchor="lm")

    draw.text(
        (1002, 1158),
        "提示：脚位以万用表通断档实测为准，勿盲信外壳顺序！旧版 A1 实物板对应接口为 J26（请核对 PCB 丝印）。",
        font=font(14, True),
        fill=MUTED,
        anchor="lm",
    )

    draw_footer(
        draw,
        W,
        H,
        "注：本图为名义 CAD 剖视与原理接线核验，尚未替代实物公差试装、触点低电平通断测试及整车撞击停机验收。",
        "SmartBin C1 100 mm  ·  前碰撞杠图 2 / 2",
    )
    canvas.save(out_path, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", type=Path, default=DEFAULT_STEP)
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()

    args.outdir.mkdir(parents=True, exist_ok=True)
    parts = load_parts(args.step)

    out1 = args.outdir / "C1_100_长柄微动横杠_爆炸装配总图.png"
    out2 = args.outdir / "C1_100_长柄微动横杠_剖视紧固与接线图.png"
    build_diagram_1_exploded(parts, out1)
    build_diagram_2_sections_wiring(parts, out2)

    meta = {}
    for p in (out1, out2):
        meta[p.name] = {
            "bytes": p.stat().st_size,
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        }
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
