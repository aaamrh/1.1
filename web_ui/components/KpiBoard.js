import {
  EYE_CLOSED_SVG,
  EYE_OPEN_SVG,
  animateNumber,
  closeAllPopconfirms,
  fmtExactMoney,
  fmtPct,
  isPrivacyHidden,
  openPopconfirmById,
  pnlClass,
  setButtonBusy,
} from '../utils/format.js';

export class KpiBoard {
  constructor({
    mount,
    onConfirmBaseInvested,
    onDepositCash,
    onDirectWithdrawCash,
    onPlanSellWithdraw,
    onCompleteLockedWithdraw,
    onCancelLockedWithdraw,
    onTogglePrivacy,
    onPrivacyNotice,
  }) {
    this.mount = mount;
    this.onConfirmBaseInvested = onConfirmBaseInvested;
    this.onDepositCash = onDepositCash;
    this.onDirectWithdrawCash = onDirectWithdrawCash;
    this.onPlanSellWithdraw = onPlanSellWithdraw;
    this.onCompleteLockedWithdraw = onCompleteLockedWithdraw;
    this.onCancelLockedWithdraw = onCancelLockedWithdraw;
    this.onTogglePrivacy = onTogglePrivacy;
    this.onPrivacyNotice = onPrivacyNotice;

    this.currentNetInvested = 0;
    this.currentHoldingsVal = 0;
    this.currentCashTotal = 0;
    this.currentInvestableCash = 0;
    this.currentLockedCash = 0;
    this.renderShell();
  }

  renderShell() {
    this.mount.innerHTML = `
      <div class="kpi-grid" id="kpiGridRoot">
        <div class="kpi-card" id="kpiAssetCard">
          <div class="kpi-label">
            <span style="display:inline-flex; align-items:center;">
              <span>总资产</span>
              <button type="button" class="kpi-eye-btn" id="kpiPrivacyBtn" title="隐藏或显示金额与标的代码">${EYE_OPEN_SVG}</button>
            </span>
            <span class="kpi-actions">
              <button type="button" class="kpi-act-btn act-in" id="openDepositPopBtn">+转入</button>
              <button type="button" class="kpi-act-btn act-out" id="openWithdrawPopBtn">−转出</button>
            </span>
          </div>
          <div class="kpi-value" id="kpiTotalAssets">¥0.00</div>
          <div class="kpi-sub">
            持仓 <span id="kpiHoldVal">¥0.00</span> · 可投资金 <span id="kpiCashVal">¥0.00</span>
            <span id="kpiLockedWrap" style="display:none;"> · <span class="locked-cash-tag" id="kpiLockedVal">锁定 ¥0.00</span></span>
          </div>

          <div class="popconfirm pop-top-left" id="depositPopBox" style="left:0; right:auto; bottom:auto; top:calc(100% + 8px); width:308px;">
            <div class="popconfirm-title">银证转入</div>
            <div class="popconfirm-desc" id="depositPopDesc">累加至可投资金与累计净本金</div>
            <input type="number" id="depositAmtInput" min="0.01" step="100" placeholder="转入金额（元）" style="width:100%; text-align:left; margin-bottom:8px;">
            <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
              <input type="checkbox" id="depositPushGitChk" checked style="accent-color:var(--royal);">
              <span>同步推送 Git</span>
            </label>
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="cancelDepositPopBtn">取消</button>
              <button type="button" class="btn-mini btn-mini-ok" id="okDepositPopBtn">确定转入</button>
            </div>
          </div>

          <div class="popconfirm pop-top-left" id="withdrawPopBox" style="left:0; right:auto; bottom:auto; top:calc(100% + 8px); width:318px;">
            <div id="withdrawFreshView">
              <div class="popconfirm-title">银证转出</div>
              <input type="number" id="withdrawAmtInput" min="0.01" step="100" placeholder="取款金额（元）" style="width:100%; text-align:left; margin-bottom:7px;">
              <div class="popconfirm-desc" id="withdrawModeHint" style="margin-bottom:8px;"></div>
              <label id="directWithdrawGitRow" style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
                <input type="checkbox" id="withdrawPushGitChk" checked style="accent-color:var(--royal);">
                <span>同步推送 Git</span>
              </label>
              <div class="popconfirm-actions">
                <button type="button" class="btn-mini btn-mini-cancel" id="cancelWithdrawPopBtn">取消</button>
                <button type="button" class="btn-mini btn-mini-ok" id="confirmWithdrawActionBtn">下一步</button>
              </div>
            </div>

            <div id="withdrawLockedView" style="display:none;">
              <div class="popconfirm-title" id="lockedPopTitle">T+1 银证转出销账</div>
              <div class="popconfirm-desc" id="lockedPopDesc"></div>
              <input type="number" id="kpiAfterLockedCashInput" min="0" step="0.01" style="width:100%; text-align:left; margin-bottom:8px;">
              <div class="popconfirm-actions" style="justify-content:space-between;">
                <button type="button" class="btn-mini btn-mini-cancel" id="kpiReleaseLockBtn">取消锁定</button>
                <div style="display:flex; gap:6px;">
                  <button type="button" class="btn-mini btn-mini-cancel" id="closeLockedPopBtn">关闭</button>
                  <button type="button" class="btn-mini btn-mini-ok" id="kpiFinishLockBtn">确认已转出</button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="kpi-card" id="kpiBaseCard">
          <div class="kpi-label">
            <span>累计净本金</span>
            <button type="button" class="tiny-link" id="openBasePopBtn">校准</button>
          </div>
          <div class="kpi-value" id="kpiNetInvested">¥0.00</div>
          <div class="kpi-sub">转入累加 · 取款扣减</div>

          <div class="popconfirm pop-top-left" id="basePopBox" style="left:0; right:auto; bottom:auto; top:calc(100% + 8px); width:286px;">
            <div class="popconfirm-title">校准累计净本金（元）</div>
            <div class="popconfirm-desc">历史累计转入减去累计取款</div>
            <input type="number" id="overrideInvestedInput" step="100" style="width:100%; text-align:left;">
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="cancelBasePopBtn">取消</button>
              <button type="button" class="btn-mini btn-mini-ok" id="okBasePopBtn">保存</button>
            </div>
          </div>
        </div>

        <div class="kpi-card">
          <div class="kpi-label">
            <span>累计净收益</span>
            <span class="num" id="kpiTotalPctBadge">0.00%</span>
          </div>
          <div class="kpi-value pnl-flat" id="kpiTotalPnl">¥0.00</div>
          <div class="kpi-sub" id="kpiSinceLast">较上次 ¥0.00</div>
        </div>

        <div class="kpi-card">
          <div class="kpi-label">
            <span>今日浮动盈亏</span>
            <span class="num" id="kpiTodayPctBadge">0.00%</span>
          </div>
          <div class="kpi-value pnl-flat" id="kpiTodayPnl">¥0.00</div>
          <div class="kpi-sub">对比昨日收盘</div>
        </div>
      </div>
    `;

    document.getElementById('kpiPrivacyBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      if (this.onTogglePrivacy) this.onTogglePrivacy();
    });

