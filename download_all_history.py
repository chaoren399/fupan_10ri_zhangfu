import tushare as ts
import pandas as pd
import os
import time
import random
from datetime import datetime, timedelta
from tqdm import tqdm

# ================= 配置区域 =================
TS_TOKEN = '0c9acbe761612301ff2baaa9b3e8ec4053150ad1c1fb0e7b6d53bd5d'  # 你的 Token
DATA_DIR = "stock_data_cache"
STOCK_LIST_CACHE = "stock_list_cache.csv"
CACHE_EXPIRE_HOURS = 24

# 限流配置 (保守策略：约 30-40 次/分钟)
SLEEP_MIN = 1.5
SLEEP_MAX = 2.0

# 【新增】重试机制配置
MAX_RETRIES = 3  # 最大重试次数
BASE_RETRY_DELAY = 5  # 基础重试等待时间 (秒)
MAX_RETRY_DELAY = 60  # 最大重试等待时间 (秒)

ts.set_token(TS_TOKEN)
pro = ts.pro_api()


def get_stock_list():
    """获取股票列表（带本地缓存）"""
    if os.path.exists(STOCK_LIST_CACHE):
        file_time = datetime.fromtimestamp(os.path.getmtime(STOCK_LIST_CACHE))
        if datetime.now() - file_time < timedelta(hours=CACHE_EXPIRE_HOURS):
            print(f"📂 使用缓存的股票列表：{STOCK_LIST_CACHE}")
            return pd.read_csv(STOCK_LIST_CACHE)

    print("🌐 正在从 Tushare 获取股票列表...")
    try:
        df = pro.stock_basic(exchange='', list_status='L', fields='ts_code,symbol,name')
        df.to_csv(STOCK_LIST_CACHE, index=False)
        return df
    except Exception as e:
        print(f"❌ 获取失败：{e}")
        if os.path.exists(STOCK_LIST_CACHE):
            print("⚠️ 降级：使用过期的本地缓存")
            return pd.read_csv(STOCK_LIST_CACHE)
        return pd.DataFrame()


def download_single_stock(ts_code, name, max_retries=MAX_RETRIES):
    """
    下载单只股票数据（带重试机制）
    """
    file_path = os.path.join(DATA_DIR, f"{ts_code.replace('.', '_')}.csv")

    # 如果文件已存在且大于 0 字节，跳过
    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        return False

    attempt = 0
    while attempt < max_retries:
        try:
            df = pro.daily(ts_code=ts_code, start_date='19900101', end_date=datetime.now().strftime('%Y%m%d'))

            if df is not None and not df.empty:
                df = df.sort_values('trade_date').reset_index(drop=True)
                df.to_csv(file_path, index=False)
                return True
            elif df is not None and df.empty:
                # 空数据视为成功（可能是新股），避免重复重试
                return False

        except Exception as e:
            error_msg = str(e)
            attempt += 1

            # 1. 判断是否为致命错误 (不重试)
            if "权限不够" in error_msg or "积分不够" in error_msg or "token 无效" in error_msg:
                print(f"   ❌ 致命错误 [{ts_code}]: {error_msg}")
                return False

            # 2. 判断是否为限流错误 (特殊处理等待时间)
            if "每分钟最多访问" in error_msg or "每小时最多访问" in error_msg:
                wait_time = 60  # 遇到限流强制等待 60 秒
                print(f"   ⚠️ 触发限流 [{ts_code}], 强制暂停 {wait_time} 秒...")
                time.sleep(wait_time)
                continue  # 不计入 attempt 消耗，继续尝试

            # 3. 普通网络错误或超时 (指数退避重试)
            if attempt < max_retries:
                # 计算等待时间：基础时间 * 2^(attempt-1) + 随机抖动
                delay = min(MAX_RETRY_DELAY, BASE_RETRY_DELAY * (2 ** (attempt - 1)) + random.uniform(1, 3))
                print(f"   ⚠️ 下载失败 [{ts_code}] ({attempt}/{max_retries}): {error_msg}. {delay:.1f}秒后重试...")
                time.sleep(delay)
            else:
                print(f"   ❌ 最终失败 [{ts_code}]: 达到最大重试次数，跳过。")
                return False

    return False


def main():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
        print(f"✅ 创建数据目录：{DATA_DIR}")

    stock_list = get_stock_list()
    if stock_list.empty:
        print("❌ 无法获取股票列表")
        return

    total = len(stock_list)
    print(f"🚀 开始下载 {total} 只股票的历史数据 (CSV)...")
    print(f"   策略：正常间隔 {SLEEP_MIN}-{SLEEP_MAX}s, 失败重试最多 {MAX_RETRIES} 次")

    success_count = 0
    skip_count = 0
    fail_count = 0

    for _, row in tqdm(stock_list.iterrows(), total=total, desc="下载进度"):
        ts_code = row['ts_code']
        name = row['name']

        # 正常限流休眠
        time.sleep(random.uniform(SLEEP_MIN, SLEEP_MAX))

        result = download_single_stock(ts_code, name)

        if result is True:
            success_count += 1
        elif result is False:
            # 区分是“已存在跳过”还是“下载失败/空数据”
            # 由于函数内已处理存在性检查返回 False，这里简单统计
            # 若要精确区分，可修改函数返回值类型，此处暂统归为 skip/fail 混合
            # 优化：在函数开头返回 'skip' 字符串，或者在这里再次检查文件
            file_path = os.path.join(DATA_DIR, f"{ts_code.replace('.', '_')}.csv")
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                skip_count += 1
            else:
                fail_count += 1

    print("-" * 30)
    print(f"✅ 完成! 新增下载：{success_count}, 跳过 (已存在)：{skip_count}, 失败：{fail_count}")
    print(f"📂 数据保存在：{os.path.abspath(DATA_DIR)}")


if __name__ == '__main__':
    main()
