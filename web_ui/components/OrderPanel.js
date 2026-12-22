import {
  closeAllPopconfirms,
  fmtExactMoney,
  fmtMoney,
  fmtUnitPrice,
  isPrivacyHidden,
  maskSensitiveText,
  openPopconfirmById,
  renderCopyCodeHtml,
  setButtonBusy,
} from '../utils/format.js';

const CHECK_ICON_SVG = `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`;
const LEAD_OK_SVG = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`;
const LEAD_ACT_SVG = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="13 6 19 12 13 18"/></svg>`;

function renderOrderLeadHtml(tone, headlineText, chipText = '', hasBelow = false, animCls = '') {
  const iconSvg = tone === 'ok' ? LEAD_OK_SVG : LEAD_ACT_SVG;
  const belowCls = hasBelow ? ' has-below' : '';
  const chipHtml = chipText ? `<span class="order-lead-chip">${chipText}</span>` : '';
  return `
    <div class="order-lead${belowCls}${animCls}">
      <div class="order-lead-main">
        <span class="order-lead-icon is-${tone}">${iconSvg}</span>
        <span class="order-lead-text">${headlineText}</span>
      </div>
      ${chipHtml}
    </div>
  `;
}

function renderFlowStepperHtml(steps, animCls = '') {
  if (!steps || steps.length < 2) return '';
  const parts = [];
  steps.forEach((st, idx) => {
    const stateCls = st.state === 'done' ? 'is-done' : (st.state === 'active' ? 'is-active' : 'is-todo');
    const badgeContent = st.state === 'done' ? CHECK_ICON_SVG : String(idx + 1);
    const subHtml = st.sub ? `<span class="fstep-sub">${st.sub}</span>` : '';
    parts.push(`
      <div class="fstep-node ${stateCls}">
        <span class="fstep-badge">${badgeContent}</span>
        <span class="fstep-label">${st.label}</span>
        ${subHtml}
      </div>
    `);
    if (idx < steps.length - 1) {
      const lineCls = st.state === 'done' ? 'fstep-line is-done' : 'fstep-line';
      parts.push(`<span class="${lineCls}"></span>`);
    }
  });
  return `<div class="flow-stepper${animCls}">${parts.join('')}</div>`;
}

export class OrderPanel {
  constructor({
    mount,
    onConfirmProjected,
    onCompletePendingWithdraw,
    onCancelPendingWithdraw,
    onClaimOfficialDividend,
    onCashMismatchWarning,
    onExitWithdrawTrial,
  }) {
    this.mount = mount;
    this.onConfirmProjected = onConfirmProjected;
    this.onCompletePendingWithdraw = onCompletePendingWithdraw;
    this.onCancelPendingWithdraw = onCancelPendingWithdraw;
    this.onClaimOfficialDividend = onClaimOfficialDividend;
    this.onCashMismatchWarning = onCashMismatchWarning;
    this.onExitWithdrawTrial = onExitWithdrawTrial;
    this.lastOrder = null;
    this.renderShell();
  }

  renderShell() {
    this.mount.innerHTML = `
      <div class="win-box" id="orderWinBox">
        <div class="win-bar">
          <div class="win-dots">
            <span class="win-dot dot-r"></span>
            <span class="win-dot dot-y"></span>
            <span class="win-dot dot-g"></span>
          </div>
          <span class="win-title">执行操作单（基准日：<span id="asOfDate">--</span>）</span>
          <span class="win-spacer"></span>
        </div>
        <div class="win-body" id="planResultBox">
          <div class="hint-bar">正在核算...</div>
        </div>
      </div>
    `;
  }

