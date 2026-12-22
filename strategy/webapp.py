from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import webbrowser
from strategy.config import STRATEGY_REGISTRY, StrategyConfig
from strategy.data import DEFAULT_CACHE_DIR, QuoteItem, load_dataset_20yr
from strategy.engine import BacktestResult, evaluate_period, run_backtest
from strategy.portfolio import (
    DEFAULT_PORTFOLIO_PATH,
    GitSyncResult,
    build_rebalance_order,
    fetch_quotes_with_cache_backup,
    list_all_specs,
    load_portfolio,
    save_portfolio,
    sync_portfolio_to_git,
)

INDEX_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>A股场内ETF策略操作台</title>
<style>
  :root {
    --bg: #F4F0E8;
    --surface: #FFFFFF;
    --surface-muted: #F7F4EE;
    --surface-hover: #EFECE4;
    --line-subtle: #EFEBE3;
    --ink: #1F1E1C;
    --muted: #847E76;
    --coral: #E8503A;
    --coral-bg: #FDF1EE;
    --mint: #1D9A6C;
    --mint-bg: #EEF9F4;
    --amber-bg: #FCF6E8;
    --amber-text: #9A6700;
    --card-shadow: 0 1px 2px rgba(31, 30, 28, 0.03), 0 8px 24px rgba(31, 30, 28, 0.035);
    --pop-shadow: 0 4px 12px rgba(31, 30, 28, 0.08), 0 16px 36px rgba(31, 30, 28, 0.10);
  }
  html {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Microsoft YaHei", "PingFang SC", -apple-system, sans-serif;
    background-color: var(--bg);
    color: var(--ink);
    line-height: 1.5;
  }
  .num {
    font-variant-numeric: tabular-nums;
  }
  .wrap {
    max-width: 1100px;
    margin: 0 auto;
    padding: 32px 20px 56px;
  }

  /* 顶部极简标题栏 */
  .topbar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    margin-bottom: 24px;
  }
  .eyebrow {
    display: inline-block;
    background: var(--ink);
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 6px;
    margin-bottom: 8px;
  }
  .page-title {
    margin: 0;
    font-size: 26px;
    font-weight: 800;
    letter-spacing: -0.3px;
    text-wrap: balance;
  }
  .page-title .accent {
    color: var(--coral);
    margin-left: 4px;
  }
  .bench-note {
    font-size: 13px;
    color: var(--muted);
    margin-top: 4px;
    font-variant-numeric: tabular-nums;
  }
  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  .meta-chip {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: var(--surface);
    padding: 8px 14px;
    border-radius: 999px;
    font-size: 13px;
    color: var(--muted);
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.03);
    font-variant-numeric: tabular-nums;
  }
  .meta-chip strong { color: var(--ink); }
  .status-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--mint);
  }
  .auto-label {
    cursor: pointer;
    user-select: none;
  }
  .auto-label input {
    accent-color: var(--ink);
    margin: 0;
    cursor: pointer;
  }

  /* 按钮体系：无粗边，干净胶囊 */
  .btn {
    cursor: pointer;
    font-family: inherit;
    border: none;
    outline: none;
    border-radius: 999px;
    min-height: 40px;
    padding: 9px 18px;
    font-size: 14px;
    font-weight: 600;
    transition-property: transform, background-color, opacity;
    transition-duration: 150ms;
    transition-timing-function: ease-out;
  }
  .btn:focus-visible {
    outline: 2px solid rgba(31, 30, 28, 0.25);
    outline-offset: 2px;
  }
  .btn:active { transform: scale(0.97); }
  .btn-light {
    background: var(--surface);
    color: var(--ink);
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
  }
  .btn-light:hover { background: var(--surface-hover); }
  .btn-dark {
    width: 100%;
    background: var(--ink);
    color: #FFFFFF;
    font-size: 15px;
    min-height: 44px;
  }
  .btn-dark:hover { background: #33312E; }
  .btn-coral {
    background: var(--coral);
    color: #FFFFFF;
  }
  .btn-coral:hover { background: #D6432E; }
  .btn-subtle {
    background: var(--surface-muted);
    color: var(--ink);
    font-size: 13px;
    min-height: 34px;
    padding: 6px 14px;
  }
  .btn-subtle:hover { background: var(--surface-hover); }

  /* 纯白无框大圆角卡片 */
  .card {
    background: var(--surface);
    border-radius: 18px;
    box-shadow: var(--card-shadow);
    padding: 22px 24px;
    margin-bottom: 18px;
  }

  /* 顶部整合4列盈亏总览条（单张白卡，内部仅浅细竖线分隔） */
  .kpi-strip {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 0;
    padding: 20px 8px;
  }
  @media (max-width: 860px) {
    .kpi-strip { grid-template-columns: repeat(2, 1fr); row-gap: 18px; }
  }
  @media (max-width: 520px) {
    .kpi-strip { grid-template-columns: 1fr; }
  }
  .kpi-cell {
    position: relative;
    padding: 0 20px;
    border-right: 1px solid var(--line-subtle);
  }
  .kpi-cell:last-child { border-right: none; }
  @media (max-width: 860px) {
    .kpi-cell:nth-child(2) { border-right: none; }
  }
  .kpi-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 13px;
    color: var(--muted);
    margin-bottom: 6px;
  }
  .kpi-val {
    font-size: 25px;
    font-weight: 800;
    letter-spacing: -0.4px;
    font-variant-numeric: tabular-nums;
  }
  .kpi-foot {
    font-size: 12px;
    color: var(--muted);
    margin-top: 4px;
    font-variant-numeric: tabular-nums;
  }
  .pnl-up { color: var(--coral); }
  .pnl-down { color: var(--mint); }
  .pnl-flat { color: var(--ink); }

  /* 主双栏 */
  .main-grid {
    display: grid;
    grid-template-columns: 420px 1fr;
    gap: 18px;
    align-items: stretch;
  }
  @media (max-width: 920px) {
    .main-grid { grid-template-columns: 1fr; }
  }
  .section-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 14px;
  }
  .section-title {
    margin: 0;
    font-size: 16px;
    font-weight: 700;
  }
  .section-sub {
    font-size: 12px;
    color: var(--muted);
  }

  /* 左侧极简列表（无嵌套外框，仅浅底线分隔） */
  .etf-list {
    margin-bottom: 16px;
  }
  .etf-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding: 11px 0;
    border-bottom: 1px solid var(--line-subtle);
  }
  .etf-item:first-child { padding-top: 4px; }
  .etf-info-title {
    font-size: 14px;
    font-weight: 700;
  }
  .etf-info-title .code {
    color: var(--muted);
    font-weight: 600;
    margin-right: 4px;
    font-variant-numeric: tabular-nums;
  }
  .etf-info-sub {
    font-size: 12px;
    color: var(--muted);
    margin-top: 2px;
    font-variant-numeric: tabular-nums;
  }
  .etf-right {
    text-align: right;
  }
  input[type="number"] {
    font-family: inherit;
    font-variant-numeric: tabular-nums;
    width: 124px;
    padding: 8px 11px;
    font-size: 14px;
    font-weight: 700;
    color: var(--ink);
    background: var(--surface-muted);
    border: 1px solid transparent;
    border-radius: 10px;
    outline: none;
    text-align: right;
    transition-property: background-color, border-color;
    transition-duration: 150ms;
  }
  input[type="number"]:focus {
    background: #FFFFFF;
    border-color: #D0C9BE;
  }
  .cash-row {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin-bottom: 16px;
  }
  .cash-box {
    background: var(--surface-muted);
    border-radius: 12px;
    padding: 10px 12px;
  }
  .cash-box label {
    display: block;
    font-size: 12px;
    color: var(--muted);
    margin-bottom: 4px;
  }
  .cash-box input[type="number"] {
    width: 100%;
    background: #FFFFFF;
    text-align: left;
    padding: 7px 10px;
  }
  .left-foot {
    margin-top: 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  /* 右侧操作建议区（纯色柔和底块，零粗边框） */
  .notice-block {
    border-radius: 12px;
    padding: 14px 16px;
    font-size: 15px;
    font-weight: 700;
    margin-bottom: 16px;
    text-wrap: pretty;
  }
  .notice-ok { background: var(--mint-bg); color: #116B49; }
  .notice-buy { background: var(--surface-muted); color: var(--ink); }
  .notice-warn { background: var(--amber-bg); color: var(--amber-text); }

  .group-block {
    background: var(--surface-muted);
    border-radius: 14px;
    padding: 14px 16px;
    margin-bottom: 12px;
  }
  .group-label {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    margin-bottom: 8px;
  }
  .group-sell .group-label { color: var(--coral); }
  .order-row {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding: 8px 0;
    border-bottom: 1px solid rgba(0, 0, 0, 0.045);
    font-size: 14px;
    font-variant-numeric: tabular-nums;
  }
  .order-row:last-child { border-bottom: none; padding-bottom: 0; }
  .order-qty { font-weight: 700; font-size: 15px; }

  .alert-strip {
    background: var(--amber-bg);
    color: var(--amber-text);
    border-radius: 12px;
    padding: 12px 15px;
    font-size: 13px;
    margin-bottom: 12px;
    text-wrap: pretty;
  }
  .commit-bar {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding-top: 14px;
    margin-top: 14px;
    border-top: 1px solid var(--line-subtle);
  }

  /* 轻柔无黑框 Popconfirm 气泡 */
  .popconfirm {
    display: none;
    position: absolute;
    right: 0;
    bottom: calc(100% + 10px);
    width: 300px;
    background: var(--surface);
    border: 1px solid var(--line-subtle);
    border-radius: 14px;
    padding: 16px;
    box-shadow: var(--pop-shadow);
    z-index: 50;
  }
  .popconfirm.open { display: block; }
  .pop-title {
    font-size: 14px;
    font-weight: 700;
    margin-bottom: 8px;
  }
  .pop-actions {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 12px;
  }

  /* 底部单卡片胶囊 Tab 整合表 */
  .tabs-bar {
    display: inline-flex;
    background: var(--surface-muted);
    padding: 4px;
    border-radius: 999px;
    margin-bottom: 14px;
  }
  .tab-btn {
    cursor: pointer;
    font-family: inherit;
    border: none;
    background: transparent;
    color: var(--muted);
    font-size: 13px;
    font-weight: 600;
    padding: 6px 16px;
    border-radius: 999px;
    transition-property: background-color, color;
    transition-duration: 150ms;
  }
  .tab-btn.active {
    background: var(--surface);
    color: var(--ink);
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }
  th, td {
    padding: 11px 8px;
    border-bottom: 1px solid var(--line-subtle);
    text-align: right;
  }
  th:first-child, td:first-child,
  th:nth-child(2), td:nth-child(2) { text-align: left; }
  th {
    color: var(--muted);
    font-weight: 600;
    font-size: 12px;
  }
  tr:last-child td { border-bottom: none; }

  .link-btn {
    cursor: pointer;
    font-family: inherit;
    font-size: 12px;
    color: var(--muted);
    background: none;
    border: none;
    padding: 2px 6px;
    border-radius: 4px;
    text-decoration: underline;
  }
  .link-btn:hover { color: var(--ink); }

  .toast-pill {
    position: fixed;
    top: 20px;
    right: 24px;
    display: none;
    background: var(--ink);
    color: #FFFFFF;
    border-radius: 999px;
    padding: 9px 18px;
    font-size: 13px;
    font-weight: 600;
    box-shadow: var(--pop-shadow);
    z-index: 100;
  }
</style>
</head>
<body>
<div class="toast-pill" id="toastBox">操作已完成</div>

<div class="wrap">
  <div class="topbar">
    <div>
      <div class="eyebrow">策略 <span id="verText">v1.0</span></div>
      <h1 class="page-title">A股场内ETF<span class="accent">盈亏与月度操作台</span></h1>
      <div class="bench-note" id="metricsBadge">正在加载基准数据...</div>
    </div>

    <div class="toolbar">
      <div class="meta-chip">
        <span class="status-dot"></span>
        <span>报价 <strong id="quoteClockText">--</strong></span>
      </div>
      <label class="meta-chip auto-label" title="交易日开盘时段每60秒自动更新价格">
        <input type="checkbox" id="autoRefreshChk" checked onchange="toggleAutoRefresh()">
        <span>1分钟自动刷新 (<span id="countdownText">60s</span>)</span>
      </label>
      <button class="btn btn-light" onclick="manualRefreshQuotes()">立即刷新价格</button>
    </div>
  </div>

  <!-- 顶部单卡片4列盈亏看板 -->
  <div class="card kpi-strip">
    <div class="kpi-cell">
      <div class="kpi-head"><span>账户当前总资产</span></div>
      <div class="kpi-val" id="kpiTotalAssets">¥0</div>
      <div class="kpi-foot" id="kpiAssetBreakdown">持仓 ¥0 · 现金 ¥0</div>
    </div>

    <div class="kpi-cell">
      <div class="kpi-head">
        <span>累计投入总本金</span>
        <button class="link-btn" onclick="toggleBasePop()">校准</button>
      </div>
      <div class="kpi-val" id="kpiNetInvested">¥0</div>
      <div class="kpi-foot">新增工资自动累加，不混入盈亏</div>

      <div class="popconfirm" id="basePopBox" style="left:16px; right:auto; bottom:auto; top:calc(100% + 6px);">
        <div class="pop-title">校准累计投入总本金（元）</div>
        <input type="number" id="overrideInvestedInput" min="0" step="100" style="width:100%; text-align:left;">
        <div class="pop-actions">
          <button class="btn btn-subtle" onclick="closeBasePop()">取消</button>
          <button class="btn btn-coral" style="min-height:34px; padding:6px 14px; font-size:13px;" onclick="confirmBaseInvested()">保存</button>
        </div>
      </div>
    </div>

    <div class="kpi-cell">
      <div class="kpi-head">
        <span>累计净收益 / 亏损</span>
        <span class="num" id="kpiTotalPctBadge">0.00%</span>
      </div>
      <div class="kpi-val pnl-flat" id="kpiTotalPnl">¥0</div>
      <div class="kpi-foot" id="kpiSinceLast">较上次归档变动 ¥0</div>
    </div>

    <div class="kpi-cell">
      <div class="kpi-head">
        <span>今日盘中浮动盈亏</span>
        <span class="num" id="kpiTodayPctBadge">0.00%</span>
      </div>
      <div class="kpi-val pnl-flat" id="kpiTodayPnl">¥0</div>
      <div class="kpi-foot">对比昨日收盘市值</div>
    </div>
  </div>

  <!-- 中间双栏纯白卡片 -->
  <div class="main-grid">
    <div class="card">
      <div class="section-head">
        <h2 class="section-title">当前持仓与资金</h2>
        <span class="section-sub" id="savedStamp">首次建仓保持股数为 0</span>
      </div>

      <div class="etf-list" id="holdingsInputs"></div>

      <div class="cash-row">
        <div class="cash-box">
          <label for="cashInput">账上原有剩余现金（元）</label>
          <input type="number" id="cashInput" min="0" step="10" value="0" oninput="onFormEdited()">
        </div>
        <div class="cash-box">
          <label for="addedCapInput">本月新增本金 / 工资（元）</label>
          <input type="number" id="addedCapInput" step="100" value="0" oninput="onFormEdited()">
        </div>
      </div>

      <button class="btn btn-dark" onclick="computePlan()">生成操作单（仅试算 · 不记录）</button>

      <div class="left-foot">
        <span class="section-sub">随便试算不改账本 · 真买了在右侧确认</span>
        <button class="btn btn-subtle" onclick="saveManualInputs()">手动保存并同步 Git</button>
      </div>
    </div>

    <div class="card" style="display:flex; flex-direction:column; justify-content:space-between;">
      <div>
        <div class="section-head">
          <h2 class="section-title">本月操作建议</h2>
          <span class="section-sub">信号基准日 <span class="num" id="asOfDate">--</span></span>
        </div>
        <div id="planResultBox">
          <div class="section-sub">正在核算操作方案...</div>
        </div>
      </div>

      <div class="section-sub" style="padding-top:12px;">
        每月最后一个交易日 15:05 收盘后核查一次；若顺势品种未变且比例总差距不足 10%，无需任何交易。
      </div>
    </div>
  </div>

  <!-- 底部整合卡片：胶囊 Tab 切换对照表与正式成交记录 -->
  <div class="card">
    <div class="tabs-bar">
      <button class="tab-btn active" id="tabBtnCompare" onclick="switchTab('compare')">四只ETF盈亏与比例对照</button>
      <button class="tab-btn" id="tabBtnHistory" onclick="switchTab('history')">已确认成交记录 (<span id="histCount">0</span>)</button>
    </div>

    <div id="paneCompare" style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>代码</th>
            <th>名称</th>
            <th>最新价 (今日)</th>
            <th>成本价</th>
            <th>浮动盈亏</th>
            <th>现有股数 (占比)</th>
            <th>目标占比</th>
            <th>建议股数</th>
            <th>变动</th>
          </tr>
        </thead>
        <tbody id="compareTableBody"></tbody>
      </table>
    </div>

    <div id="paneHistory" style="display:none; overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>确认成交时间</th>
            <th>仓位变动内容</th>
            <th>累计投入总本金</th>
            <th>当时账户总资产</th>
            <th>累计净收益 / 亏损</th>
            <th>累计收益率</th>
          </tr>
        </thead>
        <tbody id="historyTableBody"></tbody>
      </table>
    </div>
  </div>
</div>

<script>
let appSpecs = [];
let latestQuotes = {};
let savedPortfolio = null;
let lastOrder = null;
let secondsLeft = 60;
let timerHandle = null;

function switchTab(which) {
  const isComp = which === 'compare';
  document.getElementById('paneCompare').style.display = isComp ? 'block' : 'none';
  document.getElementById('paneHistory').style.display = isComp ? 'none' : 'block';
  document.getElementById('tabBtnCompare').classList.toggle('active', isComp);
  document.getElementById('tabBtnHistory').classList.toggle('active', !isComp);
}

function showToast(msg) {
  const el = document.getElementById('toastBox');
  el.textContent = msg;
  el.style.display = 'block';
  setTimeout(() => { el.style.display = 'none'; }, 2600);
}

function fmtMoney(val, signed = false) {
  const absVal = Math.abs(val);
  const str = absVal >= 100 ? Math.round(absVal).toLocaleString() : absVal.toFixed(2);
  if (!signed) return '¥' + (val < -0.005 ? '-' : '') + str;
  if (val > 0.005) return '+¥' + str;
  if (val < -0.005) return '-¥' + str;
  return '¥0';
}

function fmtPct(ratio, signed = true) {
  const v = (ratio * 100).toFixed(2) + '%';
  if (!signed) return v;
  if (ratio > 0.00005) return '+' + v;
  return v;
}

function pnlClass(val) {
  if (val > 0.005) return 'pnl-up';
  if (val < -0.005) return 'pnl-down';
  return 'pnl-flat';
}

function renderHoldingsForm(specs, holdings, quotes) {
  const box = document.getElementById('holdingsInputs');
  box.innerHTML = '';
  specs.forEach(sp => {
    const sh = holdings[sp.code] || 0;
    const q = quotes[sp.code] || { price: 0, day_change_pct: 0 };
    const p = q.price || 0;
    const chg = q.day_change_pct || 0;
    const cls = pnlClass(chg);

    const div = document.createElement('div');
    div.className = 'etf-item';
    div.innerHTML = `
      <div>
        <div class="etf-info-title"><span class="code">${sp.code}</span>${sp.name}</div>
        <div class="etf-info-sub">
          ¥${p.toFixed(3)} <span class="${cls}" style="margin-left:4px;">${fmtPct(chg)}</span>
          <span style="margin-left:8px;" id="meta_${sp.code}">· ${Math.floor(sh/100)}手 (¥${Math.round(sh*p).toLocaleString()})</span>
        </div>
      </div>
      <div class="etf-right">
        <input type="number" id="sh_${sp.code}" min="0" step="100" value="${sh}" oninput="onFormEdited()" aria-label="${sp.name}持有股数">
      </div>
    `;
    box.appendChild(div);
  });
}

function collectFormInputs() {
  const holdings = {};
  appSpecs.forEach(sp => {
    const el = document.getElementById('sh_' + sp.code);
    const v = parseInt(el ? el.value : '0', 10);
    holdings[sp.code] = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
  });
  const cashRaw = parseFloat(document.getElementById('cashInput').value || '0');
  const addRaw = parseFloat(document.getElementById('addedCapInput').value || '0');
  return {
    holdings,
    available_cash: isNaN(cashRaw) || cashRaw < 0 ? 0 : cashRaw,
    added_capital: isNaN(addRaw) ? 0 : addRaw
  };
}

function onFormEdited() {
  appSpecs.forEach(sp => {
    const el = document.getElementById('sh_' + sp.code);
    const v = parseInt(el ? el.value : '0', 10);
    const sh = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
    const p = (latestQuotes[sp.code] && latestQuotes[sp.code].price) || 0;
    const m = document.getElementById('meta_' + sp.code);
    if (m) m.textContent = `· ${Math.floor(sh/100)}手 (¥${Math.round(sh*p).toLocaleString()})`;
  });
}

function renderKpiAndHistory(pnl, historyList) {
  document.getElementById('quoteClockText').textContent = pnl.quote_time || '--';
  document.getElementById('kpiTotalAssets').textContent = fmtMoney(pnl.total_assets, false);
  document.getElementById('kpiAssetBreakdown').textContent =
    `持仓 ${fmtMoney(pnl.holdings_value)} · 现金 ${fmtMoney(pnl.cash_total)}`;
  document.getElementById('kpiNetInvested').textContent = fmtMoney(pnl.net_invested, false);

  const totEl = document.getElementById('kpiTotalPnl');
  totEl.textContent = fmtMoney(pnl.total_pnl, true);
  totEl.className = 'kpi-val ' + pnlClass(pnl.total_pnl);
  const totPctEl = document.getElementById('kpiTotalPctBadge');
  totPctEl.textContent = fmtPct(pnl.total_pnl_pct, true);
  totPctEl.className = 'num ' + pnlClass(pnl.total_pnl);
  document.getElementById('kpiSinceLast').textContent =
    `较上次归档变动 ${fmtMoney(pnl.since_last_pnl, true)}`;

  const dayEl = document.getElementById('kpiTodayPnl');
  dayEl.textContent = fmtMoney(pnl.today_pnl, true);
  dayEl.className = 'kpi-val ' + pnlClass(pnl.today_pnl);
  const dayPctEl = document.getElementById('kpiTodayPctBadge');
  dayPctEl.textContent = fmtPct(pnl.today_pnl_pct, true);
  dayPctEl.className = 'num ' + pnlClass(pnl.today_pnl);

  const hBody = document.getElementById('historyTableBody');
  const count = historyList ? historyList.length : 0;
  document.getElementById('histCount').textContent = count;
  hBody.innerHTML = '';
  if (count === 0) {
    hBody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--muted);">暂无成交记录</td></tr>`;
    return;
  }
  [...historyList].reverse().forEach(item => {
    const cls = pnlClass(item.total_pnl);
    const desc = item.trade_summary || '确认更新持仓';
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${item.saved_date}</td>
      <td>${desc}</td>
      <td>${fmtMoney(item.net_invested)}</td>
      <td><strong>${fmtMoney(item.total_assets)}</strong></td>
      <td class="${cls}">${fmtMoney(item.total_pnl, true)}</td>
      <td class="${cls}">${fmtPct(item.total_pnl_pct, true)}</td>
    `;
    hBody.appendChild(tr);
  });
}

function renderOrder(order, historyList) {
  lastOrder = order;
  document.getElementById('asOfDate').textContent = order.as_of_date;
  renderKpiAndHistory(order.pnl, historyList);

  const box = document.getElementById('planResultBox');
  if (order.status === 'EMPTY') {
    box.innerHTML = `<div class="notice-block notice-warn">${order.headline}</div>`;
  } else {
    let nCls = 'notice-ok';
    if (order.status === 'REBALANCE') nCls = 'notice-warn';
    if (order.status === 'INITIAL_BUILD' || order.status === 'CASH_TOPUP_ONLY') nCls = 'notice-buy';

    let html = `<div class="notice-block ${nCls}">${order.headline}</div>`;

    if (order.sells && order.sells.length > 0) {
      html += `<div class="group-block group-sell"><div class="group-label">第一步 · 先卖出释放资金</div>`;
      order.sells.forEach(s => {
        html += `<div class="order-row">
          <span><strong>${s.code} ${s.name}</strong> <small style="color:var(--muted);">¥${s.latest_price.toFixed(3)}</small></span>
          <span class="order-qty pnl-up">卖出 ${s.shares} 股 (${s.lots}手 · 约 ${fmtMoney(s.estimated_amount)})</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (order.buys && order.buys.length > 0) {
      const headText = (order.sells && order.sells.length > 0)
        ? '第二步 · 再用可用资金买入'
        : '买入清单 · 在手机股票APP按整手委托';
      html += `<div class="group-block"><div class="group-label">${headText}</div>`;
      order.buys.forEach(b => {
        html += `<div class="order-row">
          <span><strong>${b.code} ${b.name}</strong> <small style="color:var(--muted);">¥${b.latest_price.toFixed(3)}</small></span>
          <span class="order-qty">买入 ${b.shares} 股 (${b.lots}手 · 约 ${fmtMoney(b.estimated_amount)})</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (order.stop_alert_code && order.stop_alert_price) {
      html += `<div class="alert-strip">
        <strong>手机APP到价提醒：</strong>请为 <strong>${order.stop_alert_code} ${order.stop_alert_name}</strong> 设置跌破
        <strong>¥${order.stop_alert_price.toFixed(3)}</strong> 提醒；若某日下午 14:55 确认跌破，当日 15:05 收盘后打开本页面更换。
      </div>`;
    }

    if (order.status !== 'HOLD_NO_ACTION') {
      html += `
      <div class="commit-bar">
        <div class="section-sub num">
          成交后预计剩余现金 <strong>${fmtMoney(order.projected_cash)}</strong> · 累计本金 <strong>${fmtMoney(order.projected_net_invested)}</strong>
        </div>
        <button class="btn btn-coral" onclick="openCommitPop()">我已按单确认买入/卖出（同步 Git）</button>

        <div class="popconfirm" id="commitPopBox">
          <div class="pop-title">确认已成交并同步至 GitHub？</div>
          <div class="section-sub" style="margin-bottom:6px;">成交后账上剩余零头现金（元）：</div>
          <input type="number" id="projCashInput" min="0" step="0.01" value="${order.projected_cash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:10px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; color:var(--muted); cursor:pointer;">
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--ink);">
            <span>同时推送至 GitHub 远程仓库</span>
          </label>
          <div class="pop-actions">
            <button class="btn btn-subtle" onclick="closeCommitPop()">取消</button>
            <button class="btn btn-coral" id="confirmPushBtn" style="min-height:34px; padding:6px 14px; font-size:13px;" onclick="confirmSaveProjected()">确定保存</button>
          </div>
        </div>
      </div>`;
    }
    box.innerHTML = html;
  }

  const tbody = document.getElementById('compareTableBody');
  tbody.innerHTML = '';
  order.rows.forEach(r => {
    let deltaText = '不变';
    let deltaCls = 'color:var(--muted);';
    if (r.delta_shares > 0) {
      deltaText = `+${r.delta_shares}股 (+${r.delta_shares/100}手)`;
      deltaCls = 'font-weight:700; color:var(--ink);';
    } else if (r.delta_shares < 0) {
      deltaText = `${r.delta_shares}股 (${r.delta_shares/100}手)`;
      deltaCls = 'font-weight:700; color:var(--coral);';
    }
    const dayCls = pnlClass(r.day_change_pct);
    const holdCls = pnlClass(r.holding_pnl);
    const costText = r.current_shares > 0 ? '¥' + r.cost_price.toFixed(3) : '--';
    const holdPnlText = r.current_shares > 0
      ? `${fmtMoney(r.holding_pnl, true)} (${fmtPct(r.holding_pnl_pct)})`
      : '--';

    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${r.code}</td>
      <td><strong>${r.name}</strong></td>
      <td>¥${r.latest_price.toFixed(3)} <span class="${dayCls}">${fmtPct(r.day_change_pct)}</span></td>
      <td>${costText}</td>
      <td class="${holdCls}">${holdPnlText}</td>
      <td>${r.current_shares} (${(r.current_weight*100).toFixed(1)}%)</td>
      <td>${(r.target_weight*100).toFixed(1)}%</td>
      <td><strong>${r.after_shares} (${r.after_lots}手)</strong></td>
      <td style="${deltaCls}">${deltaText}</td>
    `;
    tbody.appendChild(tr);
  });
}

function openCommitPop() {
  const el = document.getElementById('commitPopBox');
  if (el) el.classList.add('open');
}
function closeCommitPop() {
  const el = document.getElementById('commitPopBox');
  if (el) el.classList.remove('open');
}
function toggleBasePop() {
  const el = document.getElementById('basePopBox');
  if (!el) return;
  if (el.classList.contains('open')) {
    el.classList.remove('open');
  } else {
    document.getElementById('overrideInvestedInput').value =
      ((lastOrder && lastOrder.pnl) ? lastOrder.pnl.net_invested : 0).toFixed(2);
    el.classList.add('open');
  }
}
function closeBasePop() {
  document.getElementById('basePopBox').classList.remove('open');
}

async function confirmBaseInvested() {
  const val = parseFloat(document.getElementById('overrideInvestedInput').value || '0');
  const cleanVal = isNaN(val) || val < 0 ? 0 : val;
  const curr = collectFormInputs();
  const res = await fetch('/api/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      holdings: curr.holdings,
      available_cash: curr.available_cash,
      net_invested_capital: cleanVal,
      record_snapshot: false,
      push_git: true
    })
  });
  const respData = await res.json();
  savedPortfolio = respData.portfolio;
  document.getElementById('addedCapInput').value = 0;
  closeBasePop();
  showToast(respData.git_sync ? respData.git_sync.message : '累计投入总本金已校准');
  await computePlan();
}

