"""Draw the L03 mounting location and both fastener stacks."""
from functools import lru_cache
from math import atan2, cos, sin
from pathlib import Path
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 1800, 2060
ink, muted, border = "#152d3a", "#435e6b", "#ccdae1"
blue, orange, green, steel = "#2d7087", "#ab5921", "#277c57", "#536574"
lid_fill, arm_fill = "#d4e9f0", "#f4c188"
im = Image.new("RGB", (W, H), "#f1f6f7")
d = ImageDraw.Draw(im)


@lru_cache
def font(size, bold=False):
    system = "STHeiti Medium.ttc" if bold else "STHeiti Light.ttc"
    return ImageFont.truetype(os.environ.get("SERVO_DIAGRAM_FONT", f"/System/Library/Fonts/{system}"), size)


def text(x, y, value, size=32, fill=ink, *, bold=False, anchor="lt"):
    f = font(size, bold)
    left, top, right, bottom = d.textbbox((x, y), value, font=f, anchor=anchor)
    assert 0 <= left <= right <= W and 0 <= top <= bottom <= H, value
    d.text((x, y), value, fill, f, anchor=anchor)


def box(bounds, fill, outline=None, radius=0, width=3):
    d.rounded_rectangle(bounds, radius, fill, outline, width)


def line(points, fill=steel, width=4):
    d.line(points, fill, width, joint="curve")


def arrow(points, fill=steel, width=4, head=19):
    line(points, fill, width)
    x, y = points[-1]
    a, b = points[-2]
    angle = atan2(y-b, x-a)
    d.polygon([(x,y), (x-head*cos(angle-.45), y-head*sin(angle-.45)),
               (x-head*cos(angle+.45), y-head*sin(angle+.45))], fill)


def dot(x, y, r, fill, outline=None, width=4):
    d.ellipse((x-r, y-r, x+r, y+r), fill, outline, width)


def label(x, y, n, title, color):
    dot(x+24, y+16, 23, color)
    text(x+24, y+18, n, 28, "white", bold=True, anchor="mm")
    text(x+64, y, title, 36, color, bold=True)


def dash(p0, p1, color="#879ba6"):
    x, y = p0
    a, b = p1
    length = ((x-a)**2+(y-b)**2)**.5
    for t in range(0, int(length), 19):
        s, e = t/length, min(1,(t+9)/length)
        line([(x+s*(a-x), y+s*(b-y)), (x+e*(a-x), y+e*(b-y))], color, 2)


def bolt(x, y):
    box((x-29,y,x+29,y+19), "#758796", ink, 5)
    box((x-7,y+19,x+7,y+72), "#b0bec9", steel, 1, 2)
    for z in range(y+38, y+68, 7):
        line([(x-7,z+3),(x+7,z)], steel, 2)


def nut(x,y):
    d.polygon([(x-23,y-13),(x+12,y-13),(x+23,y),(x+12,y+13),
               (x-23,y+13),(x-30,y)], "#8c9baa", ink, 3)
    dot(x-2,y,6,"white",steel,2)


text(58, 42, "桶盖端的连杆怎么装", 67, bold=True)
text(62, 122, "L01 轻量盖  /  L03 连杆臂  /  M2 双球头连杆", 34, muted)

# Lid plan: rear is on the left and the linkage rides outside at the bottom.
box((42,183,1758,765), "white", border, 23)
text(77,217,"先从上方认位置",38,bold=True)
box((425,293,1380,618), lid_fill, blue, 12, 4)
box((1380,421,1428,490),lid_fill,blue,5)
text(1027,421,"L01 桶盖顶面",39,blue,bold=True,anchor="mm")
text(1450,436,"提盖边",30,blue)
for y in (370, 491):
    line([(430,y-13),(430,y+13)],steel,26)
    box((442,y-15,512,y+15),"#e8b074",orange,4)
    for x in (461,491):
        dot(x,y,5,"white",orange,2)
text(75,319,"后沿两只合页",33,steel,bold=True)
arrow([(323,339),(373,339),(424,367)])
text(78,608,"连杆通往 SG90",30,green,bold=True)
line([(143,686),(569,682)],green,14)
dot(569,682,26,"white",green,8)
dot(569,682,9,steel)
line([(569,654),(569,620)], steel,8)
box((481,543,669,617),arm_fill,orange,6,5)
box((485,603,665,622),"#dd914a",orange,3,4)
for x in (517,628):
    box((x-18,560,x+18,587),"white",orange,13,3)
text(723,507,"L03 底脚压在盖顶",33,orange,bold=True)
arrow([(712,545),(680,545),(638,569)],orange)
text(728,663,"球头和拉杆都在桶外这一侧",34,green,bold=True)
arrow([(708,687),(597,684)],green)
text(1720,709,"从动臂与舵机在同一侧",27,muted,anchor="rt")

