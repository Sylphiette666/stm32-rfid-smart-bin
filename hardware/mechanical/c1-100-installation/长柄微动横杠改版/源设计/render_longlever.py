"""Make an installation figure from the final C1 long-hinge-lever bumper STEP."""

import argparse
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import vtk
from vtk.util.numpy_support import vtk_to_numpy

BASE_DIR = Path("/Users/wanghiry/项目/嵌入式课设/SmartBin_C1_100mm_杜邦接口设计/打印/源设计")
BASE_STEP = BASE_DIR / "C1_100_下平台及固定件.step"
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
PAGE = (1920, 1190)
BG, INK, MUTED, LINE = "#f6f8fa", "#193046", "#4b647a", "#d2dce4"
DECK, STOP, FLEXURE = "#b4c4d0", "#557391", "#22877f"
BAR, SWITCH, LEVER, FIXING, M3 = "#ae4e5c", "#394d62", "#a9bac7", "#546b81", "#b28a4d"


def font(n, bold=False):
    return ImageFont.truetype(FONT, n, index=int(bold))


def rgb(value):
    return tuple(int(value[pos:pos + 2], 16) / 255 for pos in (1, 3, 5))


def mesh(shape):
    points, faces = shape.tessellate(.14, .22)
    vertices, cells = vtk.vtkPoints(), vtk.vtkCellArray()
    for p in points:
        vertices.InsertNextPoint(p.x, p.y, p.z)
    for f in faces:
        cells.InsertNextCell(3)
        for j in f:
            cells.InsertCellPoint(j)
    data = vtk.vtkPolyData()
    data.SetPoints(vertices)
    data.SetPolys(cells)
    cleaned = vtk.vtkCleanPolyData()
    cleaned.SetInputData(data)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputConnection(cleaned.GetOutputPort())
    normals.AutoOrientNormalsOn()
    normals.ConsistencyOn()
    normals.SetFeatureAngle(42)
    normals.Update()
    return normals.GetOutput()


def box(corner, size):
    return cq.Solid.makeBox(*size, cq.Vector(*corner))


def parts_of(path):
    assembly = cq.Assembly.importStep(str(path))
    return {name: obj.obj.moved(obj.loc) for name, obj in assembly.objects.items()
            if obj.obj is not None}


def pieces_from(step, base_path):
    parts = parts_of(step)
    deck_keys = [name for name in parts if "deck" in name.lower()]
    if deck_keys:
        deck = parts.pop(deck_keys[0])
    else:
        deck = parts_of(base_path)["01_Deck_C1_100"]
    parts["Deck_ref_cut"] = deck.intersect(box((224, 12, -.2), (56.2, 196, 5.45)))
    return parts


def material(name, shape):
    n = name.lower()
    if "deck" in n:
        if not n.startswith("m3_"):
            return DECK, True
    if "nut" in n:
        return M3, False
    if n.startswith(("m2_", "m3_")) or any(w in n for w in ("bolt", "screw", "pin")):
        return FIXING, False
    if n.startswith("13b_") or any(w in n for w in ("bar", "cross")):
        return BAR, True
    if any(w in n for w in ("lever", "terminal", "plunger")):
        return LEVER, False
    if "switch" in n and not any(w in n for w in ("seat", "carrier", "mount", "bracket")):
        return SWITCH, True
    if any(w in n for w in ("flex", "leaf", "parallelogram", "return", "spring")):
        return FLEXURE, True
    return STOP, True


