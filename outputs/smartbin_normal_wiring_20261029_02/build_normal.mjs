import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const dir=path.dirname(fileURLToPath(import.meta.url));
const wb=Workbook.create();
const wires=wb.worksheets.add('当前正常接线');
const holes=wb.worksheets.add('面包板正常孔位');
const navy='#203864',ink='#202B3A',amber='#FFF2CC';
const rows=[];
const add=(name,from,to,type,note='')=>rows.push([`N${String(rows.length+1).padStart(2,'0')}`,name,from,to,type,note,'未核对']);

add('原A01 STM32主控板／核心板','USB口','电脑USB','原A05 USB数据线','当前独立低功耗台架唯一核心供电。此时不接A1 PCB、电池、电机或舵机动力。');
add('原A01核心板 → 原F09稳压模块','核心板5V','1117-3.3V模块 VIN','母对母杜邦线','这是5V输入端，1117的OUT才是外设3.3V。');
add('原A01 STM32核心板','GND','面包板10a','公对母杜邦线','作为台架公共地。');
add('原F09 3.3V稳压模块','GND','面包板10c','公对母杜邦线');
add('原F09 3.3V稳压模块','OUT','面包板12a','公对母杜邦线','3V3_EXT。核心板自身3V3输出保持不接，不与OUT并联。');
add('面包板GND跨接','10e','11a','公对公杜邦线');
add('面包板GND跨接','11e','13a','公对公杜邦线');
add('面包板3.3V跨接','12e','14a','公对公杜邦线','截至RC522接入时的目标接法；MPU VCC接14b。');

add('原A03 下载器 ST-Link V2','USB插头','电脑USB','下载器自身USB');
add('原A03 下载器 ST-Link V2','2号 SWCLK','核心板 CLK／PA14','母对母杜邦线','编号只适用于已确认的这只ST-Link外壳标签。');
add('原A03 下载器 ST-Link V2','4号 SWDIO','核心板 DIO／PA13','母对母杜邦线');
add('原A03 下载器 ST-Link V2','6号 GND','核心板SWD接口 GND','母对母杜邦线');
add('原A03 下载器 ST-Link V2','3.3V、5V供电脚','不接','不接','当前核心由自身USB供电。其它未用脚留空。');

add('原A06 USB转串口','USB口','电脑USB','模块自身USB／匹配USB线','模块名称按采购清单。COM6实际枚举为CH340，不据此改变TX/RX接法。');
add('原A06 USB转串口','TXD','核心板 A10／PA10','母对母杜邦线','模块发送接核心接收，串口逻辑要求3.3V。');
add('原A06 USB转串口','RXD','核心板 A9／PA9','母对母杜邦线','模块接收接核心发送。115200、8N1、无流控。');
add('原A06 USB转串口','GND','面包板10b','公对母杜邦线');
add('原A06 USB转串口','VCC／5V／3V3','不接','不接','只接信号TXD、RXD和公共地，不给核心并联供电。');

add('原B01 OLED显示屏','VCC','面包板12b','公对母杜邦线','接外设3.3V。');
add('原B01 OLED显示屏','GND','面包板10d','公对母杜邦线');
add('原B01 OLED显示屏','SCL','面包板20b','公对母杜邦线');
add('原B01 OLED显示屏','SDA','面包板21b','公对母杜邦线');

add('手册新增 MCP23017模块','VCC','面包板12c','公对母杜邦线','模块为HW-839，使用MCP23017 I²C版本。');
add('手册新增 MCP23017模块','GND','面包板11b','公对母杜邦线');
add('MCP23017左侧单排地址输入','A0','面包板11c','公对母杜邦线','地址脚接地。不要接成右侧GPIO A0。');
add('MCP23017左侧单排地址输入','A1','面包板11d','公对母杜邦线');
add('MCP23017左侧单排地址输入','A2','面包板13b','公对母杜邦线','A0/A1/A2全接地，7位地址为0x20。');
add('手册新增 MCP23017模块','SCL／SCK','面包板20c','公对母杜邦线');
add('手册新增 MCP23017模块','SDA／SI','面包板21c','公对母杜邦线');
add('手册新增 MCP23017模块','RESET','面包板17b','公对母杜邦线','本节点由下一行10kΩ电阻拉到3.3V；不接核心RST。');
add('复位上拉电阻（正常目标补齐）','10kΩ电阻一端插12d','另一端插17a','10kΩ电阻1只','本表列完整正常目标：12d接电阻。之前没有确认已安装，不能据此当成实物已接好。电阻无极性。');
add('手册新增 MCP23017模块','NC／SO、NC／CS、INTA／INTB','留空','不接','除给RC522用的GPIO A4外，其余本阶段未用GPIO不接外线。GPA7/GPB7软件输出0。');

