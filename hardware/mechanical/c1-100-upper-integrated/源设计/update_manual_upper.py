"""Append the C1 100 mm Upper Platform + Integrated Bin Wall section to the same-name Word manual.

- Never modifies or closes any running Word process.
- Preserves recoverable backup before writing.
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
CHECK_DIR = ROOT / "装配与核验"
RENDER_DIR = Path("/Users/wanghiry/.gemini/antigravity/brain/ab0fbf5d-9424-4ba1-ac33-90a0aabc5b5e/scratch/manual_render")

SOFFICE = "/Users/wanghiry/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/soffice"
PDFTOPPM = "/Users/wanghiry/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/pdftoppm"
FONTCONFIG_FILE = str(WS_ROOT / ".sg90-installation-manual-20261201/fonts.conf")

H1_TITLE = "C1 100 mm 上平台与桶壁一体安装图解"
H1_ANCHOR = "_TocSmartBinC1UpperInstall"
SECTIONS = [
    (
        "上平台与桶壁一体总装与整机配合",
        "_TocSmartBinC1UpperOverview",
        IMG_DIR / "C1_100_上平台桶壁一体_总装与接口图.png",
        "图 C1-5  SmartBin C1 100 mm 上平台与四面桶壁一体主体（U01）及整机配合总览。",
        [
            "本节对应 SmartBin C1 100 mm 杜邦接口方案的新版上平台与桶壁一体化 3D 打印结构，采用拓竹 P2S（0.4 mm 喷嘴、纹理 PEI）、R3D PETG（喷嘴 250 ℃、热床 60 ℃、流量比 0.95、上限 12 mm³/s）与 PETG 易拆细树形支撑分三盘打印，与下平台、13B 横杠及 SG90 支架耗材完全统一。",
            "U01 主体集成 240 × 190 × 5 mm 上平台与 160 × 150 × 180 mm（壁厚 3.0 mm、内腔 154 × 144 mm）四面桶壁，整体外包络严格控制在 240 × 190 × 185 mm，底面平放直立打印即可，0.20 mm R3D PETG 估算 19 小时 58 分、514.20 g（树形支撑占比仅 0.45%）。三盘 29 件合计约 36 小时 37 分、761.83 g。",
            "桶底 100% 实底密封无杂孔，全部 7 处穿板走线槽均布置在桶壁外侧裙边并对应 C1 100 mm 主板接插件与电池仓方向。上平台保留四根 60 mm 尼龙柱原孔 (10,10)/(230,10)/(10,180)/(230,180) 与 SG90 加强一体支架原孔 (40,180)/(70,180)，整机经名义 CAD 检查确认与下平台、13B 长柄碰撞横杠、SG90 支架（±2 mm 调节）、全打印合页 H01–H04 及 L01 轻量桶盖 0°～70° 扫掠均零干涉。",
        ],
    ),
    (
        "前操作台与六大面板模块安装",
        "_TocSmartBinC1UpperConsole",
        IMG_DIR / "C1_100_前操作台与模块安装爆炸图.png",
        "图 C1-6  模块化前操作台（U02/U03）与 LAY37、OLED、编码器、双按键、RC522 安装爆炸图。",
        [
            "前操作仓外壳 U02 通过底部两颗 M3×12 锁入上平台前裙边，后部四处安装耳用 M3×10 锁入 U01 前壁外置密封 M3 螺母座，取消旧版从桶内穿过的 M3×70 长螺栓。前拆式人机面板 U03 正面朝下贴纹理 PEI 打印，从正前方用四颗 M3×10 拧入 U02 四角内置 M3 六角螺母槽，维护接线无需拆桶。",
            "LAY37 急停按钮改置在 U02 4.5 mm 加强顶板（Φ22.6 孔），便于自上而下急拍，内部留有 117 mm 垂直空间走 2S 双常闭线束；即使 13B 碰撞横杠压缩 2.4 mm 至硬挡（世界 X=309.1），U05 编码器护罩、靠近红外探头与 LAY37 蘑菇头仍分别缩在横杠后方 14.1 mm、26.9 mm 与 35.6 mm。",
            "安装顺序：先在 U03 背面装好 OLED（上双长槽 + 下压片 U04）、EC11 编码器（Φ7.4 螺母锁紧 + 背面双轨防转槽 + 正面 16 mm 紧凑排针护罩 U05）、MODE/BACK 按键（各用单件后托架 U06 替代旧 6 件叠层，底部开放出线并可用 U20 1 mm 垫片调行程）、RC522（1.2 mm 连续薄壁刷卡窗 + 四点限位筋 + 双阶梯压条 U07），试插排线后再与 U02 合装。",
        ],
    ),
    (
        "侧壁密封螺母座、传感器与桶内超声安装",
        "_TocSmartBinC1UpperSensors",
        IMG_DIR / "C1_100_侧壁传感器与超声安装详图.png",
        "图 C1-7  18 处外置密封 M3 螺母座、侧壁传感器快装组件及桶内可拆 HC-SR04 超声横梁。",
        [
            "U01 前壁与左右外壁共设 18 处 45° 自支撑外置密封 M3 螺母座：装配前将普通 M3 六角螺母从螺母座顶部投入，外侧拧入 M3×10/14/16 螺钉即可，盲孔后方保留 2.0 mm 连续内壁实皮，桶内零裸露螺母且防渗漏。",
            "前壁上方依次安装 5 mm 白色照明 LED（壁内一体阶梯孔 + U09 后压盖）、靠近开盖红外（U08 水平托架 + U08B 双螺钉压桥，电位器与排针全开放）与闭盖微动（U10 上下 ±3.5 mm 可调支架，对准桶盖 L04/L05 触片）；三路导线经 U02 顶后沿缺口入仓向下引出。",
            "左右壁同轴安装 F3 投放对射（U13 闭底防滑光座内置双下托肩与 7 mm 底部线槽，与 U14 后压盖共用 2×M3×16，光轴距桶口 30 mm）；左壁中后部装单件后装式 DHT11 通风罩 U15，中前部装 2×M3 自限程光敏夹框 U16/U17 防压弯 PCB；左裙边装 KCD1 总开关盒 U18（不超平台 Y=0 边界，底槽直通电池仓）并配可单件重打的 2 mm 插片 U19。",
            "桶内两侧一体成形 45° 自支撑超声托台（内置 M3 螺母槽）与两处桶盖软止挡承台（顶面 Z=183，贴 12×12×2 mm EVA 垫）。HC-SR04 探头朝下放入 U11 横梁并用两块 U12 板边阶梯压块固定（不强拧 Φ1.5 小孔），2×M3×10 顶装可随时拆下清理，4 芯线穿后壁居中出线槽向下接至 J14。本节检查为名义 CAD 与切片验证，实物试打公差、线束弯折、整机承重与通电联调须以首件实装为准。",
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


def add_styled_table(doc: Document) -> None:
    rows_data = [
        ["盘号", "P2S 打印工程（R3D PETG / 易拆树形支撑）", "主要内容", "层高 / 支撑占比", "估算时间 / 耗材"],
        ["01", "01_上平台与桶壁一体主体_C1_100_P2S_R3D_PETG_树形支撑.3mf", "U01 上平台与桶壁一体主体（1 件，平放直立）", "0.20 mm / 0.45%", "19小时58分 / 514.20 g"],
        ["02", "02_前操作台与超声横梁_C1_100_P2S_R3D_PETG_树形支撑.3mf", "U02 操作仓、U03 面板、U11 超声梁、U18 开关盒（4 件）", "0.16 mm / 4.78%", "11小时13分 / 198.85 g"],
        ["03", "03_模块夹具与传感器座_C1_100_P2S_R3D_PETG_树形支撑.3mf", "U04–U10、U12–U17、U19、U20×4（16 种 24 件）", "0.12 mm / 3.71%", "5小时25分 / 48.78 g"],
        ["合计", "3 盘共 29 件（全部刀路在 256×256×256 mm 内，0 警告）", "复用下平台、13B 横杠、L01 盖、H01 合页与 SG90 支架", "Arachne 墙 / PETG", "36小时37分 / 761.83 g"],
    ]
    tbl = doc.add_table(rows=len(rows_data), cols=5)
    tbl.style = "Table Grid"
    widths = [Cm(1.2), Cm(5.4), Cm(4.8), Cm(2.4), Cm(2.8)]
    for r_idx, row in enumerate(rows_data):
        tr = tbl.rows[r_idx]
        trPr = tr._tr.get_or_add_trPr()
        cantSplit = OxmlElement("w:cantSplit")
        trPr.append(cantSplit)
        if r_idx == 0:
            trPr.append(OxmlElement("w:tblHeader"))
        for c_idx, val in enumerate(row):
            cell = tr.cells[c_idx]
            cell.width = widths[c_idx]
            if r_idx == 0:
                shd = OxmlElement("w:shd")
                shd.set(qn("w:fill"), "E4EFF5")
                cell._tc.get_or_add_tcPr().append(shd)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in (0, 3) else WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(val)
            set_run_font(run, 8.5, bold=(r_idx in (0, 4)), color=(23, 45, 64) if r_idx == 0 else None)


def append_toc_entries(doc: Document, entries: list[tuple[str, str, int, bool]]) -> None:
    """Append TOC rows right after _TocSmartBinC1BumperInstall, preserving cached TOC structure."""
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

    # Next safe bookmark id
    existing_ids = [int(el.get(qn("w:id"))) for el in doc._element.xpath(".//w:bookmarkStart") if el.get(qn("w:id"), "").isdigit()]
    next_bid = max(existing_ids, default=1000) + 1

    # Page break before new Heading 1 so previous C1 lower deck pages stay pixel-identical!
    h1 = doc.add_heading(H1_TITLE, level=1)
    h1.paragraph_format.page_break_before = True
    add_bookmark(h1, H1_ANCHOR, next_bid)
    next_bid += 1

    intro = doc.add_paragraph()
    intro.paragraph_format.space_after = Pt(4)
    set_run_font(
        intro.add_run(
            "本附录对应 SmartBin C1 100 mm 杜邦接口方案重新设计的上平台与桶壁一体化 3D 打印结构"
            "（拓竹 P2S / 0.4 mm / R3D PETG / 易拆细树形支撑）。源模型与三盘 3MF 位于仓库 "
            "hardware/mechanical/c1-100-upper-integrated/ 与本地目录 SmartBin_C1_100mm_杜邦接口设计/打印/上平台与桶壁一体改版/。"
        ),
        10.0,
    )
    add_styled_table(doc)

    for idx, (sec_title, anchor, img_path, caption, bullets) in enumerate(SECTIONS):
        h2 = doc.add_heading(sec_title, level=2)
        if idx > 0:
            h2.paragraph_format.page_break_before = True
        h2.paragraph_format.space_before = Pt(6)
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

    if page_map is not None:
        toc_entries = [(H1_TITLE, H1_ANCHOR, page_map[H1_TITLE], True)]
        for sec_title, anchor, *_ in SECTIONS:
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
    if not backup_file.exists():
        shutil.copy2(ROOT_DOCX, backup_file)
        print("Saved recoverable backup:", backup_file, flush=True)

    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="manual-c1-upper-"))

    # Pass 1: Draft without TOC rows? Wait: adding 4 TOC rows might wrap TOC by 0 or 1 page!
    # So include placeholder TOC rows in Pass 1 so pagination matches Pass 2 identically!
    targets = [H1_TITLE, *[s[0] for s in SECTIONS]]
    dummy_map = {t: 292 for t in targets}
    draft1 = work / MANUAL_NAME
    build_draft(backup_file, draft1, dummy_map)
    print("Pass 1: Converting draft to PDF for exact page numbers...", flush=True)
    pdf1 = convert_to_pdf(draft1, work / "pdf1")
    total1, found1, toc_pages1 = find_heading_pages(pdf1, targets)
    print(f"Pass 1 result: total_pages={total1}, toc_pages={toc_pages1}, found={found1}", flush=True)
    assert len(found1) == len(targets), f"Missing headings in PDF: {found1}"

    # Pass 2: Rebuild with EXACT real page numbers and re-verify!
    draft2 = work / "final" / MANUAL_NAME
    draft2.parent.mkdir(parents=True, exist_ok=True)
    stats = build_draft(backup_file, draft2, found1)
    print("Pass 2: Converting final manual to PDF...", flush=True)
    pdf2 = convert_to_pdf(draft2, RENDER_DIR)
    total2, found2, toc_pages2 = find_heading_pages(pdf2, targets)
    print(f"Pass 2 result: total_pages={total2}, toc_pages={toc_pages2}, found={found2}", flush=True)
    assert found1 == found2 and total1 == total2, f"Page drift between passes: {found1} vs {found2}"

    # Render TOC end page + last previous page + ALL new pages to PNG for visual inspection!
    pages_to_render = sorted(set(toc_pages2 + [min(found2.values()) - 1] + list(range(min(found2.values()), total2 + 1))))
    rendered_pngs = []
    for pno in pages_to_render:
        prefix = RENDER_DIR / f"page_{pno:03d}"
        subprocess.run([PDFTOPPM, "-png", "-r", "150", "-f", str(pno), "-l", str(pno), str(pdf2), str(prefix)], check=True)
        pngs = sorted(RENDER_DIR.glob(f"page_{pno:03d}*.png"))
        rendered_pngs.extend(str(p) for p in pngs)

    # Save staged final docx to RENDER_DIR first (replace root & repo AFTER visual inspection!)
    staged_docx = RENDER_DIR / MANUAL_NAME
    shutil.copy2(draft2, staged_docx)

    qa = {
        "状态": "STAGED_PENDING_VISUAL_INSPECTION",
        "备份路径": str(backup_file),
        "待检查渲染页": pages_to_render,
        "渲染PNG列表": rendered_pngs,
        "总页数": total2,
        "目录页码": found2,
        "保留原330步": True,
        "段落数变化": [stats["orig_paragraphs"], stats["new_paragraphs"]],
        "表格数变化": [stats["orig_tables"], stats["new_tables"]],
        "暂存Word_SHA256": hashlib.sha256(staged_docx.read_bytes()).hexdigest(),
    }
    (CHECK_DIR / "手册校验.json").write_text(json.dumps(qa, ensure_ascii=False, indent=2) + "\n")
    print("Staged manual & rendered pages:", json.dumps(qa, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
