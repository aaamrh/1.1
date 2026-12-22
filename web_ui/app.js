import { HudBar } from './components/HudBar.js';
import { KpiBoard } from './components/KpiBoard.js';
import { ProfitChart } from './components/ProfitChart.js';
import { HoldingsLedger } from './components/HoldingsLedger.js';
import { OrderPanel } from './components/OrderPanel.js';
import { RecordsWindow } from './components/RecordsWindow.js';
import { closeAllPopconfirms, initCopyCodeDelegation } from './utils/format.js';

class StrategyDashboardApp {
  constructor() {
    this.specs = [];
    this.quotes = {};
    this.portfolio = null;
    this.benchmarkCurve = null;
    this.dividendStatus = null;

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
      onComputePlan: animate => this.computePlan(animate),
      onConfirmManualSave: () => this.saveManualInputs(),
    });

    this.orderPanel = new OrderPanel({
      mount: document.getElementById('orderMount'),
      onConfirmProjected: payload => this.saveProjectedOrder(payload),
      onCompletePendingWithdraw: (remCash, pendingAmt) => this.completePendingWithdraw(remCash, pendingAmt),
      onCancelPendingWithdraw: () => this.cancelPendingWithdraw(),
      onClaimOfficialDividend: dv => this.claimDividend(dv),
      onCashMismatchWarning: msg => this.hud.showToast(msg),
    });

    this.records = new RecordsWindow({
      mount: document.getElementById('recordsMount'),
      onConfirmCostPrice: (code, val) => this.saveCostPrice(code, val),
      onManualRecordDividend: dv => this.claimDividend(dv),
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
    this.orderPanel.update(order, this.portfolio, this.dividendStatus, animateSteps);
    this.records.updateCompareRows(order.rows);
    this.records.updateHistory(this.portfolio ? this.portfolio.history : []);
    this.records.updateDividends(this.dividendStatus);
  }

  async init() {
    const res = await fetch('/api/state');
    const data = await res.json();
    this.specs = data.specs;
    this.quotes = data.quotes;
    this.portfolio = data.portfolio;
    this.benchmarkCurve = data.benchmark_curve;
    this.dividendStatus = data.dividend_status;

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

  async computePlan(animateSteps = true) {
    const payload = this.ledger.collectInputs();
    const res = await fetch('/api/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    this.quotes = data.quotes;
    this.portfolio = data.portfolio;
    if (data.dividend_status) this.dividendStatus = data.dividend_status;
    this.ledger.updateHoldings(this.specs, payload.holdings, this.quotes);
    this.applyOrderView(data.order, data.account_curve, animateSteps);
  }

  async refreshQuotes(silent = false) {
    if (this.hud.isRefreshing) return;
    this.hud.resetCountdown();
    this.hud.setRefreshBusy(true);
    const payload = this.ledger.collectInputs();
    const res = await fetch('/api/quotes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    this.quotes = data.quotes;
    this.portfolio = data.portfolio;
    if (data.dividend_status) this.dividendStatus = data.dividend_status;
    this.ledger.updateHoldings(this.specs, payload.holdings, this.quotes);
    this.applyOrderView(data.order, data.account_curve, false);
    this.hud.setRefreshBusy(false);
    if (!silent) this.hud.showToast('已刷新盘口最新价格与盈亏');
  }

  async claimDividend(dv) {
    const res = await fetch('/api/claim_dividend', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        event_id: dv.event_id || '',
        code: dv.code,
        ex_date: dv.ex_date,
        pay_date: dv.pay_date,
        shares: dv.shares || 0,
        per_share_cash: dv.per_share_cash || 0,
        amount: dv.amount,
        note: dv.note || '官方现金分红入账',
        push_git: true,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    this.dividendStatus = respData.dividend_status;
    closeAllPopconfirms();
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);
    const syncNote = respData.git_sync ? respData.git_sync.message : '现金分红已入账';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.hud.showToast(`已入账分红 +¥${Number(dv.amount).toFixed(2)}`);
    await this.computePlan(false);
  }

  async saveBaseInvested(cleanVal) {
    const curr = this.ledger.collectInputs();
    const res = await fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: curr.holdings,
        available_cash: curr.available_cash,
        net_invested_capital: cleanVal,
        record_snapshot: false,
        push_git: true,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);
    closeAllPopconfirms();
    this.hud.showToast(respData.git_sync ? respData.git_sync.message : '累计净投入本金已校准');
    await this.computePlan(false);
  }

  async saveCostPrice(code, val) {
    const curr = this.ledger.collectInputs();
    const overrides = { [code]: val };
    const res = await fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: curr.holdings,
        available_cash: curr.available_cash,
        cost_prices_override: overrides,
        record_snapshot: false,
        push_git: true,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    closeAllPopconfirms();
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
    const res = await fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: curr.holdings,
        available_cash: effCash,
        net_invested_capital: baseInv,
        record_snapshot: false,
        push_git: true,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    closeAllPopconfirms();
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);
    const syncNote = respData.git_sync ? respData.git_sync.message : '本地已保存';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.hud.showToast(syncNote);
    await this.computePlan(false);
  }

  async saveProjectedOrder({
    holdings,
    available_cash,
    net_invested_capital,
    pending_withdrawal = 0.0,
    custom_note = '',
    push_git,
  }) {
    const res = await fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings,
        available_cash,
        net_invested_capital,
        pending_withdrawal,
        custom_note,
        record_snapshot: true,
        push_git,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    closeAllPopconfirms();
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);
    const syncNote = respData.git_sync ? respData.git_sync.message : '已归档最新持仓';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.ledger.updateHoldings(this.specs, this.portfolio.holdings, this.quotes);
    this.hud.showToast(syncNote);
    await this.computePlan(false);
  }

  async completePendingWithdraw(remainingCash, pendingAmt) {
    const currHoldings = this.portfolio ? this.portfolio.holdings : this.ledger.collectInputs().holdings;
    const newNetInv = (this.portfolio ? this.portfolio.net_invested_capital : 0) - pendingAmt;
    const res = await fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: currHoldings,
        available_cash: remainingCash,
        net_invested_capital: newNetInv,
        pending_withdrawal: 0.0,
        record_snapshot: true,
        push_git: true,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    closeAllPopconfirms();
    this.ledger.setCashInputs(this.portfolio.available_cash, 0);
    const syncNote = respData.git_sync ? respData.git_sync.message : '已完成银证取款销账';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.hud.showToast(syncNote);
    await this.computePlan(false);
  }

  async cancelPendingWithdraw() {
    const currHoldings = this.portfolio ? this.portfolio.holdings : this.ledger.collectInputs().holdings;
    const currCash = this.portfolio ? this.portfolio.available_cash : 0;
    const res = await fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: currHoldings,
        available_cash: currCash,
        pending_withdrawal: 0.0,
        record_snapshot: false,
        push_git: true,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    closeAllPopconfirms();
    this.hud.showToast('已取消待取款计划');
    await this.computePlan(false);
  }
}

const app = new StrategyDashboardApp();
app.init();
