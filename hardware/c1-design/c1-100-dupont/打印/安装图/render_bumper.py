"""Draw installed C1 bumper geometry from STEP with representative hardware."""
import argparse
from pathlib import Path
import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import vtk
from vtk.util.numpy_support import vtk_to_numpy

BG, INK, MUTED = '#f5f8fa', '#193146', '#4c6475'
DECK, BAR, GUIDE = '#a9bbcc', '#a95661', '#925668'
STEEL, SPRING, GOLD, SWITCH = '#607c91', '#76919e', '#c59449', '#495e71'
SIZE, SCENE, OFFSET = (1880,1130), (1500,805), (190,145)
FONT = '/System/Library/Fonts/Hiragino Sans GB.ttc'

def vec(x,y,z):
    return cq.Vector(float(x),float(y),float(z))

def tube(x0,x1,y,z,r):
    return cq.Solid.makeCylinder(r,x1-x0,vec(x0,y,z),vec(1,0,0))

def shaft_z(x,y,z0,z1,r):
    return cq.Solid.makeCylinder(r,z1-z0,vec(x,y,z0))

def box(x,y,z,l,w,h):
    return cq.Solid.makeBox(l,w,h,vec(x,y,z))

def hex_x(x,y,z,depth,r):
    workplane=cq.Plane(origin=vec(x,y,z),xDir=vec(0,1,0),normal=vec(1,0,0))
    return cq.Workplane(workplane).polygon(6,2*r).extrude(depth).val()

def hex_z(x,y,z,depth,r):
    return cq.Workplane('XY',origin=(x,y,z)).polygon(6,2*r).extrude(depth).val()

def cap(x,y,z):
    return tube(x,x+2.9,y,z,2.63).cut(hex_x(x+1.75,y,z,1.2,1.38))

def face_data(shape):
    points, tris = shape.tessellate(.11,.21)
    vertices=vtk.vtkPoints()
    for point in points:
        vertices.InsertNextPoint(point.x,point.y,point.z)
    cells=vtk.vtkCellArray()
    for tri in tris:
        cells.InsertNextCell(3)
        for index in tri:
            cells.InsertCellPoint(index)
    data=vtk.vtkPolyData()
    data.SetPoints(vertices)
    data.SetPolys(cells)
    clean=vtk.vtkCleanPolyData()
    clean.SetInputData(data)
    normals=vtk.vtkPolyDataNormals()
    normals.SetInputConnection(clean.GetOutputPort())
    normals.SetFeatureAngle(43)
    normals.SplittingOn()
    normals.ConsistencyOn()
    normals.AutoOrientNormalsOn()
    normals.Update()
    return normals.GetOutput()

def spring(y):
    vertices=vtk.vtkPoints()
    count=370
    for frac in np.linspace(0,1,count):
        a=2*np.pi*5.5*frac
        vertices.InsertNextPoint(277.67+5.25*frac,y+3.1*np.cos(a),14+3.1*np.sin(a))
    lines=vtk.vtkCellArray()
    lines.InsertNextCell(count)
    for i in range(count):
        lines.InsertCellPoint(i)
    poly=vtk.vtkPolyData()
    poly.SetPoints(vertices)
    poly.SetLines(lines)
    coil=vtk.vtkTubeFilter()
    coil.SetInputData(poly)
    coil.SetRadius(.35)
    coil.SetNumberOfSides(12)
    coil.CappingOn()
    coil.Update()
    return coil.GetOutput()

def lever(y):
    # A representative formed lever. Its contact face crosses the screw axis.
    pts=[(269.8,16.4),(271.3,16.2),(272.8,17.9),(273.4,17.6),(271.65,15.75),(269.8,15.94)]
    wire=[vec(x,y-1.65,z) for x,z in pts]
    return cq.Solid.extrudeLinear(cq.Wire.makePolygon(wire,close=True),[],vec(0,3.3,0))

