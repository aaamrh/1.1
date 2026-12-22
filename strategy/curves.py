import pandas as pd
from strategy.config import StrategyConfig
from strategy.data import DEFAULT_CACHE_DIR, QuoteItem, fetch_sina_close
from strategy.engine import BacktestResult
from strategy.portfolio import PortfolioSnapshot, PortfolioState, list_all_specs


def _load_raw_close_frame(
    cfg: StrategyConfig,
    start_date: str,
    cache_dir: str = DEFAULT_CACHE_DIR,
) -> pd.DataFrame:
    specs = list_all_specs(cfg)
    series_map: dict[str, pd.Series] = {}
    for sp in specs:
        s_close = fetch_sina_close(sp.code, sp.exchange_prefix, cache_dir)
        series_map[sp.code] = s_close[s_close.index >= start_date]
    frame = pd.DataFrame(series_map).sort_index().ffill().dropna()
    return frame


def _compute_unitized_pct_series(points: list[dict]) -> None:
    if not points:
        return
    nav = 1.0
    prev_assets = float(points[0]["net_invested"])
    prev_invested = float(points[0]["net_invested"])
    for idx, pt in enumerate(points):
        curr_assets = float(pt["total_assets"])
        curr_invested = float(pt["net_invested"])
        if idx == 0:
            denom = curr_invested if curr_invested > 0.0 else 1.0
            r0 = (curr_assets - curr_invested) / denom
            nav = 1.0 + r0
        else:
            flow = curr_invested - prev_invested
            base = prev_assets + max(0.0, flow)
            if base > 0.0:
                step_ret = (curr_assets - prev_assets - flow) / base
                nav = nav * (1.0 + step_ret)
        pt["pnl_pct"] = round(nav - 1.0, 6)
        prev_assets = curr_assets
        prev_invested = curr_invested


