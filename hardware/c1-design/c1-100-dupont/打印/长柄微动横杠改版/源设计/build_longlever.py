"""Generate the SmartBin C1 long-lever bumper retrofit in the released deck coordinates."""
from pathlib import Path
import argparse
import json
import math
import cadquery as cq
import trimesh

MID_Y = 110.5
MAX_TRAVEL = 2.4
ROOT_Y = 59.3
TIP_Y = 23.8
BEAMS_X = (285.2, 295.1)
BEAM_T = 1.26
BEAM_HEIGHT = 5.6
RAIL_REAR = 300.4
RAIL_FRONT = 311.5
BAR_Z = 11.4
TRIGGER_Z = 18.2
TAB_Y = 20.2
LINK_X = (288.0, 296.0)
SW_X = 263.0
SW_Y = 59.0
SW_SEAT_Z = 15.0
SW_PITCH = 9.5
SW_TIP_Y = SW_Y-25.5
VIEW_COLORS = {
    'deck':(.68,.74,.80),'beam':(.12,.49,.45),'rail':(.67,.32,.36),
    'switch':(.20,.28,.35),'steel':(.42,.53,.62),'nut':(.77,.59,.30),
}

def vector(x,y,z):
    return cq.Vector(float(x),float(y),float(z))

def box(x0,x1,y0,y1,z0,z1):
    return cq.Solid.makeBox(x1-x0,y1-y0,z1-z0,vector(x0,y0,z0))

def roundbox(x0,x1,y0,y1,z0,z1,r):
    return (cq.Workplane('XY').center((x0+x1)/2,(y0+y1)/2)
            .rect(x1-x0,y1-y0).extrude(z1-z0).edges('|Z').fillet(r).val()
            .translate(vector(0,0,z0)))

def zcyl(x,y,z0,z1,r):
    return cq.Solid.makeCylinder(r,z1-z0,vector(x,y,z0))

def xcyl(x0,x1,y,z,r):
    return cq.Solid.makeCylinder(r,x1-x0,vector(x0,y,z),vector(1,0,0))

def tool_bore(x0,x1,y,z,r):
    """Full driver clearance with a 45-degree roof for printing bottom-down."""
    side=r/math.sqrt(2)
    profile=cq.Wire.makePolygon([vector(x0,y-side,z+side),
                                  vector(x0,y+side,z+side),
                                  vector(x0,y,z+2*side)],close=True)
    roof=cq.Solid.extrudeLinear(profile,[],vector(x1-x0,0,0))
    return xcyl(x0,x1,y,z,r).fuse(roof)

def slotx(xmid,y,z0,z1,half_span,r):
    xa,xb=xmid-half_span,xmid+half_span
    return box(xa,xb,y-r,y+r,z0,z1).fuse(zcyl(xa,y,z0,z1,r),zcyl(xb,y,z0,z1,r))

def mirror(solid):
    return solid.mirror('XZ',vector(0,MID_Y,0))

def beam_center_shift(y,disp):
    s=max(0,min(1,(y-TIP_Y)/(ROOT_Y-TIP_Y)))
    return -disp*(1-3*s*s+2*s*s*s)

def leaf(x,disp):
    # The 3 mm shoulder transitions thicken the root gradually.
    samples=sorted({TIP_Y-.22,TIP_Y,ROOT_Y,ROOT_Y+.22,*
                    (TIP_Y+(ROOT_Y-TIP_Y)*i/70 for i in range(1,70))})
    profile=[[],[]]
    for y in samples:
        end_dist=min(y-TIP_Y,ROOT_Y-y)
        shoulder=max(0,1-max(0,end_dist)/3.0)
        wall=BEAM_T/2+.92*shoulder**2
        center=x+beam_center_shift(y,disp)
        profile[0].append((center-wall,y))
        profile[1].append((center+wall,y))
    return (cq.Workplane('XY').polyline(profile[0]+list(reversed(profile[1])))
            .close().extrude(BEAM_HEIGHT).val().translate(vector(0,0,5)))

def fixed_left():
    foot=roundbox(250.0,283.5,54.9,66.1,5,10.6,1.8)
    root=box(280.1,298.0,ROOT_Y,66.1,5,10.6)
    stop=roundbox(293.0,298.0,59.8,65.7,10.55,19.0,1)
    # Short flat contact strip preserves the X=298 datum through the corner fillets.
    stop=stop.fuse(box(296.8,298.0,61.0,64.5,10.5,19.0))
    mount=roundbox(258.8,271.2,46.5,63.8,5,SW_SEAT_Z,1.6)
    result=foot.fuse(root,stop,mount)
    for x in (257,275):
        result=result.cut(zcyl(x,60,4.9,14,1.75))
    for y in (SW_Y,SW_Y-SW_PITCH):
        slot=slotx(SW_X,y,4.9,SW_SEAT_Z+.1,1.65,1.23)
        # Recess keeps the M2 nut and end of the screw above the deck underside.
        pocket=box(SW_X-4.1,SW_X+4.1,y-2.45,y+2.45,4.9,10.8)
        result=result.cut(slot,pocket)
    return result

