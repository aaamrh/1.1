import {
  closeAllPopconfirms,
  fmtMoney,
  openPopconfirmById,
  renderCopyCodeHtml,
} from '../utils/format.js';

export class OrderPanel {
  constructor({ mount, onConfirmProjected }) {
    this.mount = mount;
    this.onConfirmProjected = onConfirmProjected;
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

  update(order, animateSteps = false) {
    this.lastOrder = order;
    document.getElementById('asOfDate').textContent = order.as_of_date;

    const e0 = animateSteps ? ' anim-enter' : '';
    const e1 = animateSteps ? ' anim-enter anim-d1' : '';
    const e2 = animateSteps ? ' anim-enter anim-d2' : '';
    const e3 = animateSteps ? ' anim-enter anim-d3' : '';

    const box = document.getElementById('planResultBox');
    if (order.status === 'EMPTY') {
      box.innerHTML = `<div class="status-banner status-warn${e0}">${order.headline}</div>`;
      return;
    }

    let bCls = 'status-ok';
    if (order.status === 'REBALANCE' || order.status === 'WITHDRAW_SELL') bCls = 'status-warn';
    if (order.status === 'INITIAL_BUILD' || order.status === 'CASH_TOPUP_ONLY' || order.status === 'WITHDRAW_CASH_ONLY') bCls = 'status-buy';

    let html = `<div class="status-banner ${bCls}${e0}">${order.headline}</div>`;

    if (order.sells && order.sells.length > 0) {
      html += `<div class="step-card step-sell${e1}"><div class="step-head">第一步 · 先卖出释放资金</div>`;
      order.sells.forEach(s => {
        html += `<div class="action-item">
          <span>${renderCopyCodeHtml(s.code)} ${s.name} <small style="color:var(--muted);">参考价 ¥${s.latest_price.toFixed(3)}</small></span>
          <span class="action-qty pnl-up">卖出 ${s.shares} 股（${s.lots} 手 · 约 ${fmtMoney(s.estimated_amount)}）</span>
        </div>`;
      });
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
          <span class="action-qty" style="color:var(--cobalt);">买入 ${b.shares} 股（${b.lots} 手 · 约 ${fmtMoney(b.estimated_amount)}）</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (order.stop_alert_code && order.stop_alert_price) {
      html += `<div class="step-card step-alert${e2}">
        <div class="step-head">第三步 · 手机APP到价提醒</div>
        <div style="font-size:14px; font-weight:700;">
          请为 ${renderCopyCodeHtml(order.stop_alert_code)} <strong>${order.stop_alert_name}</strong> 设置跌破提醒：
          <strong style="color:var(--coral); font-size:16px;">¥${order.stop_alert_price.toFixed(3)}</strong>。
          若月中某交易日下午 14:55 确认价格仍低于该数值，当日 15:05 收盘后打开本页面执行更换。
        </div>
      </div>`;
    }

    if (order.status !== 'HOLD_NO_ACTION') {
      const isWithdraw = order.status === 'WITHDRAW_SELL' || order.status === 'WITHDRAW_CASH_ONLY';
      const btnLabel = isWithdraw
        ? '我已完成减仓/银证取款（记录新仓位并同步 Git）'
        : '我已按单确认买入/卖出（记录新仓位并同步 Git）';
      const cashDesc = isWithdraw
        ? `取出 ¥${Math.abs(order.added_capital).toLocaleString()} 后，账上实际剩余零头现金（元）：`
        : '成交后账上实际剩余零头现金（元，含扣减手续费后余额）：';
      html += `
      <div class="commit-footer${e3}">
        <div style="font-size:13px; font-weight:700;">
          操作后预计留存现金 <strong>${fmtMoney(order.projected_cash)}</strong> · 累计净本金记为 <strong>${fmtMoney(order.projected_net_invested)}</strong>
        </div>
        <button type="button" class="btn btn-mint" id="openCommitPopBtn">${btnLabel}</button>

        <div class="popconfirm" id="commitPopBox">
          <div class="popconfirm-title">确认已完成操作并同步到 GitHub？</div>
          <div class="popconfirm-desc">${cashDesc}</div>
          <input type="number" id="projCashInput" min="0" step="0.01" value="${order.projected_cash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--cobalt);">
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

    const commitPop = document.getElementById('commitPopBox');
    if (commitPop) {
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
        if (btn) {
          btn.disabled = true;
          btn.textContent = wantPush ? '正在推送 Git...' : '正在保存...';
        }
        if (this.onConfirmProjected) {
          await this.onConfirmProjected({
            holdings: order.projected_holdings,
            available_cash: isNaN(cashVal) || cashVal < 0 ? 0 : cashVal,
            net_invested_capital: order.projected_net_invested,
            push_git: wantPush,
          });
        }
      });
    }
  }
}
