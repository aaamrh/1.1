import { HudBar } from './components/HudBar.js';
import { KpiBoard } from './components/KpiBoard.js';
import { ProfitChart } from './components/ProfitChart.js';
import { HoldingsLedger } from './components/HoldingsLedger.js';
import { OrderPanel } from './components/OrderPanel.js';
import { RecordsWindow } from './components/RecordsWindow.js';
import { closeAllPopconfirms, initCopyCodeDelegation, waitMs } from './utils/format.js';

class StrategyDashboardApp {
  constructor() {
    this.specs = [];
    this.quotes = {};
    this.portfolio = null;
    this.benchmarkCurve = null;

    this.hud = new HudBar({
      noticeMount: document.getElementById('hudNoticeMount'),
      pillMount: document.getElementById('hudPillMount'),
      onManualRefresh: silent => this.refreshQuotes(silent),
    });

    this.kpi = new KpiBoard({
      mount: document.getElementById('kpiMount'),
      onConfirmBaseInvested: cleanVal => this.saveBaseInvested(cleanVal),
    });

    this.chart = new ProfitChart({
      mount: document.getElementById('chartMount'),
    });

    this.ledger = new HoldingsLedger({
      mount: document.getElementById('ledgerMount'),
      onComputePlan: showLoader => this.computePlan(showLoader),
      onConfirmManualSave: () => this.saveManualInputs(),
    });

    this.orderPanel = new OrderPanel({
      mount: document.getElementById('orderMount'),
      onConfirmProjected: payload => this.saveProjectedOrder(payload),
    });

    this.records = new RecordsWindow({
      mount: document.getElementById('recordsMount'),
      onConfirmCostPrice: (code, val) => this.saveCostPrice(code, val),
    });

    document.addEventListener('click', () => closeAllPopconfirms());
    document.addEventListener('keydown', ev => {
      if (ev.key === 'Escape') closeAllPopconfirms();
    });

    initCopyCodeDelegation(code => {
      this.hud.showToast(`已复制代码 ${code}`);
    });
  }

  applyOrderView(order, accountCurve, animateSteps = false) {
    this.hud.updateQuoteTimestamp(order.pnl.quote_time);
    this.kpi.update(order.pnl);
    if (accountCurve) {
      this.chart.update(accountCurve, this.benchmarkCurve);
    }
    this.orderPanel.update(order, animateSteps);
    this.records.updateCompareRows(order.rows);
    this.records.updateHistory(this.portfolio ? this.portfolio.history : []);
  }

  async init() {
    const [res] = await Promise.all([fetch('/api/state'), waitMs(320)]);
    const data = await res.json();
    this.specs = data.specs;
    this.quotes = data.quotes;
    this.portfolio = data.portfolio;
    this.benchmarkCurve = data.benchmark_curve;

    document.getElementById('verText').textContent = data.version;
    document.getElementById('metricsBadge').textContent =
      `近12年年化 ${data.cagr_12y}% (回撤 ${data.mdd_12y}%) · 20年年化 ${data.cagr_20y}%`;

    if (this.portfolio.updated_at) {
      this.ledger.setSavedStamp(`已载入账本（上次同步：${this.portfolio.updated_at}）`);
    }
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);

