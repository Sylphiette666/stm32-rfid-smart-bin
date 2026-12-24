"""Check printable spacer dimensions and nominal M3 x 80 shanks in the C1-100 assembly."""
import json, zipfile, hashlib, re
from pathlib import Path
import cadquery as cq
import numpy as np
import trimesh
from xml.etree import ElementTree as ET

out=Path(__file__).resolve().parents[1]
source=out.parent/'源设计'/'C1_100_PCB与下平台装配示意.step'
assy=cq.importers.importStep(str(source)).solids().vals()
def cylinder(x,y,z,r,h):
    return cq.Solid.makeCylinder(r,h,cq.Vector(x,y,z))
def hits(tool):
    return [idx for idx,s in enumerate(assy) if tool.intersect(s).Volume()>1e-5]
checks=[]
for y in (80.25,139.75):
    ring=cylinder(185,y,-63.4,4.4,20).cut(cylinder(185,y,-63.5,1.7,20.2))
    shank=cylinder(185,y,-65.5,1.5,80)
    nut_and_washer=cylinder(185,y,5,4.5,4.5)
    assert ring.isValid() and abs(ring.Volume()-np.pi*(4.4**2-1.7**2)*20)<1e-5
    assert ring.intersect(shank).Volume()<1e-6
    chk={'轴心XY_mm':[185,y],'垫柱干涉':hits(ring),'M3x80杆部干涉':hits(shank),'顶面垫圈锁母直径9高度4.5包络干涉':hits(nut_and_washer)}
    assert not any(list(chk.values())[1:]),chk
    checks.append(chk)
step=out/'源设计'/'11_Tracker_20mm.step'
cq.exporters.export(cylinder(0,0,0,4.4,20).cut(cylinder(0,0,-.1,1.7,20.2)),str(step))
assert abs(cq.importers.importStep(str(step)).val().Volume()-ring.Volume())<1e-5
plate=next((out/'P2S打印工程').glob('*_20mm_*.3mf'))
with zipfile.ZipFile(plate) as z:
    assert not z.testzip()
    model=ET.fromstring(z.read('3D/3dmodel.model'))
    items=model.findall('.//{*}item')
    assert len(items)==2
    for f in z.namelist():
        if not f.startswith('3D/Objects/') or not f.endswith('.model'): continue
        obj=ET.fromstring(z.read(f))
        v=np.array([[float(p.get(k)) for k in 'xyz'] for p in obj.findall('.//{*}vertex')])
        t=np.array([[int(p.get(k)) for k in ['v1','v2','v3']] for p in obj.findall('.//{*}triangle')])
        m=trimesh.Trimesh(v,t,process=True)
        radius=np.linalg.norm(v[:,:2],axis=1)
        assert m.is_volume and m.euler_number==0 and abs(m.extents[-1]-20)<.002
        assert abs(radius.min()-1.7)<.01 and abs(radius.max()-4.4)<.01
    g=z.read('Metadata/plate_1.gcode').decode(errors='replace')
    assert '; object max height: 20.00,20.00' in g and '; total layer number: 100' in g
    print(g.splitlines()[2],g.splitlines()[6])
r={'实物试装':False,'原装配':source.name,'轴距_mm':59.5,'支承面Z_mm':[-43.4,-63.4],
   '假定':{'PCB厚_mm':1.6,'底板厚_mm':5,'下垫片_mm':0.5,'未另叠原垫片':True},
   '校验':checks,'3mf已回读':True,'未验证':'地面、实际焊点与元件、线束及未建模的实物件'}
(out/'装配与核验'/'装配核验_20mm.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
print(checks)
