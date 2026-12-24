"""Render publication-grade 3D installation diagrams for SmartBin C1 100 mm Monolithic Upper Body."""
from __future__ import annotations

from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import vtk
from vtk.util.numpy_support import vtk_to_numpy

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "源设计"
OUT = ROOT / "安装图"
OUT.mkdir(parents=True, exist_ok=True)

BG = "#f5f8fa"
PANEL_BG = "#ffffff"
BORDER = "#d3dfe7"
INK = "#172d40"
MUTED = "#4e6576"
ACCENT = "#1d6b87"
FONT_PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"

COLORS = {
    "U01": "#6f93ad",  # Monolithic body
    "U02": "#2f628a",  # Front Control Cover (removable lid of console)
    "U03": "#d99330",  # OLED clip
    "U04": "#297d7a",  # Encoder shroud
    "U05": "#c96747",  # MODE/BACK cradles
    "U06": "#7d5da3",  # RC522 clamp bars
    "U07": "#d99330",  # Approach IR clamp
    "U08": "#e0a53a",  # LED cap
    "U09": "#b85463",  # Lid switch bracket
    "U10": "#d99330",  # HC-SR04 clamps
    "U11": "#2a8784",  # F3 back caps
    "U12": "#4f8a5b",  # DHT11 vent cover
    "U13": "#5e6fa8",  # Light sensor frame
    "U14": "#e0a53a",  # KCD1 insert plate
    "C1_Lower": "#b5c2cc",
    "C1_Long": "#a8525d",
    "L0": "#dfa84d",
    "H0": "#556b7d",
    "Hinge": "#556b7d",
}


def rgb(hex_str: str) -> tuple[float, float, float]:
    return tuple(int(hex_str[i : i + 2], 16) / 255.0 for i in (1, 3, 5))


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size)


def color_for(name: str) -> str:
    for prefix in ("U01", "U02", "U03", "U04", "U05", "U06", "U07", "U08", "U09",
                   "U10", "U11", "U12", "U13", "U14",
                   "C1_Long", "C1_Lower", "L0", "H0", "Hinge"):
        if name.startswith(prefix):
            return COLORS[prefix]
    return "#7b8f9e"


def to_poly(shape: cq.Shape, lin: float = 0.16, ang: float = 0.22) -> vtk.vtkPolyData:
    verts, tris = shape.tessellate(lin, ang)
    pts = vtk.vtkPoints()
    for p in verts:
        pts.InsertNextPoint(p.x, p.y, p.z)
    cells = vtk.vtkCellArray()
    for t in tris:
        cells.InsertNextCell(3)
        for idx in t:
            cells.InsertCellPoint(idx)
    poly = vtk.vtkPolyData()
    poly.SetPoints(pts)
    poly.SetPolys(cells)
    clean = vtk.vtkCleanPolyData()
    clean.SetInputData(poly)
    norms = vtk.vtkPolyDataNormals()
    norms.SetInputConnection(clean.GetOutputPort())
    norms.SetFeatureAngle(42)
    norms.SplittingOn()
    norms.ConsistencyOn()
    norms.AutoOrientNormalsOn()
    norms.Update()
    return norms.GetOutput()


def load_assembly_shapes(step_path: Path) -> dict[str, cq.Shape]:
    asm = cq.Assembly.importStep(str(step_path))
    return {name: node.obj.moved(node.loc) for name, node in asm.objects.items() if node.obj is not None}