async function loadInitialState() {
  const res = await fetch('/api/state');
  const data = await res.json();
  appSpecs = data.specs;
  latestQuotes = data.quotes;
  savedPortfolio = data.portfolio;
  document.getElementById('verText').textContent = data.version;
  document.getElementById('metricsBadge').textContent =
    `20年验证基准 · 近12年年化 ${data.cagr_12y}% (最大回撤 ${data.mdd_12y}%) · 完整20年年化 ${data.cagr_20y}%`;
  if (savedPortfolio.updated_at) {
    document.getElementById('savedStamp').textContent =
      `上次同步 ${savedPortfolio.updated_at.slice(0, 16)}`;
  }
  document.getElementById('cashInput').value = savedPortfolio.available_cash;
  document.getElementById('addedCapInput').value = 0;
  renderHoldingsForm(appSpecs, savedPortfolio.holdings, latestQuotes);
  renderOrder(data.initial_order, savedPortfolio.history);
}

async function computePlan() {
  const payload = collectFormInputs();
  const res = await fetch('/api/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  latestQuotes = data.quotes;
  savedPortfolio = data.portfolio;
  renderHoldingsForm(appSpecs, payload.holdings, latestQuotes);
  renderOrder(data.order, savedPortfolio.history);
}

async function manualRefreshQuotes() {
  secondsLeft = 60;
  const payload = collectFormInputs();
  const res = await fetch('/api/quotes', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  latestQuotes = data.quotes;
  savedPortfolio = data.portfolio;
  renderHoldingsForm(appSpecs, payload.holdings, latestQuotes);
  renderOrder(data.order, savedPortfolio.history);
  showToast('最新价格与盈亏已刷新');
}

async function saveManualInputs() {
  const curr = collectFormInputs();
  const effCash = Math.max(0, curr.available_cash + curr.added_capital);
  const baseInv = (savedPortfolio && savedPortfolio.net_invested_capital > 0)
    ? savedPortfolio.net_invested_capital + curr.added_capital
    : null;
  showToast('正在保存并同步至 GitHub...');
  const res = await fetch('/api/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      holdings: curr.holdings,
      available_cash: effCash,
      net_invested_capital: baseInv,
      record_snapshot: false,
      push_git: true
    })
  });
  const respData = await res.json();
  savedPortfolio = respData.portfolio;
  document.getElementById('cashInput').value = savedPortfolio.available_cash;
  document.getElementById('addedCapInput').value = 0;
  const syncNote = respData.git_sync ? respData.git_sync.message : '已保存';
  document.getElementById('savedStamp').textContent =
    `上次同步 ${savedPortfolio.updated_at.slice(0, 16)}`;
  showToast(syncNote);
  await computePlan();
}

