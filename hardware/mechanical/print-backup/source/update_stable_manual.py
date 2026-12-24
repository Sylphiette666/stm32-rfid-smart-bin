"""Append verified recovery-print guidance while preserving the original 330 steps."""
from pathlib import Path
from copy import deepcopy
import json,hashlib,shutil,re,math
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT

REPO=Path(__file__).resolve().parents[4]
ROOT=REPO/'hardware/mechanical/print-backup/stable-20261031/tilt50'
WORK=REPO.parent/'.p2s-stable-20261031/manual';WORK.mkdir(parents=True,exist_ok=True)
NAME='STM32与RFID智能移动垃圾桶_逐步组装与调试实施手册_图解增强版.docx'
published=REPO/'docs/manual'/NAME;before=WORK/'before.docx'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
if not before.exists():shutil.copy2(published,before)
assert sha(published)==sha(before),'Published manual changed since baseline; do not overwrite.'
slicing=json.loads((ROOT/'checks/slicing.json').read_text(encoding='utf-8'))
geom=json.loads((ROOT/'checks/geometry.json').read_text(encoding='utf-8'))
hours=lambda s:f'{s/3600:.1f}小时'

doc=Document(before);old=Document(before)
steps=lambda d:[p.text for p in d.paragraphs if re.match(r'步骤 \d{3}',p.text)]
assert len(steps(old))==330
for p in doc.paragraphs:
    if p.text.startswith('已增加四件同盘与舵机支架/托片'):
        p.text='本章保留整片轻量结构与支架接口；65.4—65.5为失败前的历史同盘方案。2026-10-31用户报告底板倾倒并带倒上平台，当前改用65.8—65.10的宽底斜撑双盘方案。底板和上平台各自一体打印，不切块、不拼接；安装面3mm、筋和已知安装区5mm。'
    elif p.text.startswith('推荐打开3mf/combined/P2S_ALL4_PLA_0p4_READY.3mf'):
        p.text='历史文件P2S_ALL4_PLA_0p4_READY.3mf包含四件侧立同盘参数；用户已报告此类排布中途倾倒，当前停止推荐。应改用65.8—65.10的两个新版工程，保持其摆放、整片几何与逐层打印设置。'
    elif p.text.startswith('已用官方Bambu Studio 02.08.02.61的P2S 0.4/Generic PLA配置实际完成切片'):
        p.text='这是历史同盘切片记录：Bambu Studio 02.08.02.61曾返回成功，估算25.5小时、550g PLA，但切片通过未能保证实物稳定。2026-10-31用户报告打印到剩余约12小时时倾倒并出现炒面；新版结构与实际切片结果见65.8—65.10。'

audit={'figures':[]}
namespace=dict(globals());namespace.update({'doc':doc,'audit':audit})
exec((REPO/'docs/manual/pcb-a-update-20261012/retained_formatting.py').read_text(encoding='utf-8'),namespace)
heading,para,figure,table=[namespace[k] for k in ['heading','para','figure','table']]

heading('65.8  失败后改为整片宽底斜撑打印',2,True)
para('用户照片和描述表明，底板倾倒后连带上平台倒塌；失效时剩余约12小时。首层脱底、翘边、板面晃动或喷头碰撞的先后关系尚未确认。旧版仅用薄brim配窄边侧立，当前改为有刚性底座和高框架的方案。',10)
figure(ROOT/'preview/A_supported_3d.png','图解 57  第一盘：底板50°斜放并自带三组宽底框架，舵机支架宽面贴床。','一整片底板由三组三角框架支撑，框架底脚通过两条厚轨连接，旁边的整体舵机支架以宽面贴床。',16.5)
table(['结构','新版尺寸与用途'],[
 ('底板','仍为280×220×5mm一整片；相对热床50°，打印高度约217.7mm。原孔位和轻量结构保持。'),
 ('刚性底座','每组撑脚展开175.2mm、宽12mm、厚3.2mm，底脚间用6mm宽、3.2mm厚连接轨连为整体。'),
 ('高位框架','三组205mm高三角框架；框架杆宽4mm、厚3.2mm。约每20mm设置可拆连接点，顶部距底板最高点约13mm。')
],[3.3,14.2],size=9.5)
para('底板本体没有切割或拼接。框架、底轨与0.48mm起始辅助边只用于打印；完工冷却后拆除辅助部分。它们不是装车时必须保留的外形，也不是把两块板拼在一起。',10)