def mobile_left(disp):
    pad=roundbox(283.55,299.65,16.7,TIP_Y,5,10.6,1.15)
    boss=roundbox(284.3,299.6,16.9,23.6,10.55,BAR_Z,.95)
    geom=pad.fuse(boss)
    for x in LINK_X:
        geom=geom.cut(zcyl(x,TAB_Y,4.8,BAR_Z+.3,1.73))
    return geom.translate(vector(-disp,0,0))

def spring_mount(disp):
    return fixed_left().fuse(mobile_left(disp),*(leaf(x,disp) for x in BEAMS_X)).clean()

def rail():
    item=roundbox(RAIL_REAR,RAIL_FRONT,16,205,BAR_Z,25.3,2.25)
    arm=roundbox(276.6,303.5,SW_TIP_Y-4.2,SW_TIP_Y+4.2,BAR_Z,24.8,1.6)
    link=roundbox(284.2,303.8,16.55,23.85,BAR_Z,17.8,1.1)
    for sub in (arm,mirror(arm),link,mirror(link)):
        item=item.fuse(sub)
    for y in (TAB_Y,2*MID_Y-TAB_Y):
        for x in LINK_X:
            item=item.cut(zcyl(x,y,BAR_Z-.15,18.45,1.75))
    for y in (SW_TIP_Y,2*MID_Y-SW_TIP_Y):
        item=item.cut(xcyl(276.4,279.4,y,TRIGGER_Z,1.78))
        item=item.cut(tool_bore(280.0,312,y,TRIGGER_Z,3.14))
        # Reach the recessed adjuster from the front through the larger bore.
        item=item.cut(box(277.1,280.1,y-2.9,y+2.9,TRIGGER_Z-3.20,25.5))
    return item.clean()

def micro_left(travel):
    body=roundbox(SW_X-2.5,SW_X+7.7,SW_Y-14.7,SW_Y+5.1,SW_SEAT_Z,SW_SEAT_Z+6.4,.9)
    for y in (SW_Y,SW_Y-SW_PITCH):
        body=body.cut(zcyl(SW_X,y,SW_SEAT_Z-.1,SW_SEAT_Z+6.6,1.175))
    for y in (SW_Y+3.5,SW_Y-5.3,SW_Y-12.6):
        body=body.fuse(box(SW_X-6.1,SW_X-2.4,y-.8,y+.8,17.4,17.8))
    tip_x=274.85-max(0,travel-.40)
    pts=[(270.48,61.35),(270.83,61.35),(tip_x,SW_TIP_Y),
         (tip_x-0.35,SW_TIP_Y),(270.48,61.2)]
    leaf=(cq.Workplane('XY').polyline(pts).close().extrude(3.4).val()
          .translate(vector(0,0,TRIGGER_Z-1.7)))
    return body.clean(),leaf

def z_hex_nut(x,y,z0,z1,r,minor):
    s=cq.Workplane('XY').center(x,y).polygon(6,2*r).extrude(z1-z0).val().translate(vector(0,0,z0))
    return s.cut(zcyl(x,y,z0-.1,z1+.1,minor))

def trigger_left(travel):
    y=SW_TIP_Y
    tip=xcyl(275.25,285.65,y,TRIGGER_Z,1.47)
    cap=xcyl(284.25,286.25,y,TRIGGER_Z,2.59)
    tool=cq.Plane(origin=vector(285.5,y,TRIGGER_Z),xDir=vector(0,1,0),normal=vector(1,0,0))
    cap=cap.cut(cq.Workplane(tool).polygon(6,2.6).extrude(1).val())
    screw=tip.fuse(cap).clean().translate(vector(-travel,0,0))
    plane=cq.Plane(origin=vector(277.45,y,TRIGGER_Z),xDir=vector(0,0,1),normal=vector(1,0,0))
    nut=cq.Workplane(plane).polygon(6,6.25).extrude(2.30).val()
    nut=nut.cut(xcyl(277.35,279.9,y,TRIGGER_Z,1.46)).translate(vector(-travel,0,0))
    return screw,nut

