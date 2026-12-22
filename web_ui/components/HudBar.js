import { isMarketTradingNow } from '../utils/format.js';

export class HudBar {
  constructor({ noticeMount, pillMount, onManualRefresh }) {
    this.noticeMount = noticeMount;
    this.pillMount = pillMount;
    this.onManualRefresh = onManualRefresh;
    this.autoRefreshEnabled = true;
    this.secondsLeft = 60;
    this.latestQuoteTime = '';
    this.isBusy = false;
    this.toastTimer = null;
    this.timerHandle = null;
    this.renderShell();
  }

  renderShell() {
    this.noticeMount.innerHTML = `
      <div class="notice-pop" id="noticeBox" aria-live="polite">
        <div class="uiv-cube"></div>
        <span class="notice-done-dot">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="20 6 9 17 4 12"/>
          </svg>
        </span>
        <span class="uiv-text" id="noticeText">正在更新最新报价...</span>
      </div>
    `;

    this.pillMount.innerHTML = `
      <div class="hud-pill" id="hudPill">
        <div class="hud-time-wrap" id="quoteDateTooltip" title="最新盘口报价时间">
          <span class="live-dot" id="hudLiveDot"></span>
          <span id="quoteClockText">--:--:--</span>
        </div>
        <span class="hud-divider"></span>
        <button type="button" class="hud-auto-chip" id="autoToggleBtn" title="交易时段1分钟自动刷新">
          <span id="countdownText">--</span>
        </button>
        <button type="button" class="hud-refresh-btn" id="refreshBtn" title="立即刷新最新价格">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M21 12a9 9 0 0 0-15.36-6.36L3 8"/>
            <polyline points="3 3 3 8 8 8"/>
            <path d="M3 12a9 9 0 0 0 15.36 6.36L21 16"/>
            <polyline points="16 16 21 16 21 21"/>
          </svg>
        </button>
      </div>
    `;

    document.getElementById('autoToggleBtn').addEventListener('click', () => this.toggleAutoRefresh());
    document.getElementById('refreshBtn').addEventListener('click', () => {
      if (this.onManualRefresh) this.onManualRefresh(false);
    });
  }

  updateQuoteTimestamp(fullStamp) {
    this.latestQuoteTime = fullStamp || '';
    const shortTime = this.latestQuoteTime.includes(' ')
      ? this.latestQuoteTime.split(' ')[1]
      : (this.latestQuoteTime || '--:--:--');
    document.getElementById('quoteClockText').textContent = shortTime;
    document.getElementById('quoteDateTooltip').title = '最新盘口报价时间：' + (this.latestQuoteTime || '--');
    this.syncSessionUi();
  }

  syncSessionUi() {
    const trading = isMarketTradingNow(this.latestQuoteTime);
    const dot = document.getElementById('hudLiveDot');
    const btn = document.getElementById('autoToggleBtn');
    const txt = document.getElementById('countdownText');

    if (!trading) {
      dot.classList.add('closed');
      btn.classList.add('closed');
      btn.classList.remove('paused');
      txt.textContent = '已休市';
      btn.title = '当前为非交易时段（仅交易日 09:15-11:30、13:00-15:00 开启1分钟自动刷新），休市期间只拉取最新一次数据';
      return;
    }

    dot.classList.remove('closed');
    btn.classList.remove('closed');
    btn.classList.toggle('paused', !this.autoRefreshEnabled);
    if (this.autoRefreshEnabled) {
      txt.textContent = String(this.secondsLeft).padStart(2, '0') + 's';
      btn.title = '交易时段1分钟自动刷新已开启（点击可暂停）';
    } else {
      txt.textContent = '已停';
      btn.title = '交易时段1分钟自动刷新已暂停（点击重新开启）';
    }
  }

  toggleAutoRefresh() {
    if (!isMarketTradingNow(this.latestQuoteTime)) {
      this.showToast('当前非交易时段，休市期间无需每分钟同步');
      return;
    }
    this.autoRefreshEnabled = !this.autoRefreshEnabled;
    this.secondsLeft = 60;
    this.syncSessionUi();
  }

  setLoading(active, labelText = '正在更新最新报价...', keepForToast = false) {
    this.isBusy = active;
    document.body.classList.toggle('is-busy', active);
    const box = document.getElementById('noticeBox');
    const txt = document.getElementById('noticeText');
    if (active) {
      if (this.toastTimer) {
        clearTimeout(this.toastTimer);
        this.toastTimer = null;
      }
      txt.textContent = labelText;
      box.classList.remove('is-toast');
      box.classList.add('visible');
    } else if (!keepForToast) {
      box.classList.remove('visible', 'is-toast');
    }
  }

  showToast(msg) {
    const box = document.getElementById('noticeBox');
    const txt = document.getElementById('noticeText');
    txt.textContent = msg;
    box.classList.add('is-toast', 'visible');
    if (this.toastTimer) clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => {
      if (!this.isBusy) {
        box.classList.remove('visible', 'is-toast');
      }
      this.toastTimer = null;
    }, 2200);
  }

  resetCountdown() {
    this.secondsLeft = 60;
    this.syncSessionUi();
  }

  startPolling() {
    if (this.timerHandle) clearInterval(this.timerHandle);
    this.syncSessionUi();
    this.timerHandle = setInterval(async () => {
      const trading = isMarketTradingNow(this.latestQuoteTime);
      if (!trading) {
        this.secondsLeft = 60;
        this.syncSessionUi();
        return;
      }
      if (!this.autoRefreshEnabled || this.isBusy) return;
      this.secondsLeft -= 1;
      if (this.secondsLeft <= 0) {
        this.secondsLeft = 60;
        if (this.onManualRefresh) {
          await this.onManualRefresh(true);
        }
      }
      this.syncSessionUi();
    }, 1000);
  }
}
