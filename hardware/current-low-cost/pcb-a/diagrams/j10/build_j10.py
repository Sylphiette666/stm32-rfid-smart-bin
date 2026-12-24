"""Annotate the editable A1 board SVG without changing its geometry."""
from pathlib import Path
import csv,xml.etree.ElementTree as ET
P=Path(__file__).resolve().parents[2]
ns='http://www.w3.org/2000/svg';ET.register_namespace('',ns)
board=ET.parse(P/'renders/board-assembly-top.svg').getroot()
board.attrib.update(x='5',y='16',width='100',height='100')
root=ET.Element('{'+ns+'}svg',{'width':'2040','height':'1440','viewBox':'0 0 170 120'})
ET.SubElement(root,'{'+ns+'}rect',width='170',height='120',fill='white')
for node in board.iter():
    for key,value in list(node.attrib.items()):
        node.set(key,value.replace('#F2EDA1','#183547').replace('#AFAFAF','#183547'))
root.append(board)
def el(tag,**attrs):return ET.SubElement(root,'{'+ns+'}'+tag,{k.replace('_','-'):str(v) for k,v in attrs.items()})
def text(x,y,s,size=3.5,color='#183547',weight='normal'):
 e=el('text',x=x,y=y,font_size=size,fill=color,font_family='PingFang SC,Arial',font_weight=weight);e.text=s
text(5,7,'A1 100×100 mm：J10 接口位置',5,weight='bold')
text(5,12,'元件面俯视，未镜像；J1–J6 端子在左侧',3.2)
el('ellipse',cx=83,cy=35.08,rx=3.6,ry=7.9,fill='none',stroke='#d62828',stroke_width=.85)
el('path',d='M 87 29 L 111 23 L 119 23',fill='none',stroke='#d62828',stroke_width=.65)
text(112,18,'J10 = MCP_BUS',4.1,'#d62828','bold')
text(112,29,'接 MCP23017 模块',3.5,weight='bold')
text(112,36,'方焊盘在上：第 1 脚',3.1)
rows=[r for r in csv.DictReader((P/'connector-map.csv').open(encoding='utf-8-sig')) if r['Ref']=='J10']
labels=['VDD / VCC (3.3V)','GND','SCL','SDA','RESET / RST']
for i,(r,label) in enumerate(zip(rows,labels)):
 text(113,45+9*i,r['PCB_pin']+' → '+label,3.5,'#183547','bold')
text(112,94,'不是 STM32 的接口。',3.0)
text(112,101,'J11 / J12 是扩展 GPIO。',3.0)
text(112,108,'按模块丝印逐线连接。',3.0)
text(112,115,'断电接线。',3.0,'#d62828','bold')
ET.ElementTree(root).write(P/'diagrams/j10/J10_A1_marked.svg',encoding='utf-8',xml_declaration=True)
print(P/'diagrams/j10/J10_A1_marked.svg')
