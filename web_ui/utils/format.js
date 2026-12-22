const activeAnimations = new WeakMap();
const PRIVACY_STORAGE_KEY = 'etf_dashboard_privacy_hidden';
const THEME_STORAGE_KEY = 'etf_dashboard_dark_mode';
const privacyListeners = new Set();
const themeListeners = new Set();

let privacyHidden = false;
let darkMode = false;
if (typeof window !== 'undefined' && window.localStorage) {
  privacyHidden = window.localStorage.getItem(PRIVACY_STORAGE_KEY) === '1';
  darkMode = window.localStorage.getItem(THEME_STORAGE_KEY) === '1';
  if (typeof document !== 'undefined' && document.documentElement) {
    document.documentElement.setAttribute('data-theme', darkMode ? 'dark' : 'light');
  }
}

export function isDarkMode() {
  return darkMode;
}

export function setDarkMode(dark) {
  const next = Boolean(dark);
  darkMode = next;
  if (typeof document !== 'undefined' && document.documentElement) {
    document.documentElement.setAttribute('data-theme', darkMode ? 'dark' : 'light');
  }
  if (typeof window !== 'undefined' && window.localStorage) {
    window.localStorage.setItem(THEME_STORAGE_KEY, darkMode ? '1' : '0');
  }
  themeListeners.forEach(fn => fn(darkMode));
  return darkMode;
}

export function toggleDarkMode() {
  return setDarkMode(!darkMode);
}

export function onThemeChange(listener) {
  themeListeners.add(listener);
  return () => themeListeners.delete(listener);
}

export const EYE_OPEN_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z"/><circle cx="12" cy="12" r="3"/></svg>`;
export const EYE_CLOSED_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 19c-7 0-11-7-11-7a18.45 18.45 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 7 11 7a18.5 18.5 0 0 1-2.16 3.19"/><path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>`;

export function isPrivacyHidden() {
  return privacyHidden;
}

export function setPrivacyHidden(hidden) {
  const next = Boolean(hidden);
  if (privacyHidden === next) return privacyHidden;
  privacyHidden = next;
  if (typeof window !== 'undefined' && window.localStorage) {
    window.localStorage.setItem(PRIVACY_STORAGE_KEY, privacyHidden ? '1' : '0');
  }
  closeAllPopconfirms();
  privacyListeners.forEach(fn => fn(privacyHidden));
  return privacyHidden;
}

export function togglePrivacyHidden() {
  return setPrivacyHidden(!privacyHidden);
}

export function onPrivacyChange(listener) {
  privacyListeners.add(listener);
  return () => privacyListeners.delete(listener);
}

export function maskSensitiveText(text) {
  if (!privacyHidden || !text) return text;
  return String(text)
    .replace(/[+-]?¥\s*[\d,]+(?:\.\d+)?/g, '****')
    .replace(/\d{6}/g, '******')
    .replace(/[+-]?\d+\s*[手股]/g, '**');
}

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
  const prevRaf = activeAnimations.get(el);
  if (prevRaf) {
    cancelAnimationFrame(prevRaf);
    activeAnimations.delete(el);
  }

  if (privacyHidden) {
    el.dataset.numVal = String(targetVal);
    el.textContent = formatter(targetVal);
    return;
  }

  const prevRaw = el.dataset.numVal;
  const isFirst = prevRaw === undefined;
  const startVal = isFirst ? 0 : parseFloat(prevRaw);
  el.dataset.numVal = String(targetVal);

  if (Math.abs(targetVal - startVal) < 0.00001) {
    el.textContent = formatter(targetVal);
    return;
  }

  if (!isFirst) {
    el.classList.remove('num-ticking');
    void el.offsetWidth;
    el.classList.add('num-ticking');
  }

  const t0 = performance.now();
  function tick(now) {
    if (privacyHidden) {
      el.textContent = formatter(targetVal);
      activeAnimations.delete(el);
      return;
    }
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
  if (privacyHidden) return '****';
  const absVal = Math.abs(val);
  const str = absVal >= 100 ? Math.round(absVal).toLocaleString() : absVal.toFixed(2);
  if (!signed) return '¥' + (val < -0.005 ? '-' : '') + str;
  if (val > 0.005) return '+¥' + str;
  if (val < -0.005) return '-¥' + str;
  return '¥0';
}

export function fmtExactMoney(val, signed = false) {
  if (privacyHidden) return '****';
  const absVal = Math.abs(val);
  const str = absVal.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (!signed) return '¥' + (val < -0.005 ? '-' : '') + str;
  if (val > 0.005) return '+¥' + str;
  if (val < -0.005) return '-¥' + str;
  return '¥0.00';
}

export function fmtMoney3(val, signed = false) {
  if (privacyHidden) return '****';
  const absVal = Math.abs(val);
  const str = absVal.toLocaleString(undefined, { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  if (!signed) return '¥' + (val < -0.0005 ? '-' : '') + str;
  if (val > 0.0005) return '+¥' + str;
  if (val < -0.0005) return '-¥' + str;
  return '¥0.000';
}

export function fmtUnitPrice(val, digits = 3) {
  if (privacyHidden) return '****';
  return '¥' + Number(val || 0).toFixed(digits);
}

export function fmtPct(ratio, signed = true) {
  const v = (ratio * 100).toFixed(2) + '%';
  if (!signed) return v;
  if (ratio > 0.00005) return '+' + v;
  return v;
}

export function pnlClass(val) {
  if (val > 0.0005) return 'pnl-up';
  if (val < -0.0005) return 'pnl-down';
  return 'pnl-flat';
}

const COPY_SVG = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`;
const CHECK_SVG = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`;

export function renderCopyCodeHtml(code) {
  if (privacyHidden) {
    return `<span class="copy-code is-masked" title="标的代码已隐藏"><span class="copy-code-text">******</span></span>`;
  }
  return `<span class="copy-code" data-copy-code="${code}" title="点击复制代码 ${code}"><span class="copy-code-text">${code}</span><span class="copy-code-icon">${COPY_SVG}</span></span>`;
}

export function initCopyCodeDelegation(onCopied) {
  document.addEventListener('click', async ev => {
    if (privacyHidden) return;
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
