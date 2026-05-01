import sqlite3
import pandas as pd

DB_FILE = "stock_data.db"
ts_code = "002490.SZ"
target_date = 20260305

conn = sqlite3.connect(DB_FILE)

# 检查该股票在目标日期是否有数据
cursor = conn.cursor()
cursor.execute('''
    SELECT COUNT(*) FROM daily_data 
    WHERE ts_code = ? AND trade_date = ?
''', (ts_code, target_date))
count = cursor.fetchone()[0]
print(f"📊 {ts_code} 在 2026-03-05 数据量：{count}")

# 检查查询范围内的数据（前 20 天 ~ 后 10 天）
cursor.execute('''
    SELECT trade_date FROM daily_data 
    WHERE ts_code = ? AND trade_date BETWEEN ? AND ?
    ORDER BY trade_date
''', (ts_code, target_date - 20, target_date + 10))
dates = [d[0] for d in cursor.fetchall()]
print(f"📅 查询范围内数据量：{len(dates)}")
if dates:
    print(f"   最早：{dates[0]}")
    print(f"   最晚：{dates[-1]}")
    print(f"   包含目标日期：{target_date in dates}")

# 查看前后各 5 天的数据
cursor.execute('''
    SELECT trade_date FROM daily_data 
    WHERE ts_code = ? AND trade_date BETWEEN ? AND ?
    ORDER BY trade_date
''', (ts_code, target_date - 5, target_date + 5))
nearby_dates = [d[0] for d in cursor.fetchall()]
print(f"\n📍 目标日期附近数据：")
for d in nearby_dates:
    marker = "← 目标" if d == target_date else ""
    print(f"   {d} {marker}")

conn.close()