add('手册H03 MPU6050模块','VCC','面包板14b','公对母杜邦线','当前台架按已曾识别成功的3.3V接入，不据此认定模块支持5V。');
add('手册H03 MPU6050模块','GND','面包板13c','公对母杜邦线');
add('手册H03 MPU6050模块','AD0','面包板13d','公对母杜邦线','接地，7位地址0x68。');
add('手册H03 MPU6050模块','SCL','面包板20d','公对母杜邦线','找SCL，不是XCL。');
add('手册H03 MPU6050模块','SDA','面包板21d','公对母杜邦线','找SDA，不是XDA。');
add('手册H03 MPU6050模块','INT、XCL、XDA','留空','不接');

add('原A01 STM32核心板','B6／PB6','面包板20a','公对母杜邦线','共享I²C SCL，与OLED、MCP和MPU的SCL同组。');
add('原A01 STM32核心板','B7／PB7','面包板21a','公对母杜邦线','共享I²C SDA，与OLED、MCP和MPU的SDA同组。');

add('原B02 RFID读卡器 RC522','GND','面包板13e','公对母杜邦线','本阶段13e接RC522公共地。');
add('原B02 RFID读卡器 RC522','3.3V','面包板14c','公对母杜邦线','仅接3.3V，不接5V。');
add('原B02 RFID读卡器 RC522','SDA／SS／CS','核心板 A4／PA4','母对母杜邦线','此SDA是SPI片选，不接面包板21排的I²C SDA。');
add('原B02 RFID读卡器 RC522','SCK','核心板 A5／PA5','母对母杜邦线','本阶段直接连接核心板PA5。');
add('原B02 RFID读卡器 RC522','MOSI','核心板 A7／PA7','母对母杜邦线','本阶段直接连接核心板PA7。');
add('原B02 RFID读卡器 RC522','MISO','核心板 A6／PA6','母对母杜邦线','本阶段直接连接核心板PA6。');
add('原B02 RFID读卡器 RC522','RST','MCP23017右侧 GPIO A4／GPA4','母对母杜邦线','看MCP针脚名一面，右侧双排“B4/A4”那行的A4针。与核心板A4是不同端点。');
add('原B02 RFID读卡器 RC522','IRQ','留空','不接');

const grid=[
 [10,'GND','10a 核心GND','10b USB串口GND','10c 1117 GND','10d OLED GND','10e → 11a','本排a～e内部连通。'],
 [11,'GND','11a ← 10e','11b MCP GND','11c MCP地址A0','11d MCP地址A1','11e → 13a','A0/A1是模块左侧地址输入。'],
 [12,'3V3_EXT','12a 1117 OUT','12b OLED VCC','12c MCP VCC','12d 10kΩ电阻端1','12e → 14a','电阻另一端17a。完整正常目标在此明确补齐12d上拉。'],
 [13,'GND','13a ← 11e','13b MCP地址A2','13c MPU GND','13d MPU AD0','13e RC522 GND','本阶段13e直接接RC522地。'],
 [14,'3V3_EXT','14a ← 12e','14b MPU VCC','14c RC522 3.3V','14d 留空','14e 留空','截至RC522，尚未接入FLASH。'],
 [17,'MCP_RESET_N','17a 10kΩ电阻端2','17b MCP RESET','17c 留空','17d 留空','17e 留空','RESET由10kΩ拉到12排3.3V，不直接拉地。'],
 [20,'I²C SCL','20a 核心B6/PB6','20b OLED SCL','20c MCP SCL/SCK','20d MPU SCL','20e 留空','只接四个SCL端点。'],
 [21,'I²C SDA','21a 核心B7/PB7','21b OLED SDA','21c MCP SDA/SI','21d MPU SDA','21e 留空','RC522 SDA不在此排。']
];
const bridge=[
 ['B1','公对公杜邦线','10e','11a','GND','第10排公共地扩展到第11排。'],
 ['B2','公对公杜邦线','11e','13a','GND','第11排公共地扩展到第13排。'],
 ['B3','公对公杜邦线','12e','14a','3V3_EXT','第12排3.3V扩展到第14排。'],
 ['上拉','10kΩ电阻','12d','17a','MCP_RESET_N上拉','这是面包板独立电阻，不是PCB R1。不用导线代替；17b接MCP RESET。']
];

