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
    return pd.DataFrame(series_map).sort_index().ffill().dropna()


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


def _aggregate_daily_points(daily_pts: list[dict], period: str) -> list[dict]:
    if not daily_pts or len(daily_pts) <= 2:
        return list(daily_pts)
    origin = daily_pts[0]
    bucket_map: dict[str, dict] = {}
    bucket_order: list[str] = []
    for pt in daily_pts[1:]:
        raw_d = str(pt["date"])
        key = raw_d[:7] if period == "monthly" else raw_d[:4]
        if key not in bucket_map:
            bucket_order.append(key)
        copied = dict(pt)
        copied["short_label"] = key
        bucket_map[key] = copied
    return [dict(origin)] + [bucket_map[k] for k in bucket_order]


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
            "points": [],
            "series": {"daily": [], "monthly": [], "yearly": []},
        }

    quote_stamp = max((quotes[s.code].quote_time for s in specs), default="")
    live_date = quote_stamp[:10] if len(quote_stamp) >= 10 else "最新日"

    snaps: list[PortfolioSnapshot] = sorted(state.history, key=lambda x: x.saved_date)
    first_date = snaps[0].saved_date[:10] if snaps and len(snaps[0].saved_date) >= 10 else live_date
    init_inv = round(snaps[0].net_invested, 2) if snaps else live_net_invested

    # 严格按日度为单位（不生成日内分时节点）：起点为投入本金基准，其后每一交易日仅保留当日收盘/最新一个点
    daily_pts: list[dict] = [
        {
            "date": f"{first_date} 投入基准",
            "short_label": "建仓基准",
            "total_assets": init_inv,
            "net_invested": init_inv,
            "pnl": 0.0,
            "pnl_pct": 0.0,
            "note": "投入本金起算点",
        }
    ]

    if first_date and first_date < live_date:
        close_df = _load_raw_close_frame(cfg, start_date=first_date, cache_dir=cache_dir)
        daily_snaps: dict[str, PortfolioSnapshot] = {}
        for sn in snaps:
            daily_snaps[sn.saved_date[:10]] = sn
        sorted_snap_dates = sorted(daily_snaps.keys())
        last_snap_date = sorted_snap_dates[-1] if sorted_snap_dates else first_date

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

            daily_pts.append(
                {
                    "date": d_str,
                    "short_label": d_str[5:],
                    "total_assets": day_assets,
                    "net_invested": day_inv,
                    "pnl": round(day_assets - day_inv, 2),
                    "pnl_pct": 0.0,
                    "note": "当日收盘估值",
                }
            )

    daily_pts.append(
        {
            "date": live_date,
            "short_label": live_date[5:] if len(live_date) >= 10 else live_date,
            "total_assets": live_total_assets,
            "net_invested": live_net_invested,
            "pnl": round(live_total_assets - live_net_invested, 2),
            "pnl_pct": 0.0,
            "note": "当日最新估值",
        }
    )
    _compute_unitized_pct_series(daily_pts)

    monthly_pts = _aggregate_daily_points(daily_pts, "monthly")
    yearly_pts = _aggregate_daily_points(daily_pts, "yearly")

    return {
        "has_data": True,
        "points": daily_pts,
        "series": {
            "daily": daily_pts,
            "monthly": monthly_pts,
            "yearly": yearly_pts,
        },
    }


def build_benchmark_12y_curve(bt: BacktestResult, base_capital: float = 10000.0) -> dict:
    ref_cap = round(base_capital if base_capital > 0.0 else 10000.0, 2)
    sub = bt.net_returns[bt.net_returns.index >= "2015-01-01"]
    cum = (1.0 + sub).cumprod()

    def _to_points(series_nav: pd.Series, start_label: str, fmt_kind: str) -> list[dict]:
        base_nav = float(series_nav.iloc[0]) if len(series_nav) > 0 else 1.0
        pts: list[dict] = [
            {
                "date": f"{start_label} 投入基准",
                "short_label": start_label,
                "total_assets": ref_cap,
                "net_invested": ref_cap,
                "pnl": 0.0,
                "pnl_pct": 0.0,
                "note": f"按 ¥{ref_cap:,.0f} 本金起算",
            }
        ]
        for dt_idx, raw_nav in series_nav.items():
            rel_nav = float(raw_nav) / base_nav if fmt_kind == "daily_1y" else float(raw_nav)
            d_str = dt_idx.strftime("%Y-%m-%d")
            if fmt_kind == "daily_1y":
                s_lbl = d_str[5:]
            elif fmt_kind == "monthly":
                s_lbl = d_str[:7]
            else:
                s_lbl = d_str[:4]
            assets = round(ref_cap * rel_nav, 2)
            pts.append(
                {
                    "date": d_str,
                    "short_label": s_lbl,
                    "total_assets": assets,
                    "net_invested": ref_cap,
                    "pnl": round(assets - ref_cap, 2),
                    "pnl_pct": round(rel_nav - 1.0, 6),
                    "note": "策略历史复利净值",
                }
            )
        return pts

    # 日维度展示近1年约243个交易日，月维度展示近12年144个月，年维度展示近12年逐年表现
    recent_1y = cum.iloc[-245:] if len(cum) > 245 else cum
    monthly = cum.groupby([cum.index.year, cum.index.month]).tail(1)
    if cum.index[-1] not in monthly.index:
        monthly = pd.concat([monthly, cum.iloc[[-1]]])
    yearly = cum.groupby(cum.index.year).tail(1)
    if cum.index[-1] not in yearly.index:
        yearly = pd.concat([yearly, cum.iloc[[-1]]])

    daily_pts = _to_points(recent_1y, recent_1y.index[0].strftime("%Y-%m-%d")[5:], "daily_1y")
    monthly_pts = _to_points(monthly, "2015-01", "monthly")
    yearly_pts = _to_points(yearly, "2015", "yearly")

    return {
        "has_data": True,
        "base_capital": ref_cap,
        "points": monthly_pts,
        "series": {
            "daily": daily_pts,
            "monthly": monthly_pts,
            "yearly": yearly_pts,
        },
    }
