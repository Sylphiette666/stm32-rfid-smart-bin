"""C1 front panel EC11, M7x0.75 RH fit trial. Run in this project with numpy/trimesh and local Bambu Studio."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from xml.etree import ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
import math, re, os, sys, json, shutil, subprocess, tempfile, hashlib
import numpy as np, trimesh
src=Path(__file__).resolve().parent
out=src.parent
parts=out.parents[1]/"SmartBin_C1_100mm_杜邦接口设计/打印/上平台与桶壁一体改版"
sys.path.insert(0,str(parts/'源设计'))
import pack_p2s_upper as pack
p=.75
h=2.76
af=10.0
fits=[0.06,0.14,0.22]
centres=[(106.,128.),(128.,128.),(150.,128.)]
def body(c,n):
    # Regular hex, one to three through-thickness edge scallops on the -Y flat for identification.
    t=np.arange(240)*math.tau/240
    marks=(np.arange(n)-(n-1)*.5)*1.53
    a=np.arctan2(-5+np.array([0,.46,.46,0]),marks[:,None]+np.array([-.64,-.105,.105,.64]))%math.tau
    t=np.sort(np.r_[t[np.min(np.abs(t[:,None]-a.ravel()),axis=1)>.005],a.ravel()])
    xy=np.array([np.cos(t),np.sin(t)]).T
    N=len(t)
    rows=[]
    for z,ch in [(0,.20),(.2,0),(h-.2,0),(h,.20)]:
        r=5/np.cos((t% (math.pi/3))-math.pi/6)
        for j,u in enumerate(marks):
            mask=(t>a[j,0]-1e-9) & (t<a[j,-1]+1e-9)
            vx=u+np.array([-.64,-.105,.105,.64])
            vy=np.array([-5,-4.54,-4.54,-5])
            for k in range(3):
                sub=mask&(t>=a[j,k]-1e-10)&(t<=a[j,k+1]+1e-10)
                slope=(vy[k+1]-vy[k])/(vx[k+1]-vx[k])
                r[sub]=(vy[k]-slope*vx[k])/(xy[sub,1]-slope*xy[sub,0])
        rows.append(np.c_[xy*r[:,None]*(1-ch/5), np.full(N,z)])
    # Internal 60 deg metric V, D1 = D - 5/4 H. Positive Z advance for CCW rotation.
    # Keep root extension for molded male thread crests and eased lead at either end.
    zs=np.linspace(h,0,round(h/(p/48))+1)
    for z in zs:
        d=np.abs((z/p-t/math.tau+.5)%1-.5)
        r=3.5+np.clip(math.sqrt(3)*p*(1/16-d),-math.sqrt(3)*p*5/16,.026)
        r=np.maximum(r,3.59-min(z,h-z)*1.26)+c
        rows.append(np.c_[xy*r[:,None],np.full(N,z)])
    idx=np.arange(len(rows)*N).reshape(len(rows),N)
    A=idx.ravel(); B=np.roll(idx,-1,axis=1).ravel(); C=np.roll(B,-N); D=np.roll(A,-N)
    faces=np.vstack([np.c_[A,B,C],np.c_[A,C,D]])
    m=trimesh.Trimesh(np.vstack(rows),faces,process=False)
    assert m.is_volume and m.is_watertight and m.is_winding_consistent and m.euler_number==0 and m.body_count==1
    assert m.area_faces.min()>1e-8 and np.allclose(m.extents,[10*2/math.sqrt(3),10,h])
    m.apply_translation(-m.bounds[0])
    return m
pack.STL_DIR=src
pack.LAYOUTS_ROT[2]=[]
pack.BOM={}
for i,((cx,cy),fit) in enumerate(zip(centres,fits),1):
    m=body(fit,i)
    name=f'EC11_M7x0.75_{i}_Dplus{2*fit:.2f}'
    m.export(src/(name+'.stl'))
    m=trimesh.load_mesh(src/(name+'.stl'))
    assert m.is_volume and m.body_count==1 and m.euler_number==0
    print(name,m.extents,m.volume,flush=True)
    pack.LAYOUTS_ROT[2].append((name,cx-m.extents[0]/2,cy-5,0))
    pack.BOM[name]={'盘':2,'数量':1}
pack.validate_layout(2)
def set_prefs(config,mat,plate):
    opts=dict(print_settings_id=f'EC11 M7x0.75 0.08mm {mat} P2S', layer_height='0.08',initial_layer_print_height='0.2',
       wall_loops='4',bottom_shell_layers='17',top_shell_layers='17',sparse_infill_density='30%',sparse_infill_pattern='grid',
       enable_support='0',brim_type='no_brim',brim_width='0',skirt_loops='0',wall_generator='arachne',
       outer_wall_line_width='0.4',inner_wall_line_width='0.42',initial_layer_line_width='0.45',
       outer_wall_speed='22',inner_wall_speed='38',top_surface_speed='25',initial_layer_speed='18',initial_layer_infill_speed='28',
       internal_solid_infill_speed='45',sparse_infill_speed='40',outer_wall_acceleration='600',top_surface_acceleration='800',
       enable_arc_fitting='0',resolution='0.004',xy_hole_compensation='0',xy_contour_compensation='0',seam_position='aligned',
       seam_gap='10%',reduce_crossing_wall='1',slow_down_min_speed='10',wall_sequence='inner wall/outer wall',
       detect_thin_wall='0',enable_prime_tower='0',print_sequence='by layer')
    for k,v in opts.items():
        if k in config: config[k]=[v]*len(config[k]) if isinstance(config[k],list) else v
def one(mat):
    w=Path(tempfile.mkdtemp(prefix='EC11_'+mat+'_'))
    print(w,flush=True)
    raw=pack.make_seed(mat,2,w)
    seed=w/('EC11_'+mat+'.3mf')
    with ZipFile(raw) as zin, ZipFile(seed,'w',ZIP_DEFLATED) as zo:
        for path in zin.namelist():
            data=zin.read(path)
            if path in ('3D/3dmodel.model','Metadata/model_settings.config'):
                data=data.replace(f'SmartBin C1 100mm Upper Mono {mat} Plate 2'.encode(),f'EC11 M7x0.75 RH - P2S {mat}'.encode()).replace(f'C1_Upper_{mat}_Plate_2'.encode(),b'EC11 M7x0.75')
            zo.writestr(path,data)
    with (w/'slice.log').open('w') as log:
        args=[pack.CLI,'--datadir',str(w/'data'),'--arrange','0','--orient','0','--slice','0','--export-3mf','sliced.3mf','--outputdir',str(w),'--debug','2',str(seed)]
        job=subprocess.run(args,cwd=w,stdout=log,stderr=subprocess.STDOUT,timeout=100)
    print(mat,job.returncode,flush=True)
    if job.returncode: raise Exception((w/'slice.log').read_text()[-1700:])
    facts=json.loads((w/'result.json').read_text())['sliced_plates'][0]
    assert len(facts['objects'])==3 and not facts.get('warning_message'),facts
    with ZipFile(w/'sliced.3mf') as z:
        assert z.testzip() is None
        pref=json.loads(z.read('Metadata/project_settings.config'))
        assert pref['printer_model']=='Bambu Lab P2S' and pref['nozzle_diameter']==['0.4'] and pref['filament_type']==[mat] and pref['enable_support']=='0'
        assert float(pref['layer_height'])==.08
        g=z.read('Metadata/plate_1.gcode').decode(errors='replace')
        gc=pack.analyze_gcode(g)
        layers=list(map(float,re.findall('^; Z_HEIGHT: ([.0-9]+)',g,re.M)))
        assert len(layers)==33 and abs(layers[-1]-h)<.002 and gc['支撑挤出段数']==0,(layers,gc)
        print(mat, facts.get('total_predication') or facts.get('prediction'),facts['filaments'],gc,flush=True)
    dst=out/('EC11_M7x0.75_P2S_'+('R3D_PETG' if mat=='PETG' else 'PLA')+'.3mf')
    shutil.copyfile(w/'sliced.3mf',dst)
    (src/(mat+'_check.json')).write_text(json.dumps(dict(slice=facts,paths=gc,sha256=hashlib.sha256(dst.read_bytes()).hexdigest()),indent=2,ensure_ascii=False))
pack.configure_prefs=set_prefs
for mat in ['PLA','PETG']:
    pack.MATERIALS[mat]['template']=next((parts/'P2S打印工程'/(mat+'版')).glob('02*.3mf'))
with ThreadPoolExecutor(2) as pool: list(pool.map(one,['PLA','PETG']))