def render_scene(
    items: list[tuple[str, vtk.vtkPolyData, tuple[float, float, float] | None, float]],
    size: tuple[int, int],
    focus: tuple[float, float, float],
    direction: tuple[float, float, float],
    scale: float,
    anchors_3d: dict[str, tuple[float, float, float]],
    view_up: tuple[float, float, float] = (0, 0, 1),
    bg_hex: str = PANEL_BG,
) -> tuple[Image.Image, dict[str, tuple[float, float]]]:
    ren = vtk.vtkRenderer()
    ren.SetBackground(*rgb(bg_hex))
    ren.SetAutomaticLightCreation(False)
    win = vtk.vtkRenderWindow()
    win.SetSize(*size)
    win.SetMultiSamples(8)
    win.OffScreenRenderingOn()
    win.AddRenderer(ren)

    for name, poly, offset, opacity in items:
        if offset is not None and any(abs(v) > 1e-6 for v in offset):
            tf = vtk.vtkTransform()
            tf.Translate(*offset)
            f = vtk.vtkTransformPolyDataFilter()
            f.SetInputData(poly)
            f.SetTransform(tf)
            f.Update()
            poly_use = f.GetOutput()
        else:
            poly_use = poly

        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputData(poly_use)
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        prop = actor.GetProperty()
        prop.SetColor(*rgb(color_for(name)))
        prop.SetInterpolationToPhong()
        prop.SetAmbient(0.30)
        prop.SetDiffuse(0.76)
        prop.SetSpecular(0.10)
        prop.SetSpecularPower(28)
        prop.SetOpacity(opacity)
        ren.AddActor(actor)

        edges = vtk.vtkFeatureEdges()
        edges.SetInputData(poly_use)
        edges.BoundaryEdgesOff()
        edges.FeatureEdgesOn()
        edges.ManifoldEdgesOff()
        edges.NonManifoldEdgesOff()
        edges.SetFeatureAngle(48 if name.startswith("U01") else 42)
        edges.ColoringOff()
        em = vtk.vtkPolyDataMapper()
        em.SetInputConnection(edges.GetOutputPort())
        ea = vtk.vtkActor()
        ea.SetMapper(em)
        ea.GetProperty().SetColor(*rgb("#243b4a"))
        ea.GetProperty().SetOpacity(0.35 * opacity)
        ea.GetProperty().SetLineWidth(1.0)
        ren.AddActor(ea)

    cam = ren.GetActiveCamera()
    cam.ParallelProjectionOn()
    fpt = np.array(focus, float)
    dvec = np.array(direction, float)
    dvec = dvec / np.linalg.norm(dvec)
    cam.SetFocalPoint(*fpt)
    cam.SetPosition(*(fpt + dvec * 680.0))
    cam.SetViewUp(*view_up)
    cam.SetParallelScale(scale)
    ren.ResetCameraClippingRange()

    for ldir, energy in (([0.55, -0.70, 0.95], 0.85), ([-0.75, 0.45, 0.65], 0.42), ([0.25, 0.85, -0.45], 0.22)):
        light = vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetPositional(False)
        light.SetPosition(*(fpt + np.array(ldir) * 600.0))
        light.SetFocalPoint(*fpt)
        light.SetIntensity(energy)
        ren.AddLight(light)

    win.Render()
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(win)
    w2i.SetInputBufferTypeToRGB()
    w2i.ReadFrontBufferOff()
    w2i.Update()
    vimg = w2i.GetOutput()
    w, h, _ = vimg.GetDimensions()
    arr = vtk_to_numpy(vimg.GetPointData().GetScalars()).reshape(h, w, 3)[::-1].copy()

    projected: dict[str, tuple[float, float]] = {}
    coord = vtk.vtkCoordinate()
    coord.SetCoordinateSystemToWorld()
    for key, pt3 in anchors_3d.items():
        coord.SetValue(*pt3)
        px, py = coord.GetComputedDoubleDisplayValue(ren)
        projected[key] = (float(px), float(h - py))

    return Image.fromarray(arr), projected


def draw_header(draw: ImageDraw.ImageDraw, W: int, subtitle: str, title: str, badge: str) -> None:
    draw.text((48, 26), subtitle, fill=MUTED, font=font(20))
    draw.text((48, 54), title, fill=INK, font=font(36))
    bf = font(19)
    bw = draw.textlength(badge, font=bf) + 28
    bx0 = W - 48 - bw
    draw.rounded_rectangle([bx0, 48, W - 48, 86], radius=10, fill="#e4eff5", outline="#bdd2df", width=2)
    draw.text((bx0 + 14, 56), badge, fill=ACCENT, font=bf)
    draw.line([(48, 108), (W - 48, 108)], fill=BORDER, width=2)


