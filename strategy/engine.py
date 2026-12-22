from dataclasses import dataclass
import numpy as np
import pandas as pd
from strategy.config import StrategyConfig


@dataclass
class PeriodMetrics:
    label: str
    start_date: str
    end_date: str
    cagr: float
    annual_vol: float
    max_drawdown: float
    sharpe: float
    win_years: int
    total_years: int
    rolling_1y_win_rate: float


@dataclass
class TradeRound:
    code: str
    name: str
    entry_date: str
    entry_weight: float
    exit_date: str
    exit_reason: str
    asset_return: float
    adjustments: list[str]


@dataclass
class BacktestResult:
    config: StrategyConfig
    net_returns: pd.Series
    weights_history: pd.DataFrame
    turnovers: pd.Series
    prices: pd.DataFrame
    momentum: pd.DataFrame
    moving_avg: pd.DataFrame
    volatility: pd.DataFrame
    final_held_code: str | None
    trade_rounds: list[TradeRound]


def select_trend_target(
    t: int,
    curr_held_idx: int | None,
    trend_indices: list[int],
    dlv_idx: int,
    bond_idx: int,
    n_assets: int,
    pmat: np.ndarray,
    mmat: np.ndarray,
    mamat: np.ndarray,
    vmat: np.ndarray,
    cfg: StrategyConfig,
) -> tuple[int | None, np.ndarray]:
    valid: list[tuple[int, float]] = []
    for idx in trend_indices:
        mv = float(mmat[t, idx])
        if mv > 0.0 and float(pmat[t, idx]) > float(mamat[t, idx]):
            valid.append((idx, mv))
    valid.sort(key=lambda x: x[1], reverse=True)

    tw = np.zeros(n_assets)
    tw[dlv_idx] = cfg.core_dividend_weight
    if not valid:
        tw[bond_idx] = 1.0 - cfg.core_dividend_weight
        return None, tw

    if (
        curr_held_idx is not None
        and any(x[0] == curr_held_idx for x in valid)
        and (valid[0][1] - float(mmat[t, curr_held_idx]) < cfg.switch_buffer)
    ):
        sel = curr_held_idx
    else:
        sel = valid[0][0]

    v = max(float(vmat[t, sel]), cfg.vol_floor)
    wi = min(cfg.max_trend_weight, cfg.target_vol / v)
    tw[sel] = wi
    tw[bond_idx] = 1.0 - cfg.core_dividend_weight - wi
    return sel, tw