function setup(sh,widths,lastRow){
 sh.showGridLines=false;
 const range=sh.getRange(`A1:${String.fromCharCode(64+widths.length)}${lastRow}`);
 range.format.font={name:'Arial',size:11,color:ink};range.format.verticalAlignment='center';range.format.rowHeight=52;
 widths.forEach((w,i)=>sh.getRange(`${String.fromCharCode(65+i)}1:${String.fromCharCode(65+i)}${lastRow}`).format.columnWidthPx=w);
}
function tbl(sh,address,name){const t=sh.tables.add(address,true,name);t.style='TableStyleMedium2';t.showFilterButton=true;return t;}
function header(sh,address){const r=sh.getRange(address);r.format.fill=navy;r.format.font={name:'Arial',size:11,bold:true,color:'#FFFFFF'};r.format.horizontalAlignment='center';r.format.rowHeight=36;}
setup(wires,[65,250,250,310,160,550,130],rows.length+18);
wires.tabColor=navy;
wires.getRange('A2').values=[['截至RC522接入的正常目标接线']];
wires.getRange('A2').format.font={name:'Arial',size:16,bold:true,color:navy};
wires.getRange('A3:G3').format.borders={bottom:{style:'thin',color:'#D7DFE8'}};
wires.getRange('A4').values=[['2026-10-29 · 仅当前阶段 · 不含排故回退、不含FLASH或后续SPI扩展 · 目标接法不代表现场验收']];
wires.getRange(`A6:G${rows.length+6}`).values=[['编号','采购清单名称／模块','从哪里来','接到哪里','线材／元件','接线说明','现场核对'],...rows];
wires.getRange(`A6:G${rows.length+6}`).format.wrapText=true;wires.getRange(`A7:G${rows.length+6}`).format.rowHeight=70;
tbl(wires,`A6:G${rows.length+6}`,'NormalStageWires');header(wires,'A6:G6');
wires.freezePanes.freezeRows(6);wires.freezePanes.freezeColumns(2);
wires.getRange(`G7:G${rows.length+6}`).format.fill=amber;
wires.getRange(`G7:G${rows.length+6}`).dataValidation={rule:{type:'list',values:['未核对','已接线','已核对']}};
const resetRow=rows.findIndex(r=>r[2].includes('10kΩ电阻一端'))+7;
wires.getRange(`B${resetRow}:F${resetRow}`).format.fill=amber;
const notesRow=rows.length+10;
wires.getRange(`A${notesRow}:C${notesRow+4}`).values=[
 ['本表边界','内容','说明'],
 ['包含模块','核心板、1117、下载器、USB串口、OLED、MCP23017、MPU6050、RC522','不接整机动力或A1 PCB。'],
 ['12d目标','10kΩ电阻跨12d与17a，MCP RESET接17b','补充完整正常目标，不推定此前已安装。'],
 ['供电操作','每次改线先断开全部USB，接好后统一恢复供电并按核心RST','模块放绝缘表面，所有插针应已焊牢。'],
 ['来源','本聊天截至RC522接入的接线指导，及A1 connector-map.csv J15','原采购编号与现手册编号分别标注。']
];
wires.getRange(`A${notesRow}:C${notesRow+4}`).format.wrapText=true;
wires.getRange(`A${notesRow}:C${notesRow+4}`).format.rowHeight=100;
header(wires,`A${notesRow}:C${notesRow}`);

