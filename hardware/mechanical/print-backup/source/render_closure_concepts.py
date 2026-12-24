"""Illustrate two proposed reusable module clamps, not manufacturing models.

The generic example deliberately has no final module dimensions or fit claim.
Only PNGs are exported; the user chooses a closure before detailed holder CAD.
"""
from pathlib import Path
import math,json
import cadquery as cq
import vtk
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'stable-20261031/closure-proposals'
OUT.mkdir(parents=True,exist_ok=True)
FONT='C:/Windows/Fonts/msyh.ttc'
COL={'base':'#c5cbd0','frame':'#e8a046','pcb':'#397a62','chip':'#2b333b',
     'lock':'#397cba','metal':'#8998a5','pin':'#d6ad46','socket':'#3e4854'}

def box(x,y,z,a,b,c):
    return cq.Workplane('XY').box(a,b,c,centered=False).translate((x,y,z)).val()
def cylinder(x,y,z,r,h,axis=(0,0,1)):
    return cq.Solid.makeCylinder(r,h,cq.Vector(x,y,z),cq.Vector(*axis))
def hexagon(x,y,z,d,h):
    return cq.Workplane('XY').polygon(6,d).extrude(h).translate((x,y,z)).val()
def lid_shape(kind):
    outer=box(-22,-15,22,44,30,3)
    outer=outer.cut(box(-18,-11,21,36,22,5))
    outer=outer.fuse(box(-7,-18,22,14,6,3))
    ear=cylinder(-6,-17.5,24,3,12,(1,0,0)).cut(cylinder(-7,-17.5,24,1.65,14,(1,0,0)))
    outer=outer.fuse(ear)
    tab=box(-5,14,22,10,7,3)
    if kind=='B':
        tab=tab.cut(cylinder(0,18,21,1.9,5)).cut(box(-1.9,18,21,3.8,5,5))
    return outer.fuse(tab).clean()

def assemble(kind,opened):
    shapes=[]
    floor=box(-30,-25,0,60,59,3)
    for x in [-25,25]:
        for y in [-20,20]:
            floor=floor.cut(cylinder(x,y,-1,1.7,5))
    shapes.append((floor,COL['base']))
    # Board-edge seats, with the pin rows and wire sockets left open below.
    for x in [-18,18]:
        for y in [-11.5,11.5]:
            shapes.append((box(x-2,y-1.5,3,4,3,17),COL['base']))
    for x in [-10,10]:
        shapes.append((box(x-3,-20,3,6,5,21),COL['base']))
        ear=cylinder(x-3,-17.5,24,3,6,(1,0,0)).cut(cylinder(x-4,-17.5,24,1.65,8,(1,0,0)))
        shapes.append((ear,COL['base']))
    shapes.append((cylinder(-17,-17.5,24,1.5,34,(1,0,0)),COL['metal']))
    shapes.append((cylinder(-18.5,-17.5,24,2.6,1.5,(1,0,0)),COL['metal']))
    pcb=box(-20,-13,20,40,26,2)
    shapes.append((pcb,COL['pcb']))
    shapes.append((box(-6,-5,22,12,10,3),COL['chip']))
    for y in [-9,9]:
        shapes.append((box(-15,y-1.2,18,30,2.4,2),COL['socket']))
        shapes.append((box(-15,y-1.7,5,30,3.4,6),COL['socket']))
        for x in [-14,-10,-6,-2,2,6,10,14]:
            shapes.append((box(x-.35,y-.35,11,.7,.7,9),COL['pin']))
    lid=lid_shape(kind)
    if opened:lid=lid.rotate((-40,-17.5,24),(40,-17.5,24),102)
    shapes.append((lid,COL['frame']))
    if kind=='A':
        shapes.append((box(-4,21,3,8,8,22),COL['base']))
        keeper=box(-3.5,17,25.2,7,16,3).cut(cylinder(0,25,24,1.65,6))
        if opened:keeper=keeper.rotate((0,25,0),(0,25,1),90)
        shapes.append((keeper,COL['lock']))
        shapes.append((cylinder(0,25,21,1.5,9),COL['metal']))
        shapes.append((cylinder(0,25,28.2,2.8,1.2),COL['metal']))
        # Visible stop blocks; final indexed detent details follow selection.
        for x in [-5.5,4.2]:shapes.append((box(x,29.3,23,1.3,3.2,4),COL['base']))
    else:
        # External stud: it never passes through the module PCB.
        shapes.append((box(-4,14,3,8,8,19),COL['base']))
        shapes.append((hexagon(0,18,19,6.2,2.4),COL['metal']))
        shapes.append((cylinder(0,18,16,1.5,15),COL['metal']))
        knob=cylinder(0,18,26,6,5)
        for k in range(8):
            a=k*math.pi/4
            knob=knob.fuse(cylinder(5.4*math.cos(a),18+5.4*math.sin(a),26,1.4,5))
        knob=knob.cut(cylinder(0,18,25,1.7,7))
        knob=knob.cut(hexagon(0,18,26.6,6.6,3.5)).clean()
        nut=hexagon(0,18,26.8,6.3,2.4).cut(cylinder(0,18,26,1.5,4))
        if opened:
            knob=knob.translate((-42,10,12));nut=nut.translate((-42,10,12))
        shapes.extend([(knob,COL['lock']),(nut,COL['metal'])])
    return shapes

def rgb(hexcolour):
    return tuple(int(hexcolour[i:i+2],16)/255 for i in [1,3,5])

