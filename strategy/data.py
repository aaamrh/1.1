import csv
from dataclasses import dataclass
import datetime
import json
import os
import urllib.request
import akshare as ak
from akshare.utils import http
import numpy as np
import pandas as pd
from strategy.config import AssetSpec

DEFAULT_CACHE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "market_cache",
)


def is_fresh_today(path: str) -> bool:
    if not os.path.exists(path):
        return False
    mtime_dt = datetime.datetime.fromtimestamp(os.path.getmtime(path))
    now = datetime.datetime.now()
    if mtime_dt.date() < now.date():
        return False
    if now.time() >= datetime.time(15, 5) and mtime_dt.time() < datetime.time(15, 5):
        return False
    return True


def fetch_cached_nav(code: str, cache_dir: str = DEFAULT_CACHE_DIR) -> pd.DataFrame:
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, f"nav_{code}.csv")
    if not is_fresh_today(path):
        df = ak.fund_open_fund_info_em(symbol=code, indicator="单位净值走势")
        df.to_csv(path, index=False)
    else:
        df = pd.read_csv(path)
    df["d"] = pd.to_datetime(df["净值日期"]).astype("datetime64[ns]")
    return df.sort_values("d").drop_duplicates("d").reset_index(drop=True)


def fetch_sina_close(code: str, prefix: str, cache_dir: str = DEFAULT_CACHE_DIR) -> pd.Series:
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, f"sina_{code}.csv")
    if not is_fresh_today(path):
        df = ak.fund_etf_hist_sina(symbol=f"{prefix}{code}")
        df.to_csv(path, index=False)
    else:
        df = pd.read_csv(path)
    df["d"] = pd.to_datetime(df["date"]).astype("datetime64[ns]")
    df = df.sort_values("d").drop_duplicates("d")
    return df.set_index("d")["close"]


def fetch_sina_adjusted_return(code: str, prefix: str, cache_dir: str = DEFAULT_CACHE_DIR) -> pd.Series:
    s_close = fetch_sina_close(code, prefix, cache_dir)
    hfq_path = os.path.join(cache_dir, f"hfq_{prefix}{code}.txt")
    if not is_fresh_today(hfq_path):
        resp = http.get(f"https://finance.sina.com.cn/realstock/company/{prefix}{code}/hfq.js")
        with open(hfq_path, "w", encoding="utf-8") as f:
            f.write(resp.text)
    with open(hfq_path, "r", encoding="utf-8") as f:
        raw_line = f.read().splitlines()[0]

    payload = json.loads(raw_line[raw_line.index("=") + 1 :].strip().rstrip(";"))
    df_adj = pd.DataFrame(payload["data"])
    df_adj["d"] = pd.to_datetime(df_adj["d"]).astype("datetime64[ns]")
    df_adj["s"] = pd.to_numeric(df_adj["s"])
    df_adj["u"] = pd.to_numeric(df_adj["u"])
    df_adj = df_adj.sort_values("d").reset_index(drop=True)

    df_p = s_close.reset_index()
    df_p.columns = ["d", "close"]
    merged = pd.merge_asof(df_p, df_adj[["d", "s", "u"]], on="d", direction="backward")
    merged["s"] = merged["s"].fillna(1.0)
    merged["u"] = merged["u"].fillna(0.0)

    c_arr = merged["close"].values
    s_arr = merged["s"].values
    u_arr = merged["u"].values
    rets = np.zeros(len(merged))
    rets[1:] = (c_arr[1:] * s_arr[1:] + (u_arr[1:] - u_arr[:-1])) / (c_arr[:-1] * s_arr[:-1]) - 1.0
    return pd.Series(rets, index=merged["d"])


def load_live_merged_ret(code: str, prefix: str, cache_dir: str = DEFAULT_CACHE_DIR) -> pd.Series:
    df_nav = fetch_cached_nav(code, cache_dir)
    vals = pd.to_numeric(df_nav["日增长率"], errors="coerce").fillna(0.0).values / 100.0
    s_nav = pd.Series(vals, index=df_nav["d"])
    # 当日15:00已收盘但晚间官方净值尚未公布时，使用含分红与份额折算修正的交易所收盘收益率补齐
    s_mkt_ret = fetch_sina_adjusted_return(code, prefix, cache_dir)
    newer = s_mkt_ret[s_mkt_ret.index > s_nav.index[-1]]
    if len(newer) > 0:
        s_nav = pd.concat([s_nav, newer]).sort_index()
    return s_nav