setup(holes,[70,145,240,250,250,270,240,470],34);
holes.getRange('A2').values=[['面包板正常孔位（截至RC522）']];holes.getRange('A2').format.font={name:'Arial',size:16,bold:true,color:navy};
holes.getRange('A3:H3').format.borders={bottom:{style:'thin',color:'#D7DFE8'}};
holes.getRange('A4').values=[['每排a～e五孔内部连通。仅使用下表8排；f～j侧、电源长轨及其他排均未安排接线。']];
holes.getRange('A6:H14').values=[['排号','网络','a孔','b孔','c孔','d孔','e孔','说明'],...grid];
holes.getRange('A6:H14').format.wrapText=true;holes.getRange('A7:H14').format.rowHeight=78;
tbl(holes,'A6:H14','NormalBreadboardGroups');header(holes,'A6:H6');
holes.getRange('F9').format.fill=amber;
holes.freezePanes.freezeRows(6);holes.freezePanes.freezeColumns(2);
holes.getRange('A17').values=[['跨接线与电阻，两端孔位一览']];holes.getRange('A17').format.font={name:'Arial',size:14,bold:true,color:navy};
holes.getRange('A19:F23').values=[['编号','类型','起点孔','终点孔','网络／作用','说明'],...bridge];
holes.getRange('A19:F23').format.wrapText=true;holes.getRange('A20:F23').format.rowHeight=70;
tbl(holes,'A19:F23','NormalBridges');header(holes,'A19:F19');
holes.getRange('A26').values=[['找针脚时按丝印，不按照片中的左右顺序猜。RC522的SDA为片选，接核心A4；RC522的RST接MCP GPIO A4。']];

// Verify the planned breadboard occupancy and all module endpoints against the 40-hole grid.
const expectedHoles=new Set(grid.flatMap(r=>'abcde'.split('').map(l=>`${r[0]}${l}`)));
const targetOccupancy=new Map();
for(const r of rows){
 if(r[4]==='公对母杜邦线'){
  const m=r[3].match(/^面包板(\d+[a-e])$/);if(!m)throw new Error('Expected breadboard destination '+r[0]);
  if(targetOccupancy.has(m[1]))throw new Error('Two module wires share one hole '+m[1]);
  if(!expectedHoles.has(m[1]))throw new Error('Hole outside current stage '+m[1]);
  targetOccupancy.set(m[1],r[1]+' '+r[2]);
 }
}
for(const br of bridge){for(const h of [br[2],br[3]]){if(targetOccupancy.has(h))throw new Error('Bridge conflicts with module wire '+h);targetOccupancy.set(h,br[0]);}}
if(expectedHoles.size!==40||targetOccupancy.size!==33)throw new Error(`Unexpected occupancy ${expectedHoles.size}/${targetOccupancy.size}`);
if(!rows.some(r=>r[1].includes('RC522')&&r[2]==='GND'&&r[3]==='面包板13e'))throw new Error('RC522 GND changed');
if(!rows.some(r=>r[1].includes('MPU6050')&&r[2]==='VCC'&&r[3]==='面包板14b'))throw new Error('MPU power changed');
for(const n of ['15a','15b','22a','23a','24a'])if(targetOccupancy.has(n))throw new Error('Future-stage hole leaked '+n);
wb.recalculate();
const scan=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:20},maxChars:2000});
await fs.writeFile(path.join(dir,'normal_validation.json'),JSON.stringify({wireRecords:rows.length,plannedHoles:expectedHoles.size,occupiedHoles:targetOccupancy.size,unusedHoles:[...expectedHoles].filter(h=>!targetOccupancy.has(h)),resetExcelRow:resetRow,sourceScope:'截至RC522接入，正常目标，非已完成验收',formulaScan:scan.ndjson},null,2));
for(const [name,range,fn] of [['当前正常接线','A6:G16','normal_wires.png'],['面包板正常孔位','A1:H14','normal_holes.png'],['当前正常接线',`A${resetRow-2}:G${resetRow+2}`,'normal_reset.png'],['当前正常接线',`A${rows.length-3}:G${rows.length+6}`,'normal_rfid.png'],['面包板正常孔位','A17:F26','normal_bridges.png']]){
 const blob=await wb.render({sheetName:name,range,scale:1,format:'png'});await fs.writeFile(path.join(dir,fn),new Uint8Array(await blob.arrayBuffer()));
}
const out=path.join(dir,'当前阶段正常接线表_截至RC522_20261029.xlsx');
await (await SpreadsheetFile.exportXlsx(wb)).save(out);
console.log(JSON.stringify({output:out,sheets:2,wireRecords:rows.length,plannedHoles:expectedHoles.size,occupiedHoles:targetOccupancy.size,resetRow,scan:scan.ndjson},null,2));
