import { HudBar } from './components/HudBar.js';
import { KpiBoard } from './components/KpiBoard.js';
import { ProfitChart } from './components/ProfitChart.js';
import { HoldingsLedger } from './components/HoldingsLedger.js';
import { OrderPanel } from './components/OrderPanel.js';
import { RecordsWindow } from './components/RecordsWindow.js';
import { PuppyEye } from './components/PuppyEye.js';
import { PullLamp } from './components/PullLamp.js';
import {
  closeAllPopconfirms,
  initCopyCodeDelegation,
  onPrivacyChange,
  onThemeChange,
  toggleDarkMode,
  togglePrivacyHidden,
} from './utils/format.js';

class StrategyDashboardApp {
  constructor() {
    this.specs = [];
    this.quotes = {};
    this.portfolio = null;
    this.benchmarkCurve = null;
    this.dividendStatus = null;
    this.activeWithdrawTrialAmt = 0;
    this.lastOrder = null;
    this.lastAccountCurve = null;

    const handleTogglePrivacy = () => {
      const hidden = togglePrivacyHidden();
      this.hud.showToast(hidden ? '已隐藏金额与标的代码' : '已恢复显示金额与标的代码');
    };

    this.puppyEye = new PuppyEye({
      mount: document.getElementById('globalPuppyMount'),
      onToggle: handleTogglePrivacy,
    });

    this.hud = new HudBar({
      noticeMount: document.getElementById('hudNoticeMount'),
      pillMount: document.getElementById('hudPillMount'),
      onManualRefresh: silent => this.refreshQuotes(silent),
    });

    this.pullLamp = new PullLamp({
      mount: document.getElementById('globalLampMount'),
      onToggleTheme: () => {
        const dark = toggleDarkMode();
        this.hud.showToast(dark ? '已关灯（暗夜模式）' : '已开灯（日间模式）');
      },
    });

    this.kpi = new KpiBoard({
      mount: document.getElementById('kpiMount'),
      onConfirmBaseInvested: cleanVal => this.saveBaseInvested(cleanVal),
      onDepositCash: (amt, pushGit) => this.depositCash(amt, pushGit),
      onDirectWithdrawCash: (amt, pushGit) => this.directWithdrawCash(amt, pushGit),
      onPlanSellWithdraw: amt => this.planSellWithdraw(amt),
      onCompleteLockedWithdraw: (remCash, pendingAmt) => this.completePendingWithdraw(remCash, pendingAmt),
      onCancelLockedWithdraw: () => this.cancelPendingWithdraw(),
      onPrivacyNotice: msg => this.hud.showToast(msg),
    });

    this.chart = new ProfitChart({
      mount: document.getElementById('chartMount'),
    });

    this.ledger = new HoldingsLedger({
      mount: document.getElementById('ledgerMount'),
      onComputePlan: animate => {
        this.activeWithdrawTrialAmt = 0;
        return this.computePlan(animate);
      },
      onResetHoldings: async () => {
        this.activeWithdrawTrialAmt = 0;
        if (this.portfolio) {
          this.ledger.updateHoldings(this.specs, this.portfolio.holdings, this.quotes, this.portfolio.holdings);
        }
        await this.computePlan(false);
        this.hud.showToast('已恢复为账本持仓股数');
      },
      onConfirmManualSave: overrideCash => this.saveManualInputs(overrideCash),
      onPrivacyNotice: msg => this.hud.showToast(msg),
    });

    this.orderPanel = new OrderPanel({
      mount: document.getElementById('orderMount'),
      onConfirmProjected: payload => this.saveProjectedOrder(payload),
      onCompletePendingWithdraw: (remCash, pendingAmt) => this.completePendingWithdraw(remCash, pendingAmt),
      onCancelPendingWithdraw: () => this.cancelPendingWithdraw(),
      onClaimOfficialDividend: dv => this.claimDividend(dv),
      onCashMismatchWarning: msg => this.hud.showToast(msg),
      onExitWithdrawTrial: () => {
        this.activeWithdrawTrialAmt = 0;
        this.computePlan(true);
      },
    });

    this.records = new RecordsWindow({
      mount: document.getElementById('recordsMount'),
      onConfirmCostPrice: (code, val) => this.saveCostPrice(code, val),
      onManualRecordDividend: dv => this.claimDividend(dv),
      onPrivacyNotice: msg => this.hud.showToast(msg),
    });

    onPrivacyChange(() => {
      this.puppyEye.syncMaskState(true);
      this.ledger.refreshPrivacyState();
      if (this.lastOrder) {
        this.applyOrderView(this.lastOrder, this.lastAccountCurve, false);
      }
    });

    onThemeChange(() => {
      this.pullLamp.syncThemeState();
      this.chart.refreshActiveView();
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
    this.lastOrder = order;
    if (accountCurve) {
      this.lastAccountCurve = accountCurve;
    }
    const trialW = order.added_capital < 0 ? Math.abs(order.added_capital) : 0;
    this.hud.updateQuoteTimestamp(order.pnl.quote_time);
    this.kpi.update(order.pnl, order.available_cash, trialW);
    if (accountCurve) {
      this.chart.update(accountCurve, this.benchmarkCurve);
    }
    this.orderPanel.update(order, this.portfolio, this.dividendStatus, animateSteps);
    this.records.updateCompareRows(order.rows, this.portfolio ? this.portfolio.holdings : null);
    this.records.updateHistory(this.portfolio ? this.portfolio.history : []);
    this.records.updateDividends(this.dividendStatus);
  }

  syncLedgerCashFromPortfolio() {
    if (!this.portfolio) return;
    this.ledger.setCashInputs(this.portfolio.available_cash, this.portfolio.pending_withdrawal || 0);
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
      `12年年化 ${data.cagr_12y}% (回撤 ${data.mdd_12y}%) · 20年 ${data.cagr_20y}%`;

    if (this.portfolio.updated_at) {
      this.ledger.setSavedStamp(`上次同步：${this.portfolio.updated_at}`);
    }
    this.syncLedgerCashFromPortfolio();

    document.getElementById('bootOverlay').classList.add('done');
    this.ledger.updateHoldings(this.specs, this.portfolio.holdings, this.quotes, this.portfolio.holdings);
    this.applyOrderView(data.initial_order, data.account_curve, true);
    this.hud.startPolling();
  }

  async computePlan(animateSteps = true) {
    const payload = this.ledger.collectInputs();
    if (this.activeWithdrawTrialAmt > 0) {
      payload.added_capital = -this.activeWithdrawTrialAmt;
    }
    const res = await fetch('/api/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    this.quotes = data.quotes;
    this.portfolio = data.portfolio;
    if (data.dividend_status) this.dividendStatus = data.dividend_status;
    this.ledger.updateHoldings(
      this.specs,
      payload.holdings,
      this.quotes,
      this.portfolio ? this.portfolio.holdings : null,
    );
    this.applyOrderView(data.order, data.account_curve, animateSteps);
  }

  async refreshQuotes(silent = false) {
    if (this.hud.isRefreshing) return;
    this.hud.resetCountdown();
    this.hud.setRefreshBusy(true);
    const payload = this.ledger.collectInputs();
    if (this.activeWithdrawTrialAmt > 0) {
      payload.added_capital = -this.activeWithdrawTrialAmt;
    }
    const res = await fetch('/api/quotes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    this.quotes = data.quotes;
    this.portfolio = data.portfolio;
    if (data.dividend_status) this.dividendStatus = data.dividend_status;
    this.ledger.updateHoldings(
      this.specs,
      payload.holdings,
      this.quotes,
      this.portfolio ? this.portfolio.holdings : null,
    );
    this.applyOrderView(data.order, data.account_curve, false);
    this.hud.setRefreshBusy(false);
    if (!silent) this.hud.showToast('已刷新盘口最新价格与盈亏');
  }

  async depositCash(amount, pushGit = true) {
    const cleanAmt = Math.round(Math.max(0, Number(amount) || 0) * 100) / 100;
    if (cleanAmt <= 0) return;
    const baseHoldings = this.portfolio ? this.portfolio.holdings : this.ledger.collectInputs().holdings;
    const baseCash = this.portfolio ? this.portfolio.available_cash : this.ledger.collectInputs().available_cash;
    const hasHistoryBase = this.portfolio && (this.portfolio.updated_at !== '' || this.portfolio.net_invested_capital !== 0);
    const prevNet = hasHistoryBase ? this.portfolio.net_invested_capital : baseCash;

    const newCash = Math.round((baseCash + cleanAmt) * 100) / 100;
    const newNet = Math.round((prevNet + cleanAmt) * 100) / 100;

    this.activeWithdrawTrialAmt = 0;
    const res = await fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: baseHoldings,
        available_cash: newCash,
        net_invested_capital: newNet,
        record_snapshot: true,
        custom_note: '银证转入可用资金',
        push_git: pushGit,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    closeAllPopconfirms();
    this.syncLedgerCashFromPortfolio();
    const syncNote = respData.git_sync ? respData.git_sync.message : '已转入可用资金';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.hud.showToast(`已转入 +¥${cleanAmt.toFixed(2)} 至可投资金`);
    await this.computePlan(true);
  }

  async directWithdrawCash(amount, pushGit = true) {
    const cleanAmt = Math.round(Math.max(0, Number(amount) || 0) * 100) / 100;
    if (cleanAmt <= 0 || !this.portfolio) return;
    const locked = this.portfolio.pending_withdrawal || 0;
    const freeCash = Math.max(0, this.portfolio.available_cash - locked);
    if (cleanAmt > freeCash + 0.01) {
      this.hud.showToast('超出当前可投资金，请生成减仓取款单');
      return;
    }
    const newCash = Math.round(Math.max(0, this.portfolio.available_cash - cleanAmt) * 100) / 100;
    const newNet = Math.round((this.portfolio.net_invested_capital - cleanAmt) * 100) / 100;

    this.activeWithdrawTrialAmt = 0;
    const res = await fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: this.portfolio.holdings,
        available_cash: newCash,
        net_invested_capital: newNet,
        record_snapshot: true,
        push_git: pushGit,
      }),
    });
    const respData = await res.json();
    this.portfolio = respData.portfolio;
    if (respData.benchmark_curve) this.benchmarkCurve = respData.benchmark_curve;
    closeAllPopconfirms();
    this.syncLedgerCashFromPortfolio();
    const syncNote = respData.git_sync ? respData.git_sync.message : '已完成银证转出扣减';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.hud.showToast(`已从可投资金转出 ¥${cleanAmt.toFixed(2)}`);
    await this.computePlan(false);
  }