def model(step):
    assembly=cq.Assembly.importStep(str(step))
    source={k:node.obj.moved(node.loc) for k,node in assembly.objects.items() if node.obj is not None}
    deck=source['01_Deck_C1_100'].intersect(box(233,36,-.1,48,151,5.15))
    assert deck.Volume()>20000 and deck.BoundingBox().xlen<49
    pieces=[(deck,DECK,True),(source['13_Front_Bumper_Bar'],BAR,True),
            (source['14_Front_Bumper_Left'],GUIDE,True),(source['15_Front_Bumper_Right'],GUIDE,True)]
    coils=[]
    for y,t in [(60,48.8),(161,172.2)]:
        pieces.extend([
            (tube(262.4,289,y,14,1.5),STEEL,False),
            (cap(288.9,y,14),STEEL,False),
            (hex_x(264.75,y,14,2.72,3.08).cut(tube(264.63,267.52,y,14,1.33)),GOLD,False),
            (tube(274.05,289,t,17.2,1.5),STEEL,False),
            (cap(288.9,t,17.2),STEEL,False),
        ])
        coils.append((spring(y),SPRING,False))

        # Rear screw enters from top; front screw ends at the nut captured below the guide bore.
        pieces.extend([
            (shaft_z(257,y,-3.3,8.33,1.5),STEEL,False),
            (shaft_z(257,y,8.32,10,2.55),STEEL,False),
            (hex_z(257,y,-2.72,2.35,3.03),GOLD,False),
            (shaft_z(275,y,-1.74,10.82,1.5),STEEL,False),
            (shaft_z(275,y,-1.96,-.02,2.58),STEEL,False),
            (hex_z(275,y,8.31,2.46,3.02),GOLD,False),
        ])
        switch=box(253.35,t-3.09,14.2,17.4,6.18,5.85)
        for x in (257.0,266.5):
            switch=switch.cut(shaft_z(x,t,13.95,20.22,1.05))
            pieces.extend([
                (shaft_z(x,t,10.8,20.2,.95),STEEL,False),
                (shaft_z(x,t,20.06,21.03,1.66),STEEL,False),
            ])
        pieces.append((switch,SWITCH,True))
        pieces.append((lever(t),STEEL,False))
    return [(face_data(shp),color,edge) for shp,color,edge in pieces]+coils

def rgb(value):
    return tuple(int(value[n:n+2],16)/255 for n in (1,3,5))

