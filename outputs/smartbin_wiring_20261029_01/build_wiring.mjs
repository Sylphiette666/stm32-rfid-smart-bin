import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const dir = path.dirname(fileURLToPath(import.meta.url));
const src = JSON.parse(await fs.readFile(path.join(dir, 'source_data.json'), 'utf8'));
const outPath = path.join(dir, '垃圾桶_面包板与模块接线总表_A1_20261029.xlsx');
const wb = Workbook.create();
const C = { navy:'#203864', blue:'#365F91', ink:'#202B3A', muted:'#596779', pale:'#F1F5FA', amber:'#FFF2CC', red:'#FCE4D6', white:'#FFFFFF', gray:'#D7DFE8' };
const sheets = {};
for (const n of ['接线导航','面包板逐孔','台架逐线','全部模块接线','跳帽与电平','A1逐针原表']) {
  sheets[n] = wb.worksheets.add(n);
  sheets[n].showGridLines = false;
}
const col = n => { let s=''; while(n){n--;s=String.fromCharCode(65+n%26)+s;n=Math.floor(n/26);}return s; };
function base(sh, lastCol, lastRow, widths) {
  const r=sh.getRange(`A1:${col(lastCol)}${lastRow}`);
  r.format.font={name:'Arial',size:11,color:C.ink};
  r.format.verticalAlignment='center';
  r.format.rowHeight=34;
  widths.forEach((w,i)=>{sh.getRange(`${col(i+1)}1:${col(i+1)}${lastRow}`).format.columnWidthPx=w;});
}
function title(sh, text, hint, lastCol) {
  sh.getRange('A2').values=[[text]];
  sh.getRange('A2').format.font={name:'Arial',size:16,bold:true,color:C.navy};
  sh.getRange(`A2:${col(lastCol)}2`).format.rowHeight=30;
  sh.getRange(`A3:${col(lastCol)}3`).format.borders={bottom:{style:'thin',color:C.gray}};
  sh.getRange('A4').values=[[hint]];
  sh.getRange('A4').format.font={name:'Arial',size:11,color:C.muted};
  sh.getRange('A4').format.wrapText=false;
}
function table(sh, headers, rows, name, widths, opts={}) {
  const start=opts.start??6, end=start+rows.length, nc=headers.length;
  base(sh,nc,end+2,widths);
  const target=sh.getRange(`A${start}:${col(nc)}${end}`);
  target.values=[headers,...rows];
  target.format.wrapText=true;
  target.format.rowHeight=opts.height??58;
  const t=sh.tables.add(`A${start}:${col(nc)}${end}`,true,name);
  t.style='TableStyleMedium2';
  t.showFilterButton=true;
  const hr=sh.getRange(`A${start}:${col(nc)}${start}`);
  hr.format.fill=C.navy;
  hr.format.font={name:'Arial',size:11,bold:true,color:C.white};
  hr.format.horizontalAlignment='center';
  hr.format.rowHeight=36;
  hr.format.borders={insideVertical:{style:'thin',color:C.white}};
  sh.freezePanes.freezeRows(start);
  sh.freezePanes.freezeColumns(opts.freezeColumns??2);
  if(opts.inputColumn) {
    const input=sh.getRange(`${opts.inputColumn}${start+1}:${opts.inputColumn}${end}`);
    input.format.fill=C.amber;
    input.dataValidation={rule:{type:'list',values:['未核对','已接线','已核对','暂不连接']}};
    input.conditionalFormats.add('containsText',{text:'未核对',format:{font:{color:'#9C6500'}}});
  }
  return {start,end,count:rows.length};
}

