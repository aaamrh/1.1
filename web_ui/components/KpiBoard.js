import {
  animateNumber,
  closeAllPopconfirms,
  fmtExactMoney,
  fmtPct,
  openPopconfirmById,
  pnlClass,
  setButtonBusy,
} from '../utils/format.js';

export class KpiBoard {
  constructor({ mount, onConfirmBaseInvested }) {
    this.mount = mount;
    this.onConfirmBaseInvested = onConfirmBaseInvested;
    this.currentNetInvested = 0;
    this.renderShell();
  }

  renderShell() {
    this.mount.innerHTML = `
      <div class="kpi-grid" id="kpiGridRoot">
        <div class="kpi-card">
          <div class="kpi-label">
            <span style="display:inline-flex; align-items:center; gap:6px;">
              <span class="role-dot" style="width:10px; height:10px; background:var(--sky);"></span>
              账户当前总资产
            </span>
            <span>市值 + 现金</span>
          </div>
          <div class="kpi-value" id="kpiTotalAssets">¥0</div>
          <div class="kpi-sub">持仓市值 <span id="kpiHoldVal">¥0</span> · 可用资金 <span id="kpiCashVal">¥0</span></div>
        </div>

        <div class="kpi-card" id="kpiBaseCard">
          <div class="kpi-label">
            <span style="display:inline-flex; align-items:center; gap:6px;">
              <span class="role-dot" style="width:10px; height:10px; background:var(--amber);"></span>
              累计净投入本金
            </span>
            <button type="button" class="tiny-link" id="openBasePopBtn">校准本金</button>
          </div>
          <div class="kpi-value" id="kpiNetInvested">¥0</div>
          <div class="kpi-sub">转入累加 · 取款扣减 · 分红归入收益</div>

          <div class="popconfirm pop-top-left" id="basePopBox" style="left:0; right:auto; bottom:auto; top:calc(100% + 8px);">
            <div class="popconfirm-title">校准历史累计净投入本金（元）</div>
            <div class="popconfirm-desc">等于历史累计转入本金减去累计取款总额，不影响持仓股数与现金。</div>
            <input type="number" id="overrideInvestedInput" step="100" style="width:100%; text-align:left;">
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="cancelBasePopBtn">取消</button>
              <button type="button" class="btn-mini btn-mini-ok" id="okBasePopBtn">确定保存</button>
            </div>
          </div>
        </div>

        <div class="kpi-card">
          <div class="kpi-label">
            <span style="display:inline-flex; align-items:center; gap:6px;">
              <span class="role-dot" style="width:10px; height:10px; background:var(--purple);"></span>
              累计净收益 / 亏损
            </span>
            <span class="num" id="kpiTotalPctBadge">0.00%</span>
          </div>
          <div class="kpi-value pnl-flat" id="kpiTotalPnl">¥0</div>
          <div class="kpi-sub" id="kpiSinceLast">较上次保存变动：¥0</div>
        </div>

        <div class="kpi-card">
          <div class="kpi-label">
            <span style="display:inline-flex; align-items:center; gap:6px;">
              <span class="role-dot" style="width:10px; height:10px; background:var(--pink);"></span>
              今日盘中浮动盈亏
            </span>
            <span class="num" id="kpiTodayPctBadge">0.00%</span>
          </div>
          <div class="kpi-value pnl-flat" id="kpiTodayPnl">¥0</div>
          <div class="kpi-sub">对比昨日收盘市值涨跌</div>
        </div>
      </div>
    `;

    document.getElementById('basePopBox').addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('openBasePopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      document.getElementById('overrideInvestedInput').value = this.currentNetInvested.toFixed(2);
      openPopconfirmById('basePopBox');
    });
    document.getElementById('cancelBasePopBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('okBasePopBtn').addEventListener('click', async () => {
      const btn = document.getElementById('okBasePopBtn');
      const val = parseFloat(document.getElementById('overrideInvestedInput').value || '0');
      const cleanVal = isNaN(val) ? 0 : val;
      if (this.onConfirmBaseInvested) {
        setButtonBusy(btn, true, '同步中...');
        await this.onConfirmBaseInvested(cleanVal);
        setButtonBusy(btn, false);
      }
    });
  }

  update(pnl) {
    this.currentNetInvested = pnl.net_invested || 0;
    animateNumber(document.getElementById('kpiTotalAssets'), pnl.total_assets, v => fmtExactMoney(v, false));
    animateNumber(document.getElementById('kpiHoldVal'), pnl.holdings_value, v => fmtExactMoney(v, false));
    animateNumber(document.getElementById('kpiCashVal'), pnl.cash_total, v => fmtExactMoney(v, false));
    animateNumber(document.getElementById('kpiNetInvested'), pnl.net_invested, v => fmtExactMoney(v, false));

    const totEl = document.getElementById('kpiTotalPnl');
    totEl.className = 'kpi-value ' + pnlClass(pnl.total_pnl);
    animateNumber(totEl, pnl.total_pnl, v => fmtExactMoney(v, true));

    const totPctEl = document.getElementById('kpiTotalPctBadge');
    totPctEl.className = 'num ' + pnlClass(pnl.total_pnl);
    animateNumber(totPctEl, pnl.total_pnl_pct, v => fmtPct(v, true));

    document.getElementById('kpiSinceLast').textContent =
      `较上次保存变动：${fmtExactMoney(pnl.since_last_pnl, true)}`;

    const dayEl = document.getElementById('kpiTodayPnl');
    dayEl.className = 'kpi-value ' + pnlClass(pnl.today_pnl);
    animateNumber(dayEl, pnl.today_pnl, v => fmtExactMoney(v, true));

    const dayPctEl = document.getElementById('kpiTodayPctBadge');
    dayPctEl.className = 'num ' + pnlClass(pnl.today_pnl);
    animateNumber(dayPctEl, pnl.today_pnl_pct, v => fmtPct(v, true));
  }
}