def load_dataset_20yr(cache_dir: str = DEFAULT_CACHE_DIR) -> pd.DataFrame:
    os.makedirs(cache_dir, exist_ok=True)

    p_dlv = os.path.join(cache_dir, "cs_H20269.csv")
    if not os.path.exists(p_dlv):
        ak.index_hist_csindex(symbol="H20269", start_date="20060101", end_date="20201231").to_csv(p_dlv, index=False)
    df_dlv = pd.read_csv(p_dlv)
    df_dlv["d"] = pd.to_datetime(df_dlv["日期"]).astype("datetime64[ns]")
    # ETF上市前按中证红利低波全收益官方指数每日扣除年化0.60%运作费率
    r_dlv_idx = df_dlv.sort_values("d").drop_duplicates("d").set_index("d")["收盘"].pct_change().fillna(0.0) - (0.006 / 243.0)

    p_gb = os.path.join(cache_dir, "idx_sh000012.csv")
    if not os.path.exists(p_gb):
        ak.index_zh_daily_sina(symbol="sh000012").to_csv(p_gb, index=False)
    df_gb = pd.read_csv(p_gb)
    df_gb["d"] = pd.to_datetime(df_gb["date"]).astype("datetime64[ns]")
    r_gb_idx = df_gb.sort_values("d").drop_duplicates("d").set_index("d")["close"].pct_change().fillna(0.0)

    p_au = os.path.join(cache_dir, "futures_au0.csv")
    if not os.path.exists(p_au):
        ak.futures_zh_daily_sina(symbol="AU0").to_csv(p_au, index=False)
    df_au = pd.read_csv(p_au)
    df_au["d"] = pd.to_datetime(df_au["date"]).astype("datetime64[ns]")
    r_au0 = df_au.sort_values("d").drop_duplicates("d").set_index("d")["close"].pct_change().fillna(0.0)

    p_xau = os.path.join(cache_dir, "foreign_XAU.csv")
    if not os.path.exists(p_xau):
        ak.futures_foreign_hist_sina(symbol="XAU").to_csv(p_xau, index=False)
    df_xau = pd.read_csv(p_xau)
    df_xau["d"] = pd.to_datetime(df_xau["date"]).astype("datetime64[ns]")
    df_xau = df_xau.sort_values("d").drop_duplicates("d")

    p_fx = os.path.join(cache_dir, "safe_fx.csv")
    if not os.path.exists(p_fx):
        ak.fx_central_parity_safe().to_csv(p_fx, index=False)
    df_fx = pd.read_csv(p_fx)
    df_fx["d"] = pd.to_datetime(df_fx["日期"]).astype("datetime64[ns]")
    df_fx["usd"] = pd.to_numeric(df_fx["美元"], errors="coerce") / 100.0
    df_fx = df_fx.sort_values("d").drop_duplicates("d")[["d", "usd"]].dropna()
    m_gold_early = pd.merge_asof(df_xau[["d", "close"]], df_fx, on="d", direction="backward")
    r_gold_2007 = (m_gold_early["close"] * m_gold_early["usd"]).pct_change().fillna(0.0)
    r_gold_2007.index = m_gold_early["d"]

    r_512890 = load_live_merged_ret("512890", "sh", cache_dir)
    r_159915 = load_live_merged_ret("159915", "sz", cache_dir)
    r_518880 = load_live_merged_ret("518880", "sh", cache_dir)
    r_511010 = load_live_merged_ret("511010", "sh", cache_dir)
    r_511220 = load_live_merged_ret("511220", "sh", cache_dir)

    r_50_df = fetch_cached_nav("510050", cache_dir)
    r_510050 = pd.Series(pd.to_numeric(r_50_df["日增长率"], errors="coerce").fillna(0.0).values / 100.0, index=r_50_df["d"])
    r_02_df = fetch_cached_nav("159902", cache_dir)
    r_159902 = pd.Series(pd.to_numeric(r_02_df["日增长率"], errors="coerce").fillna(0.0).values / 100.0, index=r_02_df["d"])

    all_dates = r_510050.index.union(r_159915.index)
    all_dates = all_dates[all_dates >= "2006-11-01"].sort_values()

    def splice(early_s: pd.Series, late_s: pd.Series, switch_dt: str) -> pd.Series:
        s1 = early_s.reindex(all_dates).fillna(0.0)
        s2 = late_s.reindex(all_dates).fillna(0.0)
        return pd.Series(np.where(all_dates < pd.Timestamp(switch_dt), s1.values, s2.values), index=all_dates)

    return pd.DataFrame(
        {
            "512890": splice(r_dlv_idx, r_512890, "2019-02-01"),
            "159915": splice(r_159902, r_159915, "2011-12-01"),
            "518880": splice(splice(r_gold_2007, r_au0, "2008-01-15"), r_518880, "2013-08-01"),
            "511220": splice(splice(r_gb_idx, r_511010, "2013-04-01"), r_511220, "2014-12-01"),
        },
        index=all_dates,
    )


@dataclass(frozen=True)
class QuoteItem:
    code: str
    name: str
    price: float
    prev_close: float
    day_change_pct: float
    quote_time: str


def fetch_live_quotes(specs: tuple[AssetSpec, ...]) -> dict[str, QuoteItem]:
    symbols = ",".join(f"{s.exchange_prefix}{s.code}" for s in specs)
    req = urllib.request.Request(
        f"https://hq.sinajs.cn/list={symbols}",
        headers={"Referer": "https://finance.sina.com.cn"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw_text = resp.read().decode("gbk")

    spec_by_sym = {f"{s.exchange_prefix}{s.code}": s for s in specs}
    result: dict[str, QuoteItem] = {}
    for line in raw_text.splitlines():
        line_s = line.strip()
        if not line_s or "=" not in line_s or '"' not in line_s:
            continue
        lhs, rhs = line_s.split("=", 1)
        sym = lhs.replace("var hq_str_", "").strip()
        if sym not in spec_by_sym:
            continue
        spec = spec_by_sym[sym]
        quoted = rhs.strip().rstrip(";").strip('"')
        fields = next(csv.reader([quoted]))
        prev_c = float(fields[2]) if len(fields) > 2 and fields[2] else 0.0
        curr_p = float(fields[3]) if len(fields) > 3 and fields[3] else 0.0
        eff_p = curr_p if curr_p > 0.0 else prev_c
        chg_pct = (eff_p - prev_c) / prev_c if prev_c > 0.0 else 0.0
        q_date = fields[30] if len(fields) > 30 else ""
        q_time = fields[31] if len(fields) > 31 else ""
        stamp = f"{q_date} {q_time}".strip()
        result[spec.code] = QuoteItem(
            code=spec.code,
            name=spec.name,
            price=eff_p,
            prev_close=prev_c if prev_c > 0.0 else eff_p,
            day_change_pct=chg_pct,
            quote_time=stamp,
        )
    return result