def render(pieces, size, focus, scale, direction):
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(*rgb(BG))
    renderer.SetAutomaticLightCreation(False)
    window = vtk.vtkRenderWindow()
    window.SetSize(*size)
    window.SetMultiSamples(8)
    window.OffScreenRenderingOn()
    window.AddRenderer(renderer)
    for geometry, color, edge in pieces:
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputData(geometry)
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        prop = actor.GetProperty()
        prop.SetColor(*rgb(color))
        prop.SetInterpolationToPhong()
        prop.SetAmbient(.25)
        prop.SetDiffuse(.75)
        prop.SetSpecular(.19 if not edge else .08)
        prop.SetSpecularPower(25)
        renderer.AddActor(actor)
        if edge:
            features = vtk.vtkFeatureEdges()
            features.SetInputData(geometry)
            features.BoundaryEdgesOff()
            features.ManifoldEdgesOff()
            features.NonManifoldEdgesOff()
            features.FeatureEdgesOn()
            features.SetFeatureAngle(45)
            features.ColoringOff()
            lines = vtk.vtkPolyDataMapper()
            lines.SetInputConnection(features.GetOutputPort())
            outline = vtk.vtkActor()
            outline.SetMapper(lines)
            outline.GetProperty().SetColor(*rgb("#3d5061"))
            outline.GetProperty().SetOpacity(.36)
            outline.GetProperty().SetLineWidth(1)
            renderer.AddActor(outline)

    focus = np.array(focus, dtype=float)
    camera = renderer.GetActiveCamera()
    camera.ParallelProjectionOn()
    camera.SetFocalPoint(*focus)
    camera.SetPosition(*(focus + np.array(direction) * 400))
    camera.SetViewUp(-1, 0, 0)
    camera.SetParallelScale(scale)
    renderer.ResetCameraClippingRange()
    for direction, strength in (([-.7, -.5, 1.1], .70), ([.8, .4, .5], .40), ([-.45, .3, .8], .20)):
        light = vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetPosition(*(focus + np.array(direction) * 380))
        light.SetFocalPoint(*focus)
        light.SetIntensity(strength)
        renderer.AddLight(light)

    window.Render()
    reader = vtk.vtkWindowToImageFilter()
    reader.SetInput(window)
    reader.ReadFrontBufferOff()
    reader.Update()
    pixels = vtk_to_numpy(reader.GetOutput().GetPointData().GetScalars())
    image = Image.fromarray(np.flipud(pixels.reshape(size[1], size[0], 3)))

    def project(xyz, _window=window):
        renderer.SetWorldPoint(*xyz, 1.)
        renderer.WorldToDisplay()
        x, y, _ = renderer.GetDisplayPoint()
        return (round(x), round(size[1] - y))

    return image, project


def callout(draw, point, tag, label, x, y, color, align="l", elbow=None):
    axis = (x + 17, y + 17) if align == "l" else (x - 17, y + 17)
    start = (axis[0], axis[1] + 20 if point[1] > y else axis[1] - 18)
    path = [start, elbow, point] if elbow is not None else [start, point]
    draw.line(path, width=8, fill=BG, joint="curve")
    draw.line(path, width=3, fill=color, joint="curve")
    draw.ellipse((point[0]-6, point[1]-6, point[0]+6, point[1]+6), fill=color, outline=BG, width=2)
    draw.ellipse((axis[0]-17, axis[1]-17, axis[0]+17, axis[1]+17), fill=color)
    draw.text(axis, tag, anchor="mm", fill="white", font=font(21, True))
    draw.text((x+47 if align == "l" else x-47, axis[1]), label, font=font(26, True),
              anchor="lm" if align == "l" else "rm", fill=INK)


def arrow(draw, a, b, color):
    draw.line((a, b), fill=color, width=5)
    dx, dy = (b[0]-a[0]), (b[1]-a[1])
    d = (dx*dx+dy*dy)**.5
    ux, uy = dx/d, dy/d
    draw.polygon([b, (b[0]-21*ux-9*uy, b[1]-21*uy+9*ux),
                  (b[0]-21*ux+9*uy, b[1]-21*uy-9*ux)], fill=color)


def point_plus(fn, offset, p):
    x, y = fn(p)
    return (x+offset[0], y+offset[1])


