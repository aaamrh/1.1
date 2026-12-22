import {
  closeAllPopconfirms,
  fmtExactMoney,
  fmtMoney,
  openPopconfirmById,
  renderCopyCodeHtml,
  setButtonBusy,
} from '../utils/format.js';

export class OrderPanel {
  constructor({ mount, onConfirmProjected, onCompletePendingWithdraw, onCancelPendingWithdraw }) {
    this.mount = mount;
    this.onConfirmProjected = onConfirmProjected;
    this.onCompletePendingWithdraw = onCompletePendingWithdraw;
    this.onCancelPendingWithdraw = onCancelPendingWithdraw;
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

  update(order, portfolioState, animateSteps = false) {
    this.lastOrder = order;
    document.getElementById('asOfDate').textContent = order.as_of_date;

    const e0 = animateSteps ? ' anim-enter' : '';
    const e1 = animateSteps ? ' anim-enter anim-d1' : '';
    const e2 = animateSteps ? ' anim-enter anim-d2' : '';
    const e3 = animateSteps ? ' anim-enter anim-d3' : '';

    const box = document.getElementById('planResultBox');
    const pendingW = (portfolioState && portfolioState.pending_withdrawal) ? portfolioState.pending_withdrawal : 0;
    const savedCash = (portfolioState && portfolioState.available_cash) ? portfolioState.available_cash : 0;

    let html = '';

    // 若存在前一日已卖出减仓、等待今日 T+1 银证转账转出的待办取款，置顶显示第二步闭环卡片
    if (pendingW > 0.01) {
      const afterTransferCash = Math.max(0, savedCash - pendingW);
      html += `
        <div class="pending-withdraw-card${e0}">
          <div class="pending-withdraw-head">
            <div>
              <div class="pending-withdraw-title">待完成取款第二步（T+1 银证转出）：${fmtExactMoney(pendingW)}</div>
              <div class="pending-withdraw-sub">卖股资金在下一交易日 09:00-16:00 可取。请在券商APP【银证转账 → 证券转银行】转出后点右侧确认销账。</div>
            </div>
            <div class="withdraw-btn-group">
              <button type="button" class="btn btn-secondary" id="openCancelPendingPopBtn">取消取款计划</button>
              <button type="button" class="btn btn-mint" id="openFinishPendingPopBtn" style="padding:7px 14px; font-size:13px;">已完成银证转出</button>
            </div>
          </div>

          <div class="popconfirm" id="finishPendingPopBox">
            <div class="popconfirm-title">确认已将 ${fmtExactMoney(pendingW)} 转回银行卡？</div>
            <div class="popconfirm-desc">转出后证券账上实际剩余现金（元）：</div>
            <input type="number" id="afterPendingCashInput" min="0" step="0.01" value="${afterTransferCash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="closeFinishPendingBtn">返回</button>
              <button type="button" class="btn-mini btn-mini-ok" id="confirmFinishPendingBtn">确定销账并同步</button>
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
      this.bindPendingEvents(portfolioState, pendingW);
      return;
    }

    let bCls = 'status-ok';
    if (order.status === 'REBALANCE' || order.status === 'WITHDRAW_SELL') bCls = 'status-warn';
    if (order.status === 'INITIAL_BUILD' || order.status === 'CASH_TOPUP_ONLY' || order.status === 'WITHDRAW_CASH_ONLY') bCls = 'status-buy';

    html += `<div class="status-banner ${bCls}${e0}">${order.headline}</div>`;

    if (order.sells && order.sells.length > 0) {
      const sellHead = order.status === 'WITHDRAW_SELL'
        ? '第一步（T日交易时段）· 先在场内卖出释放现金'
        : '第一步 · 先卖出释放资金';
      html += `<div class="step-card step-sell${e1}"><div class="step-head">${sellHead}</div>`;
      order.sells.forEach(s => {
        html += `<div class="action-item">
          <span>${renderCopyCodeHtml(s.code)} ${s.name} <small style="color:var(--muted);">参考价 ¥${s.latest_price.toFixed(3)}</small></span>
          <span class="action-qty pnl-up">卖出 ${s.shares} 股（${s.lots} 手 · 约 ${fmtMoney(s.estimated_amount)}）</span>
        </div>`;
      });
      if (order.status === 'WITHDRAW_SELL') {
        html += `<div style="font-size:12px; font-weight:700; color:#784B00; margin-top:6px;">
          交收规则：A股当日卖出所得现金当日“可用不可取”，今天卖完后请点下方【今日已卖出 · 挂起明日取款】，下一交易日银证转出后再点完成销账。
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
      // T日刚卖完股票、尚未银证转出时，钱仍留在证券账上
      const cashOnBrokerToday = order.projected_cash + withdrawMag;
      const currentNetBase = (portfolioState && (portfolioState.updated_at !== '' || portfolioState.net_invested_capital !== 0))
        ? portfolioState.net_invested_capital
        : (order.projected_net_invested + withdrawMag);

      html += `
      <div class="commit-footer${e3}">
        <div style="font-size:12.5px; font-weight:700;">
          卖后券商账上现金约 <strong>${fmtExactMoney(cashOnBrokerToday)}</strong>（明日转出 ${fmtExactMoney(withdrawMag)} 后留存 <strong>${fmtExactMoney(order.projected_cash)}</strong>）
        </div>
        <div class="withdraw-btn-group">
          <button type="button" class="btn btn-secondary" id="openCommitPopBtn">已卖完且已转出（事后一步归档）</button>
          <button type="button" class="btn btn-mint" id="openStageSellPopBtn">第一步：今日已卖出 · 挂起明日取款</button>
        </div>

        <div class="popconfirm" id="stageSellPopBox">
          <div class="popconfirm-title">确认今日已在场内卖出减仓？</div>
          <div class="popconfirm-desc">当前钱仍在证券账户内，请核对卖后券商显示的可用资金（元），系统将挂起明日 ${fmtExactMoney(withdrawMag)} 取款提醒：</div>
          <input type="number" id="stageBrokerCashInput" min="0" step="0.01" value="${cashOnBrokerToday.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="stagePushGitChk" checked style="accent-color:var(--mint);">
            <span>同时 git commit & push 同步至远程仓库</span>
          </label>
          <div class="popconfirm-actions">
            <button type="button" class="btn-mini btn-mini-cancel" id="cancelStageSellBtn">取消</button>
            <button type="button" class="btn-mini btn-mini-ok" id="confirmStageSellBtn">确定记录减仓</button>
          </div>
        </div>

        <div class="popconfirm" id="commitPopBox">
          <div class="popconfirm-title">确认已卖出且已完成银证转出？</div>
          <div class="popconfirm-desc">银证转出 ${fmtExactMoney(withdrawMag)} 后，证券账上实际剩余零头现金（元）：</div>
          <input type="number" id="projCashInput" min="0" step="0.01" value="${order.projected_cash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--mint);">
            <span>同时 git commit & push 同步至远程仓库</span>
          </label>
          <div class="popconfirm-actions">
            <button type="button" class="btn-mini btn-mini-cancel" id="cancelCommitPopBtn">取消</button>
            <button type="button" class="btn-mini btn-mini-ok" id="confirmPushBtn">确定保存并推送</button>
          </div>
        </div>
      </div>`;

      box.innerHTML = html;
      this.bindPendingEvents(portfolioState, pendingW);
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
        const wantPush = document.getElementById('stagePushGitChk').checked;
        const btn = document.getElementById('confirmStageSellBtn');
        setButtonBusy(btn, true, '记录中...');
        if (this.onConfirmProjected) {
          await this.onConfirmProjected({
            holdings: order.projected_holdings,
            available_cash: isNaN(cVal) || cVal < 0 ? 0 : cVal,
            net_invested_capital: currentNetBase,
            pending_withdrawal: withdrawMag,
            custom_note: `挂起待银证取款 ¥${withdrawMag.toFixed(2)}`,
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
        ? '我已完成银证转出（扣减现金与本金并同步 Git）'
        : '我已按单确认买入/卖出（记录新仓位并同步 Git）';
      const cashDesc = isCashWithdraw
        ? `银证转出 ${fmtExactMoney(Math.abs(order.added_capital))} 后，证券账上实际剩余现金（元）：`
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
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--mint);">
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
    this.bindPendingEvents(portfolioState, pendingW);
    this.bindStandardCommitPop(order);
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

  bindPendingEvents(portfolioState, pendingW) {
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
