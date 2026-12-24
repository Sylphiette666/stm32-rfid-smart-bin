"""Build a two-piece adjustable P03 mount for a nominal SG90 envelope.

The parts share XYZ coordinates with X along the length of the bucket,
D (exported as local Y) going inward from P03's inner face, and local Z
relative to the design output axis height. All dimensions are millimetres.
"""
import argparse
from itertools import product
import json
from math import acos, atan2, cos, radians, sin
from pathlib import Path

import cadquery as cq
import trimesh

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
RAIL_X = (15, 45)
CLAMP_X = (-9.5, 34.5)
POST_X = 10.8
RAIL_Z = -16
LATERAL = (-3, 3)
DEPTH = (10, 27)
VERTICAL = (-9, 9)
NOMINAL_DEPTH = 17
MOTOR_WIDTH = 12.2
MOTOR_LENGTH = 22.7
BALL_PLANE = 179


def box(x, d, z, width, depth, height):
    return cq.Solid.makeBox(width, depth, height, cq.Vector(x, d, z))


def cylinder(x, d, z, diameter, length, axis):
    return cq.Solid.makeCylinder(diameter/2, length, cq.Vector(x,d,z), cq.Vector(*axis))


def slot_z(x0,y0,x1,y1,z,diameter,length):
    """Slot defined by the centres of two semicircles in XY."""
    r=diameter/2
    if x0==x1:
        bridge=box(x0-r,y0,z,diameter,y1-y0,length)
    else:
        assert y0==y1
        bridge=box(x0,y0-r,z,x1-x0,diameter,length)
    return bridge.fuse(cylinder(x0,y0,z,diameter,length,(0,0,1)),
                       cylinder(x1,y1,z,diameter,length,(0,0,1)))


def p03_base():
    shelf=box(-21,0,-28,67,39,5)
    back=box(-21,0,-39,75,5,31)
    part=shelf.fuse(back)
    # Braces run under the shelf, inward of both clamp-screw washers.
    for x in (-1,24):
        brace=cq.Workplane("YZ",origin=(x,0,0)).polyline(
            [(4,-38),(35,-27),(4,-27)]
        ).close().extrude(3).val()
        part=part.fuse(brace)
    for x in RAIL_X:
        part=part.cut(cylinder(x,-1,RAIL_Z,3.4,7,(0,1,0)))
    for x in CLAMP_X:
        part=part.cut(slot_z(x,16.5,x,33.5,-29,3.4,7))
    return part.clean()


def servo_seat(window_length,window_width,max_pitch):
    base=box(-16.5,0,-23,58,11.5,5)
    frame=box(-10,0,-19,44.5,5,30)
    part=base.fuse(frame)
    part=part.cut(box(POST_X-window_length/2,-1,-window_width/2,
                      window_length,7,window_width))
    # Open slots deliberately enter the housing window. Small M2 metal
    # washers/nuts clamp each ear across the sides of the slot.
    for s in (-1,1):
        x=POST_X+s*max_pitch/2
        start=min(x,POST_X)
        notch=box(start,-1,-1.25,abs(x-POST_X),7,2.5)
        cutter=notch.fuse(cylinder(x,-1,0,2.5,7,(0,1,0)))
        part=part.cut(cutter)
    for x in CLAMP_X:
        part=part.cut(slot_z(x+LATERAL[0],6.5,x+LATERAL[1],6.5,-24,3.4,7))
    return part.clean()


def load(p):
    return cq.importers.importStep(str(p)).val()


def on_p03(s):
    return s.mirror("XZ").translate((0,186,185))


def at_print_origin(s):
    b=s.BoundingBox()
    return s.translate((-b.xmin,-b.ymin,-b.zmin))


def export_part(name, s, orientation):
    assert s.isValid() and len(s.Solids())==1, name
    step=OUT/f"{name}.step"
    cq.exporters.export(s,str(step))
    assert load(step).isValid()
    stl=OUT/f"{name}.stl"
    cq.exporters.export(at_print_origin(orientation),str(stl),tolerance=.006,angularTolerance=.045)
    m=trimesh.load_mesh(stl)
    assert m.is_watertight and m.is_winding_consistent and len(m.split())==1, name
    assert abs(m.bounds[0,2])<1e-4 and abs(m.volume/s.Volume()-1)<.001, name
    return {"size_mm":m.extents.round(3).tolist(),"volume_mm3":round(s.Volume(),3)}


def overlap(a,b):
    aa,bb=a.BoundingBox(),b.BoundingBox()
    for i in "xyz":
        if min(getattr(aa,i+"max"),getattr(bb,i+"max")) <= max(
                getattr(aa,i+"min"),getattr(bb,i+"min"))+1e-6:
            return 0
    return a.intersect(b).Volume()


