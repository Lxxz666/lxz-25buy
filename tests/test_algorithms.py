#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the 25-algorithm core engine (no network, no DB)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Prevent DB access in tests
os.environ["A_STOCK_DB"] = ":memory:"

from lxz25buy.core.algorithms import Algorithm25, ALGORITHM_IDS  # noqa: E402


def _sample_stock():
    return {
        "price": 108, "ma5": 106, "ma10": 103, "ma20": 100, "ma60": 95,
        "buy_vol": 80000, "sell_vol": 40000, "total_vol": 150000,
        "volume": 180000, "avg_20_volume": 120000,
        "buy_price": 100,
        "return_history": [0.02, 0.01, 0.015, 0.005, 0.02, 0.01, 0.03, 0.01, 0.02, 0.015],
        "drawdown_history": [0.01, 0.005, 0.008, 0.003, 0.01, 0.006, 0.012, 0.004, 0.009, 0.007],
        "price_history": [100, 101, 102, 101.5, 103, 104, 105, 106, 107, 108],
        "day_score": 82, "week_score": 85, "month_score": 78,
        "chip_buy_prices": [100, 102, 104, 103, 105], "chip_buy_qty": [100, 200, 150, 180, 160],
        "beta": 1.05, "risk_free_rate": 0.02, "market_return": 0.10,
        "mu": 0.002, "sigma": 0.02, "t": 3,
        "dividend": 2.0, "growth_rate": 0.06, "required_return": 0.10,
        "long_signals": 7, "short_signals": 3,
        "scenario_list": [0.08, 0.03, -0.03], "probability_list": [0.4, 0.4, 0.2],
        "stock_return": 0.02, "normal_vol": 0.02, "shock_vol": 0.03,
        "gap_info": {"price": 102, "days": 5, "is_support": True},
        "stock_weights": [1.0], "volatilities": [0.02], "correlation_matrix": [[1.0]],
    }


def _sample_market():
    return {
        "up_count": 3200, "down_count": 1700, "flat_count": 250,
        "market_returns": [0.01, 0.008, 0.012, 0.005, 0.01, 0.009, 0.015, 0.007, 0.011, 0.008],
        "benchmark_returns": [0.009, 0.007, 0.011, 0.004, 0.009, 0.008, 0.014, 0.006, 0.010, 0.007],
        "sector_return": 0.015,
    }


class TestRegistration(unittest.TestCase):
    def test_25_algorithms_registered(self):
        self.assertEqual(len(ALGORITHM_IDS), 25)
        for aid in ["S-001", "S-002", "R-001", "R-002", "R-003", "R-004",
                    "P-001", "P-002", "P-003", "P-004", "P-005", "P-006", "P-007",
                    "V-001", "V-002", "V-003", "V-004", "V-005", "V-006",
                    "V-007", "V-008", "V-009", "O-001", "E-001", "E-002"]:
            self.assertIn(aid, ALGORITHM_IDS, f"missing {aid}")


class TestCompositeScore(unittest.TestCase):
    def setUp(self):
        self.algo = Algorithm25(load_weights_from_db=False)

    def test_composite_score_runs_and_in_range(self):
        result = self.algo.calculate_comprehensive_score(_sample_stock(), _sample_market())
        self.assertIn("综合评分", result)
        self.assertIn("操作建议", result)
        score = result["综合评分"]
        self.assertTrue(0 <= score <= 100, f"score out of range: {score}")
        factor_keys = [k for k in result if k not in ("综合评分", "操作建议")]
        # 23 factors participate in scoring (E-001/E-002 are engines, weight 0)
        self.assertEqual(len(factor_keys), 23, f"factors: {factor_keys}")
        for k, v in result.items():
            if k not in ("综合评分", "操作建议"):
                self.assertTrue(0 <= v <= 100, f"{k} = {v} out of range")

    def test_get_factor_scores_excludes_composite(self):
        result = self.algo.get_factor_scores(_sample_stock(), _sample_market())
        self.assertNotIn("综合评分", result)
        self.assertNotIn("操作建议", result)

    def test_all_factor_edges_return_neutral_50(self):
        """Empty/edge inputs must return neutral 50.0, never crash/NaN."""
        a = self.algo
        self.assertEqual(a.factor_compound_interest([], []), 50.0)
        self.assertEqual(a.factor_portfolio_risk([], [], []), 50.0)
        self.assertEqual(a.factor_info_entropy(0, 0, 0), 50.0)
        self.assertEqual(a.factor_autocorrelation([]), 50.0)
        self.assertEqual(a.factor_volatility_clustering([]), 50.0)
        self.assertEqual(a.factor_stop_loss_profit(0, 100), 50.0)
        self.assertEqual(a.factor_capital_momentum(0, 0, 0), 50.0)
        self.assertEqual(a.factor_volume_potential(100, 0), 50.0)
        self.assertEqual(a.factor_chip_center([], [], 100), 50.0)
        self.assertEqual(a.factor_beta([], []), 50.0)
        self.assertEqual(a.factor_sector_linkage(0.01, 0), 50.0)
        self.assertEqual(a.factor_variance_risk([]), 50.0)
        self.assertEqual(a.factor_ema_inflection([1, 2]), 50.0)
        self.assertEqual(a.factor_long_short_balance(0, 0), 50.0)
        self.assertEqual(a.factor_math_expectation([], []), 50.0)

    def test_factor_value_semantics(self):
        a = self.algo
        # 多头排列 → 高分
        self.assertGreaterEqual(a.factor_ma_system(10, 9.5, 9, 8.5, 8), 80)
        # 资金净流入 → >50
        self.assertGreater(a.factor_capital_momentum(6000, 4000, 10000), 50)
        # 市场一边倒有序 → 高信息熵分
        self.assertGreater(a.factor_info_entropy(100, 0, 0), 90)
        # 强动量 → 高自相关分
        self.assertGreater(a.factor_autocorrelation([1, 2, 3, 4, 5, 6]), 50)


class TestSelfLearning(unittest.TestCase):
    def setUp(self):
        self.algo = Algorithm25(load_weights_from_db=False)

    def test_gradient_descent_strict_hit(self):
        r = self.algo.gradient_descent_error_correction("P-001", 1.5, 0.8)
        self.assertTrue(r["direction_ok"])
        self.assertTrue(r["strict_ok"])       # 方向对 + 误差0.7% ≤ 1.0%
        self.assertGreater(r["adjustment"], 0)

    def test_gradient_descent_misjudge_2x_penalty(self):
        """Direction-wrong predictions get 2x penalty (misjudgment rule)."""
        r = self.algo.gradient_descent_error_correction("P-001", 2.0, -1.0)
        self.assertFalse(r["direction_ok"])
        self.assertLess(r["adjustment"], 0)
        # |error|=3.0 → -(0.07 × (1+3.0)) = -0.28
        self.assertLessEqual(r["adjustment"], -0.25)

    def test_ridge_regression(self):
        coefs = self.algo.multi_dimensional_factor_regression(
            [[1.0, 2.0], [2.0, 3.0], [3.0, 4.0], [4.0, 5.0], [5.0, 6.0]],
            [1.0, 2.0, 3.0, 4.0, 5.0])
        self.assertEqual(len(coefs), 2)
        self.assertTrue(all(isinstance(c, float) for c in coefs))


if __name__ == "__main__":
    unittest.main()
