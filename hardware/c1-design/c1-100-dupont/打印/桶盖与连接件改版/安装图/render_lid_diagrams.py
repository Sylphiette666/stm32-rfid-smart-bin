"""Render 2 publication-grade 3D installation diagrams for Redesigned Lid, Hinges & SG90 Linkage."""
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
    "U01": "#87a3b8",
    "U02": "#467091",
    "U09": "#b85463",
    "U08": "#d6a047",
    "U07": "#d6a047",
    "U10": "#d6a047",
    "U11": "#3a8784",
    "D01": "#dfa43f",            # Warm amber-gold integrated smart lid
    "D02": "#2a7c78",            # Teal heavy-duty wall hinge mounts
    "D03": "#c95f44",            # Terracotta hinge pins
    "D04": "#9e3b52",            # Berry robust 1.8 mm snap clips
    "D05": "#b84f5c",            # Coral adjustable switch striker
    "D06": "#2c8c5e",            # Emerald 41 mm high-torque pushrod
    "D07": "#6d58a8",            # Purple 16 mm tapered SG90 horn adapter
    "SG90_Servo": "#2f74c0",     # Classic SG90 translucent blue servo
    "SG90_White": "#eef3f7",     # SG90 white plastic horn
}


def rgb(hex_str: str) -> tuple[float, float, float]:
    return tuple(int(hex_str[i : i + 2], 16) / 255.0 for i in (1, 3, 5))


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size)


def color_for(name: str) -> str:
    for prefix in ("SG90_White", "SG90_Servo", "D01", "D02", "D03", "D04", "D05", "D06", "D07",
                   "U01", "U02", "U09", "U08", "U07", "U10", "U11"):
        if name.startswith(prefix):
            return COLORS[prefix]
    return "#7b91a3"


def to_poly(shape: cq.Shape, lin: float = 0.14, ang: float = 0.20) -> vtk.vtkPolyData:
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