// Module names use the original procurement code where a verified correspondence exists.
const moduleByRef={
 J1:['原F01/F03/F04/F14/F15/F16','电池、保护、保险及总开关'],J2:['原F06','5V降压模块 HW-411/LM2596'],J3:['原F06','5V降压模块 HW-411/LM2596'],
 J4:['原D03','电机驱动板 TB6612FNG动力电源'],J5:['手册H12','SG90位置舵机电源'],J6:['手册电源分支','逻辑5V分配'],J7:['原F09','3.3V稳压模块 1117-3.3V'],
 J8:['原A01','STM32主控板／核心板 PA侧'],J9:['原A01','STM32主控板／核心板 PB侧'],J10:['手册新增','MCP23017 I2C IO扩展模块总线'],
 J11:['手册新增','MCP23017 GPIO A口'],J12:['手册新增','MCP23017 GPIO B口'],J13:['原B01／手册H02','OLED显示屏'],J14:['手册H03','MPU6050模块'],
 J15:['原B02','RFID读卡器 RC522'],J16:['手册H08','FLASH模块'],J17:['原B05','蓝牙模块 HC-05'],J18:['原A06','USB转串口'],
 J19:['原D03','电机驱动板 TB6612FNG控制'],J20:['手册H12','SG90位置舵机信号'],J21:['原C01','超声波模块 HC-SR04'],J22:['手册H13','DHT11温湿度模块'],
 J23:['原G11','双向电平转换 BSS138'],J24:['手册H11','旋转编码器'],J25:['原E10／原C07','MODE、BACK及盖闭合开关'],J26:['原C07','左右碰撞微动开关'],
 J27:['原D08／现手册2NC','物理急停 双常闭'],J28:['现手册补充','AO3400A及SOT23转接板'],J29:['现手册补充','白色LED 5mm'],
 J30:['手册H05／原E06需核驱动','蜂鸣器模块'],J31:['手册新增','DFPlayer Mini信号'],J32:['手册H09','光敏模块'],J33:['原C05/C04及手册新增','循迹、靠近、前障碍、投放输入']
};
const netMeaning={
 PA0:'核心PA0 → U1通道1 → 舵机信号',PA1:'核心PA1，电池ADC',PA2:'核心PA2，USART2 TX → HC-05 RX',PA3:'核心PA3，USART2 RX ← HC-05 TX',
 PA4:'核心PA4，RC522片选CS',PA5:'核心PA5，共享SPI SCK',PA6:'核心PA6，共享SPI MISO',PA7:'核心PA7，共享SPI MOSI',PA8:'核心PA8，电机PWMA',
 PA9:'核心PA9，USART1 TX → USB串口RXD',PA10:'核心PA10，USART1 RX ← USB串口TXD',PA11:'核心PA11，电机PWMB',PA12:'核心PA12，投放对射输入',PA15:'核心PA15，FLASH片选CS',
 PB0:'核心PB0，默认光敏AO',PB1:'核心PB1，12k/20k分压后的ECHO',PB3:'核心PB3，编码器CLK',PB4:'核心PB4，编码器DT',PB5:'核心PB5，急停门控前的使能请求',
 I2C_SCL:'核心PB6，共享I²C SCL',I2C_SDA:'核心PB7，共享I²C SDA',PB8:'核心PB8，前障碍输入',PB9:'核心PB9，蜂鸣控制',PB10:'核心PB10，经1kΩ → DFPlayer RX',
 PB11:'核心PB11，DHT DATA',PB12:'核心PB12，左右碰撞NC串联反馈',PB13:'核心PB13，急停反馈',PB14:'核心PB14，闭盖NO反馈',PB15:'核心PB15 → U1通道2 → 超声TRIG',
 MCP_GPA0:'MCP GPIO A0，电机AIN1',MCP_GPA1:'MCP GPIO A1，电机AIN2',MCP_GPA2:'MCP GPIO A2，电机BIN1',MCP_GPA3:'MCP GPIO A3，电机BIN2',
 MCP_GPA4:'MCP GPIO A4，RC522 RST',MCP_GPA5:'MCP GPIO A5，经R3驱动照明MOS栅极',MCP_GPA6:'MCP GPIO A6，DFPlayer BUSY输入',
 MCP_GPB0:'MCP GPIO B0，循迹左',MCP_GPB1:'MCP GPIO B1，循迹中',MCP_GPB2:'MCP GPIO B2，循迹右',MCP_GPB3:'MCP GPIO B3，靠近开盖',
 MCP_GPB4:'MCP GPIO B4，编码器按键SW',MCP_GPB5:'MCP GPIO B5，MODE',MCP_GPB6:'MCP GPIO B6，BACK',
 '3V3_EXT':'外置F09稳压输出3.3V', '3V3_CORE':'核心板自身3.3V输出／参考，独立于EXT',GND:'公共信号地；动力回流走粗线',
 '5V_BUS':'降压模块5V输出及板上分支',VBAT_SW:'保护输出经保险、总开关后的2S电池正极',MCP_RESET_N:'MCP复位，约10kΩ上拉EXT，独立于核心RST',
 STBY_OUT:'三管急停门控后的输出，接TB6612 STBY',SERVO_SIG_5V:'PA0经AHCT缓冲的5V舵机信号',US_TRIG_5V:'PB15经AHCT缓冲的5V超声触发',
 US_ECHO_RAW:'超声原始ECHO，先经R25/R26再到PB1',DF_RX:'PB10经板上R30=1kΩ后的串口TX',LED_GATE:'MCP GPA5经R3=100Ω后的MOS栅极',
 LED_POS:'5V经R5=220Ω后的白LED正端',LED_NEG:'白LED负端与MOS漏极',BUZZ_IN:'JP3选择3.3V直出或5V缓冲输出',
 V_MPU:'JP5选择的MPU供电',V_HC05:'JP6选择的HC-05供电',V_DHT:'JP7选择的DHT供电',V_BUZZ:'JP4选择的蜂鸣供电',
 DHT_DATA_RAW:'DHT模块侧DATA，5V分支须电平转换',FLASH_WP_N:'仅实际外露时按模块上拉处理',FLASH_HOLD_N:'仅实际外露时按模块上拉处理'
};

// The breadboard is a record of two explicitly separate layouts, never two wires in one hole.
const baseline={}, future={}, notes={};
function holes(row, current, planned, comment='') {
  for(let i=0;i<5;i++) {
    const h=`${row}${'abcde'[i]}`;
    baseline[h]=current[i]??'未分配';future[h]=planned[i]??'预留空孔';notes[h]=comment;
  }
}
holes(10,['核心GND','USB串口GND','F09 GND','OLED GND','跨接至11a'],['核心GND','USB串口GND','F09 GND','OLED GND','跨接至11a'],'GND组。a～e同侧五孔连通。');
holes(11,['来自10e','MCP GND','MCP左侧地址A0','MCP左侧地址A1','跨接至13a'],['来自10e','MCP GND','MCP左侧地址A0','MCP左侧地址A1','跨接至13a'],'GND组。这里的A0/A1是地址输入，不是右侧GPIO。');
holes(12,['F09 OUT','OLED VCC','MCP VCC','空着（用户明确）','MPU VCC已要求移回此孔'],['F09 OUT','OLED VCC','MCP VCC','10kΩ电阻端1，另一端17a','跨接至14a'],'3V3_EXT组。当前回退列与后续计划列不能混接。');
notes['12d']='重点差异：现场明确空着。右侧10kΩ仅为计划，未安装确认。';
notes['12e']='当前接MPU VCC；后续统一计划改为14a供电跨接，MPU VCC移至14b。';
holes(13,['来自11e','MCP左侧地址A2','MPU GND','MPU AD0','可能仍留RC522地线另一端，模块端已拔下'],['来自11e','MCP左侧地址A2','MPU GND','MPU AD0','跨接至15a'],'GND组。回退只确认RC522模块端拔下，不能断言整根线已取走。');
holes(14,['12e→14a跨接已要求取下','MPU VCC已要求移回12e','可能仍留RC522电源线，模块端已拔下','未分配','未分配'],['来自12e的3.3V','MPU VCC','RC522 3.3V','FLASH VCC','预留3.3V空孔'],'未来3.3V扩展组。回退后此排未获得电源跨接。');
holes(15,Array(5).fill('未规划／未接入'),['来自13e的GND','RC522 GND','FLASH GND','预留GND空孔','预留GND空孔'],'本文件新增的后续GND扩展计划。当前未执行。');
holes(17,['原计划10kΩ电阻端2，实际未确认','原指导MCP RESET，实物去向待核','未分配','未分配','未分配'],['10kΩ电阻端2，另一端12d','MCP RESET','留空','留空','留空'],'MCP RESET节点。不可把本排当GND或直接给核心NRST。');
holes(20,['核心B6/PB6','OLED SCL','MCP SCL/SCK','MPU SCL','未分配'],['核心B6/PB6','OLED SCL','MCP SCL/SCK','MPU SCL','预留SCL空孔'],'I²C SCL组，逻辑上拉只到3V3_EXT。');
holes(21,['核心B7/PB7（待重接确认）','OLED SDA（待重接确认）','MCP SDA/SI（待重接确认）','MPU SDA（待重接确认）','未分配'],['核心B7/PB7','OLED SDA','MCP SDA/SI','MPU SDA','预留SDA空孔'],'当前SDA/PB7被采样为低。重接指导尚未收到完成反馈。');
holes(22,Array(5).fill('未规划／未接入'),['核心A5/PA5','RC522 SCK','FLASH CLK/SCK','预留SPI SCK空孔','预留SPI SCK空孔'],'后续新增共享SPI组；取代RC522直接接核心A5的旧试接线。');
holes(23,Array(5).fill('未规划／未接入'),['核心A7/PA7','RC522 MOSI','FLASH DI/MOSI','预留SPI MOSI空孔','预留SPI MOSI空孔'],'后续新增共享SPI组，MOSI从核心输出。');
holes(24,Array(5).fill('未规划／未接入'),['核心A6/PA6','RC522 MISO','FLASH DO/MISO','预留SPI MISO空孔','预留SPI MISO空孔'],'后续新增共享SPI组，两模块片选必须分开。');
const holeRows=Object.keys(baseline).map(h=>{
 const n=parseInt(h);let net=n<=11||n===13||n===15?'GND':n===12||n===14?'3V3_EXT':n===17?'MCP_RESET_N':n===20?'I2C_SCL':n===21?'I2C_SDA':n===22?'SPI_SCK':n===23?'SPI_MOSI':'SPI_MISO';
 return [h,net,baseline[h],future[h],h==='12d'?'用户明确':n>=22||n===15?'仅后续计划':n===21?'待排故／待现场核对':'按接线指导记录，未逐孔验收',notes[h],''];
});