  async planSellWithdraw(amount) {
    const cleanAmt = Math.round(Math.max(0, Number(amount) || 0) * 100) / 100;
    if (cleanAmt <= 0) return;
    this.activeWithdrawTrialAmt = cleanAmt;
    closeAllPopconfirms();
    await this.computePlan(true);
    this.hud.showToast(`已生成 ¥${cleanAmt.toFixed(2)} 减仓取款试算单`);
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
    this.syncLedgerCashFromPortfolio();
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
    this.syncLedgerCashFromPortfolio();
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

  async saveManualInputs(overrideCash = null) {
    const curr = this.ledger.collectInputs();
    const effCash = overrideCash !== null ? overrideCash : curr.available_cash;
    const hasHistoryBase = this.portfolio && (this.portfolio.updated_at !== '' || this.portfolio.net_invested_capital !== 0);
    const baseInv = hasHistoryBase ? this.portfolio.net_invested_capital : null;
    this.activeWithdrawTrialAmt = 0;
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
    this.syncLedgerCashFromPortfolio();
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
    this.activeWithdrawTrialAmt = 0;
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
    this.syncLedgerCashFromPortfolio();
    const syncNote = respData.git_sync ? respData.git_sync.message : '已归档最新持仓';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.ledger.updateHoldings(this.specs, this.portfolio.holdings, this.quotes, this.portfolio.holdings);
    this.hud.showToast(syncNote);
    await this.computePlan(false);
  }

  async completePendingWithdraw(remainingCash, pendingAmt) {
    this.activeWithdrawTrialAmt = 0;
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
    this.syncLedgerCashFromPortfolio();
    const syncNote = respData.git_sync ? respData.git_sync.message : '已完成银证取款销账';
    this.ledger.setSavedStamp(`${syncNote}（时间：${this.portfolio.updated_at}）`);
    this.hud.showToast(syncNote);
    await this.computePlan(false);
  }

  async cancelPendingWithdraw() {
    this.activeWithdrawTrialAmt = 0;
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
    this.syncLedgerCashFromPortfolio();
    this.hud.showToast('已取消待取款锁定计划');
    await this.computePlan(false);
  }
}

const app = new StrategyDashboardApp();
app.init();
