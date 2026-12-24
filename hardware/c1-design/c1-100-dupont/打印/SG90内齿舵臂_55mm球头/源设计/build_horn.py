"""C1 SG90 horn. Units mm. +Z in print points into the servo.
Viewed from the mounting screw the short leg turns toward the rear.
Run with CadQuery 2.8, numpy, trimesh. No device access.
"""
from pathlib import Path
import math as m
import json, sys
import numpy as np
import cadquery as cq
import trimesh

OUT = Path(__file__).resolve().parents[1]
STL, STEP, LOG = (OUT / name for name in ('零件STL','零件STEP','装配与核验'))
N = 21
R, BETA, LEG = 28.0, 33., 17.5
END = (R*m.cos(m.radians(BETA)), R*m.sin(m.radians(BETA)))
T, SHOULDER, WALL, H = 3.2, 6.0, 1.6, 4.6
BOLT, RETAIN = 3.4, 2.4
# Bore large diameter at grooves / small diameter at teeth. No additional XY compensation.
FIT = dict(A=(5.00,4.52), B=(5.12,4.60), C=(5.24,4.68))
def cyl(x,y,r,z,h):
    return cq.Solid.makeCylinder(r,h,(x,y,z))
def stem(p,q,r):
    x,y=p;dx,dy=q[0]-x,q[1]-y
    return (cq.Workplane('XY').center(x+dx/2,y+dy/2)
            .slot2D(m.hypot(dx,dy)+2*r,2*r,m.degrees(m.atan2(dy,dx))).extrude(T).val())
def round_junctions(shape):
    # Radius at re-entrant corners; tangent cylinder and shoulder seams are left alone.
    for x,y,rad in [(11,4,4.2),(4,4,1.8),(4,-4,1.8),(14,-3,1.5)]:
        edges=[e for e in shape.Edges() if e.geomType()=='LINE' and e.BoundingBox().zlen>T-.03]
        if not edges:continue
        e=min(edges,key=lambda e:m.hypot(e.Center().x-x,e.Center().y-y))
        if m.hypot(e.Center().x-x,e.Center().y-y)>3.0:continue
        sh=shape.fillet(rad,[e])
        assert sh.isValid()
        shape=sh
    return shape.clean()
def blank(sample):
    if sample:
        a=stem((0,0),(11.5,0),4.6)
    else:
        a=stem((0,0),(LEG,0),3.8).fuse(stem((LEG,0),END,4.6))
    a=a.fuse(cyl(0,0,5.0,0,T)).clean()
    if not sample:a=round_junctions(a)
    # Straight OD6 spigot. The former tapered foot caused toolpath splits at Z3.4/3.5.
    a=a.fuse(cyl(0,0,SHOULDER/2,T,H-T)).clean()
    return a
def hole(x,y,d,h):
    k=.18
    z=cyl(x,y,d/2,-.1,h+.2)
    low=cq.Solid.makeCone(d/2+k+.01,d/2,k+.01,(x,y,-.01))
    hi=cq.Solid.makeCone(d/2,d/2+k+.01,k+.01,(x,y,h-k))
    return z.fuse(low,hi).clean()
def spline(dmax,dmin):
    # Rounded tooth approximation. 21 periods, 8 radial stations per period.
    # An eased crown and a wider valley accommodate a radiused deposited bead.
    pts=[]
    for i in range(N):
        for f,e in [(0,1),(.125,.93),(.25,.64),(.375,.23),(.5,0),(.625,.23),(.75,.64),(.875,.93)]:
            a=m.tau*(i+f)/N
            r=(dmin+(dmax-dmin)*e)/2
            pts.append((r*m.cos(a),r*m.sin(a)))
    cavity=cq.Workplane('XY',origin=(0,0,WALL)).polyline(pts).close().extrude(H-WALL+.1).val()
    # Short start relief at the tooth tips. Leave all roots at full depth.
    r1=dmin/2-.025
    entry=cq.Solid.makeCone(r1,r1+.20,.20,(0,0,H-.18))
    return cavity.fuse(entry).clean()
def build(key,sample=False):
    dmax,dmin=FIT[key]
    a=blank(sample)
    if sample:
        for i in range(1+'ABC'.index(key)):
            a=a.cut(cyl(5.7+i*3.05,4.60,1.02,-.1,T+.2))
    x,y=(11.5,0.) if sample else END
    a=a.cut(hole(x,y,BOLT,T)).cut(cyl(0,0,RETAIN/2,-.2,WALL+.4))
    a=a.cut(spline(dmax,dmin)).clean()
    assert a.isValid() and len(a.Solids())==1
    return a.Solids()[0]
def export(key,sample):
    title=('Fit' if sample else 'Arm')+f'_{N}{key}'
    obj=build(key,sample)
    obj.exportStep(str(STEP/(title+'.step')))
    verts,tri=obj.tessellate(.006,.065)
    mesh=trimesh.Trimesh(vertices=[v.toTuple() for v in verts],faces=tri,process=True)
    path=STL/(title+'.stl')
    mesh.export(path)
    a=trimesh.load_mesh(path,process=True)
    assert a.is_volume and a.body_count==1 and a.euler_number==-2 and a.is_winding_consistent
    assert abs(a.volume/obj.Volume()-1)<.001
    assert abs(a.bounds[0,2])<1e-5 and abs(a.bounds[1,2]-H)<1e-5
    for z in (2.5,4.1):
        seg=trimesh.intersections.mesh_plane(a,plane_normal=[0,0,1],plane_origin=[0,0,z])
        pts=np.unique(np.round(seg[:,:,:2].reshape(-1,2),6),axis=0)
        radii=np.linalg.norm(pts[np.argsort(np.arctan2(pts[:,1],pts[:,0]))],axis=1)
        rmax=radii.max()
        radii=radii[radii<2.85]
        peaks=np.logical_and(radii>np.roll(radii,1),radii>np.roll(radii,-1))
        assert int(peaks.sum())==N,(title,peaks.sum())
        assert np.allclose([radii.max()*2,radii.min()*2],FIT[key],atol=.005)
        if z>4:
            assert np.isclose(rmax,3,atol=.002)
    spec={'name':title,'teeth':N,'groove_tip_diameters_mm':FIT[key],'spigot_OD_mm':SHOULDER,'socket_mm':round(H-WALL,3),
          'floor_mm':WALL,'retaining_hole_mm':RETAIN,'ball_hole_mm':BOLT,'web_mm':T,
          'ball_location_xy_mm':[11.5,0] if sample else END,'pitch_radius_mm':11.5 if sample else R,
          'envelope_mm':np.round(a.extents,4).tolist(),'volume_mm3':round(a.volume,2),'faces':len(a.faces),
          'one_closed_solid':True,'CAD_valid':True,'STL_profile_verified_at_z_mm':[2.5,4.1]}
    print(title,spec['volume_mm3'],len(a.faces),flush=True)
    return spec
if __name__=='__main__':
    for d in [STL,STEP,LOG]: d.mkdir(exist_ok=True)
    plates=[{'name':'01_花键试配_21ABC','items':[f'Fit_{N}{k}' for k in FIT]}]
    plates += [{'name':f'0{i+2}_弯臂_{N}{k}','items':[f'Arm_{N}{k}']} for i,k in enumerate(FIT)]
    (LOG/'plates.json').write_text(json.dumps(plates,ensure_ascii=False,indent=2))
    specs=[export(k,probe) for probe in [True,False] for k in FIT]
    (LOG/'geometry.json').write_text(json.dumps(specs,indent=2)+'\n')