const bench=[];
const b=(name,pin,actual,plan,type,note='')=>bench.push([`T${String(bench.length+1).padStart(3,'0')}`,name,pin,actual,plan,type,note,'']);
b('原A01核心板 → 原F09稳压','核心5V → 1117 VIN','两端直连','保持两端直连','母对母','仅当前独立低功耗USB台架。整机5V从A1供，不并用核心USB。');
b('原A01 STM32核心板','GND','10a','10a','公对母');
b('原A06 USB转串口','GND','10b','10b','公对母','COM6实际枚举为CH340，已有串口双向通信记录。');
b('原F09 1117-3.3V','GND','10c','10c','公对母');
b('原B01 OLED','GND','10d','10d','公对母');
b('面包板公共地','10e → 11a','按此前指导跨接','保持10e → 11a','公对公');
b('MCP23017模块','GND','11b','11b','公对母');
b('MCP23017左侧地址输入','A0','11c','11c','公对母','左侧地址A0与右侧GPIO A0是不同针脚。');
b('MCP23017左侧地址输入','A1','11d','11d','公对母');
b('面包板公共地','11e → 13a','按此前指导跨接','保持11e → 13a','公对公');
b('MCP23017左侧地址输入','A2','13b','13b','公对母','三个地址输入全接地，对应7位地址0x20。');
b('原F09 1117-3.3V','OUT','12a','12a','公对母','输出网络为3V3_EXT，绝不与核心3V3并联。');
b('原B01 OLED','VCC','12b','12b','公对母');
b('MCP23017模块','VCC','12c','12c','公对母');
b('MCP RESET上拉电阻','10kΩ两端','12d实际空；其他位置是否有上拉未确认','12d ↔ 17a','10kΩ电阻1只','计划尚未装入确认；电阻无极性。排故回退阶段先保持12d现状。');
b('MCP23017模块','RESET','原指导17b，实际待核','17b','公对母','与17a电阻端同组，独立于核心RST。');
b('手册H03 MPU6050','VCC','已要求从14b恢复12e','14b','公对母','当前3.3V接入曾识别成功，不证明此模块完整输入范围或5V耐受。');
b('手册H03 MPU6050','GND','13c','13c','公对母');
b('手册H03 MPU6050','AD0','13d','13d','公对母','地址0x68。');
b('原A01 STM32核心板','B6/PB6','20a','20a','公对母');
b('原B01 OLED','SCL','20b','20b','公对母');
b('MCP23017模块','SCL/SCK','20c','20c','公对母','MCP23017的I²C时钟。');
b('手册H03 MPU6050','SCL','20d','20d','公对母','XCL留空。');
b('原A01 STM32核心板','B7/PB7','21a，重接尚未确认','21a','公对母','当前实际采样PB7低，程序已释放SDA。');
b('原B01 OLED','SDA','21b，重接尚未确认','21b','公对母');
b('MCP23017模块','SDA/SI','21c，重接尚未确认','21c','公对母');
b('手册H03 MPU6050','SDA','21d，重接尚未确认','21d','公对母','XDA留空。');
b('原A03 ST-Link V2','2号SWCLK','核心CLK/PA14','保持核心CLK/PA14','母对母','编号按已确认的这只下载器外壳标签，不推广到其它型号。');
b('原A03 ST-Link V2','4号SWDIO','核心DIO/PA13','保持核心DIO/PA13','母对母');
b('原A03 ST-Link V2','6号GND','核心SWD GND','保持核心SWD GND','母对母');
b('原A03 ST-Link V2','3.3V、5V供电脚','不接核心','保持不接核心','不接','核心当前由自身USB供电。');
b('原A06 USB转串口','TXD','核心A10/PA10','保持核心A10/PA10','母对母','串口模块输出应为3.3V逻辑。');
b('原A06 USB转串口','RXD','核心A9/PA9','保持核心A9/PA9','母对母');
b('原A06 USB转串口','VCC/5V/3V3','不接核心','保持不接核心','不接');
b('后续3.3V扩展','12e → 14a','回退时已要求取下','12e → 14a','公对公','必须同时将MPU VCC由12e移到14b。');
b('后续GND扩展','13e → 15a','未执行','13e → 15a','公对公','接前移除13e上可能残留的旧RC522地线。');
b('原B02 RC522','GND','RC522端已拔下','15b','公对母','本文件后续统一计划用15b，旧13e直连方案已撤回。');
b('原B02 RC522','3.3V','RC522端已拔下','14c','公对母','仅3.3V。');
b('原B02 RC522','SDA/SS/CS','RC522端已拔下','核心A4/PA4','母对母','SPI片选，不接21排I²C SDA。');
b('原B02 RC522','RST','RC522端已拔下','MCP GPIO A4/GPA4','母对母','MCP右侧B4/A4那行的A4针，与核心A4是不同端点。');
b('后续共享SPI','核心A5/PA5','原RC522线模块端已拔；另一端待核','22a','公对母','新增共享组。');
b('后续共享SPI','核心A7/PA7','原RC522线模块端已拔；另一端待核','23a','公对母');
b('后续共享SPI','核心A6/PA6','原RC522线模块端已拔；另一端待核','24a','公对母');
b('原B02 RC522','SCK','RC522端已拔下','22b','公对母');
b('原B02 RC522','MOSI','RC522端已拔下','23b','公对母');
b('原B02 RC522','MISO','RC522端已拔下','24b','公对母');
b('原B02 RC522','IRQ','不接','不接','不接');
b('手册H08 FLASH模块','VCC','尚未接入','14d','公对母','仅已确认的3.3V SPI NOR。固件支持范围见导航。');
b('手册H08 FLASH模块','GND','尚未接入','15c','公对母');
b('手册H08 FLASH模块','CS/CS#','尚未接入','核心A15/PA15','母对母','与RC522片选PA4分开。');
b('手册H08 FLASH模块','CLK/SCK','尚未接入','22c','公对母');
b('手册H08 FLASH模块','DI/MOSI','尚未接入','23c','公对母');
b('手册H08 FLASH模块','DO/MISO','尚未接入','24c','公对母');
b('手册H08 FLASH模块','WP#、HOLD#（若外露）','尚未接入','待模块资料确认同轨上拉','按模块情况','无对应外露针脚时不接。不能把模块针序当A1 J16针序。');
b('MCP23017模块','NC/SO、NC/CS、INTA/INTB','此前指导留空，实际未逐针核对','留空','不接','右侧GPIO GPA7/GPB7不外接，软件输出0。');
b('手册H03 MPU6050','INT、XCL、XDA','此前指导留空','留空','不接');

