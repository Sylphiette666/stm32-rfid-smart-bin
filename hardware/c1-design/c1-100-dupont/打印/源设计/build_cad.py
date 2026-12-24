"""Build SmartBin C1 100 mm, assembly axes in mm, +X forward, bottom Z0."""
from pathlib import Path
import json
import math
import cadquery as cq
import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT.parents[1] / 'stm32-rfid-smart-bin/hardware/mechanical/print-backup'
DATA = ROOT / '装配与核验'
PRINT = ROOT / '源设计/零件STL'
PRINT.mkdir(parents=True, exist_ok=True)
DATA.mkdir(exist_ok=True)
def box(x, y, z, a, b, h):
    return cq.Solid.makeBox(a, b, h, cq.Vector(x,y,z))
def roundbox(x,y,z,a,b,h,r=2):
    return cq.Workplane('XY').box(a,b,h,centered=False).edges('|Z').fillet(r).translate((x,y,z)).val()
def cyl(x, y, z, r, h, axis=(0,0,1)):
    return cq.Solid.makeCylinder(r, h, cq.Vector(x,y,z), cq.Vector(*axis))
def capsule(x1,y1,x2,y2,z,width,h):
    p, q = np.array([x1,y1]), np.array([x2,y2])
    length=np.linalg.norm(q-p)
    if length < 1e-7: return cyl(x1,y1,z,width/2,h)
    a,b = (p+q)/2
    ang = math.degrees(math.atan2(*(q-p)[::-1]))
    return cq.Workplane('XY').center(a,b).slot2D(length+width,width,ang).extrude(h).translate((0,0,z)).val()
def join(*shapes):
    return shapes[0].fuse(*shapes[1:]).clean() if len(shapes)>1 else shapes[0]
def subtract(shape,*tools):
    return shape.cut(*tools).clean() if tools else shape
def through(centres,r,z=-3,h=25):
    return [cyl(x,y,z,r,h) for x,y in centres]
def step(name):
    return cq.importers.importStep(str(LEGACY/name)).val()
def tube(x,y,z,outer,inner,h):
    return subtract(cyl(x,y,z,outer,h),cyl(x,y,z-.1,inner,h+.2))
def rib_y(x,y,z,depth,height,width):
    """Right-angle rib across the YZ plane, against a plate on the X side."""
    return cq.Workplane('XZ',origin=(x,y+width, z)).polyline([(0,0),(depth,0),(depth,height)]).close().extrude(width).val()
def mesh_for(s):
    v,f=s.tessellate(.045,.10)
    m=trimesh.Trimesh(np.array([p.toTuple() for p in v]),f,process=True)
    m.remove_unreferenced_vertices()
    if not m.is_watertight:
        m.merge_vertices(digits_vertex=5)
    assert m.is_watertight and m.is_winding_consistent and m.volume>0
    return m
