"""One-piece 50-degree base with a wide, removable triangulated printing cradle.

The source parts remain intact. All attached additions are sacrificial printing
fixtures, not joints between segments of either platform.
"""
from pathlib import Path
import ast,json,math,zipfile
import xml.etree.ElementTree as ET
import cadquery as cq
import numpy as np
import trimesh
from shapely.geometry import Polygon,MultiPoint,box
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image,ImageDraw,ImageFont
import vtk

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'stable-20261031/tilt50'
for sub in ['geometry','step','preview','checks']:(OUT/sub).mkdir(parents=True,exist_ok=True)
source=ast.parse((ROOT/'source/build_stable_plates.py').read_text(encoding='utf-8'))
helpers=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in ['block','write3mf','render']]
exec(compile(ast.Module(body=helpers,type_ignores=[]),'helpers','exec'))

theta=math.radians(50)
slope=1/math.tan(theta)
intercept=5*math.sin(theta)
surface=lambda z:intercept+slope*z
base=cq.importers.importStep(str(ROOT/'step/P01_light.step')).val()
base=base.rotate((0,0,0),(1,0,0),180).rotate((0,0,0),(0,1,0),-50).translate((6,228,5*math.cos(theta)))
def prism_xz(points,y,width):
    return cq.Workplane('XZ',origin=(0,y+width/2,0)).polyline(points).close().extrude(width).val()
braces=[]
for y in [10,110,210]:
    outline=Polygon([(surface(0)+2,0),(181,0),(surface(205)+2,205)])
    inner=outline.buffer(-4,join_style=2)
    frame=prism_xz(list(outline.exterior.coords)[:-1],y,3.2)
    frame=frame.cut(prism_xz(list(inner.exterior.coords)[:-1],y,4))
    braces.append(frame)
    braces.append(block(surface(0)+2,y-6,0,181-surface(0)-2,12,3.2))
    for z in range(0,201,20):
        # Short bridges join the continuous underside; no plate material removed.
        points=[(surface(z)-.2,z),(surface(z)+2.2,z),
                (surface(z+3.6)+2.2,z+3.6),(surface(z+3.6)-.2,z+3.6)]
        braces.append(prism_xz(points,y,1.6))
for x in [surface(0)+2,175]:braces.append(block(x,2,0,6,216,3.2))
# A two-layer sacrificial starter edge gives the inclined plate a continuous
# printable first layer, rather than starting from a mathematical corner line.
braces.append(block(intercept-.2,2,0,5,216,.48))
cradle=braces[0].fuse(*braces[1:]).clean().translate((6,8,0))
supported=base.fuse(cradle).clean()
assert supported.isValid() and len(supported.Solids())==1
assert base.cut(supported).Volume()<1e-5
added=supported.cut(base)
stand=cq.importers.importStep(str(ROOT/'step/P03_servo_adjustable_stand.step')).val().rotate((0,0,0),(1,0,0),90)
b=stand.BoundingBox()
stand=stand.translate((192.5-b.xmin,3-b.ymin,-b.zmin))
upper=cq.importers.importStep(str(ROOT/'step/P02_light.step')).val().rotate((0,0,0),(1,0,0),180).translate((8,198,5))
tray=cq.importers.importStep(str(ROOT/'step/P04_servo_adjustable_tray.step')).val().translate((8,207,0))
plates={'A_BASE_STAND':[('P01_tilt50_braced',supported),('P03_stand_flat',stand)],
        'B_UPPER_TRAY':[('P02_upper_flat',upper),('P04_tray_flat',tray)]}
report={'status':'PASS','angle_degrees_from_bed':50,'base_still_one_piece':True,
        'upper_still_one_piece':True,'source_base_volume_mm3':base.Volume(),
        'source_base_missing_volume_mm3':base.cut(supported).Volume(),
        'removable_fixture_volume_mm3':added.Volume(),'cradle_height_mm':205,
        'cradle_foot_length_mm':181-surface(0)-2,'fin_thickness_mm':3.2,
        'frame_beam_mm':4,'pad_width_mm':12,'pad_and_rail_thickness_mm':3.2,
        'starter_edge_thickness_mm':.48,'physical_print_test':False,'rated_stability':None,'parts':{}}
reserved=box(153,235,216,256)
plt.rcParams['font.family']='Microsoft YaHei';plt.rcParams['axes.unicode_minus']=False
colours=['#4c85aa','#b0845e']
for name,items in plates.items():
    meshes=[];footprints=[]
    for part,shape in items:
        assert shape.isValid() and len(shape.Solids())==1
        path=OUT/'geometry'/(part+'.stl');cq.exporters.export(shape,str(path),tolerance=.025,angularTolerance=.05)
        m=trimesh.load_mesh(path)
        shells=m.split(only_watertight=False)
        assert m.is_watertight and m.is_winding_consistent,part
        assert sum(s.volume>0 for s in shells)==1,part
        assert np.all(m.bounds[0]>=-1e-5) and np.all(m.bounds[1]<=[256,256,256]),(part,m.bounds)
        footprint=MultiPoint(m.vertices[:,:2]).convex_hull
        assert box(0,0,256,256).covers(footprint.buffer(3)),(part,footprint.bounds)
        assert reserved.intersection(footprint.buffer(3)).area<1e-6,part
        footprints.append(footprint);meshes.append((part,m))
        cq.exporters.export(shape,str(OUT/'step'/(part+'.step')))
        report['parts'][part]={'bounds_mm':m.bounds.tolist(),'watertight':True,'connected_solids':1,
            'exterior_mesh_shells':1,'closed_internal_voids':int(sum(s.volume<0 for s in shells))}
    assert items[0][1].intersect(items[1][1]).Volume()<1e-6
    assert footprints[0].distance(footprints[1])>1
    write3mf(meshes,OUT/'geometry'/(name+'.3mf'))
    fig,ax=plt.subplots(figsize=(7.1,7.6))
    for (part,shape),fp,c in zip(items,footprints,colours):
        xy=np.array(fp.exterior.coords);ax.fill(xy[:,0],xy[:,1],color=c,alpha=.5,label=part)
        xy=np.array(fp.buffer(3).exterior.coords);ax.plot(xy[:,0],xy[:,1],color=c,ls='--',lw=.8)
    xy=np.array(reserved.exterior.coords);ax.fill(xy[:,0],xy[:,1],color='#dfafaf',label='后侧检测预留区')
    ax.set_xlim(0,256);ax.set_ylim(0,256);ax.set_aspect('equal');ax.grid(alpha=.2);ax.legend(loc='upper left',fontsize=8)
    ax.set_title('第1盘：整片底板50°斜放＋宽面贴床的支架' if name.startswith('A') else '第2盘：整片上平台＋托片，全部平放',fontsize=13,pad=14)
    ax.set_xlabel('X / mm');ax.set_ylabel('Y / mm');fig.tight_layout();fig.savefig(OUT/'preview'/(name+'_bed.png'),dpi=160);plt.close(fig)
render([(base,'#4c85aa'),(cradle,'#e8a34e'),(stand,'#b0845e')],OUT/'preview/A_supported_3d.png','整片底板50°斜放 · 三组宽底三角框架，支架宽面贴床')
render([(upper,'#4d9b9b'),(tray,'#9481b7')],OUT/'preview/B_flat_3d.png','整片上平台＋托片 · 两件均平放，最高5mm')
(OUT/'checks/geometry.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False),flush=True)
