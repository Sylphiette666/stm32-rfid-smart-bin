from pathlib import Path
import argparse
import math
import os
import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont

folder = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description='Render the SmartBin C1 caster saddle installation detail.')
parser.add_argument('step', type=Path, help='Final C1_100 lower-platform and mounts STEP assembly')
parser.add_argument('--output', type=Path, default=folder/'caster.png')
args = parser.parse_args()
W, H = 1880, 1100
BACK = '#f8fafc'
WHITE = '#ffffff'
INK = '#142236'
MID = '#34475d'
MUTED = '#54677e'
RULE = '#dce5eb'
BASE = os.environ.get('CASTER_DECK_COLOR', '#a9bbcc')
SADDLE = os.environ.get('CASTER_SEAT_COLOR', '#137e7b')
SHIM = os.environ.get('CASTER_SHIM_COLOR', '#d49a35')
STEEL = '#8092a4'
GRAPHITE = '#485d6f'

FONT = '/System/Library/Fonts/Hiragino Sans GB.ttc'
def font(size, weight=0):
    return ImageFont.truetype(FONT, size, index=weight)

ass = cq.Assembly.importStep(str(args.step))
deck_full = ass.objects['01_Deck_C1_100'].toCompound()
deck_crop = cq.Solid.makeBox(35,69,5.3,cq.Vector(222,75.5,-.15))
deck = deck_full.intersect(deck_crop).translate(cq.Vector(-240,-110,10))
saddle = ass.objects['08_Caster_Wide_Saddle'].toCompound().translate(cq.Vector(-240,-110,-1.5))
shim = ass.objects['09_Caster_H4'].toCompound().translate(cq.Vector(-240,-110,-12))
assert abs(saddle.BoundingBox().zlen-41)<1e-3
assert abs(shim.BoundingBox().zlen-4)<1e-3
assert deck.Volume()>1000

dir = np.array([.74,-.59,.48])
dir /= np.linalg.norm(dir)
right = np.array([-dir[1],dir[0],0.0])
right /= np.linalg.norm(right)
up = np.cross(dir,right)
light = np.array([.57,-.54,.82])
light /= np.linalg.norm(light)
scale = 5.12
origin = np.array([585,471])

def project(points):
    p=np.asarray(points)
    return np.stack([origin[0]+p@right*scale,origin[1]-p@up*scale,p@dir],axis=-1)

base = Image.new('RGB',(W,H),BACK)
layout = ImageDraw.Draw(base)
layout.rounded_rectangle((71,153,1066,1013), radius=25, fill=WHITE, outline=RULE,width=2)
layout.rounded_rectangle((1096,153,1808,1013), radius=25, fill=WHITE, outline=RULE,width=2)
for y in (-20,20):
    p,q = project([(0,y,33),(0,y,-78)])[:,:2]
    for t in np.arange(0,1,.041):
        a,b = p+(q-p)*t,p+(q-p)*min(1,t+.022)
        layout.line([tuple(a),tuple(b)],fill='#adbcc8',width=3)

pixels=np.asarray(base).copy()
depth=np.full((H,W),-np.inf,dtype=np.float32)
edges=[]
def rgb(color):
    return np.array([int(color[i:i+2],16) for i in (1,3,5)])

def shape_mesh(shape,color):
    vertices, triangles=shape.tessellate(.22,.20)
    pts=np.array([v.toTuple() for v in vertices])
    scr=project(pts)
    tone=rgb(color)
    for ids in triangles:
        aa,bb,cc=pts[list(ids)]
        normal=np.cross(bb-aa,cc-aa)
        mag=np.linalg.norm(normal)
        if mag<1e-13:
            continue
        normal/=mag
        if normal@dir<1e-7:
            continue
        shade=.73+.27*max(normal@light,0)
        natural=np.clip(tone*shade+np.array([16,20,22])*(1-shade),0,255)
        tri=scr[list(ids)]
        xx,yy,zz=tri.T
        x0,x1=max(75,int(np.floor(xx.min()))),min(1062,int(np.ceil(xx.max()))+1)
        y0,y1=max(155,int(np.floor(yy.min()))),min(1010,int(np.ceil(yy.max()))+1)
        if x0>=x1 or y0>=y1:
            continue
        yygrid,xxgrid=np.ogrid[y0:y1,x0:x1]
        div=(yy[1]-yy[2])*(xx[0]-xx[2])+(xx[2]-xx[1])*(yy[0]-yy[2])
        if abs(div)<1e-9:
            continue
        s=((yy[1]-yy[2])*(xxgrid-xx[2])+(xx[2]-xx[1])*(yygrid-yy[2]))/div
        t=((yy[2]-yy[0])*(xxgrid-xx[2])+(xx[0]-xx[2])*(yygrid-yy[2]))/div
        u=1-s-t
        ds=s*zz[0]+t*zz[1]+u*zz[2]
        out=depth[y0:y1,x0:x1]
        mask=(s>=-1e-5)&(t>=-1e-5)&(u>=-1e-5)&(ds>out)
        out[mask]=ds[mask]
        pixels[y0:y1,x0:x1][mask]=natural.astype(np.uint8)
    for edge in shape.Edges():
        length=edge.Length()
        if length<.10:
            continue
        sample=np.array([edge.positionAt(x).toTuple() for x in np.linspace(0,1,min(250, max(3,math.ceil(length*scale*1.7))))])
        edges.append((project(sample),tuple(np.rint(tone*.57).astype(int))))

def cyl(x,y,z,r,h):
    return cq.Solid.makeCylinder(r,h,cq.Vector(x,y,z))

def ring(x,y,z,r1,r2,h):
    return cyl(x,y,z,r1,h).cut(cyl(x,y,z-.1,r2,h+.2))

