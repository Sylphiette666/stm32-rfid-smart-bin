"""Render the installed C1 100 mm lower platform from the released STEP files."""
import argparse
from pathlib import Path
import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import vtk
from vtk.util.numpy_support import vtk_to_numpy

SOURCE = Path(__file__).resolve().parent.parent/'源设计'
SIZE = (1800, 1130)
SCENE = (1360, 865)
OFFSET = (215, 134)
BG = '#f5f8fa'
INK = '#193146'
MUTED = '#4c6475'
FONT = '/System/Library/Fonts/Hiragino Sans GB.ttc'
COLORS = {'01':'#a9bbcc','02':'#4e86ae','03':'#6476a6','04':'#845b96','05':'#a474af',
          '06':'#625ca5','07':'#625ca5','08':'#137e7b','09':'#d49a35','10':'#2a87a0',
          '12':'#bd7955','13':'#a95661','14':'#a95661','15':'#a95661','PCB':'#25805f'}
DATUMS = {
    'pcb':(86,117,28.6),'tray':(180,24,8.1),'buck':(214,183,12),'speaker':(255,120,48),
    'obstacle':(271,194,13.6),'bumper':(295,111,18),'guide':(276,165,15),
    'left':(96,12,-21),'right':(96,205,-22),'tracker':(182,139,-40),
    'caster':(251,102,-22),'h4':(238,116,-45),
    'pillar':(30,25,5),'J9':(67.5,75,28.6),'J5':(140,149,28.6),
}

def rgb(color):
    return tuple(int(color[i:i+2],16)/255 for i in (1,3,5))

def face_data(shape):
    vertices, triangles = shape.tessellate(.19,.21)
    points = vtk.vtkPoints()
    for p in vertices:
        points.InsertNextPoint(p.x,p.y,p.z)
    cells = vtk.vtkCellArray()
    for triangle in triangles:
        cells.InsertNextCell(3)
        for i in triangle:
            cells.InsertCellPoint(i)
    poly = vtk.vtkPolyData()
    poly.SetPoints(points)
    poly.SetPolys(cells)
    clean = vtk.vtkCleanPolyData()
    clean.SetInputData(poly)
    norms = vtk.vtkPolyDataNormals()
    norms.SetInputConnection(clean.GetOutputPort())
    norms.SetFeatureAngle(43)
    norms.SplittingOn()
    norms.ConsistencyOn()
    norms.AutoOrientNormalsOn()
    norms.Update()
    return norms.GetOutput()

def load_shapes(source):
    assembly = cq.Assembly.importStep(str(source/'C1_100_下平台及固定件.step'))
    board_model = cq.Assembly.importStep(str(source/'C1_100_PCB与下平台装配示意.step'))
    shapes = {name: node.obj.moved(node.loc) for name,node in assembly.objects.items() if node.obj is not None}
    board = board_model.objects['PCB_100x100_mounting_reference']
    shapes['PCB'] = board.obj.moved(board.loc)
    assert len(shapes)==16
    return {name:face_data(shape) for name,shape in shapes.items()}

def render(actors, side):
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(*rgb(BG))
    renderer.SetAutomaticLightCreation(False)
    window = vtk.vtkRenderWindow()
    window.SetSize(*SCENE)
    window.SetMultiSamples(8)
    window.OffScreenRenderingOn()
    window.AddRenderer(renderer)
    for name, poly in actors.items():
        # The underside view exposes the installed bottom fittings and the through holes.
        if side=='lower' and name=='PCB':
            continue
        code = name if name=='PCB' else name[:2]
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputData(poly)
        model = vtk.vtkActor()
        model.SetMapper(mapper)
        prop = model.GetProperty()
        prop.SetColor(*rgb(COLORS[code]))
        prop.SetInterpolationToPhong()
        prop.SetAmbient(.29)
        prop.SetDiffuse(.77)
        prop.SetSpecular(.11)
        prop.SetSpecularPower(31)
        renderer.AddActor(model)

        edges = vtk.vtkFeatureEdges()
        edges.SetInputData(poly)
        edges.BoundaryEdgesOff()
        edges.FeatureEdgesOn()
        edges.ManifoldEdgesOff()
        edges.NonManifoldEdgesOff()
        edges.SetFeatureAngle(52 if code=='01' else 43)
        edges.ColoringOff()
        edge_mapper = vtk.vtkPolyDataMapper()
        edge_mapper.SetInputConnection(edges.GetOutputPort())
        edge_actor = vtk.vtkActor()
        edge_actor.SetMapper(edge_mapper)
        edge_actor.GetProperty().SetColor(*rgb('#354f61' if code=='01' else '#284958'))
        edge_actor.GetProperty().SetOpacity(.36)
        edge_actor.GetProperty().SetLineWidth(1.1)
        renderer.AddActor(edge_actor)

    camera = renderer.GetActiveCamera()
    camera.ParallelProjectionOn()
    focus = np.array([148,110,4 if side=='upper' else -8])
    direction = np.array([-.33,-.64,1.2] if side=='upper' else [.43,.64,-1.22])
    camera.SetFocalPoint(*focus)
    camera.SetPosition(*(focus+direction*420))
    camera.SetViewUp(0,0,1 if side=='upper' else -1)
    camera.SetParallelScale(163 if side=='upper' else 167)
    renderer.ResetCameraClippingRange()
    for vector, energy in (([-.6,-.75,1.2],.87), ([.6,.5,-.7],.35), ([.8,.35,.9],.19)):
        pos = np.array(vector)
        if side=='lower':
            pos[2] *= -1
            pos[1] *= -1
        light=vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetPositional(False)
        light.SetPosition(*(focus+pos*500))
        light.SetFocalPoint(*focus)
        light.SetIntensity(energy)
        renderer.AddLight(light)
    window.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.ReadFrontBufferOff()
    grab.Update()
    arr = vtk_to_numpy(grab.GetOutput().GetPointData().GetScalars())
    result = Image.fromarray(np.flipud(arr.reshape(SCENE[1],SCENE[0],3)))

    def project(world):
        renderer.SetWorldPoint(*world,1)
        renderer.WorldToDisplay()
        x,y,_ = renderer.GetDisplayPoint()
        return (round(x+OFFSET[0]),round(SCENE[1]-y+OFFSET[1]))
    points = {key:project(world) for key,world in DATUMS.items()}
    compass = [project((0,0,0)),project((50,0,0))]
    return result, points, np.subtract(compass[1],compass[0])