# Vertical screw stack for the base of L03.
box((42,795,876,1738),"white",border,23)
label(79,837,"1","两颗 M2.5 固定 L03",orange)
text(79,894,"从盖顶往下穿  ·  两个长槽各上一颗",30,muted)
for x in (233, 440):
    dash((x,1052),(x,1511))
    bolt(x,981)
    arrow([(x+49,1019),(x+49,1094)],orange,4)
text(580,1002,"M2.5×8～12",30,steel,bold=True)
line([(569,1037),(493,1037),(463,1011)],steel,3)
box((145,1114,518,1167),arm_fill,orange,5,4)
for x in (233,440):
    box((x-15,1112,x+15,1169),"white",orange,1,2)
line([(548,1140),(526,1140)],orange,3)
text(566,1119,"L03 底脚长槽",29,orange,bold=True)
box((118,1263,542,1292),lid_fill,blue,5,4)
for x in (233,440):
    box((x-31,1288,x+31,1324),lid_fill,blue,4,3)
    box((x-12,1261,x+12,1326),"white",blue,1,2)
text(564,1270,"盖板和加强孔",29,blue,bold=True)
line([(551,1294),(522,1294)],blue,3)
for x in (233,440):
    box((x-31,1420,x+31,1429),"#a1adba",steel,1,2)
    box((x-8,1418,x+8,1431),"white",steel,0,2)
    nut(x,1489)
text(564,1410,"盖底加平垫",28,steel,bold=True)
text(564,1478,"盖底锁螺母",28,steel,bold=True)
line([(550,1428),(484,1428)],steel,3)
line([(550,1493),(484,1493)],steel,3)
line([(78,1564),(838,1564)],border,2)
text(79,1592,"先松装两颗，对准再均匀收紧。",29,muted)
text(79,1643,"长度按叠层选，盖底螺丝端留出净隙。",29,muted)

# Horizontal stack for the outboard ball. Draw as assembled to show articulation.
box((900,795,1758,1738),"white",border,23)
label(938,837,"2","M2 球头接 L03 竖耳",green)
text(940,894,"沿横孔剖开  ·  从舵机侧穿入球销",30,muted)
text(955,1010,"朝桶内",32,steel,bold=True)
text(1715,1010,"桶外 / 舵机侧",32,green,bold=True,anchor="rt")
# Stud through the ear, with washer and nut on the inboard side.
dash((975,1220),(1715,1220))
box((1177,1067,1235,1381),arm_fill,orange,6,4)
box((1176,1207,1236,1233),"white",orange,0,2)
box((1033,1210,1322,1230),"#b5c2cd",steel,6,3)
for x in range(1038,1134,12):
    line([(x,1210),(x+8,1230)],steel,2)
box((1095,1191,1159,1249),"#8293a2",ink,6,4)
box((1159,1185,1177,1255),"#adbac4",steel,3)
# Washers and nuts are on the clamped stud, not on the articulated cup.
box((1235,1198,1273,1242),"#a7b6c4",steel,3)
dot(1322,1220,51,"white",green,11)
dot(1322,1220,33,"#a7b6c4",steel,4)
dot(1322,1220,9,steel)
text(966,1325,"螺母",29,steel,bold=True)
arrow([(1030,1327),(1115,1272),(1115,1251)],steel)
text(1003,1410,"平垫",29,steel,bold=True)
arrow([(1075,1418),(1169,1358),(1169,1257)],steel)
text(1285,1092,"球头在外侧",30,green,bold=True)
arrow([(1371,1131),(1346,1161),(1330,1186)],green)
text(1269,1376,"L03 竖耳的横孔",29,orange,bold=True)
arrow([(1255,1405),(1207,1405),(1207,1360)],orange)
text(1412,1303,"球杯扣住球头",28,green,bold=True)
arrow([(1485,1293),(1407,1274),(1363,1252)],green)
line([(937,1564),(1722,1564)],border,2)
text(937,1592,"带螺杆球头直接穿孔，通孔球头用 M2 螺丝。",28,muted)
text(937,1643,"锁紧的是球销。装好后球杯仍能自由摆动。",28,muted)

box((42,1769,1758,2009),"white",border,22)
text(76,1807,"装好先手拨",37,bold=True)
text(76,1872,"先断电，让连杆的舵机端脱开，再手抬桶盖检查球杯和螺丝是否蹭壁。",31)
text(76,1930,"确认顺畅后再接回舵盘。M2 长度按你的球头、平垫和螺母实际叠层选。",31,muted)
text(46,2025,"局部示意，配件外形和紧固长度以手上实物为准。",25,muted)

im.save(Path(__file__).with_name("lid-side-ball-joint.png"), optimize=True)