async function confirmSaveProjected() {
  if (!lastOrder) return;
  const cashEl = document.getElementById('projCashInput');
  const cashVal = cashEl ? parseFloat(cashEl.value || '0') : lastOrder.projected_cash;
  const pushChk = document.getElementById('pushGitChk');
  const wantPush = pushChk ? pushChk.checked : true;
  const btn = document.getElementById('confirmPushBtn');
  if (btn) {
    btn.disabled = true;
    btn.textContent = wantPush ? '同步中...' : '保存中...';
  }
  const res = await fetch('/api/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      holdings: lastOrder.projected_holdings,
      available_cash: isNaN(cashVal) || cashVal < 0 ? 0 : cashVal,
      net_invested_capital: lastOrder.projected_net_invested,
      record_snapshot: true,
      push_git: wantPush
    })
  });
  const respData = await res.json();
  savedPortfolio = respData.portfolio;
  closeCommitPop();
  document.getElementById('cashInput').value = savedPortfolio.available_cash;
  document.getElementById('addedCapInput').value = 0;
  const syncNote = respData.git_sync ? respData.git_sync.message : '已归档';
  document.getElementById('savedStamp').textContent =
    `上次同步 ${savedPortfolio.updated_at.slice(0, 16)}`;
  renderHoldingsForm(appSpecs, savedPortfolio.holdings, latestQuotes);
  showToast(syncNote);
  await computePlan();
}

