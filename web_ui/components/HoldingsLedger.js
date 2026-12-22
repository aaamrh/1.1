import {
  animateNumber,
  closeAllPopconfirms,
  fmtExactMoney,
  fmtMoney3,
  fmtPct,
  fmtUnitPrice,
  isPrivacyHidden,
  openPopconfirmById,
  pnlClass,
  renderCopyCodeHtml,
  setButtonBusy,
} from '../utils/format.js';

const ROLE_COLORS = {
  '512890': '#F2BC38',
  '159915': '#3559E0',
  '518880': '#E5483B',
  '511220': '#219B67',
};

export class HoldingsLedger {
  constructor({ mount, onComputePlan, onResetHoldings, onConfirmManualSave, onPrivacyNotice }) {
    this.mount = mount;
    this.onComputePlan = onComputePlan;
    this.onResetHoldings = onResetHoldings;
    this.onConfirmManualSave = onConfirmManualSave;
    this.onPrivacyNotice = onPrivacyNotice;
    this.specs = [];
    this.quotes = {};
    this.savedHoldings = {};
    this.actualHoldings = {};
    this.savedStampLabel = '首次建仓请在上方【总资产】点 +转入';
    this.actualAvailableCash = 0;
    this.lockedCash = 0;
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
          <span class="win-title">持仓与资金</span>
          <span class="win-spacer"></span>
        </div>
        <div class="win-body">
          <div class="hint-bar ledger-stamp-bar" id="savedStamp">
            <span id="savedStampText">${this.savedStampLabel}</span>
            <button type="button" class="ledger-reset-chip" id="topResetHoldingsBtn" style="display:none;">↺ 重置</button>
          </div>
          <div id="holdingsInputs"></div>

          <div class="cash-single-box">
            <div class="cash-field">
              <div class="cash-field-head">
                <label for="cashInput">账上可用现金（元）</label>
                <span id="cashFieldNote" style="font-size:11px; font-weight:700; color:var(--muted);">由转入 / 转出 / 分红同步</span>
              </div>
              <input type="text" id="cashInput" class="readonly-cash-input" value="0.00" disabled>
            </div>
          </div>

          <button type="button" class="btn btn-primary-calc" id="planBtn">生成操作单（仅试算）</button>

          <div class="manual-sync-bar">
            <button type="button" class="btn btn-secondary" id="resetHoldingsBtn" disabled>重置持仓</button>
            <button type="button" class="btn btn-secondary" id="openManualSyncPopBtn">校准持仓与现金</button>

            <div class="popconfirm" id="manualSavePopBox">
              <div class="popconfirm-title">校准持仓与账上现金</div>
              <div class="popconfirm-desc" id="manualSaveSummary" style="margin-bottom:6px;"></div>
              <div style="font-size:11.5px; font-weight:800; color:var(--muted); margin-bottom:4px;">账上可用现金（元）：</div>
              <input type="number" id="manualCashOverrideInput" min="0" step="0.01" style="width:100%; text-align:left;">
              <div class="popconfirm-actions">
                <button type="button" class="btn-mini btn-mini-cancel" id="cancelManualSyncBtn">取消</button>
                <button type="button" class="btn-mini btn-mini-ok" id="confirmManualSyncBtn">确定同步</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    const triggerReset = async () => {
      if (isPrivacyHidden() || !this.isDirty()) return;
      const btmBtn = document.getElementById('resetHoldingsBtn');
      setButtonBusy(btmBtn, true, '重置中...');
      this.restoreSavedHoldingsToInputs();
      if (this.onResetHoldings) {
        await this.onResetHoldings();
      }
      setButtonBusy(btmBtn, false);
      this.syncDirtyUi();
    };

    document.getElementById('resetHoldingsBtn').addEventListener('click', triggerReset);
    document.getElementById('topResetHoldingsBtn').addEventListener('click', triggerReset);

    document.getElementById('planBtn').addEventListener('click', async () => {
      if (!this.onComputePlan) return;
      const btn = document.getElementById('planBtn');
      setButtonBusy(btn, true, '核算中...');
      await this.onComputePlan(true);
      setButtonBusy(btn, false);
    });

    document.getElementById('manualSavePopBox').addEventListener('click', ev => ev.stopPropagation());
    document.getElementById('openManualSyncPopBtn').addEventListener('click', ev => {
      ev.stopPropagation();
      if (isPrivacyHidden()) {
        if (this.onPrivacyNotice) this.onPrivacyNotice('请先点击小眼睛显示金额后再校准');
        return;
      }
      const curr = this.collectInputs();
      const heldParts = this.specs
        .filter(sp => curr.holdings[sp.code] > 0)
        .map(sp => `${sp.code} ${curr.holdings[sp.code]}股`);
      const desc = heldParts.length > 0
        ? `当前股数：${heldParts.join('、')}`
        : `当前股数：空仓`;
      document.getElementById('manualSaveSummary').textContent = desc;
      document.getElementById('manualCashOverrideInput').value = curr.available_cash.toFixed(2);
      openPopconfirmById('manualSavePopBox');
    });
    document.getElementById('cancelManualSyncBtn').addEventListener('click', () => closeAllPopconfirms());
    document.getElementById('confirmManualSyncBtn').addEventListener('click', async () => {
      if (!this.onConfirmManualSave) return;
      const cashOverrideRaw = parseFloat(document.getElementById('manualCashOverrideInput').value || '0');
      const cleanOverrideCash = isNaN(cashOverrideRaw) || cashOverrideRaw < 0 ? 0 : cashOverrideRaw;
      const btn = document.getElementById('confirmManualSyncBtn');
      setButtonBusy(btn, true, '同步中...');
      await this.onConfirmManualSave(cleanOverrideCash);
      setButtonBusy(btn, false);
    });
  }