def save_json(name,value):
    (DATA/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
parts={}
parts_fr={}
bom={}
def add(name,shape,rotation=None,group=2,qty=1,alternative=False):
    shape=shape.clean()
    assert len(shape.Solids())==1 and shape.isValid(), name
    parts[name]=shape
    mesh=mesh_for(shape)
    if rotation:
        for angle,axis in rotation: mesh.apply_transform(trimesh.transformations.rotation_matrix(math.radians(angle),axis))
    mesh.apply_translation(-mesh.bounds[0])
    mesh.export(PRINT/(name+'.stl'))
    reread=trimesh.load_mesh(PRINT/(name+'.stl'),process=True)
    assert reread.is_watertight and reread.is_winding_consistent and len(reread.split(only_watertight=False))==1, name
    bom[name]={'盘':group,'数量':qty,'可选件':alternative,'封闭实体':True,'三角数':len(reread.faces),
               '打印方向包络_mm':np.round(reread.extents,3).tolist(), '装配体积_mm3':round(shape.Volume(),2)}
    print(name, bom[name]['打印方向包络_mm'], flush=True)
pcb_origin = (46, 69)
pcb_size = 100
pcb_hole_inset = 6
pcb_seat_z = 27
pcb_thickness = 1.6
pcb_post_top_r = 4
pcb_drill_r = 1.7
pcb_post_base_r = 6.6
pcb_post_taper_z = 4.9
pcb_post_taper_h = 6.4
pcb_posts = [(pcb_origin[0] + dx, pcb_origin[1] + dy)
             for dx in (pcb_hole_inset, pcb_size - pcb_hole_inset)
             for dy in (pcb_hole_inset, pcb_size - pcb_hole_inset)]
upper_cols=[(30,25),(30,195),(250,25),(250,195)]
motor_holes=[(x,y) for x in (76,116) for y in (8,20,200,212)]
battery_holes=[(x,y) for x in (135.1,216.9) for y in (15,45)]
strap_centres=[(x,y) for x in (164,192) for y in (8.2,51.6)]
strap_slots=[capsule(x-9.3,y,x+9.3,y,-2,3.4,16) for x,y in strap_centres]
buck_holes=[(188,196),(217,179)]
buck_base_holes=[(185,180),(220,195)]
speaker_holes=[(255,94),(255,146)]
track_holes=[(185,80.25),(185,139.75)]
caster_holes=[(240,90),(240,130)]
nose_holes=[(265,183),(265,203)]
bumper_holes=[(x,y) for x in (257,275) for y in (60,161)]
drills=([(x,y,pcb_drill_r) for x,y in pcb_posts]
        +[(x,y,1.7) for x,y in motor_holes+speaker_holes+track_holes+bumper_holes+nose_holes]
        +[(x,y,1.4) for x,y in battery_holes+buck_base_holes+buck_holes]+[(x,y,2.65) for x,y in caster_holes])
# Start with the prior serviceable platform envelope and its four existing upper mounts.
# Reinforce mounting and strap passages down to the underside of the original relief pockets.
deck=step('step/P01_light.step')
patches=[cyl(x,y,0,r+3.4,5) for x,y,r in drills]
patches += [roundbox(x-14,y-4.3,0,28,8.6,5,2) for x,y in strap_centres]
for x,y in pcb_posts:
    taper_top = pcb_post_taper_z + pcb_post_taper_h
    patches += [cq.Solid.makeCone(pcb_post_base_r,pcb_post_top_r,pcb_post_taper_h,
                                 cq.Vector(x,y,pcb_post_taper_z)),
                cyl(x,y,taper_top-.4,pcb_post_top_r,pcb_seat_z-taper_top+.4)]
profile=step('step/P01_full.step')
inside=[p.intersect(profile) for p in patches if p.BoundingBox().zmax<=5.00001]
outside=[p for p in patches if p.BoundingBox().zmax>5.00001]
deck=join(deck,*inside,*outside)
motor_windows=[box(87,yy+side*10.5-2,-1,18,4,7) for yy in (14,206) for side in (-1,1)]
drill_length = pcb_seat_z + 2
deck=subtract(deck,*[cyl(x,y,-1,r,drill_length) for x,y,r in drills],*strap_slots,*motor_windows)

# Check the bores, coplanar lands and the unobstructed volume under the PCB.
# The component envelope stops 0.1 mm short of Z5 and excludes each pillar transition.
legacy_posts = [(24,62),(168,62),(24,176),(168,176),(124,104),(88,133)]
for x, y in legacy_posts:
    assert deck.intersect(cyl(x,y,5.1,4,pcb_seat_z-5.1)).Volume() < .002, (x,y)
for x, y in pcb_posts:
    assert deck.intersect(cyl(x,y,0,pcb_drill_r-.01,pcb_seat_z)).Volume() < .002, (x,y)
    bearing_sample = tube(x,y,pcb_seat_z-.1,pcb_post_top_r-.02,pcb_drill_r+.02,.1)
    assert abs(deck.intersect(bearing_sample).Volume()-bearing_sample.Volume()) < .002, (x,y)
board = box(*pcb_origin,pcb_seat_z,pcb_size,pcb_size,pcb_thickness)
board = subtract(board,*through(pcb_posts,1.6,pcb_seat_z-.1,pcb_thickness+.2))
footroom = box(*pcb_origin,5.1,pcb_size,pcb_size,pcb_seat_z-5.1)
footroom = subtract(footroom,*through(pcb_posts,pcb_post_base_r+.05,4.9,pcb_seat_z-4.8))
assert deck.intersect(footroom).Volume() < .002

# Two tie straps fasten to the platform itself. Removable tray walls only locate the battery shell.
tray=roundbox(132,4.2,5,88,50.8,2,2.4)
ends=[roundbox(132,10,6.5,5.5,40,7,1.2),
      roundbox(214.5,10,6.5,5.5,12,7,1.2),roundbox(214.5,38,6.5,5.5,12,7,1.2)]
sides=[roundbox(x,y,6.5,w,3.6,4.5,1.2) for x,w in ((139,13),(176,4),(204,9)) for y in (6.1,50.3)]
tray=join(tray,*ends,*sides)
tray=subtract(tray,*strap_slots,*through(battery_holes,1.4,4,12),*[cyl(x,y,9,2.55,7) for x,y in battery_holes])
add('02_Battery_Tray',tray)
# Independent buck carrier: holes for the board have space underneath the carrier for M2.5 nuts.
buck=join(roundbox(181,176.8,5,43,21.4,2,1.4),*[cyl(x,y,6.8,3.3,5.2) for x,y in buck_holes])
buck=subtract(buck,*through(buck_holes+buck_base_holes,1.4,4,12))
# Module fasteners go all the way through carrier and deck; pockets in deck let the bolt end be serviced.

add('01_Deck_C1_100',deck,[(90,(1,0,0)),(45,(0,0,1))],1)
add('03_Buck_Carrier',buck)
# Speaker front points +X. Grid openings go through the panel, with an unobstructed acoustic centre.
spk=join(roundbox(247,89,5,29,62,3.5,2.2),box(263,89,8,3.6,62,44),
         rib_y(250,89.5,8,13,16,3),rib_y(250,147,8,13,16,3))
grid=[cyl(262,y,z,1.7,7,(1,0,0)) for y in range(104,137,4) for z in range(14,47,4)
      if math.hypot(y-120,z-30)<=15.5]
spk=subtract(spk,*grid,*through(speaker_holes,1.7,4,8),
             *[cyl(262,y,30,1.7,7,(1,0,0)) for y in (96,144)],*through(speaker_holes,3.9,8.5,50))
add('04_Speaker_Panel',spk)
add('05_Speaker_StandOff_3mm',tube(260,96,30,3.5,1.7,3),None,2,2)
# The printed stand-offs above are modelled in printable local Z, not installed orientation.
parts_fr['05_Speaker_StandOff_3mm'] = [tube(0,0,0,3.5,1.7,3).rotate((0,0,0),(0,1,0),90).translate((260,y,30)) for y in (96,144)]

# Replaceable drive brackets. Preserve the measured, mirrored T-slot bearing core from the preceding STEP.
for side,yy,name in [('LEFT',14,'06_Motor_Left'),('RIGHT',206,'07_Motor_Right')]:
    old=step('motor-existing-holes-20261102/step/D06_SEAT_'+side+'_ASSEMBLY.step')
    core=old.intersect(box(82,yy+(-13 if side=='LEFT' else -15),-26,28,28,12)).clean()
    ybase=yy-12
    carrier=join(core,roundbox(71,ybase,-3.5,50,24,3.5,3),
                 box(82,yy-11.8,-22.6,3.4,23.6,19.6),box(106.6,yy-11.8,-22.6,3.4,23.6,19.6))
    # Against repeated wheel-side loads the vertical cheeks transition into the top flange via gussets.
    for xx in (77,110):
        # Straight tapered buttress; +X triangle at left, mirrored at right.
        for yedge in (ybase+1.2,ybase+19):
            xz=[(xx,-3.2),(xx+5,-3.2),(xx+5,-12)] if xx<90 else [(xx,-12),(xx,-3.2),(xx+5,-3.2)]
            g=cq.Workplane('XZ',origin=(0,yedge+3.6,0)).polyline(xz).close().extrude(3.6).val()
            carrier=join(carrier,g)
    carrier=subtract(carrier,*through([(x,y) for x,y in motor_holes if abs(y-yy)<12],1.7,-4,6),
                     *[box(87,yy+off-2,-22,18,4,25) for off in (-10.5,10.5)])
    carrier=subtract(carrier,*through([(x,y) for x,y in motor_holes if abs(y-yy)<12],3.85,-17,13.5))
    # Nominal contact area and T-slot geometry at the underside, including the wheel-facing thin lip.
    lower_band=box(82,yy-16,-25.05,28,32,2.45)
    assert core.intersect(lower_band).cut(carrier).Volume()<.001
    add(name,carrier,[(180,(1,0,0))])

# Caster uses steel OD5 sleeves crossing deck, seat and H shim. The load-carrying ribs remain broad.
caster=join(roundbox(227,82,-41,26,56,5,4),roundbox(227,82,-4,26,56,4,4),
            box(229,88,-37,3.5,44,34),box(247.5,88,-37,3.5,44,34),
            *[cyl(x,y,-39,6.3,37) for x,y in caster_holes])
caster=subtract(caster,*through(caster_holes,2.65,-42,44))
add('08_Caster_Wide_Saddle',caster,[(90,(0,1,0))])
for height in (3,4,5):
    shim=subtract(roundbox(228,82,-41-height,24,56,height,4),
                  *through(caster_holes,2.65,-48,10))
    add(f'09_Caster_H{height}',shim,group=3 if height!=4 else 2,alternative=(height!=4))

# Twin pillars share a cross beam and are compressed by the same two mounting bolts.
# The PCB bears on the ends (not its components) and can be lowered with equal paired shims.
track=join(roundbox(178,73.25,-5,14,73.5,5,3.5),
           box(182.7,80.25,-27,4.6,59.5,23),
           *[cyl(x,y,-43.4,5.4,39.4) for x,y in track_holes],
           *[cq.Solid.makeCone(5.4,7,11,cq.Vector(x,y,-16)) for x,y in track_holes])
track=subtract(track,*through(track_holes,1.7,-45,47))
add('10_Line_Tracker_Crossbeam',track,[(180,(1,0,0))])
add('11_Tracker_Shims_08mm',tube(185,80.25,-44.2,4.4,1.7,.8),group=3,qty=2,alternative=True)

# Nose detector board rests on an open ledge; a narrow replaceable nylon tie retains the rear half.
ir=join(roundbox(261,179.8,5,18.5,28,4,2),
        roundbox(262,181,8.8,2.6,25.7,5,1),box(264.3,180.3,8.8,12,2.1,3.6),
        box(264.3,205.4,8.8,12,2.1,3.6))
ir=subtract(ir,cyl(265,183,4,1.7,11),capsule(263.5,203,266.5,203,4,3.4,11),
            *[capsule(270,y,272.8,y,4,2.1,7) for y in (182.6,205.1)])
# Create clearance underneath the two tie passages and an underside channel to actually thread the tie.
ir=subtract(ir,cyl(265,183,9,3.5,12),capsule(263.5,203,266.5,203,9,7,12))
ir=subtract(ir,roundbox(269.1,181.8,4.9,5.1,24.5,1.4,.5))
add('12_Obstacle_Open_Bracket',ir)

# Obstacle bar with two through guide rod stations, independent threaded switch flags and sacrificial tangs.
guide_y=[60,161]
trigger_y=[48.8,172.2]
bar=roundbox(285,44,7,11.8,135,15,2.1)
for y in guide_y:
    bar=join(bar,box(283.3,y-4.4,8.7,2.4,8.8,8.6))
bar=subtract(bar,*[cyl(282,y,14 if y in guide_y else 17.2,1.7,16,(1,0,0)) for y in guide_y+trigger_y],
             *[cyl(288.9,y,14 if y in guide_y else 17.2,3.0,9,(1,0,0)) for y in guide_y+trigger_y])
add('13_Front_Bumper_Bar',bar,[(90,(0,1,0))])
for y,ytr,name in zip(guide_y,trigger_y,('14_Front_Bumper_Left','15_Front_Bumper_Right')):
    # Support shelves and their slots admit the two screws of an actual switch. Mount orientation is
    # adjustable along X; exact lever reach and stroke are set by a separate M3 contact screw at ytr.
    low=min(y,ytr)-4.3
    lng=abs(ytr-y)+8.6
    foot=roundbox(250.5,low,5,29.3,lng,3.3,2)
    guide=box(267.5,y-4.6,8,9.8,9.2,9.8)
    stop=box(274.7,y+(-8.5 if y<100 else 4.6),8,7.3,3.9,8.6)
    shelf=box(251.8,ytr-3.7,11.4,23,7.4,2.8)
    endlegs=[box(xx,ytr-3.55,8,2.3,7.1,4.1) for xx in (251.8,272.5)]
    g=join(foot,guide,stop,shelf,*endlegs)
    g=subtract(g,*through([(257,y),(275,y)],1.7,4,5.1),
               cyl(267,y,14,1.85,12,(1,0,0)),
               capsule(256.4,ytr,269,ytr,10.8,2.25,4.4))
    # A counterbore above the top of the screw head routes through the guide only where needed.
    # Bolt entering from below terminates in a nut pocket under the guide bore.
    g=subtract(g,cyl(275,y,7.8,3.35,3.4),box(272.05,y-18,7.8,5.90,18.5,3.4))
    add(name,g)
# Save repeatable assembly references as positioned solids as well as individual print-oriented meshes.
assembly=cq.Assembly(name='SmartBin_C1_100_Mechanical')
excluded={'09_Caster_H3','09_Caster_H5','11_Tracker_Shims_08mm'}
all_parts=[]
for name,solid in parts.items():
    if name in excluded: continue
    shapes=parts_fr.get(name,[solid])
    for idx,shape in enumerate(shapes):
        label=name+(str(idx+1) if len(shapes)>1 else '')
        assembly.add(shape,name=label);all_parts.append((label,shape))
assembly.save(str(ROOT/'源设计/C1_100_下平台及固定件.step'))
save_json('零件与打印方向.json',bom)
# Check every print-ready part against all installed parts; legitimate contact must have zero volume.
from itertools import combinations
interferences=[]
for (an,a),(bn,b) in combinations(all_parts,2):
    aa,bb=a.BoundingBox(),b.BoundingBox()
    if any(min(getattr(aa,k+'max'),getattr(bb,k+'max'))-max(getattr(aa,k+'min'),getattr(bb,k+'min'))<0.00001 for k in 'xyz'):continue
    v=a.intersect(b).Volume()
    if v>.002:interferences.append((an,bn,round(v,4)))
print('interferences',interferences,flush=True)
# Tool and hardware envelopes from the assembled STEP, rechecked after clearing local ribs.
for name,shape,fixtures in [
    ('喇叭底脚',spk,through(speaker_holes,3.8,8.5,25)),
    ('前探头固定孔与调节槽',ir,[cyl(265,183,9,3.45,8),capsule(263.5,203,266.5,203,9,6.9,8)]),
    ('左电机法兰',parts['06_Motor_Left'],through([(x,y) for x,y in motor_holes if y<100],3.8,-16.5,13)),
    ('右电机法兰',parts['07_Motor_Right'],through([(x,y) for x,y in motor_holes if y>100],3.8,-16.5,13))]:
    assert all(shape.intersect(tool).Volume()<.002 for tool in fixtures),name
speaker_proxy=cyl(246,120,30,20,14,(1,0,0))
assert all(speaker_proxy.intersect(shape).Volume()<.002 for _,shape in all_parts if 'Speaker_StandOff' not in _)
# Rigid translation at the pair of guided stops. Flexible switches are physical setup items.
bar_stop=[]
for distance in (0,1,2,2.9,3.0,3.1):
    testbar=bar.translate((-distance,0,0))
    volumes=[testbar.intersect(parts[n]).Volume() for n in ('14_Front_Bumper_Left','15_Front_Bumper_Right')]
    bar_stop.append([distance,*[round(v,4) for v in volumes]])
assert all(max(row[1:])<.002 for row in bar_stop[:-1]) and min(bar_stop[-1][1:])>.002
ukit=LEGACY/'integrated-pla-20261104/step'
upper=step('integrated-pla-20261104/step/UPPER_INTEGRATED.step').translate((20,15,65))
panel=step('integrated-pla-20261104/step/PANEL_REMOVABLE_REFERENCE.step').translate((20,15,65))
old_module_top_above_motherboard_bottom = 18
module_withdrawal_distance = 9
module_max_z = pcb_seat_z+old_module_top_above_motherboard_bottom
assembly_headroom_z = module_max_z+module_withdrawal_distance
module_lift_space = box(*pcb_origin,pcb_seat_z+pcb_thickness,pcb_size,pcb_size,
                        assembly_headroom_z-pcb_seat_z-pcb_thickness)
assert all(body.intersect(module_lift_space).Volume()<.002 for body in (upper,panel))
nose_at_rest=bar.BoundingBox().xmax
front_clearance=nose_at_rest-3-max(upper.BoundingBox().xmax,panel.BoundingBox().xmax)
assert front_clearance>4.3
for name,profile_part in [('上主体',upper),('可拆面板',panel)]:
    assert profile_part.isValid() and bar.intersect(profile_part).Volume()<.002
save_json('车头装配核对.json',{'旧上体及面板装配变换_mm':[20,15,65],'旧上体前缘X':round(upper.BoundingBox().xmax,3),'旧面板前缘X':round(panel.BoundingBox().xmax,3),'新横杠前缘X':round(nose_at_rest,3),'后移3mm硬挡时领先量_mm':round(front_clearance,3),'横杠保护范围Y':[44,179],'待核对':'面板实装按钮/急停突出量、侧角及倾斜物体'} )
save_json('安装与行程检查.json',{'金属头及工具':{'喇叭底脚通道直径':7.8,'避障固定/全槽头部净径':7,'电机法兰下侧工具净径':7.7},'喇叭参考圆体':'Ø40×14，中心Z30，含底脚实体共体为0','两导向座硬限位扫描_后移及两侧交叠体积':bar_stop,'两绑带槽有效口_mm':[22,3.4],'带中心距_mm':28,'孔周平台实底补强宽_mm':28})
board_overlaps = [(name, round(shape.intersect(board).Volume(),4))
                  for name,shape in all_parts if shape.intersect(board).Volume() > .002]
other_footroom_overlaps = [(name, round(shape.intersect(footroom).Volume(),4))
                           for name,shape in all_parts if shape.intersect(footroom).Volume() > .002]
save_json('几何检查.json',{
    '结构件实物载荷验证':False,
    '安装组合':{k:v for k,v in [('PCB孔',pcb_posts),('结构柱',upper_cols),('循迹孔',track_holes),
                                ('万向孔',caster_holes),('5V板孔',buck_holes),('前探头座孔',nose_holes)]},
    '实体正体积干涉列表_mm3':interferences,
    'PCB裸板实体正体积干涉_mm3':board_overlaps,
    'PCB板底空间正体积干涉_mm3':other_footroom_overlaps,
    '万向限压套孔径_mm':5.3,
    'PCB外形_mm':[pcb_size,pcb_size],
    'PCB外形原点在下平台_mm':pcb_origin,
    'PCB安装孔中心距_mm':[pcb_size-2*pcb_hole_inset]*2,
    'PCB安装孔径_mm':3.2,
    '底板一体柱孔径_mm':round(2*pcb_drill_r,2),
    '底板一体柱顶径_mm':round(2*pcb_post_top_r,2),
    '承托Z_mm':pcb_seat_z,
    'PCB底面名义净高_mm':pcb_seat_z-5,
    '板底净空采样下界Z_mm':5.1,
    '板底净空采样排除每柱半径_mm':pcb_post_base_r+.05,
    '原六柱零突出检查':True,
    '上平台底Z_mm':65,
    '沿用原模块最大高度对应Z_mm':module_max_z,
    '候选模块竖直拔高_mm':module_withdrawal_distance,
    '拔高后的顶部名义余量_mm':65-assembly_headroom_z,
    '拔高包络对上主体及前面板实体干涉_mm3':0})
assert not board_overlaps and not other_footroom_overlaps
assert not interferences