def render(shapes,path):
    ren=vtk.vtkRenderer();ren.SetBackground(.97,.98,.99)
    for shape,colour in shapes:
        vs,fs=shape.tessellate(.08);points=vtk.vtkPoints();cells=vtk.vtkCellArray()
        for p in vs:points.InsertNextPoint(*p.toTuple())
        for face in fs:
            tri=vtk.vtkTriangle()
            for j,index in enumerate(face):tri.GetPointIds().SetId(j,index)
            cells.InsertNextCell(tri)
        mesh=vtk.vtkPolyData();mesh.SetPoints(points);mesh.SetPolys(cells)
        mapper=vtk.vtkPolyDataMapper();mapper.SetInputData(mesh)
        actor=vtk.vtkActor();actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*rgb(colour));actor.GetProperty().SetAmbient(.28)
        actor.GetProperty().SetDiffuse(.7);actor.GetProperty().SetSpecular(.12)
        ren.AddActor(actor)
    camera=ren.GetActiveCamera();camera.SetPosition(90,110,79);camera.SetFocalPoint(0,0,26)
    camera.SetViewUp(0,0,1);camera.ParallelProjectionOn();camera.SetParallelScale(47)
    window=vtk.vtkRenderWindow();window.SetOffScreenRendering(1);window.SetSize(1200,900)
    window.SetMultiSamples(8);window.AddRenderer(ren);window.Render()
    cap=vtk.vtkWindowToImageFilter();cap.SetInput(window);cap.Update()
    writer=vtk.vtkPNGWriter();writer.SetFileName(str(path));writer.SetInputConnection(cap.GetOutputPort());writer.Write()
    # Label anchors use actual 3D positions in the rendered camera.
    anchors={}
    for name,point in {'hinge':(-10,-17.5,24),'pin_space':(8,9,10),
                       'keeper':(0,25,28),'stud':(0,18,30),'knob_open':(-42,28,41)}.items():
        ren.SetWorldPoint(*point,1);ren.WorldToDisplay();x,y,z=ren.GetDisplayPoint();anchors[name]=(x,900-y)
    window.Finalize();return anchors

def arrow(draw,a,b,colour='#435c6d',width=3):
    draw.line([a,b],fill=colour,width=width)
    angle=math.atan2(b[1]-a[1],b[0]-a[0])
    p=[b,(b[0]-12*math.cos(angle-.45),b[1]-12*math.sin(angle-.45)),
       (b[0]-12*math.cos(angle+.45),b[1]-12*math.sin(angle+.45))]
    draw.polygon(p,fill=colour)

font=lambda size:ImageFont.truetype(FONT,size)
for kind,title,sub in [
    ('A','方案 A · 翻盖压框＋90°旋转拨片','开关快；最终需配定位止挡，防止行走振动时误转。'),
    ('B','方案 B · 翻盖压框＋手拧螺钮（建议优先）','锁紧量可调；螺钮内嵌金属螺母，螺杆位于模块外侧。')]:
    panels=[];anchors=[]
    for opened in [False,True]:
        path=OUT/f'{kind}_{"open" if opened else "closed"}_view.png'
        anchors.append(render(assemble(kind,opened),path))
        panels.append(Image.open(path).convert('RGB').resize((840,630),Image.Resampling.LANCZOS))
    canvas=Image.new('RGB',(1800,1050),'white');d=ImageDraw.Draw(canvas)
    d.text((38,25),title,font=font(40),fill='#17394d')
    d.text((38,83),sub,font=font(27),fill='#49616f')
    d.text((45,131),'关闭并固定',font=font(29),fill='#1c4d65')
    d.text((930,131),'打开，可取出模块',font=font(29),fill='#1c4d65')
    canvas.paste(panels[0],(35,174));canvas.paste(panels[1],(925,174))
    d=ImageDraw.Draw(canvas)
    def project(panel,key):
        x,y=anchors[panel][key]
        return ((35 if panel==0 else 925)+x*.7,174+y*.7)
    d.text((65,755),'反面排针与插头下方留空',font=font(25),fill='#294b5f')
    arrow(d,(390,760),project(0,'pin_space'))
    if kind=='A':
        d.text((65,813),'关：拨片挡住压框，压框限位板边。',font=font(27),fill='#263f4f')
        d.text((930,813),'开：拨片转90°让开，再翻起压框。',font=font(27),fill='#263f4f')
    else:
        d.text((65,813),'关：手拧到止挡，固定板边与角点。',font=font(27),fill='#263f4f')
        d.text((930,813),'开：旋下螺钮，再翻起压框。',font=font(27),fill='#263f4f')
        d.text((1390,238),'取下的螺钮',font=font(25),fill='#294b5f')
        arrow(d,(1480,280),project(1,'knob_open'))
    d.text((40,894),'灰：架空卡座    橙：翻盖压框    蓝：锁扣／螺钮    绿：示意模块    银：金属轴与螺钉',font=font(25),fill='#486373')
    d.text((40,943),'这是固定方式示意；最终会按每块模块避让排针、USB、SWD、TF卡和元件。',font=font(26),fill='#4d626f')
    d.text((40,988),'底板、上平台仍整片打印；小卡座与压框为额外可拆附件。',font=font(26),fill='#4d626f')
    canvas.save(OUT/f'closure_{kind}_open_closed.png')

status={'status':'concept_only_awaiting_user_selection','manufacturing_models_exported':False,
        'module_in_images':'Generic example only; no final module-specific contact geometry.',
        'A':'hinge pressure frame and indexed quarter-turn keeper',
        'B':'hinge pressure frame and removable hand knob with captive metal nut on external stud',
        'recommended':'B','hinge':'Metal axle, not a PLA living hinge',
        'clamping':'Board edge contacts with rigid underside support and hard height stops',
        'no_final_fit_strength_or_cycle_test':True}
(OUT/'concept_status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'images':[str(OUT/'closure_A_open_closed.png'),str(OUT/'closure_B_open_closed.png')], 'status':status['status']},ensure_ascii=False),flush=True)
