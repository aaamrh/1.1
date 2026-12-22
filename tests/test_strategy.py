import unittest
import numpy as np
from strategy import (
    V1_0_CONFIG,
    evaluate_period,
    generate_execution_plan,
    load_dataset_20yr,
    run_backtest,
)


class TestV10Strategy(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.df_rets = load_dataset_20yr()
        cls.bt = run_backtest(cls.df_rets, V1_0_CONFIG)

    def test_portfolio_constraints_invariants(self) -> None:
        active_w = self.bt.weights_history[self.bt.weights_history.sum(axis=1) > 0.0]
        self.assertGreater(len(active_w), 4000)

        # 每日各品种权重非负且总权重恒等于 1.0
        self.assertTrue(np.all(active_w.values >= -1e-9))
        row_sums = active_w.sum(axis=1).values
        np.testing.assert_allclose(row_sums, 1.0, atol=1e-6)

        # 每次调仓成交当日，红利低波底仓与顺势品种合计目标占比不超过 70%，债券防守持仓不低于 30%
        rebal_w = self.bt.weights_history[self.bt.turnovers > 0.0]
        self.assertGreater(len(rebal_w), 30)
        rebal_risk_sum = (rebal_w["512890"] + rebal_w["159915"] + rebal_w["518880"]).values
        self.assertTrue(np.all(rebal_risk_sum <= V1_0_CONFIG.max_total_risk_weight + 1e-6))
        self.assertTrue(np.all(rebal_w["511220"].values >= 1.0 - V1_0_CONFIG.max_total_risk_weight - 1e-6))

        # 创业板与黄金绝不同时持有
        both_held = (active_w["159915"] > 1e-6) & (active_w["518880"] > 1e-6)
        self.assertEqual(int(both_held.sum()), 0)

    def test_12yr_and_20yr_performance_targets(self) -> None:
        m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "2015-2026")
        self.assertGreaterEqual(m12.cagr, 0.10)
        self.assertGreaterEqual(m12.max_drawdown, -0.11)
        self.assertGreaterEqual(m12.rolling_1y_win_rate, 0.85)

        m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "2007-2026")
        self.assertGreaterEqual(m20.cagr, 0.10)
        self.assertGreaterEqual(m20.max_drawdown, -0.15)

    def test_execution_plan_lot_sizing(self) -> None:
        capital = 100000.0
        plan = generate_execution_plan(self.bt, capital=capital)
        total_w = sum(line.target_weight for line in plan.lines)
        self.assertAlmostEqual(total_w, 1.0, places=6)

        total_spent = sum(line.estimated_amount for line in plan.lines)
        self.assertLessEqual(total_spent, capital)
        for line in plan.lines:
            self.assertEqual(line.suggested_shares % 100, 0)
            self.assertEqual(line.suggested_shares, line.suggested_lots * 100)


if __name__ == "__main__":
    unittest.main()
