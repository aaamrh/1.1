from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import webbrowser
from strategy.config import STRATEGY_REGISTRY, StrategyConfig
from strategy.data import DEFAULT_CACHE_DIR, load_dataset_20yr
from strategy.engine import BacktestResult, evaluate_period, run_backtest
from strategy.portfolio import (
    DEFAULT_PORTFOLIO_PATH,
    build_rebalance_order,
    fetch_latest_prices,
    list_all_specs,
    load_portfolio,
    save_portfolio,
)

INDEX_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>A股场内ETF策略月度操作台</title>
<style>
  :root {
    --bg: #f4f6f9;
    --card: #ffffff;
    --text: #1e293b;
    --muted: #64748b;
    --line: #e2e8f0;
    --primary: #1d4ed8;
    --primary-hover: #1e40af;
    --sell-bg: #fef2f2;
    --sell-border: #fca5a5;
    --sell-text: #b91c1c;
    --buy-bg: #eff6ff;
    --buy-border: #93c5fd;
    --buy-text: #1d4ed8;
    --ok-bg: #ecfdf5;
    --ok-border: #6ee7b7;
    --ok-text: #047857;
    --warn-bg: #fffbeb;
    --warn-border: #fcd34d;
    --warn-text: #b45309;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Microsoft YaHei", "PingFang SC", -apple-system, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }
  .wrap {
    max-width: 1120px;
    margin: 0 auto;
    padding: 20px 16px 48px;
  }
  .topbar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    background: var(--card);
    padding: 16px 20px;
    border-radius: 12px;
    border: 1px solid var(--line);
    margin-bottom: 16px;
  }
  .topbar h1 {
    margin: 0;
    font-size: 20px;
  }
  .topbar-meta {
    display: flex;
    align-items: center;
    gap: 12px;
    font-size: 14px;
    color: var(--muted);
  }
  .grid {
    display: grid;
    grid-template-columns: 420px 1fr;
    gap: 16px;
    align-items: start;
  }
  @media (max-width: 900px) {
    .grid { grid-template-columns: 1fr; }
  }
  .card {
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 20px;
    margin-bottom: 16px;
  }
  .card h2 {
    margin: 0 0 14px;
    font-size: 17px;
  }
  .sub-hint {
    font-size: 13px;
    color: var(--muted);
    margin-bottom: 14px;
  }
  .holding-item {
    padding: 10px 12px;
    border: 1px solid var(--line);
    border-radius: 8px;
    margin-bottom: 10px;
    background: #fafbfc;
  }
  .holding-head {
    display: flex;
    justify-content: space-between;
    font-size: 14px;
    font-weight: 600;
    margin-bottom: 6px;
  }
  .price-tag {
    font-weight: 400;
    color: var(--muted);
    font-size: 13px;
  }
  .input-row {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  input[type="number"] {
    width: 150px;
    padding: 8px 10px;
    font-size: 15px;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    font-weight: 600;
  }
  .calc-meta {
    font-size: 13px;
    color: var(--muted);
  }
  .cash-box {
    padding: 12px;
    border: 1px solid #bfdbfe;
    background: #eff6ff;
    border-radius: 8px;
    margin: 14px 0;
  }
  .cash-box label {
    display: block;
    font-size: 14px;
    font-weight: 600;
    margin-bottom: 6px;
  }
  .cash-box input[type="number"] {
    width: 100%;
  }
  .summary-strip {
    display: flex;
    justify-content: space-between;
    padding: 10px 12px;
    background: #f1f5f9;
    border-radius: 8px;
    font-size: 14px;
    margin-bottom: 14px;
  }
  .summary-strip strong {
    font-size: 16px;
    color: var(--primary);
  }
  .btn {
    cursor: pointer;
    border: none;
    border-radius: 8px;
    padding: 11px 16px;
    font-size: 15px;
    font-weight: 600;
    transition: background 0.15s;
  }
  .btn-primary {
    width: 100%;
    background: var(--primary);
    color: #fff;
  }
  .btn-primary:hover { background: var(--primary-hover); }
  .btn-secondary {
    background: #e2e8f0;
    color: var(--text);
    font-size: 13px;
    padding: 7px 12px;
  }
  .btn-secondary:hover { background: #cbd5e1; }
  .btn-save {
    background: #059669;
    color: #fff;
  }
  .btn-save:hover { background: #047857; }
  .banner {
    padding: 14px 16px;
    border-radius: 10px;
    font-size: 16px;
    font-weight: 700;
    margin-bottom: 16px;
    border: 1px solid var(--line);
  }
  .banner-ok { background: var(--ok-bg); border-color: var(--ok-border); color: var(--ok-text); }
  .banner-buy { background: var(--buy-bg); border-color: var(--buy-border); color: var(--buy-text); }
  .banner-warn { background: var(--warn-bg); border-color: var(--warn-border); color: var(--warn-text); }
  .step-box {
    border-radius: 10px;
    padding: 14px 16px;
    margin-bottom: 14px;
    border: 1px solid var(--line);
  }
  .step-sell { background: var(--sell-bg); border-color: var(--sell-border); }
  .step-buy { background: var(--buy-bg); border-color: var(--buy-border); }
  .step-alert { background: var(--warn-bg); border-color: var(--warn-border); }
  .step-title {
    font-weight: 700;
    font-size: 15px;
    margin-bottom: 8px;
  }
  .step-sell .step-title { color: var(--sell-text); }
  .step-buy .step-title { color: var(--buy-text); }
  .step-alert .step-title { color: var(--warn-text); }
  .order-line {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 8px 10px;
    background: rgba(255,255,255,0.85);
    border-radius: 6px;
    margin-bottom: 6px;
    font-size: 15px;
  }
  .order-qty {
    font-weight: 700;
    font-size: 16px;
  }
  .save-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 14px 16px;
    background: #f8fafc;
    border: 1px solid var(--line);
    border-radius: 10px;
    margin-top: 14px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }
  th, td {
    padding: 9px 8px;
    border-bottom: 1px solid var(--line);
    text-align: right;
  }
  th:first-child, td:first-child,
  th:nth-child(2), td:nth-child(2) { text-align: left; }
  th { background: #f8fafc; color: var(--muted); font-weight: 600; }
  .toast {
    display: none;
    padding: 8px 14px;
    border-radius: 6px;
    background: #059669;
    color: #fff;
    font-size: 13px;
    font-weight: 600;
  }
  .metrics-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    font-size: 13px;
    color: var(--muted);
  }
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div>
      <h1>A股场内ETF策略月度操作台 (<span id="verText">v1.0</span>)</h1>
      <div class="metrics-bar" id="metricsBar">正在加载20年回测基准数据...</div>
    </div>
    <div class="topbar-meta">
      <span>最新行情日期：<strong id="asOfDate">--</strong></span>
      <button class="btn btn-secondary" onclick="refreshMarket()">刷新最新收盘行情</button>
      <span class="toast" id="toastBox">已保存</span>
    </div>
  </div>

  <div class="grid">
    <div class="card">
      <h2>1. 当前账户持仓与可用资金</h2>
      <div class="sub-hint" id="savedStamp">首次建仓请保持股数为 0，直接在下方填入准备投入的现金总额。</div>
      <div id="holdingsInputs"></div>

      <div class="cash-box">
        <label for="cashInput">账户可用现金 + 本月新转入工资（元）</label>
        <input type="number" id="cashInput" min="0" step="100" value="0" oninput="updateLiveSummary()">
      </div>

      <div class="summary-strip">
        <span>账户总资产（持仓市值 + 可用现金）</span>
        <strong id="liveTotalCap">0 元</strong>
      </div>

      <button class="btn btn-primary" onclick="computePlan()">生成本月买卖操作单</button>
      <div style="margin-top:10px; display:flex; justify-content:space-between; align-items:center;">
        <span class="calc-meta">每月最后一个交易日 15:05 收盘后核查一次</span>
        <button class="btn btn-secondary" onclick="saveManualInputs()">仅保存左侧输入</button>
      </div>
    </div>

    <div>
      <div class="card">
        <h2>2. 本月执行结论与下单步骤</h2>
        <div id="planResultBox">
          <div class="sub-hint">请在左侧填入金额或股数后点击“生成本月买卖操作单”。</div>
        </div>
      </div>

      <div class="card">
        <h2>3. 四只ETF调整前后对照表</h2>
        <div style="overflow-x:auto;">
          <table>
            <thead>
              <tr>
                <th>代码</th>
                <th>名称</th>
                <th>最新单价</th>
                <th>现有股数</th>
                <th>现有占比</th>
                <th>目标占比</th>
                <th>调整后股数</th>
                <th>股数变动</th>
              </tr>
            </thead>
            <tbody id="compareTableBody"></tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</div>

<script>
let appSpecs = [];
let latestPrices = {};
let lastProjected = null;

function showToast(msg) {
  const el = document.getElementById('toastBox');
  el.textContent = msg;
  el.style.display = 'inline-block';
  setTimeout(() => { el.style.display = 'none'; }, 2800);
}

function renderHoldingsForm(specs, holdings, prices) {
  const box = document.getElementById('holdingsInputs');
  box.innerHTML = '';
  specs.forEach(sp => {
    const sh = holdings[sp.code] || 0;
    const p = prices[sp.code] || 0;
    const lotCost = Math.round(p * 100);
    const div = document.createElement('div');
    div.className = 'holding-item';
    div.innerHTML = `
      <div class="holding-head">
        <span>${sp.code} ${sp.name}</span>
        <span class="price-tag">单价 ${p.toFixed(3)} 元 (1手约 ${lotCost} 元)</span>
      </div>
      <div class="input-row">
        <input type="number" id="sh_${sp.code}" min="0" step="100" value="${sh}" oninput="updateLiveSummary()">
        <span class="calc-meta" id="meta_${sp.code}">= ${Math.floor(sh/100)} 手，约 ${Math.round(sh*p)} 元</span>
      </div>
    `;
    box.appendChild(div);
  });
}

function collectFormInputs() {
  const holdings = {};
  appSpecs.forEach(sp => {
    const v = parseInt(document.getElementById('sh_' + sp.code).value || '0', 10);
    holdings[sp.code] = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
  });
  const cashVal = parseFloat(document.getElementById('cashInput').value || '0');
  const cash = isNaN(cashVal) || cashVal < 0 ? 0 : cashVal;
  return { holdings, available_cash: cash };
}

function updateLiveSummary() {
  let totalHold = 0;
  appSpecs.forEach(sp => {
    const raw = parseInt(document.getElementById('sh_' + sp.code).value || '0', 10);
    const sh = isNaN(raw) || raw < 0 ? 0 : Math.floor(raw / 100) * 100;
    const p = latestPrices[sp.code] || 0;
    const val = sh * p;
    totalHold += val;
    const m = document.getElementById('meta_' + sp.code);
    if (m) m.textContent = `= ${Math.floor(sh / 100)} 手，约 ${Math.round(val).toLocaleString()} 元`;
  });
  const cashRaw = parseFloat(document.getElementById('cashInput').value || '0');
  const cash = isNaN(cashRaw) || cashRaw < 0 ? 0 : cashRaw;
  const total = totalHold + cash;
  document.getElementById('liveTotalCap').textContent = Math.round(total).toLocaleString() + ' 元';
}

function renderPlan(order) {
  lastProjected = {
    holdings: order.projected_holdings,
    available_cash: order.projected_cash
  };
  document.getElementById('asOfDate').textContent = order.as_of_date;

  const box = document.getElementById('planResultBox');
  if (order.status === 'EMPTY') {
    box.innerHTML = `<div class="banner banner-warn">${order.headline}</div>`;
  } else {
    let bannerCls = 'banner-ok';
    if (order.status === 'REBALANCE') bannerCls = 'banner-warn';
    if (order.status === 'INITIAL_BUILD' || order.status === 'CASH_TOPUP_ONLY') bannerCls = 'banner-buy';

    let html = `<div class="banner ${bannerCls}">${order.headline}</div>`;

    if (order.sells && order.sells.length > 0) {
      html += `<div class="step-box step-sell"><div class="step-title">第一步：先在股票APP卖出以下品种</div>`;
      order.sells.forEach(s => {
        html += `<div class="order-line">
          <span><strong>${s.code} ${s.name}</strong>（参考价 ${s.latest_price.toFixed(3)} 元）</span>
          <span class="order-qty">卖出 ${s.shares} 股（${s.lots} 手，约 ${Math.round(s.estimated_amount).toLocaleString()} 元）</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (order.buys && order.buys.length > 0) {
      const stepLabel = (order.sells && order.sells.length > 0)
        ? '第二步：用卖出所得资金与可用现金买入以下品种'
        : '买入清单：在股票APP按整手买入以下品种';
      html += `<div class="step-box step-buy"><div class="step-title">${stepLabel}</div>`;
      order.buys.forEach(b => {
        html += `<div class="order-line">
          <span><strong>${b.code} ${b.name}</strong>（参考价 ${b.latest_price.toFixed(3)} 元）</span>
          <span class="order-qty">买入 ${b.shares} 股（${b.lots} 手，约 ${Math.round(b.estimated_amount).toLocaleString()} 元）</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (order.stop_alert_code && order.stop_alert_price) {
      html += `<div class="step-box step-alert">
        <div class="step-title">破线保护提醒设置（必设）</div>
        <div style="font-size:14px;">
          请在手机股票APP为 <strong>${order.stop_alert_code} ${order.stop_alert_name}</strong> 设置到价提醒：
          <strong>跌破 ${order.stop_alert_price.toFixed(3)} 元</strong>。
          若月中某天下午 14:55 确认价格仍低于 ${order.stop_alert_price.toFixed(3)} 元，当日 15:05 收盘后重新打开本页面获取卖出更换指令。
        </div>
      </div>`;
    }

    if (order.status !== 'HOLD_NO_ACTION') {
      html += `<div class="save-bar">
        <div style="font-size:13px;">
          预计成交后账上剩余零头现金：
          <input type="number" id="projCashInput" step="1" min="0" value="${Math.round(order.projected_cash)}" style="width:110px; padding:5px 8px; font-size:14px;"> 元
        </div>
        <button class="btn btn-save" onclick="applyAndSaveProjected()">已按清单成交，保存为最新持仓</button>
      </div>`;
    }
    box.innerHTML = html;
  }

  const tbody = document.getElementById('compareTableBody');
  tbody.innerHTML = '';
  order.rows.forEach(r => {
    let deltaText = '不变';
    let deltaColor = '#64748b';
    if (r.delta_shares > 0) {
      deltaText = `+${r.delta_shares} 股 (+${r.delta_shares/100}手)`;
      deltaColor = '#1d4ed8';
    } else if (r.delta_shares < 0) {
      deltaText = `${r.delta_shares} 股 (${r.delta_shares/100}手)`;
      deltaColor = '#b91c1c';
    }
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><strong>${r.code}</strong></td>
      <td>${r.name}</td>
      <td>${r.latest_price.toFixed(3)}</td>
      <td>${r.current_shares} (${r.current_lots}手)</td>
      <td>${(r.current_weight*100).toFixed(1)}%</td>
      <td><strong>${(r.target_weight*100).toFixed(1)}%</strong></td>
      <td><strong>${r.after_shares} (${r.after_lots}手)</strong></td>
      <td style="color:${deltaColor}; font-weight:600;">${deltaText}</td>
    `;
    tbody.appendChild(tr);
  });
}

async function loadInitialState() {
  const res = await fetch('/api/state');
  const data = await res.json();
  appSpecs = data.specs;
  latestPrices = data.prices;
  document.getElementById('verText').textContent = data.version;
  document.getElementById('asOfDate').textContent = data.as_of_date;
  document.getElementById('metricsBar').textContent =
    `20年验证基准 — 最近12年年化 ${data.cagr_12y}% (最大回撤 ${data.mdd_12y}%) | 完整20年年化 ${data.cagr_20y}% (最大回撤 ${data.mdd_20y}%)`;
  if (data.portfolio.updated_at) {
    document.getElementById('savedStamp').textContent = `已自动读取本地持仓记录（上次保存时间：${data.portfolio.updated_at}）`;
  }
  document.getElementById('cashInput').value = data.portfolio.available_cash;
  renderHoldingsForm(appSpecs, data.portfolio.holdings, latestPrices);
  updateLiveSummary();
  renderPlan(data.initial_order);
}

async function computePlan() {
  const payload = collectFormInputs();
  const res = await fetch('/api/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const order = await res.json();
  renderPlan(order);
}

async function saveManualInputs() {
  const payload = collectFormInputs();
  const res = await fetch('/api/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const saved = await res.json();
  document.getElementById('savedStamp').textContent = `已保存本地持仓记录（保存时间：${saved.updated_at}）`;
  showToast('当前输入持仓已保存');
  await computePlan();
}

async function applyAndSaveProjected() {
  if (!lastProjected) return;
  const cashEl = document.getElementById('projCashInput');
  const cashVal = cashEl ? parseFloat(cashEl.value || '0') : lastProjected.available_cash;
  const payload = {
    holdings: lastProjected.holdings,
    available_cash: isNaN(cashVal) || cashVal < 0 ? 0 : cashVal
  };
  const res = await fetch('/api/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const saved = await res.json();
  document.getElementById('savedStamp').textContent = `已保存成交后最新持仓（保存时间：${saved.updated_at}）`;
  document.getElementById('cashInput').value = saved.available_cash;
  renderHoldingsForm(appSpecs, saved.holdings, latestPrices);
  updateLiveSummary();
  showToast('成交后最新持仓已保存');
  await computePlan();
}

async function refreshMarket() {
  const res = await fetch('/api/refresh', { method: 'POST' });
  const data = await res.json();
  latestPrices = data.prices;
  document.getElementById('asOfDate').textContent = data.as_of_date;
  const curr = collectFormInputs();
  renderHoldingsForm(appSpecs, curr.holdings, latestPrices);
  updateLiveSummary();
  await computePlan();
  showToast('最新行情已刷新');
}

loadInitialState();
</script>
</body>
</html>
"""


class StrategyWebContext:
    def __init__(
        self,
        version: str = "v1.0",
        cache_dir: str = DEFAULT_CACHE_DIR,
        portfolio_path: str = DEFAULT_PORTFOLIO_PATH,
    ) -> None:
        self.cfg: StrategyConfig = STRATEGY_REGISTRY[version]
        self.cache_dir = cache_dir
        self.portfolio_path = portfolio_path
        self.bt: BacktestResult = run_backtest(load_dataset_20yr(cache_dir), self.cfg)
        self.m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "12y")
        self.m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "20y")

    def reload_market(self) -> None:
        self.bt = run_backtest(load_dataset_20yr(self.cache_dir), self.cfg)
        self.m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "12y")
        self.m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "20y")

    def get_state_payload(self) -> dict:
        state = load_portfolio(self.cfg, self.portfolio_path)
        prices = fetch_latest_prices(self.cfg, self.cache_dir)
        order = build_rebalance_order(self.bt, state.holdings, state.available_cash, self.cache_dir)
        specs = [{"code": s.code, "name": s.name} for s in list_all_specs(self.cfg)]
        return {
            "version": self.cfg.version,
            "as_of_date": order.as_of_date,
            "cagr_12y": f"{self.m12.cagr * 100:.2f}",
            "mdd_12y": f"{self.m12.max_drawdown * 100:.2f}",
            "cagr_20y": f"{self.m20.cagr * 100:.2f}",
            "mdd_20y": f"{self.m20.max_drawdown * 100:.2f}",
            "specs": specs,
            "prices": prices,
            "portfolio": asdict(state),
            "initial_order": order.to_dict(),
        }


def create_http_server(
    host: str,
    port: int,
    ctx: StrategyWebContext,
) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _send_json(self, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            return json.loads(raw)

        def do_GET(self) -> None:
            if self.path == "/" or self.path.startswith("/?"):
                body = INDEX_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/state":
                self._send_json(ctx.get_state_payload())
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if self.path == "/api/plan":
                data = self._read_json_body()
                order = build_rebalance_order(
                    ctx.bt,
                    holdings=data.get("holdings", {}),
                    available_cash=float(data.get("available_cash", 0.0)),
                    cache_dir=ctx.cache_dir,
                )
                self._send_json(order.to_dict())
                return
            if self.path == "/api/save":
                data = self._read_json_body()
                saved = save_portfolio(
                    ctx.cfg,
                    holdings=data.get("holdings", {}),
                    available_cash=float(data.get("available_cash", 0.0)),
                    path=ctx.portfolio_path,
                )
                self._send_json(asdict(saved))
                return
            if self.path == "/api/refresh":
                ctx.reload_market()
                prices = fetch_latest_prices(ctx.cfg, ctx.cache_dir)
                as_of = ctx.bt.prices.index[-1].strftime("%Y-%m-%d")
                self._send_json({"as_of_date": as_of, "prices": prices})
                return
            self.send_response(404)
            self.end_headers()

    return ThreadingHTTPServer((host, port), Handler)


def launch_web_app(
    version: str = "v1.0",
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    ctx = StrategyWebContext(version=version)
    server = create_http_server(host, port, ctx)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"策略可视化操作台已启动，浏览器访问地址: {url}")
    print("保持本窗口开启即可使用，关闭本窗口即停止本地网页服务。")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    server.serve_forever()