// Full machine wiring is a separate plan for migration to A1, not a USB/breadboard power plan.
const all=[];
const add=(name,pin,dest,signal,condition,origin='S1')=>all.push([`W${String(all.length+1).padStart(3,'0')}`,name,pin,dest,signal,condition,origin,'未核对','']);
for(const r of src.connector_map.filter(r=>/^J\d+$/.test(r.Ref))) {
 const m=moduleByRef[r.Ref];
 add(`${m[0]} ${m[1]}`,r.External_signal_by_label,`${r.Ref}.${r.PCB_pin}`,netMeaning[r.Net]??r.Net,r.Notes);
}
add('原A03 下载器 ST-Link V2','SWCLK（本只2号）','核心CLK/PA14','SWD时钟','整机下载仍走SWD，正常核心供电来自A1。','S2');
add('原A03 下载器 ST-Link V2','SWDIO（本只4号）','核心DIO/PA13','SWD数据','保留下载口。','S2');
add('原A03 下载器 ST-Link V2','GND（本只6号）','核心SWD GND','公共地','下载器电源输出不并入系统电源。','S2');
add('原A03 下载器 ST-Link V2','3.3V/5V输出','留空','供电不接','只有真实VTref输入才按下载器资料接参考；本台架没有连接这些输出。','S2');
for(const a of ['A0','A1','A2'])add('手册新增 MCP23017','左侧地址'+a,'模块侧GND','I²C地址0x20','不要接成右侧同名GPIO；对应台架11c、11d、13b。','S2/S3');
for(const a of ['GPA7','GPB7'])add('手册新增 MCP23017',a,'不接外线','软件输出0','此处是GPIO，不是地址输入。','S3/S4');
add('手册新增 MCP23017','RESET上拉','约10kΩ接3V3_EXT','MCP_RESET_N','A1板R10。面包板12d实际空着，上拉实际位置未确认。','S1/S2/S3');
add('手册新增 MCP23017','NC/SO、NC/CS、INTA/INTB','留空','本版不用','MCP23017 I²C版，不能拿MCP23S17替代。','S2/S3');
add('手册H03 MPU6050','AD0','模块侧GND','地址0x68','当前3.3V接入曾识别。JP5最终选择仍按实物VIN要求。','S2/S3/S4');
add('手册H03 MPU6050','INT、XCL、XDA','留空','本版轮询读取','SCL/SDA与辅助接口XCL/XDA分开。','S2/S4');
add('原B02 RC522','IRQ','留空','本版不用','SDA标识在SPI工作方式下为片选。','S1/S3');
add('原B05 HC-05','KEY/EN、STATE（若有）','本版通常留空','非UART基本四线','进入AT配置时按该模块资料另安排。','S3');
add('原D03 TB6612FNG','AO1','原D01电机A端1','电机A动力输出','使用短22AWG或合适更粗软线，不走面包板。左右安装方向后续校准。','S3');
add('原D03 TB6612FNG','AO2','原D01电机A端2','电机A动力输出','不得接系统GND代替驱动输出。','S3');
add('原D03 TB6612FNG','BO1','原D01电机B端1','电机B动力输出','电机支架先装底板，再装电机与轮子。','S2/S3');
add('原D03 TB6612FNG','BO2','原D01电机B端2','电机B动力输出','两个电机型号相同，先架空测试。','S3');
add('原D01 两个电机','各电机两端','每只跨接100nF/104','刷火抑制','无极性，贴近端子，不与动力输出短接。','S3');
add('手册新增 DFPlayer Mini','VCC','J6逻辑5V分支','5V_LOGIC','电源与主回流用适当线径独立分支，不通过J31细信号线。','S1/S3');
add('手册新增 DFPlayer Mini','电源GND','J6逻辑GND分支','GND','就近100µF与100nF电容，电解注意极性。','S1/S3');
add('手册新增 DFPlayer Mini','SPK1','8Ω/1W喇叭端1','桥接音频输出','喇叭两端都不接GND，小音量起步。','S3');
add('手册新增 DFPlayer Mini','SPK2','8Ω/1W喇叭端2','桥接音频输出','不是把SPK2接地。','S3');
add('手册新增 DFPlayer Mini','TX','留空','USART3本版仅发送','模块RX由PB10经1kΩ输入；模块TX不接PB11。','S1/S4');
add('手册新增 MicroSD TF卡','卡片','DFPlayer卡槽','语音文件存储','独立FLASH负责账本，TF卡不能替代该FLASH模块。','S3');
for(const name of ['三路红外循迹模块','靠近开盖红外避障模块','前方红外避障模块','原C04对射接收端']){
 add(name,'VCC','J33.1或J33.2中选一个','3.3V或5V','按实际模块供电规格选择。同一个VCC不能同时接两路电源。','S1/S3');
 add(name,'GND','J33.3／可靠公共地分支','GND','六路数字输入只有确认<=3.3V或完成适配后才接指定GPIO。','S1/S3');
}
add('原C04 对射发射端','VCC/GND','匹配的外设电源及公共地','发射器供电','按发射器额定电压，不把光电发射管当带限流成品模块直接接。','S3');
add('原C07 碰撞微动回路','右侧COM','左侧NC','NC串联中间线','右NC接J26.1，左COM接J26.2。两个NO端不用。','S1/S3');
add('原F01/F03/F04 电池系统','带保护输出P+','原F15保险丝座输入','电池保护输出','现有双节电池盒总输出曾0V，保护配置待核。不得按已合格电池包使用。','S2/S3');
add('原F15 保险丝座','输出','原F16总开关输入','串联3A保险丝','不短接保险丝；座、线规与直流额定按现有件确认。','S3');
add('原F16 总电源开关','输出','J1.1','VBAT_SW','船型开关已持有，直流额定待核。','S1/S2');
add('原F01/F03/F04 电池系统','保护输出P-','J1.2','系统GND','不是随意连接BMS电芯采样端。','S3');
add('原F05 2S锂电充电器','充电输出','与电池厂家规定匹配的接口','8.4V CC/CV','充电时从整机拔下电池；接口正负和保护接法待现有电池资料确认。','S2/S3');
add('原A01 STM32核心板','USB口','整机使用时不接','USB台架与A1整机供电分开','正常A1系统由板上5V供核心。独立USB台架不连接电池/A1动力和业务线束。','S1/S3');

