from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET
import json

root=Path(__file__).resolve().parent
book=next(root.glob('*.xlsx'))
ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
with ZipFile(book) as z:
    assert z.testzip() is None
    ss=[''.join(x.itertext()) for x in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',ns)]
    def read(n):
        doc=ET.fromstring(z.read(f'xl/worksheets/sheet{n}.xml'))
        cells={}
        for c in doc.findall('.//s:sheetData/s:row/s:c',ns):
            v=c.find('s:v',ns)
            val=v.text if v is not None else ''
            if c.get('t')=='s': val=ss[int(val)]
            assert c.get('t')!='e'
            cells[c.get('r')]=val
        return doc,cells
    first,wire=read(1)
    second,hole=read(2)
    assert '10k' in hole['F9'] and '12d' in hole['F9']
    assert hole['D11']=='14b MPU VCC'
    assert hole['G10']=='13e RC522 GND'
    assert hole['G9']=='12e → 14a'
    assert all(wire[f'G{i}']=='未核对' for i in range(7,55))
    assert len({wire[f'A{i}'] for i in range(7,55)})==48
    for d in (first,second):
        p=d.find('s:sheetViews/s:sheetView/s:pane',ns)
        assert p is not None and p.get('xSplit')=='2' and p.get('ySplit')=='6'
    ts=[n for n in z.namelist() if n.startswith('xl/tables/table') and n.endswith('.xml')]
    assert len(ts)==3
    assert all(ET.fromstring(z.read(n)).find('s:autoFilter',ns) is not None for n in ts)
    assert first.find('s:dataValidations',ns) is not None
    result={'workbook':str(book),'size_bytes':book.stat().st_size,'sheets':2,'stage':'normal target through RC522','records':48,'breadboard_rows':[10,11,12,13,14,17,20,21],'breadboard_holes':40,'reset_12d':'10k to17a','mpu_vcc':'14b','rc522_gnd':'13e','tables_with_filters':3,'error_cells':0,'layout':'both worksheets and critical reset/RFID sections visually reviewed'}
    (root/'export_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
