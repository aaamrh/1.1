from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
import webbrowser
from strategy.config import STRATEGY_REGISTRY, StrategyConfig
from strategy.curves import (
    build_account_profit_curve,
    build_benchmark_12y_curve,
    fetch_hs300_quote,
    load_hs300_full_return_series,
)
from strategy.data import DEFAULT_CACHE_DIR, QuoteItem, load_dataset_20yr
from strategy.dividends import evaluate_account_dividends, load_all_etf_dividend_events
from strategy.engine import BacktestResult, evaluate_period, run_backtest
from strategy.portfolio import (
    DEFAULT_PORTFOLIO_PATH,
    GitSyncResult,
    build_rebalance_order,
    fetch_quotes_with_cache_backup,
    list_all_specs,
    load_portfolio,
    record_dividend_into_portfolio,
    save_portfolio,
    sync_portfolio_to_git,
)

WEB_UI_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "web_ui",
)

MIME_MAP = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
}


class StrategyWebContext:
    def __init__(
        self,
        version: str = "v1.0",
        cache_dir: str = DEFAULT_CACHE_DIR,
        portfolio_path: str = DEFAULT_PORTFOLIO_PATH,
        use_live_quotes: bool = True,
    ) -> None:
        self.cfg: StrategyConfig = STRATEGY_REGISTRY[version]
        self.cache_dir = cache_dir
        self.portfolio_path = portfolio_path
        self.use_live_quotes = use_live_quotes
        self.bt: BacktestResult = run_backtest(load_dataset_20yr(cache_dir), self.cfg)
        self.hs300_rets = load_hs300_full_return_series(cache_dir)
        self.dividend_events = load_all_etf_dividend_events(self.cfg, cache_dir)
        self.m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "12y")
        self.m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "20y")
        self.latest_quotes: dict[str, QuoteItem] = fetch_quotes_with_cache_backup(
            self.cfg, self.cache_dir, use_live=self.use_live_quotes
        )
        self.hs300_quote: QuoteItem = fetch_hs300_quote(self.cache_dir, use_live=self.use_live_quotes)

    def refresh_quotes(self) -> dict[str, QuoteItem]:
        self.latest_quotes = fetch_quotes_with_cache_backup(
            self.cfg, self.cache_dir, use_live=self.use_live_quotes
        )
        self.hs300_quote = fetch_hs300_quote(self.cache_dir, use_live=self.use_live_quotes)
        return self.latest_quotes

    def reload_daily_dataset(self) -> None:
        self.bt = run_backtest(load_dataset_20yr(self.cache_dir), self.cfg)
        self.hs300_rets = load_hs300_full_return_series(self.cache_dir)
        self.dividend_events = load_all_etf_dividend_events(self.cfg, self.cache_dir)
        self.m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "12y")
        self.m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "20y")
        self.refresh_quotes()

    def build_dividend_status(self, state) -> dict:
        quote_stamp = max((q.quote_time for q in self.latest_quotes.values()), default="")
        as_of_dt = quote_stamp[:10] if len(quote_stamp) >= 10 else self.bt.prices.index[-1].strftime("%Y-%m-%d")
        return evaluate_account_dividends(self.dividend_events, state, as_of_date=as_of_dt)

    def quotes_dict(self) -> dict[str, dict]:
        return {k: asdict(v) for k, v in self.latest_quotes.items()}

    def build_curves_for_state(self, state) -> tuple[dict, dict]:
        account_curve = build_account_profit_curve(
            self.cfg,
            state=state,
            quotes=self.latest_quotes,
            cache_dir=self.cache_dir,
            hs300_quote=self.hs300_quote,
            hs300_rets=self.hs300_rets,
        )
        ref_base = state.net_invested_capital if state.net_invested_capital > 0.0 else 10000.0
        benchmark_curve = build_benchmark_12y_curve(
            self.bt,
            base_capital=ref_base,
            cache_dir=self.cache_dir,
            hs300_rets=self.hs300_rets,
        )
        return account_curve, benchmark_curve

    def get_state_payload(self) -> dict:
        self.refresh_quotes()
        state = load_portfolio(self.cfg, self.portfolio_path)
        order = build_rebalance_order(
            self.bt,
            holdings=state.holdings,
            available_cash=state.available_cash,
            added_capital=0.0,
            saved_state=state,
            quotes=self.latest_quotes,
            cache_dir=self.cache_dir,
        )
        account_curve, benchmark_curve = self.build_curves_for_state(state)
        specs = [{"code": s.code, "name": s.name} for s in list_all_specs(self.cfg)]
        return {
            "version": self.cfg.version,
            "as_of_date": order.as_of_date,
            "cagr_12y": f"{self.m12.cagr * 100:.2f}",
            "mdd_12y": f"{self.m12.max_drawdown * 100:.2f}",
            "cagr_20y": f"{self.m20.cagr * 100:.2f}",
            "mdd_20y": f"{self.m20.max_drawdown * 100:.2f}",
            "specs": specs,
            "quotes": self.quotes_dict(),
            "portfolio": asdict(state),
            "initial_order": order.to_dict(),
            "account_curve": account_curve,
            "benchmark_curve": benchmark_curve,
            "dividend_status": self.build_dividend_status(state),
        }


