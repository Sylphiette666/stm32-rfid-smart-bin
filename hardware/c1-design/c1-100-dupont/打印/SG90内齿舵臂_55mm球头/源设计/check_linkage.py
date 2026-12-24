"""C1 100 / D01 / 55 mm. Mechanical envelopes, in millimetres, not a fit certificate."""
import json,math
from pathlib import Path
import cadquery as cq
from build_horn import OUT,STEP,LOG,END,T,H,R,BETA,blank
from math import radians, degrees, atan2, hypot, acos, cos, sin, pi
source=next((OUT.parent/'桶盖与连接件改版/源设计').glob('*闭盖参考.step'))
assembly=cq.Assembly.importStep(str(source))
def get(key):
    n=assembly.objects[key]
    return n.obj.moved(n.loc)
def box(x,y,z,a,b,c):
    return cq.Solid.makeBox(a-x,b-y,c-z,(x,y,z))
def cyl(x,y,z,r,h):
    return cq.Solid.makeCylinder(r,h,(x,y,z),(0,1,0))
u01=get('U01_Upper_Monolithic_Body')
# Trim to servo vicinity, retaining all surfaces inside the mechanical sweep.
guard=u01.intersect(box(-30,156,150,85,202,235))
lid=get('D01_Integrated_Smart_Lid')
ear=lid.intersect(box(44,155,184,82,184,215))
servo=get('SG90_Servo_Seated')
# The stock model represents the spline with an oversized smooth cylinder.
# Only check the housing, not that dummy cylinder or any claimed spline fit.
shell=servo.intersect(box(-10,150,171,31,171.1,200))
# Use continuous outside of the new horn, including its fillets and uncut neck.
shape=blank(False)
FRONT, LINK, PLANE = 176.4,55.,181.9
def turn(obj,ctr,theta):
    return obj.rotate(ctr,(ctr[0],ctr[1]+1,ctr[2]),-theta)
def place(sh,theta,Y=FRONT):
    return turn(sh.rotate((0,0,0),(1,0,0),90),(0,0,0),theta-BETA).translate((5,Y,185))
def solve(deg,offset=0):
    phi=radians(50+deg)
    x=41.5+17*cos(phi)
    z=3.5+17*sin(phi)
    d=hypot(x,z)
    a=(d*d+R*R+offset*offset-LINK*LINK)/(2*d*R)
    assert abs(a)<1
    t=atan2(z,x)+acos(a)
    jx,jz=R*cos(t),R*sin(t)
    rod=atan2(z-jz,x-jx)
    assert abs(hypot(x-jx,z-jz,offset)-LINK)<1e-7
    return dict(lid=deg,angle=degrees(t),root=degrees(t)-BETA,tip=(jx+5,jz+185),pin=(x+5,z+185),
                trans_servo=degrees(acos(abs(cos(t-rod)))),trans_lid=degrees(acos(abs(cos(phi-rod)))))
def line(p):return cq.Edge.makeLine((p['tip'][0],PLANE,p['tip'][1]),(p['pin'][0],PLANE,p['pin'][1]))
def dist(a,b):
    return a.distance(b)
def dump_reference(deg):
    p=solve(deg)
    a=cq.Assembly(name='C1_Horn_DryFit')
    def add(sh,name,color):
        a.add(sh,name=name,color=cq.Color(color))
    add(guard,'U01_section','lightgray')
    add(shell,'Servo_housing','royalblue')
    add(turn(ear,(46.5,0,188.5),deg),'D01_lug_original_bore_2p2','steelblue')
    add(place(cq.importers.importStep(str(STEP/'Arm_21B.step')).val(),p['angle']),'Direct_21B','darkorange')
    s=cq.Vector(p['tip'][0],PLANE,p['tip'][1]);e=cq.Vector(p['pin'][0],PLANE,p['pin'][1])
    add(cq.Solid.makeCylinder(1.55,LINK,s,(e-s).normalized()),'Rod_reference','darkgreen')
    for nm,w in [('Horn',s),('Lid',e)]:
        add(cq.Solid.makeSphere(4,w,angleDegrees1=-90,angleDegrees2=90),nm+'_ball_reference','seagreen')
    a.export(str(LOG/f'C1_21B_装配参考_{deg}deg.step'))
def scan():
    dense=[solve(i/10) for i in range(701)]
    angles=[p['angle'] for p in dense]
    assert all(b>a for a,b in zip(angles,angles[1:]))
    mid=(angles[0]+angles[-1])/2
    pm=min(dense,key=lambda p:abs(p['angle']-mid))
    margins={}
    def record(name,d,deg):
        if d<margins.get(name,[1e6])[0]:margins[name]=[round(d,4),deg]
    for deg in range(71):
        p=solve(deg)
        a=place(shape,p['angle'])
        x,z=p['tip']
        e=turn(ear,(46.5,0,188.5),deg)
        b=line(p)
        stop=cyl(x,FRONT-T-4,z,3.6,4)
        record('arm_to_U01',dist(a,guard),deg)
        record('arm_to_housing',dist(a,shell),deg)
        record('arm_to_lid_lug',dist(a,e),deg)
        record('M3_nut_to_U01',dist(stop,guard),deg)
        record('link_R5_to_U01',dist(b,guard)-5,deg)
        record('link_R5_to_arm',dist(b,a)-5,deg)
        record('link_R5_to_lid',dist(b,e)-5,deg)
        if deg%10==0:print('angle',deg,margins,flush=True)
    # Independent transducer cases: separate lateral displacement of ball centres.
    dat={'units':'mm and degree','design_only':True,'arm_R':R,'root_offset_deg':BETA,'link_mm':LINK,
         'assumptions':{'arm_outer_y':FRONT,'socket_inner_y':FRONT-H,'ball_plane_y':PLANE,'rod_capsule_radius':5.,
            'ball_centres_from_mounting_faces':5.5,'nut_cylinder_d_h':[7.2,4.0],'existing_lid_eye':2.2,
            'excluded':['servo spindle engagement','D01 M3 fixing compatibility','actual bracket modifications','wires','FDM deviations','servo electrical travel']},
         'sweep_interval_deg':1,'poses':[solve(0),pm,solve(60),solve(65),solve(70)],
         'motion_mid_angle_deg':mid,'motion_mid_root_deg':mid-BETA,'range_deg':angles[-1]-angles[0],
         'min_transmission_deg':[min(p[k] for p in dense) for k in ['trans_servo','trans_lid']],
         'min_gap_mm_at_lid_deg':margins,
         'lateral_offset_sensitivity_only':{str(off):[round(solve(d,off)['angle'],3) for d in [0,70]] for off in [0,3,6,10]}}
    (LOG/'linkage.json').write_text(json.dumps(dat,indent=2)+'\n')
    assert all(d[0]>0 for d in margins.values())
    for deg in (0,38,70):dump_reference(deg)
if __name__=='__main__':scan()