metal_plate=cq.Workplane('XY').rect(20,53).extrude(2).edges('|Z').fillet(3).val().translate(cq.Vector(0,0,-64))
for y in (-20,20):
    metal_plate=metal_plate.cut(cyl(0,y,-64.5,1.75,3))

shape_mesh(deck,BASE)
shape_mesh(saddle,SADDLE)
shape_mesh(shim,SHIM)
shape_mesh(metal_plate,STEEL)
for y in (-20,20):
    # Printed parts and hole axes are true to STEP. Hardware shapes are schematic.
    shape_mesh(cyl(0,y,24,1.5,13.2),STEEL)
    head=cq.Workplane('XY').center(0,y).polygon(6,6.5).extrude(2.7).val().translate(cq.Vector(0,0,37))
    shape_mesh(head,GRAPHITE)
    shape_mesh(ring(0,y,-69,3.8,1.7,1),STEEL)
    nut=cq.Workplane('XY').center(0,y).polygon(6,6.5).extrude(3.1).val().translate(cq.Vector(0,0,-75))
    shape_mesh(nut.cut(cyl(0,y,-75.5,1.52,4.2)),GRAPHITE)

base=Image.fromarray(pixels)
draw=ImageDraw.Draw(base)
for path,color in edges:
    visible=[]
    for x,y,d in path:
        ii,jj=round(x),round(y)
        if 2<=ii<W-2 and 2<=jj<H-2 and depth[jj,ii]<d+.32:
            visible.append((x,y))
        else:
            if len(visible)>=2:
                draw.line(visible,fill=color,width=1)
            visible=[]
    if len(visible)>=2:
        draw.line(visible,fill=color,width=1)

def block(x,y,s,size=27,col=INK,bold=False):
    draw.text((x,y),s,font=font(size,int(bold)),fill=col,anchor='lt')

def pointer(x,y,s,p,corner=None, tint=MUTED):
    q=project([p])[0,:2]
    block(x,y,s,25,tint)
    w=draw.textlength(s,font=font(25))
    if corner is None:
        corner=(x+w+70,y+15)
    start=(x+w+12,y+15)
    draw.line([start,corner,tuple(q)], fill='#7f94a7',width=2,joint='curve')
    draw.ellipse((q[0]-4,q[1]-4,q[0]+4,q[1]+4),fill=tint,outline=WHITE,width=1)

block(75,46,'万向轮宽座安装',48,bold=True)
block(1395,65,'SmartBin C1  ·  100 mm',27,MUTED)
block(99,182,'08 宽座安装爆炸图',24,MID,True)
pointer(111,276,'M3 螺栓 ×2', (0,-20,39),(399,290))
pointer(111,398,'底板局部',(-16,-24,14.8),(402,411))
pointer(111,581,'08 万向轮宽座',(12,-10,-19),(386,594),tint=SADDLE)
pointer(111,705,'09 H4 垫块',(10,-20,-54),(416,718),tint='#885c19')
pointer(111,791,'万向轮金属轮片',(8,-10,-63),(388,804))
pointer(111,869,'平垫 + M3 锁母',(0,-20,-74),(402,883))
block(102,967,'螺栓、金属轮片与螺母为示意，打印件按最终 STEP。',21,MUTED)
draw.line((842,542,841,632),fill='#526b82',width=34)
draw.line((835,542,834,632),fill='#9faebc',width=10)
draw.ellipse((824,622,858,642),fill='#526b82')
draw.ellipse((824,530,859,551),fill='#cbd5e0',outline='#526b82',width=2)
draw.ellipse((830,534,852,546),fill='#43566b')
draw.line((890,588,939,588,939,649),fill='#7f94a7',width=2)
draw.line((857,588,890,588),fill='#7f94a7',width=2)
draw.ellipse((853,584,861,592),fill=MUTED)
block(772,659,'金属限压套 ×2',24,MID)
block(776,697,'沿两条孔轴装入',19,MUTED)

block(1144,198,'固定顺序',32,bold=True)
for i,(text1,text2) in enumerate((
    ('从底板上面穿入两枚 M3 螺栓','孔距 40 mm，螺栓可从 M3×60 试配。'),
    ('宽座贴底板，H4 垫块贴宽座','垫块夹在宽座和万向轮金属轮片之间。'),
    ('两孔各穿一根金属限压套','打印孔径 5.3 mm，套管外径约 5 mm，内孔通 M3。'),
    ('轮片下方装平垫与锁母','按实物叠厚配套管，螺母端留出滚轮净空。'),
)):
    y=263+i*122
    draw.rounded_rectangle((1144,y,1188,y+40),radius=9,fill='#e9f0f4')
    draw.text((1166,y+21),str(i+1),font=font(21,1),fill=MID,anchor='mm')
    block(1204,y+2,text1,25,INK,True)
    block(1204,y+48,text2,20,MUTED)
    if i<3:
        draw.line((1204,y+93,1760,y+93),fill=RULE,width=2)

draw.rounded_rectangle((1144,762,1759,947),radius=15,fill='#f4f7fa',outline='#e2eaf0',width=1)
block(1168,784,'调平垫块一次只用一片',27,INK,True)
for center,code,height,active in ((1270,'H3','3 mm',False),(1450,'H4','4 mm',True),(1632,'H5','5 mm',False)):
    edge='#d2a460' if active else '#dce5eb'
    fill='#fff6e5' if active else WHITE
    draw.rounded_rectangle((center-69,838,center+69,911),radius=10,fill=fill,outline=edge,width=2)
    draw.text((center,859),code+(' 默认' if active else ''),font=font(22,1),fill=INK,anchor='mm')
    draw.text((center,889),height,font=font(20),fill=MUTED,anchor='mm')

base.save(args.output,dpi=(240,240),optimize=True)