def typeface(n, bold=False):
    return ImageFont.truetype(FONT,n,index=int(bold))

def write_image(side, actors, output, debug):
    image = Image.new('RGB',SIZE,BG)
    scene, points, front = render(actors,side)
    image.paste(scene,OFFSET)
    d = ImageDraw.Draw(image)
    d.text((62,48),'SmartBin C1  100 mm',fill=MUTED,font=typeface(25,bold=True))
    title = '底板上面安装位置' if side=='upper' else '底板下面安装位置'
    d.text((60,88),title,fill=INK,font=typeface(54,bold=True))
    d.line((62,167,1738,167),fill='#d4e0e7',width=2)
    if debug:
        for key,(x,y) in points.items():
            d.ellipse((x-6,y-6,x+6,y+6),fill='#eb4367')
            d.text((x+9,y-12),key+' '+str((x,y)),fill='#25152c',font=typeface(23))
        print(side,points,tuple(front))
        image.save(output/(side+'-debug.png'))
        return
    if side=='upper':
        labels = [
            ('pcb','PCB','100 × 100 mm PCB','四柱孔距 88 × 88 mm','left',466),
            ('pillar','01','上平台长柱孔','沿用四个角孔','left',824),
            ('obstacle','12','12 前避障支架','探头窗口朝车头','right',239),
            ('buck','03','03 5 V 降压支座','调压螺钉朝上','right',346),
            ('speaker','04','04 喇叭面板','声面朝车外','right',459),
            ('bumper','13','13 碰撞横杠','两端装入 14／15 导向座','right',576),
            ('tray','02','02 电池托盘','出线口朝车头','right',791),
        ]
        note='PCB 螺钉从板面向下穿过四根柱，底面加平垫和 M3 锁母。'
        foot='板面用绝缘垫圈，四角可试配 M3×35。用 J5、J9 的位置核对 PCB 朝向。'
        for ref, dx, dy in [('J9',15,-27),('J5',-53,-34)]:
            x,y=points[ref]
            d.ellipse((x-4,y-4,x+4,y+4),fill='#e7f3df')
            d.text((x+dx,y+dy),ref,fill='#e7f3df',font=typeface(21,bold=True))
    else:
        labels = [
            ('left','06','06 左电机座','按车体左右装配','left',310),
            ('right','07','07 右电机座','轮侧薄边朝外','left',712),
            ('tracker','10','10 循迹横梁','对准 59.5 mm 孔距','right',455),
            ('h4','09','09 H4 调平垫块','夹在宽座与金属轮片间','right',580),
            ('caster','08','08 万向轮宽座','上法兰贴底板下面','right',776),
        ]
        note='万向轮用两枚 M3 从上往下穿，孔距 40 mm。H3、H4、H5 按高度选一片。'
        foot='循迹探头需要降低时，两端各加一片 0.8 mm 垫片。'
    for key,code,label,hint,side_col,y in labels:
        anchor_x,anchor_y=points[key]
        color='#607c94' if code=='01' else COLORS[code]
        tx = 65 if side_col=='left' else 1409
        px = (390 if key=='pcb' else 335) if side_col=='left' else 1390
        elbow = px+43 if side_col=='left' else px-35
        d.line([(px,y+3),(elbow,y+3),(anchor_x,anchor_y)],fill=BG,width=11,joint='curve')
        d.line([(px,y+3),(elbow,y+3),(anchor_x,anchor_y)],fill=color,width=4,joint='curve')
        d.ellipse((anchor_x-8,anchor_y-8,anchor_x+8,anchor_y+8),fill=color,outline=BG,width=3)
        d.text((tx,y-17),label,fill=INK,font=typeface(32,bold=True))
        d.text((tx,y+33),hint,fill=MUTED,font=typeface(23))
    d.line((62,977,1738,977),fill='#d4e0e7',width=2)
    d.text((63,1000),note,fill=INK,font=typeface(27,bold=True))
    d.text((63,1052),foot,fill=MUTED,font=typeface(24))
    origin=np.array([1522,1029 if side=='lower' else 1056],dtype=float)
    vec=front/np.linalg.norm(front)
    end=origin+133*vec
    normal=np.array([-vec[1],vec[0]])
    d.line([tuple(origin),tuple(end-5*vec)],fill='#a9553b',width=5)
    d.polygon([tuple(end),tuple(end-23*vec+9*normal),tuple(end-23*vec-9*normal)],fill='#a9553b')
    d.text((1433,1022),'车头',fill='#a9553b',font=typeface(28,bold=True))
    image.save(output/(side+'.png'),optimize=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,default=SOURCE)
    parser.add_argument('--output',type=Path,default=Path(__file__).parent)
    parser.add_argument('--debug',action='store_true')
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    models=load_shapes(args.source)
    for side in ('upper','lower'):
        write_image(side,models,args.output,args.debug)
