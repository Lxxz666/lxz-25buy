#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Quickstart: 25-algorithm composite scoring on REAL market data.

Run:  python examples/quickstart.py [600519] [000333] ...
Zero dependencies required. Internet needed for live data.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("A_STOCK_DB", os.path.join(os.path.expanduser("~"), "a-stock-trading-v1.1.db"))

from lxz25buy.cli import cmd_score  # noqa: E402
from lxz25buy.strategy.risk import RiskManager  # noqa: E402


class Args:
    def __init__(self, code, name="", sector=""):
        self.code = code
        self.name = name
        self.sector = sector
        self.sector_chg = 0.0
        self.no_db = True  # quickstart: don't touch local learning DB


def main():
    codes = sys.argv[1:] or ["600519", "000333"]
    print("=" * 62)
    print(" lxz25buy quickstart — 25算法真实数据综合评分")
    print("=" * 62)
    for code in codes:
        code = code.split(".")[-1]
        print(f"\n>>> 评分 {code}")
        cmd_score(Args(code))
    print("\n>>> 风控规则")
    print(json.dumps(RiskManager().report(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