def screw_models():
    out={}
    for suffix,y in [('Left',60),('Right',161)]:
        for i,x in enumerate((257,275),1):
            cap=zcyl(x,y,10.56,12.25,2.65)
            out[f'M3_Deck_{suffix}_{i}']=(cap.fuse(zcyl(x,y,-4,10.7,1.45)),'steel')
            out[f'M3_Deck_Locknut_{suffix}_{i}']=(z_hex_nut(x,y,-3.25,-.35,3.1,1.4),'nut')
    for suffix,y in [('Left',TAB_Y),('Right',2*MID_Y-TAB_Y)]:
        for i,x in enumerate(LINK_X,1):
            cap=zcyl(x,y,17.77,19.51,2.62)
            out[f'M3_Link_{suffix}_{i}']=(cap.fuse(zcyl(x,y,1.7,17.9,1.44)),'steel')
            out[f'M3_Link_Locknut_{suffix}_{i}']=(z_hex_nut(x,y,2.23,4.75,3.06,1.4),'nut')
    for suffix,flip in [('Left',False),('Right',True)]:
        for i,y in enumerate((SW_Y,SW_Y-SW_PITCH),1):
            cap=zcyl(SW_X,y,21.33,22.51,1.62)
            shank=cap.fuse(zcyl(SW_X,y,7.35,21.5,.96))
            nut=z_hex_nut(SW_X,y,9.20,10.78,2.18,.9)
            out[f'M2_Switch_{suffix}_{i}']=(mirror(shank) if flip else shank,'steel')
            out[f'M2_Switch_Nut_{suffix}_{i}']=(mirror(nut) if flip else nut,'nut')
    return out

def assembly_view(path,source,parts,t=0):
    assembly=cq.Assembly(name='SmartBin_C1_LongLever_Bumper')
    add=lambda n,s,k:assembly.add(s,name=n,color=cq.Color(*VIEW_COLORS[k]))
    deck=source['01_Deck_C1_100'].intersect(box(242,281,8,213,-.1,5.05))
    add('Original_Deck_Front',deck,'deck')
    add('13B_Front_Bumper_LongLever',parts['13B_Front_Bumper_LongLever'].translate(vector(-t,0,0)),'rail')
    left=spring_mount(t)
    add('14B_Left_PETG_Flexure',left,'beam')
    add('15B_Right_PETG_Flexure',mirror(left),'beam')
    body,flipper=micro_left(t)
    screw,nut=trigger_left(t)
    for suffix,flip in [('Left',False),('Right',True)]:
        for prefix,shape,color in [('Switch_Body',body,'switch'),('Long_Lever',flipper,'steel'),
                                   ('M3_Trigger',screw,'steel'),('M3_Trigger_Nut',nut,'nut')]:
            add(f'{prefix}_{suffix}',mirror(shape) if flip else shape,color)
    for n,(shape,key) in screw_models().items():
        # Link screws move with the bar. The mounts and switches are fixed.
        if n.startswith('M3_Link'):
            shape=shape.translate(vector(-t,0,0))
        add(n,shape,key)
    assembly.save(str(path))

def print_mesh(shape,path):
    bounds=shape.BoundingBox()
    print_pose=shape.translate(vector(-bounds.xmin,-bounds.ymin,-bounds.zmin))
    cq.exporters.export(print_pose,str(path),tolerance=.045,angularTolerance=.16)
    stl=trimesh.load_mesh(path,process=True)
    assert stl.is_watertight and stl.body_count==1 and stl.volume>1,(path.name,stl.body_count)
    return {'件数':1,'包络_mm':[round(float(v),4) for v in stl.extents],
            '体积_mm3':round(float(stl.volume),3),'三角网格面数':len(stl.faces),'封闭':True}

def vol(a,b):
    u,v=a.BoundingBox(),b.BoundingBox()
    if any(min(getattr(u,k+'max'),getattr(v,k+'max'))-max(getattr(u,k+'min'),getattr(v,k+'min'))<1e-5 for k in 'xyz'):
        return 0.0
    return round(a.intersect(b).Volume(),5)

