"""Draw the L01/L03 lid linkage and the P02/P03/P04 mounting interfaces."""
from functools import lru_cache
from math import atan2, cos, sin
from pathlib import Path
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 1800, 2090
ink, muted, line = "#162b36", "#405966", "#cedbe1"
blue, purple, brown = "#31778b", "#7357a4", "#ad763e"
orange, teal, green = "#ca7624", "#137b72", "#398356"
im = Image.new("RGB", (W, H), "#f2f6f7")
d = ImageDraw.Draw(im)
fonts = Path("/System/Library/Fonts")

@lru_cache
def font(size, bold=False):
    default = fonts / ("STHeiti Medium.ttc" if bold else "STHeiti Light.ttc")
    return ImageFont.truetype(os.environ.get("SERVO_DIAGRAM_FONT", str(default)), size)

def text(x, y, value, size=32, color=ink, *, bold=False, anchor="lt"):
    f = font(size, bold)
    bb = d.textbbox((x, y), value, font=f, anchor=anchor)
    assert 0 <= bb[0] <= bb[2] <= W and 0 <= bb[1] <= bb[3] <= H, (value, bb)
    d.text((x, y), value, fill=color, font=f, anchor=anchor)

def box(coords, fill, outline=None, radius=0, width=2):
    d.rounded_rectangle(coords, radius, fill, outline=outline, width=width)

def stroke(points, fill=ink, width=4):
    d.line(points, fill, width, joint="curve")

def dot(x, y, r, fill, outline=None, width=3):
    d.ellipse((x-r, y-r, x+r, y+r), fill, outline, width)

def arrow(points, color=muted, width=4):
    stroke(points, color, width)
    x, y = points[-1]
    a, b = points[-2]
    angle = atan2(y-b, x-a)
    d.polygon([(x,y), (x-18*cos(angle-.42), y-18*sin(angle-.42)),
               (x-18*cos(angle+.42), y-18*sin(angle+.42))], color)

def badge(x, y, n, color):
    dot(x, y, 24, color)
    text(x, y+2, str(n), 28, "white", bold=True, anchor="mm")

def label(x, y, title, color=ink):
    text(x, y, title, 30, color, bold=True)

def joint(x, y):
    dot(x, y, 19, "white", green, 7)
    dot(x, y, 7, green)

# Main cross-section viewed from the linkage side. The two axes point at the viewer.
box((44, 162, 1756, 1057), "white", line, 24)
text(72, 36, "桶盖与 SG90 舵机连杆安装图", 64, bold=True)
text(76, 118, "L01 轻量桶盖  ·  P03 调节支架  ·  P04 托片", 32, muted)
label(75, 190, "闭盖时从连杆一侧看")
text(1723, 194, "原理示意 · 局部放大", 29, muted, anchor="rt")

# Structure in cutaway, with a break through the tall section.
wall_x = 798
box((wall_x, 565, 825, 927), "#b9d8e1", blue, 2, 3)
box((825, 822, 1220, 926), "#e2f0f3", radius=4)
text(969, 866, "桶身", 34, blue, anchor="mm")
box((452, 928, 1230, 954), "#91c5d2", blue, 4, 3)
box((387, 901, 684, 928), "#d5c5ef", purple, 6, 4)
box((390, 479, 421, 900), "#d9ae7e", brown, 4, 4)
box((387, 871, 622, 901), "#d9ae7e", brown, 5, 4)
d.polygon([(420, 870), (420, 745), (527, 870)], "#e5c39c", outline=brown, width=3)
for x in (511, 590):
    dot(x, 885, 8, "white", brown)
for x in (642, 669):
    dot(x, 915, 7, "white", purple)
# Broken vertical scale so the bracket height remains legible.
for y in (704, 719):
    stroke([(382, y+6),(402,y),(430,y+6)], "white", 5)

