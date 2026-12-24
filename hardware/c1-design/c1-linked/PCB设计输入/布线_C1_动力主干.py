"""Plan and verify the C1 power and motor routes before routing the signal nets."""

import argparse
from dataclasses import dataclass
from itertools import combinations
from math import hypot

from 编排_C1_工程 import PCB_UUID, STATE, run, write


TOP, BOTTOM = 1, 2
CLEARANCE = .24


@dataclass(frozen=True)
class Trace:
    net: str
    layer: int
    width: float
    a: tuple
    b: tuple


@dataclass(frozen=True)
class Via:
    net: str
    xy: tuple
    diameter: float = .8
    drill: float = .4


def to_board(p):
    return p[0] - 18, p[1] - 56


def to_mil(v):
    return round(v / .0254, 4)


def to_chassis(x, y):
    return x * .0254 + 18, y * .0254 + 56


def point_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    if not (dx or dy):
        return hypot(p[0] - a[0], p[1] - a[1])
    along = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return hypot(p[0] - a[0] - dx * along, p[1] - a[1] - dy * along)


def cross(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def segment_distance(a, b, c, d):
    if cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0:
        return 0
    return min(point_segment(a,b1,b2) for a,b1,b2 in ((a,c,d),(b,c,d),(c,a,b),(d,a,b)))


def pad_bbox(p):
    px, py = to_chassis(p["x"], p["y"])
    dx, dy = (p[key] * .0254 for key in ("width", "height"))
    if p.get("shape", [None])[0] == "OVAL":
        hole = p.get("hole")
        if hole and hole[0] == "SLOT":
            dx, dy = (hole[2] * .0254 + .5, hole[1] * .0254 + .75)
    if p.get("rotation", 0) % 180 == 90:
        dx, dy = dy, dx
    return (px - dx/2, py - dy/2, px + dx/2, py + dy/2)


def segment_box(a, b, box):
    x0, y0, x1, y1 = box
    if any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in (a,b)):
        return 0
    points = ((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))
    return min(segment_distance(a,b,c,d) for c,d in zip(points,points[1:]))


def plan(diagram):
    by_pin = {(c["designator"], p["padNumber"]):p for c in diagram["components"] for p in c["pads"]}
    traces, vias = [], []

    def pad(ref, number, net):
        p = by_pin[(ref, number)]
        assert p["net"] == net, (ref, number, p["net"], net)
        return to_chassis(p["x"],p["y"])

    def wire(net, layer, width, *points):
        for a, b in zip(points,points[1:]):
            if hypot(a[0]-b[0],a[1]-b[1]) > .03:
                traces.append(Trace(net,layer,width,a,b))

    bat = "VBAT_SW"
    j1 = pad("J1","1",bat)
    j2 = pad("J2","1",bat)
    wire(bat,BOTTOM,3,j1,(j1[0]+2.6,58.3),(j2[0]-2.8,58.3),j2)

    supply = "5V_BUS"
    back = pad("J2","3",supply)
    servo = pad("J5","2",supply)
    vm = pad("M04","L01",supply)
    wire(supply,BOTTOM,3,back,(back[0],67.4),(back[0]+1.6,69.0),(servo[0]-1.6,69.0),
         (servo[0],67.4),servo)
    wire(supply,BOTTOM,2.25,(vm[0],69.0),(vm[0],74.25))
    wire(supply,BOTTOM,1.3,(vm[0],74.25),vm)

    gnd="GND"
    bat_ground, buck_in_ground = pad("J1","2",gnd),pad("J2","2",gnd)
    buck_out_ground, servo_ground = pad("J2","4",gnd),pad("J5","1",gnd)
    m04_inner, m04_outer = pad("M04","L03",gnd),pad("M04","L08",gnd)
    wire(gnd,BOTTOM,2.8,bat_ground,(bat_ground[0],64.9),(bat_ground[0]+1.3,66.2),
         (buck_in_ground[0]-1.3,66.2),(buck_in_ground[0],64.9),buck_in_ground)
    wire(gnd,TOP,2.8,buck_in_ground,(buck_in_ground[0],65.2),(buck_in_ground[0]+1.3,66.5),
         (buck_out_ground[0]-1.3,66.5),(buck_out_ground[0],65.2),buck_out_ground)
    wire(gnd,BOTTOM,2.8,buck_out_ground,(buck_out_ground[0],65.7),(servo_ground[0],65.7),servo_ground)
    wire(gnd,TOP,2.2,m04_outer,(m04_outer[0],70.0),(servo_ground[0],69.8),servo_ground)
    wire(gnd,TOP,2.0,m04_inner,(m04_inner[0],80.6),(m04_outer[0],80.6),m04_outer)

    for net, module_pin, jack, jack_pin, vertices in (
        ("MOTOR_A1","L04","J3","1",((141.23,76.23),(140,75.0),(126.80,75.0),(123.97,72.17))),
        ("MOTOR_A2","L05","J3","2",((143.77,75),(141.87,73.10),(129.83,73.10),(127.93,71.20))),
        ("MOTOR_B2","L06","J4","2",((146.31,75),(141.43,70.12))),
    ):
        wire(net,TOP,1.0,pad("M04",module_pin,net),*vertices,pad(jack,jack_pin,net))
    b1="MOTOR_B1"
    crossing=(137.47,71.55)
    wire(b1,BOTTOM,1.0,pad("M04","L07",b1),(148.85,75.45),(144.95,71.55),crossing)
    wire(b1,TOP,1.0,crossing,pad("J4","1",b1))
    vias.append(Via(b1,crossing))
    return traces,vias


