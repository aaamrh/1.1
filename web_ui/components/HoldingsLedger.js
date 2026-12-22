import {
  animateNumber,
  closeAllPopconfirms,
  fmtPct,
  openPopconfirmById,
  pnlClass,
  renderCopyCodeHtml,
} from '../utils/format.js';

const ROLE_COLORS = {
  '512890': '#F5C242',
  '159915': '#2546F0',
  '518880': '#F04E37',
  '511220': '#27C97F',
};

export class HoldingsLedger {
  constructor({ mount, onComputePlan, onConfirmManualSave }) {
    this.mount = mount;
    this.onComputePlan = onComputePlan;
    this.onConfirmManualSave = onConfirmManualSave;
    this.specs = [];
    this.quotes = {};
    this.renderShell();
  }

  renderShell() {
    this.mount.innerHTML = `
      <div class="win-box" id="ledgerWinBox">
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
          <div class="hint-bar" id="savedStamp">首次建仓保持股数为 0，在下方“本月新增转入本金”填入投入金额即可。</div>
          <div id="holdingsInputs"></div>

          <div class="cash-grid">
            <div class="cash-field">
              <label for="cashInput">账上原有剩余现金（元）</label>
              <input type="number" id="cashInput" min="0" step="10" value="0">
            </div>
            <div class="cash-field" style="background:var(--cobalt-soft);">
              <label for="addedCapInput">本月新增转入本金/工资（元）</label>
              <input type="number" id="addedCapInput" step="100" value="0">
            </div>
          </div>

          <button type="button" class="btn btn-cobalt" id="planBtn">生成操作单（仅试算 · 未确认买入前不记录）</button>

          <div class="manual-sync-bar">
            <span style="font-size:12px; font-weight:700; color:var(--muted);">随便试算不留垃圾记录 · 真买了在右侧点确认</span>
            <button type="button" class="btn btn-ink" id="openManualSyncPopBtn">手动校准持仓并同步 Git</button>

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

    document.getElementById('cashInput').addEventListener('input', () => this.onFormEdited());
    document.getElementById('addedCapInput').addEventListener('input', () => this.onFormEdited());
    document.getElementById('planBtn').addEventListener('click', () => {
      if (this.onComputePlan) this.onComputePlan(true);
    });

    document.getElementById('manualSavePopBox').addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('openManualSyncPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      const curr = this.collectInputs();
      const heldParts = this.specs
        .filter(sp => curr.holdings[sp.code] > 0)
        .map(sp => `${sp.code} ${curr.holdings[sp.code]}股`);
      const desc = heldParts.length > 0
        ? `即将保存：${heldParts.join('、')}，剩余现金 ¥${(curr.available_cash + curr.added_capital).toFixed(2)}。`
        : `即将保存为空仓状态，剩余现金 ¥${(curr.available_cash + curr.added_capital).toFixed(2)}。`;
      document.getElementById('manualSaveSummary').textContent = desc;
      openPopconfirmById('manualSavePopBox');
    });
    document.getElementById('cancelManualSyncBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('confirmManualSyncBtn').addEventListener('click', async () => {
      if (this.onConfirmManualSave) {
        await this.onConfirmManualSave();
      }
    });
  }

  setSavedStamp(text) {
    document.getElementById('savedStamp').textContent = text;
  }

  setCashInputs(availableCash, addedCapital = 0) {
    document.getElementById('cashInput').value = availableCash;
    document.getElementById('addedCapInput').value = addedCapital;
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

      animateNumber(document.getElementById('price_' + sp.code), p, v => '¥' + v.toFixed(3), 380);
      const chgEl = document.getElementById('chg_' + sp.code);
      if (chgEl) {
        chgEl.className = pnlClass(chg);
        chgEl.textContent = fmtPct(chg);
      }

      const lotsEl = document.getElementById('lots_' + sp.code);
      if (lotsEl) lotsEl.textContent = String(Math.floor(sh / 100));
      animateNumber(document.getElementById('mval_' + sp.code), Math.round(sh * p), v => '¥' + Math.round(v).toLocaleString(), 340);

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
      animateNumber(document.getElementById('mval_' + sp.code), Math.round(sh * p), v => '¥' + Math.round(v).toLocaleString(), 260);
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
    return {
      holdings,
      available_cash: isNaN(cashRaw) || cashRaw < 0 ? 0 : cashRaw,
      added_capital: isNaN(addRaw) ? 0 : addRaw,
    };
  }
}