def render(pieces, debug):
    screen = vtk.vtkRenderer()
    screen.SetBackground(*rgb(BG))
    screen.SetAutomaticLightCreation(False)
    win=vtk.vtkRenderWindow()
    win.SetSize(*SCENE)
    win.SetMultiSamples(8)
    win.OffScreenRenderingOn()
    win.AddRenderer(screen)
    for poly,color,edge in pieces:
        mapper=vtk.vtkPolyDataMapper()
        mapper.SetInputData(poly)
        actor=vtk.vtkActor()
        actor.SetMapper(mapper)
        prop=actor.GetProperty()
        prop.SetColor(*rgb(color))
        prop.SetInterpolationToPhong()
        prop.SetAmbient(.26)
        prop.SetDiffuse(.79)
        prop.SetSpecular(.21 if not edge else .10)
        prop.SetSpecularPower(24)
        screen.AddActor(actor)
        if edge:
            features=vtk.vtkFeatureEdges()
            features.SetInputData(poly)
            features.BoundaryEdgesOff()
            features.ManifoldEdgesOff()
            features.NonManifoldEdgesOff()
            features.FeatureEdgesOn()
            features.SetFeatureAngle(44)
            features.ColoringOff()
            outline_map=vtk.vtkPolyDataMapper()
            outline_map.SetInputConnection(features.GetOutputPort())
            outline=vtk.vtkActor()
            outline.SetMapper(outline_map)
            prop=outline.GetProperty()
            prop.SetColor(*rgb('#415367'))
            prop.SetOpacity(.40)
            prop.SetLineWidth(1.07)
            screen.AddActor(outline)

    cam=screen.GetActiveCamera()
    cam.ParallelProjectionOn()
    focus=np.array([267,111.5,8])
    cam.SetFocalPoint(*focus)
    cam.SetPosition(*(focus+np.array([.56,-.15,1.0])*480))
    cam.SetViewUp(-1,0,0)
    cam.SetParallelScale(48)
    screen.ResetCameraClippingRange()
    for direction,strength in (([-.7,-.4,1.1],.78), ([.8,.4,.5],.38), ([-.45,.4,.7],.17)):
        light=vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetPosition(*(focus+np.array(direction)*420))
        light.SetFocalPoint(*focus)
        light.SetIntensity(strength)
        screen.AddLight(light)
    def frame(size):
        win.Render()
        reader=vtk.vtkWindowToImageFilter()
        reader.SetInput(win)
        reader.ReadFrontBufferOff()
        reader.Update()
        arr=vtk_to_numpy(reader.GetOutput().GetPointData().GetScalars())
        return Image.fromarray(np.flipud(arr.reshape(size[1],size[0],3)))
    canvas=Image.new('RGB',SIZE,BG)
    canvas.paste(frame(SCENE),OFFSET)
    d=ImageDraw.Draw(canvas)
    d.text((64,52),'SmartBin C1  100 mm',font=font(27,True),fill=MUTED)
    d.text((62,99),'车头碰撞横杠装好后',font=font(54,True),fill=INK)
    d.line((64,177,1815,177),fill='#d4e0e7',width=2)
    def point(pos):
        screen.SetWorldPoint(*pos,1)
        screen.WorldToDisplay()
        x,y,_=screen.GetDisplayPoint()
        return (round(x+OFFSET[0]), round(SCENE[1]-y+OFFSET[1]))

    datums={'spri':(280.5,60,17.3),'ret':(266.4,161,16.75),'switch':(261.0,48.8,20.07),
            'pins':(296.75,161,14.0),'lever':(273,172.2,17.87),'trigger':(296.75,48.8,17.2),
            'stop':(281.0,167.5,16.4),'bar':(291,117,22.0),'base':(257,60,10.0)}
    if debug:
        for key,xyz in datums.items():
            x,y=point(xyz)
            d.ellipse((x-6,y-6,x+6,y+6),fill='#d91e50')
            d.text((x+8,y-12),key+' '+str((x,y)),font=font(23),fill=INK)
        print({key:point(xyz) for key,xyz in datums.items()})
        return canvas

    notes=[
        ('switch','微动开关 ×2','每侧两颗小螺钉',SWITCH,65,225,(311,265),(377,312)),
        ('base','后固定 M3 螺钉','每侧一颗从上往下穿',STEEL,514,211,(574,306),(574,362)),
        ('spri','回位压簧 ×2','套在光杆上',STEEL,672,533,(649,568),(601,568)),
        ('ret','回程锁母 ×2','装在导向座的车尾侧',GOLD,1255,221,(1354,313),(1334,402)),
        ('stop','固定硬挡','限制横杠继续后移',GUIDE,1569,548,(1554,595),(1524,614)),
        ('trigger','M3 触发螺钉 ×2','沉在外侧两孔，尾端按微动',BAR,63,802,(360,820),(395,785)),
        ('pins','3 mm 光杆 ×2','头部沉在内侧两孔',STEEL,1470,836,(1455,854),(1409,854)),
    ]
    for key,title,subtitle,color,tx,ty,edge,elbow in notes:
        x,y=point(datums[key])
        d.line((edge,elbow,(x,y)),fill=BG,width=10,joint='curve')
        d.line((edge,elbow,(x,y)),fill=color,width=4,joint='curve')
        d.ellipse((x-8,y-8,x+8,y+8),fill=color,outline=BG,width=3)
        d.text((tx,ty),title,font=font(31,True),fill=INK)
        d.text((tx,ty+47),subtitle,font=font(23),fill=MUTED)
    bx,by=point(datums['bar'])
    d.text((bx,by+1),'13 碰撞横杠',font=font(27,True),fill='#fff3f1',anchor='mm')
    # Looking into the four recesses shows the heads hidden in the oblique view.
    front=(840,101)
    win.SetSize(*front)
    cam.SetFocalPoint(293,111.5,14.5)
    cam.SetPosition(672,111.5,14.5)
    cam.SetViewUp(0,0,1)
    cam.SetParallelScale(9.25)
    screen.ResetCameraClippingRange()
    canvas.paste(frame(front),(520,812))
    d.text((940,925),'从车头正面看四颗螺钉头',anchor='mm',font=font(23),fill=MUTED)
    d.line((63,946,1817,946),fill='#d4e0e7',width=2)
    d.text((64,978),'图示为松手位置。按下时横杠向车尾滑动，先触发微动，再碰硬挡。',font=font(29,True),fill=INK)
    d.text((64,1032),'微动开关、弹簧及螺钉外形为示意。按实物试配安装孔、伸出量和行程。',font=font(25),fill=MUTED)
    d.text((1565,979),'车头',font=font(31,True),fill='#a9553b')
    d.line((1695,975,1695,1045),fill='#a9553b',width=6)
    d.polygon(((1695,1067),(1681,1041),(1709,1041)),fill='#a9553b')
    return canvas

def font(size,bold=False):
    return ImageFont.truetype(FONT,size,index=int(bold))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--debug',action='store_true')
    args=parser.parse_args()
    image=render(model(args.step),args.debug)
    image.save(args.output,optimize=True)