  setSavedStamp(text) {
    this.savedStampLabel = text;
    this.syncDirtyUi();
  }

  isDirty() {
    if (!this.specs || this.specs.length === 0) return false;
    return this.specs.some(sp => {
      const cur = this.actualHoldings[sp.code] || 0;
      const sv = this.savedHoldings[sp.code] || 0;
      return cur !== sv;
    });
  }

  restoreSavedHoldingsToInputs() {
    this.actualHoldings = { ...this.savedHoldings };
    this.specs.forEach(sp => {
      const sh = this.savedHoldings[sp.code] || 0;
      const el = document.getElementById('sh_' + sp.code);
      if (el && !isPrivacyHidden()) {
        el.value = sh;
      }
      this.applyRowVisual(sp.code, sh);
    });
    this.syncDirtyUi();
  }

  applyRowVisual(code, sh) {
    const masked = isPrivacyHidden();
    const savedSh = this.savedHoldings[code] || 0;
    const isModified = sh !== savedSh;
    const isHeld = sh > 0;
    const p = (this.quotes[code] && this.quotes[code].price) || 0;

    const rowEl = document.getElementById('row_' + code);
    if (rowEl) rowEl.className = 'etf-item-row ' + ((isHeld || isModified) ? 'is-held' : 'is-empty');

    const badgeEl = document.getElementById('badge_' + code);
    if (badgeEl) {
      if (isModified) {
        badgeEl.className = 'held-badge is-draft';
        badgeEl.textContent = '试算中';
        badgeEl.style.display = 'inline-block';
      } else if (savedSh > 0) {
        badgeEl.className = 'held-badge';
        badgeEl.textContent = '持仓中';
        badgeEl.style.display = 'inline-block';
      } else {
        badgeEl.style.display = 'none';
      }
    }

    const lotsEl = document.getElementById('lots_' + code);
    if (lotsEl) lotsEl.textContent = masked ? '**' : String(Math.floor(sh / 100));
    animateNumber(document.getElementById('mval_' + code), sh * p, v => fmtMoney3(v, false), 240);
  }

  syncDirtyUi() {
    const dirty = this.isDirty();
    const masked = isPrivacyHidden();
    const barEl = document.getElementById('savedStamp');
    const txtEl = document.getElementById('savedStampText');
    const topBtn = document.getElementById('topResetHoldingsBtn');
    const btmBtn = document.getElementById('resetHoldingsBtn');

    if (barEl) barEl.classList.toggle('is-dirty', dirty);
    if (txtEl) {
      txtEl.textContent = dirty ? '当前为试算股数（未改账本）' : this.savedStampLabel;
    }
    if (topBtn) {
      topBtn.style.display = (dirty && !masked) ? 'inline-flex' : 'none';
    }
    if (btmBtn) {
      btmBtn.disabled = !dirty || masked;
      btmBtn.classList.toggle('is-dirty-btn', dirty && !masked);
    }
  }

  setCashInputs(availableCash, lockedCash = 0) {
    this.actualAvailableCash = Math.max(0, Number(availableCash) || 0);
    this.lockedCash = Math.max(0, Number(lockedCash) || 0);
    const cashEl = document.getElementById('cashInput');
    if (cashEl) {
      cashEl.value = isPrivacyHidden() ? '****' : this.actualAvailableCash.toFixed(2);
    }
    this.refreshCashNote();
  }

