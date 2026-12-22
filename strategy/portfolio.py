from dataclasses import asdict, dataclass, field
import datetime
import json
import os
import subprocess
from strategy.advisor import generate_execution_plan
from strategy.config import AssetSpec, StrategyConfig
from strategy.data import DEFAULT_CACHE_DIR, QuoteItem, fetch_live_quotes, fetch_sina_close
from strategy.dividends import ClaimedDividend
from strategy.engine import BacktestResult

DEFAULT_PORTFOLIO_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "portfolio.json",
)


@dataclass
class PortfolioSnapshot:
    saved_date: str
    net_invested: float
    total_assets: float
    total_pnl: float
    total_pnl_pct: float
    trade_summary: str = ""
    holdings: dict[str, int] = field(default_factory=dict)
    available_cash: float = 0.0


@dataclass
class PortfolioState:
    holdings: dict[str, int]
    available_cash: float
    net_invested_capital: float = 0.0
    cost_prices: dict[str, float] = field(default_factory=dict)
    history: list[PortfolioSnapshot] = field(default_factory=list)
    updated_at: str = ""
    pending_withdrawal: float = 0.0
    claimed_dividends: list[ClaimedDividend] = field(default_factory=list)


@dataclass
class PnlSummary:
    quote_time: str
    net_invested: float
    total_assets: float
    holdings_value: float
    cash_total: float
    total_pnl: float
    total_pnl_pct: float
    today_pnl: float
    today_pnl_pct: float
    since_last_pnl: float
    investable_cash: float = 0.0
    locked_cash: float = 0.0


@dataclass
class OrderAction:
    action: str
    code: str
    name: str
    shares: int
    lots: int
    latest_price: float
    estimated_amount: float


@dataclass
class PositionRow:
    code: str
    name: str
    latest_price: float
    prev_close: float
    day_change_pct: float
    cost_price: float
    holding_pnl: float
    holding_pnl_pct: float
    current_shares: int
    current_lots: int
    current_value: float
    current_weight: float
    target_weight: float
    after_shares: int
    after_lots: int
    after_value: float
    after_weight: float
    delta_shares: int
    note: str


@dataclass
class RebalanceOrder:
    as_of_date: str
    quote_time: str
    version: str
    status: str
    headline: str
    holdings_value: float
    available_cash: float
    added_capital: float
    total_capital: float
    pnl: PnlSummary
    sells: list[OrderAction]
    buys: list[OrderAction]
    stop_alert_code: str | None
    stop_alert_name: str | None
    stop_alert_price: float | None
    projected_holdings: dict[str, int]
    projected_cash: float
    projected_net_invested: float
    rows: list[PositionRow]
    investable_cash: float = 0.0
    locked_cash: float = 0.0
    drift_pct: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def list_all_specs(cfg: StrategyConfig) -> tuple[AssetSpec, ...]:
    return (cfg.core_dividend, *cfg.trend_candidates, cfg.defensive_bond)


def effective_capital_base(prev_assets: float, flow: float) -> float:
    if flow >= 0.0:
        return prev_assets if prev_assets > 0.0 else flow
    rem = prev_assets + flow
    return rem if rem > 0.0 else prev_assets


def step_unit_nav(
    nav: float,
    prev_assets: float,
    prev_inv: float,
    next_assets: float,
    next_inv: float,
) -> float:
    flow = next_inv - prev_inv
    step_pnl = (next_assets - prev_assets) - flow
    base = prev_assets if prev_assets > 0.0 else max(0.0, flow)
    if base > 0.0:
        return max(0.0001, nav * (1.0 + step_pnl / base))
    return nav


def compute_unitized_return_pct(
    history: list[PortfolioSnapshot],
    current_assets: float,
    current_invested: float,
) -> float:
    if not history:
        denom = current_invested if current_invested > 0.0 else (current_assets if current_assets > 0.0 else 1.0)
        return (current_assets - current_invested) / denom if denom > 0.0 else 0.0
    snaps = sorted(history, key=lambda x: x.saved_date)
    nav = 1.0
    init_inv = float(snaps[0].net_invested)
    prev_assets = init_inv
    prev_inv = init_inv
    for sn in snaps:
        ca = float(sn.total_assets)
        ci = float(sn.net_invested)
        nav = step_unit_nav(nav, prev_assets, prev_inv, ca, ci)
        prev_assets = ca
        prev_inv = ci
    nav = step_unit_nav(nav, prev_assets, prev_inv, float(current_assets), float(current_invested))
    return nav - 1.0