def build_account_profit_curve(
    cfg: StrategyConfig,
    state: PortfolioState,
    quotes: dict[str, QuoteItem],
    cache_dir: str = DEFAULT_CACHE_DIR,
) -> dict:
    specs = list_all_specs(cfg)
    live_holdings_val = sum(state.holdings.get(s.code, 0) * quotes[s.code].price for s in specs)
    live_total_assets = round(live_holdings_val + state.available_cash, 2)
    has_acct = state.updated_at != "" or state.net_invested_capital != 0.0 or live_total_assets > 0.0
    live_net_invested = round(
        state.net_invested_capital if (state.updated_at != "" or state.net_invested_capital != 0.0) else live_total_assets,
        2,
    )

    if not has_acct or (live_total_assets <= 0.0 and len(state.history) == 0):
        return {
            "has_data": False,
            "mode": "empty",
            "points": [],
        }

    quote_stamp = max((quotes[s.code].quote_time for s in specs), default="")
    live_date = quote_stamp[:10] if len(quote_stamp) >= 10 else ""
    live_clock = quote_stamp[11:16] if len(quote_stamp) >= 16 else "最新"

    snaps: list[PortfolioSnapshot] = sorted(state.history, key=lambda x: x.saved_date)
    first_date = snaps[0].saved_date[:10] if snaps and len(snaps[0].saved_date) >= 10 else live_date

    # 建仓首日（尚无跨交易日序列）：展示建仓本金起点 -> 当日各次确认快照 -> 最新实时点
    if not first_date or first_date >= live_date:
        init_inv = round(snaps[0].net_invested, 2) if snaps else live_net_invested
        pts: list[dict] = [
            {
                "date": f"{live_date} 起点" if live_date else "建仓起点",
                "short_label": "建仓起点",
                "total_assets": init_inv,
                "net_invested": init_inv,
                "pnl": 0.0,
                "pnl_pct": 0.0,
                "note": "初始本金投入基准",
            }
        ]
        for idx, sn in enumerate(snaps, 1):
            t_label = sn.saved_date[11:16] if len(sn.saved_date) >= 16 else f"记录{idx}"
            pts.append(
                {
                    "date": sn.saved_date[:16],
                    "short_label": t_label,
                    "total_assets": round(sn.total_assets, 2),
                    "net_invested": round(sn.net_invested, 2),
                    "pnl": round(sn.total_assets - sn.net_invested, 2),
                    "pnl_pct": 0.0,
                    "note": sn.trade_summary or "确认更新持仓",
                }
            )
        pts.append(
            {
                "date": f"{live_date} {live_clock}".strip(),
                "short_label": f"最新 ({live_clock})",
                "total_assets": live_total_assets,
                "net_invested": live_net_invested,
                "pnl": round(live_total_assets - live_net_invested, 2),
                "pnl_pct": 0.0,
                "note": "当前最新盘口估值",
            }
        )
        _compute_unitized_pct_series(pts)
        return {
            "has_data": True,
            "mode": "intraday_first_day",
            "points": pts,
        }

    # 跨多个交易日：按每日最后生效的持仓快照与新浪场内收盘价逐日还原真实总资产与净收益
    close_df = _load_raw_close_frame(cfg, start_date=first_date, cache_dir=cache_dir)
    daily_snaps: dict[str, PortfolioSnapshot] = {}
    for sn in snaps:
        d_key = sn.saved_date[:10]
        daily_snaps[d_key] = sn
    sorted_snap_dates = sorted(daily_snaps.keys())
    last_snap_date = sorted_snap_dates[-1] if sorted_snap_dates else first_date

    pts = [
        {
            "date": f"{first_date} 起点",
            "short_label": "起点",
            "total_assets": round(snaps[0].net_invested, 2) if snaps else live_net_invested,
            "net_invested": round(snaps[0].net_invested, 2) if snaps else live_net_invested,
            "pnl": 0.0,
            "pnl_pct": 0.0,
            "note": "初始投入基准",
        }
    ]

    active_snap: PortfolioSnapshot | None = None
    for dt_idx in close_df.index:
        d_str = dt_idx.strftime("%Y-%m-%d")
        if d_str >= live_date:
            continue
        for sd in sorted_snap_dates:
            if sd <= d_str:
                active_snap = daily_snaps[sd]
        if active_snap is None:
            continue

        row_prices = close_df.loc[dt_idx]
        if len(active_snap.holdings) > 0:
            day_val = sum(active_snap.holdings.get(s.code, 0) * float(row_prices[s.code]) for s in specs)
            day_assets = round(day_val + active_snap.available_cash, 2)
            day_inv = round(active_snap.net_invested, 2)
        elif d_str >= last_snap_date:
            day_val = sum(state.holdings.get(s.code, 0) * float(row_prices[s.code]) for s in specs)
            day_assets = round(day_val + state.available_cash, 2)
            day_inv = live_net_invested
        else:
            day_assets = round(active_snap.total_assets, 2)
            day_inv = round(active_snap.net_invested, 2)

        note_txt = daily_snaps[d_str].trade_summary if d_str in daily_snaps else "收盘持仓估值"
        pts.append(
            {
                "date": d_str,
                "short_label": d_str[5:],
                "total_assets": day_assets,
                "net_invested": day_inv,
                "pnl": round(day_assets - day_inv, 2),
                "pnl_pct": 0.0,
                "note": note_txt,
            }
        )

    pts.append(
        {
            "date": f"{live_date} {live_clock}".strip(),
            "short_label": live_date[5:] if live_date else "最新",
            "total_assets": live_total_assets,
            "net_invested": live_net_invested,
            "pnl": round(live_total_assets - live_net_invested, 2),
            "pnl_pct": 0.0,
            "note": "当前最新盘口估值",
        }
    )
    _compute_unitized_pct_series(pts)
    return {
        "has_data": True,
        "mode": "daily",
        "points": pts,
    }


def build_benchmark_12y_curve(bt: BacktestResult, base_capital: float = 10000.0) -> dict:
    ref_cap = round(base_capital if base_capital > 0.0 else 10000.0, 2)
    sub = bt.net_returns[bt.net_returns.index >= "2015-01-01"]
    cum = (1.0 + sub).cumprod()
    monthly = cum.groupby([cum.index.year, cum.index.month]).tail(1)
    if cum.index[-1] not in monthly.index:
        monthly = pd.concat([monthly, cum.iloc[[-1]]])

    pts: list[dict] = [
        {
            "date": "2015-01 起点",
            "short_label": "2015-01",
            "total_assets": ref_cap,
            "net_invested": ref_cap,
            "pnl": 0.0,
            "pnl_pct": 0.0,
            "note": f"按 ¥{ref_cap:,.0f} 初始本金模拟策略起点",
        }
    ]
    for dt_idx, nav_val in monthly.items():
        nav_f = float(nav_val)
        d_str = dt_idx.strftime("%Y-%m-%d")
        assets = round(ref_cap * nav_f, 2)
        pts.append(
            {
                "date": d_str,
                "short_label": d_str[:7],
                "total_assets": assets,
                "net_invested": ref_cap,
                "pnl": round(assets - ref_cap, 2),
                "pnl_pct": round(nav_f - 1.0, 6),
                "note": "策略月度历史复利净值",
            }
        )
    return {
        "has_data": True,
        "base_capital": ref_cap,
        "points": pts,
    }
