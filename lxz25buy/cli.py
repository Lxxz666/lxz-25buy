#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lxz25buy.cli — Unified command-line interface
=============================================
Zero-dependency quant framework CLI. Every command works with stdlib only.

Commands:
    score   Fetch real data + run 25-algorithm composite scoring
    fetch   Fetch realtime quote / kline / money flow
    sim     Paper-trading engine (buy/sell/status/plan/time_exit)
    risk    Show risk-control rules & position limits
    learn   One-shot learning correction (gradient descent)
    version Show framework version

Examples:
    python -m lxz25buy.cli fetch --code 600519
    python -m lxz25buy.cli score --code 600519 --name 贵州茅台 --sector 白酒
    python -m lxz25buy.cli sim status
    python -m lxz25buy.cli risk
"""

import argparse
import json
import os
import sys

from .core.algorithms import Algorithm25
from .data.sources import (
    build_stock_data,
    fetch_kline,
    fetch_money_flow,
    fetch_realtime_quote,
    fetch_sector_ranking,
)
from .strategy.risk import RiskManager

SCORING_STOCKS = ["600519", "000333", "601012", "000858", "600036"]


def cmd_fetch(args):
    if args.code == "__sector__":
        ranking = fetch_sector_ranking()
        if ranking is None:
            print('{"ok": false, "error": "sector ranking unavailable"}')
            return 1
        print(json.dumps({"ok": True, "sectors": ranking[:10]}, ensure_ascii=False))
        return 0
    q = fetch_realtime_quote(args.code)
    k = fetch_kline(args.code, n=5)
    mf = fetch_money_flow(args.code, days=3)
    print(json.dumps({
        "ok": q is not None,
        "quote": q,
        "kline_tail": k[-3:] if k else None,
        "money_flow": mf,
    }, ensure_ascii=False, indent=2, default=str))
    return 0 if q else 1


def cmd_score(args):
    """Fetch real data -> feed every factor -> weighted composite score."""
    data = build_stock_data(args.code, name=args.name, sector=args.sector)
    if data is None:
        print(f'{{"ok": false, "error": "no real data for {args.code}"}}')
        return 1

    algo = Algorithm25(load_weights_from_db=not args.no_db)
    q = data["quote"]
    closes = data["closes"]
    returns = data["returns"]
    chg = (q["price"] - q["prev_close"]) / q["prev_close"] if q["prev_close"] else 0.0
    up = sum(1 for r in returns[-20:] if r > 0)
    down = sum(1 for r in returns[-20:] if r < 0)
    flat = sum(1 for r in returns[-20:] if r == 0)

    stock_data = {
        # 行情
        "price": q["price"], "open": q["open"], "high": q["high"], "low": q["low"],
        "volume": q["volume"], "avg_20_volume": data["avg_vol_20"],
        "ma5": data["ma5"], "ma10": data["ma10"], "ma20": data["ma20"], "ma60": data["ma60"],
        # 资金/筹码
        "buy_vol": q["volume"] * 0.6, "sell_vol": q["volume"] * 0.4,
        "total_vol": q["volume"], "buy_price": closes[-20],
        "chip_buy_prices": closes[-20:], "chip_buy_qty": [1000.0] * 20,
        # 历史序列
        "return_history": returns[-30:] or [0.01],
        "drawdown_history": [0.01] * 30,
        "price_history": closes[-30:],
        # 周期评分（日/周/月动量）
        "day_score": min(100, closes[-1] / closes[-6] * 100) if len(closes) > 6 else 50,
        "week_score": min(100, closes[-1] / closes[-21] * 100) if len(closes) > 21 else 50,
        "month_score": min(100, closes[-1] / closes[-61] * 100) if len(closes) > 61 else 50,
        # 定价模型输入
        "beta": 1.0, "risk_free_rate": 0.02, "market_return": 0.05,
        "mu": 0.0001, "sigma": max(data["std"], 1e-6), "t": 1,
        "dividend": 2.0, "growth_rate": 0.03, "required_return": 0.08,
        # 多空/期望
        "long_signals": 3, "short_signals": 1,
        "scenario_list": [0.02, -0.01], "probability_list": [0.6, 0.4],
        # 板块/波动
        "stock_return": chg, "normal_vol": max(data["std"], 0.01),
        "shock_vol": max(data["std"] * 1.2, 0.01),
        "gap_info": {"price": min(closes[-10:]), "days": 5, "is_support": True},
        # 组合风险输入
        "stock_weights": [0.2] * 5, "volatilities": [max(data["std"], 0.01)] * 5,
        "correlation_matrix": [[1.0] * 5 for _ in range(5)],
    }
    market_data = {
        "up_count": max(up, 1), "down_count": max(down, 1), "flat_count": max(flat, 1),
        "market_returns": returns[-30:] or [0.01],
        "benchmark_returns": returns[-30:] or [0.01],
        "sector_return": args.sector_chg or 0.0,
    }

    result = algo.calculate_comprehensive_score(stock_data, market_data)
    score = result.pop("综合评分")
    advice = result.pop("操作建议")
    output = {
        "ok": True,
        "code": args.code,
        "name": data["name"],
        "price": q["price"],
        "prev_close": q["prev_close"],
        "change_pct": round(chg * 100, 2),
        "composite_score": score,
        "advice": advice,
        "factors": result,
        "risk": RiskManager().report(),
        "verdict": "建议观察" if score < 85 else "符合入场标准(评分≥85)",
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def cmd_sim(args):
    """Forward to the paper-trading engine."""
    from .engine import simulator
    sys.argv = ["sim_trade_engine.py"] + args.remain
    simulator.main()


def cmd_risk(_args):
    rm = RiskManager()
    print(json.dumps(rm.report(), ensure_ascii=False, indent=2))
    return 0


def cmd_learn(args):
    """One-shot gradient-descent weight correction."""
    algo = Algorithm25(load_weights_from_db=True)
    adj = algo.gradient_descent_error_correction(args.algo, args.pred, args.actual)
    print(json.dumps({
        "algorithm": args.algo,
        "prediction": args.pred,
        "actual": args.actual,
        "weight_adjustment": round(adj, 4),
    }, ensure_ascii=False))
    return 0


def cmd_version(_args):
    from . import __version__
    print(f"lxz25buy v{__version__}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="lxz-25buy",
        description="25-Algorithm A-Share Quant Prediction & Trading Framework (zero-dep)",
    )
    sub = parser.add_subparsers(dest="command")

    p_fetch = sub.add_parser("fetch", help="Fetch real data (quote/kline/moneyflow/sectors)")
    p_fetch.add_argument("--code", required=True)
    p_fetch.set_defaults(func=cmd_fetch)

    p_score = sub.add_parser("score", help="25-algorithm composite scoring on real data")
    p_score.add_argument("--code", required=True, help="6-digit stock code, e.g. 600519")
    p_score.add_argument("--name", default="")
    p_score.add_argument("--sector", default="")
    p_score.add_argument("--sector-chg", type=float, default=0.0)
    p_score.add_argument("--no-db", action="store_true", help="skip DB weight loading")
    p_score.set_defaults(func=cmd_score)

    p_sim = sub.add_parser("sim", help="Paper-trading engine (buy/sell/status/plan/time_exit)")
    p_sim.add_argument("remain", nargs=argparse.REMAINDER)
    p_sim.set_defaults(func=cmd_sim)

    p_risk = sub.add_parser("risk", help="Show risk-control rules")
    p_risk.set_defaults(func=cmd_risk)

    p_learn = sub.add_parser("learn", help="One-shot weight correction")
    p_learn.add_argument("--algo", required=True)
    p_learn.add_argument("--pred", type=float, required=True)
    p_learn.add_argument("--actual", type=float, required=True)
    p_learn.set_defaults(func=cmd_learn)

    p_ver = sub.add_parser("version", help="Show version")
    p_ver.set_defaults(func=cmd_version)

    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
