"""Recovery print layouts: whole parts, a tab-connected removable cradle, flat fixtures.

The assembled part geometry is imported unchanged. No rated stability or load
capacity is inferred from these digital checks. Requires the CAD requirements.
"""
from pathlib import Path
import json, math, zipfile, hashlib
import xml.etree.ElementTree as ET
import cadquery as cq
import numpy as np
import trimesh
from shapely.geometry import MultiPoint, Polygon, box
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont
import vtk

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'stable-20261031'
for name in ['geometry', 'step', 'preview', 'checks']:
    (OUT/name).mkdir(parents=True, exist_ok=True)

def prism(points, x, width):
    return cq.Workplane('YZ', origin=(x-width/2, 0, 0)).polyline(points).close().extrude(width).val()

def block(x, y, z, dx, dy, dz):
    return cq.Workplane('XY').box(dx, dy, dz, centered=False).translate((x,y,z)).val()

base_original = cq.importers.importStep(str(ROOT/'step/P01_light.step')).val()
upper_original = cq.importers.importStep(str(ROOT/'step/P02_light.step')).val()
stand_original = cq.importers.importStep(str(ROOT/'step/P03_servo_adjustable_stand.step')).val()
tray_original = cq.importers.importStep(str(ROOT/'step/P04_servo_adjustable_tray.step')).val()
base = base_original.rotate((0,0,0), (1,0,0), 90).translate((0,5,0))
braces = []
stations = {'front': [10,138,270], 'back': [52,138,208]}
for side, xs in stations.items():
    front = side == 'front'
    root, toe = (-2,-20) if front else (7,55)
    for x in xs:
        outline = Polygon([(toe,0),(root,0),(root,185)])
        inner = outline.buffer(-3,join_style=2)
        frame = prism(list(outline.exterior.coords)[:-1], x, 2.4)
        if not inner.is_empty:
            frame = frame.cut(prism(list(inner.exterior.coords)[:-1], x, 3.0))
        braces.append(frame)
        braces.append(block(x-6, min(root,toe), 0, 12, abs(root-toe), 2.4))
        for z in range(0,181,20):
            braces.append(block(x-.8, -2.2 if front else 4.8, z,
                                1.6, 2.4, 3.6))
# Thick bed rails spread adhesion between the widely separated feet.
# Two-mm bridges are clipped after printing, preserving the original plate edge.
for y in [-8,7]:
    end = 278 if y < 0 else 258
    braces.append(block(2,y,0,end-2,6,2.4))
    for x in range(10,end-1,20):
        braces.append(block(x-1,-2.2 if y<0 else 4.8,0,2,2.4,1.2))
cradle = braces[0].fuse(*braces[1:]).clean()
supported = base.fuse(cradle).clean()
assert supported.isValid() and len(supported.Solids()) == 1
assert base.cut(supported).Volume() < 1e-5
assert supported.cut(base).Volume() > 1000
# Main plate construction and original holes are untouched; the extra volume is
# entirely removable outside its original bounding planes v=0..5.
added = supported.cut(base)
assert added.intersect(block(-1,0,-1,282,5,222)).Volume() < 1e-5
for x in stations['back']:
    probe = block(x-.6,4.8,0,1.2,.2,182.4)
    assert abs(base.intersect(probe).Volume()-probe.Volume()) < 1e-5

def place_upright(shape, centre=(124.6,131.4), width=280):
    return shape.translate((-width/2,-2.5,0)).rotate((0,0,0),(0,0,1),45).translate((*centre,0))

base_print = place_upright(supported)
base_view = place_upright(base)
cradle_view = place_upright(cradle)
stand_flat = stand_original.rotate((0,0,0),(1,0,0),90)
b = stand_flat.BoundingBox()
stand_flat = stand_flat.translate((-(b.xmin+b.xmax)/2,-(b.ymin+b.ymax)/2,-b.zmin))
stand_flat = stand_flat.rotate((0,0,0),(0,0,1),-45).translate((164,92,0))
tray_flat = tray_original.translate((8,198,0))
upper_flat = upper_original.rotate((0,0,0),(1,0,0),180).translate((8,198,5))

