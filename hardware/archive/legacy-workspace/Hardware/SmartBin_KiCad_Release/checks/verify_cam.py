import sys,pathlib,json,collections,warnings,re
sys.path.insert(0,r'D:\Work\嵌入式课设\Hardware\SmartBin_Carrier_V2_Puzhong\tools\gerberdeps')
from gerbonara import GerberFile,ExcellonFile
from gerbonara.layers import LayerStack
r=pathlib.Path(__file__).resolve().parents[1];g=r/'gerber'
a=json.loads((r/'checks/source_geometry.json').read_text());parsed={};actual=[]
with warnings.catch_warnings(record=True) as ww:
    for f in g.iterdir():
        if f.suffix in ['.gtl','.gbl','.gts','.gbs','.gto','.gbo','.gko']:
            parsed[f.suffix]=GerberFile.open(f)
            assert not re.search(r'%T[FADO]',f.read_text()),'Active X2 attributes'
        elif f.suffix=='.drl':
            d=ExcellonFile.open(f);plated='-NPTH' not in f.name
            actual.extend([p.x,p.y,p.aperture.diameter,plated] for p in d.objects)
    remaining=list(actual);max_error=0
    for x,y,d,plated in a['holes']:
        candidates=[(abs(q[0]-x)+abs(q[1]-y),i,q) for i,q in enumerate(remaining) if q[3]==plated and abs(q[2]-d)<1e-6]
        assert candidates,'Missing drill diameter/plating'
        _,i,q=min(candidates);err=max(abs(q[0]-x),abs(q[1]-y))
        assert err<=.000501,(x,y,q,err)
        max_error=max(max_error,err);remaining.pop(i)
    assert not remaining,'Extra drills'
    def key(x,y,xx,yy,w):return tuple(sorted([(round(x,5),round(y,5)),(round(xx,5),round(yy,5))])),round(w,5)
    for side,suffix in [('F','.gtl'),('B','.gbl')]:
        got=collections.Counter(key(p.x1,p.y1,p.x2,p.y2,p.aperture.diameter) for p in parsed[suffix].objects if type(p).__name__=='Line' and hasattr(p.aperture,'diameter'))
        want=collections.Counter(key(*p[:5]) for p in a['tracks'] if p[5]==side)
        assert not (want-got),str(want-got)[:1000]
    edges=parsed['.gko'].objects;vertices=collections.Counter()
    for e in edges:vertices[(e.x1,e.y1)]+=1;vertices[(e.x2,e.y2)]+=1
    assert len(edges)==4 and set(vertices.values())=={2}
    xx=[p[0] for p in vertices];yy=[p[1] for p in vertices]
    assert abs(max(xx)-min(xx)-135)<1e-5 and abs(max(yy)-min(yy)-105)<1e-5
    layer_names={'.gtl':('top','copper'),'.gbl':('bottom','copper'),'.gts':('top','mask'),'.gbs':('bottom','mask'),'.gto':('top','silk'),'.gbo':('bottom','silk'),'.gko':('mechanical','outline')}
    stack=LayerStack(graphic_layers={layer_names[ext]:data for ext,data in parsed.items()},
        drill_pth=ExcellonFile.open(g/'SmartBin_Carrier-PTH.drl',plated=True),
        drill_npth=ExcellonFile.open(g/'SmartBin_Carrier-NPTH.drl',plated=False))
    for side in ['top','bottom']:(r/'checks'/f'CAM_{side}.svg').write_text(str(stack.to_pretty_svg(side=side,margin=2)),encoding='utf-8')
    report={'status':'PASS','layers':7,'board_outline_mm':[135,105],'closed_outline':True,
        'all_961_source_track_segments_present':True,'drill_positions_and_diameters_match_source':True,
        'maximum_drill_rounding_error_mm':max_error,'drill_decimal_resolution_mm':.001,
        'PTH_holes':sum(x[3] for x in actual),'NPTH_holes':sum(not x[3] for x in actual),
        'RS274X_without_active_X2_attributes':True,
        'parser_warnings':list(dict.fromkeys(str(w.message).split(':')[-1].strip() for w in ww)),
        'limits':'Checks listed only; fabrication DFM and physical prototype not completed.'}
    (r/'checks/CAM_validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
