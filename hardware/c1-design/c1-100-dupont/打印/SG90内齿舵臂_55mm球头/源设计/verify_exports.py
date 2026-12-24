"""Reopen exports, measure bores and audit slice paths on the main working flanks."""
from zipfile import ZipFile
from pathlib import Path
from hashlib import sha256
import json, math
import numpy as np
import cadquery as cq
import trimesh
import pack_verify as pv
from build_horn import END,OUT,STL,LOG,STEP
pv.SAMPLES=tuple(i/10 for i in range(17,45))
def check():
    checks={}
    mesh_data=json.loads((LOG/'geometry.json').read_text())
    for spec in mesh_data:
        name=spec['name']
        obj=cq.importers.importStep(str(STEP/(name+'.step'))).val()
        assert obj.isValid() and len(obj.Solids())==1
        bores=[]
        for f in obj.Faces():
            if f.geomType()!='CYLINDER':continue
            geo=f._geomAdaptor().Cylinder()
            loc=geo.Location()
            if abs(geo.Axis().Direction().Z())<.999:continue
            bores.append(np.array([loc.X(),loc.Y(),2*geo.Radius()]))
        for want in [[0,0,2.4],[0,0,6],[*spec['ball_location_xy_mm'],3.4]]:
            assert min(np.linalg.norm(b-want) for b in bores)<.001
        assert abs(obj.Volume()-spec['volume_mm3'])<.6
    for f in sorted(LOG.glob('切片_*.json')):
        d=json.loads(f.read_text())
        src=OUT/'P2S打印工程'/d['文件']
        assert sha256(src.read_bytes()).hexdigest()==d['3MF_SHA256']
        with ZipFile(src) as z:
            assert z.testzip() is None and b'/ Plate 3' not in z.read('3D/3dmodel.model')
            for key in z.namelist():
                if key.endswith('.png'): continue
                item=z.read(key)
                assert b'/Users/' not in item and b'/var/folders/' not in item
            g=z.read('Metadata/plate_1.gcode').decode(errors='replace')
            if src.stem.endswith('_PETG') and src.name[:2] in ['01','03']:
                (LOG/('BambuStudio_'+src.name[:2]+'.png')).write_bytes(z.read('Metadata/plate_1.png'))
        layers,moves=pv.toolpaths(g)
        assert len(layers)==45 and max(layers)==4.6
        entries={}
        for part in d['内齿刀路']:
            name=part['名称']
            path=STL/(name+'.stl')
            assert sha256(path.read_bytes()).hexdigest()==part['STL_SHA256']
            m=trimesh.load_mesh(path)
            info=pv.inspect_hole({'name':name,'axis':np.array(part['轴心XY_mm']),'mesh':m,'sha256':part['STL_SHA256']},moves)
            hits=[x['匹配齿数'] for x in info['逐层']]
            assert all(r['STL截面']['峰数']==21 for r in info['逐层'])
            entries[name]={'匹配21齿层数':hits.count(21),'抽查层数':len(hits),'匹配数序列':hits}
            print(src.stem,name,hits.count(21),len(hits),[(1.7+i*.1,n) for i,n in enumerate(hits) if n!=21],flush=True)
        checks[src.name]=entries
    (LOG/'复核汇总.json').write_text(json.dumps({'STEP与STL复核件数':len(mesh_data),'切片文件数':len(checks),'刀路Z范围_mm':[1.7,4.4],'层高_mm':.1,'不含退让口及起始底板':True,'逐盘逐件':checks},ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':check()
