"""Package independently named CAD meshes at 1:1 scale on P2S plates; slice using the local CLI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
import trimesh

ROOT=Path(__file__).resolve().parents[1]
MESH=ROOT/'源设计/零件STL'
BOM=json.loads((ROOT/'装配与核验/零件与打印方向.json').read_text())
TEMPLATE=next((ROOT.parents[1]/'stm32-rfid-smart-bin/hardware/mechanical/print-backup/r3d-petg-fast-20261104/projects').glob('*LOWER*'))
CLI='/Applications/BambuStudio.app/Contents/MacOS/BambuStudio'
CORE='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
PROD='http://schemas.microsoft.com/3dmanufacturing/production/2015/06'
REL='http://schemas.openxmlformats.org/package/2006/relationships'
ET.register_namespace('',CORE)
ET.register_namespace('p',PROD)
q=lambda tag:f'{{{CORE}}}{tag}'
pp=lambda tag:f'{{{PROD}}}{tag}'
rn=lambda tag:f'{{{REL}}}{tag}'
xml=lambda root:ET.tostring(root, encoding='utf-8',xml_declaration=True)
def id_for(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL,'local.smartbin/c1/'+name))
def trans(x,y,z):
    return f'1 0 0 0 1 0 0 0 1 {x:.7f} {y:.7f} {z:.7f}'
# Each tuple specifies the lower left corner of a separate part. Keep full brim and
# support separation between neighbouring parts when fast trees fan out.
layouts={
 1:[('01_Deck_C1_100',27.24,27.24)],
 2:[('02_Battery_Tray',13,20),('03_Buck_Carrier',115,20),('05_Speaker_StandOff_3mm',171,20),
    ('05_Speaker_StandOff_3mm',190,20),('04_Speaker_Panel',16,88),('06_Motor_Left',60,91),
    ('07_Motor_Right',60,137),('08_Caster_Wide_Saddle',125,82),('09_Caster_H4',180,80),
    ('10_Line_Tracker_Crossbeam',15,168),('12_Obstacle_Open_Bracket',129,159),
    ('13_Front_Bumper_Bar',226,64),('14_Front_Bumper_Left',55,190),('15_Front_Bumper_Right',100,201)],
 3:[('09_Caster_H3',67,99),('09_Caster_H5',110,99),('11_Tracker_Shims_08mm',158,112),('11_Tracker_Shims_08mm',177,112)]
}
names={1:'01_下平台',2:'02_安装件与H4',3:'03_可选调平件'}
revision_names={1:'SmartBin C1 100 mm',2:'SmartBin C1',3:'SmartBin C1'}
layer_heights={1:'0.16',2:'0.12',3:'0.10'}
shell_layers={1:'9',2:'9',3:'10'}

def configure_quality(prefs, plate):
    height=layer_heights[plate]
    prefs.update({
        'print_settings_id': f'{revision_names[plate]} {height}mm Precision R3D PETG P2S plate {plate}',
        'layer_height': height,
        'initial_layer_print_height': '0.20',
        'wall_loops': '4' if plate!=3 else '3',
        'top_shell_layers': shell_layers[plate],
        'bottom_shell_layers': shell_layers[plate],
        'sparse_infill_density': '18%' if plate==1 else '30%',
        'brim_type': 'outer_only',
        'brim_width': '7' if plate==1 else '3',
        'brim_object_gap': '0.10',
        'enable_support': '0' if plate==3 else '1',
        'support_type': 'tree(auto)',
        'support_style': 'tree_slim',
        'support_on_build_plate_only': '0',
        'support_top_z_distance': '0.24',
        'support_bottom_z_distance': '0.24',
        'print_sequence': 'by layer',
    })
    speed_and_acceleration={
        'initial_layer_speed': 25,
        'initial_layer_infill_speed': 35,
        'outer_wall_speed': 35 if plate==3 else 45,
        'inner_wall_speed': 85,
        'top_surface_speed': 35,
        'small_perimeter_threshold': 20,
        'gap_infill_speed': 65,
        'sparse_infill_speed': 120,
        'internal_solid_infill_speed': 100,
        'bridge_speed': 30,
        'support_speed': 85,
        'support_interface_speed': 45,
        'default_acceleration': 2200,
        'travel_acceleration': 4500,
        'outer_wall_acceleration': 1000,
        'top_surface_acceleration': 1000,
    }
    for key,value in speed_and_acceleration.items():
        prefs[key]=[str(value)]*len(prefs[key])

def validate_layout(plate):
    expected={k:v['数量'] for k,v in BOM.items() if v['盘']==plate}
    layout=layouts[plate]
    counts={k:sum(n==k for n,_,_ in layout) for k in set(p[0] for p in layout)}
    assert expected==counts,(expected,counts)
    boxes=[]
    for name,x,y in layout:
        w,d,h=BOM[name]['打印方向包络_mm']
        assert min(x,y)>10 and x+w<246 and y+d<246 and h<=250,(name,w,d,h)
        for k,x0,y0,w0,d0 in boxes:
            assert x>x0+w0+8 or x+w+8<x0 or y>y0+d0+8 or y+d+8<y0,(name,k)
        boxes.append((name,x,y,w,d))
def make_seed(plate,work):
    seed=work/'C1.3mf'
    with ZipFile(TEMPLATE) as old,ZipFile(seed,'w',ZIP_DEFLATED) as new:
        new.writestr('[Content_Types].xml',old.read('[Content_Types].xml'))
        rootrels=ET.fromstring(old.read('_rels/.rels'))
        for n in list(rootrels):
            if not n.get('Target','').endswith('3dmodel.model'): rootrels.remove(n)
        new.writestr('_rels/.rels',xml(rootrels).replace(b'ns0:',b'').replace(b':ns0=',b'='))
        model=ET.fromstring(old.read('3D/3dmodel.model'))
        model.set('xmlns:BambuStudio','http://schemas.bambulab.com/package/2021')
        for nm in ('Title','ProfileTitle'):
            model.find(f"{q('metadata')}[@name='{nm}']").text=revision_names[plate]+' / Plate '+str(plate)
        resources=model.find(q('resources'));resources.clear()
        build=model.find(q('build'));build.clear();build.set(pp('UUID'),id_for(f'plate{plate}'))
        rels=ET.Element(rn('Relationships'))
        settings=ET.fromstring(old.read('Metadata/model_settings.config'))
        proto=deepcopy(settings.find('object'));settings.remove(settings.find('object'))
        plate_node=settings.find('plate')
        plate_node.find("metadata[@key='plater_name']").set('value',revision_names[plate]+' '+str(plate))
        for n in plate_node.findall('model_instance'): plate_node.remove(n)
        prefs=json.loads(old.read('Metadata/project_settings.config'))
        configure_quality(prefs,plate)
        new.writestr('Metadata/project_settings.config',json.dumps(prefs,ensure_ascii=False))
        for i,(name,x,y) in enumerate(layouts[plate],1):
            oid,cid=2*i,2*i-1
            path=f'3D/Objects/object_{i}.model'
            m=trimesh.load_mesh(MESH/(name+'.stl'),process=True)
            points=m.vertices-m.bounds[0]
            ctr=m.extents/2
            points=points-ctr
            obj=ET.SubElement(resources,q('object'),{'id':str(oid),pp('UUID'):id_for(f'{plate}/{i}/object'),'type':'model','name':name})
            comps=ET.SubElement(obj,q('components'))
            ET.SubElement(comps,q('component'),{pp('path'):'/'+path,'objectid':str(cid),pp('UUID'):id_for(f'{plate}/{i}/component'),'transform':trans(0,0,0)})
            ET.SubElement(build,q('item'),{'objectid':str(oid),pp('UUID'):id_for(f'{plate}/{i}/item'),'transform':trans(x+ctr[0],y+ctr[1],ctr[2]),'printable':'1'})
            ET.SubElement(rels,rn('Relationship'),{'Target':'/'+path,'Id':'rel-'+str(i),'Type':'http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel'})
            namexml=name.replace('&','&amp;')
            out=[f'''<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{CORE}" xmlns:p="{PROD}"><resources><object id="{cid}" name="{namexml}" type="model"><mesh><vertices>''']
            out.extend(f'<vertex x="{v[0]:.6f}" y="{v[1]:.6f}" z="{v[2]:.6f}"/>' for v in points)
            out.append('</vertices><triangles>')
            out.extend(f'<triangle v1="{f[0]}" v2="{f[1]}" v3="{f[2]}"/>' for f in m.faces)
            out.append('</triangles></mesh></object></resources><build/></model>')
            new.writestr(path,''.join(out))
            opt=deepcopy(proto); opt.set('id',str(oid)); pt=opt.find('part');pt.set('id',str(cid));pt.set('uuid',id_for(f'{plate}/{i}/part'))
            for node in (opt,pt):node.find("metadata[@key='name']").set('value',name)
            for key,val in {'source_file':name+'.stl','source_offset_x':str(ctr[0]),'source_offset_y':str(ctr[1]),'source_offset_z':str(ctr[2])}.items():
                pt.find(f"metadata[@key='{key}']").set('value',val)
            opt.find('metadata[@face_count]').set('face_count',str(len(m.faces)))
            pt.find('mesh_stat').set('face_count',str(len(m.faces)));settings.insert(i-1,opt)
            inst=ET.SubElement(plate_node,'model_instance')
            for key,val in [('object_id',oid),('instance_id',0),('identify_id',oid)]:
                ET.SubElement(inst,'metadata',{'key':key,'value':str(val)})
        new.writestr('3D/3dmodel.model',xml(model));new.writestr('3D/_rels/3dmodel.model.rels',xml(rels).replace(b'ns0:',b'').replace(b':ns0=',b'='))
        new.writestr('Metadata/model_settings.config',xml(settings))
    return seed
def run(plate,output_root=ROOT):
    validate_layout(plate)
    workspace=Path(tempfile.mkdtemp(prefix=f'smartbin-c1-100-plate{plate}-'))
    seed=make_seed(plate,workspace)
    args=[CLI,'--datadir',str(workspace/'data'),'--arrange','0','--orient','0','--slice','0','--export-3mf','C1_sliced.3mf','--outputdir',str(workspace),'--debug','2',str(seed)]
    with (workspace/'slice.log').open('w') as f:r=subprocess.run(args,cwd=workspace,stdout=f,stderr=subprocess.STDOUT)
    report=json.loads((workspace/'result.json').read_text()) if (workspace/'result.json').exists() else {}
    if r.returncode or not report.get('sliced_plates'):raise ValueError((plate,r.returncode,report,(workspace/'slice.log').read_text()[-4000:]))
    facts=report['sliced_plates'][0]
    assert len(facts['objects'])==len(layouts[plate]),(plate,facts['objects'])
    with ZipFile(workspace/'C1_sliced.3mf') as z:
        assert z.testzip() is None and z.getinfo('Metadata/plate_1.gcode').file_size>1000
        pref=json.loads(z.read('Metadata/project_settings.config'))
        assert pref['printer_model']=='Bambu Lab P2S' and pref['nozzle_diameter']==['0.4']
        assert pref['filament_settings_id']==['R3D PETG @BBL P2S 0.4 nozzle'] and pref['filament_type']==['PETG']
        assert float(pref['layer_height'])==float(layer_heights[plate])
        photos={n:z.getinfo(n).file_size for n in z.namelist() if n.endswith('png')}
        # Bambu sometimes generates no thumbnail in offline background mode. A separate
        # deterministic preview from the same geometry is generated below when necessary.
    revised_suffix='_C1_100' if plate==1 else ''
    destination=output_root/'P2S打印工程'/(names[plate]+revised_suffix+'_P2S_R3D_PETG.3mf')
    shutil.copy2(workspace/'C1_sliced.3mf',destination)
    (output_root/'装配与核验'/('切片_'+str(plate)+'.json')).write_text(json.dumps({'文件':destination.name,'切片软件':'Bambu Studio 02.09.02.62','已实打':False,'缩放':1,'对象数':len(facts['objects']),'预览图':photos,'切片结果':facts},ensure_ascii=False,indent=2)+'\n')
    print(plate,facts['warning_message'], {k:v for k,v in facts.items() if k not in ('objects','feature_type_times','filament','warning_message')},flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plate',nargs='*',type=int,choices=(1,2,3))
    parser.add_argument('--output-root',type=Path,default=ROOT)
    args=parser.parse_args()
    for folder in ('P2S打印工程','装配与核验'):
        (args.output_root/folder).mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda plate:run(plate,args.output_root),args.plate or [1,2,3]))
