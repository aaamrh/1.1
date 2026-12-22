const activeAnimations = new WeakMap();

export function setButtonBusy(btn, busy, busyLabel = '处理中...') {
  if (!btn) return;
  if (busy) {
    if (!btn.dataset.origHtml) {
      btn.dataset.origHtml = btn.innerHTML;
    }
    btn.disabled = true;
    btn.innerHTML = `<span class="btn-spinner"></span>${busyLabel}`;
  } else {
    btn.disabled = false;
    if (btn.dataset.origHtml) {
      btn.innerHTML = btn.dataset.origHtml;
      delete btn.dataset.origHtml;
    }
  }
}

export function animateNumber(el, targetVal, formatter, duration = 380) {
  if (!el) return;
  const prevRaw = el.dataset.numVal;
  const isFirst = prevRaw === undefined;
  const startVal = isFirst ? 0 : parseFloat(prevRaw);
  el.dataset.numVal = String(targetVal);

  if (Math.abs(targetVal - startVal) < 0.00001) {
    el.textContent = formatter(targetVal);
    return;
  }

  const prevRaf = activeAnimations.get(el);
  if (prevRaf) cancelAnimationFrame(prevRaf);

  if (!isFirst) {
    el.classList.remove('num-ticking');
    void el.offsetWidth;
    el.classList.add('num-ticking');
  }

  const t0 = performance.now();
  function tick(now) {
    const p = Math.min(1, (now - t0) / duration);
    const eased = 1 - Math.pow(1 - p, 4);
    const curr = startVal + (targetVal - startVal) * eased;
    el.textContent = formatter(curr);
    if (p < 1) {
      activeAnimations.set(el, requestAnimationFrame(tick));
    } else {
      el.textContent = formatter(targetVal);
      activeAnimations.delete(el);
    }
  }
  activeAnimations.set(el, requestAnimationFrame(tick));
}

export function fmtMoney(val, signed = false) {
  const absVal = Math.abs(val);
  const str = absVal >= 100 ? Math.round(absVal).toLocaleString() : absVal.toFixed(2);
  if (!signed) return '¥' + (val < -0.005 ? '-' : '') + str;
  if (val > 0.005) return '+¥' + str;
  if (val < -0.005) return '-¥' + str;
  return '¥0';
}

export function fmtExactMoney(val, signed = false) {
  const absVal = Math.abs(val);
  const str = absVal.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (!signed) return '¥' + (val < -0.005 ? '-' : '') + str;
  if (val > 0.005) return '+¥' + str;
  if (val < -0.005) return '-¥' + str;
  return '¥0.00';
}

export function fmtPct(ratio, signed = true) {
  const v = (ratio * 100).toFixed(2) + '%';
  if (!signed) return v;
  if (ratio > 0.00005) return '+' + v;
  return v;
}

export function pnlClass(val) {
  if (val > 0.005) return 'pnl-up';
  if (val < -0.005) return 'pnl-down';
  return 'pnl-flat';
}

const COPY_SVG = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`;
const CHECK_SVG = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`;

export function renderCopyCodeHtml(code) {
  return `<span class="copy-code" data-copy-code="${code}" title="点击复制代码 ${code}"><span class="copy-code-text">${code}</span><span class="copy-code-icon">${COPY_SVG}</span></span>`;
}

export function initCopyCodeDelegation(onCopied) {
  document.addEventListener('click', async ev => {
    const target = ev.target.closest('[data-copy-code]');
    if (!target) return;
    ev.stopPropagation();
    const code = target.getAttribute('data-copy-code');
    if (!code) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(code);
    } else {
      const ta = document.createElement('textarea');
      ta.value = code;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    const iconEl = target.querySelector('.copy-code-icon');
    target.classList.add('copied');
    if (iconEl) iconEl.innerHTML = CHECK_SVG;
    setTimeout(() => {
      target.classList.remove('copied');
      if (iconEl) iconEl.innerHTML = COPY_SVG;
    }, 1300);
    if (onCopied) onCopied(code);
  });
}

export function closeAllPopconfirms() {
  document.querySelectorAll('.popconfirm.open').forEach(el => {
    el.classList.remove('open');
  });
  document.querySelectorAll('.pop-host-active').forEach(el => {
    el.classList.remove('pop-host-active');
  });
}

export function openPopconfirmById(popId) {
  const el = document.getElementById(popId);
  if (!el) return;
  const wasOpen = el.classList.contains('open');
  closeAllPopconfirms();
  if (wasOpen) return;

  el.classList.add('open');
  const hostSelectors = ['.kpi-card', '.kpi-grid', '.win-box', '.main-grid'];
  hostSelectors.forEach(sel => {
    const anc = el.closest(sel);
    if (anc) anc.classList.add('pop-host-active');
  });
}

export function isMarketTradingNow(latestQuoteTime = '') {
  const now = new Date();
  const day = now.getDay();
  if (day === 0 || day === 6) return false;
  const mins = now.getHours() * 60 + now.getMinutes();
  const inSession = (mins >= 555 && mins <= 690) || (mins >= 780 && mins <= 900);
  if (!inSession) return false;

  if (latestQuoteTime && latestQuoteTime.length >= 10 && mins >= 572) {
    const yyyy = now.getFullYear();
    const mm = String(now.getMonth() + 1).padStart(2, '0');
    const dd = String(now.getDate()).padStart(2, '0');
    const todayStr = `${yyyy}-${mm}-${dd}`;
    const quoteDate = latestQuoteTime.slice(0, 10);
    if (quoteDate !== todayStr) {
      return false;
    }
  }
  return true;
}
