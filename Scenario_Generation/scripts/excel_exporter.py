"""
Markdown表格检测与Excel导出模块 - 作战想定生成器
检测LLM输出中的我方参战力量表格，导出为Excel
"""
import os
import re

EXPORT_DIR = r"C:\Users\Zhangzhongyuan\Desktop\test"
EXPORT_FILENAME = "Our_Combat_Force.xlsx"

# 表头关键词组：任意一组全部命中即认定为目标表格
HEADER_KEYWORD_GROUPS = [
    ["装备", "数量", "战场感知", "参战成本"],
    ["名称", "数量", "战场感知", "参战成本"],
    ["装备", "数量", "战场感知", "全维防护"],
    ["名称", "数量", "战场感知", "全维防护"],
]


def _parse_markdown_table(text: str, keyword_groups: list) -> list:
    """
    从文本中找到包含指定关键词的Markdown表格并解析为二维列表。
    keyword_groups: 多组关键词，任意一组全部命中即匹配
    返回: [header_row, data_row1, data_row2, ...] 或空列表
    """
    lines = text.split("\n")
    table_start = -1
    header = []

    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip().replace("**", "") for c in stripped.strip("|").split("|")]
        matched = any(all(kw in stripped for kw in group) for group in keyword_groups)
        if matched:
            header = cells
            table_start = i
            break

    if table_start < 0 or not header:
        return []

    rows = [header]
    for line in lines[table_start + 1:]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            break
        cells = [c.strip().replace("**", "") for c in stripped.strip("|").split("|")]
        # 跳过分隔行 |:---|:---|
        if all(re.match(r'^[-:]+$', c) for c in cells):
            continue
        if len(cells) >= len(header):
            rows.append(cells[:len(header)])
        elif len(cells) > 0:
            padded = cells + [""] * (len(header) - len(cells))
            rows.append(padded[:len(header)])

    if len(rows) <= 1:
        return []
    return rows


def try_export_table(full_response: str):
    """
    检测LLM回复中是否包含目标表格，如果有则导出Excel。
    返回: 导出的文件路径，或None
    """
    rows = _parse_markdown_table(full_response, HEADER_KEYWORD_GROUPS)
    if not rows:
        return None

    try:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "我方参战力量"

        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                cell = ws.cell(row=r_idx + 1, column=c_idx + 1, value=val)
                if r_idx == 0:
                    cell.font = cell.font.copy(bold=True)

        # 自动列宽
        for col in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 30)

        os.makedirs(EXPORT_DIR, exist_ok=True)
        path = os.path.join(EXPORT_DIR, EXPORT_FILENAME)
        wb.save(path)
        print(f"\n[OK] 已导出表格: {path}")
        return path
    except ImportError:
        print("\n[WARN] 未安装openpyxl，无法导出Excel。请运行: pip install openpyxl")
        return None
    except Exception as e:
        print(f"\n[WARN] 导出Excel失败: {e}")
        return None