const jumpRows=[];
for(const ref of [...new Set(src.connector_map.filter(r=>/^JP/.test(r.Ref)).map(r=>r.Ref))]) {
 const rr=src.connector_map.filter(r=>r.Ref===ref);
 const meaning=rr.map(r=>`${r.PCB_pin}=${r.Net}`).join('，');
 const names={JP3:'蜂鸣信号选择',JP4:'蜂鸣电源选择',JP5:'MPU供电选择',JP6:'HC-05供电选择',JP7:'DHT供电选择',JP8:'DHT数据直连',JP9:'电池ADC连接',JP10:'MCP复位测试'};
 jumpRows.push([ref,names[ref],meaning,ref==='JP9'?'1–2闭合':'不装帽',rr[0].Notes,'仅A1 PCB；不是面包板孔号','未核对','']);
}
const adaptation=[
 ['I²C上拉','SCL、SDA → 3V3_EXT','全总线已有上拉须合计，不能每块板无条件叠加','R8/R9条件装4.7kΩ；不能拉到5V','S3／A1装配说明'],
 ['MCP复位上拉','RESET → 10kΩ → 3V3_EXT','MCP RESET独立于核心NRST','A1 R10默认装；台架计划12d至17a，12d现场空','S1/S2/S3'],
 ['5V数字输入适配','模块DO → 10kΩ → 2N3904 B','E接GND，B经100kΩ接GND，C经10kΩ上拉3V3_EXT','C接目标输入，逻辑反相；每条确需适配的通道独立一组','手册步骤125'],
 ['六路IR输入','左/中/右循迹、靠近、前障碍、对射','对应GPB0/1/2/3、PB8、PA12','只有实际输出安全时直连；5V高电平走上一行适配','J33／手册25章'],
 ['HC-SR04 ECHO分压','ECHO → 12kΩ → PB1节点','PB1节点经20kΩ接GND','A1 R25/R26；5V输入约3.125V，禁止旁路直接进核心','S1/S3'],
 ['DHT11 3.3V分支','JP7选1–2，JP8闭合','DATA及上拉都在安全3.3V侧','按具体模块低压工作能力确认，不能把裸管脚序当模块丝印','J22/J23'],
 ['DHT11 5V分支','JP7选2–3，JP8断开','BSS138 HV=5V、LV=3V3_EXT、GND共地','模块DATA接HV通道，PB11接对应LV通道；不能用NPN单向反相替代','J22/J23'],
 ['FLASH片选/控制上拉','CS与必要的WP#/HOLD#保持确定','CS=PA15，RC522 CS=PA4','R12默认10kΩ；R13/R14仅实际外露且无同轨上拉时安装','A1装配BOM'],
 ['电池ADC','VBAT_SW → R1=33kΩ → PA1节点','PA1节点经R2=10kΩ接GND，经JP9连核心','电池满电8.4V时约1.953V；未接电池时STATUS的VBAT不是实测电池值','S1/S3/S4'],
 ['电机STBY门控','核心PB5 → R21=1kΩ → STBY_OUT','Q1/Q2/Q3三管急停电路与双NC接口必须完成','禁止直接用杜邦线把核心PB5跨接至TB6612 STBY绕过门控','A1装配BOM／手册27章'],
 ['白LED/MOS','GPA5 → R3=100Ω → AO3400A G','R4=100kΩ跨G-S，S接GND，D接LED负端','LED正端经R5=220Ω接5V；AO3400A先焊转接板按G/S/D连接','J28/J29及BOM'],
 ['蜂鸣偏置','PB9默认不响电平','R36下拉与R37上拉只装一只','默认R36；低有效模块改R37到3V3_CORE并先拆R36，不拉5V','A1装配BOM'],
 ['编码器上拉','CLK/DT → PB3/PB4','模块EXT上拉与板上CORE上拉二选一','R27/R28默认不装；SW也须有效同轨上拉或MCP内部上拉','J24及BOM'],
 ['DFPlayer控制','PB10 → R30=1kΩ → RX','BUSY → GPA6前确认输出电平','BUSY若5V则条件NPN适配并记录反相；喇叭SPK1/SPK2都不接地','J31／手册33章'],
 ['光敏AO','AO → PB0','默认LIGHT_DIGITAL=0','优先确认3.3V供电和安全AO。只有DO时改软件模式；模拟AO不经过NPN开关适配','J32／config.h']
];
const ahct=[
 [1,'/1OE','GND','通道1使能'],[2,'1A','核心PA0','R6=10kΩ下拉'],[3,'1Y','SERVO_SIG_5V → J20.1','舵机信号，动力电源走J5'],
 [4,'/2OE','GND','通道2使能'],[5,'2A','核心PB15','R7=10kΩ下拉'],[6,'2Y','US_TRIG_5V → J21.3','超声TRIG'],[7,'GND','GND','电源地'],
 [8,'3Y','BUZZ_5V → JP3.3','蜂鸣可选5V控制'],[9,'3A','核心PB9','R36/R37保持确定不响电平'],[10,'/3OE','GND','通道3使能'],
 [11,'4Y','不接','通道4禁用'],[12,'4A','GND','不用的输入固定'],[13,'/4OE','5V_BUS','通道4禁用'],[14,'VCC','5V_BUS','C8=100nF跨14与7脚附近']
];