def load_portfolio(cfg: StrategyConfig, path: str = DEFAULT_PORTFOLIO_PATH) -> PortfolioState:
    specs = list_all_specs(cfg)
    default_holdings = {s.code: 0 for s in specs}
    default_costs = {s.code: 0.0 for s in specs}
    if not os.path.exists(path):
        return PortfolioState(
            holdings=default_holdings,
            available_cash=0.0,
            net_invested_capital=0.0,
            cost_prices=default_costs,
            history=[],
            updated_at="",
            pending_withdrawal=0.0,
            claimed_dividends=[],
        )
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    loaded_h = raw.get("holdings", {})
    merged_h = {s.code: max(0, int(loaded_h.get(s.code, 0))) for s in specs}
    loaded_c = raw.get("cost_prices", {})
    merged_c = {s.code: max(0.0, float(loaded_c.get(s.code, 0.0))) for s in specs}
    cash = max(0.0, float(raw.get("available_cash", 0.0)))
    net_inv = float(raw.get("net_invested_capital", 0.0))
    hist_raw = raw.get("history", [])
    hist = [
        PortfolioSnapshot(
            saved_date=str(item.get("saved_date", "")),
            net_invested=float(item.get("net_invested", 0.0)),
            total_assets=float(item.get("total_assets", 0.0)),
            total_pnl=float(item.get("total_pnl", 0.0)),
            total_pnl_pct=float(item.get("total_pnl_pct", 0.0)),
            trade_summary=str(item.get("trade_summary", "")),
            holdings={
                s.code: max(0, int(item["holdings"].get(s.code, 0)))
                for s in specs
            }
            if isinstance(item.get("holdings"), dict) and len(item.get("holdings")) > 0
            else {},
            available_cash=max(0.0, float(item.get("available_cash", 0.0))),
        )
        for item in hist_raw
    ]
    updated = str(raw.get("updated_at", ""))
    pending_w = round(max(0.0, float(raw.get("pending_withdrawal", 0.0))), 2)
    divs_raw = raw.get("claimed_dividends", [])
    claimed_divs = [
        ClaimedDividend(
            event_id=str(d.get("event_id", "")),
            code=str(d.get("code", "")),
            name=str(d.get("name", "")),
            ex_date=str(d.get("ex_date", "")),
            pay_date=str(d.get("pay_date", "")),
            shares=int(d.get("shares", 0)),
            per_share_cash=float(d.get("per_share_cash", 0.0)),
            amount=round(float(d.get("amount", 0.0)), 2),
            claimed_at=str(d.get("claimed_at", "")),
            note=str(d.get("note", "")),
        )
        for d in divs_raw
    ]
    return PortfolioState(
        holdings=merged_h,
        available_cash=cash,
        net_invested_capital=net_inv,
        cost_prices=merged_c,
        history=hist,
        updated_at=updated,
        pending_withdrawal=pending_w,
        claimed_dividends=claimed_divs,
    )


