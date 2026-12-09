#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
水质数据 TXT → XLSX 转换器（纯文本逐组解析版）
不依赖整体 JSON 加载，用括号匹配 + 正则逐组提取字段
输出时数值保留原始小数位数（不补零、不截断）
"""

import re
import os
import openpyxl
from openpyxl.styles import Alignment

# ========== 列名映射配置 ==========
COLUMN_MAP = {
    "_query_time":    "监测时间",
    "water_temp":     "T",
    "ph":             "pH",
    "dissolvedoxygen":"DO",
    "conductivity":   "EC",
    "turbidity":      "Turb",
    "codmn":          "PI",
    "nh3-n":          "NH₃-N",
    "tp":             "TP",
    "tn":             "TN",
    "chlorophyll":    "chal",
    "algal_density":  "cell",
}

NEW_COLUMNS = [
    "监测时间", "T", "pH", "DO", "EC", "Turb",
    "PI", "NH₃-N", "TP", "TN", "chal", "cell"
]
# =================================

def format_datetime(dt_str):
    """确保时间格式为 2024-04-18 00:00:00（缺秒则自动补全）"""
    if not dt_str or not isinstance(dt_str, str):
        return dt_str
    dt_str = dt_str.strip()
    if re.match(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', dt_str):
        return dt_str
    if re.match(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}$', dt_str):
        return dt_str + ":00"
    return dt_str


def extract_field(text, field_name):
    """从文本块中提取指定字段值（返回原始字符串，不做任何转换）"""
    # 带引号的字符串值，如 "ph": "8.364"
    m = re.search(rf'"{re.escape(field_name)}"\s*:\s*"([^"]*)"', text)
    if m:
        return m.group(1)
    # 纯数值，如 "errCode": 0  或  "algal_density": 2245100
    m = re.search(rf'"{re.escape(field_name)}"\s*:\s*(-?[0-9]+\.?[0-9]*)', text)
    if m:
        return m.group(1)
    return ""


def split_top_level_objects(content):
    """括号匹配法：把 JSON 数组内容切割为独立的顶层 {...} 块列表"""
    groups = []
    depth = 0
    start = -1
    for i, ch in enumerate(content):
        if ch == '{':
            if depth == 0:
                start = i
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0 and start != -1:
                groups.append(content[start: i + 1])
                start = -1
    return groups


def extract_data_block(group_text):
    """从顶层组文本中提取 "data": [ {...} ] 里的第一个内层对象文本"""
    data_pos = group_text.find('"data"')
    if data_pos == -1:
        return ""
    bracket = group_text.find('[', data_pos)
    if bracket == -1:
        return ""
    brace_start = group_text.find('{', bracket)
    if brace_start == -1:
        return ""
    depth = 0
    for i in range(brace_start, len(group_text)):
        if group_text[i] == '{':
            depth += 1
        elif group_text[i] == '}':
            depth -= 1
            if depth == 0:
                return group_text[brace_start: i + 1]
    return ""


def convert_txt_to_xlsx(txt_file_path, xlsx_file_path=None):
    """主转换函数：TXT 逐组解析 → XLSX，数值保留原始小数位数"""
    if not os.path.exists(txt_file_path):
        print(f"❌ 文件不存在: {txt_file_path}")
        return

    if xlsx_file_path is None:
        base_dir = os.path.dirname(os.path.abspath(txt_file_path))
        base_name = os.path.splitext(os.path.basename(txt_file_path))[0]
        xlsx_file_path = os.path.join(base_dir, f"{base_name}_格式化数据.xlsx")

    # ---------- 读取文件 ----------
    with open(txt_file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # ---------- 切割为独立组 ----------
    groups = split_top_level_objects(content)
    print(f"📦 共识别到 {len(groups)} 个数据组")

    valid_records = []
    skip_count = 0

    for group_text in groups:
        err_str = extract_field(group_text, "errCode")
        try:
            if err_str != "" and int(float(err_str)) != 0:
                skip_count += 1
                continue
        except ValueError:
            pass

        query_time = format_datetime(extract_field(group_text, "_query_time"))

        data_text = extract_data_block(group_text)
        if not data_text:
            skip_count += 1
            continue

        record = {"_query_time": query_time}
        for field in [
            "water_temp", "ph", "dissolvedoxygen", "conductivity",
            "turbidity", "codmn", "nh3-n", "tp", "tn",
            "chlorophyll", "algal_density"
        ]:
            record[field] = extract_field(data_text, field)   # 保存原始字符串

        valid_records.append(record)

    if not valid_records:
        print("⚠️ 未找到任何有效数据记录")
        return

    # ---------- 列名映射 ----------
    mapped_records = []
    for record in valid_records:
        mapped = {new_key: record.get(old_key, "")
                  for old_key, new_key in COLUMN_MAP.items()}
        mapped_records.append(mapped)

    # ---------- 写入 Excel ----------
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "水质数据"

    # 表头
    for col_idx, col_name in enumerate(NEW_COLUMNS, 1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.alignment = Alignment(horizontal='center', vertical='center')

    # 数据行 - 动态小数位
    for row_idx, record in enumerate(mapped_records, 2):
        for col_idx, col_name in enumerate(NEW_COLUMNS, 1):
            raw_str = record.get(col_name, "")
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.alignment = Alignment(horizontal='center', vertical='center')

            if raw_str == "" or raw_str is None:
                cell.value = ""
                continue

            # 尝试转换为数值
            try:
                num = float(raw_str)
                # 藻密度（cell）保持整数显示
                if col_name == "cell":
                    cell.value = int(round(num, 0))
                    cell.number_format = "0"
                else:
                    cell.value = num
                    # 根据原始字符串的小数位数动态设置显示格式
                    if '.' in raw_str:
                        decimal_places = len(raw_str.split('.')[1])
                        # 使用 "0." + "#"*n  保留所有小数位（去除尾随零）
                        # 如需强制保留尾随零，改用 "0." + "0"*decimal_places
                        format_str = "0." + "#" * decimal_places
                    else:
                        format_str = "0"
                    cell.number_format = format_str
            except (ValueError, TypeError):
                # 非数值（如时间字符串）直接写入
                cell.value = raw_str

    # 列宽调整
    for col_idx in range(1, len(NEW_COLUMNS) + 1):
        ws.column_dimensions[
            openpyxl.utils.get_column_letter(col_idx)
        ].width = 15

    # 保存
    try:
        wb.save(xlsx_file_path)
        print(f"✅ 转换完成！数值已保留原始小数位数（不补零）")
        print(f"   输出路径: {xlsx_file_path}")
        print(f"   有效记录: {len(mapped_records)} 条")
        print(f"   跳过记录: {skip_count} 条")
        if mapped_records:
            print(f"\n📅 时间格式验证（前3条）:")
            for i, r in enumerate(mapped_records[:3]):
                print(f"   第{i+1}条: {r.get('监测时间', 'N/A')}")
    except Exception as e:
        print(f"❌ 保存失败: {e}")


if __name__ == "__main__":
    txt_file = r"D:\water factors download\water_data\water_data_拖山_20261018_135026.json"
    convert_txt_to_xlsx(txt_file)