// Populate operational views.
const hp=table(sheets['面包板逐孔'],['孔位','网络','当前回退基线／实物反馈','后续RC522＋FLASH统一计划','状态依据','接线说明','现场记录'],holeRows,'BreadboardHoles',[70,130,300,300,210,430,160],{height:68,freezeColumns:2});
title(sheets['面包板逐孔'],'面包板逐孔分配','仅a～e侧。第12排为3.3V，第13排为GND。未列出的排及f～j侧不作本表指定连接。',7);
sheets['面包板逐孔'].getRange(`G7:G${hp.end}`).format.fill=C.amber;
const hole12d=holeRows.findIndex(r=>r[0]==='12d')+7;
sheets['面包板逐孔'].getRange(`C${hole12d}:E${hole12d}`).format.fill=C.red;

const bp=table(sheets['台架逐线'],['记录号','清单名称','模块端／端点1','当前回退接法','后续统一计划','线材／元件','记录依据与限制','现场记录'],bench,'BenchWires',[70,240,190,310,260,130,430,160],{height:64,freezeColumns:2});
title(sheets['台架逐线'],'独立低功耗台架逐线表','当前台架不连接A1、电池、电机和舵机动力。后续列尚未执行，先恢复I²C通信。',8);
sheets['台架逐线'].getRange(`H7:H${bp.end}`).format.fill=C.amber;

const ap=table(sheets['全部模块接线'],['记录号','采购清单名称／模块','模块端针脚或触点','最终A1板侧／目的端','网络及对应核心端口','供电、适配及装配条件','来源编号','现场核对','实物备注'],all,'AllModuleWires',[75,310,240,190,300,550,100,130,180],{height:78,freezeColumns:2,inputColumn:'H'});
title(sheets['全部模块接线'],'全部模块与A1整机接线','本页为最终PCB装配计划。J编号是A1板端编号，不是商品模块的物理针序。',9);
sheets['全部模块接线'].getRange(`I7:I${ap.end}`).format.fill=C.amber;

const jsh=sheets['跳帽与电平'];
const jp=table(jsh,['跳帽','作用','板侧引脚定义','首次空载状态','运行选择条件','适用范围','现场核对','实物备注'],jumpRows,'JumperPlan',[85,170,350,150,580,230,130,180],{height:90,freezeColumns:2,inputColumn:'G'});
title(jsh,'跳帽、电平适配与AHCT引脚','只有JP3～JP10。先确认供电与电平条件，再选择跳帽；本表不要求增加示波器。',8);
let ar=jp.end+4;
jsh.getRange(`A${ar}`).values=[['电平与外围适配']];jsh.getRange(`A${ar}`).format.font={name:'Arial',size:14,bold:true,color:C.navy};
const adapStart=ar+2;
jsh.getRange(`A${adapStart}:E${adapStart+adaptation.length}`).values=[['适配项目','接线起点／处理','连接条件','来源','元件与接线边界'],...adaptation.map(r=>[r[0],r[1],r[2],r[4],r[3]])];
const adaptTable=jsh.tables.add(`A${adapStart}:E${adapStart+adaptation.length}`,true,'LevelAdaptations');adaptTable.style='TableStyleMedium2';adaptTable.showFilterButton=true;
jsh.getRange(`A${adapStart}:E${adapStart+adaptation.length}`).format.wrapText=true;
jsh.getRange(`A${adapStart}:E${adapStart+adaptation.length}`).format.rowHeight=100;
const ahStart=adapStart+adaptation.length+5;
jsh.getRange(`A${ahStart-2}`).values=[['SN74AHCT125N DIP14（板内焊接）']];jsh.getRange(`A${ahStart-2}`).format.font={name:'Arial',size:14,bold:true,color:C.navy};
jsh.getRange(`A${ahStart}:D${ahStart+ahct.length}`).values=[['芯片脚号','引脚名','连接到','用途与条件'],...ahct];
const ahTable=jsh.tables.add(`A${ahStart}:D${ahStart+ahct.length}`,true,'AHCTPins');ahTable.style='TableStyleMedium2';ahTable.showFilterButton=true;
jsh.getRange(`A${ahStart}:D${ahStart+ahct.length}`).format.wrapText=true;
jsh.getRange(`A${ahStart}:D${ahStart+ahct.length}`).format.rowHeight=56;
jsh.getRange(`A${jp.end+1}:H${ahStart+ahct.length+1}`).format.font={name:'Arial',size:11,color:C.ink};
jsh.getRange(`A${jp.end+1}:H${ahStart+ahct.length+1}`).format.verticalAlignment='center';
jsh.getRange(`A${adapStart}:E${adapStart}`).format.fill=C.navy;jsh.getRange(`A${adapStart}:E${adapStart}`).format.font={name:'Arial',size:11,bold:true,color:C.white};
jsh.getRange(`A${ahStart}:D${ahStart}`).format.fill=C.navy;jsh.getRange(`A${ahStart}:D${ahStart}`).format.font={name:'Arial',size:11,bold:true,color:C.white};
jsh.getRange(`A${adapStart}:E${adapStart}`).format.rowHeight=36;
jsh.getRange(`A${adapStart}:E${adapStart}`).format.horizontalAlignment='center';
jsh.getRange(`A${ahStart}:D${ahStart}`).format.rowHeight=36;
jsh.getRange(`A${ahStart}:D${ahStart}`).format.horizontalAlignment='center';
jsh.getRange(`A${ar}`).format.font={name:'Arial',size:14,bold:true,color:C.navy};
jsh.getRange(`A${ahStart-2}`).format.font={name:'Arial',size:14,bold:true,color:C.navy};

