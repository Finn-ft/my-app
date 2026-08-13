"""Markdown → Word 转换脚本"""
import re
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

md_path = r'docs/20260803-数据分析工具-测试操作手册-V1.0.md'
output_path = r'docs/20260803-数据分析工具-测试操作手册-V1.0.docx'

doc = Document()

# 页面设置
section = doc.sections[0]
section.top_margin = Cm(2.54)
section.bottom_margin = Cm(2.54)
section.left_margin = Cm(3.17)
section.right_margin = Cm(3.17)

style = doc.styles['Normal']
font = style.font
font.name = '微软雅黑'
font.size = Pt(10.5)
style.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

with open(md_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

i = 0
in_code_block = False
code_lines = []
in_table = False
table_rows = []

def add_formatted_paragraph(doc, text, font_size=None, bold=False, indent=None, space_before=2, space_after=2):
    """添加带内联格式的段落"""
    text = re.sub(r'\*\*(.+?)\*\*', r'[B]\1[/B]', text)
    text = re.sub(r'`(.+?)`', r'[C]\1[/C]', text)
    p = doc.add_paragraph()
    parts = re.split(r'(\[B\].*?\[/B\]|\[C\].*?\[/C\])', text)
    for part in parts:
        if part.startswith('[B]') and part.endswith('[/B]'):
            r = p.add_run(part[3:-4])
            r.bold = True
            if font_size: r.font.size = Pt(font_size)
        elif part.startswith('[C]') and part.endswith('[/C]'):
            r = p.add_run(part[3:-4])
            r.font.name = 'Consolas'
            r.font.size = Pt(font_size or 9)
        else:
            r = p.add_run(part)
            if font_size: r.font.size = Pt(font_size)
    if indent:
        p.paragraph_format.left_indent = Cm(indent)
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    return p

def flush_table():
    global table_rows, in_table
    if not table_rows:
        return
    num_cols = max(len(r) for r in table_rows)
    table = doc.add_table(rows=len(table_rows), cols=num_cols)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for ri, row in enumerate(table_rows):
        for ci, cell_text in enumerate(row):
            if ci < num_cols:
                cell = table.rows[ri].cells[ci]
                cell.text = ''
                p = cell.paragraphs[0]
                run = p.add_run(cell_text)
                run.font.size = Pt(10) if ri == 0 else Pt(9.5)
                run.bold = (ri == 0)
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(1)
    doc.add_paragraph()
    table_rows = []
    in_table = False

while i < len(lines):
    line = lines[i].rstrip()

    # Code blocks
    if line.startswith('```'):
        if in_code_block:
            code_text = '\n'.join(code_lines)
            p = doc.add_paragraph()
            run = p.add_run(code_text)
            run.font.name = 'Consolas'
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x37, 0x41, 0x51)
            p.paragraph_format.left_indent = Cm(1)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(4)
            code_lines = []
            in_code_block = False
        else:
            in_code_block = True
        i += 1
        continue

    if in_code_block:
        code_lines.append(line)
        i += 1
        continue

    # Detect table lines
    if '|' in line and line.strip().startswith('|'):
        cells = [c.strip() for c in line.split('|')[1:-1]]
        if all(re.match(r'^[-: ]+$', c) for c in cells):
            i += 1
            continue
        if not in_table:
            flush_table()
            in_table = True
            table_rows = []
        table_rows.append(cells)
        i += 1
        continue
    else:
        flush_table()

    # Headers
    h_match = re.match(r'^(#{1,4})\s+(.+)', line)
    if h_match:
        level = len(h_match.group(1))
        text = h_match.group(2)
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.bold = True
        sizes = {1: 22, 2: 16, 3: 13, 4: 11}
        sp_before = {1: 12, 2: 18, 3: 12, 4: 8}
        run.font.size = Pt(sizes.get(level, 11))
        p.paragraph_format.space_before = Pt(sp_before.get(level, 8))
        p.paragraph_format.space_after = Pt(6)
        if level == 1:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        i += 1
        continue

    # Horizontal rule
    if line.strip() == '---':
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        pPr = p._p.get_or_add_pPr()
        pBdr = OxmlElement('w:pBdr')
        bottom = OxmlElement('w:bottom')
        bottom.set(qn('w:val'), 'single')
        bottom.set(qn('w:sz'), '6')
        bottom.set(qn('w:space'), '1')
        bottom.set(qn('w:color'), 'CCCCCC')
        pBdr.append(bottom)
        pPr.append(pBdr)
        i += 1
        continue

    # Empty line
    if not line.strip():
        i += 1
        continue

    # Checklist
    cl_match = re.match(r'^- \[([ x])\]\s+(.+)', line)
    if cl_match:
        checked = cl_match.group(1) == 'x'
        text = cl_match.group(2)
        add_formatted_paragraph(doc, f'{"☑" if checked else "☐"} {text}', font_size=10, indent=1, space_before=1, space_after=1)
        i += 1
        continue

    # Bullet list
    li_match = re.match(r'^- (.+)', line)
    if li_match:
        add_formatted_paragraph(doc, li_match.group(1), font_size=10, indent=1, space_before=1, space_after=1)
        i += 1
        continue

    # Regular paragraph
    add_formatted_paragraph(doc, line)
    i += 1

# Flush remaining
flush_table()

doc.save(output_path)
print(f'Word文档已生成: {output_path}')
