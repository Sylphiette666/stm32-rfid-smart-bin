"""Render publication-grade 3D installation diagrams for SmartBin C1 100 mm Upper Integrated Body."""
from __future__ import annotations

import json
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
    "U01": "#8ea8bc",
    "U02": "#4c7fa3",
    "U03": "#346489",
    "U04": "#d99330",
    "U05": "#297d7a",
    "U06": "#c96747",
    "U07": "#7d5da3",
    "U08": "#2f8c6c",
    "U08B": "#d99330",
    "U09": "#e0a53a",
    "U10": "#b85463",
    "U11": "#3b8299",
    "U12": "#d99330",
    "U13": "#2a8784",
    "U14": "#d99330",
    "U15": "#4f8a5b",
    "U16": "#5e6fa8",
    "U17": "#d99330",
    "U18": "#9e5c6b",
    "U19": "#e0a53a",
    "C1_Lower": "#b5c2cc",
    "C1_Long": "#a8525d",
    "P03": "#1d7a74",
    "L0": "#dfa84d",
    "H0": "#556b7d",
    "Hinge": "#556b7d",
}


def rgb(hex_str: str) -> tuple[float, float, float]:
    return tuple(int(hex_str[i : i + 2], 16) / 255.0 for i in (1, 3, 5))


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size)


