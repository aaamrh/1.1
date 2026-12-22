import json
import os
import subprocess
import tempfile
import threading
import unittest
import urllib.request
import numpy as np
from strategy import (
    V1_0_CONFIG,
    build_account_profit_curve,
    build_benchmark_12y_curve,
    build_profit_calendar,
    build_rebalance_order,
    compute_unitized_return_pct,
    evaluate_account_dividends,
    evaluate_period,
    fetch_live_quotes,
    generate_execution_plan,
    load_all_etf_dividend_events,
    load_dataset_20yr,
    load_portfolio,
    record_dividend_into_portfolio,
    run_backtest,
    save_portfolio,
    sync_portfolio_to_git,
)
from strategy.portfolio import list_all_specs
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

    def test_live_quotes_and_pnl_accounting(self) -> None:
        specs = list_all_specs(V1_0_CONFIG)
        quotes = fetch_live_quotes(specs)
        self.assertEqual(len(quotes), 4)
        for s in specs:
            self.assertIn(s.code, quotes)
            self.assertGreater(quotes[s.code].price, 0.0)
            self.assertGreater(quotes[s.code].prev_close, 0.0)

        with tempfile.TemporaryDirectory() as tmpdir:
            p_file = os.path.join(tmpdir, "portfolio.json")
            init_order = build_rebalance_order(
                self.bt,
                holdings={},
                available_cash=0.0,
                added_capital=100000.0,
                quotes=quotes,
            )
            self.assertEqual(init_order.status, "INITIAL_BUILD")
            self.assertAlmostEqual(init_order.pnl.total_pnl, 0.0, places=2)
            self.assertAlmostEqual(init_order.projected_net_invested, 100000.0, places=2)

            exec_prices = {c: q.price for c, q in quotes.items()}
            saved = save_portfolio(
                V1_0_CONFIG,
                holdings=init_order.projected_holdings,
                available_cash=init_order.projected_cash,
                path=p_file,
                net_invested_capital=init_order.projected_net_invested,
                execution_prices=exec_prices,
                record_snapshot=True,
            )
            self.assertEqual(len(saved.history), 1)
            self.assertAlmostEqual(saved.net_invested_capital, 100000.0, places=2)

            # 测试单只品种成本单价校准覆盖
            saved_adj = save_portfolio(
                V1_0_CONFIG,
                holdings=saved.holdings,
                available_cash=saved.available_cash,
                path=p_file,
                cost_prices_override={"512890": 1.255},
                record_snapshot=False,
            )
            self.assertAlmostEqual(saved_adj.cost_prices["512890"], 1.255, places=4)

            # 月末新转入 6000 元工资时，累计净盈亏不应将新转入工资误算为投资收益
            before_topup = build_rebalance_order(
                self.bt,
                holdings=saved.holdings,
                available_cash=saved.available_cash,
                added_capital=0.0,
                saved_state=saved,
                quotes=quotes,
            )
            with_salary = build_rebalance_order(
                self.bt,
                holdings=saved.holdings,
                available_cash=saved.available_cash,
                added_capital=6000.0,
                saved_state=saved,
                quotes=quotes,
            )
            self.assertEqual(before_topup.status, "HOLD_NO_ACTION")
            self.assertEqual(with_salary.status, "CASH_TOPUP_ONLY")
            self.assertAlmostEqual(before_topup.pnl.total_pnl, with_salary.pnl.total_pnl, places=2)
            self.assertAlmostEqual(with_salary.projected_net_invested, 106000.0, places=2)

            # 模拟同时持有两只顺势品种 -> 触发先卖后买完整调整且现金恒够买
            skewed_holdings = {"512890": 2000, "159915": 15000, "518880": 5000, "511220": 1000}
            reb_order = build_rebalance_order(
                self.bt,
                holdings=skewed_holdings,
                available_cash=500.0,
                quotes=quotes,
            )
            self.assertEqual(reb_order.status, "REBALANCE")
            self.assertGreater(len(reb_order.sells), 0)
            sell_proceeds = sum(s.estimated_amount for s in reb_order.sells)
            buy_cost = sum(b.estimated_amount for b in reb_order.buys)
            self.assertLessEqual(buy_cost, 500.0 + sell_proceeds)
            self.assertGreaterEqual(reb_order.projected_cash, 0.0)

    def test_web_api_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p_file = os.path.join(tmpdir, "portfolio.json")
            ctx = StrategyWebContext(version="v1.0", portfolio_path=p_file, use_live_quotes=True)
            server = create_http_server("127.0.0.1", 0, ctx)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp_html:
                html_text = resp_html.read().decode("utf-8")
                self.assertIn("<title>10%</title>", html_text)
                self.assertIn('10<span class="accent">%</span>', html_text)
                self.assertIn("1分钟自动刷新", html_text)

            for mod_path in (
                "/static/app.js",
                "/static/components/KpiBoard.js",
                "/static/components/PuppyEye.js",
                "/static/components/PullLamp.js",
                "/static/components/ProfitChart.js",
                "/static/components/HudBar.js",
                "/static/styles/components.css",
            ):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{mod_path}") as resp_mod:
                    self.assertEqual(resp_mod.status, 200)
                    self.assertGreater(len(resp_mod.read()), 100)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state") as resp_state:
                st_data = json.loads(resp_state.read().decode("utf-8"))
                self.assertEqual(len(st_data["quotes"]), 4)
                self.assertIn("account_curve", st_data)
                self.assertIn("benchmark_curve", st_data)
                self.assertGreater(len(st_data["benchmark_curve"]["points"]), 100)

            req_quotes = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/quotes",
                data=json.dumps({"holdings": {}, "available_cash": 0.0, "added_capital": 50000.0}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_quotes) as resp_quotes:
                q_data = json.loads(resp_quotes.read().decode("utf-8"))
                self.assertEqual(q_data["order"]["status"], "INITIAL_BUILD")

            req_save = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/save",
                data=json.dumps(
                    {
                        "holdings": q_data["order"]["projected_holdings"],
                        "available_cash": q_data["order"]["projected_cash"],
                        "net_invested_capital": q_data["order"]["projected_net_invested"],
                        "record_snapshot": True,
                        "push_git": False,
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_save) as resp_save:
                sv_resp = json.loads(resp_save.read().decode("utf-8"))
                sv_data = sv_resp["portfolio"]
                self.assertEqual(len(sv_data["history"]), 1)
                self.assertAlmostEqual(sv_data["net_invested_capital"], 50000.0, places=2)

            server.shutdown()
            server.server_close()

    def test_git_sync_portfolio_across_machines(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            remote_dir = os.path.join(tmpdir, "remote.git")
            machine_a = os.path.join(tmpdir, "machine_a")
            machine_b = os.path.join(tmpdir, "machine_b")

            subprocess.run(["git", "init", "--bare", remote_dir], check=True, capture_output=True)
            subprocess.run(["git", "clone", remote_dir, machine_a], check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "TestUser"], cwd=machine_a, check=True, capture_output=True)
            subprocess.run(
                ["git", "config", "user.email", "test@example.com"], cwd=machine_a, check=True, capture_output=True
            )

            p_a = os.path.join(machine_a, "portfolio.json")
            save_portfolio(
                V1_0_CONFIG,
                holdings={"512890": 12200, "511220": 8400},
                available_cash=61.0,
                path=p_a,
                net_invested_capital=100000.0,
                execution_prices={"512890": 1.228, "159915": 2.34, "518880": 7.43, "511220": 10.108},
                record_snapshot=True,
            )
            sync_res = sync_portfolio_to_git(p_a)
            self.assertTrue(sync_res.synced, msg=sync_res.message)

            # 模拟换到另一台电脑克隆拉取仓库，直接读取到一模一样的持仓与盈亏历史
            subprocess.run(["git", "clone", remote_dir, machine_b], check=True, capture_output=True)
            loaded_b = load_portfolio(V1_0_CONFIG, os.path.join(machine_b, "portfolio.json"))
            self.assertEqual(loaded_b.holdings["512890"], 12200)
            self.assertEqual(loaded_b.holdings["511220"], 8400)
            self.assertAlmostEqual(loaded_b.available_cash, 61.0, places=2)
            self.assertAlmostEqual(loaded_b.net_invested_capital, 100000.0, places=2)
            self.assertEqual(len(loaded_b.history), 1)
            self.assertEqual(loaded_b.history[0].holdings["512890"], 12200)
            self.assertIn("买入 512890", loaded_b.history[0].trade_summary)
            self.assertIn("买入 511220", loaded_b.history[0].trade_summary)

    def test_profit_curve_fee_and_cost_override_invariance(self) -> None:
        specs = list_all_specs(V1_0_CONFIG)
        quotes = fetch_live_quotes(specs)
        exec_prices = {c: q.price for c, q in quotes.items()}

        with tempfile.TemporaryDirectory() as tmpdir:
            p_file = os.path.join(tmpdir, "portfolio.json")
            holdings = {"512890": 1200, "159915": 0, "518880": 0, "511220": 800}
            market_val = sum(holdings[c] * exec_prices[c] for c in holdings)
            # 模拟投入 10000 元本金，买入成交后券商扣除了 3.50 元交易手续费（剩余现金减少 3.50 元）
            fee = 3.50
            rem_cash = round(10000.0 - market_val - fee, 2)
            state_init = save_portfolio(
                V1_0_CONFIG,
                holdings=holdings,
                available_cash=rem_cash,
                path=p_file,
                net_invested_capital=10000.0,
                execution_prices=exec_prices,
                record_snapshot=True,
            )

            curve_before = build_account_profit_curve(V1_0_CONFIG, state_init, quotes)
            self.assertTrue(curve_before["has_data"])
            last_pt = curve_before["points"][-1]
            self.assertAlmostEqual(last_pt["pnl"], -fee, places=1)

            # 修改单只 ETF 的成本单价不应改变账户总净收益曲线
            state_cost_edited = save_portfolio(
                V1_0_CONFIG,
                holdings=holdings,
                available_cash=rem_cash,
                path=p_file,
                cost_prices_override={"512890": exec_prices["512890"] * 1.15},
                record_snapshot=False,
            )
            curve_after_cost = build_account_profit_curve(V1_0_CONFIG, state_cost_edited, quotes)
            self.assertAlmostEqual(
                curve_before["points"][-1]["pnl"],
                curve_after_cost["points"][-1]["pnl"],
                places=2,
            )

            # 新转入 5000 元工资后，总资产与累计投入本金同步增加 5000 元，净收益曲线不产生异常跳涨
            state_topup = save_portfolio(
                V1_0_CONFIG,
                holdings=holdings,
                available_cash=rem_cash + 5000.0,
                path=p_file,
                net_invested_capital=15000.0,
                execution_prices=exec_prices,
                record_snapshot=True,
            )
            curve_topup = build_account_profit_curve(V1_0_CONFIG, state_topup, quotes)
            self.assertAlmostEqual(
                curve_before["points"][-1]["pnl"],
                curve_topup["points"][-1]["pnl"],
                places=2,
            )

            bench = build_benchmark_12y_curve(self.bt, base_capital=10000.0)
            self.assertTrue(bench["has_data"])
            self.assertGreater(bench["points"][-1]["total_assets"], 25000.0)
            for period_key in ("daily", "monthly", "yearly"):
                self.assertIn(period_key, curve_topup["series"])
                self.assertGreaterEqual(len(curve_topup["series"][period_key]), 2)
                for pt in curve_topup["series"][period_key]:
                    self.assertNotIn(":", pt["short_label"])
                self.assertIn(period_key, bench["series"])
                self.assertGreater(len(bench["series"][period_key]), 10)
                self.assertIn("hs300_pnl", bench["series"][period_key][-1])
                self.assertIn("hs300_pnl_pct", curve_topup["series"][period_key][-1])

    def test_dividend_reinvest_and_withdrawal_accounting(self) -> None:
        specs = list_all_specs(V1_0_CONFIG)
        quotes = fetch_live_quotes(specs)
        exec_prices = {c: q.price for c, q in quotes.items()}

        with tempfile.TemporaryDirectory() as tmpdir:
            p_file = os.path.join(tmpdir, "portfolio.json")
            init_order = build_rebalance_order(
                self.bt,
                holdings={},
                available_cash=0.0,
                added_capital=100000.0,
                quotes=quotes,
            )
            saved = save_portfolio(
                V1_0_CONFIG,
                holdings=init_order.projected_holdings,
                available_cash=init_order.projected_cash,
                path=p_file,
                net_invested_capital=100000.0,
                execution_prices=exec_prices,
                record_snapshot=True,
            )
            base_pnl = build_rebalance_order(
                self.bt,
                holdings=saved.holdings,
                available_cash=saved.available_cash,
                added_capital=0.0,
                saved_state=saved,
                quotes=quotes,
            ).pnl.total_pnl

            # 1) 模拟收到 1500 元 ETF 现金分红进入可用现金（累计净投入本金不变）：总收益精确增加 1500 元，且自动生成分红再投入买单
            div_cash = saved.available_cash + 1500.0
            div_order = build_rebalance_order(
                self.bt,
                holdings=saved.holdings,
                available_cash=div_cash,
                added_capital=0.0,
                saved_state=saved,
                quotes=quotes,
            )
            self.assertAlmostEqual(div_order.pnl.total_pnl, base_pnl + 1500.0, places=2)
            self.assertAlmostEqual(div_order.projected_net_invested, 100000.0, places=2)
            self.assertEqual(div_order.status, "CASH_TOPUP_ONLY")
            self.assertGreater(len(div_order.buys), 0)

            # 2) 小额取款（账上现金充足，无需卖股票直接转出）
            small_w = build_rebalance_order(
                self.bt,
                holdings=saved.holdings,
                available_cash=div_cash,
                added_capital=-500.0,
                saved_state=saved,
                quotes=quotes,
            )
            self.assertEqual(small_w.status, "WITHDRAW_CASH_ONLY")
            self.assertEqual(len(small_w.sells), 0)
            self.assertAlmostEqual(small_w.projected_cash, round(div_cash - 500.0, 2), places=2)
            self.assertAlmostEqual(small_w.projected_net_invested, 99500.0, places=2)
            self.assertAlmostEqual(small_w.pnl.total_pnl, base_pnl + 1500.0, places=2)

            # 3) 大额取款 30000 元（账上现金不足，自动计算减仓卖出凑足取款现金，且取款前后累计净收益不失真）
            big_w = build_rebalance_order(
                self.bt,
                holdings=saved.holdings,
                available_cash=saved.available_cash,
                added_capital=-30000.0,
                saved_state=saved,
                quotes=quotes,
            )
            self.assertEqual(big_w.status, "WITHDRAW_SELL")
            self.assertGreater(len(big_w.sells), 0)
            sell_cash = sum(s.estimated_amount for s in big_w.sells)
            buy_cash = sum(b.estimated_amount for b in big_w.buys)
            fees_est = (sell_cash + buy_cash) * (V1_0_CONFIG.cost_bps / 10000.0)
            self.assertGreaterEqual(saved.available_cash + sell_cash - buy_cash - fees_est + 1e-4, 30000.0)
            self.assertGreaterEqual(big_w.projected_cash, 0.0)
            self.assertAlmostEqual(big_w.projected_net_invested, 70000.0, places=2)
            self.assertAlmostEqual(big_w.pnl.total_pnl, base_pnl, places=2)

            # 3a) T日第一步：先记录场内卖出减仓并挂起明日 T+1 待取款提醒（钱仍在证券账户内，累计净本金暂不扣减）
            cash_on_broker_t0 = big_w.projected_cash + 30000.0
            staged_w = save_portfolio(
                V1_0_CONFIG,
                holdings=big_w.projected_holdings,
                available_cash=cash_on_broker_t0,
                path=p_file,
                net_invested_capital=100000.0,
                execution_prices=exec_prices,
                record_snapshot=True,
                pending_withdrawal=30000.0,
                custom_note="挂起待银证取款 ¥30000.00",
            )
            self.assertAlmostEqual(staged_w.pending_withdrawal, 30000.0, places=2)
            self.assertAlmostEqual(staged_w.net_invested_capital, 100000.0, places=2)

            # 关键回归校验：T日减仓回款 30000 元躺在 available_cash 期间，再次生成操作单绝不可把锁定的 30000 元算进买入单
            while_locked_order = build_rebalance_order(
                self.bt,
                holdings=staged_w.holdings,
                available_cash=staged_w.available_cash,
                added_capital=0.0,
                saved_state=staged_w,
                quotes=quotes,
            )
            self.assertAlmostEqual(while_locked_order.locked_cash, 30000.0, places=2)
            self.assertAlmostEqual(while_locked_order.investable_cash, big_w.projected_cash, places=2)
            self.assertEqual(while_locked_order.status, "HOLD_NO_ACTION")
            self.assertEqual(len(while_locked_order.buys), 0)
            self.assertEqual(len(while_locked_order.sells), 0)
            self.assertAlmostEqual(
                while_locked_order.pnl.total_assets,
                while_locked_order.holdings_value + cash_on_broker_t0,
                places=2,
            )

            # 3b) T+1 第二步：次日完成银证转出销账，同步扣减账上现金与累计净投入本金，待办归零
            saved_after_w = save_portfolio(
                V1_0_CONFIG,
                holdings=staged_w.holdings,
                available_cash=big_w.projected_cash,
                path=p_file,
                net_invested_capital=70000.0,
                execution_prices=exec_prices,
                record_snapshot=True,
                pending_withdrawal=0.0,
            )
            self.assertAlmostEqual(saved_after_w.pending_withdrawal, 0.0, places=2)
            self.assertIn("银证转出取款 ¥30,000.00", saved_after_w.history[-1].trade_summary)
            curve_after_w = build_account_profit_curve(V1_0_CONFIG, saved_after_w, quotes)
            self.assertAlmostEqual(curve_after_w["points"][-1]["pnl"], saved_after_w.history[-1].total_pnl, places=1)

    def test_official_dividend_ledger_and_profit_calendar(self) -> None:
        events = load_all_etf_dividend_events(V1_0_CONFIG)
        ev_511220 = [e for e in events if e.code == "511220"]
        self.assertGreater(len(ev_511220), 20)
        latest_ev = ev_511220[-1]
        self.assertEqual(latest_ev.ex_date, "2026-12-17")
        self.assertAlmostEqual(latest_ev.per_share_cash, 0.1853, places=4)

        specs = list_all_specs(V1_0_CONFIG)
        quotes = fetch_live_quotes(specs)
        exec_prices = {c: q.price for c, q in quotes.items()}

        with tempfile.TemporaryDirectory() as tmpdir:
            p_file = os.path.join(tmpdir, "portfolio.json")
            state0 = save_portfolio(
                V1_0_CONFIG,
                holdings={"512890": 1200, "159915": 0, "518880": 0, "511220": 800},
                available_cash=500.0,
                path=p_file,
                net_invested_capital=10000.0,
                execution_prices=exec_prices,
                record_snapshot=True,
            )
            # 模拟历史快照发生在权益登记日之前（2026-12-10），验证自动精确算出 800 * 0.1853 = 148.24 元待入账分红
            state0.history[0].saved_date = "2026-12-10 14:55:00"
            with open(p_file, "w", encoding="utf-8") as f:
                from dataclasses import asdict
                json.dump(asdict(state0), f, ensure_ascii=False, indent=2)
            reloaded = load_portfolio(V1_0_CONFIG, p_file)

            div_status = evaluate_account_dividends(events, reloaded, as_of_date="2026-12-22")
            self.assertEqual(len(div_status["pending_to_claim"]), 1)
            pending_item = div_status["pending_to_claim"][0]
            self.assertEqual(pending_item["code"], "511220")
            self.assertEqual(pending_item["shares"], 800)
            self.assertAlmostEqual(pending_item["amount"], 148.24, places=2)

            # 确认入账：可用现金自动增加 148.24 元，累计净投入本金保持 10000.00 元不变，且重复调用幂等不重记
            after_claim = record_dividend_into_portfolio(
                V1_0_CONFIG,
                code=pending_item["code"],
                ex_date=pending_item["ex_date"],
                pay_date=pending_item["pay_date"],
                shares=pending_item["shares"],
                per_share_cash=pending_item["per_share_cash"],
                amount=pending_item["amount"],
                execution_prices=exec_prices,
                path=p_file,
                event_id=pending_item["event_id"],
            )
            self.assertAlmostEqual(after_claim.available_cash, 648.24, places=2)
            self.assertAlmostEqual(after_claim.net_invested_capital, 10000.0, places=2)
            self.assertEqual(len(after_claim.claimed_dividends), 1)

            dup_claim = record_dividend_into_portfolio(
                V1_0_CONFIG,
                code=pending_item["code"],
                ex_date=pending_item["ex_date"],
                pay_date=pending_item["pay_date"],
                shares=pending_item["shares"],
                per_share_cash=pending_item["per_share_cash"],
                amount=pending_item["amount"],
                execution_prices=exec_prices,
                path=p_file,
                event_id=pending_item["event_id"],
            )
            self.assertAlmostEqual(dup_claim.available_cash, 648.24, places=2)
            self.assertEqual(len(dup_claim.claimed_dividends), 1)

        # 验证盈亏日历：新转入本金 5000 元当天，单日盈亏只统计市场涨跌，不把 5000 元本金误算为当日收益
        sample_daily = [
            {"date": "2026-12-01 基准", "total_assets": 10000.0, "net_invested": 10000.0},
            {"date": "2026-12-01", "total_assets": 10025.0, "net_invested": 10000.0},
            {"date": "2026-12-02", "total_assets": 15015.0, "net_invested": 15000.0},
        ]
        cal = build_profit_calendar(sample_daily)
        self.assertIn("2026-12", cal["months"])
        m_dec = cal["months"]["2026-12"]
        self.assertAlmostEqual(m_dec["days"]["1"]["pnl"], 25.0, places=2)
        self.assertAlmostEqual(m_dec["days"]["2"]["pnl"], -10.0, places=2)
        self.assertAlmostEqual(m_dec["pnl"], 15.0, places=2)
        self.assertEqual(m_dec["win_days"], 1)
        self.assertEqual(m_dec["loss_days"], 1)
        self.assertEqual(len(cal["years"]), 1)
        self.assertAlmostEqual(cal["years"][0]["pnl"], 15.0, places=2)

    def test_unitized_nav_return_with_deposits_and_withdrawals(self) -> None:
        from strategy.portfolio import PortfolioSnapshot, PortfolioState

        # 1) 初始投入 10,000 元，涨 +10% 至 11,000 元 -> 净值收益率 +10.00%
        sn0 = PortfolioSnapshot(
            saved_date="2026-10-08 14:55:00",
            net_invested=10000.0,
            total_assets=10000.0,
            total_pnl=0.0,
            total_pnl_pct=0.0,
        )
        r_before_deposit = compute_unitized_return_pct([sn0], current_assets=11000.0, current_invested=10000.0)
        self.assertAlmostEqual(r_before_deposit, 0.10, places=6)

        # 2) 转入工资 +50,000 元（总资产 61,000，净本金 60,000）-> 净值收益率仍保持 +10.00% 不被稀释
        sn1 = PortfolioSnapshot(
            saved_date="2026-11-05 14:55:00",
            net_invested=60000.0,
            total_assets=61000.0,
            total_pnl=1000.0,
            total_pnl_pct=0.10,
        )
        r_at_deposit = compute_unitized_return_pct([sn0, sn1], current_assets=61000.0, current_invested=60000.0)
        self.assertAlmostEqual(r_at_deposit, 0.10, places=6)

        # 3) 61,000 元在场资产上涨 +1%（赚 610 元至 61,610 元）-> 复利净值 1.10 * 1.01 - 1 = +11.10%
        r_after_gain = compute_unitized_return_pct([sn0, sn1], current_assets=61610.0, current_invested=60000.0)
        self.assertAlmostEqual(r_after_gain, 0.111, places=6)

        # 4) 减仓并银证转出 -30,000 元（总资产 31,610，净本金 30,000）-> 净值收益率保持 +11.10% 不被放大
        sn2 = PortfolioSnapshot(
            saved_date="2026-12-01 10:15:00",
            net_invested=30000.0,
            total_assets=31610.0,
            total_pnl=1610.0,
            total_pnl_pct=0.111,
        )
        r_at_withdraw = compute_unitized_return_pct([sn0, sn1, sn2], current_assets=31610.0, current_invested=30000.0)
        self.assertAlmostEqual(r_at_withdraw, 0.111, places=6)

        # 5) 留存在场的 31,610 元上涨 +2%（赚 632.20 元至 32,242.20 元）-> 复利净值 1.111 * 1.02 - 1 = +13.322%
        r_after_withdraw_gain = compute_unitized_return_pct(
            [sn0, sn1, sn2], current_assets=32242.20, current_invested=30000.0
        )
        self.assertAlmostEqual(r_after_withdraw_gain, 1.111 * 1.02 - 1.0, places=6)

        # 6) 校验 build_account_profit_curve 与 build_rebalance_order 顶栏 KPI 净值收益率完全一致
        specs = list_all_specs(V1_0_CONFIG)
        quotes = fetch_live_quotes(specs)
        p_bond = quotes["511220"].price
        bond_sh = 2000
        rem_cash = round(32242.20 - bond_sh * p_bond, 2)
        st_live = PortfolioState(
            holdings={"512890": 0, "159915": 0, "518880": 0, "511220": bond_sh},
            available_cash=rem_cash,
            net_invested_capital=30000.0,
            history=[sn0, sn1, sn2],
            updated_at="2026-12-01 10:15:00",
        )
        curve_live = build_account_profit_curve(V1_0_CONFIG, st_live, quotes)
        order_live = build_rebalance_order(
            self.bt,
            holdings=st_live.holdings,
            available_cash=st_live.available_cash,
            added_capital=0.0,
            saved_state=st_live,
            quotes=quotes,
        )
        self.assertAlmostEqual(curve_live["points"][-1]["pnl_pct"], r_after_withdraw_gain, places=5)
        self.assertAlmostEqual(order_live.pnl.total_pnl_pct, curve_live["points"][-1]["pnl_pct"], places=5)
        self.assertIn("hs300_pnl_pct", curve_live["points"][-1])
        self.assertNotIn("hs300_pnl", curve_live["points"][-1])


if __name__ == "__main__":
    unittest.main()
