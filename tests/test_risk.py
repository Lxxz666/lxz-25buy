#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for risk control rules."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lxz25buy.strategy.risk import RiskManager  # noqa: E402


class TestBoardFilter(unittest.TestCase):
    def test_main_board(self):
        self.assertTrue(RiskManager.is_main_board("600519"))
        self.assertTrue(RiskManager.is_main_board("000333"))
        self.assertTrue(RiskManager.is_main_board(600519))
        self.assertFalse(RiskManager.is_main_board("300750"))   # 创业板
        self.assertFalse(RiskManager.is_main_board("688981"))   # 科创板
        self.assertFalse(RiskManager.is_main_board("830799"))   # 北交所

    def test_st_filter(self):
        self.assertTrue(RiskManager.is_st("ST金刚"))
        self.assertTrue(RiskManager.is_st("*ST海航"))
        self.assertFalse(RiskManager.is_st("贵州茅台"))

    def test_check_board(self):
        rm = RiskManager()
        ok, _ = rm.check_board("600519", "贵州茅台")
        self.assertTrue(ok)
        ok, reason = rm.check_board("300750", "宁德时代")
        self.assertFalse(ok)
        self.assertIn("主板", reason)
        ok, reason = rm.check_board("600001", "ST某某")
        self.assertFalse(ok)
        self.assertIn("ST", reason)


class TestPositionLimits(unittest.TestCase):
    def setUp(self):
        self.rm = RiskManager(200000)

    def test_limits(self):
        self.assertEqual(self.rm.max_total_position(), 120000)
        self.assertEqual(self.rm.max_single_position(), 40000)
        self.assertEqual(self.rm.max_sector_position(), 80000)

    def test_position_sizing(self):
        self.assertEqual(self.rm.suggest_position_pct(92), 0.20)
        self.assertEqual(self.rm.suggest_position_pct(86), 0.12)
        self.assertEqual(self.rm.suggest_position_pct(70), 0.0)

    def test_position_value(self):
        self.assertEqual(self.rm.position_value(200000, 0.2), 40000.0)


class TestEntryGate(unittest.TestCase):
    def setUp(self):
        self.rm = RiskManager(200000)

    def test_all_pass(self):
        ok, reasons = self.rm.check_entry(90, 3.0, news_ok=True,
                                          main_flow_ok=True, sentiment_ok=True)
        self.assertTrue(ok)
        self.assertEqual(reasons, [])

    def test_score_below_85_rejected(self):
        ok, reasons = self.rm.check_entry(80, 3.0, news_ok=True,
                                          main_flow_ok=True, sentiment_ok=True)
        self.assertFalse(ok)
        self.assertTrue(any("85" in r for r in reasons))

    def test_stop_loss_too_wide_rejected(self):
        ok, reasons = self.rm.check_entry(90, 8.0, news_ok=True,
                                          main_flow_ok=True, sentiment_ok=True)
        self.assertFalse(ok)
        self.assertTrue(any("止损" in r for r in reasons))

    def test_missing_news_rejected(self):
        ok, reasons = self.rm.check_entry(90, 3.0, news_ok=False,
                                          main_flow_ok=True, sentiment_ok=True)
        self.assertFalse(ok)
        self.assertTrue(any("新闻" in r for r in reasons))


class TestDrawdownControl(unittest.TestCase):
    def test_forced_liquidation(self):
        self.assertTrue(RiskManager.forced_liquidation(-5.1))
        self.assertTrue(RiskManager.forced_liquidation(-8.0))
        self.assertFalse(RiskManager.forced_liquidation(-3.0))
        self.assertFalse(RiskManager.forced_liquidation(2.0))

    def test_stop_take_prices(self):
        self.assertEqual(RiskManager.stop_loss_price(10.0, 0.05), 9.5)
        self.assertEqual(RiskManager.take_profit_price(10.0, 0.10), 11.0)


if __name__ == "__main__":
    unittest.main()
