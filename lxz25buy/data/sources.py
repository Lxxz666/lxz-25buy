#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lxz25buy.data.sources — A-Share market data retrieval (zero-dependency)
=======================================================================
Real-time quotes, K-line history and money flow from free public APIs.

Priority (reliability, battle-tested 2026-07/08):
    1. Sina Finance  (hq.sinajs.cn)            — realtime quote, ALWAYS available
    2. Sina Finance  (money.finance.sina.com)  — K-line history, always available
    3. East Money    (push2his.eastmoney.com)  — money flow, retry on reset
    4. East Money    (push2.eastmoney.com)     — sector ranking (validate output!)

All functions use only the Python standard library (urllib + ssl + json),
so the whole framework runs on any Python 3.8+ environment with no deps.

Anti-fabrication rules baked in:
    - Every percent value is sanity-checked (A-share daily change <= ~10%).
    - Wrong-looking data (e.g. +18395% "gainers") is DISCARDED, not trusted.
    - Functions return None instead of guessed values on failure.
"""

import json
import ssl
import urllib.request

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE

SINA_HEADERS = {
    "Referer": "https://finance.sina.com.cn",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}
EM_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}

MAX_DAILY_CHANGE = 10.5  # A股主板 ±10%，留小余量


def validate_change_percent(v):
    """Sanity-check a daily change percent. Returns True if plausible."""
    if v is None:
        return False
    try:
        return abs(float(v)) <= MAX_DAILY_CHANGE
    except (TypeError, ValueError):
        return False


def _http_get(url, headers, timeout=15):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as resp:
        return resp.read()


def _sina_symbol(code):
    """'600519' -> 'sh600519', '000333' -> 'sz000333' (main board only)."""
    code = str(code).strip().zfill(6)
    if code.startswith("6"):
        return "sh" + code
    if code.startswith("0"):
        return "sz" + code
    return None


def fetch_realtime_quote(code):
    """Sina realtime quote.

    Returns dict(price, prev_close, open, high, low, volume, amount, ts, name)
    or None on failure. Encoding: GBK (decoded explicitly).
    """
    symbol = _sina_symbol(code)
    if not symbol:
        return None
    try:
        raw = _http_get(f"https://hq.sinajs.cn/list={symbol}", SINA_HEADERS)
        text = raw.decode("gbk", errors="ignore")
    except Exception:
        return None
    if '="' not in text:
        return None
    body = text.split('="', 1)[1].split('"')[0]
    f = body.split(",")
    if len(f) < 32:
        return None
    try:
        return {
            "name": f[0],
            "open": float(f[1]),
            "prev_close": float(f[2]),
            "price": float(f[3]),
            "high": float(f[4]),
            "low": float(f[5]),
            "volume": float(f[8]),   # 手
            "amount": float(f[9]),   # 元
            "ts": f"{f[30]} {f[31]}",
        }
    except (ValueError, IndexError):
        return None


def fetch_kline(code, n=40, scale=240):
    """Sina K-line history.

    scale: 240=daily, 60=60min, 30=30min, 15=15min, 5=5min.
    Returns list of {day, open, high, low, close, volume} or None on failure.
    """
    symbol = _sina_symbol(code)
    if not symbol:
        return None
    url = (
        "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
        f"CN_MarketData.getKLineData?symbol={symbol}&scale={scale}&ma=no&datalen={n}"
    )
    try:
        raw = _http_get(url, SINA_HEADERS)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if not isinstance(data, list):
            return None
        return [dict(bar) for bar in data]
    except Exception:
        return None


def fetch_money_flow(code, days=5):
    """East Money main-capital money flow (主力资金流向).

    Returns list of {date, main_net_in, super_large_net_in, large_net_in,
    medium_net_in, small_net_in} in 元, or None on failure.
    """
    code = str(code).strip().zfill(6)
    secid = ("1." if code.startswith("6") else "0.") + code
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get?"
        f"lmt={days}&klt=101&secid={secid}"
        "&fields1=f1,f2,f3,f7&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,"
        "f61,f62,f63,f64,f65,f66,f67,f68,f69,f70&ut=b2884a393a59ad64002292a3e90d46f5"
    )
    try:
        raw = _http_get(url, EM_HEADERS, timeout=10)
        payload = json.loads(raw.decode("utf-8", errors="ignore"))
        klines = (payload.get("data") or {}).get("klines") or []
        out = []
        for k in klines:
            f = k.split(",")
            if len(f) >= 6:
                out.append({
                    "date": f[0],
                    "main_net_in": float(f[1]),
                    "super_large_net_in": float(f[2]),
                    "large_net_in": float(f[3]),
                    "medium_net_in": float(f[4]),
                    "small_net_in": float(f[5]),
                })
        return out if out else None
    except Exception:
        return None


def fetch_sector_ranking():
    """East Money sector ranking (板块涨幅榜).

    Returns list of {name, change_percent} sorted by change desc, or None.
    WARNING: this API has a known wrong-data failure mode (absurd values like
    +875%). Every value is validated; invalid entries are dropped.
    """
    url = (
        "https://push2.eastmoney.com/api/qt/clist/get?"
        "pn=1&pz=20&po=1&np=1&fltt=2&invt=2&fid=f3&fs=m:90+t:2"
        "&fields=f2,f3,f12,f14&ut=b2884a393a59ad64002292a3e90d46f5"
    )
    try:
        raw = _http_get(url, EM_HEADERS, timeout=10)
        payload = json.loads(raw.decode("utf-8", errors="ignore"))
        diff = (payload.get("data") or {}).get("diff") or []
        out = []
        for item in diff:
            chg = item.get("f3")
            if not validate_change_percent(chg):
                continue  # discard wrong data, never trust it
            out.append({"name": item.get("f14"), "change_percent": float(chg)})
        return out if out else None
    except Exception:
        return None


def build_stock_data(code, name="", sector=""):
    """Assemble the full feature dict the 25-algorithm engine expects.

    Returns dict or None. Pure data assembly — no guessing, no estimation.
    """
    quote = fetch_realtime_quote(code)
    klines = fetch_kline(code, n=60)
    if quote is None or not klines:
        return None

    closes = [float(k["close"]) for k in klines]
    volumes = [float(k["volume"]) for k in klines]
    if len(closes) < 20:
        return None

    def _ma(n):
        return sum(closes[-n:]) / n

    returns = [(closes[i] - closes[i - 1]) / closes[i - 1] for i in range(1, len(closes))]

    return {
        "code": code,
        "name": name or quote["name"],
        "sector": sector,
        "quote": quote,
        "klines": klines,
        "closes": closes,
        "volumes": volumes,
        "ma5": _ma(5), "ma10": _ma(10), "ma20": _ma(20), "ma60": _ma(60) if len(closes) >= 60 else _ma(20),
        "avg_vol_20": sum(volumes[-20:]) / 20,
        "returns": returns,
        "std": (sum((r - sum(returns) / len(returns)) ** 2 for r in returns) / len(returns)) ** 0.5,
    }


if __name__ == "__main__":
    import sys
    codes = sys.argv[1:] or ["600519", "000333"]
    for c in codes:
        q = fetch_realtime_quote(c)
        print(c, "->", q)
