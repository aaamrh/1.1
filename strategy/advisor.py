from dataclasses import dataclass
from strategy.config import AssetSpec, StrategyConfig
from strategy.data import DEFAULT_CACHE_DIR, fetch_sina_close
from strategy.engine import BacktestResult


@dataclass
class AllocationLine:
    code: str
    name: str
    target_weight: float
    latest_price: float
    suggested_shares: int
    suggested_lots: int
    estimated_amount: float
    stop_price: float | None
    note: str


@dataclass
class ExecutionPlan:
    as_of_date: str
    version: str
    capital: float
    lines: list[AllocationLine]


def generate_execution_plan(
    bt: BacktestResult,
    capital: float = 0.0,
    user_held_code: str = "",
    cache_dir: str = DEFAULT_CACHE_DIR,
) -> ExecutionPlan:
    cfg: StrategyConfig = bt.config
    t_last = len(bt.prices) - 1
    as_of = bt.prices.index[t_last].strftime("%Y-%m-%d")

    trend_specs: dict[str, AssetSpec] = {a.code: a for a in cfg.trend_candidates}
    if user_held_code == "NONE":
        eff_held = None
    elif user_held_code in trend_specs:
        eff_held = user_held_code
    else:
        eff_held = bt.final_held_code

    valid: list[tuple[str, float]] = []
    for code in trend_specs:
        mv = float(bt.momentum[code].iloc[t_last])
        if mv > 0.0 and float(bt.prices[code].iloc[t_last]) > float(bt.moving_avg[code].iloc[t_last]):
            valid.append((code, mv))
    valid.sort(key=lambda x: x[1], reverse=True)

    raw_items: list[tuple[AssetSpec, float, float | None, str]] = [
        (cfg.core_dividend, cfg.core_dividend_weight, None, "长期持有收取分红，不做破线卖出")
    ]

    if valid:
        if (
            eff_held is not None
            and any(c == eff_held for c, _ in valid)
            and (valid[0][1] - float(bt.momentum[eff_held].iloc[t_last]) < cfg.switch_buffer)
        ):
            chosen = eff_held
        else:
            chosen = valid[0][0]

        v = max(float(bt.volatility[chosen].iloc[t_last]), cfg.vol_floor)
        rw = min(cfg.max_trend_weight, cfg.target_vol / v)
        spec_c = trend_specs[chosen]
        p_close = float(fetch_sina_close(spec_c.code, spec_c.exchange_prefix, cache_dir).iloc[-1])
        stop_p = p_close * (
            (float(bt.moving_avg[chosen].iloc[t_last]) * cfg.stop_ma_ratio) / float(bt.prices[chosen].iloc[t_last])
        )
        note = f"当前价格 {p_close:.3f} 元，手机APP设置提醒: 收盘跌破 {stop_p:.3f} 元则重新运行程序更换持仓"
        raw_items.append((spec_c, rw, stop_p, note))
        bond_w = 1.0 - cfg.core_dividend_weight - rw
    else:
        bond_w = 1.0 - cfg.core_dividend_weight

    raw_items.append((cfg.defensive_bond, bond_w, None, "收取利息防守持仓"))

    lines: list[AllocationLine] = []
    for spec, weight, stop_p, note in raw_items:
        latest_p = float(fetch_sina_close(spec.code, spec.exchange_prefix, cache_dir).iloc[-1])
        if capital > 0.0:
            lots = int((capital * weight) // (latest_p * 100.0))
            shares = lots * 100
            amt = shares * latest_p
        else:
            lots = 0
            shares = 0
            amt = 0.0
        lines.append(
            AllocationLine(
                code=spec.code,
                name=spec.name,
                target_weight=weight,
                latest_price=latest_p,
                suggested_shares=shares,
                suggested_lots=lots,
                estimated_amount=amt,
                stop_price=stop_p,
                note=note,
            )
        )

    return ExecutionPlan(as_of_date=as_of, version=cfg.version, capital=capital, lines=lines)
