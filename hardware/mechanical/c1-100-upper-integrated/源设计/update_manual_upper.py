"""Append the C1 100 mm Monolithic Upper Body (PLA & R3D PETG dual versions) section to the same-name Word manual.

- Never modifies or closes any running Word process.
- Rebuilds cleanly from recoverable backup before writing (never duplicates sections).
- Keeps all 330 original steps & existing tables intact.
- Performs 2-pass LibreOffice PDF rendering to populate exact TOC page numbers and render PNG previews.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[2]
WS_ROOT = REPO_ROOT.parent
MANUAL_NAME = "STM32与RFID智能移动垃圾桶_逐步组装与调试实施手册_图解增强版.docx"
ROOT_DOCX = WS_ROOT / MANUAL_NAME
REPO_DOCX = REPO_ROOT / "docs/manual" / MANUAL_NAME
BACKUP_DIR = WS_ROOT / ".c1-upper-integrated-manual-20261211-backup"
IMG_DIR = ROOT / "安装图"
LID_IMG_DIR = REPO_ROOT / "hardware/mechanical/c1-100-lid-and-linkage/安装图"
CHECK_DIR = ROOT / "装配与核验"
LID_CHECK_DIR = REPO_ROOT / "hardware/mechanical/c1-100-lid-and-linkage/装配与核验"
RENDER_DIR = Path("/Users/wanghiry/.gemini/antigravity/brain/ab0fbf5d-9424-4ba1-ac33-90a0aabc5b5e/scratch/manual_render_mono")

SOFFICE = "/Users/wanghiry/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/soffice"
PDFTOPPM = "/Users/wanghiry/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/pdftoppm"
FONTCONFIG_FILE = str(WS_ROOT / ".sg90-installation-manual-20261201/fonts.conf")

H1_TITLE = "C1 100 mm 全一体上平台与桶壁安装图解"
H1_ANCHOR = "_TocSmartBinC1UpperInstall"
H1_LID_TITLE = "C1 100 mm 一体桶盖与舵机连杆安装图解"
H1_LID_ANCHOR = "_TocSmartBinC1LidLinkageInstall"
LID_SECTIONS = [
    (
        "全一体桶盖 D01 与高扭矩连杆开闭姿态配合",
        "_TocSmartBinC1LidPose",
        LID_IMG_DIR / "C1_100_一体桶盖与合页连杆_开闭姿态总图.png",
        "图 C1-8  配套 U01 全一体主壳体的高扭矩桶盖 D01 与连杆闭盖 0° / 开盖 70° 运动姿态总览。",
        [
            "全一体桶盖 D01 一次整合 0.68 mm 不透光底皮、5.5 mm 宽后扭转梁与斜向抗扭加强筋、居中前提盖手边、双后合页中心轴节（轴心 X=46.5, Z=188.5）及高扭矩 SG90 驱动耳（r_l=17 mm @ φ0=50°，外平面 Y=176.4），1 件替代旧版 7 件与 14 颗螺钉；D01+D05 活动实体质量仅 33.41 g（PLA）/ 34.22 g（PETG），低于 SG90 40 g 预算。按精确 CAD 质心与 37.7 g 保守质量核算，闭盖 0° 起步机械增益 MA=1.24、全行程最小传动角 41.9°，含 1.5 倍摩擦峰值需求力矩仅 0.407 kg·cm（标准 SG90 1.6 kg·cm 安全倍率 3.93×），开盖 70° 悬停仅 0.109 kg·cm 且质心超前铰链 +30.7 mm 自然助闭盖。",
            "全套 7 种 10 件（D01、D02×2、D03×2、D04×2、D05、D06 41mm、D07）可在拓竹 P2S 0.12 mm 精打单盘出齐（PLA 版 2 小时 59 分 / 37.91 g；R3D PETG 版 3 小时 32 分 / 37.64 g，支撑仅 2.28%），源模型与双版 3MF 位于 hardware/mechanical/c1-100-lid-and-linkage/ 与本地目录 SmartBin_C1_100mm_杜邦接口设计/打印/桶盖与连接件改版/。",
        ],
    ),
    (
        "SG90 高扭矩防晃连接、固件标定与双耳合页装配",
        "_TocSmartBinC1LidServoDetail",
        LID_IMG_DIR / "C1_100_舵机支架与桶盖连接及合页爆炸详图.png",
        "图 C1-9  SG90 舵机在 U01 一体支架上通过 D07+D06 与 D01 的高扭矩防晃连接详图，及双耳合页 D02–D04 与触片 D05 爆炸图。",
        [
            "SG90 舵机（由 PCB B1 独立 5 V 支路供电，白轴朝外 +Y）推入 U01 一体鞍座并用 2×M2 锁耳后，四连杆参数为 r_s=16.0 mm / r_l=17.0 mm / L=41.0 mm / φ0=50°：闭盖 0° 舵臂角 42.3°、开盖 70° 舵臂角 119.1°，总转角仅 76.78°（标准 180° SG90 约占 853 us，居中约 1074～1926 us），在无需修改 STM32 固件（900..2100 us 硬限幅）前提下两端仍留 ~173 us 余量并免疫 21 齿花键装偏；0°～75° 全行程与 U01、SG90、白舵盘、商业球头包络及 M2 螺母零干涉（0.00000 mm³，极限 75° 最小净距 D07=0.38 mm / 球头=0.83 mm）。",
            "安装与标定步骤：① 先脱杆上电发 SERVO 1500 至中位，将原厂白色单臂舵盘朝上偏前约 81° 插入并用原厂 M2×4 中心螺钉拧紧；② 套入 D07 锥形防晃夹（中心 Φ5.4 让位原厂螺钉、免裁剪白舵盘）并在 r=8/12 mm 双防扭孔用短钉/扎带锁死；③ 挂接 D06 41 mm 工字连杆（内置 2 mm 盖端垫高肩，亦可用调短至 41 mm 的 M2 双球头杆）配 2 套 M2×10 螺钉+防松螺母（回退 1/4 圈保顺滑）；④ 断电手扳确认 0°～70° 顺畅后，再从 1500 us 以 ±20 us 步进标定并保存 close_us（轻贴 2 mm EVA 不嗡响）与 open_us（开至 68°～70°）。",
            "后壁双耳合页座 D02×2 用 4×M2.5×10 锁入 U01 后壁原孔（Y=57/69 与 121/133, Z=178），Φ3.35 通孔优先穿 M3×25 螺钉+防松螺母（亦可配 D03 卧打销轴与 D04 1.8 mm 卡簧）。前端 D05 触片（±2 mm 前后槽）配合 U09（±3.5 mm 竖槽）调节至压贴 EVA 前 1 mm 触发 PB14；确认固件闭盖 100 ms 切断 PWM 后不回弹（若实购微动弹簧偏硬，换轻触长柄开关或在前手边底面粘 5～8 g 配重即可）。本节结论基于名义 CAD、力矩核算与切片校验，实物公差、供电带载与通电开闭须首件实测验收。",
        ],
    ),
]
SECTIONS = [
    (
        "全一体主壳体总装与整机配合",
        "_TocSmartBinC1UpperOverview",
        IMG_DIR / "C1_100_上平台桶壁一体_总装与接口图.png",
        "图 C1-5  SmartBin C1 100 mm 全一体主壳体（U01，含一体舵机支架与操作台壳）及整机配合总览。",
        [
            "本节对应 SmartBin C1 100 mm 杜邦接口方案的全一体上平台与桶壁主壳体改版，面向拓竹 P2S（0.4 mm 喷嘴、纹理 PEI、256×256×256 mm）同步提供 PLA 版（Generic PLA @BBL P2S，220 ℃/55 ℃）与 R3D PETG 版（R3D PETG @BBL P2S 0.4 nozzle，250 ℃/60 ℃），两版均采用易拆细树形支撑（tree(auto)/tree_slim）且仅需 2 盘即可打完全套 22 件上层打印件。",
            "全一体主壳体 U01 外包络为 253.5 × 197.0 × 193.5 mm，底面平放直立打印即可，一次集成 240×190×5 mm 上平台、160×150×180 mm 四面密封桶壁（100% 实底无杂孔）、带墙角连续剪力加强筋的一体 SG90 舵机支架、前操作台外壳（含 4.5 mm 厚 LAY37 急停顶台）、桶内 HC-SR04 超声波横梁、左裙边 KCD1 接线盒、前壁靠近红外托台、左右同轴 F3 闭底光座及左壁光敏背托座；同时严格保持操作台前盖 U02 及全部模块固定/可调/可换夹具 U03–U15 独立打印。",
            "上平台沿用四根 60 mm 尼龙柱原孔 (10,10)/(230,10)/(10,180)/(230,180) 与 7 处桶外裙边走线槽。经名义 CAD 全项核验确认：U01 与 U02–U14 两两零干涉，一体 SG90 舵机 45 mm 滑入/双 M2 螺丝刀/后右立柱顶部工具通道均畅通，与下平台、C1 主板 9 mm 拔插净空、13B 长柄碰撞横杠、H01–H04 全打印合页及 L01–L05 桶盖连杆 0°～70° 扫掠均零干涉。",
        ],
    ),
    (
        "一体前操作台与独立前盖 U02 / 模块夹具安装",
        "_TocSmartBinC1UpperConsole",
        IMG_DIR / "C1_100_前操作台与模块安装爆炸图.png",
        "图 C1-6  U01 一体前操作台壳与独立前拆前盖 U02 及 OLED、编码器、双按键、RC522、靠近红外夹具爆炸图。",
        [
            "前操作台外壳直接融合在 U01 前桶壁 X=210 与前裙边 Z=0..5 上（底部前伸 4.5 mm 带 45° 自支撑斜坡，零底面支撑），彻底省去旧版前壁外置螺母座、底部裙边螺钉及贯穿桶壁的 M3×70 长螺栓；操作台前口四角一体内置 M3 螺母槽。独立操作台前盖 U02 正面贴纹理 PEI 零支撑打印，自带 4 mm 内嵌围边（补足 38.5 mm 仓深），从正前方用 4 颗 M3×12 沉头螺钉锁紧，日常检修维护无需拆桶。",
            "LAY37 急停按钮直接装在 U01 一体操作台 4.5 mm 加强顶板（Φ22.6 孔），便于自上而下急拍且拆卸前盖 U02 时无需动大电流急停线束；13B 长柄碰撞横杠压到底 2.4 mm（世界 X=309.1）后，U04 编码器护罩、靠近红外探头与 LAY37 蘑菇头仍分别缩在横杠后方 21.6 mm、35.5 mm 与 39.4 mm，保护余量更充裕。",
            "装配顺序：先向 U01 操作台四角与靠近红外托台投入内置螺母并装好 LAY37 急停；在独立前盖 U02 背面装齐 OLED（上双长槽 + U03 下压片）、EC11 编码器（Φ7.4 螺母锁紧 + 背面双轨防转槽 + 正面 U04 16 mm 排针护罩）、MODE/BACK 按键（U05 一体后托架 + 选配 U15 1 mm 微调垫片）、RC522（1.2 mm 连续薄壁刷卡窗 + 四点限位筋 + U06 双压条），试插排线经底部 64×16 mm 穿板槽下引后再合盖锁紧 4×M3×12。",
        ],
    ),
    (
        "侧壁一体底座、独立压盖与桶内一体超声横梁",
        "_TocSmartBinC1UpperSensors",
        IMG_DIR / "C1_100_侧壁传感器与超声安装详图.png",
        "图 C1-7  侧壁一体传感器座与独立压盖/插片爆炸关系，及桶内一体 HC-SR04 超声横梁与 U10 压块。",
        [
            "U01 外壁共设 12 处密封 M3 螺母座（含 6 处独立外置座供 U08 白 LED 压盖、U09 闭盖微动可调座、U12 DHT11 通风罩，以及 6 处集成于一体 F3 光座与光敏托座内的密封螺母槽），全部盲孔背后均保留 ≥2.0 mm 连续内壁实皮，桶内零裸露螺母且桶底 100% 实底密封。",
            "左右壁同轴 F3 投放对射闭底光座、左壁光敏背托座、左裙边 KCD1 总开关盒与前壁靠近红外水平托台均已一体融于 U01（带 45° 自支撑底坡或直落操作台顶板的双立肋，免额外支撑且左右壁外廓各缩进 7 mm）。F3 左右光轴一体成型天然同轴零偏心，安装模块后仅需锁紧对应的独立压盖/压框/压桥/插片（U11×2、U13、U07、U14），其中 U14 2 mm 插片可单件重打微调 KCD1 卡扣孔，U09 保留 ±3.5 mm 上下腰圆槽对准桶盖 L04/L05 触片。",
            "桶内 HC-SR04 超声波横梁直接一体横跨左右桶壁（Z=166..169，两端 45° 加强托肩汇入桶壁），省去旧版横梁螺钉，横梁内预留 4 个侧投式 M2.5 螺母槽；装配时将 HC-SR04 探头朝下放入沉槽，顶部盖上两块独立阶梯压块 U10 并锁紧 4×M2.5（不强拧 Φ1.5 小孔），4 芯线经后壁居中出线槽向下接至 J14。桶内前侧两处一体软止挡承台（Z=183）贴 12×12×2 mm EVA 垫承接桶盖。本节全部结论基于名义 CAD 核验与 Bambu Studio CLI 切片验证，实物试打公差、树形支撑拆净、线束弯折、整机承重与通电联调须以首件实装为准。",
        ],
    ),
]


def add_bookmark(paragraph, name: str, bid: int) -> None:
    p = paragraph._p
    bm_start = OxmlElement("w:bookmarkStart")
    bm_start.set(qn("w:id"), str(bid))
    bm_start.set(qn("w:name"), name)
    bm_end = OxmlElement("w:bookmarkEnd")
    bm_end.set(qn("w:id"), str(bid))
    pPr = p.find(qn("w:pPr"))
    if pPr is not None:
        pPr.addnext(bm_start)
    else:
        p.insert(0, bm_start)
    p.append(bm_end)


def set_run_font(run, size_pt: float, bold: bool = False, color: tuple[int, int, int] | None = None) -> None:
    run.font.name = "Hiragino Sans GB"
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:eastAsia"), "Hiragino Sans GB")
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def set_compact_table_layout(tbl, widths: list) -> None:
    tbl.autofit = False
    tblPr = tbl._tbl.tblPr
    tblLayout = OxmlElement("w:tblLayout")
    tblLayout.set(qn("w:type"), "fixed")
    tblPr.append(tblLayout)
    tblCellMar = OxmlElement("w:tblCellMar")
    for side, val in (("top", "35"), ("bottom", "35"), ("left", "65"), ("right", "65")):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), val)
        node.set(qn("w:type"), "dxa")
        tblCellMar.append(node)
    tblPr.append(tblCellMar)
    old_grid = tbl._tbl.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl._tbl.remove(old_grid)
    grid = OxmlElement("w:tblGrid")
    for w in widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(int(w.twips)))
        grid.append(gc)
    tblPr.addnext(grid)
    for row in tbl.rows:
        for c_idx, w in enumerate(widths):
            tcPr = row.cells[c_idx]._tc.get_or_add_tcPr()
            old_w = tcPr.find(qn("w:tcW"))
            if old_w is not None:
                tcPr.remove(old_w)
            tcW = OxmlElement("w:tcW")
            tcW.set(qn("w:w"), str(int(w.twips)))
            tcW.set(qn("w:type"), "dxa")
            tcPr.append(tcW)


def add_styled_table(doc: Document) -> None:
    rows_data = [
        ["版本", "P2S 切片工程（位于 P2S打印工程/ 下对应子目录）", "主要内容", "层高 / 支撑", "估算时间 / 耗材"],
        ["PLA", "PLA版 / 01_全一体上平台桶壁主壳体_C1_100_P2S_PLA_树形支撑.3mf", "U01 全一体主壳体（1 件）", "0.20 mm / 7.41%", "25小时14分 / 710.10 g"],
        ["PLA", "PLA版 / 02_操作台前盖与模块夹具_C1_100_P2S_PLA_树形支撑.3mf", "U02 前盖 + U03–U15（21 件）", "0.16 mm / 2.01%", "4小时32分 / 80.65 g"],
        ["PLA合计", "Generic PLA @BBL P2S（220 ℃ / 55 ℃ PEI）", "2 盘 22 件，256³ 内 0 警告", "Arachne / 细树撑", "29小时46分 / 790.75 g"],
        ["PETG", "PETG版 / 01_全一体上平台桶壁主壳体_C1_100_P2S_R3D_PETG_树形支撑.3mf", "U01 全一体主壳体（1 件）", "0.20 mm / 7.33%", "29小时54分 / 704.03 g"],
        ["PETG", "PETG版 / 02_操作台前盖与模块夹具_C1_100_P2S_R3D_PETG_树形支撑.3mf", "U02 前盖 + U03–U15（21 件）", "0.16 mm / 1.97%", "5小时16分 / 80.01 g"],
        ["PETG合计", "R3D PETG @BBL P2S（250 ℃ / 60 ℃ PEI）", "2 盘 22 件，256³ 内 0 警告", "Arachne / 细树撑", "35小时10分 / 784.04 g"],
    ]
    tbl = doc.add_table(rows=len(rows_data), cols=5)
    tbl.style = "Table Grid"
    widths = [Cm(1.4), Cm(6.4), Cm(3.4), Cm(2.3), Cm(3.1)]
    set_compact_table_layout(tbl, widths)
    for r_idx, row in enumerate(rows_data):
        tr = tbl.rows[r_idx]
        trPr = tr._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if r_idx == 0:
            trPr.append(OxmlElement("w:tblHeader"))
        for c_idx, val in enumerate(row):
            cell = tr.cells[c_idx]
            cell.width = widths[c_idx]
            if r_idx == 0:
                shd = OxmlElement("w:shd")
                shd.set(qn("w:fill"), "E4EFF5")
                cell._tc.get_or_add_tcPr().append(shd)
            elif r_idx in (3, 6):
                shd = OxmlElement("w:shd")
                shd.set(qn("w:fill"), "F3F7FA")
                cell._tc.get_or_add_tcPr().append(shd)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.05
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in (0, 3) else WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(val)
            set_run_font(run, 7.5, bold=(r_idx in (0, 3, 6)), color=(23, 45, 64) if r_idx == 0 else None)


def append_toc_entries(doc: Document, entries: list[tuple[str, str, int, bool]]) -> None:
    last_link, = doc._element.xpath('.//w:hyperlink[@w:anchor="_TocSmartBinC1BumperInstall"]')
    h1_template_link, = doc._element.xpath('.//w:hyperlink[@w:anchor="_TocSmartBinC1BaseInstall"]')
    insert_after = last_link.getparent()
    h1_row_proto = h1_template_link.getparent()
    h2_row_proto = last_link.getparent()

    for title, anchor, page_num, is_h1 in entries:
        row = deepcopy(h1_row_proto if is_h1 else h2_row_proto)
        link, = row.xpath("./w:hyperlink")
        link.set(qn("w:anchor"), anchor)
        t_nodes = link.xpath("./w:r/w:t")
        t_nodes[0].text = title
        t_nodes[-1].text = str(page_num)
        instr, = link.xpath("./w:r/w:instrText")
        instr.text = f" PAGEREF {anchor} \\h "
        insert_after.addnext(row)
        insert_after = row


def build_draft(src_docx: Path, out_docx: Path, page_map: dict[str, int] | None) -> dict:
    doc = Document(str(src_docx))
    orig_paras = len(doc.paragraphs)
    orig_tables = len(doc.tables)

    existing_ids = [int(el.get(qn("w:id"))) for el in doc._element.xpath(".//w:bookmarkStart") if el.get(qn("w:id"), "").isdigit()]
    next_bid = max(existing_ids, default=1000) + 1

    h1 = doc.add_heading(H1_TITLE, level=1)
    h1.paragraph_format.page_break_before = True
    add_bookmark(h1, H1_ANCHOR, next_bid)
    next_bid += 1

    intro = doc.add_paragraph()
    intro.paragraph_format.space_before = Pt(2)
    intro.paragraph_format.space_after = Pt(3)
    set_run_font(
        intro.add_run(
            "本附录对应 SmartBin C1 100 mm 杜邦接口方案的全一体主壳体改版（P2S / 0.4 mm / PLA 与 R3D PETG 双版 / 细树形支撑，各仅 2 盘；"
            "U01 整合舵机支架、操作台壳、超声横梁与侧壁底托，前盖 U02 与夹具 U03–U15 独立打印）。"
            "源模型与双版 3MF 位于 hardware/mechanical/c1-100-upper-integrated/ 与本地目录 SmartBin_C1_100mm_杜邦接口设计/打印/上平台与桶壁一体改版/。"
        ),
        9.0,
    )
    add_styled_table(doc)

    # Compact 3-tier division table (Body / Cover / Clamps) fits cleanly on the SAME summary page!
    sub_h = doc.add_paragraph()
    sub_h.paragraph_format.space_before = Pt(4)
    sub_h.paragraph_format.space_after = Pt(2)
    set_run_font(sub_h.add_run("全一体主壳体（U01）与独立前盖/夹具（U02–U15）分工一览："), 9.0, bold=True, color=(23, 45, 64))

    div_rows = [
        ["类别", "编号", "包含结构 / 作用", "关键工艺与拆装特性"],
        ["全一体主壳体\n(第1盘)", "U01\n(1件)", "上平台(240×190×5)+密封桶壁(160×150×180)+实底+一体SG90舵机支架+前操作台壳(含LAY37顶台)+桶内HC-SR04超声横梁+左裙边KCD1盒+靠近红外托台+左右同轴F3光座+左壁光敏托座", "253.5×197.0×193.5 mm平放直立打印；12处桶壁M3座背后≥2.0 mm实皮；细树撑仅在超声梁底/操作台顶内/舵机座底三处开放面"],
        ["独立操作台前盖\n(第2盘)", "U02\n(1件)", "前拆式面板盖（4 mm内嵌围边补足38.5 mm仓深；含OLED窗、EC11防转轨、MODE/BACK立柱与RC522 1.2 mm连续薄窗）", "正面贴纹理PEI零支撑；4×M3×12正面沉头快拆，检修无需拆桶或动急停线"],
        ["独立固定夹具与\n可调/可换件\n(第2盘)", "U03–U15\n(13种\n20件)", "OLED压片(U03)、编码器护罩(U04)、按键托架(U05×2)、RC522压条(U06×2)、红外压桥(U07)、LED压盖(U08)、闭盖微动±3.5 mm可调座(U09)、超声压块(U10×2)、F3后盖(U11×2)、DHT11通风罩(U12)、光敏压框(U13)、KCD1可换2 mm插片(U14)、1 mm微调垫片(U15×4)", "0.16 mm精打（4墙25%填充），换件单颗拧松拆换不伤主壳体；支持微动行程微调与KCD1卡扣公差单件重打"],
    ]
    tbl2 = doc.add_table(rows=len(div_rows), cols=4)
    tbl2.style = "Table Grid"
    w2 = [Cm(2.2), Cm(1.7), Cm(7.5), Cm(5.2)]
    set_compact_table_layout(tbl2, w2)
    for r_idx, row in enumerate(div_rows):
        tr = tbl2.rows[r_idx]
        trPr = tr._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if r_idx == 0:
            trPr.append(OxmlElement("w:tblHeader"))
        for c_idx, val in enumerate(row):
            cell = tr.cells[c_idx]
            cell.width = w2[c_idx]
            if r_idx == 0:
                shd = OxmlElement("w:shd")
                shd.set(qn("w:fill"), "E4EFF5")
                cell._tc.get_or_add_tcPr().append(shd)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.05
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in (0, 1) else WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(val)
            set_run_font(run, 7.5, bold=(r_idx == 0 or c_idx == 0), color=(23, 45, 64) if r_idx == 0 else None)

    for idx, (sec_title, anchor, img_path, caption, bullets) in enumerate(SECTIONS):
        h2 = doc.add_heading(sec_title, level=2)
        h2.paragraph_format.page_break_before = True
        h2.paragraph_format.space_before = Pt(4)
        h2.paragraph_format.space_after = Pt(3)
        add_bookmark(h2, anchor, next_bid)
        next_bid += 1

        img_p = doc.add_paragraph()
        img_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        img_p.paragraph_format.space_before = Pt(2)
        img_p.paragraph_format.space_after = Pt(2)
        img_p.paragraph_format.keep_with_next = True
        img_p.add_run().add_picture(str(img_path), width=Cm(16.0))

        cap_p = doc.add_paragraph()
        cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap_p.paragraph_format.space_before = Pt(0)
        cap_p.paragraph_format.space_after = Pt(5)
        set_run_font(cap_p.add_run(caption), 9.0, bold=True, color=(55, 76, 92))

        for txt in bullets:
            bp = doc.add_paragraph()
            bp.paragraph_format.space_before = Pt(1.5)
            bp.paragraph_format.space_after = Pt(3)
            bp.paragraph_format.line_spacing = 1.18
            set_run_font(bp.add_run(txt), 9.5)

    # --- Append Redesigned Lid & SG90 Linkage Chapter (2 crisp pages: 262-263!) ---
    h1_lid = doc.add_heading(H1_LID_TITLE, level=1)
    h1_lid.paragraph_format.page_break_before = True
    h1_lid.paragraph_format.space_before = Pt(2)
    h1_lid.paragraph_format.space_after = Pt(3)
    add_bookmark(h1_lid, H1_LID_ANCHOR, next_bid)
    next_bid += 1

    # Compact 3-row dual-material 1-plate print table right under H1!
    lid_tbl_rows = [
        ["版本", "P2S 单盘切片工程（7 种 10 件一次打齐，0.12 mm 精打 / 细树撑）", "层高 / 支撑", "估算时间 / 耗材"],
        ["PLA 版", "PLA版 / 01_一体桶盖与合页连杆全套_C1_100_P2S_PLA_树形支撑.3mf", "0.12 mm / 2.28%", "2小时59分 / 37.91 g"],
        ["PETG 版", "PETG版 / 01_一体桶盖与合页连杆全套_C1_100_P2S_R3D_PETG_树形支撑.3mf", "0.12 mm / 2.28%", "3小时32分 / 37.64 g"],
    ]
    ltbl = doc.add_table(rows=len(lid_tbl_rows), cols=4)
    ltbl.style = "Table Grid"
    lw = [Cm(1.6), Cm(8.6), Cm(2.8), Cm(3.6)]
    set_compact_table_layout(ltbl, lw)
    for r_idx, row in enumerate(lid_tbl_rows):
        tr = ltbl.rows[r_idx]
        trPr = tr._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if r_idx == 0:
            trPr.append(OxmlElement("w:tblHeader"))
        for c_idx, val in enumerate(row):
            cell = tr.cells[c_idx]
            if r_idx == 0:
                shd = OxmlElement("w:shd")
                shd.set(qn("w:fill"), "E4EFF5")
                cell._tc.get_or_add_tcPr().append(shd)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.05
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in (0, 2) else WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(val)
            set_run_font(run, 7.5, bold=(r_idx == 0 or c_idx == 0), color=(23, 45, 64) if r_idx == 0 else None)

    for idx, (sec_title, anchor, img_path, caption, bullets) in enumerate(LID_SECTIONS):
        h2 = doc.add_heading(sec_title, level=2)
        if idx > 0:
            h2.paragraph_format.page_break_before = True
        h2.paragraph_format.space_before = Pt(4)
        h2.paragraph_format.space_after = Pt(2)
        add_bookmark(h2, anchor, next_bid)
        next_bid += 1

        img_p = doc.add_paragraph()
        img_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        img_p.paragraph_format.space_before = Pt(1)
        img_p.paragraph_format.space_after = Pt(2)
        img_p.paragraph_format.keep_with_next = True
        img_p.add_run().add_picture(str(img_path), width=Cm(14.8 if idx == 0 else 15.8))

        cap_p = doc.add_paragraph()
        cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap_p.paragraph_format.space_before = Pt(0)
        cap_p.paragraph_format.space_after = Pt(4)
        set_run_font(cap_p.add_run(caption), 8.8, bold=True, color=(55, 76, 92))

        for txt in bullets:
            bp = doc.add_paragraph()
            bp.paragraph_format.space_before = Pt(1)
            bp.paragraph_format.space_after = Pt(2.5)
            bp.paragraph_format.line_spacing = 1.15
            set_run_font(bp.add_run(txt), 9.2)

    if page_map is not None:
        toc_entries = [(H1_TITLE, H1_ANCHOR, page_map[H1_TITLE], True)]
        for sec_title, anchor, *_ in SECTIONS:
            toc_entries.append((sec_title, anchor, page_map[sec_title], False))
        toc_entries.append((H1_LID_TITLE, H1_LID_ANCHOR, page_map[H1_LID_TITLE], True))
        for sec_title, anchor, *_ in LID_SECTIONS:
            toc_entries.append((sec_title, anchor, page_map[sec_title], False))
        append_toc_entries(doc, toc_entries)

    doc.save(str(out_docx))
    return {
        "orig_paragraphs": orig_paras,
        "new_paragraphs": len(doc.paragraphs),
        "orig_tables": orig_tables,
        "new_tables": len(doc.tables),
    }


def convert_to_pdf(docx_path: Path, out_dir: Path) -> Path:
    import os
    out_dir.mkdir(parents=True, exist_ok=True)
    profile_dir = tempfile.mkdtemp(prefix="lo-profile-")
    env = os.environ.copy()
    env["FONTCONFIG_FILE"] = FONTCONFIG_FILE
    cmd = [
        SOFFICE,
        f"-env:UserInstallation=file://{profile_dir}",
        "--headless",
        "--convert-to", "pdf",
        "--outdir", str(out_dir),
        str(docx_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"LibreOffice PDF failed: {r.stderr}\n{r.stdout}")
    pdf_path = out_dir / (docx_path.stem + ".pdf")
    assert pdf_path.exists(), f"Missing PDF: {pdf_path}"
    return pdf_path


def find_heading_pages(pdf_path: Path, targets: list[str]) -> tuple[int, dict[str, int], list[int]]:
    found: dict[str, int] = {}
    toc_pages: list[int] = []
    norm = lambda s: "".join(s.split())
    with pdfplumber.open(str(pdf_path)) as pdf:
        total_pages = len(pdf.pages)
        for pno, page in enumerate(pdf.pages, 1):
            txt = norm(page.extract_text() or "")
            if norm("C1 100 mm 底板安装图解") in txt and pno <= 15:
                toc_pages.append(pno)
            if pno > 15:
                for t in targets:
                    if t not in found and norm(t) in txt:
                        found[t] = pno
    return total_pages, found, toc_pages


def main():
    assert ROOT_DOCX.exists() and REPO_DOCX.exists()
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup_file = BACKUP_DIR / MANUAL_NAME
    assert backup_file.exists(), f"Expected clean recoverable backup at {backup_file}"

    if RENDER_DIR.exists():
        shutil.rmtree(RENDER_DIR)
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="manual-c1-upper-mono-"))

    targets = [H1_TITLE, *[s[0] for s in SECTIONS], H1_LID_TITLE, *[s[0] for s in LID_SECTIONS]]
    dummy_map = {t: 292 for t in targets}
    draft1 = work / MANUAL_NAME
    build_draft(backup_file, draft1, dummy_map)
    print("Pass 1: Converting draft to PDF for exact page numbers...", flush=True)
    pdf1 = convert_to_pdf(draft1, work / "pdf1")
    total1, found1, toc_pages1 = find_heading_pages(pdf1, targets)
    print(f"Pass 1 result: total_pages={total1}, toc_pages={toc_pages1}, found={found1}", flush=True)
    assert len(found1) == len(targets), f"Missing headings in PDF: {found1}"

    draft2 = work / "final" / MANUAL_NAME
    draft2.parent.mkdir(parents=True, exist_ok=True)
    stats = build_draft(backup_file, draft2, found1)
    print("Pass 2: Converting final manual to PDF...", flush=True)
    pdf2 = convert_to_pdf(draft2, RENDER_DIR)
    total2, found2, toc_pages2 = find_heading_pages(pdf2, targets)
    print(f"Pass 2 result: total_pages={total2}, toc_pages={toc_pages2}, found={found2}", flush=True)
    assert found1 == found2 and total1 == total2, f"Page drift between passes: {found1} vs {found2}"

    # Verify all 330 original step numbers remain 100% intact!
    import re
    doc_check = Document(str(draft2))
    step_nums = set()
    for p in doc_check.paragraphs:
        m = re.match(r"^\s*步骤\s*(\d+)\b", p.text)
        if m:
            step_nums.add(int(m.group(1)))
    assert len(step_nums) == 330 and min(step_nums) == 1 and max(step_nums) == 330, f"Step check failed: {len(step_nums)}"

    pages_to_render = sorted(set(toc_pages2 + [min(found2.values()) - 1] + list(range(min(found2.values()), total2 + 1))))
    rendered_pngs = []
    for pno in pages_to_render:
        prefix = RENDER_DIR / f"page_{pno:03d}"
        subprocess.run([PDFTOPPM, "-png", "-r", "150", "-f", str(pno), "-l", str(pno), str(pdf2), str(prefix)], check=True)
        pngs = sorted(RENDER_DIR.glob(f"page_{pno:03d}*.png"))
        rendered_pngs.extend(str(p) for p in pngs)

    staged_docx = RENDER_DIR / MANUAL_NAME
    shutil.copy2(draft2, staged_docx)

    qa = {
        "状态": "STAGED_PENDING_VISUAL_INSPECTION",
        "备份路径": str(backup_file),
        "待检查渲染页": pages_to_render,
        "渲染PNG列表": rendered_pngs,
        "总页数": total2,
        "目录页码": found2,
        "保留原330步": [len(step_nums), min(step_nums), max(step_nums)],
        "段落数变化": [stats["orig_paragraphs"], stats["new_paragraphs"]],
        "表格数变化": [stats["orig_tables"], stats["new_tables"]],
        "暂存Word_SHA256": hashlib.sha256(staged_docx.read_bytes()).hexdigest(),
    }
    (CHECK_DIR / "手册校验.json").write_text(json.dumps(qa, ensure_ascii=False, indent=2) + "\n")
    (LID_CHECK_DIR / "手册校验.json").write_text(json.dumps(qa, ensure_ascii=False, indent=2) + "\n")
    print("Staged manual & rendered pages:", json.dumps(qa, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
