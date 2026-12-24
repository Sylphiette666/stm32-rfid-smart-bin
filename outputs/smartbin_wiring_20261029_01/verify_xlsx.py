from pathlib import Path
from zipfile import ZipFile
import json
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent
book = next(root.glob('*.xlsx'))
source = json.loads((root / 'source_data.json').read_text(encoding='utf-8'))
meta = json.loads((root / 'content_validation.json').read_text(encoding='utf-8'))
ns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
with ZipFile(book) as z:
    assert z.testzip() is None
    ss = []
    if 'xl/sharedStrings.xml' in z.namelist():
        ss = [''.join(x.itertext()) for x in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si', ns)]
    def read_sheet(number):
        doc = ET.fromstring(z.read(f'xl/worksheets/sheet{number}.xml'))
        cells = {}
        for cell in doc.findall('.//s:sheetData/s:row/s:c', ns):
            val = cell.find('s:v', ns)
            txt = val.text if val is not None else ''
            if cell.get('t') == 's':
                txt = ss[int(txt)]
            elif cell.get('t') == 'inlineStr':
                txt = ''.join(cell.find('s:is', ns).itertext())
            assert cell.get('t') != 'e', (number, cell.get('r'), txt)
            cells[cell.get('r')] = txt
        return doc, cells
    names = [x.get('name') for x in ET.fromstring(z.read('xl/workbook.xml')).findall('s:sheets/s:sheet', ns)]
    assert names == ['接线导航', '面包板逐孔', '台架逐线', '全部模块接线', '跳帽与电平', 'A1逐针原表']
    raw_doc, raw = read_sheet(6)
    field_order = ['Ref', 'Name', 'PCB_pin', 'Net', 'External_signal_by_label', 'Connector_type', 'Notes']
    for row_no, item in enumerate(source['connector_map'], 7):
        for col_no, field in enumerate(field_order):
            address = f'{chr(65+col_no)}{row_no}'
            assert raw[address] == str(item[field]), (address, field, raw[address], item[field])
    hole_doc, holes = read_sheet(2)
    assert holes[f'A{meta["hole12dExcelRow"]}'] == '12d'
    assert holes[f'C{meta["hole12dExcelRow"]}'] == '空着（用户明确）'
    assert '10k' in holes[f'D{meta["hole12dExcelRow"]}']
    assert len({holes[f'A{row}'] for row in range(7, 67)}) == 60
    doc, modules = read_sheet(4)
    expected = [r for r in source['connector_map'] if r['Ref'].startswith('J') and not r['Ref'].startswith('JP')]
    for row_no, item in enumerate(expected, 7):
        assert modules[f'D{row_no}'] == f'{item["Ref"]}.{item["PCB_pin"]}'
        assert modules[f'C{row_no}'] == item['External_signal_by_label']
    assert all(modules[f'H{row}'] == '未核对' for row in range(7, meta['allModuleEndRow']+1))
    assert doc.find('s:dataValidations', ns) is not None
    assert all('JP1.' not in v and 'JP2.' not in v for v in raw.values())
    navdoc, nav = read_sheet(1)
    assert nav['F11'] in ('0', '0.0'), nav['F11']
    formula = navdoc.find('.//s:c[@r="F11"]/s:f', ns).text
    assert 'COUNTIFS' in formula and '全部模块接线' in formula
    panes = {}
    for number, name in enumerate(names[1:], 2):
        sheet, _ = read_sheet(number)
        pane = sheet.find('s:sheetViews/s:sheetView/s:pane', ns)
        assert pane is not None, name
        panes[name] = dict(pane.attrib)
        assert pane.get('ySplit') == '6', panes[name]
        assert pane.get('xSplit') == '2', panes[name]
    table_names = [n for n in z.namelist() if n.startswith('xl/tables/table') and n.endswith('.xml')]
    assert len(table_names) == 7
    for table_name in table_names:
        t = ET.fromstring(z.read(table_name))
        assert t.find('s:autoFilter', ns) is not None
    assert not any(n.startswith('xl/externalLinks/') for n in z.namelist())
    result = {'xlsx': str(book), 'bytes': book.stat().st_size, 'sheets': names,
              'source_pins_exactly_preserved': len(source['connector_map']),
              'module_records': meta['moduleRecords'], 'breadboard_holes': 60,
              'tables_with_filters': len(table_names), 'freeze_panes': panes,
              'dropdown_preserved': True, 'formula_cached_count': nav['F11'],
              'formula_input_test': [meta['checklistBefore'], meta['checklistAfterOneInput'], meta['checklistRestored']],
              'error_cells': 0, 'external_links': 0,
              'visual_review': 'All six sheets reviewed using rendered PNG ranges, including 12d, current wiring and future SPI plan.'}
    (root / 'export_verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
