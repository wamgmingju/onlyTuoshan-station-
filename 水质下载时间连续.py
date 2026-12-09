#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
地表水水质数据批量采集脚本
API: https://nawater.market.alicloudapi.com/api/surface_water/data
目标断面: 拖山
"""

import json
import time
import csv
import os
from datetime import datetime, timedelta
from urllib.parse import quote

# 优先使用 requests，如未安装可用 urllib3（标准库）
try:
    import requests

    HAS_REQUESTS = True
except ImportError:
    import urllib.request
    import urllib.error

    HAS_REQUESTS = False

# ==================== 配置区 ====================
APPCODE = "cd22d35443894997ad322855ceb7aa6a"  # <-- 请替换为你的阿里云 AppCode
STANAME = "拖山"
VERSION = "v2"  # 最新版 v2
OUTPUT_DIR = "./water_data"
MAX_RETRY = 1  # 单条最大重试次数
RETRY_DELAY = 2  # 重试间隔（秒）
BATCH_DELAY = 0.5  # 每次请求间隔（秒），防止触发限流

# ==================== 时间范围设置 ====================
START_DATE = "2023-6-1"  # 起始日期（格式：YYYY-MM-DD）
END_DATE = "2023-8-31"  # 结束日期（格式：YYYY-MM-DD）
START_HOUR = 0  # 起始小时（可选：0, 4, 8, 12, 16, 20）
END_HOUR = 20  # 结束小时（可选：0, 4, 8, 12, 16, 20）
# 允许的查询时间点（API 要求必须是这些整点）
ALLOWED_HOURS = [0, 4, 8, 12, 16, 20]


# ===================================================


def generate_time_list(start_date: str, end_date: str, start_hour: int = 0, end_hour: int = 20):
    """
    生成时间段内所有符合要求的时间点
    :param start_date: 起始日期 "2024-09-28"
    :param end_date: 结束日期 "2024-10-31"
    :param start_hour: 起始小时（必须属于 ALLOWED_HOURS）
    :param end_hour: 结束小时（必须属于 ALLOWED_HOURS）
    :return: 时间列表 ["2024-09-28 00:00", "2024-09-28 04:00", ...]
    """
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")

    # 验证小时是否合法
    if start_hour not in ALLOWED_HOURS:
        raise ValueError(f"起始小时 {start_hour} 不在允许的列表中: {ALLOWED_HOURS}")
    if end_hour not in ALLOWED_HOURS:
        raise ValueError(f"结束小时 {end_hour} 不在允许的列表中: {ALLOWED_HOURS}")

    time_list = []
    current_date = start_dt

    while current_date <= end_dt:
        # 为当前日期添加所有符合要求的时间点
        for hour in ALLOWED_HOURS:
            # 跳过开始日期之前的小时
            if current_date == start_dt and hour < start_hour:
                continue
            # 跳过结束日期之后的小时
            if current_date == end_dt and hour > end_hour:
                continue

            # 格式化时间字符串
            time_str = current_date.strftime(f"%Y-%m-%d {hour:02d}:00")
            time_list.append(time_str)

        current_date += timedelta(days=1)

    return time_list


def parse_date_input(date_str: str):
    """
    解析多种日期格式输入
    支持格式：
    - 2024.9.28.0 (点分隔)
    - 2024-09-28 (标准格式)
    - 2024/09/28 (斜杠分隔)
    """
    # 替换常见的分隔符为短横线
    date_str = date_str.replace('.', '-').replace('/', '-')

    # 如果包含时间部分，提取日期部分
    if ' ' in date_str:
        date_str = date_str.split(' ')[0]

    # 处理可能的多余点号
    date_str = date_str.rstrip('-')

    # 解析日期
    try:
        # 尝试解析 YYYY-MM-DD 格式
        parts = date_str.split('-')
        if len(parts) == 3:
            year = int(parts[0])
            month = int(parts[1])
            day = int(parts[2])
            return f"{year:04d}-{month:02d}-{day:02d}"
        else:
            raise ValueError(f"无法解析日期格式: {date_str}")
    except Exception as e:
        print(f"❌ 日期解析错误: {date_str}, {e}")
        return None


# ==================== 配置说明 ====================
# 方式1：使用标准格式
# START_DATE = "2024-09-28"
# END_DATE = "2024-10-31"

# 方式2：使用点分隔格式（自动转换）
# START_DATE = parse_date_input("2024.9.28")
# END_DATE = parse_date_input("2024.10.31")

# 方式3：完整指定（包含时间）
# START_DATE = parse_date_input("2024.9.28.0")
# END_DATE = parse_date_input("2024.10.31.20")
# =================================================

# 自动生成时间列表
TIME_LIST = generate_time_list(START_DATE, END_DATE, START_HOUR, END_HOUR)

API_HOST = "https://nawater.market.alicloudapi.com"
API_PATH = "/api/surface_water/data"


def fetch_with_requests(sta_time: str) -> dict:
    """使用 requests 库发送请求（推荐）"""
    url = f"{API_HOST}{API_PATH}"
    params = {
        "staname": STANAME,
        "sta_time": sta_time,
        "version": VERSION
    }
    headers = {
        "Authorization": f"APPCODE {APPCODE}"
    }
    resp = requests.get(url, params=params, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.json()


def fetch_with_urllib(sta_time: str) -> dict:
    """使用 urllib 标准库发送请求（无第三方依赖）"""
    query = (
        f"staname={quote(STANAME)}"
        f"&sta_time={quote(sta_time)}"
        f"&version={quote(VERSION)}"
    )
    url = f"{API_HOST}{API_PATH}?{query}"
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"APPCODE {APPCODE}")

    with urllib.request.urlopen(req, timeout=30) as response:
        data = response.read().decode("utf-8")
        return json.loads(data)


def fetch_data(sta_time: str) -> dict:
    """统一请求入口，带重试机制"""
    for attempt in range(1, MAX_RETRY + 1):
        try:
            if HAS_REQUESTS:
                result = fetch_with_requests(sta_time)
            else:
                result = fetch_with_urllib(sta_time)

            # 检查业务层错误码
            if result.get("errCode") != 0:
                err_msg = result.get("errMsg", "未知错误")
                print(f"  ⚠️ 业务错误 [{sta_time}]: {err_msg}")
                return result
            return result

        except Exception as e:
            print(f"  ⚠️ 请求失败 [{sta_time}] (第{attempt}次): {e}")
            if attempt < MAX_RETRY:
                time.sleep(RETRY_DELAY * attempt)
            else:
                print(f"  ❌ 最终失败 [{sta_time}]")
                return {"errCode": -1, "errMsg": str(e), "sta_time": sta_time}


def save_json(all_results: list, filepath: str):
    """保存原始 JSON"""
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"✅ 原始 JSON 已保存: {filepath}")


def save_csv(all_results: list, filepath: str):
    """将数据扁平化为 CSV"""
    rows = []
    for item in all_results:
        data_list = item.get("data", [])
        if not data_list:
            # 无数据时保留空记录
            rows.append({
                "query_time": item.get("sta_time", ""),
                "errCode": item.get("errCode", ""),
                "errMsg": item.get("errMsg", "")
            })
            continue
        for record in data_list:
            rows.append(record)

    if not rows:
        print("⚠️ 无数据可写入 CSV")
        return

    # 以第一条记录的所有字段作为表头
    fieldnames = list(rows[0].keys())
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"✅ CSV 已保存: {filepath}")


def main():
    if APPCODE == "97c298a01ea24acbab8e74a2219465b" or not APPCODE:
        print("❌ 错误：请先在脚本顶部填写你的阿里云 APPCODE！")
        return

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # 打印配置信息
    print(f"📅 时间范围配置:")
    print(f"   起始日期: {START_DATE} {START_HOUR:02d}:00")
    print(f"   结束日期: {END_DATE} {END_HOUR:02d}:00")
    print(f"   允许整点: {ALLOWED_HOURS}")
    print(f"   生成时间点: {len(TIME_LIST)} 个\n")

    all_results = []
    success_count = 0
    fail_count = 0

    print(f"🚀 开始采集断面 [{STANAME}]，共 {len(TIME_LIST)} 个时间点\n")

    for idx, sta_time in enumerate(TIME_LIST, 1):
        print(f"[{idx}/{len(TIME_LIST)}] 查询时间: {sta_time}")
        result = fetch_data(sta_time)
        result["_query_time"] = sta_time  # 标记查询时间，方便溯源
        all_results.append(result)

        if result.get("errCode") == 0:
            data_count = len(result.get("data", []))
            print(f"  ✅ 成功，返回 {data_count} 条记录")
            success_count += 1
        else:
            fail_count += 1

        # 间隔，避免触发限流
        if idx < len(TIME_LIST):
            time.sleep(BATCH_DELAY)

    # 保存结果
    json_path = os.path.join(OUTPUT_DIR, f"water_data_{STANAME}_{timestamp}.json")
    csv_path = os.path.join(OUTPUT_DIR, f"water_data_{STANAME}_{timestamp}.csv")

    save_json(all_results, json_path)
    save_csv(all_results, csv_path)

    print(f"\n📊 采集完成: 成功 {success_count} / 失败 {fail_count} / 总计 {len(TIME_LIST)}")
    print(f"📁 输出目录: {os.path.abspath(OUTPUT_DIR)}")


if __name__ == "__main__":
    # 方式1：直接修改配置区的 START_DATE, END_DATE, START_HOUR, END_HOUR
    # 当前配置为：2024-09-28 00:00 到 2024-10-31 20:00

    # 方式2：如果需要使用点分隔的日期格式，取消下面注释，并注释上面的配置
    # START_DATE = parse_date_input("2024.9.28")
    # END_DATE = parse_date_input("2024.10.31")
    # START_HOUR = 0
    # END_HOUR = 20
    # TIME_LIST = generate_time_list(START_DATE, END_DATE, START_HOUR, END_HOUR)

    main()