"""Draw the installed SmartBin C1 bumper's left guide base and hardware."""
import argparse
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import vtk
from vtk.util.numpy_support import vtk_to_numpy

BG = "#f5f8fa"
INK = "#193146"
MUTED = "#4c6475"
BASE = "#a9bbcc"
GUIDE = "#a95661"
STEEL = "#546876"
BRASS = "#b3944c"
ACCENT = "#325d78"
RULE = "#d4e0e7"
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"

def font(n, strong=False):
    return ImageFont.truetype(FONT, n, index=int(strong))

def rgb(color):
    return tuple(int(color[i:i+2], 16) / 255 for i in (1, 3, 5))

def cylinder(x, y, z, radius, length, axis=(0, 0, 1)):
    return cq.Solid.makeCylinder(radius, length, (x, y, z), axis)

def hexnut(x, y, z, height, color):
    across_flats = 5.5
    r = across_flats / (3**.5)
    vertices = [
        (x + r * np.cos(a), y + r * np.sin(a))
        for a in np.radians(np.arange(30, 390, 60))
    ]
    blank = cq.Workplane("XY", origin=(0, 0, z)).polyline(vertices).close().extrude(height).val()
    return blank.cut(cylinder(x, y, z-.1, 1.32, height+.2)), color

def screw(x, y, head_at, tip_at):
    direction = 1 if tip_at > head_at else -1
    stem = cylinder(x, y, head_at, 1.48, abs(tip_at-head_at), (0,0,direction))
    head = cylinder(x, y, head_at, 2.67, 2.02, (0,0,-direction))
    # Shallow recess outlines the accessible head without implying a drive standard.
    socket = cylinder(x, y, head_at-2.03*direction, 1.08, .65, (0,0,direction))
    return [(stem, STEEL), (head.cut(socket), STEEL)]

def mesh(shape):
    vertices, faces = shape.tessellate(.09, .21)
    points = vtk.vtkPoints()
    cells = vtk.vtkCellArray()
    for v in vertices:
        points.InsertNextPoint(*v.toTuple())
    for a,b,c in faces:
        cells.InsertNextCell(3)
        for idx in (a,b,c):
            cells.InsertCellPoint(idx)
    poly = vtk.vtkPolyData()
    poly.SetPoints(points)
    poly.SetPolys(cells)
    clean = vtk.vtkCleanPolyData()
    clean.SetInputData(poly)
    normal = vtk.vtkPolyDataNormals()
    normal.SetInputConnection(clean.GetOutputPort())
    normal.SetFeatureAngle(45)
    normal.ConsistencyOn()
    normal.AutoOrientNormalsOn()
    normal.Update()
    return normal.GetOutput()

def render(objects, size, centre, camera_side, scale):
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(*rgb(BG))
    renderer.SetAutomaticLightCreation(False)
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetMultiSamples(8)
    window.SetSize(*size)
    window.AddRenderer(renderer)
    for shape, color in objects:
        poly = mesh(shape)
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputData(poly)
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        p = actor.GetProperty()
        p.SetColor(*rgb(color))
        p.SetAmbient(.38)
        p.SetDiffuse(.72)
        p.SetSpecular(.18)
        p.SetSpecularPower(28)
        renderer.AddActor(actor)
        edges = vtk.vtkFeatureEdges()
        edges.SetInputData(poly)
        edges.FeatureEdgesOn()
        edges.BoundaryEdgesOff()
        edges.ManifoldEdgesOff()
        edges.NonManifoldEdgesOff()
        edges.ColoringOff()
        edges.SetFeatureAngle(43)
        edge_mapper = vtk.vtkPolyDataMapper()
        edge_mapper.SetInputConnection(edges.GetOutputPort())
        edge = vtk.vtkActor()
        edge.SetMapper(edge_mapper)
        edge.GetProperty().SetColor(*rgb("#3e5362"))
        edge.GetProperty().SetOpacity(.30)
        renderer.AddActor(edge)
    camera = renderer.GetActiveCamera()
    centre = np.array(centre)
    camera.SetFocalPoint(*centre)
    camera.SetPosition(*(centre + 140 * np.array(camera_side)))
    camera.SetViewUp(0, 0, 1)
    camera.ParallelProjectionOn()
    camera.SetParallelScale(scale)
    renderer.ResetCameraClippingRange()
    for vector, strength in (((-.8,-1.,1.5),.75), ((.7,-.1,1.3),.3), ((0.,-.2,-1.),.20)):
        light = vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetPositional(False)
        light.SetPosition(*(centre + 150*np.array(vector)))
        light.SetFocalPoint(*centre)
        light.SetIntensity(strength)
        renderer.AddLight(light)
    window.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.ReadFrontBufferOff()
    grab.Update()
    pix = vtk_to_numpy(grab.GetOutput().GetPointData().GetScalars())
    image = Image.fromarray(np.flipud(pix.reshape(size[1],size[0],3)))
    def project(world):
        assert window.GetSize() == size
        renderer.SetWorldPoint(*world,1)
        renderer.WorldToDisplay()
        x,y,_ = renderer.GetDisplayPoint()
        return np.array((x,size[1]-y))
    return image, project

def polyline(draw, points, color=ACCENT, width=3):
    line = [tuple(p) for p in points]
    draw.line(line, fill=BG, width=width+5, joint="curve")
    draw.line(line, fill=color, width=width, joint="curve")
    x, y = line[-1]
    radius = 5
    draw.ellipse((x-radius,y-radius,x+radius,y+radius), fill=color, outline=BG, width=1)