def draw_card(draw: ImageDraw.ImageDraw, box_xy: tuple[int, int, int, int], heading: str, sub: str) -> None:
    x0, y0, x1, y1 = box_xy
    draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=PANEL_BG, outline=BORDER, width=2)
    draw.text((x0 + 22, y0 + 16), heading, fill=INK, font=font(24))
    draw.text((x0 + 22, y0 + 48), sub, fill=MUTED, font=font(16))


def draw_callout(
    draw: ImageDraw.ImageDraw,
    anchor: tuple[float, float],
    label_xy: tuple[float, float],
    title: str,
    sub: str = "",
    color: str = "#1d6b87",
    align: str = "left",
    elbow_x: float | None = None,
) -> None:
    ax, ay = anchor
    lx, ly = label_xy
    tf = font(17)
    sf = font(13)
    tw = draw.textlength(title, font=tf)
    sw = draw.textlength(sub, font=sf) if sub else 0
    pad_w = max(tw, sw)

    if align == "left":
        edge_x = lx + pad_w + 10
        ex = elbow_x if elbow_x is not None else edge_x + 16
        tx, sx = lx, lx
        bx0, bx1 = lx - 4, lx + pad_w + 6
    else:
        edge_x = lx - pad_w - 10
        ex = elbow_x if elbow_x is not None else edge_x - 16
        tx, sx = lx - tw, lx - sw
        bx0, bx1 = lx - pad_w - 6, lx + 4

    pts = [(ax, ay), (ex, ly + 11), (edge_x, ly + 11)]
    draw.line(pts, fill="#ffffff", width=6)
    draw.line(pts, fill=color, width=2)
    draw.ellipse([ax - 6, ay - 6, ax + 6, ay + 6], fill="#ffffff", outline=color, width=3)

    by0 = ly - 3
    by1 = ly + (40 if sub else 22)
    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=4, fill="#ffffff")
    draw.text((tx, ly), title, fill=INK, font=tf)
    if sub:
        draw.text((sx, ly + 22), sub, fill=MUTED, font=sf)


def draw_footer(draw: ImageDraw.ImageDraw, W: int, H: int, left_text: str, right_text: str) -> None:
    draw.line([(48, H - 62), (W - 48, H - 62)], fill=BORDER, width=2)
    draw.text((48, H - 46), left_text, fill=MUTED, font=font(16))
    rw = draw.textlength(right_text, font=font(16))
    draw.text((W - 48 - rw, H - 46), right_text, fill=MUTED, font=font(16))