def run_backtest(df_rets: pd.DataFrame, cfg: StrategyConfig) -> BacktestResult:
    prices = (1.0 + df_rets).cumprod()
    vol_df = df_rets.rolling(cfg.vol_window).std() * np.sqrt(cfg.trading_days_per_year)
    mom_df = prices / prices.shift(cfg.trend_window) - 1.0
    ma_df = prices.rolling(cfg.trend_window).mean()
    month_ends = set(df_rets.groupby([df_rets.index.year, df_rets.index.month]).tail(1).index)

    cols = list(df_rets.columns)
    cidx = {c: i for i, c in enumerate(cols)}
    dlv_i = cidx[cfg.core_dividend.code]
    bond_i = cidx[cfg.defensive_bond.code]
    trend_map = {a.code: a.name for a in cfg.trend_candidates}
    trend_indices = [cidx[a.code] for a in cfg.trend_candidates]

    n_d, n_a = df_rets.shape
    rmat = df_rets.values
    pmat = prices.values
    vmat = vol_df.values
    mmat = mom_df.values
    mamat = ma_df.values

    curr_w = np.zeros(n_a)
    curr_w[dlv_i] = cfg.core_dividend_weight
    curr_w[bond_i] = 1.0 - cfg.core_dividend_weight

    pending_w: np.ndarray | None = None
    pending_held: int | None = None
    pending_reason = ""
    signal_held: int | None = None
    exec_held: int | None = None

    pr = np.zeros(n_d)
    to = np.zeros(n_d)
    w_hist = np.zeros((n_d, n_a))

    rounds: list[TradeRound] = []
    active_round: dict | None = None
    warmup = max(cfg.trend_window, cfg.vol_window) + 2

    for t in range(warmup, n_d):
        dt_str = df_rets.index[t].strftime("%Y-%m-%d")
        if pending_w is not None:
            diff = float(np.abs(pending_w - curr_w).sum())
            if diff > 1e-6:
                to[t] = diff
                new_code = cols[pending_held] if pending_held is not None else None
                old_code = cols[exec_held] if exec_held is not None else None
                if new_code != old_code:
                    if active_round is not None and old_code is not None:
                        ret_val = float(pmat[t, exec_held]) / active_round["entry_nav"] - 1.0
                        rounds.append(
                            TradeRound(
                                code=active_round["code"],
                                name=active_round["name"],
                                entry_date=active_round["entry_date"],
                                entry_weight=active_round["entry_weight"],
                                exit_date=dt_str,
                                exit_reason=pending_reason,
                                asset_return=ret_val,
                                adjustments=active_round["adjustments"],
                            )
                        )
                    active_round = None
                    if new_code is not None and pending_held is not None:
                        active_round = {
                            "code": new_code,
                            "name": trend_map[new_code],
                            "entry_date": dt_str,
                            "entry_weight": float(pending_w[pending_held]),
                            "entry_nav": float(pmat[t, pending_held]),
                            "adjustments": [],
                        }
                elif new_code is not None and active_round is not None and pending_held is not None:
                    active_round["adjustments"].append(f"{dt_str}调整至{pending_w[pending_held]*100:.0f}%")

                curr_w = pending_w.copy()
                exec_held = pending_held
            pending_w = None

        w_hist[t] = curr_w
        rv = rmat[t]
        port_r = float(np.dot(curr_w, rv))
        pr[t] = port_r
        curr_w = curr_w * (1.0 + rv) / (1.0 + port_r)

        if df_rets.index[t] in month_ends:
            new_sel, tw = select_trend_target(
                t, signal_held, trend_indices, dlv_i, bond_i, n_a, pmat, mmat, mamat, vmat, cfg
            )
            if new_sel == signal_held and float(np.abs(tw - curr_w).sum()) < cfg.drift_tolerance:
                pass
            else:
                signal_held = new_sel
                pending_w = tw
                pending_held = new_sel
                pending_reason = "月末换出"
        elif signal_held is not None:
            if float(pmat[t, signal_held]) < float(mamat[t, signal_held]) * cfg.stop_ma_ratio:
                new_sel, tw = select_trend_target(
                    t, None, trend_indices, dlv_i, bond_i, n_a, pmat, mmat, mamat, vmat, cfg
                )
                signal_held = new_sel
                pending_w = tw
                pending_held = new_sel
                pending_reason = "破线保护"

    net_ret = pd.Series(pr - to * (cfg.cost_bps / 10000.0), index=df_rets.index)
    final_code = cols[signal_held] if signal_held is not None else None
    return BacktestResult(
        config=cfg,
        net_returns=net_ret,
        weights_history=pd.DataFrame(w_hist, index=df_rets.index, columns=cols),
        turnovers=pd.Series(to, index=df_rets.index),
        prices=prices,
        momentum=mom_df,
        moving_avg=ma_df,
        volatility=vol_df,
        final_held_code=final_code,
        trade_rounds=rounds,
    )


def evaluate_period(result: BacktestResult, start_dt: str, end_dt: str, label: str) -> PeriodMetrics:
    sub = result.net_returns[(result.net_returns.index >= start_dt) & (result.net_returns.index <= end_dt)]
    yrs = (sub.index[-1] - sub.index[0]).days / 365.25
    cum = (1.0 + sub).cumprod()
    cagr = float(cum.iloc[-1] ** (1.0 / yrs) - 1.0)
    vol = float(sub.std() * np.sqrt(result.config.trading_days_per_year))
    mdd = float((cum / cum.cummax() - 1.0).min())
    sharpe = (cagr - 0.02) / vol
    yr_r = (1.0 + sub).resample("YE").prod() - 1.0
    roll_w = result.config.trading_days_per_year
    r1y = float(((cum / cum.shift(roll_w) - 1.0).dropna() > 0).mean())
    return PeriodMetrics(
        label=label,
        start_date=sub.index[0].strftime("%Y-%m-%d"),
        end_date=sub.index[-1].strftime("%Y-%m-%d"),
        cagr=cagr,
        annual_vol=vol,
        max_drawdown=mdd,
        sharpe=sharpe,
        win_years=int((yr_r > 0).sum()),
        total_years=len(yr_r),
        rolling_1y_win_rate=r1y,
    )
