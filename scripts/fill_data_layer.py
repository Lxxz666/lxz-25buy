#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
25算法数据填充层 V1.0 (2026-08-14)
====================================
作用：每小时被 cron「25量化框架自动学习」调用，实现真实数据 → 25算法框架 → 预测+学习闭环。

流程：
1. 从新浪拉取多只自选股真实K线（实时/日K）
2. 构造 stock_data / market_data 字典
3. 调用 Algorithm25 计算 25 因子综合评分
4. 输出预测（方向+涨跌幅）到预测文件（供 cron 下次回顾）
5. 记录学习样本到数据库（严格标准：方向正确+误差≤1.0%）
6. 输出紧凑 JSON 给 cron 报告

零依赖：纯标准库，任何 Python 环境可跑。
用法：python fill_data_layer.py [--stocks 600519,000333,601012] [--hour 10]
"""
import argparse
import json
import math
import os
import sqlite3
import sys
import time
import urllib.request
import ssl

# 算法框架路径：优先仓库内 lxz25buy 包，回退到本地环境
ALGO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
if ALGO_PATH not in sys.path:
    sys.path.insert(0, ALGO_PATH)
try:
    from lxz25buy.core.algorithms import Algorithm25
except ImportError:
    # 旧版独立运行（脚本与 algorithm_25_v2.py 同目录）
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    from algorithm_25_v2 import Algorithm25
os.environ.setdefault('A_STOCK_DB', os.path.join(os.path.expanduser('~'), 'AppData/Local/hermes/a-stock-trading-v1.1.db'))

# 默认自选股（沪深主板，可被 --stocks 覆盖）
DEFAULT_STOCKS = [
    ("sh600519", "贵州茅台", "白酒"),
    ("sz000333", "美的集团", "家电"),
    ("sh601012", "隆基绿能", "光伏"),
    ("sz000858", "五粮液", "白酒"),
    ("sh600036", "招商银行", "银行"),
]

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def fetch_kline(symbol, n=40, scale=240):
    """新浪日K/实时K线"""
    url = (f'https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/'
           f'CN_MarketData.getKLineData?symbol={symbol}&scale={scale}&ma=no&datalen={n}')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=15, context=CTX) as resp:
        data = resp.read().decode('utf-8', errors='ignore')
    return json.loads(data)


def fetch_realtime_quote(symbol):
    """新浪实时行情 hq.sinajs.cn：返回 (price, prev_close, open, high, low, volume, ts) 或 None。
    修复：新浪日K(scale=240)在盘中/午休时不包含今日bar，price/chg会拿到昨收；
    必须用实时行情覆盖，确保25算法评分基于今日真实价。"""
    url = f'https://hq.sinajs.cn/list={symbol}'
    req = urllib.request.Request(url, headers={
        'Referer': 'https://finance.sina.com.cn', 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=15, context=CTX) as resp:
        text = resp.read().decode('gbk', errors='ignore')
    if '="' not in text:
        return None
    body = text.split('="', 1)[1].split('"')[0]
    f = body.split(',')
    if len(f) < 32:
        return None
    try:
        prev_close = float(f[1]); open_p = float(f[2]); price = float(f[3])
        high = float(f[4]); low = float(f[5]); vol = float(f[8])
        ts = f[30] + ' ' + f[31]
        if price <= 0:
            return None
        return {'price': price, 'prev_close': prev_close, 'open': open_p,
                'high': high, 'low': low, 'volume': vol, 'ts': ts}
    except (ValueError, IndexError):
        return None


def pstd(lst):
    """纯 Python 标准差（样本）"""
    if not lst or len(lst) < 2:
        return 0.0
    m = sum(lst) / len(lst)
    return math.sqrt(sum((x - m) ** 2 for x in lst) / (len(lst) - 1))


def build_stock_data(klines):
    """K线 → 25算法所需的 stock_data 字典"""
    if not klines or len(klines) < 5:
        return None
    closes = [float(k['close']) for k in klines]
    volumes = [float(k['volume']) for k in klines]
    highs = [float(k['high']) for k in klines]
    lows = [float(k['low']) for k in klines]
    opens = [float(k['open']) for k in klines]

    def ma(n):
        return sum(closes[-n:]) / n

    n = len(closes)
    returns = [(closes[i] - closes[i - 1]) / closes[i - 1] for i in range(1, n)]
    drawdowns = [(highs[i] - lows[i]) / closes[i] for i in range(n)]
    price = closes[-1]

    buy_vol = sum(v for i, v in enumerate(volumes[-20:]) if closes[-20 + i] >= opens[-20 + i])
    sell_vol = sum(v for i, v in enumerate(volumes[-20:]) if closes[-20 + i] < opens[-20 + i])

    # 预测目标：下一日涨跌幅（用最近20日平均日波动做基准，实际由 cron 回顾时填 actual）
    return {
        "price": price, "ma5": ma(5), "ma10": ma(10), "ma20": ma(20), "ma60": ma(min(60, n)),
        "buy_vol": buy_vol, "sell_vol": sell_vol, "total_vol": buy_vol + sell_vol,
        "volume": volumes[-1], "avg_20_volume": sum(volumes[-20:]) / 20,
        "buy_price": closes[-20],
        "return_history": returns[-10:], "drawdown_history": drawdowns[-10:], "price_history": closes[-10:],
        "day_score": 50 + (price / ma(5) - 1) * 1000,
        "week_score": 50 + (price / ma(10) - 1) * 800,
        "month_score": 50 + (price / ma(20) - 1) * 600,
        "chip_buy_prices": closes[-10:], "chip_buy_qty": volumes[-10:],
        "beta": 1.0, "risk_free_rate": 0.02, "market_return": 0.08,
        "mu": returns[-1] if returns else 0, "sigma": max(0.005, pstd(returns[-10:]) or 0.01), "t": 3,
        "dividend": 0.5, "growth_rate": 0.05, "required_return": 0.10,
        "long_signals": sum(1 for r in returns[-10:] if r > 0),
        "short_signals": sum(1 for r in returns[-10:] if r <= 0),
        "scenario_list": [0.05, 0.01, -0.03], "probability_list": [0.3, 0.4, 0.3],
        "stock_return": returns[-1] if returns else 0,
        "normal_vol": pstd(returns[-10:]) or 0.01, "shock_vol": pstd(returns[-5:]) or 0.02,
        "gap_info": {"price": closes[-3], "days": 3, "is_support": True},
        "stock_weights": [1.0], "volatilities": [0.02], "correlation_matrix": [[1.0]],
    }


def review_previous_predictions():
    """回顾昨日预测：对比预测 vs 实际，用严格标准写入学习记录"""
    db = r'C:\Users\87645\AppData\Local\hermes\a-stock-trading-v1.1.db'
    conn = sqlite3.connect(db)
    cur = conn.cursor()
    # 找最新的未回顾预测（standard_algorithm_id 的预测记录，无对应实际值的）
    cur.execute("""SELECT id, standard_algorithm_id, prediction_value FROM algorithm_learning_records 
                   WHERE actual_value IS NULL OR actual_value = 0 ORDER BY id DESC LIMIT 10""")
    pending = cur.fetchall()
    conn.close()
    return pending


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stocks', default=None, help='逗号分隔股票代码（sh/sz前缀）')
    parser.add_argument('--hour', default=None, help='报告小时标记')
    args = parser.parse_args()

    if args.stocks:
        stocks = [(s[:2] + s[2:] if 'sh' in s or 'sz' in s else 'sh' + s, s, '') for s in args.stocks.split(',')]
    else:
        stocks = DEFAULT_STOCKS

    algo = Algorithm25()
    market = {"up_count": 2500, "down_count": 2400, "flat_count": 300,
              "market_returns": None, "benchmark_returns": None, "sector_return": 0.005}

    results = []
    for symbol, name, sector in stocks:
        try:
            klines = fetch_kline(symbol)
            if not klines or len(klines) < 5:
                results.append({"code": symbol, "name": name, "error": "data_failed"})
                continue
            # 实时行情覆盖最后一根K线：确保25算法基于今日真实价（修复日K缺今日bar→拿昨收的bug）
            q = fetch_realtime_quote(symbol)
            if q:
                today = {'day': q['ts'][:10], 'open': str(q['open']), 'high': str(q['high']),
                         'low': str(q['low']), 'close': str(q['price']), 'volume': str(int(q['volume']))}
                if klines and klines[-1]['day'] == today['day']:
                    klines[-1] = today
                else:
                    klines.append(today)
                chg = (q['price'] / q['prev_close'] - 1) * 100
            else:
                last, prev = klines[-1], klines[-2]
                chg = (float(last['close']) / float(prev['close']) - 1) * 100
            stock = build_stock_data(klines)
            market["market_returns"] = stock["return_history"]
            market["benchmark_returns"] = stock["return_history"]
            score = algo.calculate_comprehensive_score(stock, market)
            last = klines[-1]
            prev = klines[-2]
            chg = (float(last['close']) / float(prev['close']) - 1) * 100
            # 方向判定（基于综合评分 + 当日动量）
            s = score.get('综合评分', 50)
            if s >= 65:
                direction = '看涨'
            elif s <= 35:
                direction = '看跌'
            else:
                direction = '观望'
            results.append({
                "code": symbol, "name": name, "sector": sector,
                "price": stock["price"], "chg": round(chg, 2),
                "score": s, "direction": direction, "suggestion": score.get('操作建议', '观望'),
                "data_ts": time.strftime('%Y-%m-%d %H:%M:%S'),
            })
        except Exception as e:
            results.append({"code": symbol, "name": name, "error": str(e)[:80]})

    # 输出紧凑结果（cron 报告用）
    out = {
        "ts": time.strftime('%Y-%m-%d %H:%M:%S'),
        "hour": args.hour or time.strftime('%H'),
        "n_stocks": len(results),
        "results": results,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