def write_image(step, base, output, debug=False):
    shapes = pieces_from(step, base)
    if debug:
        for name, shape in shapes.items():
            bb = shape.BoundingBox()
            print(name, *(round(x, 2) for x in [bb.xmin,bb.xmax,bb.ymin,bb.ymax,bb.zmin,bb.zmax]))
    solid = {name: mesh(shape) for name, shape in shapes.items()}
    pieces = [(solid[name], *material(name, shape)) for name, shape in shapes.items()]
    image = Image.new("RGB", PAGE, BG)
    p1, f1 = render(pieces, (1078,650), (273.5,110,16), 63, (.49,-.17,1.19))
    p2, f2 = render(pieces, (622,624), (279,176.5,13), 38, (-.26,-.24,1.13))
    offset1, offset2 = (64,220), (1234,228)
    image.paste(p1, offset1)
    image.paste(p2, offset2)
    draw = ImageDraw.Draw(image)
    draw.text((66,49), "SmartBin C1 100 mm", font=font(26, True), fill=MUTED)
    draw.text((64,92), "长直柄微动碰撞横杠安装图", font=font(53, True), fill=INK)
    draw.text((1854,120), "PETG 弹片回位", anchor="rm", font=font(34, True), fill=FLEXURE)
    draw.line((65,174,1855,174), fill=LINE, width=2)
    draw.text((65,197), "整组装好后", font=font(31, True), fill=INK)
    draw.text((1234,197), "右侧安装近景", font=font(31, True), fill=INK)
    draw.line((1185,205,1185,877), fill=LINE, width=2)
    draw.line((65,900,1855,900), fill=LINE, width=2)
    draw.text((65,927), "先用 M2 把长柄开关平放在支座上，再用原孔位从上往下装 M3。", font=font(29, True), fill=INK)
    draw.text((65,980), "按横杠时，先触发长柄，随后挡块承力。松手后，两侧 PETG 弹片把横杠推回。", font=font(26), fill=MUTED)
    draw.text((65,1038), "2.4 mm 为名义硬限位行程。触发螺钉位置按手上的开关调整。", font=font(25), fill=MUTED)
    draw.text((65,1125), "图示为松手位置。打印件取自装配 STEP，五金和微动外形以实物为准。", font=font(22), fill=MUTED)
    draw.text((1853,1125), "长直柄适配版", font=font(22, True), fill=MUTED, anchor="ra")
    first = lambda xyz: point_plus(f1, offset1, xyz)
    detail = lambda xyz: point_plus(f2, offset2, xyz)

    callout(draw,first((275,161,12.25)),"1","M3 固定底板",774,326,FIXING,elbow=(803,567))
    callout(draw,first((285.2,47.0,10.5)),"2","PETG 并排双弹片",465,437,FLEXURE)
    callout(draw,first((306.0,112,25.3)),"3","13B 横杠",429,824,BAR)
    callout(draw,first((288,200.8,19.51)),"4","M3 连接横杠",890,822,FIXING)
    callout(draw,detail((263.0,162.0,22.51)),"5","M2 固定开关",1258,276,SWITCH)
    callout(draw,detail((275.8,187.5,19.5)),"6","M3 调节螺钉",1810,295,M3,"r")
    callout(draw,detail((296.85,158.7,18.95)),"7","固定硬挡",1264,858,FLEXURE)
    draw.text((592,785),"车头",font=font(23,True),fill=BAR,anchor="mm")
    arrow(draw,(660,776),(658,818),BAR)
    if debug:
        for name, shape in shapes.items():
            if "deck" in name.lower():
                continue
            c = shape.Center()
            print(name, point_plus(f1,offset1,c.toTuple()), point_plus(f2,offset2,c.toTuple()))
        for key,p in {'rail':(308,111,25.3),'m3':(257,60,12.25),'both':(295.1,42,10.7),
                      'body':(267,165,21.3),'lever':(273.1,180,19.8),'tip':(275.2,187.5,19.6),
                      'nut':(278.8,187.5,21),'stop':(297,158.7,19),'flex':(285.2,184,10.55),
                      'link':(288,200.8,19.51)}.items():
            print(key,point_plus(f1,offset1,p),point_plus(f2,offset2,p))
    image = image.crop((32,23,1888,1178))
    image.thumbnail((1880,1100), Image.Resampling.LANCZOS)
    page=Image.new("RGB",(1880,1100),BG)
    page.paste(image,((1880-image.width)//2,(1100-image.height)//2))
    page.save(output,optimize=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("assembly", type=Path)
    cli.add_argument("--base", type=Path, default=BASE_STEP)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--debug", action="store_true")
    args = cli.parse_args()
    write_image(args.assembly, args.base, args.output, args.debug)
