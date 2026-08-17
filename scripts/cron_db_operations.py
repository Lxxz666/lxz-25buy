# Cron任务数据库操作标准脚本模板
# 2026-07-24 实战验证通过，适用于所有cron模式下的数据库操作

import os
import sqlite3
import datetime

# DB路径：环境变量 A_STOCK_DB 优先，回退到默认生产路径
db_path = os.environ.get('A_STOCK_DB', r'C:\Users\87645\AppData\Local\hermes\a-stock-trading-v1.1.db')

def get_connection():
    """获取数据库连接"""
    return sqlite3.connect(db_path)

def insert_price_records(records):
    """
    批量插入价格监控记录
    records格式: [(stock_code, stock_name, real_price, price_change, data_source, fetch_time, is_estimated), ...]
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    for record in records:
        cursor.execute('''
            INSERT INTO price_monitor_records 
            (stock_code, stock_name, real_price, price_change, data_source, fetch_time, is_estimated)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', record)
    
    conn.commit()
    
    # 验证写入
    cursor.execute('SELECT COUNT(*) FROM price_monitor_records WHERE fetch_time = ?', (records[0][5],))
    count = cursor.fetchone()[0]
    print(f'✅ 成功写入 {count} 条价格监控记录')
    
    conn.close()
    return count

def insert_learning_records(records):
    """
    批量插入算法学习记录
    records格式: [(date, algorithm_name, prediction_value, actual_value, error, weight_adjustment, learning_rate), ...]
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    for record in records:
        cursor.execute('''
            INSERT INTO algorithm_learning_records 
            (date, algorithm_name, prediction_value, actual_value, error, weight_adjustment, learning_rate)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', record)
    
    conn.commit()
    
    # 验证写入
    cursor.execute('SELECT COUNT(*) FROM algorithm_learning_records WHERE date = ?', (records[0][0],))
    count = cursor.fetchone()[0]
    print(f'✅ 成功写入 {count} 条算法学习记录')
    
    conn.close()
    return count

def query_recent_analysis(days=1):
    """查询最近N天的分析记录，用于判断是否重复分析同一板块"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT DISTINCT algorithm_name FROM algorithm_learning_records 
        WHERE date >= date('now', '-{} days')
    '''.format(days))
    
    results = cursor.fetchall()
    conn.close()
    return [r[0] for r in results]

if __name__ == '__main__':
    # 测试连接
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    print(f'📊 数据库表: {[t[0] for t in tables]}')
    conn.close()
    print('✅ 数据库连接正常')
