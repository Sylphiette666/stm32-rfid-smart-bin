"""Draw the all-printed hinge from the four STEP parts used for printing."""
from functools import lru_cache
from math import atan2, cos, sin, radians
from pathlib import Path
import os

import cadquery as cq
import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
SOURCE = OUT.parent
W, H = 1800, 2020
INK, MUTE, BORDER = "#182e3b", "#435e6a", "#cbdce2"
BLUE, GOLD, GREEN, PURPLE = "#337d96", "#d78a35", "#27856a", "#8253a3"
parts = {
    "H01": ("H01_wall_leaf", BLUE),
    "H02": ("H02_lid_leaf", GOLD),
    "H03": ("H03_printed_pin", GREEN),
    "H04": ("H04_retaining_clip", PURPLE),
}
im = Image.new("RGB", (W, H), "#f1f6f8")
d = ImageDraw.Draw(im)


@lru_cache
def font(size, bold):
    family = "STHeiti Medium.ttc" if bold else "STHeiti Light.ttc"
    return ImageFont.truetype(os.environ.get("HINGE_DIAGRAM_FONT", "/System/Library/Fonts/"+family), size)


def text(at, value, size, fill=INK, bold=False, anchor="lt"):
    f = font(size, bold)
    bbox = d.textbbox(at, value, font=f, anchor=anchor)
    assert 0 <= bbox[0] <= bbox[2] <= W and 0 <= bbox[1] <= bbox[3] <= H, value
    d.text(at, value, fill=fill, font=f, anchor=anchor)


def rect(bounds, fill="white", border=BORDER, radius=24):
    d.rounded_rectangle(bounds, radius, fill, outline=border, width=2)


def line(points, color=MUTE, width=4):
    d.line(points, color, width, joint="curve")


def arrow(points, color=MUTE, width=4, tip=20):
    line(points, color, width)
    (a, b), (x, y) = points[-2:]
    ang = atan2(y-b, x-a)
    d.polygon([(x,y), (x-tip*cos(ang-.47), y-tip*sin(ang-.47)),
               (x-tip*cos(ang+.47), y-tip*sin(ang+.47))], color)


def dash(start, end, color="#8ba3ae"):
    a, b = np.asarray(start), np.asarray(end)
    distance = np.linalg.norm(b-a)
    for i in range(0, int(distance), 20):
        line([tuple(a+(b-a)*i/distance),tuple(a+(b-a)*min(i+10,distance)/distance)],color,3)


def dot(at, r, fill, outline=None, width=4):
    x,y=at
    d.ellipse((x-r,y-r,x+r,y+r),fill,outline,width)


@lru_cache
def triangles(part):
    shape = cq.importers.importStep(str(SOURCE / (parts[part][0]+".step"))).val()
    v, f = shape.tessellate(.018,.09)
    return np.asarray([q.toTuple() for q in v])[np.asarray(f)]


class Camera:
    def __init__(self, centre, scale, direction=(.75,.43,.52)):
        self.centre = np.asarray(centre)
        self.scale = scale
        self.forward = np.asarray(direction) / np.linalg.norm(direction)
        self.right = np.cross((0,0,1), self.forward)
        self.right /= np.linalg.norm(self.right)
        self.up = np.cross(self.forward,self.right)

    def xy(self, p):
        p = np.asarray(p)
        return tuple(self.centre+self.scale*np.array([p@self.right,-p@self.up]))

    def draw(self, poses, region):
        """Orthographic depth rendering so bushings and screw holes stay open."""
        x0,y0,x1,y1=region
        w,h=x1-x0,y1-y0
        image=np.zeros((h,w,4),dtype=np.uint8)
        depth=np.full((h,w),-np.inf)
        light=self.forward*.62+self.up*.67-self.right*.34
        for key,offset,*roll in poses:
            theta=radians(roll[0]) if roll else 0
            turn=np.array([[cos(theta),0,sin(theta)],[0,1,0],[-sin(theta),0,cos(theta)]])
            rgb=np.asarray(ImageColor.getrgb(parts[key][1]))
            faces=triangles(key)@turn.T+np.asarray(offset)
            px=self.centre[0]+self.scale*(faces@self.right)
            py=self.centre[1]-self.scale*(faces@self.up)
            assert x0<=px.min()<px.max()<x1 and y0<=py.min()<py.max()<y1, (key,px.min(),px.max(),py.min(),py.max())
            for face, xx, yy in zip(faces,px,py):
                p=np.column_stack((xx-x0, yy-y0))
                a,b,c=p
                v,wv=b-a,c-a
                det=v[0]*wv[1]-v[1]*wv[0]
                if abs(det)<1e-7:
                    continue
                lo=np.maximum(np.floor(p.min(0)).astype(int),(0,0))
                hi=np.minimum(np.ceil(p.max(0)).astype(int)+1,(w,h))
                if np.any(hi<=lo):
                    continue
                ys,xs=np.ogrid[lo[1]:hi[1],lo[0]:hi[0]]
                ux,uy=xs+.5-a[0],ys+.5-a[1]
                f=(ux*wv[1]-uy*wv[0])/det
                g=(v[0]*uy-v[1]*ux)/det
                z=face@self.forward
                z=z[0]+f*(z[1]-z[0])+g*(z[2]-z[0])
                dpx=depth[lo[1]:hi[1],lo[0]:hi[0]]
                keep=(f>=-1e-6)&(g>=-1e-6)&(f+g<=1.000001)&(z>dpx)
                if not np.any(keep):
                    continue
                n=np.cross(face[1]-face[0],face[2]-face[0])
                n/=np.linalg.norm(n)
                if n@self.forward<0:
                    n=-n
                brightness=.52+.48*max(0,n@light)
                shade=np.clip(rgb*brightness + 22*(1-brightness),0,255)
                patch=image[lo[1]:hi[1],lo[0]:hi[0]]
                patch[keep]=[*shade,255]
                dpx[keep]=z[keep]
        layer=Image.fromarray(image)
        im.paste(layer,(x0,y0),layer)