def load_asm(path: Path) -> dict[str, cq.Shape]:
    asm = cq.Assembly.importStep(str(path))
    return {k: n.obj.moved(n.loc) for k, n in asm.objects.items() if n.obj is not None}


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
        edges.SetFeatureAngle(46 if name.startswith("U01") else 40)
        edges.ColoringOff()
        em = vtk.vtkPolyDataMapper()
        em.SetInputConnection(edges.GetOutputPort())
        ea = vtk.vtkActor()
        ea.SetMapper(em)
        ea.GetProperty().SetColor(*rgb("#223847"))
        ea.GetProperty().SetOpacity(0.36 * opacity)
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

    for ldir, energy in (([0.55, 0.72, 0.92], 0.85), ([-0.75, -0.45, 0.65], 0.42), ([0.20, -0.80, -0.40], 0.22)):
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
        ex = edge_x + 16
        tx, sx = lx, lx
        bx0, bx1 = lx - 4, lx + pad_w + 6
    else:
        edge_x = lx - pad_w - 10
        ex = edge_x - 16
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
    print("Loading closed & open70 STEP assemblies...", flush=True)
    closed_sh = load_asm(SRC / "C1_100_上体与新桶盖配合_闭盖参考.step")
    open_sh = load_asm(SRC / "C1_100_上体与新桶盖配合_开盖70度参考.step")

    closed_poly = {k: to_poly(v) for k, v in closed_sh.items()}
    open_poly = {k: to_poly(v) for k, v in open_sh.items()}

    W, H = 1880, 1200
    c1_l = (48, 126, 926, 1118)
    c1_r = (954, 126, 1832, 1118)
    sc = (840, 880)
    ox_l, oy_l = c1_l[0] + 18, c1_l[1] + 86
    ox_r, oy_r = c1_r[0] + 18, c1_r[1] + 86

    # =========================================================================
    # DIAGRAM 1: Closed (0 deg) vs Open (70 deg) Full Kinematic Fit on U01
    # =========================================================================
    print("Rendering Lid Diagram 1 (Closed 0 deg vs Open 70 deg)...", flush=True)
    img1 = Image.new("RGB", (W, H), BG)
    d1 = ImageDraw.Draw(img1)
    draw_header(
        d1, W,
        "SmartBin C1 100 mm · 配套全一体主壳体 U01 的高扭矩桶盖与连接件（PLA / R3D PETG 双版单盘）",
        "全一体桶盖 D01 与高扭矩连杆开闭姿态总图",
        "SG90 3.9×力矩余量 · 0°～75° 零干涉",
    )
    draw_card(d1, c1_l, "一、闭盖 0° 配合姿态（起步增益 MA=1.24）", "盖臂 17 mm @ 50° + 后扭转梁；底面平贴 U01 桶口与 2 mm EVA，峰值需求仅 0.41 kg·cm")
    draw_card(d1, c1_r, "二、开盖 70° 运动姿态（舵臂 42.3°→119.1°）", "总转角 76.8°（~1074～1926 us 适配固件 900–2100 us），最小传动角 41.9°，质心超前助闭盖")

    a1_l = {
        "tab": (222, 95, 186), "striker": (220, 140, 182), "u09": (219, 140, 162),
        "lid": (140, 95, 187), "horn_ear": (57.4, 176, 201.5), "rod": (37.1, 180, 198.6),
        "sg90": (10, 175, 185), "hinge": (46, 127, 188),
    }
    im1_l, p1_l = render_scene(
        [(k, v, None, 1.0) for k, v in closed_poly.items()],
        sc, focus=(122, 108, 128), direction=(0.64, 0.86, 0.56), scale=196.0, anchors_3d=a1_l,
    )
    img1.paste(im1_l, (ox_l, oy_l))
    pt1_l = lambda k: (ox_l + p1_l[k][0], oy_l + p1_l[k][1])

    for key, lxy, t, s, col, al in [
        ("lid",      (c1_l[0] + 18, 215), "D01 全一体轻量加强桶盖", "0.68mm底皮+5.5mm后扭转梁，仅32.8g", "#c48422", "left"),
        ("tab",      (c1_l[0] + 18, 330), "一体居中前提盖手边", "避让闭盖微动，手开顺手", "#c48422", "left"),
        ("striker",  (c1_l[0] + 18, 455), "D05 单件可调闭盖触片", "±2mm前后槽对准U09，静置压紧18gf", "#b84f5c", "left"),
        ("u09",      (c1_l[0] + 18, 945), "U09 闭盖微动可调座", "与D05双向调节，不硬压开关", "#b85463", "left"),
        ("hinge",    (c1_l[2] - 18, 215), "D02 双耳后壁合页座 ×2", "锁入U01后壁4×M2.5原孔", "#2a7c78", "right"),
        ("horn_ear", (c1_l[2] - 18, 315), "D01 高扭矩一体驱动耳", "r=17mm/50°，外侧Y=176.4共面", "#c48422", "right"),
        ("rod",      (c1_l[2] - 18, 415), "D06 41mm高扭矩连杆", "闭盖舵臂42.3° / 传动角41.9°", "#2c8c5e", "right"),
        ("sg90",     (c1_l[2] - 18, 660), "SG90 装于U01一体舵机座", "5V独立供电，含1.5×摩擦仅0.41kg·cm", "#2f74c0", "right"),
    ]:
        draw_callout(d1, pt1_l(key), lxy, t, s, col, al)

    a1_r = {
        "lid_open": (106, 95, 295), "striker_open": (105, 140, 348),
        "rod_open": (17.6, 180, 201.1), "d07_open": (-2.8, 178, 199.0),
        "hinge_open": (46, 127, 188), "eva": (120, 161, 183),
    }
    im1_r, p1_r = render_scene(
        [(k, v, None, 1.0) for k, v in open_poly.items()],
        sc, focus=(112, 108, 176), direction=(0.64, 0.86, 0.44), scale=228.0, anchors_3d=a1_r,
    )
    img1.paste(im1_r, (ox_r, oy_r))
    pt1_r = lambda k: (ox_r + p1_r[k][0], oy_r + p1_r[k][1])

    for key, lxy, t, s, col, al in [
        ("striker_open", (c1_r[0] + 18, 220), "开盖 70° 净空充足且不后翻", "质心超前铰链+30.7mm，重力助闭盖", "#b84f5c", "left"),
        ("lid_open",     (c1_r[0] + 18, 355), "背向斜筋 + 5.5mm后扭转梁", "单侧驱动两侧齐升，悬停仅0.11kg·cm", "#c48422", "left"),
        ("eva",          (c1_r[0] + 18, 945), "U01 一体软止挡 (2mm EVA)", "闭盖平贴承重，断PWM后微动不回弹", "#4e6576", "left"),
        ("rod_open",     (c1_r[2] - 18, 220), "开盖 70° 连杆姿态", "全行程与U01最小净距 ≥ 0.83 mm", "#2c8c5e", "right"),
        ("d07_open",     (c1_r[2] - 18, 360), "D07 / 白色舵盘 119.1°", "75°极限下仍留 ≥ 0.38 mm 安全净距", "#6d58a8", "right"),
        ("hinge_open",   (c1_r[2] - 18, 520), "轴心(46.5, 188.5)零刮壁", "开盖时后缘立即抬离U01桶口", "#2a7c78", "right"),
    ]:
        draw_callout(d1, pt1_r(key), lxy, t, s, col, al)

    draw_footer(
        d1, W, H,
        "注：PLA与PETG单盘10件均已通过P2S 0.12 mm切片（PLA 2小时59分/37.9 g；PETG 3小时32分/37.6 g，支撑2.3%）；实物装配与通电开闭待实测验收。",
        "SmartBin C1 100 mm · 桶盖与连接件图 1 / 2",
    )
    img1.save(OUT / "C1_100_一体桶盖与合页连杆_开闭姿态总图.png")

    # =========================================================================
    # DIAGRAM 2: SG90 Servo-to-Lid Connection Closeup + Hinge & Striker Exploded
    # =========================================================================
    print("Rendering Lid Diagram 2 (SG90 Connection Detail + Hinge/Striker Exploded)...", flush=True)
    img2 = Image.new("RGB", (W, H), BG)
    d2 = ImageDraw.Draw(img2)
    draw_header(
        d2, W,
        "SmartBin C1 100 mm · 舵机支架→桶盖高扭矩防晃连接与后壁合页/微动触片装配",
        "SG90 高扭矩连杆连接详图与双耳合页爆炸图",
        "r=16/17mm · L=41mm · 适配900–2100us",
    )
    draw_card(d2, c1_l, "一、舵机在 U01 支架上与桶盖 D01 的连接详图（外侧近景）", "推荐：原厂白舵盘套入D07防晃夹 + D06(41mm) + 2×M2×10螺钉防松螺母；亦兼容调短至41mm球头杆")
    draw_card(d2, c1_r, "二、双耳后壁合页 D02–D04 与闭盖触片 D05 爆炸关系", "Φ3.35 通孔优先直穿 M3×25 金属螺钉+防松螺母，亦附全打印卧打销轴 D03 与 1.8 mm 卡簧 D04")

    # Left closeup: crop focus right onto the SG90 saddle + white horn + D07 + D06 + D01 integral horn!
    servo_keys = [
        "U01_Upper_Monolithic_Body", "SG90_Servo_Seated", "SG90_White_Horn",
        "D01_Integrated_Smart_Lid", "D02_R", "D03_R", "D04_R",
        "D06_Link_Pushrod_41mm", "D07_SG90_Horn_Adapter",
    ]
    a2_l = {
        "u01_saddle": (26, 190, 170), "sg90_body": (14, 171, 185), "white_horn": (8.5, 175.6, 190.5),
        "d07": (12.0, 178.4, 191.5), "d06": (37.1, 181.0, 198.6), "d01_ear": (57.4, 176.4, 201.5),
        "d01_brace": (58.0, 164.0, 188.5), "m2_space": (57.4, 171, 201.5),
    }
    im2_l, p2_l = render_scene(
        [(k, closed_poly[k], None, 1.0) for k in servo_keys if k in closed_poly],
        sc, focus=(32, 176, 192), direction=(0.34, 0.92, 0.30), scale=66.0, anchors_3d=a2_l,
    )
    img2.paste(im2_l, (ox_l, oy_l))
    pt2_l = lambda k: (ox_l + p2_l[k][0], oy_l + p2_l[k][1])

    for key, lxy, t, s, col, al in [
        ("d01_ear",    (c1_l[0] + 18, 215), "D01 高扭矩驱动耳 (Φ2.2孔)", "r=17mm / φ0=50°，外平面Y=176.4", "#c48422", "left"),
        ("d01_brace",  (c1_l[0] + 18, 325), "耳根三角肋 + 5.5mm后扭转梁", "单侧起盖不掰弯，远端同步抬升", "#c48422", "left"),
        ("m2_space",   (c1_l[0] + 18, 945), "内侧 M2 垫片螺母净空", "高出桶口16.5mm，扳手直拧不顶壁", "#4e6576", "left"),
        ("d06",        (c1_l[2] - 18, 215), "D06 41mm工字连杆 (Y=180)", "内置2mm垫高肩防磨，退1/4圈顺滑", "#2c8c5e", "right"),
        ("d07",        (c1_l[2] - 18, 325), "D07 锥形防晃舵盘夹 (r=16mm)", "中心Φ5.4让位原厂螺钉，r=8/12防扭", "#6d58a8", "right"),
        ("white_horn", (c1_l[2] - 18, 435), "SG90 白色单臂舵盘 (Y=176.4)", "1500us中位朝上偏前81°装入免裁剪", "#4e6576", "right"),
        ("sg90_body",  (c1_l[2] - 18, 845), "SG90 舵机本体 (白轴朝外)", "从+Y推入U01鞍座，2×M2锁耳片", "#2f74c0", "right"),
        ("u01_saddle", (c1_l[2] - 18, 955), "U01 一体SG90舵机鞍座", "带墙角连续剪力筋，无底脚松动", "#637f94", "right"),
    ]:
        draw_callout(d2, pt2_l(key), lxy, t, s, col, al)

    # Right exploded view: rear double-shear hinge D02 + D03 + D04 + D01 integral knuckles + D05 striker!
    exp_items = [
        ("U01_Upper_Monolithic_Body", closed_poly["U01_Upper_Monolithic_Body"], (0, 0, 0), 0.72),
        ("D01_Integrated_Smart_Lid", closed_poly["D01_Integrated_Smart_Lid"], (0, 0, 34), 1.0),
        ("D05_Switch_Striker", closed_poly["D05_Switch_Striker"], (0, 0, 56), 1.0),
        ("D02_L", closed_poly["D02_L"], (-24, 0, 0), 1.0),
        ("D02_R", closed_poly["D02_R"], (-24, 0, 0), 1.0),
        ("D03_L", closed_poly["D03_L"], (-24, -22, 16), 1.0),
        ("D03_R", closed_poly["D03_R"], (-24, -22, 16), 1.0),
        ("D04_L", closed_poly["D04_L"], (-24, 24, 6), 1.0),
        ("D04_R", closed_poly["D04_R"], (-24, 24, 6), 1.0),
    ]
    a2_r = {
        "d01_k": (46, 63, 222), "d02_l": (22, 63, 182), "d03_l": (22, 43, 204),
        "d04_l": (22, 97, 195), "d05": (219, 140, 243), "wall_holes": (50, 127, 178),
        "u01_wire": (50, 95, 171),
    }
    im2_r, p2_r = render_scene(
        exp_items, sc, focus=(105, 95, 195), direction=(-0.72, -0.68, 0.56), scale=162.0, anchors_3d=a2_r,
    )
    img2.paste(im2_r, (ox_r, oy_r))
    pt2_r = lambda k: (ox_r + p2_r[k][0], oy_r + p2_r[k][1])

    for key, lxy, t, s, col, al in [
        ("d01_k",      (c1_r[0] + 18, 215), "D01 一体中心合页轴节 ×2", "宽10mm，免旧版L02+H02与8颗螺钉", "#c48422", "left"),
        ("d03_l",      (c1_r[0] + 18, 335), "D03 卧打销轴 (或M3×25螺钉)", "推荐M3×25+防松螺母零磨损", "#c95f44", "left"),
        ("d02_l",      (c1_r[0] + 18, 860), "D02 双耳后壁合页座 ×2", "单侧间隙0.35mm，4×M2.5×10固定", "#2a7c78", "left"),
        ("u01_wire",   (c1_r[0] + 18, 965), "U01 后壁超声出线槽", "居中避让两合页，穿线不受阻", "#4e6576", "left"),
        ("d05",        (c1_r[2] - 18, 215), "D05 单件可调闭盖触片", "2×M2.5装于D01前右台，±2mm微调", "#b84f5c", "right"),
        ("d04_l",      (c1_r[2] - 18, 345), "D04 1.8mm 加厚防脱卡簧 ×2", "仅用D03打印销轴时卡入末端槽", "#9e3b52", "right"),
        ("wall_holes", (c1_r[2] - 18, 955), "U01 后壁 4×Φ2.8 原孔", "Y=57/69 与 121/133 (Z=178) 直装", "#637f94", "right"),
    ]:
        draw_callout(d2, pt2_r(key), lxy, t, s, col, al)

    draw_footer(
        d2, W, H,
        "联杆校准：空载发 SERVO 1500 使白舵盘朝上偏前(~81°)，套紧D07并挂D06(41mm)，再±20us步进标定闭盖/开盖脉宽（900–2100us内）。",
        "SmartBin C1 100 mm · 桶盖与连接件图 2 / 2",
    )
    img2.save(OUT / "C1_100_舵机支架与桶盖连接及合页爆炸详图.png")
    print("Both Lid & Connector 3D diagrams rendered cleanly!", flush=True)


if __name__ == "__main__":
    main()