plates = {
    'A_BASE_STAND_TRAY': [('P01_braced_base',base_print),('P03_stand_flat',stand_flat),('P04_tray_flat',tray_flat)],
    'B_UPPER_FLAT': [('P02_upper_flat',upper_flat)],
}

def write3mf(items,path):
    ns='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
    ET.register_namespace('',ns)
    tag=lambda s:f'{{{ns}}}{s}'
    root=ET.Element(tag('model'),{'unit':'millimeter'})
    resources=ET.SubElement(root,tag('resources'))
    build=ET.SubElement(root,tag('build'))
    for i,(name,m) in enumerate(items,1):
        obj=ET.SubElement(resources,tag('object'),{'id':str(i),'name':name,'type':'model'})
        mesh=ET.SubElement(obj,tag('mesh'))
        vertices=ET.SubElement(mesh,tag('vertices'))
        triangles=ET.SubElement(mesh,tag('triangles'))
        for v in m.vertices:
            ET.SubElement(vertices,tag('vertex'),dict(zip(['x','y','z'],[f'{n:.8f}' for n in v])))
        for f in m.faces:
            ET.SubElement(triangles,tag('triangle'),dict(zip(['v1','v2','v3'],[str(n) for n in f])))
        ET.SubElement(build,tag('item'),{'objectid':str(i)})
    with zipfile.ZipFile(ROOT/'3mf/P2S/P01_light_upright45.3mf') as template, zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for f in ['[Content_Types].xml','_rels/.rels']:
            z.writestr(f,template.read(f))
        z.writestr('3D/3dmodel.model',ET.tostring(root,encoding='utf-8',xml_declaration=True))

report={'digital_geometry_status':'PASS','original_whole_parts_preserved':True,
        'base_height_mm':220,'cradle_height_mm':185,'footprint_normal_span_mm':75,
        'fin_thickness_mm':2.4,'frame_beam_in_plane_mm':3,'tab_section_mm':[1.6,3.6], 'tab_bridge_mm':2,
        'foot_rail_thickness_mm':2.4,'foot_pad_width_mm':12,'fin_stations_mm':stations,
        'added_cradle_volume_mm3':added.Volume(),'parts':{},'physical_print_test':False,
        'rated_stability':None,'rated_load_kg':None}
