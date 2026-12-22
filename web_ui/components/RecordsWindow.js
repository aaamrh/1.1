import {
  animateNumber,
  closeAllPopconfirms,
  fmtExactMoney,
  fmtMoney3,
  fmtPct,
  fmtUnitPrice,
  isPrivacyHidden,
  maskSensitiveText,
  openPopconfirmById,
  pnlClass,
  renderCopyCodeHtml,
  setButtonBusy,
} from '../utils/format.js';

export class RecordsWindow {
  constructor({ mount, onConfirmCostPrice, onManualRecordDividend, onPrivacyNotice }) {
    this.mount = mount;
    this.onConfirmCostPrice = onConfirmCostPrice;
    this.onManualRecordDividend = onManualRecordDividend;
    this.onPrivacyNotice = onPrivacyNotice;
    this.editingCostCode = '';
    this.renderShell();
  }

  renderShell() {
    this.mount.innerHTML = `
      <div class="win-box" id="recordsWinBox" style="margin-top:18px; margin-bottom:0;">
        <div class="win-bar">
          <div class="win-dots">
            <span class="win-dot dot-r"></span>
            <span class="win-dot dot-y"></span>
            <span class="win-dot dot-g"></span>
          </div>
          <div class="tab-switch">
            <button type="button" class="tab-pill active" id="tabBtnCompare">持仓盈亏对照</button>
            <button type="button" class="tab-pill" id="tabBtnHistory">成交记录 (<span id="histCount">0</span>)</button>
            <button type="button" class="tab-pill" id="tabBtnDividends">现金分红 (<span id="divTotalTag">¥0.00</span>)</button>
          </div>
          <span class="win-spacer"></span>
        </div>

        <div class="win-body tab-pane-anim" id="paneCompare" style="position:relative; padding:12px 20px;">
          <div class="popconfirm pop-top-left" id="costPopBox" style="left:230px; right:auto; bottom:auto; top:12px;">
            <div class="popconfirm-title" id="costPopTitle">校准单只成本单价</div>
            <div class="popconfirm-desc">仅调整该品种单只参考浮盈，总净收益仍以总资产减累计净本金为准。</div>
            <input type="number" id="costPopInput" min="0.001" step="0.001" style="width:100%; text-align:left;">
            <div class="popconfirm-actions">
              <button type="button" class="btn-mini btn-mini-cancel" id="cancelCostPopBtn">取消</button>
              <button type="button" class="btn-mini btn-mini-ok" id="okCostPopBtn">确定保存</button>
            </div>
          </div>

          <div style="overflow-x:auto;">
            <table>
              <thead>
                <tr>
                  <th>代码</th>
                  <th>场内名称</th>
                  <th>最新单价 (今日涨跌)</th>
                  <th>成本单价</th>
                  <th>单只浮动盈亏</th>
                  <th>现有股数 (占比)</th>
                  <th>目标占比</th>
                  <th>调整后股数</th>
                  <th>本次变动</th>
                </tr>
              </thead>
              <tbody id="compareTableBody"></tbody>
            </table>
          </div>
        </div>

        <div class="win-body tab-pane-anim" id="paneHistory" style="display:none; overflow-x:auto; padding:12px 20px;">
          <table>
            <thead>
              <tr>
                <th>确认成交时间</th>
                <th>本次仓位变动内容</th>
                <th>累计净投入本金</th>
                <th>当时账户总资产</th>
                <th>累计净收益 / 亏损</th>
                <th>累计总收益率</th>
              </tr>
            </thead>
            <tbody id="historyTableBody"></tbody>
          </table>
        </div>

        <div class="win-body tab-pane-anim" id="paneDividends" style="display:none; position:relative; padding:14px 20px;">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:10px; position:relative;">
            <span id="divRuleHintText" style="font-size:12.5px; font-weight:700; color:var(--muted);">512890 股息基金内部自动复投；511220 现金派息按官方公告自动检测提醒入账</span>
            <button type="button" class="btn btn-secondary" id="openManualDivPopBtn">+ 手动登记</button>

            <div class="popconfirm" id="manualDivPopBox">
              <div class="popconfirm-title">手动登记现金分红</div>
              <div class="popconfirm-desc">确认后累加至账上可用现金，净本金不变</div>
              <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:8px;">
                <select id="manualDivCode" class="pop-select-input">
                  <option value="511220">511220 城投债ETF</option>
                  <option value="512890">512890 红利低波ETF</option>
                  <option value="159915">159915 创业板ETF</option>
                  <option value="518880">518880 黄金ETF</option>
                </select>
                <input type="text" id="manualDivDate" class="pop-text-input" placeholder="YYYY-MM-DD">
              </div>
              <input type="number" id="manualDivAmt" min="0.01" step="0.01" placeholder="到账现金分红金额（元）" style="width:100%; text-align:left;">
              <div class="popconfirm-actions">
                <button type="button" class="btn-mini btn-mini-cancel" id="cancelManualDivBtn">取消</button>
                <button type="button" class="btn-mini btn-mini-ok" id="confirmManualDivBtn">确定入账</button>
              </div>
            </div>
          </div>

          <div style="overflow-x:auto;">
            <table>
              <thead>
                <tr>
                  <th>除息 / 发放日</th>
                  <th>分红品种</th>
                  <th>登记持股数</th>
                  <th>每股派现</th>
                  <th>到账分红金额</th>
                  <th>入账时间与备注</th>
                </tr>
              </thead>
              <tbody id="dividendTableBody"></tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    document.getElementById('tabBtnCompare').addEventListener('click', () => this.switchTab('compare'));
    document.getElementById('tabBtnHistory').addEventListener('click', () => this.switchTab('history'));
    document.getElementById('tabBtnDividends').addEventListener('click', () => this.switchTab('dividends'));

    const costPop = document.getElementById('costPopBox');
    costPop.addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('cancelCostPopBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('okCostPopBtn').addEventListener('click', async () => {
      if (!this.editingCostCode) return;
      const val = parseFloat(document.getElementById('costPopInput').value || '0');
      if (isNaN(val) || val <= 0) return;
      if (this.onConfirmCostPrice) {
        const btn = document.getElementById('okCostPopBtn');
        setButtonBusy(btn, true, '同步中...');
        await this.onConfirmCostPrice(this.editingCostCode, val);
        setButtonBusy(btn, false);
      }
    });

    const mDivPop = document.getElementById('manualDivPopBox');
    mDivPop.addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('openManualDivPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      if (isPrivacyHidden()) {
        if (this.onPrivacyNotice) this.onPrivacyNotice('请先点击小眼睛显示金额后再登记');
        return;
      }
      const now = new Date();
      const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
      document.getElementById('manualDivDate').value = today;
      document.getElementById('manualDivAmt').value = '';
      openPopconfirmById('manualDivPopBox');
    });
    document.getElementById('cancelManualDivBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('confirmManualDivBtn').addEventListener('click', async () => {
      const code = document.getElementById('manualDivCode').value;
      const dt = (document.getElementById('manualDivDate').value || '').trim();
      const amt = parseFloat(document.getElementById('manualDivAmt').value || '0');
      if (!dt || isNaN(amt) || amt <= 0) return;
      const btn = document.getElementById('confirmManualDivBtn');
      setButtonBusy(btn, true, '登记中...');
      if (this.onManualRecordDividend) {
        await this.onManualRecordDividend({
          code,
          ex_date: dt,
          pay_date: dt,
          shares: 0,
          per_share_cash: 0,
          amount: amt,
          note: '手动登记现金分红',
        });
      }
      setButtonBusy(btn, false);
    });

    document.getElementById('compareTableBody').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-edit-cost]');
      if (!btn) return;
      ev.stopPropagation();
      if (isPrivacyHidden()) {
        if (this.onPrivacyNotice) this.onPrivacyNotice('请先点击小眼睛显示金额后再修改成本');
        return;
      }
      const code = btn.getAttribute('data-edit-cost');
      const name = btn.getAttribute('data-edit-name');
      const currCost = parseFloat(btn.getAttribute('data-edit-val') || '0');
      this.editingCostCode = code;
      document.getElementById('costPopTitle').textContent = `校准 ${code} ${name} 成本单价（元）`;
      document.getElementById('costPopInput').value = currCost.toFixed(3);
      openPopconfirmById('costPopBox');
    });
  }

  switchTab(which) {
    const panes = {
      compare: document.getElementById('paneCompare'),
      history: document.getElementById('paneHistory'),
      dividends: document.getElementById('paneDividends'),
    };
    Object.keys(panes).forEach(k => {
      panes[k].style.display = k === which ? 'block' : 'none';
    });
    const activePane = panes[which];
    activePane.classList.remove('tab-pane-anim');
    void activePane.offsetWidth;
    activePane.classList.add('tab-pane-anim');

    document.getElementById('tabBtnCompare').classList.toggle('active', which === 'compare');
    document.getElementById('tabBtnHistory').classList.toggle('active', which === 'history');
    document.getElementById('tabBtnDividends').classList.toggle('active', which === 'dividends');
  }

  updateCompareRows(rows, savedHoldings = null) {
    const masked = isPrivacyHidden();
    const tbody = document.getElementById('compareTableBody');
    const tableBuilt = rows.length > 0 && document.getElementById('cmp_tr_' + rows[0].code) !== null;
    if (!tableBuilt) {
      tbody.innerHTML = '';
      rows.forEach(r => {
        const tr = document.createElement('tr');
        tr.id = 'cmp_tr_' + r.code;
        tr.innerHTML = `
          <td id="cmp_code_${r.code}">${renderCopyCodeHtml(r.code)}</td>
          <td id="cmp_name_${r.code}"></td>
          <td><span id="cmp_price_${r.code}">¥0.000</span> <span id="cmp_day_${r.code}"></span></td>
          <td id="cmp_cost_${r.code}">--</td>
          <td id="cmp_pnl_${r.code}">--</td>
          <td id="cmp_curr_${r.code}">0 (0.0%)</td>
          <td><strong id="cmp_tgt_${r.code}">0.0%</strong></td>
          <td><strong id="cmp_after_${r.code}">0 (0手)</strong></td>
          <td id="cmp_delta_${r.code}">不变</td>
        `;
        tbody.appendChild(tr);
      });
    }

    rows.forEach(r => {
      let deltaText = '不变';
      let deltaStyle = 'color:var(--muted);';
      if (r.delta_shares > 0) {
        deltaText = masked ? '**' : `+${r.delta_shares}股 (+${r.delta_shares / 100}手)`;
        deltaStyle = 'color:var(--royal); font-weight:900;';
      } else if (r.delta_shares < 0) {
        deltaText = masked ? '**' : `${r.delta_shares}股 (${r.delta_shares / 100}手)`;
        deltaStyle = 'color:var(--coral); font-weight:900;';
      }

      const dayCls = pnlClass(r.day_change_pct);
      const holdCls = pnlClass(r.holding_pnl);
      const isHeld = r.current_shares > 0;
      const savedSh = savedHoldings ? (savedHoldings[r.code] || 0) : r.current_shares;
      const isModified = savedHoldings !== null && r.current_shares !== savedSh;
      const heldTag = isModified
        ? ` <span class="held-badge is-draft">试算中</span>`
        : (savedSh > 0 ? ` <span class="held-badge">持仓中</span>` : '');
      const costHtml = isHeld
        ? (masked
          ? '****'
          : `¥${r.cost_price.toFixed(3)} <button type="button" class="tiny-link" style="margin-left:4px;" data-edit-cost="${r.code}" data-edit-name="${r.name}" data-edit-val="${r.cost_price}">修改</button>`)
        : '--';

      const tr = document.getElementById('cmp_tr_' + r.code);
      if (tr) tr.classList.toggle('is-held-tr', isHeld);
      const codeCell = document.getElementById('cmp_code_' + r.code);
      if (codeCell) codeCell.innerHTML = renderCopyCodeHtml(r.code);

      document.getElementById('cmp_name_' + r.code).innerHTML = `${r.name}${heldTag}`;
      animateNumber(document.getElementById('cmp_price_' + r.code), r.latest_price, v => fmtUnitPrice(v, 3), 360);
      const dayEl = document.getElementById('cmp_day_' + r.code);
      dayEl.className = dayCls;
      dayEl.textContent = `(${fmtPct(r.day_change_pct)})`;
      document.getElementById('cmp_cost_' + r.code).innerHTML = costHtml;

      const pnlEl = document.getElementById('cmp_pnl_' + r.code);
      pnlEl.className = holdCls;
      if (isHeld) {
        if (masked) {
          pnlEl.textContent = fmtPct(r.holding_pnl_pct);
        } else {
          animateNumber(pnlEl, r.holding_pnl, v => `${fmtMoney3(v, true)} (${fmtPct(r.holding_pnl_pct)})`, 360);
        }
      } else {
        delete pnlEl.dataset.numVal;
        pnlEl.textContent = '--';
      }

      const currShText = masked ? '**' : String(r.current_shares);
      document.getElementById('cmp_curr_' + r.code).textContent =
        `${currShText} (${(r.current_weight * 100).toFixed(1)}%)`;
      document.getElementById('cmp_tgt_' + r.code).textContent =
        `${(r.target_weight * 100).toFixed(1)}%`;

      const afterEl = document.getElementById('cmp_after_' + r.code);
      if (masked) {
        afterEl.textContent = '**';
      } else {
        animateNumber(
          afterEl,
          r.after_shares,
          v => `${Math.round(v)} (${Math.round(v / 100)}手)`,
          340
        );
      }

      const deltaEl = document.getElementById('cmp_delta_' + r.code);
      deltaEl.setAttribute('style', deltaStyle);
      deltaEl.textContent = deltaText;
    });
  }

  updateHistory(historyList) {
    const hBody = document.getElementById('historyTableBody');
    const count = historyList ? historyList.length : 0;
    document.getElementById('histCount').textContent = count;
    hBody.innerHTML = '';
    if (count === 0) {
      hBody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--muted);">暂无成交记录</td></tr>`;
      return;
    }
    [...historyList].reverse().forEach(item => {
      const cls = pnlClass(item.total_pnl);
      const desc = maskSensitiveText(item.trade_summary || '确认更新持仓');
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${item.saved_date}</strong></td>
        <td>${desc}</td>
        <td>${fmtExactMoney(item.net_invested)}</td>
        <td><strong>${fmtExactMoney(item.total_assets)}</strong></td>
        <td class="${cls}">${fmtExactMoney(item.total_pnl, true)}</td>
        <td class="${cls}">${fmtPct(item.total_pnl_pct, true)}</td>
      `;
      hBody.appendChild(tr);
    });
  }

  updateDividends(dividendStatus) {
    const masked = isPrivacyHidden();
    const dBody = document.getElementById('dividendTableBody');
    const tot = (dividendStatus && dividendStatus.total_claimed) ? dividendStatus.total_claimed : 0;
    document.getElementById('divTotalTag').textContent = fmtExactMoney(tot);

    const ruleEl = document.getElementById('divRuleHintText');
    if (ruleEl) {
      ruleEl.textContent = maskSensitiveText(
        '512890 股息基金内部自动复投；511220 现金派息按官方公告自动检测提醒入账'
      );
    }

    const list = (dividendStatus && dividendStatus.claimed_records) ? dividendStatus.claimed_records : [];
    dBody.innerHTML = '';
    if (list.length === 0) {
      dBody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--muted);">暂无已派发现金分红</td></tr>`;
      return;
    }
    list.forEach(item => {
      const tr = document.createElement('tr');
      const shCol = item.shares > 0 ? (masked ? '**' : `${item.shares} 股`) : '--';
      const perCol = item.per_share_cash > 0 ? fmtUnitPrice(item.per_share_cash, 4) : '--';
      const amtCol = masked ? '****' : `+${fmtExactMoney(item.amount)}`;
      tr.innerHTML = `
        <td><strong>${item.pay_date || item.ex_date}</strong></td>
        <td>${renderCopyCodeHtml(item.code)} ${item.name}</td>
        <td>${shCol}</td>
        <td>${perCol}</td>
        <td class="pnl-up"><strong>${amtCol}</strong></td>
        <td>${item.claimed_at} · ${maskSensitiveText(item.note || '现金分红入账')}</td>
      `;
      dBody.appendChild(tr);
    });
  }
}