  update(order, portfolioState, dividendStatus, animateSteps = false) {
    this.lastOrder = order;
    const masked = isPrivacyHidden();
    document.getElementById('asOfDate').textContent = order.as_of_date;

    const e0 = animateSteps ? ' anim-enter' : '';
    const e1 = animateSteps ? ' anim-enter anim-d1' : '';
    const e2 = animateSteps ? ' anim-enter anim-d2' : '';
    const e3 = animateSteps ? ' anim-enter anim-d3' : '';

    const box = document.getElementById('planResultBox');
    const pendingW = (portfolioState && portfolioState.pending_withdrawal) ? portfolioState.pending_withdrawal : 0;
    const savedCash = (portfolioState && portfolioState.available_cash) ? portfolioState.available_cash : 0;
    const pendingDivs = (dividendStatus && dividendStatus.pending_to_claim) ? dividendStatus.pending_to_claim : [];

    let html = '';

    pendingDivs.forEach((dv, idx) => {
      const popId = `divClaimPop_${idx}`;
      const codeStr = masked ? '******' : dv.code;
      const shStr = masked ? '**' : dv.shares;
      html += `
        <div class="dividend-alert-card${e0}">
          <div class="pending-withdraw-head">
            <div>
              <div class="pending-withdraw-title" style="color:#0F6944;">
                现金分红到账：${codeStr} ${dv.name} +${fmtExactMoney(dv.amount)}
              </div>
              <div class="pending-withdraw-sub">
                登记 ${shStr} 股 × ${fmtUnitPrice(dv.per_share_cash, 4)}（发放日 ${dv.pay_date}）
              </div>
            </div>
            <button type="button" class="btn btn-mint" data-open-div-pop="${popId}" style="padding:6px 13px; font-size:12.5px;">确认入账</button>
          </div>

          <div class="popconfirm" id="${popId}">
            <div class="popconfirm-title">确认分红已到券商可用资金？</div>
            <div class="popconfirm-desc">
              可用现金增至 ${fmtExactMoney(savedCash + dv.amount)}，净本金不变
            </div>
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" data-close-div-pop>取消</button>
              <button type="button" class="btn-mini btn-mini-ok" data-confirm-div-idx="${idx}">确定入账</button>
            </div>
          </div>
        </div>
      `;
    });

    if (pendingW > 0.01) {
      const cashShort = pendingW > savedCash + 0.01;
      const afterTransferCash = Math.max(0, savedCash - pendingW);
      const pendingStepper = renderFlowStepperHtml([
        { label: 'T日 卖出减仓', sub: `已锁定 ${fmtExactMoney(pendingW)}`, state: 'done' },
        { label: 'T+1 银证转出', sub: '转卡后销账', state: 'active' },
      ]);
      html += `
        <div class="pending-withdraw-card${e0}">
          ${pendingStepper}
          <div class="pending-withdraw-head" style="margin-top:10px;">
            <div class="pending-withdraw-sub" style="margin-top:0;">
              ${cashShort
                ? `可用现金 ${fmtExactMoney(savedCash)} 小于待转出 ${fmtExactMoney(pendingW)}，请先核对现金`
                : `待银证转出 <strong>${fmtExactMoney(pendingW)}</strong> · 转后留存 ${fmtExactMoney(afterTransferCash)}`}
            </div>
            <div class="withdraw-btn-group">
              <button type="button" class="btn btn-secondary" id="openCancelPendingPopBtn">取消锁定</button>
              <button type="button" class="btn btn-mint" id="openFinishPendingPopBtn" style="padding:6px 13px; font-size:12.5px;">确认已转出</button>
            </div>
          </div>

          <div class="popconfirm" id="finishPendingPopBox">
            <div class="popconfirm-title">确认已转出 ${fmtExactMoney(pendingW)}？</div>
            <div class="popconfirm-desc">转后账上剩余现金（元）：</div>
            <input type="number" id="afterPendingCashInput" min="0" step="0.01" value="${afterTransferCash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="closeFinishPendingBtn">取消</button>
              <button type="button" class="btn-mini btn-mini-ok" id="confirmFinishPendingBtn" ${cashShort ? 'disabled' : ''}>确定销账</button>
            </div>
          </div>

          <div class="popconfirm" id="cancelPendingPopBox">
            <div class="popconfirm-title">取消待取款锁定？</div>
            <div class="popconfirm-desc">资金释放回可投资金，净本金不变</div>
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="closeCancelPendingBtn">返回</button>
              <button type="button" class="btn-mini btn-mini-ok" id="confirmCancelPendingBtn">确定取消</button>
            </div>
          </div>
        </div>
      `;
    }

    const displayHeadline = maskSensitiveText(order.headline);

    if (order.status === 'EMPTY') {
      html += renderOrderLeadHtml('warn', displayHeadline, '', false, e0);
      box.innerHTML = html;
      this.bindPendingEvents(portfolioState, pendingW, savedCash);
      this.bindDividendEvents(pendingDivs);
      return;
    }

    const hasSells = Boolean(order.sells && order.sells.length > 0);
    const hasBuys = Boolean(order.buys && order.buys.length > 0);
    const hasStop = Boolean(order.stop_alert_code && order.stop_alert_price);
    const hasBelow = hasSells || hasBuys || hasStop || order.status !== 'HOLD_NO_ACTION';

    let leadTone = 'ok';
    if (order.status === 'REBALANCE' || order.status === 'WITHDRAW_SELL') leadTone = 'warn';
    if (order.status === 'INITIAL_BUILD' || order.status === 'CASH_TOPUP_ONLY' || order.status === 'WITHDRAW_CASH_ONLY') leadTone = 'buy';

    const driftChip = (order.status === 'HOLD_NO_ACTION' && order.drift_pct > 0)
      ? `比例误差 ${(order.drift_pct * 100).toFixed(1)}%（满10%才调仓）`
      : '';

    html += renderOrderLeadHtml(leadTone, displayHeadline, driftChip, hasBelow, e0);

    if (order.status === 'WITHDRAW_SELL') {
      const wSteps = [{ label: 'T日 卖出减仓', sub: '锁定待转资金', state: 'active' }];
      if (hasBuys) {
        wSteps.push({ label: '换仓买入', sub: '留存配比', state: 'active' });
      }
      wSteps.push({ label: 'T+1 银证转出', sub: '扣减现金与本金', state: 'todo' });
      html += renderFlowStepperHtml(wSteps, e1);

      const wAmt = Math.abs(order.added_capital);
      const freeCash = order.investable_cash !== undefined ? order.investable_cash : order.available_cash;
      const shortfall = Math.max(0, wAmt - freeCash);
      html += `
        <div class="withdraw-plan-strip${e1}">
          <div>
            <div class="wp-cell-label">计划取款</div>
            <div class="wp-cell-val">${fmtExactMoney(wAmt)}</div>
          </div>
          <div>
            <div class="wp-cell-label">动用可投资金</div>
            <div class="wp-cell-val">${fmtExactMoney(freeCash)}</div>
          </div>
          <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
            <div>
              <div class="wp-cell-label">需减仓补足</div>
              <div class="wp-cell-val pnl-up">${fmtExactMoney(shortfall)}</div>
            </div>
            <button type="button" class="btn btn-secondary" id="exitWithdrawTrialBtn">退出试算</button>
          </div>
        </div>
      `;
    } else {
      const normalSteps = [];
      if (hasSells) normalSteps.push({ label: '卖出释放资金', state: 'active' });
      if (hasBuys) normalSteps.push({ label: '整手委托买入', state: 'active' });
      if (hasStop) normalSteps.push({ label: '设置到价提醒', state: 'todo' });
      if (normalSteps.length >= 2) {
        html += renderFlowStepperHtml(normalSteps, e1);
      }
    }

    if (hasSells) {
      const rowMap = {};
      (order.rows || []).forEach(r => { rowMap[r.code] = r; });

      html += `<div class="step-card step-sell${e1}"><div class="step-head">卖出清单</div>`;
      order.sells.forEach(s => {
        const rInfo = rowMap[s.code];
        const keepNote = rInfo
          ? `· 卖后留 ${masked ? '**' : rInfo.after_shares} 股`
          : '';
        const shStr = masked ? '**' : s.shares;
        const lotStr = masked ? '**' : s.lots;
        html += `<div class="action-item">
          <span>${renderCopyCodeHtml(s.code)} ${s.name} <small style="color:var(--muted);">${fmtUnitPrice(s.latest_price, 3)} ${keepNote}</small></span>
          <span class="action-qty pnl-up">卖出 ${shStr} 股（${lotStr} 手 · 约 ${fmtMoney(s.estimated_amount)}）</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (hasBuys) {
      html += `<div class="step-card step-buy${e2}"><div class="step-head">买入清单</div>`;
      order.buys.forEach(b => {
        const shStr = masked ? '**' : b.shares;
        const lotStr = masked ? '**' : b.lots;
        html += `<div class="action-item">
          <span>${renderCopyCodeHtml(b.code)} ${b.name} <small style="color:var(--muted);">${fmtUnitPrice(b.latest_price, 3)}</small></span>
          <span class="action-qty" style="color:var(--royal);">买入 ${shStr} 股（${lotStr} 手 · 约 ${fmtMoney(b.estimated_amount)}）</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (hasStop) {
      html += `<div class="step-card step-alert${e2}">
        <div class="step-head">到价提醒</div>
        <div style="font-size:13px; font-weight:700;">
          ${renderCopyCodeHtml(order.stop_alert_code)} <strong>${order.stop_alert_name}</strong> 跌破提醒价：
          <strong style="color:var(--coral); font-size:15px;">${fmtUnitPrice(order.stop_alert_price, 3)}</strong>
          <span style="color:var(--muted); font-size:12px;">（14:55 跌破则次日换仓）</span>
        </div>
      </div>`;
    }

    if (order.status === 'WITHDRAW_SELL') {
      const withdrawMag = Math.abs(order.added_capital);
      const cashOnBrokerToday = order.projected_cash + withdrawMag;
      const currentNetBase = (portfolioState && (portfolioState.updated_at !== '' || portfolioState.net_invested_capital !== 0))
        ? portfolioState.net_invested_capital
        : (order.projected_net_invested + withdrawMag);
      const leftFreeCash = Math.max(0, order.projected_cash - (order.locked_cash || 0));

      html += `
      <div class="commit-footer${e3}">
        <div style="font-size:12.5px; font-weight:700;">
          锁定待转出 <strong>${fmtExactMoney(withdrawMag)}</strong> · 留存可投资金 <strong>${fmtExactMoney(leftFreeCash)}</strong>
        </div>
        <div class="withdraw-btn-group">
          <button type="button" class="btn btn-secondary" id="openCommitPopBtn">已卖且已转出</button>
          <button type="button" class="btn btn-mint" id="openStageSellPopBtn">确认已卖出（锁定待转）</button>
        </div>

        <div class="popconfirm" id="stageSellPopBox">
          <div class="popconfirm-title">确认已按清单卖出？</div>
          <div class="popconfirm-desc">卖后券商可用现金（不少于 ${fmtExactMoney(withdrawMag)}）：</div>
          <input type="number" id="stageBrokerCashInput" min="0" step="0.01" value="${cashOnBrokerToday.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="stagePushGitChk" checked style="accent-color:var(--royal);">
            <span>同步推送 Git</span>
          </label>
          <div class="popconfirm-actions">
            <button type="button" class="btn-mini btn-mini-cancel" id="cancelStageSellBtn">取消</button>
            <button type="button" class="btn-mini btn-mini-ok" id="confirmStageSellBtn">确定锁定</button>
          </div>
        </div>

        <div class="popconfirm" id="commitPopBox">
          <div class="popconfirm-title">确认已卖出且已银证转出？</div>
          <div class="popconfirm-desc">转出 ${fmtExactMoney(withdrawMag)} 后账上剩余现金（元）：</div>
          <input type="number" id="projCashInput" min="0" step="0.01" value="${order.projected_cash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--royal);">
            <span>同步推送 Git</span>
          </label>
          <div class="popconfirm-actions">
            <button type="button" class="btn-mini btn-mini-cancel" id="cancelCommitPopBtn">取消</button>
            <button type="button" class="btn-mini btn-mini-ok" id="confirmPushBtn">确定保存</button>
          </div>
        </div>
      </div>`;

      box.innerHTML = html;
      const exitBtn = document.getElementById('exitWithdrawTrialBtn');
      if (exitBtn) {
        exitBtn.addEventListener('click', () => {
          if (this.onExitWithdrawTrial) this.onExitWithdrawTrial();
        });
      }
      this.bindPendingEvents(portfolioState, pendingW, savedCash);
      this.bindDividendEvents(pendingDivs);
      this.bindStandardCommitPop(order);

      const stagePop = document.getElementById('stageSellPopBox');
      stagePop.addEventListener('click', ev => ev.stopPropagation());
      document.getElementById('openStageSellPopBtn').addEventListener('click', ev => {
        ev.stopPropagation();
        if (isPrivacyHidden()) {
          if (this.onCashMismatchWarning) this.onCashMismatchWarning('请先点击小眼睛显示金额后再确认入账');
          return;
        }
        openPopconfirmById('stageSellPopBox');
      });
      document.getElementById('cancelStageSellBtn').addEventListener('click', () => closeAllPopconfirms());
      document.getElementById('confirmStageSellBtn').addEventListener('click', async () => {
        const cEl = document.getElementById('stageBrokerCashInput');
        const cVal = cEl ? parseFloat(cEl.value || '0') : cashOnBrokerToday;
        if (isNaN(cVal) || cVal + 0.01 < withdrawMag) {
          if (this.onCashMismatchWarning) {
            this.onCashMismatchWarning(`可用现金（¥${(cVal || 0).toFixed(2)}）小于待转出额（¥${withdrawMag.toFixed(2)}）`);
          }
          return;
        }
        const wantPush = document.getElementById('stagePushGitChk').checked;
        const btn = document.getElementById('confirmStageSellBtn');
        setButtonBusy(btn, true, '记录中...');
        if (this.onConfirmProjected) {
          await this.onConfirmProjected({
            holdings: order.projected_holdings,
            available_cash: cVal,
            net_invested_capital: currentNetBase,
            pending_withdrawal: withdrawMag,
            custom_note: `减仓锁定待取款 ¥${withdrawMag.toFixed(2)}`,
            push_git: wantPush,
          });
        }
        setButtonBusy(btn, false);
      });
      return;
    }

    if (order.status !== 'HOLD_NO_ACTION') {
      const isCashWithdraw = order.status === 'WITHDRAW_CASH_ONLY';
      const btnLabel = isCashWithdraw ? '确认已银证转出' : '确认已成交并同步';
      const cashDesc = isCashWithdraw
        ? `转出 ${fmtExactMoney(Math.abs(order.added_capital))} 后账上剩余现金（元）：`
        : '成交后账上剩余现金（元）：';

      html += `
      <div class="commit-footer${e3}">
        <div style="font-size:12.5px; font-weight:700;">
          预计留存现金 <strong>${fmtExactMoney(order.projected_cash)}</strong> · 净本金 <strong>${fmtExactMoney(order.projected_net_invested)}</strong>
        </div>
        <div class="withdraw-btn-group">
          ${isCashWithdraw ? '<button type="button" class="btn btn-secondary" id="exitCashWithdrawBtn">退出试算</button>' : ''}
          <button type="button" class="btn btn-mint" id="openCommitPopBtn">${btnLabel}</button>
        </div>

        <div class="popconfirm" id="commitPopBox">
          <div class="popconfirm-title">确认已完成操作？</div>
          <div class="popconfirm-desc">${cashDesc}</div>
          <input type="number" id="projCashInput" min="0" step="0.01" value="${order.projected_cash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--royal);">
            <span>同步推送 Git</span>
          </label>
          <div class="popconfirm-actions">
            <button type="button" class="btn-mini btn-mini-cancel" id="cancelCommitPopBtn">取消</button>
            <button type="button" class="btn-mini btn-mini-ok" id="confirmPushBtn">确定保存</button>
          </div>
        </div>
      </div>`;
    }

    box.innerHTML = html;
    const exitCashBtn = document.getElementById('exitCashWithdrawBtn');
    if (exitCashBtn) {
      exitCashBtn.addEventListener('click', () => {
        if (this.onExitWithdrawTrial) this.onExitWithdrawTrial();
      });
    }
    this.bindPendingEvents(portfolioState, pendingW, savedCash);
    this.bindDividendEvents(pendingDivs);
    this.bindStandardCommitPop(order);
  }

  bindDividendEvents(pendingDivs) {
    if (!pendingDivs || pendingDivs.length === 0) return;
    this.mount.querySelectorAll('[data-open-div-pop]').forEach(btn => {
      const pid = btn.getAttribute('data-open-div-pop');
      const pop = document.getElementById(pid);
      if (pop) pop.addEventListener('click', ev => ev.stopPropagation());
      btn.addEventListener('click', ev => {
        ev.stopPropagation();
        if (isPrivacyHidden()) {
          if (this.onCashMismatchWarning) this.onCashMismatchWarning('请先点击小眼睛显示金额后再确认入账');
          return;
        }
        openPopconfirmById(pid);
      });
    });
    this.mount.querySelectorAll('[data-close-div-pop]').forEach(btn => {
      btn.addEventListener('click', () => closeAllPopconfirms());
    });
    this.mount.querySelectorAll('[data-confirm-div-idx]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const idx = parseInt(btn.getAttribute('data-confirm-div-idx'), 10);
        const dv = pendingDivs[idx];
        if (!dv || !this.onClaimOfficialDividend) return;
        setButtonBusy(btn, true, '入账中...');
        await this.onClaimOfficialDividend(dv);
        setButtonBusy(btn, false);
      });
    });
  }