const rawRows=src.connector_map.map(r=>[r.Ref,r.Name,Number(r.PCB_pin),r.Net,r.External_signal_by_label,r.Connector_type,r.Notes]);
const rp=table(sheets['A1逐针原表'],['Ref','接口名称','PCB针号','网络','外部信号按标签','连接器定义','原始装配说明'],rawRows,'A1PinSource',[85,220,100,230,330,350,620],{height:80,freezeColumns:2});
title(sheets['A1逐针原表'],'A1 connector-map.csv 原始逐针表','保留原文件全部记录。不要把旧洞洞板、PCF8574或商品排针顺序套入本表。',7);
const sources=[...src.sources,
 {id:'S4',path:'D:\\Work\\嵌入式课设\\stm32-rfid-smart-bin\\firmware\\a1\\README.md、include\\config.h、src\\platform.c、src\\devices.c',sha256:'当前A1-0.1.0源代码，用于引脚及支持器件核对'},
 {id:'S5',path:'D:\\Work\\嵌入式课设\\stm32-rfid-smart-bin\\hardware\\current-low-cost\\pcb-a\\manufacturing\\bom.csv 与 order-and-assembly.md',sha256:'用于电阻、电平适配、跳帽及动力边界核对'},
 {id:'S6',path:'本聊天2026-10-29用户反馈：MPU已找到；12d空着；RC522已撤下；回退已恢复；OLED有文字',sha256:'实物反馈优先于此前计划，未反馈的孔位不记为现场验收'},
 {id:'S7',path:'D:\\Work\\嵌入式课设\\方案一_STM32_RFID积分式智能移动垃圾桶_硬件采购BOM清单_最终交付.docx',sha256:'仅用于原采购名称/编号对应；现手册编号单独注明'}
];
const sr=rp.end+4;
sheets['A1逐针原表'].getRange(`A${sr}:C${sr+sources.length}`).values=[['来源编号','文件或记录','校验／用途'],...sources.map(s=>[s.id,s.path,s.sha256])];
sheets['A1逐针原表'].getRange(`A${sr}:C${sr+sources.length}`).format.font={name:'Arial',size:11,color:C.muted};
sheets['A1逐针原表'].getRange(`A${sr}:C${sr+sources.length}`).format.wrapText=true;
sheets['A1逐针原表'].getRange(`A${sr}:C${sr+sources.length}`).format.rowHeight=120;

// Navigation presents results and the current fault before giving links to future plans.
const nav=sheets['接线导航'];base(nav,7,49,[185,320,310,30,250,130,190]);
title(nav,'智能移动垃圾桶 接线总表','SmartBin_A A1 · 2026-10-29 · 原采购编号与手册编号分别标注',7);
nav.tabColor=C.navy;sheets['面包板逐孔'].tabColor=C.blue;
nav.getRange('A6:C10').values=[
 ['当前项目','记录','本次执行边界'],
 ['I²C通信','MCP=0，MPU=0，OLED通信标志=0','PB7/SDA采样为低，正在排故。'],
 ['已成功的历史记录','MCP曾为1，MPU曾为1，OLED曾显示文字','历史成功不等于当前恢复。'],
 ['RC522','新增后未识别，现已要求撤下并收到恢复反馈','不要同时把后续各模块全部接入。'],
 ['12d实物','用户明确：空着','10kΩ上拉是计划，安装情况不能推定。']
];
nav.getRange('A6:C10').format.wrapText=true;nav.getRange('A6:C10').format.rowHeight=64;
nav.getRange('A6:C6').format.fill=C.navy;nav.getRange('A6:C6').format.font={name:'Arial',size:11,bold:true,color:C.white};
nav.getRange('B7:C7').format.fill=C.red;nav.getRange('B10:C10').format.fill=C.amber;
nav.getRange('E6:F9').values=[['项目','条目数'],['面包板孔位',holeRows.length],['台架逐线记录',bench.length],['全部模块计划记录（含留空项）',all.length]];
nav.getRange('E6:F6').format.fill=C.navy;nav.getRange('E6:F6').format.font={name:'Arial',size:11,bold:true,color:C.white};
nav.getRange('E6:F9').format.wrapText=true;nav.getRange('E6:F9').format.rowHeight=48;
nav.getRange('E11').values=[['A1计划现场已核对记录']];
nav.getRange('F11').formulas=[[`=COUNTIFS('全部模块接线'!$H$7:$H$${ap.end},"已核对")`]];
nav.getRange('F7:F11').setNumberFormat('0');
nav.getRange('E11').format.wrapText=true;
const guideRows=[
 ['面包板逐孔','按孔找线','列明10～24排中已使用/计划的60个孔，当前回退与后续计划分列。'],
 ['台架逐线','按模块端找线','核心、下载器、串口、1117、OLED、MCP、MPU及后续RC522/FLASH。'],
 ['全部模块接线','最终整机接线','覆盖A1全部J1～J33以及必要的模块侧额外接线。'],
 ['跳帽与电平','接入前查条件','JP3～JP10、5V输入适配、分压、AHCT14脚。'],
 ['A1逐针原表','查原设计','保留181条原始记录及文件来源；以模块丝印接线。']
];
nav.getRange('A13:C18').values=[['工作表','使用方式','内容'],...guideRows];
nav.getRange('A13:C18').format.wrapText=true;nav.getRange('A13:C18').format.rowHeight=56;
nav.getRange('A13:C13').format.fill=C.navy;nav.getRange('A13:C13').format.font={name:'Arial',size:11,bold:true,color:C.white};
const controls=[
 ['当前回退接法','保留已有USB低功耗台架。RC522模块端已拔下，MPU VCC已要求移回12e，12d保留实际空孔。'],
 ['后续统一计划','后续增加14排3.3V、15排GND、22～24排共享SPI。该列是新计划，尚未执行；不要与当前列混接。'],
 ['导线残留','用户只确认RC522模块端拔下，另一端可能仍占核心或面包板孔。采用后续表前，断电清理这些旧线。'],
 ['面包板内部连接','每排a～e五孔连通。f～j是另一组，中沟两侧不连。不同编号排互不连通。电源长轨本文件未分配。'],
 ['两路3.3V','核心3V3_CORE与外置稳压3V3_EXT只共地，不并联输出。'],
 ['台架和整机供电','当前核心USB仅用于独立低功耗台架。A1整机用外置电源；电池、电机、舵机主电流不走面包板或普通杜邦线。'],
 ['输入电平','5V数字DO、BUSY、DHT和超声ECHO按电平页条件处理，不能照GPIO名直接跨接。'],
 ['FLASH兼容范围','当前固件支持Winbond JEDEC EF4015/16/17/18（W25Q16/32/64/128的3.3V系列）；其它型号先适配。'],
 ['实物针序','核心标A4=PA4。MCP右侧GPIO A4=GPA4；MCP左侧A0/A1/A2为地址输入。编号相近不能互换。'],
 ['现场记录','浅黄色单元格留给你填实际接线与核对结果。计划表不自动标记为已完成或已通过。'],
 ['器件持有','MPU6050已找到。当前确认缺件0项；本文件不新增采购，不增加示波器要求。'],
 ['下一步尚未完成','上一条指导为断电重接21排SDA四线，尚未收到完成反馈。先恢复I²C，再按阶段接后续模块。']
];
nav.getRange('A21:B33').values=[['使用边界','说明'],...controls];
nav.getRange('A21:B33').format.wrapText=true;nav.getRange('A21:B33').format.rowHeight=100;
nav.getRange('B21:B33').format.columnWidthPx=560;
nav.getRange('A21:B21').format.fill=C.navy;nav.getRange('A21:B21').format.font={name:'Arial',size:11,bold:true,color:C.white};
// Restore width B to keep the opening compact and allow longer prose below to wrap naturally.
nav.getRange('B1:B49').format.columnWidthPx=420;
nav.getRange('A35:C39').values=[
 ['最近实际观测','结果','记录依据'],
 ['STATUS（回退后）','MCP=0 MPU=0 RFID=0 ARM=0','rfid_rollback_status_20261029_155004.log'],
 ['I²C GPIO','PB6高，PB7低；程序已释放两线','两次GPIOB寄存器采样相同'],
 ['OLED现场反馈','能看到文字','用户反馈；通信标志仍为0'],
 ['12d现场反馈','空着','用户明确纠正，不能写成已接10kΩ']
];
nav.getRange('A35:C39').format.wrapText=true;nav.getRange('A35:C39').format.rowHeight=60;
nav.getRange('A35:C35').format.fill=C.navy;nav.getRange('A35:C35').format.font={name:'Arial',size:11,bold:true,color:C.white};

