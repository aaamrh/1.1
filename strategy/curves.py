import os
import numpy as np
import pandas as pd
from strategy.config import AssetSpec, StrategyConfig
from strategy.data import (
    DEFAULT_CACHE_DIR,
    QuoteItem,
    fetch_live_quotes,
    fetch_sina_close,
    load_live_merged_ret,
)
from strategy.engine import BacktestResult
from strategy.portfolio import PortfolioSnapshot, PortfolioState, list_all_specs

HS300_SPEC = AssetSpec(code="510300", name="沪深300ETF", exchange_prefix="sh")


def load_hs300_full_return_series(cache_dir: str = DEFAULT_CACHE_DIR) -> pd.Series:
    p_idx = os.path.join(cache_dir, "idx_sh000300.csv")
    r_etf = load_live_merged_ret("510300", "sh", cache_dir)
    if not os.path.exists(p_idx):
        return r_etf.sort_index()
    df_idx = pd.read_csv(p_idx)
    df_idx["d"] = pd.to_datetime(df_idx["date"]).astype("datetime64[ns]")
    r_idx = df_idx.sort_values("d").drop_duplicates("d").set_index("d")["close"].pct_change().fillna(0.0)
    all_dates = r_idx.index.union(r_etf.index).sort_values()
    s1 = r_idx.reindex(all_dates).fillna(0.0)
    s2 = r_etf.reindex(all_dates).fillna(0.0)
    return pd.Series(
        np.where(all_dates < pd.Timestamp("2012-06-01"), s1.values, s2.values),
        index=all_dates,
    )


def fetch_hs300_quote(cache_dir: str = DEFAULT_CACHE_DIR, use_live: bool = True) -> QuoteItem:
    if use_live:
        live_map = fetch_live_quotes((HS300_SPEC,))
        if "510300" in live_map:
            return live_map["510300"]
    s_close = fetch_sina_close("510300", "sh", cache_dir)
    p = float(s_close.iloc[-1])
    prev_p = float(s_close.iloc[-2]) if len(s_close) > 1 else p
    chg = (p - prev_p) / prev_p if prev_p > 0.0 else 0.0
    dt_str = s_close.index[-1].strftime("%Y-%m-%d") + " 15:00:00"
    return QuoteItem(
        code="510300",
        name="沪深300ETF",
        price=p,
        prev_close=prev_p,
        day_change_pct=chg,
        quote_time=dt_str,
    )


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


def _compute_unitized_pct_series(points: list[dict], assets_key: str, pct_key: str) -> None:
    if not points:
        return
    nav = 1.0
    prev_assets = float(points[0]["net_invested"])
    prev_invested = float(points[0]["net_invested"])
    for idx, pt in enumerate(points):
        curr_assets = float(pt[assets_key])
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
        pt[pct_key] = round(nav - 1.0, 6)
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


def build_profit_calendar(daily_pts: list[dict]) -> dict:
    if not daily_pts or len(daily_pts) < 2:
        return {"months": {}, "month_keys": [], "years": []}

    months_map: dict[str, dict] = {}
    years_map: dict[str, dict] = {}

    prev_assets = float(daily_pts[0]["total_assets"])
    prev_inv = float(daily_pts[0]["net_invested"])

    for pt in daily_pts[1:]:
        d_str = str(pt["date"])[:10]
        if len(d_str) < 10 or "-" not in d_str:
            continue
        curr_assets = float(pt["total_assets"])
        curr_inv = float(pt["net_invested"])
        flow = curr_inv - prev_inv
        day_pnl = round((curr_assets - prev_assets) - flow, 2)
        denom = prev_assets + max(0.0, flow)
        day_ret = (day_pnl / denom) if denom > 0.0 else 0.0

        prev_assets = curr_assets
        prev_inv = curr_inv

        ym = d_str[:7]
        yy = d_str[:4]
        dd = int(d_str[8:10])
        mm = int(d_str[5:7])

        if ym not in months_map:
            months_map[ym] = {
                "month": ym,
                "year": yy,
                "month_num": mm,
                "pnl": 0.0,
                "nav_factor": 1.0,
                "win_days": 0,
                "loss_days": 0,
                "days": {},
            }
        m_obj = months_map[ym]
        m_obj["pnl"] = round(m_obj["pnl"] + day_pnl, 2)
        m_obj["nav_factor"] = m_obj["nav_factor"] * (1.0 + day_ret)
        if day_pnl > 0.005:
            m_obj["win_days"] += 1
        elif day_pnl < -0.005:
            m_obj["loss_days"] += 1
        m_obj["days"][str(dd)] = {
            "date": d_str,
            "day": dd,
            "pnl": day_pnl,
            "pnl_pct": round(day_ret, 6),
            "total_assets": curr_assets,
        }

        if yy not in years_map:
            years_map[yy] = {
                "year": yy,
                "pnl": 0.0,
                "nav_factor": 1.0,
            }
        y_obj = years_map[yy]
        y_obj["pnl"] = round(y_obj["pnl"] + day_pnl, 2)
        y_obj["nav_factor"] = y_obj["nav_factor"] * (1.0 + day_ret)

    month_keys = sorted(months_map.keys())
    clean_months: dict[str, dict] = {}
    for mk in month_keys:
        mo = months_map[mk]
        clean_months[mk] = {
            "month": mo["month"],
            "year": mo["year"],
            "month_num": mo["month_num"],
            "pnl": mo["pnl"],
            "pnl_pct": round(mo["nav_factor"] - 1.0, 6),
            "win_days": mo["win_days"],
            "loss_days": mo["loss_days"],
            "days": mo["days"],
        }

    clean_years: list[dict] = []
    for yk in sorted(years_map.keys()):
        yo = years_map[yk]
        y_months = []
        for m_idx in range(1, 13):
            mk = f"{yk}-{m_idx:02d}"
            if mk in clean_months:
                cm = clean_months[mk]
                y_months.append(
                    {
                        "month_num": m_idx,
                        "key": mk,
                        "has_data": True,
                        "pnl": cm["pnl"],
                        "pnl_pct": cm["pnl_pct"],
                    }
                )
            else:
                y_months.append(
                    {
                        "month_num": m_idx,
                        "key": mk,
                        "has_data": False,
                        "pnl": 0.0,
                        "pnl_pct": 0.0,
                    }
                )
        clean_years.append(
            {
                "year": yk,
                "pnl": yo["pnl"],
                "pnl_pct": round(yo["nav_factor"] - 1.0, 6),
                "months": y_months,
            }
        )

    return {
        "months": clean_months,
        "month_keys": month_keys,
        "years": clean_years,
    }


