import {
  animateNumber,
  closeAllPopconfirms,
  fmtMoney,
  fmtPct,
  openPopconfirmById,
  pnlClass,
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
            <span>账户当前总资产</span>
            <span>市值 + 现金</span>
          </div>
          <div class="kpi-value" id="kpiTotalAssets">¥0</div>
          <div class="kpi-sub">持仓市值 <span id="kpiHoldVal">¥0</span> · 可用资金 <span id="kpiCashVal">¥0</span></div>
        </div>

        <div class="kpi-card" id="kpiBaseCard">
          <div class="kpi-label">
            <span>累计投入总本金</span>
            <button type="button" class="tiny-link" id="openBasePopBtn">校准本金</button>
          </div>
          <div class="kpi-value" id="kpiNetInvested">¥0</div>
          <div class="kpi-sub">新转入工资自动累加，不混淆盈亏</div>

          <div class="popconfirm pop-top-left" id="basePopBox" style="left:0; right:auto; bottom:auto; top:calc(100% + 8px);">
            <div class="popconfirm-title">校准历史累计投入总本金（元）</div>
            <div class="popconfirm-desc">仅修改总投入本金基准，不影响持仓股数与剩余现金。</div>
            <input type="number" id="overrideInvestedInput" min="0" step="100" style="width:100%; text-align:left;">
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="cancelBasePopBtn">取消</button>
              <button type="button" class="btn-mini btn-mini-ok" id="okBasePopBtn">确定保存</button>
            </div>
          </div>
        </div>

        <div class="kpi-card">
          <div class="kpi-label">
            <span>累计净收益 / 亏损</span>
            <span class="num" id="kpiTotalPctBadge">0.00%</span>
          </div>
          <div class="kpi-value pnl-flat" id="kpiTotalPnl">¥0</div>
          <div class="kpi-sub" id="kpiSinceLast">较上次保存变动：¥0</div>
        </div>

        <div class="kpi-card">
          <div class="kpi-label">
            <span>今日盘中浮动盈亏</span>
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
      const val = parseFloat(document.getElementById('overrideInvestedInput').value || '0');
      const cleanVal = isNaN(val) || val < 0 ? 0 : val;
      if (this.onConfirmBaseInvested) {
        await this.onConfirmBaseInvested(cleanVal);
      }
    });
  }

  update(pnl) {
    this.currentNetInvested = pnl.net_invested || 0;
    animateNumber(document.getElementById('kpiTotalAssets'), pnl.total_assets, v => fmtMoney(v, false));
    animateNumber(document.getElementById('kpiHoldVal'), pnl.holdings_value, v => fmtMoney(v, false));
    animateNumber(document.getElementById('kpiCashVal'), pnl.cash_total, v => fmtMoney(v, false));
    animateNumber(document.getElementById('kpiNetInvested'), pnl.net_invested, v => fmtMoney(v, false));

    const totEl = document.getElementById('kpiTotalPnl');
    totEl.className = 'kpi-value ' + pnlClass(pnl.total_pnl);
    animateNumber(totEl, pnl.total_pnl, v => fmtMoney(v, true));

    const totPctEl = document.getElementById('kpiTotalPctBadge');
    totPctEl.className = 'num ' + pnlClass(pnl.total_pnl);
    animateNumber(totPctEl, pnl.total_pnl_pct, v => fmtPct(v, true));

    document.getElementById('kpiSinceLast').textContent =
      `较上次保存变动：${fmtMoney(pnl.since_last_pnl, true)}`;

    const dayEl = document.getElementById('kpiTodayPnl');
    dayEl.className = 'kpi-value ' + pnlClass(pnl.today_pnl);
    animateNumber(dayEl, pnl.today_pnl, v => fmtMoney(v, true));

    const dayPctEl = document.getElementById('kpiTodayPctBadge');
    dayPctEl.className = 'num ' + pnlClass(pnl.today_pnl);
    animateNumber(dayPctEl, pnl.today_pnl_pct, v => fmtPct(v, true));
  }
}