def tag(x,y,key,desc):
    color=parts[key][1]
    rect((x,y,x+87,y+46),color,color,9)
    text((x+43,y+25),key,29,"white",True,"mm")
    text((x+104,y+5),desc,31,INK,True)


text((65,38),"全打印桶盖合页结构",65,INK,True)
text((68,118),"每只 4 件  ·  桶盖后沿装 2 只",32,MUTE)

# Exploded view in the nominal closed mounting configuration.
rect((46,177,1754,978))
text((81,216),"四件分开看",40,INK,True)
text((1713,222),"爆炸图  /  两页对孔后穿轴",29,MUTE,False,"rt")
cam=Camera((855,635),19)
fixed=(0,0,0)
moved=(0,0,13)
axle=(0,-29,0)
clip=(-20,0,0)
dash(cam.xy((0,-41,0)),cam.xy((0,13,0)))
arrow([cam.xy((0,-16,0)),cam.xy((0,-10,0))],GREEN,7,24)
arrow([cam.xy((0,0,9.3)),cam.xy((0,0,3.4))],GOLD,6,24)
dash(cam.xy((-18,7.9,0)),cam.xy((-3,7.9,0)),PURPLE)
cam.draw([("H01",fixed),("H02",moved,41),("H03",axle),("H04",clip)],(63,273,1727,938))

tag(108,647,"H03","带头轴销")
text((111,704),"从一端穿过对齐的三个轴孔",27,MUTE)
arrow([(326,638),(378,602),cam.xy((0,-30,-.7))],GREEN)
tag(1115,302,"H02","活动页 · 单耳")
text((1118,359),"固定到桶盖的 L02 连接座",27,MUTE)
arrow([(1101,338),(1044,349),cam.xy((0,1,15.6))],GOLD)
tag(1321,487,"H04","C 形卡扣")
text((1323,544),"穿轴后压进轴尾槽",27,MUTE)
arrow([(1308,517),(1251,517),cam.xy((-20,7.9,.5))],PURPLE)
tag(1120,804,"H01","固定页 · 双耳")
text((1122,862),"带避筋槽的一面贴桶身后壁",27,MUTE)
arrow([(1106,829),(1039,829),cam.xy((3.5,6,-9.0))],BLUE)

# Finished condition and a separate end-on view of the spring clip.
rect((46,1002,876,1751))
rect((900,1002,1754,1751))
text((81,1040),"装好后半开的样子",38,INK,True)
text((936,1040),"卡扣怎么推",38,INK,True)
text((81,1095),"单耳居中，轴头和卡扣留在双耳外侧。",27,MUTE)
text((936,1095),"从轴尾看  /  对准细槽横向压入",29,MUTE)

assembly=Camera((430,1370),14.5,(-.64,.28,.65))
assembly.draw([("H01",fixed),("H02",fixed,-32),("H03",fixed),("H04",fixed)],(74,1149,854,1552))
arrow([(723,1529),(717,1460),assembly.xy((0,-10.4,1.65))],GREEN)
text((544,1559),"轴头挡住一端",28,GREEN,True)
arrow([(180,1519),(177,1432),assembly.xy((-1.3,8,.9))],PURPLE)
text((84,1559),"卡扣锁住轴尾",28,PURPLE,True)
line([(83,1642),(839,1642)],BORDER,2)
text((83,1673),"轴孔 Ø3.35 mm  /  轴销 Ø3.00 mm",28,MUTE)

target=(1126,1381)
clip_cam=Camera((1515,1381),65,(0,1,0))
dash((1019,1381),(1696,1381))
dot(target,88,"white","#95a9b2",3)
dot(target,69,"#73c4ae",GREEN,5)
text((1126,1538),"轴尾槽截面",30,GREEN,True,"mt")
clip_cam.draw([("H04",(0,0,0))],(1350,1200,1703,1550))
arrow([(1346,1381),(1241,1381)],PURPLE,7,28)
text((1517,1538),"卡扣开口朝细槽",30,PURPLE,True,"mt")
line([(937,1642),(1716,1642)],BORDER,2)
text((937,1673),"卡扣压入后，轻拉轴销确认锁住。",28,MUTE)

rect((46,1776,1754,1966))
text((82,1812),"装到桶盖前先检查",36,INK,True)
text((82,1874),"先把单耳插进双耳，再穿轴销、压卡扣。合页应转动顺畅，轻拉轴销不会退出。",31,MUTE)
text((47,1983),"爆炸图与装好视图来自 STEP 模型。轴尾槽截面作放大示意。",25,MUTE)
im.save(OUT/"all-printed-hinge-structure.png",optimize=True)