  refreshCashNote() {
    const noteEl = document.getElementById('cashFieldNote');
    if (this.lockedCash > 0.01) {
      noteEl.style.color = 'var(--status-warn-fg)';
      noteEl.textContent = `含待转出锁定 ${fmtExactMoney(this.lockedCash)}`;
    } else {
      noteEl.style.color = 'var(--muted)';
      noteEl.textContent = '由转入 / 转出 / 分红同步';
    }
  }

  updateHoldings(specs, holdings, quotes, savedHoldings = null) {
    this.specs = specs;
    this.quotes = quotes;
    if (savedHoldings !== null) {
      this.savedHoldings = { ...savedHoldings };
    } else if (Object.keys(this.savedHoldings).length === 0) {
      this.savedHoldings = { ...holdings };
    }
    this.actualHoldings = { ...holdings };
    const masked = isPrivacyHidden();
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
              <span id="code_wrap_${sp.code}">${renderCopyCodeHtml(sp.code)}</span>
              <span>${sp.name}</span>
              <span class="held-badge" id="badge_${sp.code}" style="display:none;">持仓中</span>
            </div>
            <div class="etf-sub-line">
              <span id="price_${sp.code}">¥0.000</span>
              <span id="chg_${sp.code}" style="margin-left:4px;">0.00%</span>
              <span style="margin-left:5px;">· <span id="lots_${sp.code}">0</span> 手 (市值 <span id="mval_${sp.code}">¥0.000</span>)</span>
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
            if (isPrivacyHidden()) return;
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

      const codeWrap = document.getElementById('code_wrap_' + sp.code);
      if (codeWrap) codeWrap.innerHTML = renderCopyCodeHtml(sp.code);

      animateNumber(document.getElementById('price_' + sp.code), p, v => fmtUnitPrice(v, 3), 360);
      const chgEl = document.getElementById('chg_' + sp.code);
      if (chgEl) {
        chgEl.className = pnlClass(chg);
        chgEl.textContent = fmtPct(chg);
      }

      this.applyRowVisual(sp.code, sh);

      const inputEl = document.getElementById('sh_' + sp.code);
      if (inputEl) {
        if (masked) {
          inputEl.type = 'text';
          inputEl.disabled = true;
          inputEl.value = '****';
          inputEl.classList.add('masked-share-input');
        } else {
          inputEl.type = 'number';
          inputEl.disabled = false;
          inputEl.classList.remove('masked-share-input');
          if (document.activeElement !== inputEl) {
            inputEl.value = sh;
          }
        }
      }
      const rowEl = document.getElementById('row_' + sp.code);
      if (rowEl) {
        rowEl.querySelectorAll('[data-step-code]').forEach(b => {
          b.disabled = masked;
        });
      }
    });

    this.syncDirtyUi();
  }

  stepShares(code, delta) {
    if (isPrivacyHidden()) return;
    const el = document.getElementById('sh_' + code);
    if (!el) return;
    const curr = parseInt(el.value || '0', 10);
    const base = isNaN(curr) || curr < 0 ? 0 : Math.floor(curr / 100) * 100;
    el.value = Math.max(0, base + delta);
    this.onFormEdited();
  }

  onFormEdited() {
    if (isPrivacyHidden()) return;
    this.specs.forEach(sp => {
      const el = document.getElementById('sh_' + sp.code);
      const v = parseInt(el ? el.value : '0', 10);
      const sh = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
      this.actualHoldings[sp.code] = sh;
      this.applyRowVisual(sp.code, sh);
    });
    this.syncDirtyUi();
  }

  refreshPrivacyState() {
    this.setCashInputs(this.actualAvailableCash, this.lockedCash);
    if (this.specs.length > 0) {
      this.updateHoldings(this.specs, { ...this.actualHoldings }, this.quotes, this.savedHoldings);
    }
  }

  collectInputs() {
    const firstEl = this.specs.length > 0 ? document.getElementById('sh_' + this.specs[0].code) : null;
    if (isPrivacyHidden() || (firstEl && firstEl.type === 'text')) {
      return {
        holdings: { ...this.actualHoldings },
        available_cash: this.actualAvailableCash,
        added_capital: 0,
      };
    }
    const holdings = {};
    this.specs.forEach(sp => {
      const el = document.getElementById('sh_' + sp.code);
      const v = parseInt(el ? el.value : '0', 10);
      holdings[sp.code] = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
    });
    this.actualHoldings = { ...holdings };
    return {
      holdings,
      available_cash: this.actualAvailableCash,
      added_capital: 0,
    };
  }
}
