import json
import os
import tempfile
import threading
import unittest
import urllib.request
import numpy as np
from strategy import (
    V1_0_CONFIG,
    build_rebalance_order,
    evaluate_period,
    generate_execution_plan,
    load_dataset_20yr,
    load_portfolio,
    run_backtest,
    save_portfolio,
)
from strategy.webapp import StrategyWebContext, create_http_server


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

    def test_rebalance_order_branches_and_cash_safety(self) -> None:
        # 1) 首次建仓分支
        init_order = build_rebalance_order(self.bt, holdings={}, available_cash=100000.0)
        self.assertEqual(init_order.status, "INITIAL_BUILD")
        self.assertEqual(len(init_order.sells), 0)
        self.assertGreater(len(init_order.buys), 0)
        self.assertGreaterEqual(init_order.projected_cash, 0.0)

        # 2) 按目标建仓后无新增大额现金 -> 免除交易分支
        hold_order = build_rebalance_order(
            self.bt,
            holdings=init_order.projected_holdings,
            available_cash=init_order.projected_cash,
        )
        self.assertEqual(hold_order.status, "HOLD_NO_ACTION")
        self.assertEqual(len(hold_order.sells), 0)
        self.assertEqual(len(hold_order.buys), 0)

        # 3) 月末转入 6000 元新工资 -> 原有持仓无需卖出，仅用现金补充买入分支
        topup_order = build_rebalance_order(
            self.bt,
            holdings=init_order.projected_holdings,
            available_cash=init_order.projected_cash + 6000.0,
        )
        self.assertEqual(topup_order.status, "CASH_TOPUP_ONLY")
        self.assertEqual(len(topup_order.sells), 0)
        self.assertGreater(len(topup_order.buys), 0)
        self.assertLessEqual(
            sum(b.estimated_amount for b in topup_order.buys),
            init_order.projected_cash + 6000.0,
        )

        # 4) 模拟同时持有两只顺势品种或超配淘汰品种 -> 触发先卖后买完整调整且现金恒够买
        skewed_holdings = {"512890": 2000, "159915": 15000, "518880": 5000, "511220": 1000}
        reb_order = build_rebalance_order(self.bt, holdings=skewed_holdings, available_cash=500.0)
        self.assertEqual(reb_order.status, "REBALANCE")
        self.assertGreater(len(reb_order.sells), 0)
        sell_proceeds = sum(s.estimated_amount for s in reb_order.sells)
        buy_cost = sum(b.estimated_amount for b in reb_order.buys)
        self.assertLessEqual(buy_cost, 500.0 + sell_proceeds)
        self.assertGreaterEqual(reb_order.projected_cash, 0.0)

    def test_portfolio_persistence_and_web_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p_file = os.path.join(tmpdir, "portfolio.json")
            s0 = load_portfolio(V1_0_CONFIG, p_file)
            self.assertEqual(s0.available_cash, 0.0)
            self.assertEqual(sum(s0.holdings.values()), 0)

            save_portfolio(V1_0_CONFIG, {"512890": 1200, "511220": 800}, 1500.5, p_file)
            s1 = load_portfolio(V1_0_CONFIG, p_file)
            self.assertEqual(s1.holdings["512890"], 1200)
            self.assertEqual(s1.holdings["511220"], 800)
            self.assertAlmostEqual(s1.available_cash, 1500.5, places=2)

            ctx = StrategyWebContext(version="v1.0", portfolio_path=p_file)
            server = create_http_server("127.0.0.1", 0, ctx)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp_html:
                html_text = resp_html.read().decode("utf-8")
                self.assertIn("A股场内ETF策略月度操作台", html_text)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state") as resp_state:
                st_data = json.loads(resp_state.read().decode("utf-8"))
                self.assertEqual(st_data["portfolio"]["holdings"]["512890"], 1200)

            req_plan = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/plan",
                data=json.dumps({"holdings": {}, "available_cash": 50000.0}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_plan) as resp_plan:
                pl_data = json.loads(resp_plan.read().decode("utf-8"))
                self.assertEqual(pl_data["status"], "INITIAL_BUILD")

            req_save = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/save",
                data=json.dumps(
                    {"holdings": pl_data["projected_holdings"], "available_cash": pl_data["projected_cash"]}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_save) as resp_save:
                sv_data = json.loads(resp_save.read().decode("utf-8"))
                self.assertGreater(sum(sv_data["holdings"].values()), 0)

            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
