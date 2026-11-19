"""Show the two hinge mounting faces in the nominal closed configuration."""
from functools import lru_cache
from math import atan2, cos, sin
from pathlib import Path
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 1800, 1870
INK, MUTED, BORDER = "#162f3a", "#446371", "#cadce4"
BLUE, BROWN, RED = "#27788f", "#9b540d", "#c4323a"
WALL, LID, SHOE = "#d4dfe3", "#3c687b", "#f7ddb5"
FIXED, MOVING = "#8cc8da", "#f8be73"
im = Image.new("RGB", (W, H), "#f1f6f8")
d = ImageDraw.Draw(im)


@lru_cache
def font(size, bold):
    file = "STHeiti Medium.ttc" if bold else "STHeiti Light.ttc"
    return ImageFont.truetype(os.environ.get("HINGE_DIAGRAM_FONT", "/System/Library/Fonts/"+file), size)


def txt(x, y, value, size=31, fill=INK, bold=False, anchor="lt"):
    f = font(size, bold)
    b = d.textbbox((x,y),value,font=f,anchor=anchor)
    assert 0<=b[0]<=b[2]<=W and 0<=b[1]<=b[3]<=H, (value,b)
    d.text((x,y),value,fill,f,anchor=anchor)


def box(coords, fill, outline=None, radius=0, width=3):
    d.rounded_rectangle(coords,radius,fill,outline,width)


def line(points, color=MUTED, width=4):
    d.line(points,color,width,joint="curve")


def arrow(points, color=MUTED, width=4):
    line(points,color,width)
    (a,b),(x,y)=points[-2:]
    angle=atan2(y-b,x-a)
    d.polygon([(x,y),(x-19*cos(angle-.45),y-19*sin(angle-.45)),
               (x-19*cos(angle+.45),y-19*sin(angle+.45))],color)


def dot(x,y,r,fill,outline=None,width=3):
    d.ellipse((x-r,y-r,x+r,y+r),fill,outline,width)


def section(x,z):
    return 663+27*x,573-27*z


def block(x0,z0,x1,z1,fill,edge):
    box((*section(x0,z1),*section(x1,z0)),fill,edge,2,4)


def tag(x,y,label,color):
    dot(x+22,y+19,23,color)
    txt(x+22,y+21,label,28,"white",True,"mm")


txt(60,37,"合页哪一面贴桶盖和桶壁",63,INK,True)
txt(64,118,"全打印 H01 / H02  ·  桶盖放平时的安装方向",32,MUTED)

box((45,179,1755,1026),"white",BORDER,24)
txt(78,215,"闭盖侧视  0°",40,INK,True)
txt(79,276,"桶后 / 桶外",31,MUTED)
txt(1716,215,"沿轴销方向看",31,MUTED,False,"rt")
txt(1716,276,"朝桶口与提盖边",31,MUTED,False,"rt")
arrow([(1530,327),(1695,327)],MUTED,3)
line([(80,335),(239,335)],RED,8)
txt(80,355,"红线标出两处贴合面",28,RED,True)

# X/Z dimensions are taken from the nominal hinge and lid CAD; the bucket is
# abbreviated at the bottom and on the handle side. X grows toward the bucket.
block(3.5,-14.6,6.5,0,WALL,"#627985")              # rear wall
block(3.6,0,37,.56,LID,LID)                          # L01 lid at Z=185
block(3.6,.56,21.5,2.1,SHOE,"#a77139")              # L02 low step
block(12.5,2.1,21.5,4.1,SHOE,"#a77139")             # L02 taller fastening section
block(-1.1,-12,3.5,-3.7,FIXED,BLUE)                  # H01 mounting leaf
block(.8,-4.4,3.5,-1.6,FIXED,BLUE)                   # H01 knuckle bridge

# The knuckles overlap each other in this axial projection.
dot(*section(0,0),86.4,"#a5d4e2",BLUE,5)
block(1.4,2.1,3.9,4.7,MOVING,BROWN)                # H02 bridge in side projection
block(2.6,2.1,10.7,4.7,MOVING,BROWN)               # H02 bottom z=+2.1
dot(*section(0,0),40.5,"#5fb49b","#206a57",5)
dot(*section(0,0),7,"#216956")

# One of the two M2 fasteners in axial projection. The original head sits
# flush in the recess at the underside of L02.
mx, my0=section(7,.57)
_, my1=section(7,5.9)
box((mx-7,my1,mx+7,my0-7),"#718593","#374f5a",3,2)
box((mx-23,my1+4,mx+23,my1+23),"#a3b1ba","#374f5a",2,3)
d.polygon([(mx-18,my0),(mx+18,my0),(mx+8,my0-12),(mx-8,my0-12)],"#718593","#374f5a",2)

# The only two red strokes mark the nominal mating planes.
a,b=section(3.6,2.1),section(10.7,2.1)
line([a,b],RED,8)
c,e=section(3.5,-3.8),section(3.5,-11.9)
line([c,e],RED,8)