def build_account_profit_curve(
    cfg: StrategyConfig,
    state: PortfolioState,
    quotes: dict[str, QuoteItem],
    cache_dir: str = DEFAULT_CACHE_DIR,
    hs300_quote: QuoteItem | None = None,
    hs300_rets: pd.Series | None = None,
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
            "calendar": {"months": {}, "month_keys": [], "years": []},
        }

    q300 = hs300_quote if hs300_quote is not None else fetch_hs300_quote(cache_dir=cache_dir, use_live=False)
    r300_series = hs300_rets if hs300_rets is not None else load_hs300_full_return_series(cache_dir)

    quote_stamp = max((quotes[s.code].quote_time for s in specs), default="")
    live_date = quote_stamp[:10] if len(quote_stamp) >= 10 else "最新日"

    snaps: list[PortfolioSnapshot] = sorted(state.history, key=lambda x: x.saved_date)
    first_date = snaps[0].saved_date[:10] if snaps and len(snaps[0].saved_date) >= 10 else live_date
    init_inv = round(snaps[0].net_invested, 2) if snaps else live_net_invested

    daily_pts: list[dict] = [
        {
            "date": f"{first_date} 投入基准",
            "short_label": "建仓基准",
            "total_assets": init_inv,
            "net_invested": init_inv,
            "pnl": 0.0,
            "pnl_pct": 0.0,
            "hs300_assets": init_inv,
            "hs300_pnl": 0.0,
            "hs300_pnl_pct": 0.0,
            "note": "投入本金起算点",
        }
    ]

    shadow_300_assets = init_inv
    prev_inv_track = init_inv

    if first_date and first_date < live_date:
        close_df = _load_raw_close_frame(cfg, start_date=first_date, cache_dir=cache_dir)
        daily_snaps: dict[str, PortfolioSnapshot] = {}
        for sn in snaps:
            daily_snaps[sn.saved_date[:10]] = sn
        sorted_snap_dates = sorted(daily_snaps.keys())
        last_snap_date = sorted_snap_dates[-1] if sorted_snap_dates else first_date

        active_snap: PortfolioSnapshot | None = None
        started_300 = False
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

            flow = day_inv - prev_inv_track
            r_day_300 = float(r300_series.loc[dt_idx]) if (started_300 and dt_idx in r300_series.index) else 0.0
            started_300 = True
            shadow_300_assets = max(
                0.0,
                (shadow_300_assets + max(0.0, flow)) * (1.0 + r_day_300) + min(0.0, flow),
            )
            prev_inv_track = day_inv

            daily_pts.append(
                {
                    "date": d_str,
                    "short_label": d_str[5:],
                    "total_assets": day_assets,
                    "net_invested": day_inv,
                    "pnl": round(day_assets - day_inv, 2),
                    "pnl_pct": 0.0,
                    "hs300_assets": round(shadow_300_assets, 2),
                    "hs300_pnl": round(shadow_300_assets - day_inv, 2),
                    "hs300_pnl_pct": 0.0,
                    "note": "当日收盘估值",
                }
            )

    flow_live = live_net_invested - prev_inv_track
    r_live_300 = float(q300.day_change_pct)
    shadow_300_live = round(
        max(0.0, (shadow_300_assets + max(0.0, flow_live)) * (1.0 + r_live_300) + min(0.0, flow_live)),
        2,
    )

    daily_pts.append(
        {
            "date": live_date,
            "short_label": live_date[5:] if len(live_date) >= 10 else live_date,
            "total_assets": live_total_assets,
            "net_invested": live_net_invested,
            "pnl": round(live_total_assets - live_net_invested, 2),
            "pnl_pct": 0.0,
            "hs300_assets": shadow_300_live,
            "hs300_pnl": round(shadow_300_live - live_net_invested, 2),
            "hs300_pnl_pct": 0.0,
            "note": "当日最新估值",
        }
    )
    _compute_unitized_pct_series(daily_pts, "total_assets", "pnl_pct")
    _compute_unitized_pct_series(daily_pts, "hs300_assets", "hs300_pnl_pct")

    monthly_pts = _aggregate_daily_points(daily_pts, "monthly")
    yearly_pts = _aggregate_daily_points(daily_pts, "yearly")
    cal_data = build_profit_calendar(daily_pts)

    return {
        "has_data": True,
        "points": daily_pts,
        "series": {
            "daily": daily_pts,
            "monthly": monthly_pts,
            "yearly": yearly_pts,
        },
        "calendar": cal_data,
    }