# Adapter and servo housing. SG90 output spline faces the reader.
box((409, 526, 641, 649), "#f3dcbe", brown, 7, 4)
box((439, 543, 612, 624), "#8dd3c6", teal, 12, 5)
box((426, 565, 439, 603), "#8dd3c6", teal, 4, 3)
box((612, 565, 626, 603), "#8dd3c6", teal, 4, 3)
dot(433, 584, 4, teal)
dot(619, 584, 4, teal)
text(473, 590, "SG90", 25, teal, bold=True)

# L01 lid, L02/hinge and L03 moving arm above the lid.
box((800, 554, 1219, 575), "#f3be75", orange, 4, 4)
box((798, 537, 858, 554), "#efbd82", orange, 3, 3)
stroke([(776,554),(788,554),(788,601),(800,601)], muted, 13)
dot(780, 558, 17, "#617887", ink, 3)
box((848, 534, 963, 553), "#f3be75", orange, 3, 4)
d.polygon([(861, 534), (899, 504), (940, 534)], "#f3be75", outline=orange, width=4)
dot(873, 542, 6, "white", orange)
dot(947, 542, 6, "white", orange)

# Closed geometry nominal: O2 = (5,185), O1 = (46.5,185).
# Arms 20 mm each; lid arm at 20 degrees, rod 50 mm between balls.
O2, O1 = (531, 558), (780, 558)
A, B = (599, 459), (893, 517)
stroke([O2, A], "white", 29)
stroke([O2, A], teal, 20)
dot(*O2, 19, "white", teal, 6)
dot(*O2, 6, ink)
stroke([A, B], "white", 23)
stroke([A, B], green, 12)
joint(*A)
joint(*B)
# Center-to-center dimension.
for x in (531, 780):
    stroke([(x, 637),(x,690)], "#91a7b0", 2)
stroke([(531, 684),(780, 684)], "#91a7b0", 3)
for x in (531,780):
    stroke([(x-6,690),(x+6,678)], "#91a7b0", 3)
text(655, 696, "两轴同高、平行", 27, muted, anchor="mt")
text(655, 734, "水平轴距约 41.5 mm", 26, muted, anchor="mt")

# Main view labels and numbered callouts.
def call(x, y, n, title, points, color):
    badge(x, y+16, n, color)
    label(x+39, y, title, color)
    arrow(points, color)

call(100, 348, 3, "转接夹片固定舵机耳", [(288,389),(362,424),(421,531)], brown)
call(100, 540, 2, "P03 独立支架", [(306,584),(360,584),(390,623)], brown)
call(100, 823, 1, "P04 托片", [(213,863),(310,915),(388,915)], purple)
call(546, 298, 4, "舵盘外孔接球头", [(586,341),(586,403),(599,439)], teal)
call(1200, 318, 5, "M2 双球头连杆", [(1187,363),(1015,363),(767,492)], green)
call(1310, 466, 6, "L03 连杆臂", [(1300,508),(1110,508),(944,526)], orange)
label(1250, 554, "L01 桶盖", orange)
arrow([(1241,573),(1222,565)], orange)
label(968, 632, "两只后沿合页")
arrow([(949,651),(856,651),(786,576)])
text(1217, 966, "P02 上平台", 31, blue, bold=True, anchor="rt")

# Detailed mounting plan, using P02 local coordinate axes and relative hole positions.
box((44, 1083, 870, 1610), "white", line, 22)
badge(84, 1130, 1, purple)
label(121, 1116, "托片如何对上平台孔")
text(76, 1171, "俯视舵机侧后角  ·  托片外伸 20 mm", 29, muted)
sx, sy, scale = 112, 1500, 7.05
def plan(x,y):
    return sx+x*scale, sy-y*scale
def plan_box(x0,y0,x1,y1,fill,edge):
    return box((*plan(x0,y1), *plan(x1,y0)), fill, edge, 5, 3)
