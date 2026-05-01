import akshare as ak
import pandas as pd
import os
from datetime import datetime, timedelta
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# =================配置区域=================
DATA_DIR = "stock_data_cache"  # 本地数据存储文件夹
MAX_WORKERS = 2  # 最大线程数
# =========================================

print_lock = threading.Lock()


def get_stock_list():
    """获取 A 股实时股票列表"""
    with print_lock:
        print("正在获取最新股票列表...")
    try:
        df = ak.stock_info_a_code_name()
        return df[['code', 'name']]
    except Exception as e:
        with print_lock:
            print(f"获取股票列表失败：{e}")
        return pd.DataFrame()


def download_history_data(code, name):
    """
    下载单只股票的历史数据并保存到本地
    返回:
        True - 成功下载并保存
        False - 文件已存在或下载失败/跳过
    """
    file_path = os.path.join(DATA_DIR, f"{code}.csv")

    # 如果文件已存在，直接返回 False (表示未执行新下载)
    # if os.path.exists(file_path):
    #     return False

    try:
        df = ak.stock_zh_a_hist(symbol=code, period="daily", adjust="qfq")

        if not df.empty:
            df.to_csv(file_path, index=False)
            return True  # 标记为成功下载
        else:
            return False
    except Exception as e:
        # 【修改】不再静默失败，打印具体错误信息以便调试
        with print_lock:
            print(f"[!] 下载失败 {code}: {e}")
        return False


def load_market_data():
    """主函数：多线程下载并实时打印日志"""
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
        with print_lock:
            print(f"创建数据目录：{DATA_DIR}")

    stock_list = get_stock_list()
    if stock_list.empty:
        return

    total_count = len(stock_list)
    with print_lock:
        print(f"检测到 {total_count} 只股票，启动 {MAX_WORKERS} 个线程开始下载...")

    downloaded_count = 0
    skipped_count = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_to_code = {
            executor.submit(download_history_data, row['code'], row['name']): row['code']
            for _, row in stock_list.iterrows()
        }

        # 实时监控完成的任务
        for future in tqdm(as_completed(future_to_code), total=total_count, desc="整体进度"):
            code = future_to_code[future]
            try:
                # 获取函数返回值
                is_downloaded = future.result()

                if is_downloaded:
                    downloaded_count += 1
                    # 实时打印下载成功的日志
                    with print_lock:
                        print(f"[√] 已下载: {code}")
                else:
                    skipped_count += 1
                    # 如果需要也可以打印跳过的日志，通常为了清爽可以注释掉
                    # with print_lock:
                    #     print(f"[-] 已跳过: {code}")

            except Exception as exc:
                with print_lock:
                    print(f"[!] {code} 生成异常：{exc}")

    with print_lock:
        print("-" * 30)
        print(f"数据准备就绪！新增: {downloaded_count}, 跳过: {skipped_count}")


def get_top_50_by_date(target_date_str):
    """核心功能：根据日期获取 10 日涨幅榜前 50"""
    try:
        target_date = datetime.strptime(target_date_str, "%Y%m%d")
    except ValueError:
        print("日期格式错误，请使用 YYYYMMDD 格式，例如 20231020")
        return

    results = []
    stock_list = get_stock_list()

    with print_lock:
        print(f"正在计算 {target_date_str} 的 10 日涨幅排行...")

    for _, row in tqdm(stock_list.iterrows(), total=stock_list.shape[0], desc="计算涨幅"):
        code = row['code']
        file_path = os.path.join(DATA_DIR, f"{code}.csv")

        if not os.path.exists(file_path):
            continue

        try:
            df = pd.read_csv(file_path)
            df['日期'] = df['日期'].astype(str)
            df['日期_num'] = df['日期'].apply(lambda x: x.replace("-", ""))

            history = df[df['日期_num'] <= target_date_str].copy()

            if len(history) < 11:
                continue

            current_day_data = history[history['日期_num'] == target_date_str]

            if current_day_data.empty:
                if len(history) == 0: continue
                current_close = history.iloc[-1]['收盘']
                if len(history) < 11: continue
                past_close = history.iloc[-11]['收盘']
            else:
                current_close = current_day_data.iloc[0]['收盘']
                original_idx = df.index[df['日期_num'] == target_date_str][0]
                if original_idx < 10: continue
                past_close = df.iloc[original_idx - 10]['收盘']

            if past_close == 0: continue

            pct_change = (current_close - past_close) / past_close * 100

            results.append({
                "代码": code,
                "名称": row['name'],
                "10 日涨幅": round(pct_change, 2),
                "最新价": current_close
            })
        except Exception:
            continue

    if results:
        result_df = pd.DataFrame(results)
        result_df = result_df.sort_values(by="10 日涨幅", ascending=False).reset_index(drop=True)
        top_50 = result_df.head(50)

        with print_lock:
            print("\n" + "=" * 40)
            print(f"📅 {target_date_str} 10 日涨幅榜前 50 名")
            print("=" * 40)
            pd.set_option('display.max_rows', None)
            pd.set_option('display.width', None)
            print(top_50.to_string(index=False))
            print("=" * 40)
        return top_50
    else:
        with print_lock:
            print("未找到相关数据，请检查日期是否为交易日。")
        return None


if __name__ == "__main__":
    # if not os.path.exists(DATA_DIR) or len(os.listdir(DATA_DIR)) < 100:
    load_market_data()

    input_date = input("\n请输入查询日期 (格式 YYYYMMDD, 例如 20231020): ")
    if input_date:
        get_top_50_by_date(input_date)