def verify(base,holder,window,body):
    assert window[0]>body[0] and window[1]>body[1]
    stand=load(ROOT/"step"/"P03_servo_adjustable_stand.step").translate((0,186,10))
    case_model=box(POST_X-body[0]/2,0,-body[1]/2,body[0],17,body[1])
    assert overlap(case_model,holder)<.001
    upper=load(ROOT/"integrated-pla-20261104"/"step"/"UPPER_INTEGRATED.step")
    wall_checks=0
    for x,d,z in product((-3,0,3),(10,17,27),(-9,0,9)):
        shifted=holder.translate((x,d,0))
        assert overlap(base,shifted)<.001, (x,d,z,"base")
        frame=on_p03(shifted).translate((0,0,z))
        rest=on_p03(base).translate((0,0,z))
        motor=on_p03(case_model.translate((x,d,0))).translate((0,0,z))
        for component in (frame,rest,motor):
            assert overlap(component,stand)<.001, (x,d,z,"P03")
            assert overlap(component,upper)<.001, (x,d,z,"upper")
            wall_checks+=2
        for t in CLAMP_X:
            shank=cylinder(t,d+6.5,-28,3,12,(0,0,1))
            assert overlap(shank,base)<.001 and overlap(shank,shifted)<.001, (x,d,"slider screw")
        for t in RAIL_X:
            shank=on_p03(cylinder(t,-5,RAIL_Z,3,11,(0,1,0))).translate((0,0,z))
            assert overlap(shank,stand)<.001, (z,"rail screw")
    # Same lever geometry as build_lid_fine.py. Check the nominal sphere
    # and rod envelope (not proprietary SG90/Horn shapes) against the mount.
    installed=on_p03(holder.translate((0,NOMINAL_DEPTH,0)))
    rest=on_p03(base)
    sweeps=0
    for q in range(0,71,2):
        phi=radians(20+q)
        x2,z2=46.5+20*cos(phi),185+20*sin(phi)
        dx,dz=x2-5,z2-185
        dist=(dx*dx+dz*dz)**.5
        theta=atan2(dz,dx)+acos((dist*dist+20*20-50*50)/(40*dist))
        x1,z1=5+20*cos(theta),185+20*sin(theta)
        start=cq.Vector(x1,BALL_PLANE,z1)
        end=cq.Vector(x2,BALL_PLANE,z2)
        keep=cq.Solid.makeCylinder(4,50,start,(end-start).normalized())
        balls=(cq.Solid.makeSphere(4,start,angleDegrees1=-90),
               cq.Solid.makeSphere(4,end,angleDegrees1=-90))
        for solid in (keep,*balls):
            for item in (rest,installed,stand):
                assert overlap(solid,item)<.001,(q,"linkage")
                sweeps+=1
    scene=cq.Assembly()
    for name,solid,color in (
        ("P03",stand,(.65,.48,.33)),("A01_base",rest,(.2,.48,.66)),
        ("A02_seat",installed,(.72,.43,.20)),("nominal_servo_case",
         on_p03(case_model.translate((0,NOMINAL_DEPTH,0))),(.22,.64,.50))
    ):
        scene.add(solid,name=name,color=cq.Color(*color))
    scene.export(str(OUT/"P03_SG90_ADAPTER_REFERENCE.step"))
    return {"fit_checks":wall_checks,"linkage_envelope_checks":sweeps,"sweep_deg":[0,70,2]}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--body-length",type=float,default=MOTOR_LENGTH)
    parser.add_argument("--body-width",type=float,default=MOTOR_WIDTH)
    parser.add_argument("--max-ear-pitch",type=float,default=31.0)
    a=parser.parse_args()
    assert 21.5 <= a.body_length <= 24 and 11 <= a.body_width <= 13.2
    assert 28 <= a.max_ear_pitch <= 32
    window=(max(24.2,a.body_length+.8),max(13.6,a.body_width+.8))
    base,seat=p03_base(),servo_seat(*window,a.max_ear_pitch)
    dims={
        "A01_P03_offset_base":export_part("A01_P03_offset_base",base,base.rotate((0,0,0),(1,0,0),90)),
        "A02_SG90_sliding_seat":export_part("A02_SG90_sliding_seat",seat,
                                         seat.rotate((0,0,0),(1,0,0),90))
    }
    checks=verify(base,seat,window,(a.body_length,a.body_width))
    report={"sg90_nominal_body_mm":[a.body_length,a.body_width],
            "shaft_axis_target_xz_mm":[5,185],"linkage_ball_plane_y_mm":BALL_PLANE,
            "window_mm":window,"maximum_ear_screw_centres_mm":a.max_ear_pitch,
            "base_rail_pitch_mm":30,"P03_rail_bolts_mm":3.4,
            "holder_side_adjust_mm":LATERAL,"holder_ear_plane_from_P03_mm":DEPTH,
            "checked_height_adjust_mm":VERTICAL,"parts":dims,**checks,"physical_fit_verified":False}
    (OUT/"cad-check.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