plan_box(0,0,95,20,"#bce0e8",blue)
plan_box(0,0,80,40,"#e0d5f1",purple)
# P04 U-notch opens toward the platform interior; P03 footprint covers the outboard area.
a, b = plan(4,10)
c, e = plan(16,0)
d.rectangle((a,b,c,e+3),fill="#bce0e8")
xx, yy = plan(10,10)
d.pieslice((xx-42,yy-42,xx+42,yy+42),180,360,fill="#bce0e8")
plan_box(0,16,60,40,"#f1d2b3",brown)
for x in (20,50):
    a,b=plan(x,28)
    dot(a,b,13,"white",brown,5)
for x in (40,70):
    a,b=plan(x,10)
    dot(a,b,13,"white",purple,5)
dot(xx,yy,10,"white",blue,4)
text(716, 1225, "外侧", 25, muted)
text(699, 1397, "桶内侧", 25, muted)
arrow([(710,1299),(710,1256)], muted, 3)
text(76, 1525, "紫孔为平台 (40,180) / (70,180)。棕孔接 P03。", 27, muted)
text(76, 1567, "U 缺口让出后立柱螺钉。两组各 2 套 M3×16。", 27, muted)

# Servo adapter and ball detail are diagrammatic since ears are measured in hand.
box((892, 1083, 1756, 1610), "white", line, 22)
badge(934, 1130, 3, brown)
label(972, 1116, "支架与舵机怎么固定")
text(924, 1171, "先定位花键轴，再拿实物描两个安装耳孔", 29, muted)
box((951,1229,1165,1466),"#f1d2b3",brown,10,4)
for x in (987,1127):
    box((x-9,1252,x+9,1422),"white",brown,9,3)
box((982,1308,1482,1407),"#f6e5cf",brown,9,4)
for x in (988,1127):
    dot(x,1354,11,"white",brown,4)
box((1235,1322,1468,1392),"#8dd3c6",teal,9,4)
for x in (1248,1453):
    dot(x,1356,8,"white",teal,3)
dot(1403,1356,21,"white",teal,4)
dot(1403,1356,8,teal)
text(1220, 1241, "转接夹片", 28, brown, bold=True)
arrow([(1278,1285),(1267,1308)], brown)
text(1510, 1338, "安装耳", 26, teal, bold=True)
arrow([(1500,1371),(1465,1358)], teal)
text(924, 1525, "夹片用 M3 接 P03 长槽，SG90 用两个耳孔固定。", 27, muted)
text(924, 1567, "夹片按实物配做，舵盘朝桶外，和 L03 同侧。", 27, muted)

# Assembly sequence / fastener stacks.
box((44, 1637, 1756, 2041), "white", line, 22)
badge(85, 1685, 4, teal)
label(122, 1670, "舵盘端")
text(325, 1670, "原配中心螺钉锁花键。球头装在距轴心约 20 mm 的外孔。", 31)
badge(85, 1757, 5, green)
label(122, 1742, "拉杆")
text(325, 1742, "两球头中心距先调约 50 mm。固定 M2 球销后，球杯仍能转。", 30)
badge(85, 1829, 6, orange)
label(122, 1814, "桶盖端")
text(325, 1814, "L03 用两颗 M2.5 固定在盖顶的舵机侧，连杆接 L03 竖耳的 M2 孔。", 30)
stroke([(76,1874),(1724,1874)],line,2)
text(78, 1905, "断电试装", 31, bold=True)
text(325, 1905, "先拆开拉杆一端，用手开合桶盖。空载定好舵盘位置再断电挂杆。", 30)
text(325, 1956, "核对球头与桶壁、支架和线束的全程间隙，再做带载标定。", 30, muted)
text(46, 2056, "尺寸取自 L01 / L03 设计，舵机耳孔、合页轴和连杆行程以实物试装为准。", 25, muted)

im.save(Path(__file__).with_name("servo-lid-linkage.png"), optimize=True)