def _serve_static_file(rel_path: str) -> tuple[bytes, str] | None:
    root_abs = os.path.abspath(WEB_UI_DIR)
    target_abs = os.path.abspath(os.path.join(root_abs, rel_path))
    if not target_abs.startswith(root_abs + os.sep) and target_abs != root_abs:
        return None
    if not os.path.isfile(target_abs):
        return None
    ext = os.path.splitext(target_abs)[1].lower()
    mime = MIME_MAP.get(ext, "application/octet-stream")
    with open(target_abs, "rb") as f:
        return f.read(), mime


def create_http_server(
    host: str,
    port: int,
    ctx: StrategyWebContext,
) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _send_bytes(self, body: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(body, "application/json; charset=utf-8")

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            return json.loads(raw)

        def do_GET(self) -> None:
            clean_path = self.path.split("?", 1)[0]
            if clean_path == "/":
                found = _serve_static_file("index.html")
                if found is not None:
                    self._send_bytes(found[0], found[1])
                    return
            if clean_path.startswith("/static/"):
                sub = clean_path[len("/static/"):]
                found = _serve_static_file(sub)
                if found is not None:
                    self._send_bytes(found[0], found[1])
                    return
            if clean_path == "/api/state":
                self._send_json(ctx.get_state_payload())
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if self.path in ("/api/plan", "/api/quotes"):
                if self.path == "/api/quotes":
                    ctx.refresh_quotes()
                data = self._read_json_body()
                state = load_portfolio(ctx.cfg, ctx.portfolio_path)
                order = build_rebalance_order(
                    ctx.bt,
                    holdings=data.get("holdings", state.holdings),
                    available_cash=float(data.get("available_cash", state.available_cash)),
                    added_capital=float(data.get("added_capital", 0.0)),
                    saved_state=state,
                    quotes=ctx.latest_quotes,
                    cache_dir=ctx.cache_dir,
                )
                account_curve = build_account_profit_curve(
                    ctx.cfg,
                    state=state,
                    quotes=ctx.latest_quotes,
                    cache_dir=ctx.cache_dir,
                    hs300_quote=ctx.hs300_quote,
                    hs300_rets=ctx.hs300_rets,
                )
                self._send_json(
                    {
                        "quotes": ctx.quotes_dict(),
                        "portfolio": asdict(state),
                        "order": order.to_dict(),
                        "account_curve": account_curve,
                        "dividend_status": ctx.build_dividend_status(state),
                    }
                )
                return
            if self.path == "/api/claim_dividend":
                data = self._read_json_body()
                exec_prices = {code: q.price for code, q in ctx.latest_quotes.items()}
                saved = record_dividend_into_portfolio(
                    ctx.cfg,
                    code=str(data["code"]),
                    ex_date=str(data["ex_date"]),
                    pay_date=str(data.get("pay_date", data["ex_date"])),
                    shares=int(data.get("shares", 0)),
                    per_share_cash=float(data.get("per_share_cash", 0.0)),
                    amount=float(data["amount"]),
                    execution_prices=exec_prices,
                    path=ctx.portfolio_path,
                    event_id=str(data.get("event_id", "")),
                    note=str(data.get("note", "")),
                )
                if bool(data.get("push_git", True)):
                    git_res = sync_portfolio_to_git(ctx.portfolio_path)
                else:
                    git_res = GitSyncResult(synced=False, message="分红已记录至本地账本")
                self._send_json(
                    {
                        "portfolio": asdict(saved),
                        "git_sync": asdict(git_res),
                        "dividend_status": ctx.build_dividend_status(saved),
                    }
                )
                return
            if self.path == "/api/save":
                data = self._read_json_body()
                exec_prices = {code: q.price for code, q in ctx.latest_quotes.items()}
                raw_net = data.get("net_invested_capital")
                net_arg = float(raw_net) if raw_net is not None else None
                raw_pw = data.get("pending_withdrawal")
                pw_arg = float(raw_pw) if raw_pw is not None else None
                saved = save_portfolio(
                    ctx.cfg,
                    holdings=data.get("holdings", {}),
                    available_cash=float(data.get("available_cash", 0.0)),
                    path=ctx.portfolio_path,
                    net_invested_capital=net_arg,
                    execution_prices=exec_prices,
                    cost_prices_override=data.get("cost_prices_override"),
                    record_snapshot=bool(data.get("record_snapshot", False)),
                    pending_withdrawal=pw_arg,
                    custom_note=str(data.get("custom_note", "")),
                )
                if bool(data.get("push_git", False)):
                    git_res = sync_portfolio_to_git(ctx.portfolio_path)
                else:
                    git_res = GitSyncResult(synced=False, message="已保存至本地文件（未勾选 Git 推送）")
                _, benchmark_curve = ctx.build_curves_for_state(saved)
                self._send_json(
                    {
                        "portfolio": asdict(saved),
                        "git_sync": asdict(git_res),
                        "benchmark_curve": benchmark_curve,
                    }
                )
                return
            if self.path == "/api/refresh":
                ctx.reload_daily_dataset()
                as_of = ctx.bt.prices.index[-1].strftime("%Y-%m-%d")
                self._send_json({"as_of_date": as_of, "quotes": ctx.quotes_dict()})
                return
            self.send_response(404)
            self.end_headers()

    return ThreadingHTTPServer((host, port), Handler)


def launch_web_app(
    version: str = "v1.0",
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    portfolio_path: str = DEFAULT_PORTFOLIO_PATH,
) -> None:
    ctx = StrategyWebContext(version=version, portfolio_path=portfolio_path)
    server = create_http_server(host, port, ctx)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"策略可视化操作台已启动，浏览器访问地址: {url}")
    print("保持本窗口开启即可使用，关闭本窗口即停止本地网页服务。")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    server.serve_forever()
