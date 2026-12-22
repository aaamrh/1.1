from dataclasses import asdict, dataclass
import json
import os
import akshare as ak
import pandas as pd
from strategy.config import AssetSpec, StrategyConfig
from strategy.data import DEFAULT_CACHE_DIR, is_fresh_today


@dataclass
class DividendEvent:
    event_id: str
    code: str
    name: str
    record_date: str
    ex_date: str
    pay_date: str
    per_share_cash: float


@dataclass
class ClaimedDividend:
    event_id: str
    code: str
    name: str
    ex_date: str
    pay_date: str
    shares: int
    per_share_cash: float
    amount: float
    claimed_at: str
    note: str = ""


def _load_hfq_cash_increments(code: str, prefix: str, cache_dir: str = DEFAULT_CACHE_DIR) -> dict[str, float]:
    hfq_path = os.path.join(cache_dir, f"hfq_{prefix}{code}.txt")
    if not os.path.exists(hfq_path):
        return {}
    with open(hfq_path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    if not lines or "=" not in lines[0]:
        return {}
    raw_line = lines[0]
    payload = json.loads(raw_line[raw_line.index("=") + 1 :].strip().rstrip(";"))
    rows = sorted(payload.get("data", []), key=lambda x: str(x.get("d", "")))
    inc_map: dict[str, float] = {}
    prev_u = 0.0
    for item in rows:
        d_str = str(item.get("d", ""))
        curr_u = float(item.get("u", 0.0))
        diff_u = round(curr_u - prev_u, 6)
        if d_str > "1905-01-01" and diff_u > 1e-6:
            inc_map[d_str] = diff_u
        prev_u = curr_u
    return inc_map


def load_official_etf_dividends(
    spec: AssetSpec,
    cache_dir: str = DEFAULT_CACHE_DIR,
    refresh_remote: bool = False,
) -> list[DividendEvent]:
    os.makedirs(cache_dir, exist_ok=True)
    csv_path = os.path.join(cache_dir, f"etf_div_{spec.code}.csv")
    if refresh_remote or (not os.path.exists(csv_path)):
        df = ak.fund_open_fund_info_em(symbol=spec.code, indicator="分红送配详情")
        df.to_csv(csv_path, index=False)
    elif os.path.getsize(csv_path) <= 4:
        return []
    else:
        df = pd.read_csv(csv_path)

    if len(df) == 0 or "除息日" not in df.columns:
        return []

    inc_map = _load_hfq_cash_increments(spec.code, spec.exchange_prefix, cache_dir)
    events: list[DividendEvent] = []
    for _, row in df.iterrows():
        ex_dt = str(row.get("除息日", "")).strip()[:10]
        rec_dt = str(row.get("权益登记日", ex_dt)).strip()[:10]
        pay_dt = str(row.get("分红发放日", ex_dt)).strip()[:10]
        per_sh = float(inc_map.get(ex_dt, 0.0))
        if not ex_dt or per_sh <= 0.0:
            continue
        events.append(
            DividendEvent(
                event_id=f"{spec.code}_{ex_dt}",
                code=spec.code,
                name=spec.name,
                record_date=rec_dt,
                ex_date=ex_dt,
                pay_date=pay_dt,
                per_share_cash=per_sh,
            )
        )
    events.sort(key=lambda e: e.ex_date)
    return events


def load_all_etf_dividend_events(
    cfg: StrategyConfig,
    cache_dir: str = DEFAULT_CACHE_DIR,
) -> list[DividendEvent]:
    specs = (cfg.core_dividend, *cfg.trend_candidates, cfg.defensive_bond)
    all_events: list[DividendEvent] = []
    for sp in specs:
        csv_path = os.path.join(cache_dir, f"etf_div_{sp.code}.csv")
        need_fetch = not is_fresh_today(csv_path) and not os.path.exists(csv_path)
        all_events.extend(load_official_etf_dividends(sp, cache_dir=cache_dir, refresh_remote=need_fetch))
    all_events.sort(key=lambda e: (e.ex_date, e.code))
    return all_events


def _shares_held_on_date(
    code: str,
    target_date: str,
    snaps_sorted: list,
    current_holdings: dict[str, int],
    first_date: str,
) -> int:
    if not first_date or target_date < first_date:
        return 0
    matched_snap = None
    for sn in snaps_sorted:
        sd = str(sn.saved_date)[:10]
        if sd <= target_date:
            matched_snap = sn
    if matched_snap is None:
        return 0
    if isinstance(matched_snap.holdings, dict) and len(matched_snap.holdings) > 0:
        return int(matched_snap.holdings.get(code, 0))
    last_sd = str(snaps_sorted[-1].saved_date)[:10] if snaps_sorted else ""
    if target_date >= last_sd:
        return int(current_holdings.get(code, 0))
    return 0


def evaluate_account_dividends(
    events: list[DividendEvent],
    state,
    as_of_date: str,
) -> dict:
    snaps = sorted(state.history, key=lambda x: x.saved_date)
    if snaps:
        first_date = str(snaps[0].saved_date)[:10]
    elif state.updated_at:
        first_date = str(state.updated_at)[:10]
    else:
        first_date = ""

    claimed_list: list[ClaimedDividend] = list(state.claimed_dividends)
    claimed_ids = {c.event_id for c in claimed_list}

    pending_to_claim: list[dict] = []
    accrued_in_transit: list[dict] = []
    in_transit_total = 0.0

    if first_date:
        for ev in events:
            if ev.record_date < first_date:
                continue
            if ev.ex_date > as_of_date:
                continue
            if ev.event_id in claimed_ids:
                continue
            sh = _shares_held_on_date(ev.code, ev.record_date, snaps, state.holdings, first_date)
            if sh <= 0:
                continue
            amt = round(sh * ev.per_share_cash, 2)
            if amt <= 0.0:
                continue
            item = {
                "event_id": ev.event_id,
                "code": ev.code,
                "name": ev.name,
                "record_date": ev.record_date,
                "ex_date": ev.ex_date,
                "pay_date": ev.pay_date,
                "shares": sh,
                "per_share_cash": ev.per_share_cash,
                "amount": amt,
            }
            if as_of_date >= ev.pay_date:
                pending_to_claim.append(item)
            else:
                accrued_in_transit.append(item)
                in_transit_total = round(in_transit_total + amt, 2)

    total_claimed = round(sum(c.amount for c in claimed_list), 2)
    return {
        "total_claimed": total_claimed,
        "in_transit_total": in_transit_total,
        "accrued_in_transit": accrued_in_transit,
        "pending_to_claim": pending_to_claim,
        "claimed_records": [asdict(c) for c in reversed(claimed_list)],
    }
