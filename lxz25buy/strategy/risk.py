#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lxz25buy.strategy.risk — Risk control rules (A股铁律, battle-tested)
===================================================================
Position limits (permanent rules, never negotiate):
    - Total position  <= 60% of capital   (永远不满仓)
    - Single stock    <= 20% of capital
    - Same sector     <= 40% of capital
    - Main board only: 00 / 60 prefixes (沪深主板)
    - NO ChiNext(30x), STAR(68x), BSE(8x/4x), ST stocks
    - Max drawdown of account >= 5% -> forced full liquidation
    - Stop-loss per position <= 5% (or -8% hard rule in extreme cases)

Entry gate (score-based, all must pass):
    score >= 85 AND policy/news tailwind AND main-capital inflow
    AND sentiment warming AND stop-loss <= 5%
"""


class RiskManager:
    """Deterministic risk rules — every method is pure & unit-testable."""

    MAIN_BOARD_PREFIXES = ("60", "00")

    def __init__(self, total_capital=200000.0):
        self.total_capital = float(total_capital)

    # ---- Board / stock filters -------------------------------------------
    @staticmethod
    def is_main_board(code):
        code = str(code).strip().zfill(6)
        return code.startswith(("60", "00"))

    @staticmethod
    def is_st(name):
        return "ST" in str(name).upper()

    def check_board(self, code, name=""):
        """Full eligibility check: main board + not ST. Returns (ok, reason)."""
        if not self.is_main_board(code):
            return False, f"{code} 非沪深主板(需00/60开头)"
        if name and self.is_st(name):
            return False, f"{name} 为ST股，禁止交易"
        return True, "ok"

    # ---- Position sizing -------------------------------------------------
    def max_total_position(self):
        return self.total_capital * 0.60

    def max_single_position(self):
        return self.total_capital * 0.20

    def max_sector_position(self):
        return self.total_capital * 0.40

    def suggest_position_pct(self, score, sector_risk=1.0):
        """Score -> suggested position % (of capital). Conservative by design.

        score >= 90: up to 20% (single-stock cap)
        score 85-90: 10-15%
        score < 85 : 0 (no entry)
        """
        if score >= 90:
            return round(min(0.20, 0.20 * sector_risk), 4)
        if score >= 85:
            return round(min(0.15, 0.12 * sector_risk), 4)
        return 0.0

    # ---- Entry gate ------------------------------------------------------
    def check_entry(self, score, stop_loss_pct, news_ok=False,
                    main_flow_ok=False, sentiment_ok=False):
        """All-or-nothing entry gate. Returns (allowed, reasons[]).

        Entry requires: score>=85 AND policy tailwind AND capital inflow
        AND sentiment warming AND stop-loss within limits.
        """
        reasons = []
        if score < 85:
            reasons.append(f"综合评分不足: {score} < 85")
        if stop_loss_pct is None or stop_loss_pct > 5.0:
            reasons.append(f"止损过宽: {stop_loss_pct}% > 5%")
        if not news_ok:
            reasons.append("无政策/新闻利好")
        if not main_flow_ok:
            reasons.append("主力资金未净流入")
        if not sentiment_ok:
            reasons.append("情绪未发酵")
        return (not reasons, reasons)

    # ---- Drawdown control ------------------------------------------------
    @staticmethod
    def forced_liquidation(account_return_pct):
        """Account drawdown >= 5% -> forced full liquidation."""
        return account_return_pct <= -5.0

    # ---- Stop loss / take profit ----------------------------------------
    @staticmethod
    def stop_loss_price(entry_price, pct=0.05):
        return round(entry_price * (1 - pct), 2)

    @staticmethod
    def take_profit_price(entry_price, pct=0.10):
        return round(entry_price * (1 + pct), 2)

    @staticmethod
    def position_value(capital, pct):
        return round(capital * pct, 2)

    def report(self):
        return {
            "total_capital": self.total_capital,
            "max_total_position": self.max_total_position(),
            "max_single_position": self.max_single_position(),
            "max_sector_position": self.max_sector_position(),
            "rules": [
                "总仓位 ≤ 60%",
                "单票 ≤ 20%",
                "同板块 ≤ 40%",
                "只做沪深主板(00/60)",
                "止损 ≤ 5%",
                "回撤 5% 无条件清仓",
                "永远不满仓",
            ],
        }