  bindStandardCommitPop(order) {
    const commitPop = document.getElementById('commitPopBox');
    if (!commitPop) return;
    commitPop.addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('openCommitPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      if (isPrivacyHidden()) {
        if (this.onCashMismatchWarning) this.onCashMismatchWarning('请先点击小眼睛显示金额后再确认入账');
        return;
      }
      openPopconfirmById('commitPopBox');
    });
    document.getElementById('cancelCommitPopBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('confirmPushBtn').addEventListener('click', async () => {
      if (order.status === 'WITHDRAW_CASH_ONLY') {
        const wAmt = Math.abs(order.added_capital);
        if (wAmt > order.available_cash + 0.01) {
          if (this.onCashMismatchWarning) {
            this.onCashMismatchWarning('直接取款金额不能超过账上可用现金');
          }
          return;
        }
      }
      const cashEl = document.getElementById('projCashInput');
      const cashVal = cashEl ? parseFloat(cashEl.value || '0') : order.projected_cash;
      const pushChk = document.getElementById('pushGitChk');
      const wantPush = pushChk ? pushChk.checked : true;
      const btn = document.getElementById('confirmPushBtn');
      setButtonBusy(btn, true, wantPush ? '推送中...' : '保存中...');
      if (this.onConfirmProjected) {
        await this.onConfirmProjected({
          holdings: order.projected_holdings,
          available_cash: isNaN(cashVal) || cashVal < 0 ? 0 : cashVal,
          net_invested_capital: order.projected_net_invested,
          pending_withdrawal: 0.0,
          custom_note: '',
          push_git: wantPush,
        });
      }
      setButtonBusy(btn, false);
    });
  }

  bindPendingEvents(portfolioState, pendingW, savedCash) {
    const finishPop = document.getElementById('finishPendingPopBox');
    if (!finishPop || pendingW <= 0.01) return;

    finishPop.addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('cancelPendingPopBox').addEventListener('click', ev => ev.stopPropagation());

    document.getElementById('openFinishPendingPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      if (isPrivacyHidden()) {
        if (this.onCashMismatchWarning) this.onCashMismatchWarning('请先点击小眼睛显示金额后再确认销账');
        return;
      }
      openPopconfirmById('finishPendingPopBox');
    });
    document.getElementById('openCancelPendingPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      openPopconfirmById('cancelPendingPopBox');
    });
    document.getElementById('closeFinishPendingBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('closeCancelPendingBtn').addEventListener('click', () => closeAllPopconfirms());

    document.getElementById('confirmFinishPendingBtn').addEventListener('click', async () => {
      if (pendingW > savedCash + 0.01) {
        if (this.onCashMismatchWarning) {
          this.onCashMismatchWarning('账上可用现金不足，请先核对现金');
        }
        return;
      }
      const btn = document.getElementById('confirmFinishPendingBtn');
      const remCash = parseFloat(document.getElementById('afterPendingCashInput').value || '0');
      setButtonBusy(btn, true, '销账中...');
      if (this.onCompletePendingWithdraw) {
        await this.onCompletePendingWithdraw(isNaN(remCash) || remCash < 0 ? 0 : remCash, pendingW);
      }
      setButtonBusy(btn, false);
    });

    document.getElementById('confirmCancelPendingBtn').addEventListener('click', async () => {
      const btn = document.getElementById('confirmCancelPendingBtn');
      setButtonBusy(btn, true, '取消中...');
      if (this.onCancelPendingWithdraw) {
        await this.onCancelPendingWithdraw();
      }
      setButtonBusy(btn, false);
    });
  }
}