# Face labels and their contact arrows
tag(1070,347,"2",BROWN)
txt(1127,342,"H02 活动页横放",42,BROWN,True)
txt(1127,399,"横板底面贴 L02 的低台阶",30,INK,True)
arrow([(1110,429),(1050,429),(1006,473),section(10.2,2.1)],RED,4)
txt(646,347,"螺母在上",28,MUTED,True)
arrow([(769,369),(806,369),(842,420)],MUTED,3)
txt(1118,621,"L02 连接座在盖顶",29,BROWN,True)
arrow([(1130,609),(1117,595),(1117,551)],BROWN,3)
txt(1411,620,"L01 桶盖",31,LID,True)
arrow([(1414,606),(1414,580),(1480,564)],LID,3)
tag(78,739,"1",BLUE)
txt(133,733,"H01 固定页竖放",42,BLUE,True)
txt(133,793,"有凹槽的一面贴后壁",30,INK,True)
arrow([(425,818),(481,843),(576,877),(758,877)],RED,4)
txt(138,528,"合页轴在后沿外侧",31,MUTED,True)
arrow([(396,550),(472,550),(614,571)],MUTED)
txt(931,785,"桶身后壁",36,INK,True)
arrow([(921,816),(868,816),(836,816)],MUTED,3)
txt(1709,946,"闭盖时 H01 与 H02 约成 90°",31,MUTED,False,"rt")

# The bottom cards show what to look for when turning each printed part over.
box((45,1050,874,1697),"white",BORDER,23)
box((896,1050,1755,1697),"white",BORDER,23)
tag(77,1085,"1",BLUE)
txt(130,1079,"H01 找有避筋槽的背面",37,BLUE,True)
txt(81,1145,"面对要贴桶壁的那一面",30,MUTED)
# At this orientation Y runs left to right. Fixed ears and plate follow CAD spans.
def fixed_face(y,z):
    return 459+22*y,1306-22*z

def fixed_box(y0,z0,y1,z1,fill,edge=BLUE,r=4):
    box((*fixed_face(y0,z1),*fixed_face(y1,z0)),fill,edge,r,4)

fixed_box(-10,-12,10,-3.7,FIXED)
for lo,hi in ((-9.0,-4.9),(2.9,7.0)):
    fixed_box(lo,-4.1,hi,3.2,"#6eb2c7")
for lo,hi in ((-10,-7.65),(5.25,8.35)):
    fixed_box(lo,-12,hi,-5.75,"#31768b","#225e71")
for y in (-6,6):
    dot(*fixed_face(y,-7),30.8,"white",BLUE,4)
txt(76,1257,"双耳在上",29,BLUE,True)
arrow([(200,1289),(255,1289),fixed_face(-7,2.4)],BLUE,4)
txt(84,1439,"凹槽",27,BLUE,True)
arrow([(136,1477),(190,1481),fixed_face(-9,-8.3)],BLUE,4)
txt(731,1504,"凹槽",27,BLUE,True)
arrow([(720,1514),(671,1514),fixed_face(7.7,-9)],BLUE,4)
line([(79,1593),(838,1593)],BORDER,2)
txt(79,1622,"凹进去的槽让开桶壁竖筋。",30,MUTED)

tag(929,1085,"2",BROWN)
txt(983,1079,"H02 找靠近轴心的底面",37,BROWN,True)
txt(933,1145,"把活动页翻过来，朝这块底面看",30,MUTED)
# Looking at the underside, with the rear edge up and -Y toward the right.
def moving_face(y,x):
    return 1330+22*y,1336+22*(x-2.6)

def moving_box(y0,x0,y1,x1,fill,edge=BROWN,r=4):
    box((*moving_face(y0,x0),*moving_face(y1,x1)),fill,edge,r,4)

moving_box(-2.5,-3.2,4.5,3.0,"#e09948")
moving_box(-10,2.6,10,10.7,MOVING)
for y in (-6,6):
    dot(*moving_face(y,7),26.4,"white",BROWN,4)
d.rounded_rectangle((*moving_face(-9.5,3.6),*moving_face(9.5,10.45)),4,outline=RED,width=5)
txt(1499,1231,"单耳朝后沿",28,BROWN,True)
arrow([(1488,1265),(1425,1265),moving_face(1,-2)],BROWN,4)
txt(1330,1540,"这面朝下贴 L02",32,RED,True,"mt")
arrow([(1330,1529),(1330,1454)],RED,4)
line([(933,1593),(1717,1593)],BORDER,2)
txt(933,1622,"M2 沉头螺丝从 L02 底下往上穿。",30,MUTED)

box((45,1720,1755,1810),"white",BORDER,19)
txt(80,1750,"对照实物先摆成这个方向，再松装螺丝，手动合盖检查。",31,INK,True)
txt(47,1832,"接触面与轴心按闭盖模型绘制。底部两图用来认方向。",25,MUTED)
im.save(Path(__file__).with_name("hinge-mounting-faces.png"),optimize=True)
