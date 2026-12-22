import {
  closeAllPopconfirms,
  fmtExactMoney,
  fmtMoney,
  openPopconfirmById,
  renderCopyCodeHtml,
  setButtonBusy,
} from '../utils/format.js';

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
          <span class="win-title">本月执行结论与分步操作单（信号基准日：<span id="asOfDate">--</span>）</span>
          <span class="win-spacer"></span>
        </div>
        <div class="win-body" id="planResultBox">
          <div class="hint-bar">正在核算当前最优买卖方案...</div>
        </div>
      </div>
    `;
  }

  update(order, portfolioState, dividendStatus, animateSteps = false) {
    this.lastOrder = order;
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

    // 1) 官方公告精确核算出的待入账现金分红提醒（绝不靠现金余额差值猜测）
    pendingDivs.forEach((dv, idx) => {
      const popId = `divClaimPop_${idx}`;
      html += `
        <div class="dividend-alert-card${e0}">
          <div class="pending-withdraw-head">
            <div>
              <div class="pending-withdraw-title" style="color:#0F6944;">
                检测到官方现金分红发放：${dv.code} ${dv.name} +${fmtExactMoney(dv.amount)}
              </div>
              <div class="pending-withdraw-sub">
                权益登记日 ${dv.record_date} 持有 ${dv.shares} 股 × 每股派现 ¥${dv.per_share_cash.toFixed(4)}（发放日 ${dv.pay_date}）。确认后自动累加至可用现金并记入分红台账。
              </div>
            </div>
            <button type="button" class="btn btn-mint" data-open-div-pop="${popId}" style="padding:6px 13px; font-size:12.5px;">确认分红入账</button>
          </div>

          <div class="popconfirm" id="${popId}">
            <div class="popconfirm-title">确认该笔官方分红已到券商可用资金？</div>
            <div class="popconfirm-desc">
              确认后账上可用现金将由 ${fmtExactMoney(savedCash)} 自动增加至 ${fmtExactMoney(savedCash + dv.amount)}，累计净投入本金保持不变。
            </div>
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" data-close-div-pop>取消</button>
              <button type="button" class="btn-mini btn-mini-ok" data-confirm-div-idx="${idx}">确定入账并同步</button>
            </div>
          </div>
        </div>
      `;
    });

    // 2) T+1 待完成取款第二步（严格校验：银证转出金额绝不可超出账上当前可用现金）
    if (pendingW > 0.01) {
      const cashShort = pendingW > savedCash + 0.01;
      const afterTransferCash = Math.max(0, savedCash - pendingW);
      html += `
        <div class="pending-withdraw-card${e0}">
          <div class="pending-withdraw-head">
            <div>
              <div class="pending-withdraw-title">待完成取款第二步（T+1 从可用现金转出）：${fmtExactMoney(pendingW)}</div>
              <div class="pending-withdraw-sub">
                ${cashShort
                  ? `警告：当前账上可用现金（${fmtExactMoney(savedCash)}）小于待转出金额（${fmtExactMoney(pendingW)}），说明可用现金尚未核对一致或尚未完成减仓卖出！`
                  : `当前账上可用现金 ${fmtExactMoney(savedCash)} 充足，请在券商APP银证转出 ${fmtExactMoney(pendingW)} 后点击右侧确认销账（转后剩余现金 ${fmtExactMoney(afterTransferCash)}）。`}
              </div>
            </div>
            <div class="withdraw-btn-group">
              <button type="button" class="btn btn-secondary" id="openCancelPendingPopBtn">取消取款计划</button>
              <button type="button" class="btn btn-mint" id="openFinishPendingPopBtn" style="padding:7px 14px; font-size:13px;">已完成银证转出</button>
            </div>
          </div>

          <div class="popconfirm" id="finishPendingPopBox">
            <div class="popconfirm-title">确认已从可用现金转出 ${fmtExactMoney(pendingW)}？</div>
            <div class="popconfirm-desc">转出金额必须小于等于账上当前可用现金（${fmtExactMoney(savedCash)}）。转出后剩余现金（元）：</div>
            <input type="number" id="afterPendingCashInput" min="0" step="0.01" value="${afterTransferCash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="closeFinishPendingBtn">返回</button>
              <button type="button" class="btn-mini btn-mini-ok" id="confirmFinishPendingBtn" ${cashShort ? 'disabled title="可用现金不足，请先核对左侧可用现金"' : ''}>确定销账并同步</button>
            </div>
          </div>

          <div class="popconfirm" id="cancelPendingPopBox">
            <div class="popconfirm-title">取消这笔待取款计划？</div>
            <div class="popconfirm-desc">取消后资金继续保留在证券账户可用现金中，累计净本金保持不变。</div>
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="closeCancelPendingBtn">返回</button>
              <button type="button" class="btn-mini btn-mini-ok" id="confirmCancelPendingBtn">确定取消计划</button>
            </div>
          </div>
        </div>
      `;
    }

    if (order.status === 'EMPTY') {
      html += `<div class="status-banner status-warn${e0}">${order.headline}</div>`;
      box.innerHTML = html;
      const exitBtn = document.getElementById('exitWithdrawTrialBtn');
      if (exitBtn) {
        exitBtn.addEventListener('click', () => {
          if (this.onExitWithdrawTrial) this.onExitWithdrawTrial();
        });
      }
      this.bindPendingEvents(portfolioState, pendingW, savedCash);
      this.bindDividendEvents(pendingDivs);
      return;
    }

    let bCls = 'status-ok';
    if (order.status === 'REBALANCE' || order.status === 'WITHDRAW_SELL') bCls = 'status-warn';
    if (order.status === 'INITIAL_BUILD' || order.status === 'CASH_TOPUP_ONLY' || order.status === 'WITHDRAW_CASH_ONLY') bCls = 'status-buy';

    html += `<div class="status-banner ${bCls}${e0}">${order.headline}</div>`;

    // 当计划取款金额大于现有可投资金时，直观展示三项资金构成与各持仓减仓分配规则
    if (order.status === 'WITHDRAW_SELL') {
      const wAmt = Math.abs(order.added_capital);
      const freeCash = order.investable_cash !== undefined ? order.investable_cash : order.available_cash;
      const shortfall = Math.max(0, wAmt - freeCash);
      html += `
        <div class="withdraw-plan-strip${e1}">
          <div>
            <div class="wp-cell-label">1. 计划取款总额</div>
            <div class="wp-cell-val">${fmtExactMoney(wAmt)}</div>
          </div>
          <div>
            <div class="wp-cell-label">2. 先用账上可投资金</div>
            <div class="wp-cell-val">${fmtExactMoney(freeCash)}</div>
          </div>
          <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
            <div>
              <div class="wp-cell-label">3. 需减仓卖出补足缺口</div>
              <div class="wp-cell-val pnl-up">${fmtExactMoney(shortfall)}</div>
            </div>
            <button type="button" class="btn btn-secondary" id="exitWithdrawTrialBtn">退出试算</button>
          </div>
        </div>
      `;
    }

    if (order.sells && order.sells.length > 0) {
      const sellHead = order.status === 'WITHDRAW_SELL'
        ? '第一步（按留存目标比例减仓）· 各持仓分别卖出股数清单'
        : '第一步 · 先卖出释放资金';
      const rowMap = {};
      (order.rows || []).forEach(r => { rowMap[r.code] = r; });

      html += `<div class="step-card step-sell${e1}"><div class="step-head">${sellHead}</div>`;
      order.sells.forEach(s => {
        const rInfo = rowMap[s.code];
        const keepNote = rInfo
          ? `（原 ${rInfo.current_shares} 股 → 卖后留 ${rInfo.after_shares} 股，维持 ${(rInfo.target_weight * 100).toFixed(0)}% 目标配比）`
          : '';
        html += `<div class="action-item">
          <span>${renderCopyCodeHtml(s.code)} ${s.name} <small style="color:var(--muted);">参考价 ¥${s.latest_price.toFixed(3)} ${keepNote}</small></span>
          <span class="action-qty pnl-up">卖出 ${s.shares} 股（${s.lots} 手 · 变现约 ${fmtExactMoney(s.estimated_amount)}）</span>
        </div>`;
      });
      if (order.status === 'WITHDRAW_SELL') {
        html += `<div style="font-size:12px; font-weight:700; color:var(--muted); margin-top:6px;">
          闭环流程：① 今日按上方清单卖出后点【第一步：确认已卖出减仓】，回笼资金自动进入“待转出锁定”（生成操作单不会把该笔待取款重算入买单）；② 下一交易日（T+1）在券商银证转出后点确认销账。
        </div>`;
      }
      html += `</div>`;
    }

    if (order.buys && order.buys.length > 0) {
      const headText = (order.sells && order.sells.length > 0)
        ? '第二步 · 再用可用资金买入'
        : '买入清单 · 在手机股票APP按整手委托';
      html += `<div class="step-card step-buy${e2}"><div class="step-head">${headText}</div>`;
      order.buys.forEach(b => {
        html += `<div class="action-item">
          <span>${renderCopyCodeHtml(b.code)} ${b.name} <small style="color:var(--muted);">参考价 ¥${b.latest_price.toFixed(3)}</small></span>
          <span class="action-qty" style="color:var(--royal);">买入 ${b.shares} 股（${b.lots} 手 · 约 ${fmtMoney(b.estimated_amount)}）</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (order.stop_alert_code && order.stop_alert_price) {
      html += `<div class="step-card step-alert${e2}">
        <div class="step-head">第三步 · 手机APP到价提醒</div>
        <div style="font-size:13.5px; font-weight:700;">
          请为 ${renderCopyCodeHtml(order.stop_alert_code)} <strong>${order.stop_alert_name}</strong> 设置跌破提醒：
          <strong style="color:var(--coral); font-size:15.5px;">¥${order.stop_alert_price.toFixed(3)}</strong>。
          若月中某交易日下午 14:55 确认价格仍低于该数值，当日 15:05 收盘后打开本页面执行更换。
        </div>
      </div>`;
    }

    if (order.status === 'WITHDRAW_SELL') {
      const withdrawMag = Math.abs(order.added_capital);
      const cashOnBrokerToday = order.projected_cash + withdrawMag;
      const currentNetBase = (portfolioState && (portfolioState.updated_at !== '' || portfolioState.net_invested_capital !== 0))
        ? portfolioState.net_invested_capital
        : (order.projected_net_invested + withdrawMag);

      html += `
      <div class="commit-footer${e3}">
        <div style="font-size:12.5px; font-weight:700;">
          卖后锁定待转出 <strong>${fmtExactMoney(withdrawMag)}</strong>，剩余可投资金约 <strong>${fmtExactMoney(Math.max(0, order.projected_cash - (order.locked_cash || 0)))}</strong>
        </div>
        <div class="withdraw-btn-group">
          <button type="button" class="btn btn-secondary" id="openCommitPopBtn">已卖完且已转出（事后补录）</button>
          <button type="button" class="btn btn-mint" id="openStageSellPopBtn">第一步：确认已卖出减仓（锁定待转出资金）</button>
        </div>

        <div class="popconfirm" id="stageSellPopBox">
          <div class="popconfirm-title">确认今日已按清单卖出减仓？</div>
          <div class="popconfirm-desc">卖股回款已进入券商可用现金，请核对卖后券商显示的可用资金（须不少于拟取款额 ${fmtExactMoney(withdrawMag)}）：</div>
          <input type="number" id="stageBrokerCashInput" min="0" step="0.01" value="${cashOnBrokerToday.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="stagePushGitChk" checked style="accent-color:var(--royal);">
            <span>同时 git commit & push 同步至远程仓库</span>
          </label>
          <div class="popconfirm-actions">
            <button type="button" class="btn-mini btn-mini-cancel" id="cancelStageSellBtn">取消</button>
            <button type="button" class="btn-mini btn-mini-ok" id="confirmStageSellBtn">确定同步减仓</button>
          </div>
        </div>

        <div class="popconfirm" id="commitPopBox">
          <div class="popconfirm-title">确认已卖出且已完成银证转出？</div>
          <div class="popconfirm-desc">银证转出 ${fmtExactMoney(withdrawMag)} 后，证券账上实际剩余零头现金（元）：</div>
          <input type="number" id="projCashInput" min="0" step="0.01" value="${order.projected_cash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--royal);">
            <span>同时 git commit & push 同步至远程仓库</span>
          </label>
          <div class="popconfirm-actions">
            <button type="button" class="btn-mini btn-mini-cancel" id="cancelCommitPopBtn">取消</button>
            <button type="button" class="btn-mini btn-mini-ok" id="confirmPushBtn">确定保存并推送</button>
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
        openPopconfirmById('stageSellPopBox');
      });
      document.getElementById('cancelStageSellBtn').addEventListener('click', () => closeAllPopconfirms());
      document.getElementById('confirmStageSellBtn').addEventListener('click', async () => {
        const cEl = document.getElementById('stageBrokerCashInput');
        const cVal = cEl ? parseFloat(cEl.value || '0') : cashOnBrokerToday;
        if (isNaN(cVal) || cVal + 0.01 < withdrawMag) {
          if (this.onCashMismatchWarning) {
            this.onCashMismatchWarning(`卖后可用现金（¥${(cVal || 0).toFixed(2)}）小于计划取款额（¥${withdrawMag.toFixed(2)}），请核对券商可用现金`);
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
            custom_note: `减仓回笼现金，待银证取款 ¥${withdrawMag.toFixed(2)}`,
            push_git: wantPush,
          });
        }
        setButtonBusy(btn, false);
      });
      return;
    }

    if (order.status !== 'HOLD_NO_ACTION') {
      const isCashWithdraw = order.status === 'WITHDRAW_CASH_ONLY';
      const btnLabel = isCashWithdraw
        ? '我已从可用现金银证转出（扣减现金与本金并同步 Git）'
        : '我已按单确认买入/卖出（记录新仓位并同步 Git）';
      const cashDesc = isCashWithdraw
        ? `从可用现金（${fmtExactMoney(order.available_cash)}）转出 ${fmtExactMoney(Math.abs(order.added_capital))} 后，账上实际剩余现金（元）：`
        : '成交后账上实际剩余零头现金（元，含扣减手续费后余额）：';

      html += `
      <div class="commit-footer${e3}">
        <div style="font-size:12.5px; font-weight:700;">
          操作后预计留存现金 <strong>${fmtExactMoney(order.projected_cash)}</strong> · 累计净本金记为 <strong>${fmtExactMoney(order.projected_net_invested)}</strong>
        </div>
        <button type="button" class="btn btn-mint" id="openCommitPopBtn">${btnLabel}</button>

        <div class="popconfirm" id="commitPopBox">
          <div class="popconfirm-title">确认已完成操作并同步到 GitHub？</div>
          <div class="popconfirm-desc">${cashDesc}</div>
          <input type="number" id="projCashInput" min="0" step="0.01" value="${order.projected_cash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--royal);">
            <span>同时 git commit & push 同步至远程仓库</span>
          </label>
          <div class="popconfirm-actions">
            <button type="button" class="btn-mini btn-mini-cancel" id="cancelCommitPopBtn">取消</button>
            <button type="button" class="btn-mini btn-mini-ok" id="confirmPushBtn">确定保存并推送</button>
          </div>
        </div>
      </div>`;
    }

    box.innerHTML = html;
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
      openPopconfirmById('commitPopBox');
    });
    document.getElementById('cancelCommitPopBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('confirmPushBtn').addEventListener('click', async () => {
      if (order.status === 'WITHDRAW_CASH_ONLY') {
        const wAmt = Math.abs(order.added_capital);
        if (wAmt > order.available_cash + 0.01) {
          if (this.onCashMismatchWarning) {
            this.onCashMismatchWarning('直接取款金额不能超过账上可用现金，请先核对可用现金或改用减仓取款');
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
          this.onCashMismatchWarning('账上当前可用现金不足以覆盖该笔取款，请先核对可用现金');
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