def save_portfolio(
    cfg: StrategyConfig,
    holdings: dict[str, int],
    available_cash: float,
    path: str = DEFAULT_PORTFOLIO_PATH,
    net_invested_capital: float | None = None,
    execution_prices: dict[str, float] | None = None,
    cost_prices_override: dict[str, float] | None = None,
    record_snapshot: bool = False,
    pending_withdrawal: float | None = None,
    custom_note: str = "",
) -> PortfolioState:
    prev = load_portfolio(cfg, path)
    specs = list_all_specs(cfg)
    clean_h = {s.code: max(0, (int(holdings.get(s.code, 0)) // 100) * 100) for s in specs}
    clean_cash = round(max(0.0, float(available_cash)), 2)

    prices_ref = execution_prices if execution_prices is not None else {}
    overrides = cost_prices_override if cost_prices_override is not None else {}
    new_costs: dict[str, float] = {}
    for s in specs:
        c = s.code
        old_sh = prev.holdings.get(c, 0)
        old_cost = prev.cost_prices.get(c, 0.0)
        new_sh = clean_h[c]
        ref_p = float(prices_ref.get(c, 0.0))
        ov_p = float(overrides.get(c, 0.0)) if c in overrides and overrides[c] is not None else 0.0
        if new_sh == 0:
            new_costs[c] = 0.0
        elif ov_p > 0.0:
            new_costs[c] = round(ov_p, 4)
        elif new_sh > old_sh and ref_p > 0.0:
            eff_old_cost = old_cost if (old_sh > 0 and old_cost > 0.0) else ref_p
            avg_c = (old_sh * eff_old_cost + (new_sh - old_sh) * ref_p) / new_sh
            new_costs[c] = round(avg_c, 4)
        else:
            new_costs[c] = round(old_cost if old_cost > 0.0 else ref_p, 4)

    if net_invested_capital is not None:
        eff_invested = round(float(net_invested_capital), 2)
    elif prev.updated_at != "" or prev.net_invested_capital != 0.0:
        eff_invested = prev.net_invested_capital
    elif prices_ref:
        eff_invested = round(sum(clean_h[s.code] * float(prices_ref.get(s.code, 0.0)) for s in specs) + clean_cash, 2)
    else:
        eff_invested = clean_cash

    if pending_withdrawal is not None:
        eff_pending_w = round(max(0.0, float(pending_withdrawal)), 2)
    else:
        eff_pending_w = prev.pending_withdrawal

    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    hist = list(prev.history)
    if not record_snapshot and net_invested_capital is not None and len(hist) > 0:
        calib_diff = round(eff_invested - prev.net_invested_capital, 2)
        if abs(calib_diff) > 1e-6:
            rebased_hist: list[PortfolioSnapshot] = []
            for sn in hist:
                adj_inv = round(sn.net_invested + calib_diff, 2)
                adj_pnl = round(sn.total_assets - adj_inv, 2)
                adj_pct = round(compute_unitized_return_pct(rebased_hist, sn.total_assets, adj_inv), 6)
                rebased_hist.append(
                    PortfolioSnapshot(
                        saved_date=sn.saved_date,
                        net_invested=adj_inv,
                        total_assets=sn.total_assets,
                        total_pnl=adj_pnl,
                        total_pnl_pct=adj_pct,
                        trade_summary=sn.trade_summary,
                        holdings=dict(sn.holdings),
                        available_cash=sn.available_cash,
                    )
                )
            hist = rebased_hist
    if record_snapshot and prices_ref:
        sells_desc: list[str] = []
        buys_desc: list[str] = []
        for s in specs:
            diff_sh = clean_h[s.code] - prev.holdings.get(s.code, 0)
            if diff_sh < 0:
                sells_desc.append(f"卖出 {s.code}{s.name} {-diff_sh // 100}手")
            elif diff_sh > 0:
                buys_desc.append(f"买入 {s.code}{s.name} {diff_sh // 100}手")
        parts = sells_desc + buys_desc
        if prev.updated_at != "":
            cap_flow = round(eff_invested - prev.net_invested_capital, 2)
            if cap_flow > 0.01:
                parts.append(f"转入本金 ¥{cap_flow:,.2f}")
            elif cap_flow < -0.01:
                parts.append(f"银证转出取款 ¥{-cap_flow:,.2f}")
        if custom_note:
            parts.append(custom_note)
        summary_text = "；".join(parts) if parts else "确认更新持仓与现金"

        tot_assets = round(sum(clean_h[s.code] * float(prices_ref.get(s.code, 0.0)) for s in specs) + clean_cash, 2)
        tot_pnl = round(tot_assets - eff_invested, 2)
        tot_pct = round(compute_unitized_return_pct(hist, tot_assets, eff_invested), 6)
        snap = PortfolioSnapshot(
            saved_date=stamp,
            net_invested=eff_invested,
            total_assets=tot_assets,
            total_pnl=tot_pnl,
            total_pnl_pct=tot_pct,
            trade_summary=summary_text,
            holdings=dict(clean_h),
            available_cash=clean_cash,
        )
        hist.append(snap)
        hist = hist[-120:]

    state = PortfolioState(
        holdings=clean_h,
        available_cash=clean_cash,
        net_invested_capital=eff_invested,
        cost_prices=new_costs,
        history=hist,
        updated_at=stamp,
        pending_withdrawal=eff_pending_w,
        claimed_dividends=list(prev.claimed_dividends),
    )
    with open(path, "w", encoding="utf-8") as f:
        json.dump(asdict(state), f, ensure_ascii=False, indent=2)
    return state


def record_dividend_into_portfolio(
    cfg: StrategyConfig,
    code: str,
    ex_date: str,
    pay_date: str,
    shares: int,
    per_share_cash: float,
    amount: float,
    execution_prices: dict[str, float],
    path: str = DEFAULT_PORTFOLIO_PATH,
    event_id: str = "",
    note: str = "",
) -> PortfolioState:
    prev = load_portfolio(cfg, path)
    specs_map = {s.code: s.name for s in list_all_specs(cfg)}
    etf_name = specs_map.get(code, code)
    eff_id = event_id if event_id else f"{code}_{ex_date}_{len(prev.claimed_dividends) + 1}"
    if any(c.event_id == eff_id for c in prev.claimed_dividends):
        return prev

    clean_amt = round(max(0.0, float(amount)), 2)
    new_cash = round(prev.available_cash + clean_amt, 2)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    new_div = ClaimedDividend(
        event_id=eff_id,
        code=code,
        name=etf_name,
        ex_date=ex_date,
        pay_date=pay_date,
        shares=max(0, int(shares)),
        per_share_cash=round(float(per_share_cash), 6),
        amount=clean_amt,
        claimed_at=stamp,
        note=note or "现金分红入账",
    )

    updated_state = save_portfolio(
        cfg,
        holdings=prev.holdings,
        available_cash=new_cash,
        path=path,
        net_invested_capital=prev.net_invested_capital,
        execution_prices=execution_prices,
        record_snapshot=True,
        custom_note=f"现金分红入账 {code}{etf_name} +¥{clean_amt:.2f}",
    )
    updated_state.claimed_dividends = list(prev.claimed_dividends) + [new_div]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(asdict(updated_state), f, ensure_ascii=False, indent=2)
    return updated_state


@dataclass
class GitSyncResult:
    synced: bool
    message: str


def sync_portfolio_to_git(path: str = DEFAULT_PORTFOLIO_PATH) -> GitSyncResult:
    abs_path = os.path.abspath(path)
    repo_dir = os.path.dirname(abs_path)
    rel_name = os.path.basename(abs_path)

    st = subprocess.run(
        ["git", "status", "--porcelain", "--", rel_name],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if st.returncode != 0:
        return GitSyncResult(synced=False, message=f"本地已保存，Git 状态检查未通过: {st.stderr.strip()}")
    if not st.stdout.strip():
        return GitSyncResult(synced=True, message="本地持仓已与 Git 仓库一致，无需重复提交")

    add_res = subprocess.run(
        ["git", "add", "--", rel_name],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if add_res.returncode != 0:
        return GitSyncResult(synced=False, message=f"本地已保存，git add 失败: {add_res.stderr.strip()}")

    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    commit_res = subprocess.run(
        ["git", "commit", "-m", f"chore: update portfolio {stamp}", "--only", "--", rel_name],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if commit_res.returncode != 0:
        return GitSyncResult(synced=False, message=f"本地已保存，git commit 失败: {commit_res.stderr.strip()}")

    push_res = subprocess.run(
        ["git", "push"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if push_res.returncode != 0:
        return GitSyncResult(synced=False, message=f"本地已提交，推送远端未完成: {push_res.stderr.strip()}")

    return GitSyncResult(synced=True, message="持仓记录已保存并自动推送至 GitHub 仓库")


def fetch_quotes_with_cache_backup(
    cfg: StrategyConfig,
    cache_dir: str = DEFAULT_CACHE_DIR,
    use_live: bool = True,
) -> dict[str, QuoteItem]:
    specs = list_all_specs(cfg)
    if use_live:
        live = fetch_live_quotes(specs)
        if len(live) == len(specs):
            return live
    result: dict[str, QuoteItem] = {}
    for s in specs:
        s_close = fetch_sina_close(s.code, s.exchange_prefix, cache_dir)
        p = float(s_close.iloc[-1])
        prev_p = float(s_close.iloc[-2]) if len(s_close) > 1 else p
        chg = (p - prev_p) / prev_p if prev_p > 0.0 else 0.0
        dt_str = s_close.index[-1].strftime("%Y-%m-%d") + " 15:00:00"
        result[s.code] = QuoteItem(
            code=s.code,
            name=s.name,
            price=p,
            prev_close=prev_p,
            day_change_pct=chg,
            quote_time=dt_str,
        )
    return result


def detect_held_trend_code(
    holdings: dict[str, int],
    prices: dict[str, float],
    cfg: StrategyConfig,
) -> str:
    held_candidates: list[tuple[str, float]] = []
    for spec in cfg.trend_candidates:
        sh = holdings.get(spec.code, 0)
        if sh > 0:
            held_candidates.append((spec.code, sh * prices[spec.code]))
    if not held_candidates:
        return "NONE"
    held_candidates.sort(key=lambda x: x[1], reverse=True)
    return held_candidates[0][0]


def build_rebalance_order(
    bt: BacktestResult,
    holdings: dict[str, int],
    available_cash: float,
    added_capital: float = 0.0,
    saved_state: PortfolioState | None = None,
    net_invested_override: float | None = None,
    quotes: dict[str, QuoteItem] | None = None,
    cache_dir: str = DEFAULT_CACHE_DIR,
) -> RebalanceOrder:
    cfg = bt.config
    specs = list_all_specs(cfg)
    q_map = quotes if quotes is not None else fetch_quotes_with_cache_backup(cfg, cache_dir=cache_dir, use_live=False)
    prices = {s.code: q_map[s.code].price for s in specs}
    quote_time = max((q_map[s.code].quote_time for s in specs), default="")

    clean_h = {s.code: max(0, (int(holdings.get(s.code, 0)) // 100) * 100) for s in specs}
    existing_cash = max(0.0, float(available_cash))
    raw_add_cap = float(added_capital)

    curr_vals = {s.code: clean_h[s.code] * prices[s.code] for s in specs}
    prev_vals = {s.code: clean_h[s.code] * q_map[s.code].prev_close for s in specs}
    holdings_val = sum(curr_vals.values())
    prev_holdings_val = sum(prev_vals.values())
    existing_total = holdings_val + existing_cash

    # 隔离已挂起的待银证转出锁定资金：锁定部分计入账户总资产，但不参与买股与目标持仓配比
    raw_locked = saved_state.pending_withdrawal if saved_state is not None else 0.0
    locked_cash = min(existing_cash, max(0.0, float(raw_locked)))
    free_existing_cash = max(0.0, existing_cash - locked_cash)
    free_existing_total = holdings_val + free_existing_cash

    # 取款金额最多不超过当前未锁定的自由总资产
    if raw_add_cap < 0.0:
        withdraw_amt = min(-raw_add_cap, free_existing_total)
        add_cap = -withdraw_amt
    else:
        withdraw_amt = 0.0
        add_cap = raw_add_cap

    investable_cash_pool = max(0.0, free_existing_cash + add_cap)
    investable_total_cap = max(0.0, free_existing_total + add_cap)
    account_cash_total = max(0.0, existing_cash + add_cap)
    account_total_cap = max(0.0, existing_total + add_cap)

    today_pnl = holdings_val - prev_holdings_val
    today_pnl_pct = today_pnl / prev_holdings_val if prev_holdings_val > 0.0 else 0.0

    if net_invested_override is not None:
        base_invested = float(net_invested_override)
    elif saved_state is not None and (saved_state.updated_at != "" or saved_state.net_invested_capital != 0.0):
        base_invested = saved_state.net_invested_capital
    elif holdings_val > 0.0:
        base_invested = existing_total
    else:
        base_invested = existing_cash

    effective_invested = base_invested + add_cap
    total_pnl = account_total_cap - effective_invested
    ref_hist = list(saved_state.history) if saved_state is not None else []
    if net_invested_override is not None and saved_state is not None and len(ref_hist) > 0:
        ov_diff = float(net_invested_override) - saved_state.net_invested_capital
        if abs(ov_diff) > 1e-6:
            ref_hist = [
                PortfolioSnapshot(
                    saved_date=sn.saved_date,
                    net_invested=round(sn.net_invested + ov_diff, 2),
                    total_assets=sn.total_assets,
                    total_pnl=round(sn.total_assets - (sn.net_invested + ov_diff), 2),
                    total_pnl_pct=sn.total_pnl_pct,
                    trade_summary=sn.trade_summary,
                    holdings=sn.holdings,
                    available_cash=sn.available_cash,
                )
                for sn in ref_hist
            ]
    total_pnl_pct = compute_unitized_return_pct(ref_hist, account_total_cap, effective_invested)

    if saved_state is not None and len(saved_state.history) > 0:
        since_last = total_pnl - saved_state.history[-1].total_pnl
    else:
        since_last = total_pnl

    pnl_summary = PnlSummary(
        quote_time=quote_time,
        net_invested=round(effective_invested, 2),
        total_assets=round(account_total_cap, 2),
        holdings_value=round(holdings_val, 2),
        cash_total=round(account_cash_total, 2),
        total_pnl=round(total_pnl, 2),
        total_pnl_pct=round(total_pnl_pct, 6),
        today_pnl=round(today_pnl, 2),
        today_pnl_pct=round(today_pnl_pct, 6),
        since_last_pnl=round(since_last, 2),
        investable_cash=round(investable_cash_pool, 2),
        locked_cash=round(locked_cash, 2),
    )

    held_arg = detect_held_trend_code(clean_h, prices, cfg)
    base_plan = generate_execution_plan(
        bt,
        capital=investable_total_cap,
        user_held_code=held_arg,
        cache_dir=cache_dir,
    )

    target_w = {s.code: 0.0 for s in specs}
    notes = {s.code: "当前不处于顺势范围，目标占比为0%" for s in specs}
    stop_code: str | None = None
    stop_name: str | None = None
    stop_price: float | None = None

    for line in base_plan.lines:
        target_w[line.code] = line.target_weight
        notes[line.code] = line.note
        if line.stop_price is not None:
            stop_code = line.code
            stop_name = line.name
            stop_price = round(line.stop_price, 3)

    saved_costs = saved_state.cost_prices if saved_state is not None else {}

    if investable_total_cap <= 0.0 and withdraw_amt <= 0.0 and locked_cash <= 0.0:
        empty_rows = [
            PositionRow(
                code=s.code,
                name=s.name,
                latest_price=round(prices[s.code], 3),
                prev_close=round(q_map[s.code].prev_close, 3),
                day_change_pct=round(q_map[s.code].day_change_pct, 6),
                cost_price=0.0,
                holding_pnl=0.0,
                holding_pnl_pct=0.0,
                current_shares=0,
                current_lots=0,
                current_value=0.0,
                current_weight=0.0,
                target_weight=round(target_w[s.code], 4),
                after_shares=0,
                after_lots=0,
                after_value=0.0,
                after_weight=0.0,
                delta_shares=0,
                note=notes[s.code],
            )
            for s in specs
        ]
        return RebalanceOrder(
            as_of_date=base_plan.as_of_date,
            quote_time=quote_time,
            version=cfg.version,
            status="EMPTY",
            headline="暂无持仓与资金，请在上方【总资产】点 +转入",
            holdings_value=0.0,
            available_cash=0.0,
            added_capital=0.0,
            total_capital=0.0,
            pnl=pnl_summary,
            sells=[],
            buys=[],
            stop_alert_code=stop_code,
            stop_alert_name=stop_name,
            stop_alert_price=stop_price,
            projected_holdings=clean_h,
            projected_cash=0.0,
            projected_net_invested=0.0,
            rows=empty_rows,
            investable_cash=0.0,
            locked_cash=0.0,
            drift_pct=0.0,
        )

    fee_rate = cfg.cost_bps / 10000.0
    after_shares: dict[str, int] = {}
    status = ""
    headline = ""
    reported_drift = 0.0

    trend_codes = {a.code for a in cfg.trend_candidates}
    chosen_trend = next((c for c in trend_codes if target_w[c] > 0.0), None)
    curr_held_trends = [c for c in trend_codes if clean_h[c] > 0]
    has_eliminated_trend = any(target_w[c] == 0.0 for c in curr_held_trends)
    trend_same = (not has_eliminated_trend) and (
        (chosen_trend is None and len(curr_held_trends) == 0)
        or (chosen_trend is not None and chosen_trend in curr_held_trends)
    )

    if withdraw_amt > 0.0:
        if investable_total_cap <= 0.0:
            after_shares = {s.code: 0 for s in specs}
            if holdings_val > 0.0:
                status = "WITHDRAW_SELL"
                headline = f"清仓取款：卖出全部持仓（约 ¥{free_existing_total:,.2f}）"
            else:
                status = "WITHDRAW_CASH_ONLY"
                headline = f"可投资金充足，直接银证转出 ¥{withdraw_amt:,.2f}"
        elif free_existing_cash >= withdraw_amt and trend_same:
            drift_w = sum(
                abs((clean_h[s.code] * prices[s.code]) / investable_total_cap - target_w[s.code]) for s in specs
            )
            if drift_w < cfg.drift_tolerance:
                after_shares = dict(clean_h)
                status = "WITHDRAW_CASH_ONLY"
                headline = f"可投资金充足，无需卖股，直接银证转出 ¥{withdraw_amt:,.2f}"
            else:
                usable_cap = max(0.0, investable_total_cap * (1.0 - fee_rate * 2.0))
                for s in specs:
                    lots = int((usable_cap * target_w[s.code]) // (prices[s.code] * 100.0))
                    after_shares[s.code] = lots * 100
                status = "WITHDRAW_SELL"
                headline = f"取款 ¥{withdraw_amt:,.2f} 并同步调仓"
        else:
            usable_cap = max(0.0, investable_total_cap * (1.0 - fee_rate * 2.0))
            for s in specs:
                lots = int((usable_cap * target_w[s.code]) // (prices[s.code] * 100.0))
                after_shares[s.code] = lots * 100

            # 确保自由可投资金加卖出净回款扣除买入手续费后，100% 够支付本次取款金额 withdraw_amt
            while True:
                s_amt = sum(max(0, clean_h[s.code] - after_shares[s.code]) * prices[s.code] for s in specs)
                b_amt = sum(max(0, after_shares[s.code] - clean_h[s.code]) * prices[s.code] for s in specs)
                fees_est = (s_amt + b_amt) * fee_rate
                net_free_cash = free_existing_cash + s_amt - b_amt - fees_est
                if net_free_cash + 1e-6 >= withdraw_amt:
                    break
                candidates = [s.code for s in specs if after_shares[s.code] >= 100]
                if not candidates:
                    break
                candidates.sort(
                    key=lambda c: (
                        after_shares[c] * prices[c] - investable_total_cap * target_w[c],
                        after_shares[c] * prices[c],
                    ),
                    reverse=True,
                )
                after_shares[candidates[0]] -= 100

            if after_shares == clean_h:
                status = "WITHDRAW_CASH_ONLY"
                headline = f"可投资金充足，无需卖股，直接银证转出 ¥{withdraw_amt:,.2f}"
            else:
                status = "WITHDRAW_SELL"
                shortfall = max(0.0, withdraw_amt - free_existing_cash)
                headline = f"减仓取款 ¥{withdraw_amt:,.2f}（需卖出补足 ¥{shortfall:,.2f}）"
    elif holdings_val == 0.0:
        if investable_total_cap <= 0.0:
            after_shares = {s.code: 0 for s in specs}
            status = "HOLD_NO_ACTION"
            headline = f"账上现金 ¥{locked_cash:,.2f} 已锁定待转出，暂无可投资金"
        else:
            usable_cap = investable_total_cap / (1.0 + fee_rate)
            for s in specs:
                lots = int((usable_cap * target_w[s.code]) // (prices[s.code] * 100.0))
                after_shares[s.code] = lots * 100
            if sum(after_shares.values()) > 0:
                status = "INITIAL_BUILD"
                headline = "首次建仓，按清单整手买入"
            else:
                status = "HOLD_NO_ACTION"
                lock_tip = f" · 已锁定 ¥{locked_cash:,.2f}" if locked_cash > 0.01 else ""
                headline = f"可投资金不足 1 手，暂不交易{lock_tip}"
    else:
        used_topup_branch = False
        lock_suffix = f" · 已锁定待转出 ¥{locked_cash:,.2f}" if locked_cash > 0.01 else ""
        if trend_same and investable_total_cap > 0.0:
            curr_drift = sum(
                abs((clean_h[s.code] * prices[s.code]) / investable_total_cap - target_w[s.code]) for s in specs
            )
            saved_free_cash = (
                max(0.0, saved_state.available_cash - saved_state.pending_withdrawal)
                if saved_state is not None
                else 0.0
            )
            dividend_inflow = (
                (free_existing_cash - saved_free_cash)
                if saved_state is not None
                else 0.0
            )
            if add_cap == 0.0 and dividend_inflow <= 1.0 and curr_drift < cfg.drift_tolerance:
                used_topup_branch = True
                after_shares = dict(clean_h)
                status = "HOLD_NO_ACTION"
                reported_drift = round(curr_drift, 4)
                headline = f"本月无需买卖 · 顺势品种未变{lock_suffix}"
            else:
                topup_sh = dict(clean_h)
                rem_cash = investable_cash_pool / (1.0 + fee_rate)
                while True:
                    best_code: str | None = None
                    best_deficit = 0.0
                    for s in specs:
                        c = s.code
                        lot_cost = prices[c] * 100.0
                        if target_w[c] <= 0.0 or rem_cash < lot_cost:
                            continue
                        deficit = investable_total_cap * target_w[c] - topup_sh[c] * prices[c]
                        if deficit >= lot_cost * 0.5 and deficit > best_deficit:
                            best_deficit = deficit
                            best_code = c
                    if best_code is None:
                        break
                    topup_sh[best_code] += 100
                    rem_cash -= prices[best_code] * 100.0

                drift_after = sum(
                    abs((topup_sh[s.code] * prices[s.code]) / investable_total_cap - target_w[s.code]) for s in specs
                )
                if drift_after < cfg.drift_tolerance:
                    used_topup_branch = True
                    after_shares = topup_sh
                    added_lots = sum((after_shares[s.code] - clean_h[s.code]) // 100 for s in specs)
                    if added_lots == 0:
                        status = "HOLD_NO_ACTION"
                        reported_drift = round(drift_after, 4)
                        headline = f"本月无需买卖 · 顺势品种未变{lock_suffix}"
                    else:
                        status = "CASH_TOPUP_ONLY"
                        headline = f"顺势品种未变，用可投资金补充买入{lock_suffix}"

        if not used_topup_branch:
            usable_cap = max(0.0, investable_total_cap * (1.0 - fee_rate * 2.0))
            for s in specs:
                lots = int((usable_cap * target_w[s.code]) // (prices[s.code] * 100.0))
                after_shares[s.code] = lots * 100
            if after_shares == clean_h:
                status = "HOLD_NO_ACTION"
                headline = f"整手股数无变动，本月无需买卖{lock_suffix}"
            else:
                status = "REBALANCE"
                headline = f"触发调仓换股，按步骤先卖后买{lock_suffix}"

    sells: list[OrderAction] = []
    buys: list[OrderAction] = []
    rows: list[PositionRow] = []

    for s in specs:
        c = s.code
        p = prices[c]
        cur_sh = clean_h[c]
        aft_sh = after_shares[c]
        delta = aft_sh - cur_sh
        if delta < 0:
            sell_sh = -delta
            sells.append(
                OrderAction(
                    action="SELL",
                    code=c,
                    name=s.name,
                    shares=sell_sh,
                    lots=sell_sh // 100,
                    latest_price=round(p, 3),
                    estimated_amount=round(sell_sh * p, 2),
                )
            )
        elif delta > 0:
            buys.append(
                OrderAction(
                    action="BUY",
                    code=c,
                    name=s.name,
                    shares=delta,
                    lots=delta // 100,
                    latest_price=round(p, 3),
                    estimated_amount=round(delta * p, 2),
                )
            )

        cur_v = cur_sh * p
        aft_v = aft_sh * p
        raw_cost = float(saved_costs.get(c, 0.0))
        eff_cost = raw_cost if (cur_sh > 0 and raw_cost > 0.0) else (p if cur_sh > 0 else 0.0)
        h_pnl = cur_sh * (p - eff_cost) if (cur_sh > 0 and eff_cost > 0.0) else 0.0
        h_pnl_pct = (p - eff_cost) / eff_cost if (cur_sh > 0 and eff_cost > 0.0) else 0.0

        rows.append(
            PositionRow(
                code=c,
                name=s.name,
                latest_price=round(p, 3),
                prev_close=round(q_map[s.code].prev_close, 3),
                day_change_pct=round(q_map[s.code].day_change_pct, 6),
                cost_price=round(eff_cost, 4),
                holding_pnl=round(h_pnl, 2),
                holding_pnl_pct=round(h_pnl_pct, 6),
                current_shares=cur_sh,
                current_lots=cur_sh // 100,
                current_value=round(cur_v, 2),
                current_weight=round(cur_v / investable_total_cap, 4) if investable_total_cap > 0.0 else 0.0,
                target_weight=round(target_w[c], 4),
                after_shares=aft_sh,
                after_lots=aft_sh // 100,
                after_value=round(aft_v, 2),
                after_weight=round(aft_v / investable_total_cap, 4) if investable_total_cap > 0.0 else 0.0,
                delta_shares=delta,
                note=notes[c],
            )
        )

    sells.sort(key=lambda x: x.estimated_amount, reverse=True)
    buys.sort(key=lambda x: x.estimated_amount, reverse=True)

    sell_amt = sum(x.estimated_amount for x in sells)
    buy_amt = sum(x.estimated_amount for x in buys)
    est_fees = (sell_amt + buy_amt) * fee_rate
    proj_free_cash = max(0.0, free_existing_cash + add_cap + sell_amt - buy_amt - est_fees)
    proj_cash = round(locked_cash + proj_free_cash, 2)

    return RebalanceOrder(
        as_of_date=base_plan.as_of_date,
        quote_time=quote_time,
        version=cfg.version,
        status=status,
        headline=headline,
        holdings_value=round(holdings_val, 2),
        available_cash=round(existing_cash, 2),
        added_capital=round(add_cap, 2),
        total_capital=round(investable_total_cap, 2),
        pnl=pnl_summary,
        sells=sells,
        buys=buys,
        stop_alert_code=stop_code,
        stop_alert_name=stop_name,
        stop_alert_price=stop_price,
        projected_holdings=after_shares,
        projected_cash=proj_cash,
        projected_net_invested=round(effective_invested, 2),
        rows=rows,
        investable_cash=round(free_existing_cash, 2),
        locked_cash=round(locked_cash, 2),
        drift_pct=reported_drift,
    )