    document.getElementById('bootOverlay').classList.add('done');
    this.ledger.updateHoldings(this.specs, this.portfolio.holdings, this.quotes);
    this.applyOrderView(data.initial_order, data.account_curve, true);
    this.hud.startPolling();
  }

  async computePlan(showLoader = true) {
    if (showLoader && this.hud.isBusy) return;
    const payload = this.ledger.collectInputs();
    if (showLoader) this.hud.setLoading(true, '正在核算本月操作单...');
    const tasks = [
      fetch('/api/plan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    ];
    if (showLoader) tasks.push(waitMs(420));
    const [res] = await Promise.all(tasks);
    const data = await res.json();
    this.quotes = data.quotes;
    this.portfolio = data.portfolio;
    this.ledger.updateHoldings(this.specs, payload.holdings, this.quotes);
    this.applyOrderView(data.order, data.account_curve, true);
    if (showLoader) this.hud.setLoading(false);
  }

  async refreshQuotes(silent = false) {
    if (this.hud.isBusy) return;
    this.hud.resetCountdown();
    const payload = this.ledger.collectInputs();
    this.hud.setLoading(true, '正在拉取盘口最新报价...');
    const [res] = await Promise.all([
      fetch('/api/quotes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
      waitMs(460),
    ]);
    const data = await res.json();
    this.quotes = data.quotes;
    this.portfolio = data.portfolio;
    this.ledger.updateHoldings(this.specs, payload.holdings, this.quotes);
    this.applyOrderView(data.order, data.account_curve, false);
    this.hud.setLoading(false, '', !silent);
    if (!silent) this.hud.showToast('已刷新盘口最新价格与盈亏');
  }

  async saveBaseInvested(cleanVal) {
    const curr = this.ledger.collectInputs();
    this.hud.setLoading(true, '正在同步累计本金...');
    const [res] = await Promise.all([
      fetch('/api/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          holdings: curr.holdings,
          available_cash: curr.available_cash,
          net_invested_capital: cleanVal,
          record_snapshot: false,
          push_git: true,
        }),
      }),
      waitMs(420),
    ]);
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);
    closeAllPopconfirms();
    this.hud.setLoading(false, '', true);
    this.hud.showToast(respData.git_sync ? respData.git_sync.message : '累计投入总本金已校准');
    await this.computePlan(false);
  }

  async saveCostPrice(code, val) {
    const curr = this.ledger.collectInputs();
    const overrides = { [code]: val };
    this.hud.setLoading(true, '正在同步成本单价...');
    const [res] = await Promise.all([
      fetch('/api/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          holdings: curr.holdings,
          available_cash: curr.available_cash,
          cost_prices_override: overrides,
          record_snapshot: false,
          push_git: true,
        }),
      }),
      waitMs(420),
    ]);
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    closeAllPopconfirms();
    this.hud.setLoading(false, '', true);
    this.hud.showToast(respData.git_sync ? respData.git_sync.message : '成本单价已更新');
    await this.computePlan(false);
  }

  async saveManualInputs() {
    const curr = this.ledger.collectInputs();
    const effCash = Math.max(0, curr.available_cash + curr.added_capital);
    const hasHistoryBase = this.portfolio && (this.portfolio.updated_at !== '' || this.portfolio.net_invested_capital !== 0);
    const baseInv = hasHistoryBase
      ? this.portfolio.net_invested_capital + curr.added_capital
      : null;
    closeAllPopconfirms();
    this.hud.setLoading(true, '正在保存并推送到 GitHub...');
    const [res] = await Promise.all([
      fetch('/api/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          holdings: curr.holdings,
          available_cash: effCash,
          net_invested_capital: baseInv,
          record_snapshot: false,
          push_git: true,
        }),
      }),
      waitMs(460),
    ]);
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);
    const syncNote = respData.git_sync ? respData.git_sync.message : '本地已保存';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.hud.setLoading(false, '', true);
    this.hud.showToast(syncNote);
    await this.computePlan(false);
  }

  async saveProjectedOrder({ holdings, available_cash, net_invested_capital, push_git }) {
    this.hud.setLoading(true, push_git ? '正在保存新仓位并推送 GitHub...' : '正在保存新仓位...');
    const [res] = await Promise.all([
      fetch('/api/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          holdings,
          available_cash,
          net_invested_capital,
          record_snapshot: true,
          push_git,
        }),
      }),
      waitMs(460),
    ]);
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    closeAllPopconfirms();
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);
    const syncNote = respData.git_sync ? respData.git_sync.message : '已归档最新持仓';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.ledger.updateHoldings(this.specs, this.portfolio.holdings, this.quotes);
    this.hud.setLoading(false, '', true);
    this.hud.showToast(syncNote);
    await this.computePlan(false);
  }
}

const app = new StrategyDashboardApp();
app.init();
