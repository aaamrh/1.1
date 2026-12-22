import {
  animateNumber,
  closeAllPopconfirms,
  fmtPct,
  openPopconfirmById,
  pnlClass,
  renderCopyCodeHtml,
  setButtonBusy,
} from '../utils/format.js';

/* 图三同款黑边糖果圆点色盘 */
const ROLE_COLORS = {
  '512890': '#F4BE37',
  '159915': '#38B6E8',
  '518880': '#F272A8',
  '511220': '#24A876',
};

export class HoldingsLedger {
  constructor({ mount, onComputePlan, onConfirmManualSave }) {
    this.mount = mount;
    this.onComputePlan = onComputePlan;
    this.onConfirmManualSave = onConfirmManualSave;
    this.specs = [];
    this.quotes = {};
    this.flowDirection = 'in';
    this.renderShell();
  }

  renderShell() {
    this.mount.innerHTML = `
      <div class="win-box" id="ledgerWinBox" style="margin-bottom:0;">
        <div class="win-bar">
          <div class="win-dots">
            <span class="win-dot dot-r"></span>
            <span class="win-dot dot-y"></span>
            <span class="win-dot dot-g"></span>
          </div>
          <span class="win-title">我的持仓股数与资金账本</span>
          <span class="win-spacer"></span>
        </div>
        <div class="win-body">
          <div class="hint-bar" id="savedStamp">首次建仓保持股数为 0，在下方“新增转入金额”填入投入本金即可。</div>
          <div id="holdingsInputs"></div>

          <div class="cash-grid">
            <div class="cash-field">
              <div class="cash-field-head">
                <label for="cashInput">账上当前可用现金（元）</label>
              </div>
              <input type="number" id="cashInput" min="0" step="10" value="0">
              <div class="cash-field-note">收到ETF现金分红直接改此处，试算自动再投入</div>
            </div>
            <div class="cash-field" id="flowCashField" style="background:var(--sky-soft);">
              <div class="cash-field-head">
                <label for="addedCapInput" id="flowFieldLabel">新增转入金额</label>
                <div class="flow-toggle" id="flowToggleGroup">
                  <button type="button" class="flow-btn active-in" data-flow="in">+转入</button>
                  <button type="button" class="flow-btn" data-flow="out">−取款</button>
                </div>
              </div>
              <input type="number" id="addedCapInput" min="0" step="100" value="0">
              <div class="cash-field-note" id="flowFieldNote">发工资新转入证券账户的本金，无变动填 0</div>
            </div>
          </div>

          <button type="button" class="btn btn-primary-calc" id="planBtn">生成操作单（仅试算 · 未确认前不记录）</button>

          <div class="manual-sync-bar">
            <span style="font-size:12px; font-weight:700; color:var(--muted);">随便试算不留垃圾记录 · 真操作完在右侧点确认</span>
            <button type="button" class="btn btn-secondary" id="openManualSyncPopBtn">手动校准持仓并同步 Git</button>

            <div class="popconfirm" id="manualSavePopBox">
              <div class="popconfirm-title">确认手动覆盖持仓并同步至 GitHub？</div>
              <div class="popconfirm-desc" id="manualSaveSummary">将按左侧当前填写的股数与现金更新本地账本并推送远端。</div>
              <div class="popconfirm-actions">
                <button type="button" class="btn-mini btn-mini-cancel" id="cancelManualSyncBtn">取消</button>
                <button type="button" class="btn-mini btn-mini-ok" id="confirmManualSyncBtn">确定同步</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    document.getElementById('flowToggleGroup').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-flow]');
      if (!btn) return;
      this.setFlowDirection(btn.getAttribute('data-flow'));
    });

    document.getElementById('cashInput').addEventListener('input', () => this.onFormEdited());
    document.getElementById('addedCapInput').addEventListener('input', () => this.onFormEdited());
    document.getElementById('planBtn').addEventListener('click', async () => {
      if (!this.onComputePlan) return;
      const btn = document.getElementById('planBtn');
      setButtonBusy(btn, true, '正在核算操作单...');
      await this.onComputePlan(true);
      setButtonBusy(btn, false);
    });

    document.getElementById('manualSavePopBox').addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('openManualSyncPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      const curr = this.collectInputs();
      const heldParts = this.specs
        .filter(sp => curr.holdings[sp.code] > 0)
        .map(sp => `${sp.code} ${curr.holdings[sp.code]}股`);
      const desc = heldParts.length > 0
        ? `即将保存：${heldParts.join('、')}，剩余现金 ¥${Math.max(0, curr.available_cash + curr.added_capital).toFixed(2)}。`
        : `即将保存为空仓状态，剩余现金 ¥${Math.max(0, curr.available_cash + curr.added_capital).toFixed(2)}。`;
      document.getElementById('manualSaveSummary').textContent = desc;
      openPopconfirmById('manualSavePopBox');
    });
    document.getElementById('cancelManualSyncBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('confirmManualSyncBtn').addEventListener('click', async () => {
      if (!this.onConfirmManualSave) return;
      const btn = document.getElementById('confirmManualSyncBtn');
      setButtonBusy(btn, true, '同步中...');
      await this.onConfirmManualSave();
      setButtonBusy(btn, false);
    });
  }

  setSavedStamp(text) {
    document.getElementById('savedStamp').textContent = text;
  }

  setFlowDirection(dir) {
    this.flowDirection = dir === 'out' ? 'out' : 'in';
    const isOut = this.flowDirection === 'out';
    const field = document.getElementById('flowCashField');
    const lbl = document.getElementById('flowFieldLabel');
    const note = document.getElementById('flowFieldNote');
    field.style.background = isOut ? 'var(--amber-soft)' : 'var(--sky-soft)';
    lbl.textContent = isOut ? '计划取款金额' : '新增转入金额';
    note.textContent = isOut
      ? '拟从证券账户取回银行卡的金额，现金不够时自动算减仓'
      : '发工资新转入证券账户的本金，无变动填 0';

    document.querySelectorAll('#flowToggleGroup .flow-btn').forEach(b => {
      const bDir = b.getAttribute('data-flow');
      b.classList.toggle('active-in', !isOut && bDir === 'in');
      b.classList.toggle('active-out', isOut && bDir === 'out');
    });
  }

  setCashInputs(availableCash, addedCapital = 0) {
    document.getElementById('cashInput').value = availableCash;
    if (addedCapital < 0) {
      this.setFlowDirection('out');
      document.getElementById('addedCapInput').value = Math.abs(addedCapital);
    } else {
      this.setFlowDirection('in');
      document.getElementById('addedCapInput').value = addedCapital;
    }
  }

  updateHoldings(specs, holdings, quotes) {
    this.specs = specs;
    this.quotes = quotes;
    const box = document.getElementById('holdingsInputs');
    const alreadyBuilt = specs.length > 0 && document.getElementById('row_' + specs[0].code) !== null;

    if (!alreadyBuilt) {
      box.innerHTML = '';
      specs.forEach(sp => {
        const dotColor = ROLE_COLORS[sp.code] || '#1A1A1A';
        const div = document.createElement('div');
        div.id = 'row_' + sp.code;
        div.className = 'etf-item-row';
        div.innerHTML = `
          <div>
            <div class="etf-identity">
              <span class="role-dot" style="background:${dotColor};"></span>
              ${renderCopyCodeHtml(sp.code)}
              <span>${sp.name}</span>
              <span class="held-badge" id="badge_${sp.code}" style="display:none;">持仓中</span>
            </div>
            <div class="etf-sub-line">
              <span id="price_${sp.code}">¥0.000</span>
              <span id="chg_${sp.code}" style="margin-left:4px;">0.00%</span>
              <span style="margin-left:5px;">· <span id="lots_${sp.code}">0</span> 手 (市值 <span id="mval_${sp.code}">¥0</span>)</span>
            </div>
          </div>
          <div class="stepper-group">
            <button type="button" class="step-adj" data-step-code="${sp.code}" data-step-delta="-100" title="减少1手(100股)">−</button>
            <input type="number" id="sh_${sp.code}" min="0" step="100" value="0">
            <button type="button" class="step-adj" data-step-code="${sp.code}" data-step-delta="100" title="增加1手(100股)">+</button>
          </div>
        `;
        box.appendChild(div);

        div.querySelector(`#sh_${sp.code}`).addEventListener('input', () => this.onFormEdited());
        div.querySelectorAll('[data-step-code]').forEach(btn => {
          btn.addEventListener('click', () => {
            const delta = parseInt(btn.getAttribute('data-step-delta'), 10);
            this.stepShares(sp.code, delta);
          });
        });
      });
    }

    specs.forEach(sp => {
      const sh = holdings[sp.code] || 0;
      const q = quotes[sp.code] || { price: 0, day_change_pct: 0 };
      const p = q.price || 0;
      const chg = q.day_change_pct || 0;
      const isHeld = sh > 0;

      const rowEl = document.getElementById('row_' + sp.code);
      if (rowEl) rowEl.className = 'etf-item-row ' + (isHeld ? 'is-held' : 'is-empty');

      const badgeEl = document.getElementById('badge_' + sp.code);
      if (badgeEl) badgeEl.style.display = isHeld ? 'inline-block' : 'none';

      animateNumber(document.getElementById('price_' + sp.code), p, v => '¥' + v.toFixed(3), 360);
      const chgEl = document.getElementById('chg_' + sp.code);
      if (chgEl) {
        chgEl.className = pnlClass(chg);
        chgEl.textContent = fmtPct(chg);
      }

      const lotsEl = document.getElementById('lots_' + sp.code);
      if (lotsEl) lotsEl.textContent = String(Math.floor(sh / 100));
      animateNumber(document.getElementById('mval_' + sp.code), Math.round(sh * p), v => '¥' + Math.round(v).toLocaleString(), 320);

      const inputEl = document.getElementById('sh_' + sp.code);
      if (inputEl && document.activeElement !== inputEl) {
        inputEl.value = sh;
      }
    });
  }

  stepShares(code, delta) {
    const el = document.getElementById('sh_' + code);
    if (!el) return;
    const curr = parseInt(el.value || '0', 10);
    const base = isNaN(curr) || curr < 0 ? 0 : Math.floor(curr / 100) * 100;
    el.value = Math.max(0, base + delta);
    this.onFormEdited();
  }

  onFormEdited() {
    this.specs.forEach(sp => {
      const el = document.getElementById('sh_' + sp.code);
      const v = parseInt(el ? el.value : '0', 10);
      const sh = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
      const p = (this.quotes[sp.code] && this.quotes[sp.code].price) || 0;
      const isHeld = sh > 0;
      const rowEl = document.getElementById('row_' + sp.code);
      if (rowEl) rowEl.className = 'etf-item-row ' + (isHeld ? 'is-held' : 'is-empty');
      const badgeEl = document.getElementById('badge_' + sp.code);
      if (badgeEl) badgeEl.style.display = isHeld ? 'inline-block' : 'none';
      const lotsEl = document.getElementById('lots_' + sp.code);
      if (lotsEl) lotsEl.textContent = String(Math.floor(sh / 100));
      animateNumber(document.getElementById('mval_' + sp.code), Math.round(sh * p), v => '¥' + Math.round(v).toLocaleString(), 240);
    });
  }

  collectInputs() {
    const holdings = {};
    this.specs.forEach(sp => {
      const el = document.getElementById('sh_' + sp.code);
      const v = parseInt(el ? el.value : '0', 10);
      holdings[sp.code] = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
    });
    const cashRaw = parseFloat(document.getElementById('cashInput').value || '0');
    const addRaw = parseFloat(document.getElementById('addedCapInput').value || '0');
    const cleanMag = isNaN(addRaw) || addRaw < 0 ? 0 : addRaw;
    const signedAdd = this.flowDirection === 'out' ? -cleanMag : cleanMag;
    return {
      holdings,
      available_cash: isNaN(cashRaw) || cashRaw < 0 ? 0 : cashRaw,
      added_capital: signedAdd,
    };
  }
}