def build_benchmark_12y_curve(
    bt: BacktestResult,
    base_capital: float = 10000.0,
    cache_dir: str = DEFAULT_CACHE_DIR,
    hs300_rets: pd.Series | None = None,
) -> dict:
    ref_cap = round(base_capital if base_capital > 0.0 else 10000.0, 2)
    sub = bt.net_returns[bt.net_returns.index >= "2015-01-01"]
    cum_strat = (1.0 + sub).cumprod()

    r300_all = hs300_rets if hs300_rets is not None else load_hs300_full_return_series(cache_dir)
    r300_sub = r300_all.reindex(sub.index).fillna(0.0)
    cum_300 = (1.0 + r300_sub).cumprod()

    def _to_points(s_strat: pd.Series, s_300: pd.Series, start_label: str, fmt_kind: str) -> list[dict]:
        base_s = float(s_strat.iloc[0]) if len(s_strat) > 0 and fmt_kind == "daily_1y" else 1.0
        base_h = float(s_300.iloc[0]) if len(s_300) > 0 and fmt_kind == "daily_1y" else 1.0
        pts: list[dict] = [
            {
                "date": f"{start_label} 投入基准",
                "short_label": start_label,
                "total_assets": ref_cap,
                "net_invested": ref_cap,
                "pnl": 0.0,
                "pnl_pct": 0.0,
                "hs300_assets": ref_cap,
                "hs300_pnl": 0.0,
                "hs300_pnl_pct": 0.0,
                "note": f"按 ¥{ref_cap:,.0f} 本金起算",
            }
        ]
        for dt_idx in s_strat.index:
            rel_s = float(s_strat.loc[dt_idx]) / base_s
            rel_h = float(s_300.loc[dt_idx]) / base_h
            d_str = dt_idx.strftime("%Y-%m-%d")
            if fmt_kind == "daily_1y":
                s_lbl = d_str[5:]
            elif fmt_kind == "monthly":
                s_lbl = d_str[:7]
            else:
                s_lbl = d_str[:4]
            assets_s = round(ref_cap * rel_s, 2)
            assets_h = round(ref_cap * rel_h, 2)
            pts.append(
                {
                    "date": d_str,
                    "short_label": s_lbl,
                    "total_assets": assets_s,
                    "net_invested": ref_cap,
                    "pnl": round(assets_s - ref_cap, 2),
                    "pnl_pct": round(rel_s - 1.0, 6),
                    "hs300_assets": assets_h,
                    "hs300_pnl": round(assets_h - ref_cap, 2),
                    "hs300_pnl_pct": round(rel_h - 1.0, 6),
                    "note": "历史复利对比",
                }
            )
        return pts

    recent_1y_s = cum_strat.iloc[-245:] if len(cum_strat) > 245 else cum_strat
    recent_1y_h = cum_300.reindex(recent_1y_s.index)

    monthly_s = cum_strat.groupby([cum_strat.index.year, cum_strat.index.month]).tail(1)
    if cum_strat.index[-1] not in monthly_s.index:
        monthly_s = pd.concat([monthly_s, cum_strat.iloc[[-1]]])
    monthly_h = cum_300.reindex(monthly_s.index)

    yearly_s = cum_strat.groupby(cum_strat.index.year).tail(1)
    if cum_strat.index[-1] not in yearly_s.index:
        yearly_s = pd.concat([yearly_s, cum_strat.iloc[[-1]]])
    yearly_h = cum_300.reindex(yearly_s.index)

    daily_pts = _to_points(recent_1y_s, recent_1y_h, recent_1y_s.index[0].strftime("%Y-%m-%d")[5:], "daily_1y")
    full_12y_daily_pts = _to_points(cum_strat, cum_300, "2015-01-01", "monthly")
    monthly_pts = _to_points(monthly_s, monthly_h, "2015-01", "monthly")
    yearly_pts = _to_points(yearly_s, yearly_h, "2015", "yearly")
    bench_calendar = build_profit_calendar(full_12y_daily_pts)

    return {
        "has_data": True,
        "base_capital": ref_cap,
        "points": monthly_pts,
        "series": {
            "daily": daily_pts,
            "monthly": monthly_pts,
            "yearly": yearly_pts,
        },
        "calendar": bench_calendar,
    }