// Independent content and topology checks before authoring export.
if(src.connector_map.length!==181)throw new Error(`Source pin record count changed: ${src.connector_map.length}`);
if(holeRows.length!==60)throw new Error('Expected 60 explicitly assigned holes');
const holeIds=holeRows.map(r=>r[0]);if(new Set(holeIds).size!==holeIds.length)throw new Error('Duplicate breadboard hole');
for(const ref of Array.from({length:33},(_,i)=>`J${i+1}`)) if(!all.some(r=>r[3].startsWith(ref+'.')))throw new Error('Module port missing '+ref);
if(jumpRows.length!==8||jumpRows.some(r=>['JP1','JP2'].includes(r[0])))throw new Error('Wrong jumper set');
if(baseline['12d']!=='空着（用户明确）')throw new Error('12d actual record lost');
if(!future['12e'].includes('14a')||future['14b']!=='MPU VCC'||future['15b']!=='RC522 GND')throw new Error('Future power fanout conflict');
for(const pair of [['10e','11a'],['11e','13a'],['12e','14a'],['13e','15a']]) {
  const nets=pair.map(h=>holeRows.find(r=>r[0]===h)[1]);if(nets[0]!==nets[1])throw new Error('Mixed-net jumper '+pair.join('→'));
}
wb.recalculate();
// Demonstrate that the editable A1 checklist count responds and restore it before export.
const before=nav.getRange('F11').values[0][0];
sheets['全部模块接线'].getRange('H7').values=[['已核对']];wb.recalculate();
const changed=nav.getRange('F11').values[0][0];
if(Number(changed)!==Number(before)+1)throw new Error('Checklist summary did not recalculate');
sheets['全部模块接线'].getRange('H7').values=[['未核对']];wb.recalculate();
if(Number(nav.getRange('F11').values[0][0])!==0)throw new Error('Checklist input not restored');
const errorScan=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:30},summary:'final formula error scan',maxChars:3000});
await fs.writeFile(path.join(dir,'formula_scan.ndjson'),errorScan.ndjson??'');
const inspect=await wb.inspect({kind:'table',range:'面包板逐孔!A17:F22',include:'values,formulas',tableMaxRows:6,tableMaxCols:6,maxChars:4000});
await fs.writeFile(path.join(dir,'critical_cells.ndjson'),inspect.ndjson??'');
await fs.writeFile(path.join(dir,'content_validation.json'),JSON.stringify({sourcePins:rawRows.length,breadboardHoles:holeRows.length,benchRecords:bench.length,moduleRecords:all.length,jumpers:jumpRows.length,ahctPins:ahct.length,sourceMap:src.sources[0],checklistBefore:before,checklistAfterOneInput:changed,checklistRestored:nav.getRange('F11').values[0][0],hole12dExcelRow:hole12d,allModuleEndRow:ap.end,sourcePinEndRow:rp.end,notes:'No hardware changes or extra probing performed while creating this workbook.'},null,2));
await fs.mkdir(path.join(dir,'previews'),{recursive:true});
for(const [name,range,filename] of [
 ['接线导航','A1:F18','01_navigation.png'],['面包板逐孔','A13:F23','02_breadboard.png'],['台架逐线','A6:H16','03_bench.png'],
 ['全部模块接线','A6:I14','04_modules.png'],['跳帽与电平','A6:H14','05_jumpers.png'],['A1逐针原表','A6:G14','06_source.png'],
 ['跳帽与电平',`A${adapStart}:E${adapStart+5}`,'07_levels.png'],['跳帽与电平',`A${ahStart}:D${ahStart+7}`,'08_ahct.png'],
 ['接线导航','A21:C39','09_scope.png'],['面包板逐孔','A42:G66','10_future_spi.png'],
 ['全部模块接线','A68:I82','11_i2c_spi.png'],['台架逐线','A18:H34','12_bench_reset.png']
]) {
  const blob=await wb.render({sheetName:name,range,scale:1,format:'png'});
  await fs.writeFile(path.join(dir,'previews',filename),new Uint8Array(await blob.arrayBuffer()));
}
const xlsx=await SpreadsheetFile.exportXlsx(wb);await xlsx.save(outPath);
console.log(JSON.stringify({output:outPath,sheets:6,sourcePins:rawRows.length,holes:holeRows.length,benchRecords:bench.length,moduleRecords:all.length,jumpers:jumpRows.length,formulaScan:errorScan.ndjson},null,2));