def validate(diagram, traces, vias):
    conflicts=[]
    for part in diagram["components"]:
        for p in part["pads"]:
            net = p["net"]
            layer = p["layer"]
            box=pad_bbox(p)
            label=f'{part["designator"]}.{p["padNumber"]}'
            for route in traces:
                if net == route.net or layer not in (12,route.layer):
                    continue
                gap=segment_box(route.a,route.b,box)-route.width/2
                if gap<CLEARANCE:
                    conflicts.append((label,route.net,route.layer,route.a,route.b,round(gap,3)))
            for via in vias:
                if net!=via.net and segment_box(via.xy,via.xy,box)-via.diameter/2<CLEARANCE:
                    conflicts.append((label,"via",via.net,via.xy))
    for a,b in combinations(traces,2):
        if a.net!=b.net and a.layer==b.layer:
            gap=segment_distance(a.a,a.b,b.a,b.b)-(a.width+b.width)/2
            if gap<CLEARANCE:
                conflicts.append((a,b,round(gap,3)))
    for v in vias:
        for route in traces:
            if v.net!=route.net:
                gap=point_segment(v.xy,route.a,route.b)-(v.diameter+route.width)/2
                if gap<CLEARANCE:
                    conflicts.append((v,route,round(gap,3)))
    return conflicts


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true",help="write the geometrically clear routes to PCB1")
    args=parser.parse_args()
    diagram=run("pcb","dump","--include-copper",doc=PCB_UUID,plain=True)
    assert len(diagram["components"])==126, "Use the populated C1 board"
    traces,vias=plan(diagram)
    conflicts=validate(diagram,traces,vias)
    if conflicts:
        for problem in conflicts:
            print(problem)
        raise SystemExit("Power route geometry requires adjustment.")
    out={"tracks":[t.__dict__ for t in traces],"vias":[v.__dict__ for v in vias]}
    write(STATE/"power_route_plan.json",out)
    print(len(traces),"verified power/return/motor segments",flush=True)
    if not args.apply:
        return
    for t in traces:
        a,b=to_board(t.a),to_board(t.b)
        run("pcb","track","--net",t.net,"--layer",t.layer,"--width",to_mil(t.width),
            "--x1",to_mil(a[0]),"--y1",to_mil(a[1]),"--x2",to_mil(b[0]),"--y2",to_mil(b[1]),doc=PCB_UUID)
    for v in vias:
        x,y=to_board(v.xy)
        run("pcb","via","--net",v.net,"--x",to_mil(x),"--y",to_mil(y),"--diameter",to_mil(v.diameter),
            "--hole",to_mil(v.drill),doc=PCB_UUID)
    for net in sorted({t.net for t in traces}):
        run("pcb","track-lock","--net",net,doc=PCB_UUID)
    print("Critical routes written and locked.",flush=True)


if __name__=="__main__":
    main()