colours={'P01_braced_base':'#467fa7','P03_stand_flat':'#b6875b','P04_tray_flat':'#9481b7','P02_upper_flat':'#4d9b9b'}
plt.rcParams['font.family']='Microsoft YaHei'
plt.rcParams['axes.unicode_minus']=False
reserved=box(153,235,216,256)
for name,items in plates.items():
    meshes=[]; footprints=[]
    for part,shape in items:
        assert shape.isValid() and len(shape.Solids())==1
        path=OUT/'geometry'/(part+'.stl')
        cq.exporters.export(shape,str(path),tolerance=.025,angularTolerance=.05)
        m=trimesh.load_mesh(path)
        assert m.is_watertight and m.is_winding_consistent and len(m.split())==1,part
        assert np.all(m.bounds[0]>=-1e-5) and np.all(m.bounds[1]<=[256,256,256]),(part,m.bounds)
        footprint=MultiPoint(m.vertices[:,:2]).convex_hull
        assert box(0,0,256,256).covers(footprint.buffer(3)),(part,footprint.bounds)
        assert reserved.intersection(footprint.buffer(3)).area<1e-6,part
        report['parts'][part]={'bounds_mm':m.bounds.tolist(),'watertight':True,'single_connected_solid':True,'volume_mm3':shape.Volume()}
        meshes.append((part,m));footprints.append(footprint)
        cq.exporters.export(shape,str(OUT/'step'/(part+'.step')))
    for i in range(len(items)):
        for j in range(i+1,len(items)):
            assert items[i][1].intersect(items[j][1]).Volume()<1e-6
            assert footprints[i].distance(footprints[j])>1,(name,i,j,footprints[i].distance(footprints[j]))
    write3mf(meshes,OUT/'geometry'/(name+'.3mf'))
    fig,ax=plt.subplots(figsize=(7.3,7.8))
    for (part,shape),fp in zip(items,footprints):
        p=np.array(fp.exterior.coords)
        ax.fill(p[:,0],p[:,1],alpha=.5,color=colours[part],label=part)
        p=np.array(fp.buffer(3).exterior.coords);ax.plot(p[:,0],p[:,1],color=colours[part],lw=.8,ls='--')
    p=np.array(reserved.exterior.coords);ax.fill(p[:,0],p[:,1],color='#d8a3a3',alpha=.5,label='后侧检测预留区')
    ax.set_xlim(0,256);ax.set_ylim(0,256);ax.set_aspect('equal');ax.grid(alpha=.2);ax.legend(loc='upper left',fontsize=8)
    ax.set_title('第1盘：底板带可拆斜撑，支架与托片平放' if name.startswith('A') else '第2盘：上平台连续安装面贴床',fontsize=14,pad=14)
    ax.set_xlabel('X / mm');ax.set_ylabel('Y / mm');fig.tight_layout()
    fig.savefig(OUT/'preview'/(name+'_bed.png'),dpi=160);plt.close(fig)

def render(shapes,path,title):
    renderer=vtk.vtkRenderer();renderer.SetBackground(.96,.98,.99)
    shapes=[(block(0,0,-1,256,256,1),'#d5dce0')]+shapes
    import matplotlib.colors as mc
    for shape,colour in shapes:
        vertices,faces=shape.tessellate(.12);points=vtk.vtkPoints();cells=vtk.vtkCellArray()
        for v in vertices:points.InsertNextPoint(*v.toTuple())
        for f in faces:
            t=vtk.vtkTriangle()
            for i,n in enumerate(f):t.GetPointIds().SetId(i,n)
            cells.InsertNextCell(t)
        poly=vtk.vtkPolyData();poly.SetPoints(points);poly.SetPolys(cells)
        mapper=vtk.vtkPolyDataMapper();mapper.SetInputData(poly);actor=vtk.vtkActor();actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*mc.to_rgb(colour));actor.GetProperty().SetAmbient(.3);renderer.AddActor(actor)
    camera=renderer.GetActiveCamera();camera.SetPosition(460,-380,350);camera.SetFocalPoint(128,128,95);camera.SetViewUp(0,0,1);camera.ParallelProjectionOn();camera.SetParallelScale(188)
    window=vtk.vtkRenderWindow();window.SetOffScreenRendering(1);window.SetSize(1400,1000);window.AddRenderer(renderer);window.SetMultiSamples(8);window.Render()
    capture=vtk.vtkWindowToImageFilter();capture.SetInput(window);capture.Update();writer=vtk.vtkPNGWriter();writer.SetFileName(str(path));writer.SetInputConnection(capture.GetOutputPort());writer.Write();window.Finalize()
    im=Image.open(path).convert('RGB');canvas=Image.new('RGB',(1400,1080),'white');canvas.paste(im,(0,80));draw=ImageDraw.Draw(canvas)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',32);draw.text((40,20),title,font=font,fill='#183345');canvas.save(path)

render([(base_view,'#467fa7'),(cradle_view,'#e8a34e'),(stand_flat,'#b6875b'),(tray_flat,'#9481b7')],OUT/'preview/A_supported_3d.png','第1盘 · 六片185mm高可拆斜撑，支架与托片躺平')
render([(upper_flat,'#4d9b9b')],OUT/'preview/B_flat_3d.png','第2盘 · 上平台平放，高度5mm；无需高件支撑')
(OUT/'checks/geometry.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False),flush=True)
