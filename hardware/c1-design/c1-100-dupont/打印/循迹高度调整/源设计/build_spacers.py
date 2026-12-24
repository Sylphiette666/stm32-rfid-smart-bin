"""C1 100 mm. Build single samples or matched pairs of line tracker spacers.
Usage: python build_spacers.py 2 4 6
Full P2S plate with one sample per size: python build_spacers.py --all
Full P2S plate with two per size: python build_spacers.py --pairs
Run within the project tree. Requires numpy, trimesh and the local P2S packer.
"""
import sys, json, math, re, hashlib, shutil, tempfile
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import numpy as np
import trimesh

dest = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(dest.parent/'源设计'))
import pack_p2s as pack
full_set = [*range(1,13),20]
full_plate = sys.argv[1:] in (['--all'], ['--pairs'])
qty = 1 if sys.argv[1:] == ['--all'] else 2
heights = full_set if full_plate else sorted(set(float(t) for t in sys.argv[1:]))
assert 1 <= len(heights) <= 13
# Front/back pairs share X. 18 mm pitch leaves a gap between the 3 mm brims.
pitch = 18 if len(heights)>9 else 20
assert all(0.5 <= h <= 25 and abs(h*10-round(h*10))<1e-6 for h in heights)
def label(h):
    return f'{h:g}'.replace('.','p')
base = trimesh.load_mesh(pack.MESH/'11_Tracker_Shims_08mm.stl',process=True)
assert base.is_volume and abs(base.extents[2]-.8)<.001
key=f'试配{qty*len(heights)}件_0.25' if full_plate else '_'.join(map(label,heights))
pack.MESH=dest/'源设计'/'零件STL'
if all(abs(h*5-round(h*5))<1e-6 for h in heights):
    pack.layer_heights[3]='0.20'
    pack.shell_layers[3]='5'
for d in [pack.MESH,dest/'P2S打印工程',dest/'装配与核验']:d.mkdir(parents=True,exist_ok=True)
pack.BOM={}
pack.layouts[3]=[]
pack.names[3]='C1_循迹垫柱_'+('_'.join(map(label, heights)))+'mm_各2件'
pack.revision_names[3]='C1 100 mm Tracker spacers'
if full_plate:
    pack.names[3]=f'C1_循迹垫柱_1-12及20mm_每种{qty}件_单盘快打'
    pack.revision_names[3]=f'C1 Tracker 1-12 + 20 mm, {qty} per height'
    pack.layer_heights[3]='0.25'
    pack.shell_layers[3]='3'
    original_settings=pack.configure_quality
    def fast_fit(prefs,plate):
        original_settings(prefs,plate)
        prefs.update({
            'print_settings_id':'C1 0.25mm Fit Check R3D PETG P2S',
            'initial_layer_print_height':'0.25',
            'wall_loops':'3','wall_generator':'arachne',
            'outer_wall_line_width':'0.45','inner_wall_line_width':'0.50',
            'sparse_infill_density':'15%','top_shell_thickness':'0.75',
            'bottom_shell_thickness':'0.75','brim_width':'3',
            'outer_wall_speed':['55'],'inner_wall_speed':['85'],
            'top_surface_speed':['50'],'small_perimeter_speed':['80%']*len(prefs['small_perimeter_speed']),
            'enable_arc_fitting':'1'
        })
    pack.configure_quality=fast_fit
parts=[]
for col,h in enumerate(heights):
    name=f'11_Tracker_pair_{label(h)}mm'
    m=base.copy()
    m.apply_scale([1.,1.,h/base.extents[2]])
    stl=pack.MESH/(name+'.stl')
    if not stl.exists() or stl.read_bytes() != m.export(file_type='stl'):
        m.export(stl)
    a=trimesh.load_mesh(stl,process=True)
    r=np.linalg.norm(a.vertices[:,:2]-np.array([4.4,a.extents[1]/2]),axis=1)
    assert a.is_volume and a.euler_number==0 and a.body_count==1
    assert abs(r.max()-4.4)<.005 and abs(r.min()-1.7)<.005 and abs(a.extents[2]-h)<.001
    assert abs(a.volume/(math.pi*(4.4**2-1.7**2)*h)-1)<.002
    parts.append({'名':name,'高度_mm':h,'外径_mm':round(2*r.max(),2),'内孔_mm':round(2*r.min(),2),'封闭实体':bool(a.is_volume),'数量':qty})
    pack.BOM[name]={'盘':3,'数量':qty,'打印方向包络_mm':a.extents.tolist()}
    for y in ((123.6,) if qty==1 else (113.6,133.6)):
        pack.layouts[3].append((name,123.6+pitch*(col-(len(heights)-1)/2),y))