function isTradingSessionNow() {
  const now = new Date();
  const day = now.getDay();
  if (day === 0 || day === 6) return false;
  const mins = now.getHours() * 60 + now.getMinutes();
  return (mins >= 555 && mins <= 695) || (mins >= 775 && mins <= 910);
}

function toggleAutoRefresh() {
  secondsLeft = 60;
  const chk = document.getElementById('autoRefreshChk').checked;
  document.getElementById('countdownText').textContent = chk ? '60s' : '已暂停';
}

function startPollingLoop() {
  if (timerHandle) clearInterval(timerHandle);
  timerHandle = setInterval(async () => {
    const chk = document.getElementById('autoRefreshChk');
    if (!chk || !chk.checked) {
      document.getElementById('countdownText').textContent = '已暂停';
      return;
    }
    secondsLeft -= 1;
    if (secondsLeft <= 0) {
      secondsLeft = 60;
      if (isTradingSessionNow()) {
        await manualRefreshQuotes();
      }
    }
    document.getElementById('countdownText').textContent = secondsLeft + 's';
  }, 1000);
}

loadInitialState().then(() => startPollingLoop());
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
        use_live_quotes: bool = True,
    ) -> None:
        self.cfg: StrategyConfig = STRATEGY_REGISTRY[version]
        self.cache_dir = cache_dir
        self.portfolio_path = portfolio_path
        self.use_live_quotes = use_live_quotes
        self.bt: BacktestResult = run_backtest(load_dataset_20yr(cache_dir), self.cfg)
        self.m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "12y")
        self.m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "20y")
        self.latest_quotes: dict[str, QuoteItem] = fetch_quotes_with_cache_backup(
            self.cfg, self.cache_dir, use_live=self.use_live_quotes
        )

    def refresh_quotes(self) -> dict[str, QuoteItem]:
        self.latest_quotes = fetch_quotes_with_cache_backup(
            self.cfg, self.cache_dir, use_live=self.use_live_quotes
        )
        return self.latest_quotes

    def reload_daily_dataset(self) -> None:
        self.bt = run_backtest(load_dataset_20yr(self.cache_dir), self.cfg)
        self.m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "12y")
        self.m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "20y")
        self.refresh_quotes()

    def quotes_dict(self) -> dict[str, dict]:
        return {k: asdict(v) for k, v in self.latest_quotes.items()}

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
                self._send_json(
                    {
                        "quotes": ctx.quotes_dict(),
                        "portfolio": asdict(state),
                        "order": order.to_dict(),
                    }
                )
                return
            if self.path == "/api/save":
                data = self._read_json_body()
                exec_prices = {code: q.price for code, q in ctx.latest_quotes.items()}
                raw_net = data.get("net_invested_capital")
                net_arg = float(raw_net) if raw_net is not None else None
                saved = save_portfolio(
                    ctx.cfg,
                    holdings=data.get("holdings", {}),
                    available_cash=float(data.get("available_cash", 0.0)),
                    path=ctx.portfolio_path,
                    net_invested_capital=net_arg,
                    execution_prices=exec_prices,
                    record_snapshot=bool(data.get("record_snapshot", False)),
                )
                if bool(data.get("push_git", False)):
                    git_res = sync_portfolio_to_git(ctx.portfolio_path)
                else:
                    git_res = GitSyncResult(synced=False, message="已保存至本地文件（未勾选 Git 推送）")
                self._send_json({"portfolio": asdict(saved), "git_sync": asdict(git_res)})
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
