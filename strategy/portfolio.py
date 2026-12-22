from dataclasses import asdict, dataclass
import datetime
import json
import os
from strategy.advisor import generate_execution_plan
from strategy.config import AssetSpec, StrategyConfig
from strategy.data import DEFAULT_CACHE_DIR, fetch_sina_close
from strategy.engine import BacktestResult

DEFAULT_PORTFOLIO_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "portfolio.json",
)


@dataclass
class PortfolioState:
    holdings: dict[str, int]
    available_cash: float
    updated_at: str = ""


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
    version: str
    status: str
    headline: str
    holdings_value: float
    available_cash: float
    total_capital: float
    sells: list[OrderAction]
    buys: list[OrderAction]
    stop_alert_code: str | None
    stop_alert_name: str | None
    stop_alert_price: float | None
    projected_holdings: dict[str, int]
    projected_cash: float
    rows: list[PositionRow]

    def to_dict(self) -> dict:
        return asdict(self)


def list_all_specs(cfg: StrategyConfig) -> tuple[AssetSpec, ...]:
    return (cfg.core_dividend, *cfg.trend_candidates, cfg.defensive_bond)


def load_portfolio(cfg: StrategyConfig, path: str = DEFAULT_PORTFOLIO_PATH) -> PortfolioState:
    specs = list_all_specs(cfg)
    default_holdings = {s.code: 0 for s in specs}
    if not os.path.exists(path):
        return PortfolioState(holdings=default_holdings, available_cash=0.0, updated_at="")
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    loaded_h = raw.get("holdings", {})
    merged_h = {s.code: max(0, int(loaded_h.get(s.code, 0))) for s in specs}
    cash = max(0.0, float(raw.get("available_cash", 0.0)))
    updated = str(raw.get("updated_at", ""))
    return PortfolioState(holdings=merged_h, available_cash=cash, updated_at=updated)