with tempfile.TemporaryDirectory(prefix='C1_spacer_') as folder:
    tmp=Path(folder)
    for d in ('P2S打印工程','装配与核验'):(tmp/d).mkdir()
    if full_plate:
        source=pack.MESH
        pack.MESH=tmp
        for col,(h,entry) in enumerate(zip(heights,parts)):
            old_name=pack.layouts[3][col*qty][0]
            name=f'C1_{h:02d}mm'
            shutil.copyfile(source/(old_name+'.stl'),tmp/(name+'.stl'))
            entry['名']=name
            pack.BOM[name]=pack.BOM.pop(old_name)
            for idx in range(col*qty,(col+1)*qty):
                old,x,y=pack.layouts[3][idx]
                assert old==old_name
                pack.layouts[3][idx]=(name,x,y)
    pack.run(3,tmp)
    plate=next((tmp/'P2S打印工程').glob('*.3mf'))
    rpt=json.loads((tmp/'装配与核验'/'切片_3.json').read_text())
    with ZipFile(plate) as archive:
        gcode=archive.read('Metadata/plate_1.gcode')
    rpt['切片软件']=gcode.splitlines()[1].decode().lstrip('; ')
    assert not rpt['切片结果']['warning_message']
    shutil.copyfile(plate,dest/'P2S打印工程'/plate.name)
    (dest/'装配与核验'/f'切片_{key}mm.json').write_text(json.dumps(rpt,ensure_ascii=False,indent=2)+'\n')
path=dest/'P2S打印工程'/(pack.names[3]+'_P2S_R3D_PETG.3mf')
with ZipFile(path) as f:
    build=ET.fromstring(f.read('3D/3dmodel.model')).find(pack.q('build'))
    assert len(build)==qty*len(heights)
    measured=[]
    for item in build:
        transform=np.array([float(n) for n in item.attrib['transform'].split()]).reshape(4,3)
        assert np.allclose(transform[:3]@transform[:3].T,np.eye(3),atol=.0001)
        measured.append(round(2*float(transform[3,2]),3))
    assert np.allclose(sorted(measured),sorted(heights*qty),atol=.003), measured
    g=f.read('Metadata/plate_1.gcode').decode(errors='replace')
    layers=[float(z) for z in re.findall(r'^; Z_HEIGHT: ([0-9.]+)',g,flags=re.M)]
    assert layers and abs(max(layers)-max(heights))<.01
    objheights=[float(v) for v in re.search(r'; object max height: ([0-9.,]+)',g).group(1).split(',')]
    assert np.allclose(sorted(objheights),sorted(heights*qty),atol=.005)
    quality=json.loads(f.read('Metadata/project_settings.config'))
    assert quality['enable_support']=='0'
    if full_plate:
        assert [n for n in f.namelist() if n.endswith('.gcode')]==['Metadata/plate_1.gcode']
        expected=np.repeat(full_set,qty)
        assert np.array_equal(objheights,expected) and len(layers)==80
        assert float(quality['initial_layer_print_height'])==.25
        assert np.allclose(np.diff([0]+layers),.25,atol=1e-5)
        positions=np.array([[float(n) for n in item.get('transform').split()[-3:]] for item in build])
        assert np.allclose(positions[:,0],np.repeat(np.arange(20,237,18),qty),atol=.001)
        assert np.allclose(positions[:,1],np.tile([128] if qty==1 else [118,138],len(heights)),atol=.005)
        assert np.allclose(positions[:,2]*2,expected,atol=.001)
summary={'零件':parts,'项目':path.name,'已验证切片':True,'实装验证':False,'实际切片层数':len(layers),'SHA256':hashlib.sha256(path.read_bytes()).hexdigest()}
(dest/'装配与核验'/f'尺寸核验_{key}mm.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(path)