def main():
    print("Loading final monolithic STEP assemblies...", flush=True)
    upper_shapes = load_assembly_shapes(SRC / "C1_100_上平台与桶壁一体_装配.step")
    full_shapes = load_assembly_shapes(SRC / "C1_100_整机配合参考.step")

    upper_poly = {k: to_poly(v) for k, v in upper_shapes.items()}
    full_poly = {k: to_poly(v, lin=0.22, ang=0.26) for k, v in full_shapes.items()}

    W, H = 1880, 1200
    c1_l = (48, 126, 926, 1118)
    c1_r = (954, 126, 1832, 1118)
    sc = (840, 880)
    ox_l, oy_l = c1_l[0] + 18, c1_l[1] + 86
    ox_r, oy_r = c1_r[0] + 18, c1_r[1] + 86

    # =========================================================================
    # DIAGRAM 1: Overall Assembly (Front-Left Upper + Rear-Right Full Chassis)
    # =========================================================================
    print("Rendering Diagram 1...", flush=True)
    img1 = Image.new("RGB", (W, H), BG)
    d1 = ImageDraw.Draw(img1)
    draw_header(
        d1, W,
        "SmartBin C1 100 mm · 全一体上平台桶壁主壳体（拓竹 P2S · PLA / R3D PETG 双版 · 树形支撑）",
        "全一体主壳体总装及整机配合总图",
        "主体 253.5×197×193.5 mm · 仅2盘打印",
    )
    draw_card(d1, c1_l, "一、全一体主壳体前左视角：静止座全融合 + 盖/夹具独立", "U01 融合上平台/桶壁/操作台壳/超声横梁/舵机座/KCD1盒/侧壁底托；U02~U14 保留独立快拆")
    draw_card(d1, c1_r, "二、与 C1 100 mm 下平台及运动件整机配合", "一体 SG90 舵机支架直连后右桶角，复核 13B 碰撞横杠与桶盖/合页 0°～70° 零干涉")

    a1_l = {
        "f3": (150, 9, 148), "dht": (90, 3, 95), "light": (148, 11, 95),
        "kcd": (129, 10, 39), "pil": (10, 10, 5),
        "lidsw": (219, 140, 172), "ir": (235, 95, 154), "led": (219, 48, 172),
        "estop": (230, 52, 122), "enc": (264, 84, 93), "panel": (251, 134, 54),
    }
    im_l, p1_l = render_scene(
        [(k, v, None, 1.0) for k, v in upper_poly.items()],
        sc, focus=(130, 96, 94), direction=(0.76, -0.82, 0.56), scale=224.0, anchors_3d=a1_l,
    )
    img1.paste(im_l, (ox_l, oy_l))
    pt1_l = lambda k: (ox_l + p1_l[k][0], oy_l + p1_l[k][1])

    for key, lxy, t, s, col, al in [
        ("f3",    (c1_l[0] + 18, 220), "U01一体F3光座 / U11后盖", "左右同轴一体成型，缩进7mm", "#2a8784", "left"),
        ("dht",   (c1_l[0] + 18, 345), "U12 DHT11独立通风罩", "密封M3座后装，底端开放出线", "#4f8a5b", "left"),
        ("light", (c1_l[0] + 18, 470), "U01一体光敏座 / U13压框", "45°自支撑底托+2×M3限程压框", "#5e6fa8", "left"),
        ("kcd",   (c1_l[0] + 18, 825), "U01一体KCD1盒 / U14插片", "熔入左裙边零支撑，2mm片可换", "#b36b28", "left"),
        ("pil",   (c1_l[0] + 18, 955), "上平台4×尼龙柱孔", "沿用(10,10)/(230,180)等原位", "#4c6475", "left"),
        ("lidsw", (c1_l[2] - 18, 220), "U09 闭盖微动可调座", "±3.5mm竖槽对齐L04/L05触片", "#b85463", "right"),
        ("ir",    (c1_l[2] - 18, 325), "U01一体红外台 / U07压桥", "双立肋直落顶板，开放走线槽", "#2f8c6c", "right"),
        ("led",   (c1_l[2] - 18, 430), "U08 白色5mm LED压盖", "壁内一体阶梯孔，向下出线", "#c48422", "right"),
        ("estop", (c1_l[2] - 18, 560), "U01一体急停顶台", "4.5mm厚顶板，后退横杠39.4mm", "#3b7096", "right"),
        ("enc",   (c1_l[2] - 18, 855), "U04 编码器排针护罩", "突出16mm，缩在横杠后21.6mm", "#297d7a", "right"),
        ("panel", (c1_l[2] - 18, 965), "U02 独立前拆操作台前盖", "4mm围边+沉头4×M3×12正面拆", "#2f628a", "right"),
    ]:
        draw_callout(d1, pt1_l(key), lxy, t, s, col, al)

    a1_r = {
        "lid": (150, 110, 250), "console": (271, 130, 140), "bumper": (306, 115, 16),
        "hinge": (67, 140, 250), "sg90": (56, 206, 175), "f3r": (170, 195, 215),
        "u01": (160, 200, 68), "lower": (140, 195, 5),
    }
    im_r, p1_r = render_scene(
        [(k, v, None, 1.0) for k, v in full_poly.items()],
        sc, focus=(148, 118, 122), direction=(0.68, 0.85, 0.50), scale=252.0, anchors_3d=a1_r,
    )
    img1.paste(im_r, (ox_r, oy_r))
    pt1_r = lambda k: (ox_r + p1_r[k][0], oy_r + p1_r[k][1])

    for key, lxy, t, s, col, al in [
        ("lid",     (c1_r[0] + 18, 220), "L01 轻量桶盖与L03臂", "0°～70°扫掠零干涉", "#c48422", "left"),
        ("console", (c1_r[0] + 18, 355), "U01一体操作台+U02前盖", "距13B压底前缘余量≥21.6mm", "#2f628a", "left"),
        ("bumper",  (c1_r[0] + 18, 960), "13B 长柄微动碰撞横杠", "静止X=311.5 / 压底X=309.1", "#a8525d", "left"),
        ("hinge",   (c1_r[2] - 18, 220), "H01–H04 全打印合页", "后壁平齐X=50，原4×M2.5孔", "#556b7d", "right"),
        ("sg90",    (c1_r[2] - 18, 355), "U01一体集成SG90舵机座", "墙角连续剪力筋加强，免底脚螺钉", "#1d6b87", "right"),
        ("f3r",     (c1_r[2] - 18, 495), "U01一体右F3光座 / U11盖", "与左光座一体打印天然同轴", "#2a8784", "right"),
        ("u01",     (c1_r[2] - 18, 665), "U01 上平台(世界Z=65)", "距C1主板拔插净空余量11mm", "#637f94", "right"),
        ("lower",   (c1_r[2] - 18, 960), "C1 100mm下平台与驱动", "四根60mm尼龙柱连接上下层", "#6f818f", "right"),
    ]:
        draw_callout(d1, pt1_r(key), lxy, t, s, col, al)

    draw_footer(
        d1, W, H,
        "注：颜色区分全一体主体 U01 与独立盖/夹具 U02–U14；本图由最终 STEP 渲染，已通过名义 CAD 干涉、内壁密封与 0°～70° 扫掠核验，待实打验收。",
        "SmartBin C1 100 mm · 图1 / 3",
    )
    img1.save(OUT / "C1_100_上平台桶壁一体_总装与接口图.png")

    # =========================================================================
    # DIAGRAM 2: Integral Front Console + Removable Cover U02 & Clamps Exploded
    # =========================================================================
    print("Rendering Diagram 2...", flush=True)
    img2 = Image.new("RGB", (W, H), BG)
    d2 = ImageDraw.Draw(img2)
    draw_header(
        d2, W,
        "SmartBin C1 100 mm · 前操作台外壳一体整合 + 独立前盖与模块夹具",
        "一体前操作台与独立前盖 U02 / 模块夹具安装爆炸图",
        "壳体一体入U01 · 前盖U02与夹具全独立",
    )
    draw_card(d2, c1_l, "一、一体前操作台与独立盖/夹具爆炸关系（沿 +X 展开）", "操作台外壳与靠近红外托台均一体融于 U01；前盖 U02 与压片/托架/压条/压桥全部独立拆装")
    draw_card(d2, c1_r, "二、U02 独立前盖背面安装详图（看内侧）", "4mm 围边补足 38.5mm 仓深；OLED / 编码器防转槽 / MODE&BACK 后托架 / RC522 薄窗分区布局")

    exp_map = {
        "U01_Upper_Monolithic_Body": (0, 0, 0),
        "U07_Approach_IR_Clamp": (0, 0, 22),
        "U03_OLED_Back_Clip": (48, 0, 0),
        "U05_Button_Cradle_1": (48, 0, 0),
        "U05_Button_Cradle_2": (48, 0, 0),
        "U06_RFID_Clamp_Bar_1": (50, 0, 0),
        "U06_RFID_Clamp_Bar_2": (50, 0, 0),
        "U02_Front_Control_Cover": (108, 0, 0),
        "U04_Encoder_Pin_Shroud": (150, 0, 0),
    }
    a2_l = {
        "ir_clamp": (224, 95, 177), "estop": (230, 52, 122), "slot": (224, 95, 12),
        "rfid": (296, 30, 38), "oled": (292, 140, 76), "btn": (288, 146, 42),
        "cover": (358, 144, 96), "shroud": (408, 84, 93),
    }
    im2_l, p2_l = render_scene(
        [(k, upper_poly[k], off, 1.0) for k, off in exp_map.items() if k in upper_poly],
        sc, focus=(275, 95, 86), direction=(0.42, -0.88, 0.34), scale=188.0, anchors_3d=a2_l,
    )
    img2.paste(im2_l, (ox_l, oy_l))
    pt2_l = lambda k: (ox_l + p2_l[k][0], oy_l + p2_l[k][1])

    for key, lxy, t, s, col, al in [
        ("ir_clamp", (c1_l[0] + 18, 215), "U07 靠近红外独立压桥", "2×M2.5锁入U01一体红外托台", "#d99330", "left"),
        ("estop",    (c1_l[0] + 18, 295), "U01一体操作台与急停孔", "Φ22.6顶台+四角内置M3螺母槽", "#3b7096", "left"),
        ("slot",     (c1_l[0] + 18, 860), "底部64×16主线束穿槽", "前底45°斜坡自支撑，零底撑", "#4c6475", "left"),
        ("rfid",     (c1_l[0] + 18, 965), "U06 RC522双压条×2", "4×M2.5压板边1.7mm，避排针", "#7d5da3", "left"),
        ("oled",     (c1_l[2] - 18, 215), "U03 OLED独立下压片", "配合上方双长槽M2.5防倾倒", "#c48422", "right"),
        ("btn",      (c1_l[2] - 18, 325), "U05 MODE/BACK后托架×2", "独立单件后托，底开放出线", "#c96747", "right"),
        ("cover",    (c1_l[2] - 18, 450), "U02 独立前拆操作台前盖", "正面贴纹理PEI，沉头4×M3×12", "#2f628a", "right"),
        ("shroud",   (c1_l[2] - 18, 965), "U04 编码器排针护罩", "2×M2.5固定，引导5芯线回仓", "#297d7a", "right"),
    ]:
        draw_callout(d2, pt2_l(key), lxy, t, s, col, al)

    rear_panel_keys = [
        "U02_Front_Control_Cover", "U03_OLED_Back_Clip",
        "U05_Button_Cradle_1", "U05_Button_Cradle_2",
        "U06_RFID_Clamp_Bar_1", "U06_RFID_Clamp_Bar_2",
    ]
    a2_r = {
        "oled": (244, 140, 93), "btn": (237, 146, 42), "corner_l": (246, 162, 16),
        "estop_zone": (247, 52, 95), "enc": (246, 98, 93), "rfid": (246, 63, 38),
    }
    im2_r, p2_r = render_scene(
        [(k, upper_poly[k], None, 1.0) for k in rear_panel_keys if k in upper_poly],
        sc, focus=(245, 95, 65), direction=(-0.95, -0.22, 0.20), scale=122.0, anchors_3d=a2_r,
    )
    img2.paste(im2_r, (ox_r, oy_r))
    pt2_r = lambda k: (ox_r + p2_r[k][0], oy_r + p2_r[k][1])

    for key, lxy, t, s, col, al in [
        ("oled",       (c1_r[0] + 18, 225), "OLED 安装窗与U03压片", "25×15玻璃窗，上长槽+下压片", "#c48422", "left"),
        ("btn",        (c1_r[0] + 18, 865), "MODE / BACK 按键托架", "U05套PCB边，配U15垫片微调", "#c96747", "left"),
        ("corner_l",   (c1_r[0] + 18, 975), "四角沉头 M3×12 固定孔", "对应U01一体操作台内置M3螺母", "#2f628a", "left"),
        ("enc",        (c1_r[2] - 18, 225), "EC11 编码器防转槽", "Φ7.4螺母锁紧+背面双轨防转", "#297d7a", "right"),
        ("estop_zone", (c1_r[2] - 18, 355), "急停触点避让空区", "4mm围边确保LAY37余量3.3mm", "#4e6576", "right"),
        ("rfid",       (c1_r[2] - 18, 945), "RC522 1.2mm薄壁刷卡区", "四点限位筋+U06独立双压条", "#7d5da3", "right"),
    ]:
        draw_callout(d2, pt2_r(key), lxy, t, s, col, al)

    draw_footer(
        d2, W, H,
        "装配顺序：先向 U01 投入四角 M3 螺母并装好 LAY37 急停，在 U02 前盖背面装齐 OLED/编码器/两按键/RC522 并试插排线，最后前向锁紧 4×M3×12。",
        "SmartBin C1 100 mm · 图2 / 3",
    )
    img2.save(OUT / "C1_100_前操作台与模块安装爆炸图.png")

    # =========================================================================
    # DIAGRAM 3: Integral Side-Wall Mounts + Integral Ultrasonic Crossbeam
    # =========================================================================
    print("Rendering Diagram 3...", flush=True)
    img3 = Image.new("RGB", (W, H), BG)
    d3 = ImageDraw.Draw(img3)
    draw_header(
        d3, W,
        "SmartBin C1 100 mm · 侧壁一体传感器座、桶内一体超声横梁与独立夹具",
        "侧壁一体底座/独立压盖爆炸图与桶内一体超声横梁",
        "12处密封M3座 · 超声横梁一体成型",
    )
    draw_card(d3, c1_l, "一、左侧壁一体底座与独立压盖/插片爆炸", "F3 光座、光敏底托与 KCD1 盒全融进 U01（45°斜坡免支撑）；仅压盖/压框/通风罩/插片独立拆装")
    draw_card(d3, c1_r, "二、桶内一体超声波横梁与独立压块（俯斜视）", "横梁带两端 45° 托肩一体横跨左右桶壁，内置 4×M2.5 螺母槽；U10 压块顶装不伤 Φ1.5 小孔")

    side_exp = [
        ("U01_Upper_Monolithic_Body", upper_poly["U01_Upper_Monolithic_Body"], (0, 0, 0), 1.0),
        ("U11_F3_Back_Cap_2", upper_poly["U11_F3_Back_Cap_2"], (0, -34, 0), 1.0),
        ("U12_DHT11_Vent_Cover", upper_poly["U12_DHT11_Vent_Cover"], (0, -34, 0), 1.0),
        ("U13_Light_Sensor_Frame", upper_poly["U13_Light_Sensor_Frame"], (0, -34, 0), 1.0),
        ("U14_KCD1_Insert_Plate", upper_poly["U14_KCD1_Insert_Plate"], (0, 0, 26), 1.0),
    ]
    a3_l = {
        "f3_cup": (150, 11, 152), "dht": (90, -26, 95),
        "f3_cap": (150, -25, 145), "light": (148, -23, 95),
        "tie": (176, 17, 56), "kcd_plate": (129, 10, 64), "kcd_box": (129, 4, 24),
    }
    im3_l, p3_l = render_scene(
        side_exp, sc, focus=(124, 16, 92), direction=(-0.34, -0.92, 0.34), scale=192.0, anchors_3d=a3_l,
    )
    img3.paste(im3_l, (ox_l, oy_l))
    pt3_l = lambda k: (ox_l + p3_l[k][0], oy_l + p3_l[k][1])

    for key, lxy, t, s, col, al in [
        ("f3_cup",    (c1_l[0] + 18, 220), "U01一体F3闭底光座", "45°斜坡免撑+密封M3槽+7mm线槽", "#1d6b87", "left"),
        ("dht",       (c1_l[0] + 18, 840), "U12 DHT11独立通风罩", "2×M3×10锁入密封螺母座", "#4f8a5b", "left"),
        ("kcd_box",   (c1_l[0] + 18, 960), "U01一体左裙边KCD1盒", "融于平台与左壁，免裙边螺钉", "#637f94", "left"),
        ("f3_cap",    (c1_l[2] - 18, 220), "U11 F3独立后压盖 ×2", "2×M3×10压紧背面，左右通用", "#2a8784", "right"),
        ("light",     (c1_l[2] - 18, 355), "U13 光敏独立限程压框", "2×M3×10锁入一体光敏背托座", "#5e6fa8", "right"),
        ("tie",       (c1_l[2] - 18, 835), "一体扎带过线桥 ×6", "45°自支撑免螺钉，直通穿板槽", "#637f94", "right"),
        ("kcd_plate", (c1_l[2] - 18, 955), "U14 KCD1可换2mm插片", "19.4×12.4试配孔，2×M2.5可换", "#c48422", "right"),
    ]:
        draw_callout(d3, pt3_l(key), lxy, t, s, col, al)

    int_items = [
        ("U01_Upper_Monolithic_Body", upper_poly["U01_Upper_Monolithic_Body"], (0, 0, 0), 1.0),
        ("U10_Ultrasonic_Clamp_1", upper_poly["U10_Ultrasonic_Clamp_1"], (0, 0, 34), 1.0),
        ("U10_Ultrasonic_Clamp_2", upper_poly["U10_Ultrasonic_Clamp_2"], (0, 0, 34), 1.0),
    ]
    a3_r = {
        "u10": (85, 70, 206), "beam": (85, 95, 169), "wire": (53, 95, 171), "hinge": (51, 63, 178),
        "gusset": (85, 159, 160), "soft": (120, 161, 183), "f3win": (150, 167, 155), "floor": (110, 135, 5),
    }
    im3_r, p3_r = render_scene(
        int_items, sc, focus=(130, 95, 128), direction=(0.48, -0.32, 1.05), scale=196.0, anchors_3d=a3_r,
    )
    img3.paste(im3_r, (ox_r, oy_r))
    pt3_r = lambda k: (ox_r + p3_r[k][0], oy_r + p3_r[k][1])

    for key, lxy, t, s, col, al in [
        ("u10",    (c1_r[0] + 18, 215), "U10 独立板边压块 ×2", "4×M2.5锁入横梁内置螺母槽", "#c48422", "left"),
        ("beam",   (c1_r[0] + 18, 325), "U01一体HC-SR04横梁", "一体横跨桶壁，探头向下防积灰", "#1d6b87", "left"),
        ("wire",   (c1_r[0] + 18, 435), "后壁超声4芯出线槽", "居中避让合页，直通后裙边", "#4c6475", "left"),
        ("hinge",  (c1_r[0] + 18, 545), "后壁 H01 全打印合页孔", "沿用4×Φ2.8孔(Y57/69/121/133)", "#556b7d", "left"),
        ("gusset", (c1_r[2] - 18, 215), "横梁两端45°加强托肩", "一体汇入左右桶壁，刚性拉满", "#637f94", "right"),
        ("soft",   (c1_r[2] - 18, 330), "一体桶盖软止挡 ×2", "顶面Z=183贴2mm EVA承接盖", "#637f94", "right"),
        ("f3win",  (c1_r[2] - 18, 445), "F3 投放对射同轴光窗", "9×17圆拱光窗，距桶口30mm", "#2a8784", "right"),
        ("floor",  (c1_r[2] - 18, 955), "100% 实底密封桶底", "无旧版杂孔，防杂物落入主板", "#1d6b87", "right"),
    ]:
        draw_callout(d3, pt3_r(key), lxy, t, s, col, al)

    draw_footer(
        d3, W, H,
        "P2S 树形支撑双版（仅2盘）：PLA版 29小时46分 / 790.8 g；R3D PETG版 35小时10分 / 784.0 g（主盘支撑均仅 7.3%–7.4%，0 警告）。",
        "SmartBin C1 100 mm · 图3 / 3",
    )
    img3.save(OUT / "C1_100_侧壁传感器与超声安装详图.png")
    print("All 3 monolithic diagrams rendered cleanly!", flush=True)


if __name__ == "__main__":
    main()