def save_portfolio(
    cfg: StrategyConfig,
    holdings: dict[str, int],
    available_cash: float,
    path: str = DEFAULT_PORTFOLIO_PATH,
) -> PortfolioState:
    specs = list_all_specs(cfg)
    clean_h = {s.code: max(0, (int(holdings.get(s.code, 0)) // 100) * 100) for s in specs}
    clean_cash = round(max(0.0, float(available_cash)), 2)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    state = PortfolioState(holdings=clean_h, available_cash=clean_cash, updated_at=stamp)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(asdict(state), f, ensure_ascii=False, indent=2)
    return state


def fetch_latest_prices(cfg: StrategyConfig, cache_dir: str = DEFAULT_CACHE_DIR) -> dict[str, float]:
    prices: dict[str, float] = {}
    for spec in list_all_specs(cfg):
        prices[spec.code] = float(fetch_sina_close(spec.code, spec.exchange_prefix, cache_dir).iloc[-1])
    return prices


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
    cache_dir: str = DEFAULT_CACHE_DIR,
) -> RebalanceOrder:
    cfg = bt.config
    specs = list_all_specs(cfg)
    prices = fetch_latest_prices(cfg, cache_dir=cache_dir)
    clean_h = {s.code: max(0, (int(holdings.get(s.code, 0)) // 100) * 100) for s in specs}
    clean_cash = max(0.0, float(available_cash))

    curr_vals = {s.code: clean_h[s.code] * prices[s.code] for s in specs}
    holdings_val = sum(curr_vals.values())
    total_cap = holdings_val + clean_cash

    held_arg = detect_held_trend_code(clean_h, prices, cfg)
    base_plan = generate_execution_plan(bt, capital=total_cap, user_held_code=held_arg, cache_dir=cache_dir)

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

    if total_cap <= 0.0:
        empty_rows = [
            PositionRow(
                code=s.code,
                name=s.name,
                latest_price=prices[s.code],
                current_shares=0,
                current_lots=0,
                current_value=0.0,
                current_weight=0.0,
                target_weight=target_w[s.code],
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
            version=cfg.version,
            status="EMPTY",
            headline="请先填入当前持仓股数或可用现金金额",
            holdings_value=0.0,
            available_cash=0.0,
            total_capital=0.0,
            sells=[],
            buys=[],
            stop_alert_code=stop_code,
            stop_alert_name=stop_name,
            stop_alert_price=stop_price,
            projected_holdings=clean_h,
            projected_cash=0.0,
            rows=empty_rows,
        )

    fee_rate = cfg.cost_bps / 10000.0
    after_shares: dict[str, int] = {}
    status = ""
    headline = ""

    trend_codes = {a.code for a in cfg.trend_candidates}
    chosen_trend = next((c for c in trend_codes if target_w[c] > 0.0), None)
    curr_held_trends = [c for c in trend_codes if clean_h[c] > 0]
    has_eliminated_trend = any(target_w[c] == 0.0 for c in curr_held_trends)
    trend_same = (not has_eliminated_trend) and (
        (chosen_trend is None and len(curr_held_trends) == 0)
        or (chosen_trend is not None and chosen_trend in curr_held_trends)
    )

    if holdings_val == 0.0:
        usable_cap = total_cap / (1.0 + fee_rate)
        for s in specs:
            lots = int((usable_cap * target_w[s.code]) // (prices[s.code] * 100.0))
            after_shares[s.code] = lots * 100
        if sum(after_shares.values()) > 0:
            status = "INITIAL_BUILD"
            headline = "首次建仓：请按下方买入清单依次下单"
        else:
            status = "HOLD_NO_ACTION"
            headline = "当前可用现金不足以买入1手（100股），暂不交易"
    else:
        used_topup_branch = False
        if trend_same:
            topup_sh = dict(clean_h)
            rem_cash = clean_cash / (1.0 + fee_rate)
            while True:
                best_code: str | None = None
                best_deficit = 0.0
                for s in specs:
                    c = s.code
                    lot_cost = prices[c] * 100.0
                    if target_w[c] <= 0.0 or rem_cash < lot_cost:
                        continue
                    deficit = total_cap * target_w[c] - topup_sh[c] * prices[c]
                    if deficit >= lot_cost * 0.5 and deficit > best_deficit:
                        best_deficit = deficit
                        best_code = c
                if best_code is None:
                    break
                topup_sh[best_code] += 100
                rem_cash -= prices[best_code] * 100.0

            drift_after = sum(
                abs((topup_sh[s.code] * prices[s.code]) / total_cap - target_w[s.code]) for s in specs
            )
            if drift_after < cfg.drift_tolerance:
                used_topup_branch = True
                after_shares = topup_sh
                added_lots = sum((after_shares[s.code] - clean_h[s.code]) // 100 for s in specs)
                if added_lots == 0:
                    status = "HOLD_NO_ACTION"
                    headline = f"顺势品种未变且比例总差距仅 {drift_after*100:.1f}%（未达10%门槛），本月无需任何买卖"
                else:
                    status = "CASH_TOPUP_ONLY"
                    headline = "顺势品种未变，原有持仓无需卖出，仅用可用现金补充买入"

        if not used_topup_branch:
            usable_cap = max(0.0, total_cap * (1.0 - fee_rate * 2.0))
            for s in specs:
                lots = int((usable_cap * target_w[s.code]) // (prices[s.code] * 100.0))
                after_shares[s.code] = lots * 100
            if after_shares == clean_h:
                status = "HOLD_NO_ACTION"
                headline = "核算后整手股数无需变动，本月无需买卖"
            else:
                status = "REBALANCE"
                headline = "触发持仓调整：请按【第一步先卖出 → 第二步再买入】顺序操作"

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
        rows.append(
            PositionRow(
                code=c,
                name=s.name,
                latest_price=round(p, 3),
                current_shares=cur_sh,
                current_lots=cur_sh // 100,
                current_value=round(cur_v, 2),
                current_weight=round(cur_v / total_cap, 4),
                target_weight=round(target_w[c], 4),
                after_shares=aft_sh,
                after_lots=aft_sh // 100,
                after_value=round(aft_v, 2),
                after_weight=round(aft_v / total_cap, 4),
                delta_shares=delta,
                note=notes[c],
            )
        )

    sells.sort(key=lambda x: x.estimated_amount, reverse=True)
    buys.sort(key=lambda x: x.estimated_amount, reverse=True)

    sell_amt = sum(x.estimated_amount for x in sells)
    buy_amt = sum(x.estimated_amount for x in buys)
    est_fees = (sell_amt + buy_amt) * fee_rate
    proj_cash = round(max(0.0, clean_cash + sell_amt - buy_amt - est_fees), 2)

    return RebalanceOrder(
        as_of_date=base_plan.as_of_date,
        version=cfg.version,
        status=status,
        headline=headline,
        holdings_value=round(holdings_val, 2),
        available_cash=round(clean_cash, 2),
        total_capital=round(total_cap, 2),
        sells=sells,
        buys=buys,
        stop_alert_code=stop_code,
        stop_alert_name=stop_name,
        stop_alert_price=stop_price,
        projected_holdings=after_shares,
        projected_cash=proj_cash,
        rows=rows,
    )