    document.getElementById('depositPopBox').addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('withdrawPopBox').addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('basePopBox').addEventListener('click', ev => ev.stopPropagation());

    document.getElementById('openDepositPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      if (isPrivacyHidden()) {
        if (this.onPrivacyNotice) this.onPrivacyNotice('请先点击小眼睛显示金额后再操作');
        return;
      }
      document.getElementById('depositAmtInput').value = '';
      document.getElementById('depositPopDesc').textContent =
        `当前可投资金 ${fmtExactMoney(this.currentInvestableCash)}，转入后同步累加净本金`;
      openPopconfirmById('depositPopBox');
    });
    document.getElementById('cancelDepositPopBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('okDepositPopBtn').addEventListener('click', async () => {
      const val = parseFloat(document.getElementById('depositAmtInput').value || '0');
      if (isNaN(val) || val <= 0) return;
      const wantPush = document.getElementById('depositPushGitChk').checked;
      const btn = document.getElementById('okDepositPopBtn');
      if (this.onDepositCash) {
        setButtonBusy(btn, true, '转入中...');
        await this.onDepositCash(val, wantPush);
        setButtonBusy(btn, false);
      }
    });

    document.getElementById('openWithdrawPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      if (isPrivacyHidden()) {
        if (this.onPrivacyNotice) this.onPrivacyNotice('请先点击小眼睛显示金额后再操作');
        return;
      }
      this.prepareWithdrawPop();
      openPopconfirmById('withdrawPopBox');
    });
    document.getElementById('withdrawAmtInput').addEventListener('input', () => this.refreshWithdrawHint());
    document.getElementById('cancelWithdrawPopBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('closeLockedPopBtn').addEventListener('click', () => closeAllPopconfirms());

    document.getElementById('confirmWithdrawActionBtn').addEventListener('click', async () => {
      const raw = parseFloat(document.getElementById('withdrawAmtInput').value || '0');
      const maxFree = this.currentHoldingsVal + this.currentInvestableCash;
      if (isNaN(raw) || raw <= 0 || maxFree <= 0) return;
      const amt = Math.min(raw, maxFree);
      const btn = document.getElementById('confirmWithdrawActionBtn');
      if (amt <= this.currentInvestableCash + 0.005) {
        const wantPush = document.getElementById('withdrawPushGitChk').checked;
        if (this.onDirectWithdrawCash) {
          setButtonBusy(btn, true, '扣减中...');
          await this.onDirectWithdrawCash(amt, wantPush);
          setButtonBusy(btn, false);
        }
      } else if (this.onPlanSellWithdraw) {
        setButtonBusy(btn, true, '核算中...');
        await this.onPlanSellWithdraw(amt);
        setButtonBusy(btn, false);
      }
    });

    document.getElementById('kpiFinishLockBtn').addEventListener('click', async () => {
      const rem = parseFloat(document.getElementById('kpiAfterLockedCashInput').value || '0');
      const btn = document.getElementById('kpiFinishLockBtn');
      if (this.onCompleteLockedWithdraw) {
        setButtonBusy(btn, true, '销账中...');
        await this.onCompleteLockedWithdraw(isNaN(rem) || rem < 0 ? 0 : rem, this.currentLockedCash);
        setButtonBusy(btn, false);
      }
    });

    document.getElementById('kpiReleaseLockBtn').addEventListener('click', async () => {
      const btn = document.getElementById('kpiReleaseLockBtn');
      if (this.onCancelLockedWithdraw) {
        setButtonBusy(btn, true, '取消中...');
        await this.onCancelLockedWithdraw();
        setButtonBusy(btn, false);
      }
    });

    document.getElementById('openBasePopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      if (isPrivacyHidden()) {
        if (this.onPrivacyNotice) this.onPrivacyNotice('请先点击小眼睛显示金额后再校准');
        return;
      }
      document.getElementById('overrideInvestedInput').value = this.currentNetInvested.toFixed(2);
      openPopconfirmById('basePopBox');
    });
    document.getElementById('cancelBasePopBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('okBasePopBtn').addEventListener('click', async () => {
      const btn = document.getElementById('okBasePopBtn');
      const val = parseFloat(document.getElementById('overrideInvestedInput').value || '0');
      const cleanVal = isNaN(val) ? 0 : val;
      if (this.onConfirmBaseInvested) {
        setButtonBusy(btn, true, '保存中...');
        await this.onConfirmBaseInvested(cleanVal);
        setButtonBusy(btn, false);
      }
    });

    this.syncPrivacyUi();
  }

  syncPrivacyUi() {
    const btn = document.getElementById('kpiPrivacyBtn');
    if (!btn) return;
    const masked = isPrivacyHidden();
    btn.classList.toggle('is-masked', masked);
    btn.innerHTML = masked ? EYE_CLOSED_SVG : EYE_OPEN_SVG;
    btn.title = masked ? '当前已隐藏金额与标的代码（点击恢复显示）' : '隐藏金额与标的代码（仅保留收益率）';
  }

  prepareWithdrawPop() {
    const freshView = document.getElementById('withdrawFreshView');
    const lockedView = document.getElementById('withdrawLockedView');
    if (this.currentLockedCash > 0.01) {
      freshView.style.display = 'none';
      lockedView.style.display = 'block';
      const afterCash = Math.max(0, this.currentCashTotal - this.currentLockedCash);
      document.getElementById('lockedPopTitle').textContent =
        `待转出：${fmtExactMoney(this.currentLockedCash)}`;
      document.getElementById('lockedPopDesc').textContent =
        `转出后账上剩余现金（元）：`;
      document.getElementById('kpiAfterLockedCashInput').value = afterCash.toFixed(2);
    } else {
      lockedView.style.display = 'none';
      freshView.style.display = 'block';
      document.getElementById('withdrawAmtInput').value = '';
      this.refreshWithdrawHint();
    }
  }

  refreshWithdrawHint() {
    const raw = parseFloat(document.getElementById('withdrawAmtInput').value || '0');
    const hintEl = document.getElementById('withdrawModeHint');
    const gitRow = document.getElementById('directWithdrawGitRow');
    const btn = document.getElementById('confirmWithdrawActionBtn');
    const maxFree = this.currentHoldingsVal + this.currentInvestableCash;

    if (isNaN(raw) || raw <= 0) {
      hintEl.style.color = 'var(--muted)';
      hintEl.textContent =
        `可投资金 ${fmtExactMoney(this.currentInvestableCash)} · 可取上限 ${fmtExactMoney(maxFree)}`;
      gitRow.style.display = 'none';
      btn.textContent = '下一步';
      return;
    }

    const amt = Math.min(raw, maxFree);
    if (amt <= this.currentInvestableCash + 0.005) {
      hintEl.style.color = '#0F6944';
      hintEl.textContent = `可投资金充足，无需卖出持仓`;
      gitRow.style.display = 'flex';
      btn.textContent = '确认已转出';
    } else {
      const shortfall = Math.max(0, amt - this.currentInvestableCash);
      hintEl.style.color = '#7C4D00';
      hintEl.textContent = `超出可投资金 ${fmtExactMoney(this.currentInvestableCash)}，需减仓补足 ${fmtExactMoney(shortfall)}`;
      gitRow.style.display = 'none';
      btn.textContent = '生成减仓单（试算）';
    }
  }

  update(pnl, actualAvailableCash = null, trialWithdrawAmt = 0) {
    this.syncPrivacyUi();
    const restoreOffset = trialWithdrawAmt > 0 ? trialWithdrawAmt : 0;
    const dispHold = pnl.holdings_value || 0;
    const dispLocked = pnl.locked_cash || 0;
    const dispCashTotal = (trialWithdrawAmt > 0 && actualAvailableCash !== null)
      ? actualAvailableCash
      : (pnl.cash_total || 0);
    const dispAssets = trialWithdrawAmt > 0 ? (dispHold + dispCashTotal) : (pnl.total_assets || 0);
    const dispNetInv = (pnl.net_invested || 0) + restoreOffset;
    const dispInvestable = Math.max(0, dispCashTotal - dispLocked);

    this.currentNetInvested = dispNetInv;
    this.currentHoldingsVal = dispHold;
    this.currentCashTotal = dispCashTotal;
    this.currentInvestableCash = dispInvestable;
    this.currentLockedCash = dispLocked;

    animateNumber(document.getElementById('kpiTotalAssets'), dispAssets, v => fmtExactMoney(v, false));
    animateNumber(document.getElementById('kpiHoldVal'), dispHold, v => fmtExactMoney(v, false));
    animateNumber(document.getElementById('kpiCashVal'), dispInvestable, v => fmtExactMoney(v, false));
    animateNumber(document.getElementById('kpiNetInvested'), dispNetInv, v => fmtExactMoney(v, false));

    const lockedWrap = document.getElementById('kpiLockedWrap');
    const lockedVal = document.getElementById('kpiLockedVal');
    if (dispLocked > 0.01) {
      lockedWrap.style.display = 'inline';
      lockedVal.textContent = `锁定 ${fmtExactMoney(dispLocked)}`;
    } else {
      lockedWrap.style.display = 'none';
    }

    const totEl = document.getElementById('kpiTotalPnl');
    totEl.className = 'kpi-value ' + pnlClass(pnl.total_pnl);
    animateNumber(totEl, pnl.total_pnl, v => fmtExactMoney(v, true));

    const totPctEl = document.getElementById('kpiTotalPctBadge');
    totPctEl.className = 'num ' + pnlClass(pnl.total_pnl);
    animateNumber(totPctEl, pnl.total_pnl_pct, v => fmtPct(v, true));

    document.getElementById('kpiSinceLast').textContent =
      `较上次 ${fmtExactMoney(pnl.since_last_pnl, true)}`;

    const dayEl = document.getElementById('kpiTodayPnl');
    dayEl.className = 'kpi-value ' + pnlClass(pnl.today_pnl);
    animateNumber(dayEl, pnl.today_pnl, v => fmtExactMoney(v, true));

    const dayPctEl = document.getElementById('kpiTodayPctBadge');
    dayPctEl.className = 'num ' + pnlClass(pnl.today_pnl);
    animateNumber(dayPctEl, pnl.today_pnl_pct, v => fmtPct(v, true));
  }
}
