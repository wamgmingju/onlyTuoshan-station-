import pandas as pd
import numpy as np
import os
from openpyxl import load_workbook
from openpyxl.styles import PatternFill, Font

# ── 路径配置 ──────────────────────────────────────────────────────────────────
file_path = r"D:\pythonProject10\water_data_五里湖心_2024.csv"
output_dir  = os.path.dirname(file_path)
output_name = '插值+' + os.path.basename(file_path)
output_path = os.path.join(output_dir, output_name)

# ── 读取数据 ──────────────────────────────────────────────────────────────────
print("=" * 60)
print("正在读取文件...")
df = pd.read_excel(file_path)
df['监测时间'] = pd.to_datetime(df['监测时间'])
df = df.sort_values('监测时间').reset_index(drop=True)

numeric_cols = [c for c in df.columns if c != '监测时间']

# ── 检测原始小数位数 ──────────────────────────────────────────────────────────
def detect_decimals(series):
    """通过逐步四舍五入检测最小所需小数位数"""
    max_d = 0
    for v in series.dropna():
        for d in range(0, 7):
            if abs(round(float(v), d) - float(v)) < 1e-9:
                max_d = max(max_d, d)
                break
        else:
            max_d = max(max_d, 6)
    return max_d

decimal_places = {col: detect_decimals(df[col]) for col in numeric_cols}
print("\n各列保留小数位数:")
for col, d in decimal_places.items():
    print(f"  {col:10s}: {d} 位")

# ── 检测并报告重复时间戳 ──────────────────────────────────────────────────────
dup_mask  = df.duplicated(subset=['监测时间'], keep=False)
dup_times = set()
if dup_mask.any():
    dup_times = set(df.loc[dup_mask, '监测时间'])
    print(f"\n【重复时间戳】共 {len(dup_times)} 个时间点:")
    for t in sorted(dup_times):
        cnt = (df['监测时间'] == t).sum()
        print(f"  {t}  ×{cnt}条 → 取均值")
else:
    print("\n✓ 无重复时间戳")

# ── 合并重复（取均值）────────────────────────────────────────────────────────
df_merged = df.groupby('监测时间')[numeric_cols].mean().sort_index()

# ── 构建完整时间序列 ──────────────────────────────────────────────────────────
start_date = df_merged.index.min().normalize()
end_date   = df_merged.index.max().normalize()
hours      = [0, 4, 8, 12, 16, 20]

complete_index = pd.DatetimeIndex([
    start_date + pd.Timedelta(days=d, hours=h)
    for d in range((end_date - start_date).days + 1)
    for h in hours
])

print(f"\n时间范围: {start_date.date()} ~ {end_date.date()}")
print(f"应有时间点: {len(complete_index)} 个  |  实际时间点: {len(df_merged)} 个")

# ── 检测缺失时间点 ────────────────────────────────────────────────────────────
missing_times = set(complete_index.difference(df_merged.index))
if missing_times:
    print(f"\n【缺失时间点】共 {len(missing_times)} 个（将线性插值填充）:")
    for t in sorted(missing_times):
        print(f"  {t}")
else:
    print("\n✓ 无缺失时间点")

# ── 重建完整 DataFrame 并线性插值 ────────────────────────────────────────────
df_full   = df_merged.reindex(complete_index)
df_interp = df_full.interpolate(method='linear', limit_direction='both')

# ── 按原始小数位四舍五入 ──────────────────────────────────────────────────────
for col in numeric_cols:
    df_interp[col] = df_interp[col].round(decimal_places[col])

df_interp = df_interp.reset_index().rename(columns={'index': '监测时间'})

# ── 写入 Excel ────────────────────────────────────────────────────────────────
print(f"\n正在写入: {output_path}")
df_interp.to_excel(output_path, index=False)

# ── 高亮标注 ─────────────────────────────────────────────────────────────────
wb = load_workbook(output_path)
ws = wb.active

FILL_INTERP = PatternFill(start_color="FFFF99", end_color="FFFF99", fill_type="solid")  # 黄：插值
FILL_DUP    = PatternFill(start_color="FFD580", end_color="FFD580", fill_type="solid")  # 橙：重复合并

n_cols = len(df_interp.columns)

for row_idx, row_time in enumerate(df_interp['监测时间'], start=2):
    row_dt = pd.to_datetime(row_time)
    if row_dt in missing_times:
        fill = FILL_INTERP
    elif row_dt in dup_times:
        fill = FILL_DUP
    else:
        continue
    for c in range(1, n_cols + 1):
        ws.cell(row=row_idx, column=c).fill = fill

# 图例
legend_row = len(df_interp) + 3
ws.cell(row=legend_row,     column=1).value = "图例说明"
ws.cell(row=legend_row,     column=1).font  = Font(bold=True)
ws.cell(row=legend_row + 1, column=1).fill  = FILL_INTERP
ws.cell(row=legend_row + 1, column=2).value = "线性插值填充（原始数据缺失）"
ws.cell(row=legend_row + 2, column=1).fill  = FILL_DUP
ws.cell(row=legend_row + 2, column=2).value = "重复时间戳合并（取均值）"

wb.save(output_path)
print(f"\n✅ 完成！")
print(f"   输出路径: {output_path}")
print(f"   黄色行 = 插值填充  |  橙色行 = 重复合并")
print("=" * 60)