def arrow(draw, start, end, color=ACCENT):
    start, end = np.array(start), np.array(end)
    delta = (end-start) / np.linalg.norm(end-start)
    perpendicular = np.array([-delta[1],delta[0]])
    draw.line((tuple(start),tuple(end-8*delta)), fill=BG,width=10)
    draw.line((tuple(start),tuple(end-8*delta)), fill=color,width=5)
    draw.polygon((tuple(end),tuple(end-18*delta+8*perpendicular),
                  tuple(end-18*delta-8*perpendicular)),fill=color)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step",type=Path,help="Final C1_100 lower-platform and mounts STEP")
    parser.add_argument("--output",type=Path,default=Path(__file__).with_name("fixed_mount.png"))
    parser.add_argument("--debug",action="store_true")
    args = parser.parse_args()
    cad = cq.Assembly.importStep(str(args.step))
    full_mount = cad.objects["14_Front_Bumper_Left"].toCompound()
    full_deck = cad.objects["01_Deck_C1_100"].toCompound()
    deck_crop = cq.Solid.makeBox(43,14,5.4,(243,56,-.2))
    cut = cq.Solid.makeBox(43,12,26,(243,60,-6))
    mount_cut = full_mount.intersect(cut)
    deck_cut = full_deck.intersect(deck_crop).intersect(cut)
    assert mount_cut.Volume()>120 and deck_cut.Volume()>1000
    rear = screw(257,60,8.30,-5.2)
    crosscut = [
        (deck_cut,BASE), (mount_cut,GUIDE), *rear,
        *screw(275,60,-.02,10.35), hexnut(275,60,7.83,2.45,BRASS),
        hexnut(257,60,-4.72,3.7,STEEL),
        (cylinder(257,60,-.96,3,.96).cut(cylinder(257,60,-1,1.65,1.2)),STEEL),
        (cylinder(262.5,60,14,1.47,23.3,(1,0,0)),STEEL),
    ]
    main_scene, project = render(crosscut,(1160,650),(264,60,7),(0.17,-1.,.39),17.6)
    inset_scene, inset_project = render(
        [(full_mount,GUIDE),hexnut(275,47.9,8.0,2.45,BRASS)],
        (576,475),(265,54,10.2),(.59,-1.,.39),15.8,
    )

    canvas = Image.new("RGB",(1880,1040),BG)
    main_origin = np.array((53,228))
    inset_origin = np.array((1242,292))
    canvas.paste(main_scene,tuple(main_origin))
    canvas.paste(inset_scene,tuple(inset_origin))
    draw = ImageDraw.Draw(canvas)
    draw.text((60,46),"SmartBin C1  100 mm",fill=MUTED,font=font(25,True))
    draw.text((59,86),"碰撞横杠导向座固定详图",fill=INK,font=font(53,True))
    draw.line((62,166,1817,166),fill=RULE,width=2)
    draw.line((1214,199,1214,879),fill=RULE,width=2)
    draw.text((61,198),"左导向座剖开  ·  右座同样固定",fill=INK,font=font(28,True))
    draw.text((1247,198),"侧向滑入螺母",fill=INK,font=font(28,True))
    draw.text((1247,246),"固定前，先把 M3 螺母滑进座内。",fill=MUTED,font=font(24))

    def point(xyz):
        return project(xyz)+main_origin
    def mini(xyz):
        return inset_project(xyz)+inset_origin

    rear_head = point((257,60,10.32))
    rear_nut = point((257,60,-3.05))
    front_head = point((275,60,-2.04))
    front_nut = point((275,60,9.15))
    rod = point((278.5,60,14))
    deck = point((244.5,60,2.5))
    draw.text((62,292),"后孔 M3",fill=INK,font=font(27,True))
    draw.text((62,336),"从底板上方穿入",fill=MUTED,font=font(23))
    polyline(draw,[(257,324),(310,324),rear_head])
    draw.text((62,744),"底面平垫与锁母",fill=INK,font=font(26,True))
    polyline(draw,[(304,756),(352,756),rear_nut])
    draw.text((822,295),"3 mm 光杆",fill=INK,font=font(27,True))
    polyline(draw,[(817,313),(762,313),rod])
    draw.text((952,532),"内嵌 M3 螺母",fill=INK,font=font(26,True))
    polyline(draw,[(938,548),(900,548),front_nut],color=BRASS)
    draw.text((887,737),"前孔 M3",fill=INK,font=font(27,True))
    draw.text((887,778),"从底板下方穿入",fill=MUTED,font=font(23))
    polyline(draw,[(879,747),(826,747),front_head])
    draw.text((59,585),"底板局部",fill=MUTED,font=font(24))
    polyline(draw,[(190,602),(218,602),deck],color="#6d879b")
    arrow(draw,(527,286),(646,286))
    draw.text((460,268),"车头",fill=ACCENT,font=font(22,True))

    arrow(draw,mini((275,51.6,9.3)),mini((275,57.2,9.3)),BRASS)
    draw.text((1250,758),"螺钉端部停在导杆孔下方，",fill=INK,font=font(24,True))
    draw.text((1250,801),"锁紧后检查横杠能自由滑动。",fill=MUTED,font=font(24))
    draw.line((62,921,1817,921),fill=RULE,width=2)
    draw.text((63,948),"每侧 2 枚 M3 固定螺钉。前孔在靠横杠的一侧。",fill=INK,font=font(25))
    draw.text((63,991),"底板和导向座取自最终 STEP，五金按安装关系示意。",fill=MUTED,font=font(22))
    if args.debug:
        for label,p in [("rear_head",rear_head),("rear_nut",rear_nut),("front_head",front_head),
                        ("front_nut",front_nut),("rod",rod),("deck",deck)]:
            x,y=p
            draw.ellipse((x-8,y-8,x+8,y+8),fill="#ff25ab")
            draw.text((x+8,y-10),label,fill=INK,font=font(19))
            print(label,p)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    canvas.save(args.output,optimize=True)

if __name__ == "__main__":
    main()