def check(parts,source):
    press=[]
    original={n:s for n,s in source.items() if n[:2] not in ('13','14','15')}
    left_fix=fixed_left()
    for t in (0,1.2,MAX_TRAVEL,2.55):
        front=parts['13B_Front_Bumper_LongLever'].translate(vector(-t,0,0))
        bend=spring_mount(t)
        pieces={'bar':front,'left':bend,'right':mirror(bend)}
        hit=[]
        for a,lshape in pieces.items():
            for b,oshape in original.items():
                v=vol(lshape,oshape)
                if v>.001:
                    hit.append([a,b,v])
        body,_=micro_left(t)
        for a,shape in [('left_switch',body),('right_switch',mirror(body))]:
            for n,s in original.items():
                v=vol(shape,s)
                if v>.001:hit.append([a,n,v])
            v=vol(front,shape)
            if v>.001:hit.append(['bar',a,v])
        separate=[]
        for a,s in [('left',left_fix),('right',mirror(left_fix))]:
            value=vol(front,s)
            if value>.001:separate.append([a,value])
        press.append({'后移_mm':t,'原有零件干涉_mm3':hit,'硬限位交叠_mm3':separate})
        assert not hit,(t,hit)
        if t<=MAX_TRAVEL:
            assert not separate,(t,separate)
        else:
            assert len(separate)==2,(t,separate)
    assert abs((RAIL_REAR-298)-MAX_TRAVEL)<1e-8
    skew={}
    span=2*(MID_Y-TAB_Y)
    for first in ('left','right'):
        samples=[]
        for peak,far in [(2.85,.20),(3.15,.20)]:
            l,r=(peak,far) if first=='left' else (far,peak)
            angle=math.degrees(math.asin((r-l)/span))
            pivot=vector(RAIL_REAR,MID_Y,0)
            skewed=parts['13B_Front_Bumper_LongLever'].rotate(pivot,pivot+vector(0,0,1),angle)
            skewed=skewed.translate(vector(-(l+r)/2,0,0))
            # Each leaf is deformed by its station translation in this clearance check.
            # Leaf-end rotation and material strains under corner hits are not solved here.
            trial={'bar':skewed,'left':spring_mount(l),'right':mirror(spring_mount(r))}
            old_hits=[[n,k,v] for n,s in trial.items() for k,old in original.items()
                      if (v:=vol(s,old))>.001]
            stop_hits=[[side,v] for side,limit in [('left',left_fix),('right',mirror(left_fix))]
                       if (v:=vol(skewed,limit))>.001]
            switch_body=micro_left(0)[0]
            body_hits=[a for a,b in [('left',switch_body),('right',mirror(switch_body))]
                       if vol(skewed,b)>.001]
            samples.append({'靠撞击端_mm':peak,'远端_mm':far,
                            '横杠偏角_deg':round(angle,4),'原零件干涉_mm3':old_hits,
                            '硬挡交叠_mm3':stop_hits,'开关本体碰撞':body_hits})
            assert not old_hits and not body_hits,(first,peak,old_hits,body_hits)
            assert bool(stop_hits)==(peak>3) and all(s[0]==first for s in stop_hits),(first,peak,stop_hits)
        skew[first]=samples
    nominal_bending=3*BEAM_T*MAX_TRAVEL/(ROOT_Y-TIP_Y)**2
    return {
        '底板复用M3孔位_xy_mm':[[257,60],[275,60],[257,161],[275,161]],
        '横杠名义止挡行程_mm':MAX_TRAVEL,
        '原车面板至新横杠前缘静止距_mm':round(RAIL_FRONT-289.4,2),
        '运动扫掠':press,'模拟两侧偏压':skew,'弹片单梁有效跨距_mm':ROOT_Y-TIP_Y,
        '梁平面厚和竖高_mm':[BEAM_T,BEAM_HEIGHT],
        '满行程名义弯曲应变':round(nominal_bending,5),
        '弹性模型':'按固定导向梁估算的名义表面弯曲应变，圆角、轴向约束、层间接合及实物疲劳待验证',
        '长柄开关安装孔距及附件受力点_mm':[SW_PITCH,25.5],
        '长柄开关模型':'开关厚度、自由位置、动作位置和允许过行程按实物确认',
        '实物已试装':False,
    }

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original_step',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    source_assy=cq.Assembly.importStep(str(args.original_step))
    shapes={n:o.obj.moved(o.loc) for n,o in source_assy.objects.items() if o.obj is not None}
    left=spring_mount(0)
    parts={'13B_Front_Bumper_LongLever':rail(),'14B_Left_PETG_Flexure':left,'15B_Right_PETG_Flexure':mirror(left)}
    report=check(parts,shapes)
    out=args.output
    report['STL']={n:print_mesh(s,out/(n+'.stl')) for n,s in parts.items()}
    assembly_view(out/'C1_100_长柄微动横杠_装配.step',shapes,parts)
    assembly_view(out/'C1_100_长柄微动横杠_按到底.step',shapes,parts,MAX_TRAVEL)
    (out/'机械校验.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))