heading('65.9  两盘文件与实际切片时间',2,True)
figure(ROOT/'preview/B_UPPER_TRAY_bed.png','图解 58  第二盘：整片上平台和小托片均平放；虚线为3mm brim预留。','上平台连续安装面贴床，凹腔朝上，小托片在后侧左角；两者均为完整单件，并避开后侧检测预留区。',12.0)
rows=[]
for key,label in [('A_BASE_STAND','第1盘：底板＋支架'),('B_UPPER_TRAY','第2盘：上平台＋托片')]:
    record=slicing['plates'][key]
    rows.append((label,hours(record['estimated_seconds']),f"{record['filament_g']:.0f}g"))
rows.append(('合计',hours(slicing['total_estimated_seconds']),f"{slicing['total_filament_g']:.0f}g"))
table(['打印任务','切片估算','PLA用量'],rows,[8.5,4.5,4.5],size=10)
para('两份工程位于print-backup/stable-20261031/tilt50/projects/，文件名分别含A_BASE_STAND与B_UPPER_TRAY。作为项目打开，按实际P2S 0.4mm喷嘴、纹理PEI和PLA重切片；两盘分别启动，第一盘取下并清理热床后再打印第二盘。',10)
para('官方Bambu Studio 02.08.02.61实际切片均返回0、无切片警告，两个原生3MF重读后的几何与位置和受测文件一致；不含可直接运行的G-code。时间包含两次机器起止脚本，不含人工取件与换盘；实际耗时和材料仍以本机重切片为准。',9.5)

heading('65.10  参数、拆撑与稳定性边界',2,True)
table(['项目','保存的参数与操作'],[
 ('打印参数','PLA；0.24mm层高、首层0.2mm、4道墙、30% gyroid、顶底各7层且最小厚1.6mm；纹理PEI热床60°C。'),
 ('已有支撑','第一盘的框架已在模型内。全局自动支撑关闭，3mm外侧brim间隙0；保持逐层打印、100%尺寸及文件方向。'),
 ('速度与附着','保留原PLA最大体积流量12mm³/s；外墙60mm/s。第一盘采用较低加速度，机器用标准速度模式；打印前清洁热床并做自动调平、动态流量校准。')
],[3.3,14.2],size=9.5)
figure(ROOT/'preview/C_cradle_side.png','图解 59  框架侧面投影：宽底脚承托整片斜板；各尺寸为辅助结构尺寸。','50度整片底板下方是205毫米高三角框架，撑脚长175.2毫米，底脚12毫米宽3.2毫米厚；可拆连接点沿板面分布。',12.4)
para('冷却后先取整件，再用斜口钳逐个剪断短连接点，移除框架、底轨和起始辅助边；最后修平残留小凸点。托住板面操作，不抓住板端扭折框架，也不沿板面撕拉。此处只拆辅助结构，不把板件切段。',9.5)
para('切片比较：30°仅底板约30.9小时/989g；加撑竖打双盘22.2小时/589g；加厚50°双盘22.8小时/642g，以约半小时换更宽支承。新版尚未实打或做承重试验，不能保证不倒；脱底、翘曲或刮碰即停。',9.5)
para('电机转接、电子托板孔和电池绑带槽仍需按实物规划，未集成在本模型内。原330步骤、装车孔位和高度链保持。',9.5)
out=WORK/NAME;doc.save(out)
assert steps(old)==steps(Document(out))
tables=lambda d:[[[c.text for c in r.cells] for r in t.rows] for t in d.tables]
assert tables(old)[:66]==tables(Document(out))[:66]
audit.update({'baseline_sha256':sha(before),'steps_preserved':330,'original_tables_preserved':66,
              'new_sections':['65.8','65.9','65.10'],'output':str(out)})
(WORK/'edit_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(audit,ensure_ascii=False),flush=True)
