"""Read final G-code, including every model, support and brim extrusion and circular extrema."""
from pathlib import Path
from zipfile import ZipFile
import hashlib, json, math, re
ROOT=Path(__file__).resolve().parents[1]
token=re.compile(r'([XYZIJKREF])(-?(?:\d+(?:\.\d*)?|\.\d+))')
def file_check(p):
    xyz=[0.,0.,0.]; e=0.; relative_e=True;abs_pos=True
    lo=[1000.]*3;hi=[-1000.]*3; layers=0;total=0;feature='Custom'
    declared=0;by_feature={};first_layer=set();in_layer=False
    with ZipFile(p) as z:
        opt=json.loads(z.read('Metadata/project_settings.config'))
        expected=z.read('Metadata/plate_1.gcode.md5').decode().strip().lower()
        md5=hashlib.md5()
        with z.open('Metadata/plate_1.gcode') as stream:
            for raw in stream:
                md5.update(raw);line=raw.decode().strip()
                if line.startswith('; total layer number:'):declared=int(line.split(':')[-1])
                if line=='; CHANGE_LAYER':layers+=1;in_layer=True
                if line.startswith('; FEATURE:'):feature=line.split(':',1)[1].strip()
                if line.startswith('; MACHINE_END_GCODE_START'):in_layer=False
                if not line or line.startswith(';'):continue
                line=line.split(';',1)[0].strip();seg=line.split(None,1);op=seg[0]
                if op=='M82':relative_e=False
                if op=='M83':relative_e=True
                if op=='G90':abs_pos=True
                if op=='G91':abs_pos=False
                if op not in {'G0','G1','G2','G3','G92'}:continue
                fields={k:float(v) for k,v in token.findall(seg[1] if len(seg)>1 else '')}
                if op=='G92':
                    for i,k in enumerate('XYZ'):
                        if k in fields:xyz[i]=fields[k]
                    if 'E' in fields:e=fields['E']
                    continue
                end=[(fields.get(k,xyz[i]) if abs_pos else xyz[i]+fields.get(k,0.)) for i,k in enumerate('XYZ')]
                amt=fields.get('E',0) if relative_e else fields.get('E',e)-e
                if 'E' in fields:e=(e+amt if relative_e else fields['E'])
                if in_layer and feature!='Custom' and amt>0 and ('X' in fields or 'Y' in fields):
                    pts=[xyz,end]
                    if op in ('G2','G3'):
                        assert 'R' not in fields and ('I' in fields or 'J' in fields)
                        cx=xyz[0]+fields.get('I',0);cy=xyz[1]+fields.get('J',0)
                        r=math.hypot(xyz[0]-cx,xyz[1]-cy)
                        a0=math.atan2(xyz[1]-cy,xyz[0]-cx);a1=math.atan2(end[1]-cy,end[0]-cx)
                        sign=1 if op=='G3' else -1
                        sweep=((a1-a0)*sign)%(2*math.pi)
                        if abs(sweep)<1e-8 and r>.0001:sweep=2*math.pi
                        for a in [0,math.pi/2,math.pi,3*math.pi/2]:
                            if ((a-a0)*sign)%(2*math.pi)<=sweep+1e-8:pts.append([cx+r*math.cos(a),cy+r*math.sin(a),end[2]])
                    for pt in pts:
                        for i,val in enumerate(pt):
                            lo[i]=min(lo[i],val);hi[i]=max(hi[i],val)
                    if layers==1:first_layer.add(feature)
                    total+=1;by_feature[feature]=by_feature.get(feature,0)+1
                xyz=end
        assert md5.hexdigest()==expected
    assert total and declared==layers,(total,layers,declared)
    assert min(lo)>=-.001 and max(hi)<=256.001,(lo,hi)
    assert {'Outer wall','Brim'}<=first_layer and by_feature.get('Outer wall',0)>0
    assert bool(sum(v for k,v in by_feature.items() if 'Support' in k))==(not p.name.startswith('03'))
    return {'工程':p.name,'模型支撑和裙边挤出段':total,'各类挤出段':by_feature,
            '含圆弧极值XY及Z范围_mm':[[round(v,3) for v in lo],[round(v,3) for v in hi]],
            '层数':layers,'首层类型':sorted(first_layer),'包含机器自检挤出':False,
            'G-code_MD5':expected,'3MF_SHA256':hashlib.sha256(p.read_bytes()).hexdigest(),
            '材料':opt['filament_settings_id'],'喷嘴直径_mm':opt['nozzle_diameter'],'喷嘴温度_C':opt['nozzle_temperature'],
            '纹理板温度_C':opt['textured_plate_temp'],'P2S全层床面检查':'通过'}
if __name__=='__main__':
    report=[file_check(p) for p in sorted((ROOT/'P2S打印工程').glob('*.3mf'))]
    assert len(report)==3
    (ROOT/'装配与核验/逐盘刀路.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print([(n['工程'],n['含圆弧极值XY及Z范围_mm'],n['层数']) for n in report],flush=True)
