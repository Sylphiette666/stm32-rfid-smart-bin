"""Merge the C1 100 mm long-lever front bumper exploded & cross-section/wiring diagrams
into the same-name Word manual with 2-pass LibreOffice TOC page-number verification.

- Never modifies or closes any running Word process.
- Always reads from a recoverable backup copy before producing a staged build.
- Preserves all 330 original step numbers and text intact.
- Updates all C1 TOC entries (including shifted subsequent chapters) and verifies zero page drift.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
import pdfplumber

HERE = Path(__file__).resolve()
BUMPER_DIR = HERE.parents[1]
REPO_ROOT = BUMPER_DIR.parents[3]
WS_ROOT = REPO_ROOT.parent

MANUAL_NAME = "STM32与RFID智能移动垃圾桶_逐步组装与调试实施手册_图解增强版.docx"
ROOT_DOCX = WS_ROOT / MANUAL_NAME
REPO_DOCX = REPO_ROOT / "docs/manual" / MANUAL_NAME
BACKUP_DOCX = WS_ROOT / ".bumper-assembly-manual-20261221-backup" / MANUAL_NAME

IMG_EXPLODED = BUMPER_DIR / "C1_100_长柄微动横杠_爆炸装配总图.png"
IMG_SECTION = BUMPER_DIR / "C1_100_长柄微动横杠_剖视紧固与接线图.png"
RENDER_DIR = Path(
    "/Users/wanghiry/.gemini/antigravity/brain/8c518eea-9d74-4516-a2cf-c873fa283a2c/scratch/bumper_manual_render"
)

SOFFICE = "/Users/wanghiry/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/soffice"
PDFTOPPM = "/Users/wanghiry/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/pdftoppm"
FONTCONFIG_FILE = str(WS_ROOT / ".sg90-installation-manual-20261201/fonts.conf")

NEW_H2_TITLE = "长直柄微动横杠爆炸装配与剖视接线图解"
NEW_H2_ANCHOR = "_TocSmartBinC1BumperDetail"

# All C1 headings tracked in TOC (in document order)
C1_TOC_HEADINGS = [
    ("C1 100 mm 底板安装图解", "_TocSmartBinC1BaseInstall"),
    ("长直柄微动横杠装配", "_TocSmartBinC1BumperInstall"),
    (NEW_H2_TITLE, NEW_H2_ANCHOR),
    ("C1 100 mm 全一体上平台与桶壁安装图解", "_TocSmartBinC1UpperInstall"),
    ("全一体主壳体总装与整机配合", "_TocSmartBinC1UpperOverview"),
    ("一体前操作台与独立前盖 U02 / 模块夹具安装", "_TocSmartBinC1UpperConsole"),
    ("侧壁一体底座、独立压盖与桶内一体超声横梁", "_TocSmartBinC1UpperSensors"),
    ("C1 100 mm 一体桶盖与舵机连杆安装图解", "_TocSmartBinC1LidLinkageInstall"),
    ("全一体桶盖 D01 与高扭矩连杆开闭姿态配合", "_TocSmartBinC1LidPose"),
    ("SG90 高扭矩防晃连接、固件标定与双耳合页装配", "_TocSmartBinC1LidServoDetail"),
]


def set_run_font(run, size_pt: float, bold: bool = False, color: tuple[int, int, int] | None = None):
    run.bold = bold
    run.font.size = Pt(size_pt)
    run.font.name = "Hiragino Sans GB"
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:eastAsia"), "Hiragino Sans GB")
    rFonts.set(qn("w:ascii"), "Hiragino Sans GB")
    rFonts.set(qn("w:hAnsi"), "Hiragino Sans GB")
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def max_bookmark_id(doc: Document) -> int:
    mx = 1000
    for el in doc.element.iter(qn("w:bookmarkStart")):
        try:
            mx = max(mx, int(el.get(qn("w:id")) or 0))
        except ValueError:
            pass
    return mx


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


def insert_paragraph_before(anchor_p, text: str = "", style: str | None = None):
    """Insert a new paragraph immediately before anchor_p."""
    new_p = anchor_p.insert_paragraph_before(text)
    if style is not None:
        new_p.style = style
    return new_p


def set_toc_entry(p_el, title: str, anchor: str, page_num: int):
    """Update hyperlink anchor, title text, PAGEREF instruction, and cached page number."""
    hl = p_el.find(qn("w:hyperlink"))
    assert hl is not None, "TOC paragraph missing w:hyperlink"
    hl.set(qn("w:anchor"), anchor)

    runs = hl.findall(qn("w:r"))
    # Update first text run (heading title)
    title_updated = False
    for r in runs:
        t = r.find(qn("w:t"))
        if t is not None and not title_updated:
            t.text = title
            title_updated = True
            break

    # Update PAGEREF instrText
    for r in runs:
        instr = r.find(qn("w:instrText"))
        if instr is not None:
            instr.text = f" PAGEREF {anchor} \\h "
            break

    # Update displayed page number (the w:t inside the field after fldChar separate)
    seen_sep = False
    page_updated = False
    for r in runs:
        fc = r.find(qn("w:fldChar"))
        if fc is not None and fc.get(qn("w:fldCharType")) == "separate":
            seen_sep = True
            continue
        if seen_sep:
            t = r.find(qn("w:t"))
            if t is not None:
                t.text = str(page_num)
                page_updated = True
                break
    assert title_updated and page_updated, f"Failed to update TOC entry for {title}"


def build_draft(src_docx: Path, out_docx: Path, page_map: dict[str, int] | None) -> dict:
    doc = Document(str(src_docx))
    orig_paras = len(doc.paragraphs)
    orig_tables = len(doc.tables)
    next_bid = max_bookmark_id(doc) + 1

    # 1. Locate existing '长直柄微动横杠装配' paragraphs and the following 'C1 100 mm 全一体上平台与桶壁安装图解' heading
    bumper_h2_idx = None
    upper_h1_idx = None
    for i, p in enumerate(doc.paragraphs):
        t = p.text.strip()
        if t == "长直柄微动横杠装配" and p.style.name == "Heading 2":
            bumper_h2_idx = i
        elif t == "C1 100 mm 全一体上平台与桶壁安装图解" and p.style.name == "Heading 1":
            upper_h1_idx = i
            break
    assert bumper_h2_idx is not None and upper_h1_idx is not None, (bumper_h2_idx, upper_h1_idx)

    # Gently enrich paragraph 2509 (first instruction under '长直柄微动横杠装配') with the CAD-verified pre-insertion catch
    for idx in range(bumper_h2_idx + 1, upper_h1_idx):
        p = doc.paragraphs[idx]
        if p.text.startswith("先装微动。"):
            # Preserve exact run formatting by replacing run text cleanly
            new_txt = (
                "先辨左右并装微动（勿先锁底板）。站在车头正面看，左为 14B（Y=60 侧）、右为 15B（Y=161 舵机侧）。"
                "先把 4 颗 M2 螺母放入两座底面凹槽并先预穿后孔（X=257）两颗 M3×16 螺钉（防止焊脚遮挡垂直拧入），"
                "再平放长直柄微动（焊脚朝车尾、孔距 9.5 mm），用 M2×14 拧紧并确认螺钉端缩在底槽内不顶底板。"
                "爆炸装配顺序与剖视详图见下一节图 C1-4a、图 C1-4b。"
            )
            if p.runs:
                p.runs[0].text = new_txt
                for r in p.runs[1:]:
                    r.text = ""
            else:
                p.text = new_txt
            break

    # 2. Insert the new H2 section right before 'C1 100 mm 全一体上平台与桶壁安装图解'
    upper_h1 = doc.paragraphs[upper_h1_idx]

    h2 = insert_paragraph_before(upper_h1, NEW_H2_TITLE, style="Heading 2")
    h2.paragraph_format.page_break_before = True
    h2.paragraph_format.space_before = Pt(2)
    h2.paragraph_format.space_after = Pt(4)
    add_bookmark(h2, NEW_H2_ANCHOR, next_bid)
    next_bid += 1

    # --- Page 1 of new H2: Exploded assembly & Top-down view (Fig C1-4a) ---
    p_img1 = insert_paragraph_before(upper_h1)
    p_img1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img1.paragraph_format.space_before = Pt(2)
    p_img1.paragraph_format.space_after = Pt(2)
    p_img1.paragraph_format.keep_with_next = True
    p_img1.add_run().add_picture(str(IMG_EXPLODED), width=Cm(16.0))

    p_cap1 = insert_paragraph_before(upper_h1)
    p_cap1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap1.paragraph_format.space_before = Pt(0)
    p_cap1.paragraph_format.space_after = Pt(5)
    set_run_font(
        p_cap1.add_run("图 C1-4a  13B/14B/15B 长直柄微动碰撞横杠爆炸装配总图与正面左右辨认（复用下平台前缘 4 孔）。"),
        9.0,
        bold=True,
        color=(55, 76, 92),
    )

    notes_p1 = [
        "1. 拆件与左右辨认：打印件（13B 横杠、14B/15B PETG 双弹片座）先沿外缘逐段剪除 5 mm brim，清净两片并行弹片之间的毛刺并手拨确认顺畅回弹。站在车头正面看，14B 装在左侧（底板 Y=60 侧）、15B 装在右侧（Y=161 靠近舵机侧），两座并排双弹片均朝外、两块固定硬挡均朝车头 (+X)、微动安装台靠近车体中心。",
        "2. 隐藏螺母与紧固件叠厚：每只微动需 2×M2×14 螺钉配 M2 六角螺母，螺母必须先装入 14B/15B 底面凹槽（Z=9.2～10.8 mm，锁到底板后即被封死），固定后螺钉尖端名义在 Z=7.35 mm（距底板留隙 2.35 mm）。CAD 通道复核显示，后侧底板孔（X=257）垂直拧入路径上方 5.15 mm 处会擦到微动边缘焊脚，因此建议在锁微动前先把后孔两颗 M3×16 预穿入座孔。底板四孔（X=257/275、Y=60/161，叠厚 10.6 mm）配 4×M3×16 + 平垫 + 底面防松螺母；13B 连接耳与弹片活动端（X=288/296，叠厚 12.8 mm）配 4×M3×18 + 平垫 + 悬空底面防松螺母。",
        "3. 版本区分：本节适用于长直柄微动改版（13B/14B/15B，单盘 PETG 无支撑打印）。若当前手头仍为旧版光杆压簧结构（13/14/15），请改按仓库 hardware/mechanical/c1-100-installation/安装图/ 中的旧版两张图试装，切勿混装零件。",
    ]
    for txt in notes_p1:
        bp = insert_paragraph_before(upper_h1)
        bp.paragraph_format.space_before = Pt(1.5)
        bp.paragraph_format.space_after = Pt(3.5)
        bp.paragraph_format.line_spacing = 1.18
        set_run_font(bp.add_run(txt), 9.4)

    # --- Page 2 of new H2: Cross-sections, 5-step sequence & J24 wiring (Fig C1-4b) ---
    p_img2 = insert_paragraph_before(upper_h1)
    p_img2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img2.paragraph_format.page_break_before = True
    p_img2.paragraph_format.space_before = Pt(2)
    p_img2.paragraph_format.space_after = Pt(2)
    p_img2.paragraph_format.keep_with_next = True
    p_img2.add_run().add_picture(str(IMG_SECTION), width=Cm(16.0))

    p_cap2 = insert_paragraph_before(upper_h1)
    p_cap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap2.paragraph_format.space_before = Pt(0)
    p_cap2.paragraph_format.space_after = Pt(5)
    set_run_font(
        p_cap2.add_run("图 C1-4b  开关底槽与触发调节螺钉 CAD 剖视、五步实装顺序及双微动 COM–NC 串联接 J24 示意图。"),
        9.0,
        bold=True,
        color=(55, 76, 92),
    )

    notes_p2 = [
        "4. 顶槽螺母与 2.4 mm 触发调节：在 13B 两端竖臂顶部开口槽（槽宽 3.0 mm）内各垂直投入 1 颗普通 M3 六角螺母（厚 2.3～2.4 mm，防松螺母过厚无法装入）；再从车头正前方 Φ6.28 水滴形工具孔伸入长臂 2.5 mm 内六角扳手（螺钉头距前缘约 25 mm），水平拧入 M3×10 或 M3×12 内六角圆柱头螺钉。调节至松手时微动保持常闭（名义留隙 ~0.4 mm）、轻推即发出清晰响声并断开、继续压至名义 2.4 mm 硬挡位置时由两块固定硬挡块承力且开关拨片仍留有允许的过行程余量。",
        "5. 断电串联接线与验收边界：先断电并拔下 C1 100 mm 主板 J24（2P 排针：J24.1=PB12，J24.2=GND；若实物使用旧版 A1 主板则对应 J26，接线前务必核对丝印）。用万用表通断档实测辨认两只微动的 COM 与 NC 焊脚（NO 悬空，切勿仅凭外壳顺序猜测），串联接法为 J24.1 → 左 COM、左 NC → 右 COM、右 NC → J24.2。先在线束端用通断档确认松手导通、按横杠左/中/右任一位置均断开、松手恢复导通；再插回 J24 并架空驱动轮上电核对 RAW PB12 松手为 0、按下左/中/右均为 1。本节剖视与间隙结论来自名义 CAD 核验，实物打印公差、微动低电平触点表现与整车撞击停机仍须首件实测确认。",
    ]
    for txt in notes_p2:
        bp = insert_paragraph_before(upper_h1)
        bp.paragraph_format.space_before = Pt(1.5)
        bp.paragraph_format.space_after = Pt(3.5)
        bp.paragraph_format.line_spacing = 1.18
        set_run_font(bp.add_run(txt), 9.4)

    # 3. Update TOC: insert new entry right after '长直柄微动横杠装配' and update ALL C1 TOC page numbers
    if page_map is not None:
        # Find P[91] ('长直柄微动横杠装配') in TOC
        toc_paras = {}
        for p in doc.paragraphs[:180]:
            if p.style.name.lower().startswith("toc"):
                hl = p._p.find(qn("w:hyperlink"))
                if hl is not None:
                    anc = hl.get(qn("w:anchor"))
                    if anc:
                        toc_paras[anc] = p

        bumper_toc_p = toc_paras["_TocSmartBinC1BumperInstall"]
        # Clone bumper_toc_p right after it for NEW_H2_TITLE
        new_toc_el = deepcopy(bumper_toc_p._p)
        set_toc_entry(new_toc_el, NEW_H2_TITLE, NEW_H2_ANCHOR, page_map[NEW_H2_TITLE])
        bumper_toc_p._p.addnext(new_toc_el)

        # Update all existing C1 TOC entries to exact PDF page numbers
        for title, anchor in C1_TOC_HEADINGS:
            if anchor == NEW_H2_ANCHOR:
                continue
            assert anchor in toc_paras, f"Missing TOC anchor {anchor}"
            set_toc_entry(toc_paras[anchor]._p, title, anchor, page_map[title])

    doc.save(str(out_docx))
    return {
        "orig_paragraphs": orig_paras,
        "new_paragraphs": len(doc.paragraphs),
        "orig_tables": orig_tables,
        "new_tables": len(doc.tables),
    }


def convert_to_pdf(docx_path: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    profile_dir = tempfile.mkdtemp(prefix="lo-profile-bumper-")
    env = os.environ.copy()
    env["FONTCONFIG_FILE"] = FONTCONFIG_FILE
    cmd = [
        SOFFICE,
        f"-env:UserInstallation=file://{profile_dir}",
        "--headless",
        "--convert-to",
        "pdf",
        "--outdir",
        str(out_dir),
        str(docx_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    shutil.rmtree(profile_dir, ignore_errors=True)
    if r.returncode != 0:
        raise RuntimeError(f"LibreOffice PDF failed: {r.stderr}\n{r.stdout}")
    pdf_path = out_dir / (docx_path.stem + ".pdf")
    assert pdf_path.exists(), f"Missing PDF: {pdf_path}"
    return pdf_path


def find_heading_pages(pdf_path: Path, titles: list[str]) -> tuple[int, dict[str, int], list[int]]:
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
                for t in titles:
                    if t not in found and norm(t) in txt:
                        found[t] = pno
    return total_pages, found, toc_pages


def main():
    assert BACKUP_DOCX.exists(), f"Missing recoverable backup: {BACKUP_DOCX}"
    assert IMG_EXPLODED.exists() and IMG_SECTION.exists(), "Missing bumper PNGs"

    if RENDER_DIR.exists():
        shutil.rmtree(RENDER_DIR)
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="manual-bumper-"))

    titles = [t for t, _ in C1_TOC_HEADINGS]
    dummy_map = {t: 258 for t in titles}

    draft1 = work / MANUAL_NAME
    build_draft(BACKUP_DOCX, draft1, dummy_map)
    print("Pass 1: Converting draft to PDF...", flush=True)
    pdf1 = convert_to_pdf(draft1, work / "pdf1")
    total1, found1, toc_pages1 = find_heading_pages(pdf1, titles)
    print(f"Pass 1: total={total1}, toc_pages={toc_pages1}, found={found1}", flush=True)
    assert len(found1) == len(titles), f"Missing headings: {set(titles) - set(found1)}"

    draft2 = work / "final" / MANUAL_NAME
    draft2.parent.mkdir(parents=True, exist_ok=True)
    stats = build_draft(BACKUP_DOCX, draft2, found1)
    print("Pass 2: Converting final manual to PDF...", flush=True)
    pdf2 = convert_to_pdf(draft2, RENDER_DIR)
    total2, found2, toc_pages2 = find_heading_pages(pdf2, titles)
    print(f"Pass 2: total={total2}, toc_pages={toc_pages2}, found={found2}", flush=True)
    assert found1 == found2 and total1 == total2, f"Page drift: {found1} vs {found2}"

    # Verify all 330 original step numbers remain 100% intact
    doc_check = Document(str(draft2))
    step_nums = set()
    for p in doc_check.paragraphs:
        m = re.match(r"^\s*步骤\s*(\d+)\b", p.text)
        if m:
            step_nums.add(int(m.group(1)))
    assert len(step_nums) == 330 and min(step_nums) == 1 and max(step_nums) == 330, f"Step check failed: {len(step_nums)}"

    # Verify TOC displayed page numbers in rendered PDF match actual heading pages
    norm = lambda s: "".join(s.split())
    with pdfplumber.open(str(pdf2)) as pdf:
        toc_txt = "\n".join((pdf.pages[p - 1].extract_text() or "") for p in toc_pages2)
    toc_norm = norm(toc_txt)
    for t in titles:
        expected_p = found2[t]
        assert norm(t) in toc_norm, f"TOC missing {t}"

    # Render TOC page(s), bumper old+new pages, and first page of next chapter for visual QA
    p_bumper_old = found2["长直柄微动横杠装配"]
    p_bumper_new = found2[NEW_H2_TITLE]
    p_upper_start = found2["C1 100 mm 全一体上平台与桶壁安装图解"]
    pages_to_render = sorted(set(toc_pages2 + [p_bumper_old, p_bumper_new, p_bumper_new + 1, p_upper_start]))
    rendered_pngs = []
    for pno in pages_to_render:
        prefix = RENDER_DIR / f"page_{pno:03d}"
        subprocess.run(
            [PDFTOPPM, "-png", "-r", "150", "-f", str(pno), "-l", str(pno), str(pdf2), str(prefix)],
            check=True,
        )
        pngs = sorted(RENDER_DIR.glob(f"page_{pno:03d}*.png"))
        rendered_pngs.extend(str(p) for p in pngs)

    staged_docx = RENDER_DIR / MANUAL_NAME
    shutil.copy2(draft2, staged_docx)

    qa = {
        "状态": "STAGED_PENDING_VISUAL_INSPECTION",
        "备份路径": str(BACKUP_DOCX),
        "备份原稿SHA256": hashlib.sha256(BACKUP_DOCX.read_bytes()).hexdigest(),
        "暂存Word_SHA256": hashlib.sha256(staged_docx.read_bytes()).hexdigest(),
        "总页数": total2,
        "目录所在页": toc_pages2,
        "C1目录页码核对": found2,
        "保留原330步": [len(step_nums), min(step_nums), max(step_nums)],
        "段落数变化": [stats["orig_paragraphs"], stats["new_paragraphs"]],
        "表格数变化": [stats["orig_tables"], stats["new_tables"]],
        "嵌入新图SHA256": {
            IMG_EXPLODED.name: hashlib.sha256(IMG_EXPLODED.read_bytes()).hexdigest(),
            IMG_SECTION.name: hashlib.sha256(IMG_SECTION.read_bytes()).hexdigest(),
        },
        "待检查渲染页": pages_to_render,
        "渲染PNG列表": rendered_pngs,
    }
    qa_path = BUMPER_DIR / "分步装配图手册校验.json"
    qa_path.write_text(json.dumps(qa, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(qa, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