def color_for(name: str) -> str:
    for prefix in ("U08B", "U01", "U02", "U03", "U04", "U05", "U06", "U07", "U08", "U09",
                   "U10", "U11", "U12", "U13", "U14", "U15", "U16", "U17", "U18", "U19",
                   "C1_Long", "C1_Lower", "P03", "L0", "H0", "Hinge"):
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
    """Render offscreen VTK scene and project all 3D anchors WHILE window/renderer are live!"""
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
        ea.GetProperty().SetColor(*rgb("#2c4657"))
        ea.GetProperty().SetOpacity(0.34 * opacity)
        ea.GetProperty().SetLineWidth(1.0)
        ren.AddActor(ea)

    cam = ren.GetActiveCamera()
    cam.ParallelProjectionOn()
    fpt = np.array(focus, float)
    dvec = np.array(direction, float)
    dvec = dvec / np.linalg.norm(dvec)
    cam.SetFocalPoint(*fpt)
    cam.SetPosition(*(fpt + dvec * 650.0))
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
    bf = font(20)
    bw = draw.textlength(badge, font=bf) + 28
    bx0 = W - 48 - bw
    draw.rounded_rectangle([bx0, 48, W - 48, 86], radius=10, fill="#e4eff5", outline="#bdd2df", width=2)
    draw.text((bx0 + 14, 55), badge, fill=ACCENT, font=bf)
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

    # Connection point at the edge of the label box facing the 3D model!
    if align == "left":
        edge_x = lx + pad_w + 10
        ex = elbow_x if elbow_x is not None else edge_x + 18
        tx, sx = lx, lx
        bx0, bx1 = lx - 4, lx + pad_w + 6
    else:
        edge_x = lx - pad_w - 10
        ex = elbow_x if elbow_x is not None else edge_x - 18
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
    print("Loading final STEP assemblies...", flush=True)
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
        "SmartBin C1 100 mm · 桶壁与上平台一体化改版（P2S / R3D PETG / 树形支撑）",
        "上平台与桶壁一体总装及整机配合总图",
        "主体 240×190×185 mm 平放直立打印",
    )
    draw_card(d1, c1_l, "一、上体前左视角：模块化安装与外置密封结构", "U01 主体平放直立无悬空；全部外置传感器通过密封螺母座锁紧，桶内无穿孔")
    draw_card(d1, c1_r, "二、与 C1 100 mm 下平台及运动件整机配合", "复核 13B 长柄碰撞横杠、SG90 加强支架、L01 桶盖与全打印合页 0°～70° 零干涉")

    a1_l = {
        "f3": (150, 2, 152), "dht": (90, 3, 96), "light": (148, 5, 95),
        "kcd": (129, 10, 39), "pil": (10, 10, 5),
        "lidsw": (219, 140, 172), "ir": (244, 95, 154), "led": (219, 48, 172),
        "estop": (234, 52, 122), "enc": (272, 84, 93), "panel": (259, 134, 54),
    }
    im_l, p1_l = render_scene(
        [(k, v, None, 1.0) for k, v in upper_poly.items()],
        sc, focus=(142, 94, 92), direction=(0.76, -0.82, 0.56), scale=205.0, anchors_3d=a1_l,
    )
    img1.paste(im_l, (ox_l, oy_l))
    pt1_l = lambda k: (ox_l + p1_l[k][0], oy_l + p1_l[k][1])

    for key, lxy, t, s, col, al in [
        ("f3",    (c1_l[0] + 18, 225), "U13/U14 F3对射闭底座", "左右同轴，下托肩+7mm线槽", "#2a8784", "left"),
        ("dht",   (c1_l[0] + 18, 340), "U15 DHT11通风罩", "单件后装，底端开放出线", "#4f8a5b", "left"),
        ("light", (c1_l[0] + 18, 465), "U16/U17 光敏限程夹框", "仅2×M3夹持，防压弯PCB", "#5e6fa8", "left"),
        ("kcd",   (c1_l[0] + 18, 600), "U18/U19 KCD1总开关盒", "缩入左裙边Y≥0，直通电池", "#9e5c6b", "left"),
        ("pil",   (c1_l[0] + 18, 930), "上平台4×尼龙柱孔", "沿用(10,10)/(230,180)等原位", "#4c6475", "left"),
        ("lidsw", (c1_l[2] - 18, 220), "U10 闭盖微动可调座", "±3.5mm竖槽对齐L04/L05", "#b85463", "right"),
        ("ir",    (c1_l[2] - 18, 325), "U08 靠近开盖红外托架", "电位器与排针全开放", "#2f8c6c", "right"),
        ("led",   (c1_l[2] - 18, 430), "U09 白色5mm LED压盖", "壁内一体阶梯孔，向下出线", "#c48422", "right"),
        ("estop", (c1_l[2] - 18, 535), "LAY37 急停顶面座", "4.5mm顶板，后退横杠35.6mm", "#4c7fa3", "right"),
        ("enc",   (c1_l[2] - 18, 860), "U05 编码器排针护罩", "突出16mm，缩在横杠后14mm", "#297d7a", "right"),
        ("panel", (c1_l[2] - 18, 965), "U03 前拆式人机面板", "前向4×M3直拆，不进桶拧螺母", "#346489", "right"),
    ]:
        draw_callout(d1, pt1_l(key), lxy, t, s, col, al)

    a1_r = {
        "lid": (150, 110, 250), "console": (279, 130, 140), "bumper": (306, 115, 16),
        "hinge": (67, 140, 250), "sg90": (56, 206, 175), "f3r": (170, 202, 220),
        "u01": (160, 200, 68), "lower": (140, 195, 5),
    }
    im_r, p1_r = render_scene(
        [(k, v, None, 1.0) for k, v in full_poly.items()],
        sc, focus=(152, 118, 122), direction=(0.68, 0.85, 0.50), scale=252.0, anchors_3d=a1_r,
    )
    img1.paste(im_r, (ox_r, oy_r))
    pt1_r = lambda k: (ox_r + p1_r[k][0], oy_r + p1_r[k][1])

    for key, lxy, t, s, col, al in [
        ("lid",     (c1_r[0] + 18, 220), "L01 轻量桶盖与L03臂", "0°～70°扫掠零干涉", "#c48422", "left"),
        ("console", (c1_r[0] + 18, 355), "U02/U03 前操作台", "距13B压底前缘余量≥14.1mm", "#346489", "left"),
        ("bumper",  (c1_r[0] + 18, 960), "13B 长柄微动碰撞横杠", "静止X=311.5 / 压底X=309.1", "#a8525d", "left"),
        ("hinge",   (c1_r[2] - 18, 220), "H01–H04 全打印合页", "后壁平齐X=50，原4×M2.5孔", "#556b7d", "right"),
        ("sg90",    (c1_r[2] - 18, 355), "SG90 加强一体支架", "直装(40,180)/(70,180)无干涉", "#1d7a74", "right"),
        ("f3r",     (c1_r[2] - 18, 495), "U13 右侧F3接收光座", "离舵机支架52mm，Y≤190", "#2a8784", "right"),
        ("u01",     (c1_r[2] - 18, 665), "U01 上平台(世界Z=65)", "距C1主板拔插净空余量11mm", "#637f94", "right"),
        ("lower",   (c1_r[2] - 18, 960), "C1 100mm下平台与驱动", "四根60mm尼龙柱连接上下层", "#6f818f", "right"),
    ]:
        draw_callout(d1, pt1_r(key), lxy, t, s, col, al)

    draw_footer(
        d1, W, H,
        "注：颜色用于区分零件；本图由最终 STEP 渲染，已完成名义 CAD 干涉、密封与 0°～70° 扫掠核验，实物装配与承载待实打确认。",
        "SmartBin C1 100 mm · 图1 / 3",
    )
    img1.save(OUT / "C1_100_上平台桶壁一体_总装与接口图.png")

    # =========================================================================
    # DIAGRAM 2: Front Console Exploded View + Rear Panel Module Mounting
    # =========================================================================
    print("Rendering Diagram 2...", flush=True)
    img2 = Image.new("RGB", (W, H), BG)
    d2 = ImageDraw.Draw(img2)
    draw_header(
        d2, W,
        "SmartBin C1 100 mm · 前操作台模块化快拆结构",
        "前操作台与六大面板模块安装爆炸图",
        "4×M3前拆面板 · 顶面急停 · 零桶内穿孔",
    )
    draw_card(d2, c1_l, "一、前操作台装配爆炸关系（沿 +X 展开）", "U02 底脚锁上平台 + 后耳锁 U01 密封螺母座；U03 面板前向 4×M3 锁入 U02 内置螺母")
    draw_card(d2, c1_r, "二、U03 面板背面安装详图（看内侧）", "OLED / 编码器防转槽 / MODE&BACK 一体后托架 / RC522 薄窗双压条分区布局")

    exp_map = {
        "U02_Front_Console_Housing": (0, 0, 0),
        "U04_OLED_Back_Clip": (54, 0, 0),
        "U06_Button_Cradle_1": (52, 0, 0),
        "U06_Button_Cradle_2": (52, 0, 0),
        "U07_RFID_Clamp_Bar_1": (54, 0, 0),
        "U07_RFID_Clamp_Bar_2": (54, 0, 0),
        "U03_Front_Control_Panel": (112, 0, 0),
        "U05_Encoder_Pin_Shroud": (154, 0, 0),
    }
    a2_l = {
        "estop": (234, 52, 122), "ear": (218, 32, 20), "bot": (225, 36, 6),
        "rfid": (306, 30, 36), "oled": (304, 140, 76), "btn": (298, 146, 40),
        "panel": (370, 144, 96), "shroud": (422, 84, 93),
    }
    im2_l, p2_l = render_scene(
        [(k, upper_poly[k], off, 1.0) for k, off in exp_map.items() if k in upper_poly],
        sc, focus=(310, 95, 64), direction=(0.38, -0.90, 0.38), scale=158.0, anchors_3d=a2_l,
    )
    img2.paste(im2_l, (ox_l, oy_l))
    pt2_l = lambda k: (ox_l + p2_l[k][0], oy_l + p2_l[k][1])

    for key, lxy, t, s, col, al in [
        ("estop",  (c1_l[0] + 18, 220), "U02 顶面 LAY37 急停孔", "Φ22.6孔/4.5mm厚，下垂117mm", "#4c7fa3", "left"),
        ("ear",    (c1_l[0] + 18, 385), "U02 后装4处密封耳", "M3×10锁入U01外置螺母座", "#4c7fa3", "left"),
        ("bot",    (c1_l[0] + 18, 565), "U02 底部2×M3锁平台", "配中央64×16mm主线束槽", "#4c7fa3", "left"),
        ("rfid",   (c1_l[0] + 18, 945), "U07 RC522双压条", "4×M2.5压板边1.7mm，避排针", "#7d5da3", "left"),
        ("oled",   (c1_l[2] - 18, 220), "U04 OLED下沿压片", "配合上方双长槽M2.5防倾倒", "#c48422", "right"),
        ("btn",    (c1_l[2] - 18, 345), "U06 MODE/BACK后托架", "单件替代旧6件叠层，底出线", "#c96747", "right"),
        ("panel",  (c1_l[2] - 18, 490), "U03 前拆式人机面板", "正面贴纹理PEI，4×M3×10锁紧", "#346489", "right"),
        ("shroud", (c1_l[2] - 18, 945), "U05 编码器排针护罩", "2×M2.5固定，引导5芯线回仓", "#297d7a", "right"),
    ]:
        draw_callout(d2, pt2_l(key), lxy, t, s, col, al)

    # Right view: looking from -X toward +X -> +Y (OLED/MODE) is on LEFT of image, -Y (LAY37/RC522) is on RIGHT of image!
    rear_panel_keys = [
        "U03_Front_Control_Panel", "U04_OLED_Back_Clip",
        "U06_Button_Cradle_1", "U06_Button_Cradle_2",
        "U07_RFID_Clamp_Bar_1", "U07_RFID_Clamp_Bar_2",
    ]
    a2_r = {
        "oled": (252, 140, 93), "btn": (245, 146, 42), "corner_l": (256, 162, 12),
        "estop_zone": (255, 52, 95), "enc": (254, 98, 93), "rfid": (254, 63, 36),
    }
    im2_r, p2_r = render_scene(
        [(k, upper_poly[k], None, 1.0) for k in rear_panel_keys if k in upper_poly],
        sc, focus=(253, 95, 64), direction=(-0.95, -0.22, 0.20), scale=122.0, anchors_3d=a2_r,
    )
    img2.paste(im2_r, (ox_r, oy_r))
    pt2_r = lambda k: (ox_r + p2_r[k][0], oy_r + p2_r[k][1])

    for key, lxy, t, s, col, al in [
        ("oled",       (c1_r[0] + 18, 225), "OLED 安装窗与U04压片", "25×15玻璃窗，上长槽+下压片", "#c48422", "left"),
        ("btn",        (c1_r[0] + 18, 865), "MODE / BACK 按键托架", "U06套PCB边，配U20垫片微调", "#c96747", "left"),
        ("corner_l",   (c1_r[0] + 18, 975), "四角 M3×10 固定孔", "对应U02四角内置M3螺母槽", "#346489", "left"),
        ("enc",        (c1_r[2] - 18, 225), "EC11 编码器防转槽", "Φ7.4螺母锁紧+背面双轨防转", "#297d7a", "right"),
        ("estop_zone", (c1_r[2] - 18, 355), "急停后方避让空区", "给LAY37双触点块留足空间", "#4e6576", "right"),
        ("rfid",       (c1_r[2] - 18, 945), "RC522 1.2mm薄壁刷卡区", "四点限位筋+U07双压条", "#7d5da3", "right"),
    ]:
        draw_callout(d2, pt2_r(key), lxy, t, s, col, al)

    draw_footer(
        d2, W, H,
        "装配顺序：先在 U03 背面装齐 OLED/编码器/两按键/RC522 并试插排线，再装 U02 与 LAY37 急停，最后前向锁紧 4×M3×10。",
        "SmartBin C1 100 mm · 图2 / 3",
    )
    img2.save(OUT / "C1_100_前操作台与模块安装爆炸图.png")

    # =========================================================================
    # DIAGRAM 3: Side-Wall Sealed Bosses + Ultrasonic Interior
    # =========================================================================
    print("Rendering Diagram 3...", flush=True)
    img3 = Image.new("RGB", (W, H), BG)
    d3 = ImageDraw.Draw(img3)
    draw_header(
        d3, W,
        "SmartBin C1 100 mm · 侧壁外置传感器、桶内超声与密封结构",
        "侧壁传感器爆炸详图与桶内可拆超声横梁",
        "18处外置密封M3螺母座 · 桶内无穿孔",
    )
    draw_card(d3, c1_l, "一、左侧壁传感器爆炸与密封螺母座", "M3六角螺母从螺母座顶部投入，外侧拧M3×10/14/16，内壁留2mm连续实皮")
    draw_card(d3, c1_r, "二、桶内可拆超声横梁与一体软止挡（俯斜视）", "U11落位U01一体45°托台，2×M3顶装易拆清理；两处一体软止挡贴2mm EVA垫")

    side_exp = [
        ("U01_Upper_Platform_Bin_Body", upper_poly["U01_Upper_Platform_Bin_Body"], (0, 0, 0), 1.0),
        ("U13_F3_Beam_Mount_2", upper_poly["U13_F3_Beam_Mount_2"], (0, -28, 0), 1.0),
        ("U14_F3_Back_Cap_2", upper_poly["U14_F3_Back_Cap_2"], (0, -54, 0), 1.0),
        ("U15_DHT11_Vent_Cover", upper_poly["U15_DHT11_Vent_Cover"], (0, -34, 0), 1.0),
        ("U16_Light_Sensor_Back", upper_poly["U16_Light_Sensor_Back"], (0, -24, 0), 1.0),
        ("U17_Light_Sensor_Frame", upper_poly["U17_Light_Sensor_Frame"], (0, -50, 0), 1.0),
        ("U18_KCD1_Switch_Box", upper_poly["U18_KCD1_Switch_Box"], (0, -26, 0), 1.0),
        ("U19_KCD1_Insert_Plate", upper_poly["U19_KCD1_Insert_Plate"], (0, -26, 20), 1.0),
    ]
    a3_l = {
        "boss": (138, 15, 145), "dht": (90, -26, 95),
        "f3": (150, -40, 150), "light": (148, -42, 95),
        "tie": (176, 17, 56), "kcd_plate": (129, -16, 58), "kcd_box": (129, -16, 22),
    }
    im3_l, p3_l = render_scene(
        side_exp, sc, focus=(124, 16, 92), direction=(-0.34, -0.92, 0.34), scale=168.0, anchors_3d=a3_l,
    )
    img3.paste(im3_l, (ox_l, oy_l))
    pt3_l = lambda k: (ox_l + p3_l[k][0], oy_l + p3_l[k][1])

    for key, lxy, t, s, col, al in [
        ("boss",      (c1_l[0] + 18, 220), "外置密封M3螺母座", "顶投入M3螺母，内壁2mm密封", "#1d6b87", "left"),
        ("dht",       (c1_l[0] + 18, 565), "U15 DHT11通风防护罩", "裸蓝探头后装，2×M3×10锁紧", "#4f8a5b", "left"),
        ("kcd_box",   (c1_l[0] + 18, 955), "U18 左裙边总开关盒", "2×M3锁上平台，直通电池仓", "#9e5c6b", "left"),
        ("f3",        (c1_l[2] - 18, 220), "U13/U14 F3对射闭底座", "共用2×M3×16，双下托肩防滑", "#2a8784", "right"),
        ("light",     (c1_l[2] - 18, 380), "U16/U17 光敏两件夹框", "仅2×M3×14限程夹紧，不伤板", "#5e6fa8", "right"),
        ("tie",       (c1_l[2] - 18, 560), "一体扎带过线桥", "45°自支撑免螺钉，直通穿板槽", "#637f94", "right"),
        ("kcd_plate", (c1_l[2] - 18, 860), "U19 KCD1可换2mm插片", "19.4×12.4孔，2×M2.5可微调", "#c48422", "right"),
    ]:
        draw_callout(d3, pt3_l(key), lxy, t, s, col, al)

    int_items = [
        ("U01_Upper_Platform_Bin_Body", upper_poly["U01_Upper_Platform_Bin_Body"], (0, 0, 0), 1.0),
        ("U11_Ultrasonic_Carrier_Beam", upper_poly["U11_Ultrasonic_Carrier_Beam"], (0, 0, 26), 1.0),
        ("U12_Ultrasonic_Clamp_1", upper_poly["U12_Ultrasonic_Clamp_1"], (0, 0, 44), 1.0),
        ("U12_Ultrasonic_Clamp_2", upper_poly["U12_Ultrasonic_Clamp_2"], (0, 0, 44), 1.0),
    ]
    a3_r = {
        "u11": (85, 95, 194), "u12": (85, 70, 215), "wire": (53, 95, 171), "hinge": (51, 63, 178),
        "ledge": (85, 161, 166), "soft": (120, 161, 183), "f3win": (150, 167, 155), "floor": (130, 95, 5),
    }
    im3_r, p3_r = render_scene(
        int_items, sc, focus=(125, 95, 145), direction=(0.68, -0.45, 0.85), scale=168.0, anchors_3d=a3_r,
    )
    img3.paste(im3_r, (ox_r, oy_r))
    pt3_r = lambda k: (ox_r + p3_r[k][0], oy_r + p3_r[k][1])

    for key, lxy, t, s, col, al in [
        ("u12",   (c1_r[0] + 18, 215), "U12 板边阶梯压块 ×2", "4×M2.5压板端，不拧Φ1.5小孔", "#c48422", "left"),
        ("u11",   (c1_r[0] + 18, 325), "U11 可拆HC-SR04横梁", "探头朝下，2×M3×10锁入托台", "#3b8299", "left"),
        ("wire",  (c1_r[0] + 18, 450), "后壁超声4芯出线槽", "居中避让合页，直通后裙边", "#4c6475", "left"),
        ("hinge", (c1_r[0] + 18, 575), "后壁 H01 全打印合页孔", "沿用4×Φ2.8孔(Y57/69/121/133)", "#556b7d", "left"),
        ("ledge", (c1_r[2] - 18, 220), "一体45°自支撑托台", "内置M3螺母槽，免侧壁穿孔", "#637f94", "right"),
        ("soft",  (c1_r[2] - 18, 345), "一体桶盖软止挡 ×2", "顶面Z=183贴2mm EVA承接盖", "#637f94", "right"),
        ("f3win", (c1_r[2] - 18, 480), "F3 投放对射同轴光窗", "9×17圆拱光窗，距桶口30mm", "#2a8784", "right"),
        ("floor", (c1_r[2] - 18, 955), "100% 实底密封桶底", "无旧版杂孔，防杂物落入主板", "#1d6b87", "right"),
    ]:
        draw_callout(d3, pt3_r(key), lxy, t, s, col, al)

    draw_footer(
        d3, W, H,
        "打印参数：拓竹 P2S / 0.4 mm / R3D PETG / 易拆细树形支撑。3 盘合计约 36 小时 37 分、761.8 g（U01 主盘 19 小时 58 分、支撑 0.45%）。",
        "SmartBin C1 100 mm · 图3 / 3",
    )
    img3.save(OUT / "C1_100_侧壁传感器与超声安装详图.png")
    print("All 3 diagrams re-rendered cleanly!", flush=True)


if __name__ == "__main__":
    main()
