import { fmtExactMoney, fmtMoney, fmtPct, isPrivacyHidden, pnlClass } from '../utils/format.js';

const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日'];

export class ProfitCalendar {
  constructor({ mount }) {
    this.mount = mount;
    this.calData = null;
    this.viewKind = 'month'; // 'month' (月度每日) | 'year' (年度逐月与历年)
    this.metricMode = 'amount'; // 'amount' | 'pct'
    this.activeMonthKey = '';
    this.activeYearKey = '';
  }

  setMode({ viewKind, metricMode }) {
    if (viewKind) this.viewKind = viewKind;
    if (metricMode) this.metricMode = metricMode;
    this.render();
  }

  setData(calData) {
    this.calData = calData || { months: {}, month_keys: [], years: [] };
    const mKeys = this.calData.month_keys || [];
    const yrs = this.calData.years || [];
    if (mKeys.length > 0 && (!this.activeMonthKey || !this.calData.months[this.activeMonthKey])) {
      this.activeMonthKey = mKeys[mKeys.length - 1];
    }
    if (yrs.length > 0 && (!this.activeYearKey || !yrs.some(y => y.year === this.activeYearKey))) {
      this.activeYearKey = yrs[yrs.length - 1].year;
    }
    this.render();
  }

  fmtCellVal(pnl, pct, compact = false) {
    if (isPrivacyHidden() || this.metricMode === 'pct') {
      const v = (pct * 100).toFixed(2) + '%';
      return pct > 0.00005 ? '+' + v : v;
    }
    if (compact && Math.abs(pnl) >= 1000) {
      return fmtMoney(pnl, true);
    }
    return fmtExactMoney(pnl, true);
  }

  render() {
    if (!this.mount) return;
    if (!this.calData || !this.calData.month_keys || this.calData.month_keys.length === 0) {
      this.mount.innerHTML = `
        <div class="hint-bar" style="text-align:center; padding:32px 12px; margin:0;">
          确认首次建仓后，此处自动生成每月每日与每年盈亏日历
        </div>
      `;
      return;
    }

    if (this.viewKind === 'year') {
      this.renderYearView();
    } else {
      this.renderMonthView();
    }
  }

  renderMonthView() {
    const mKeys = this.calData.month_keys;
    const idx = Math.max(0, mKeys.indexOf(this.activeMonthKey));
    const mKey = mKeys[idx];
    this.activeMonthKey = mKey;
    const mObj = this.calData.months[mKey];

    const yearNum = parseInt(mObj.year, 10);
    const monthNum = parseInt(mObj.month_num, 10);
    const daysInMonth = new Date(yearNum, monthNum, 0).getDate();
    // JS getDay(): 0=周日, 1=周一 ... 转换为周一=0 .. 周日=6
    const firstDow = (new Date(yearNum, monthNum - 1, 1).getDay() + 6) % 7;

    const masked = isPrivacyHidden();
    const sumCls = pnlClass(mObj.pnl);
    const sumMain = masked
      ? fmtPct(mObj.pnl_pct, true)
      : (this.metricMode === 'amount'
        ? `${fmtExactMoney(mObj.pnl, true)} (${fmtPct(mObj.pnl_pct, true)})`
        : `${fmtPct(mObj.pnl_pct, true)} (${fmtExactMoney(mObj.pnl, true)})`);

    let cellsHtml = '';
    for (let p = 0; p < firstDow; p++) {
      cellsHtml += `<div class="cal-day-cell is-pad"></div>`;
    }

    for (let d = 1; d <= daysInMonth; d++) {
      const rec = mObj.days[String(d)];
      if (!rec) {
        cellsHtml += `
          <div class="cal-day-cell">
            <span class="cal-day-num">${d}</span>
            <span class="cal-day-val" style="color:#C2BBAE; font-weight:700;">--</span>
          </div>
        `;
      } else {
        const stateCls = rec.pnl > 0.005 ? 'is-up' : (rec.pnl < -0.005 ? 'is-down' : '');
        const txtCls = pnlClass(rec.pnl);
        const valStr = this.fmtCellVal(rec.pnl, rec.pnl_pct, true);
        const tip = masked
          ? `${rec.date} 当日收益率：${fmtPct(rec.pnl_pct, true)}`
          : `${rec.date} 当日盈亏：${fmtExactMoney(rec.pnl, true)} (${fmtPct(rec.pnl_pct, true)})`;
        cellsHtml += `
          <div class="cal-day-cell ${stateCls}" title="${tip}">
            <span class="cal-day-num">${d}</span>
            <span class="cal-day-val ${txtCls}">${valStr}</span>
          </div>
        `;
      }
    }

    this.mount.innerHTML = `
      <div class="cal-nav-bar">
        <div class="cal-pager">
          <button type="button" class="cal-nav-btn" id="calPrevMonthBtn" ${idx <= 0 ? 'disabled' : ''} title="上一月">◀</button>
          <span class="cal-period-title">${yearNum}年 ${monthNum}月</span>
          <button type="button" class="cal-nav-btn" id="calNextMonthBtn" ${idx >= mKeys.length - 1 ? 'disabled' : ''} title="下一月">▶</button>
        </div>
        <div class="cal-summary-text">
          本月累计：<span class="${sumCls}">${sumMain}</span>
          <span style="color:var(--muted); font-size:11.5px; margin-left:6px;">(盈 ${mObj.win_days} 天 · 亏 ${mObj.loss_days} 天)</span>
        </div>
      </div>
      <div class="cal-weekdays">
        ${WEEKDAYS.map(w => `<div class="cal-wd">周${w}</div>`).join('')}
      </div>
      <div class="cal-days-grid">${cellsHtml}</div>
    `;

    document.getElementById('calPrevMonthBtn').addEventListener('click', () => {
      if (idx > 0) {
        this.activeMonthKey = mKeys[idx - 1];
        this.render();
      }
    });
    document.getElementById('calNextMonthBtn').addEventListener('click', () => {
      if (idx < mKeys.length - 1) {
        this.activeMonthKey = mKeys[idx + 1];
        this.render();
      }
    });
  }

  renderYearView() {
    const yrs = this.calData.years;
    let yIdx = yrs.findIndex(y => y.year === this.activeYearKey);
    if (yIdx < 0) yIdx = yrs.length - 1;
    const yObj = yrs[yIdx];
    this.activeYearKey = yObj.year;

    const masked = isPrivacyHidden();
    const sumCls = pnlClass(yObj.pnl);
    const sumMain = masked
      ? fmtPct(yObj.pnl_pct, true)
      : (this.metricMode === 'amount'
        ? `${fmtExactMoney(yObj.pnl, true)} (${fmtPct(yObj.pnl_pct, true)})`
        : `${fmtPct(yObj.pnl_pct, true)} (${fmtExactMoney(yObj.pnl, true)})`);

    let monthsHtml = '';
    yObj.months.forEach(m => {
      if (!m.has_data) {
        monthsHtml += `
          <div class="cal-month-box">
            <span class="cal-month-name">${m.month_num}月</span>
            <span class="cal-month-val" style="color:#C2BBAE; font-weight:700;">--</span>
          </div>
        `;
      } else {
        const boxCls = m.pnl > 0.005 ? 'is-up' : (m.pnl < -0.005 ? 'is-down' : '');
        const txtCls = pnlClass(m.pnl);
        const valStr = this.fmtCellVal(m.pnl, m.pnl_pct, false);
        monthsHtml += `
          <div class="cal-month-box clickable ${boxCls}" data-jump-month="${m.key}" title="点击查看 ${m.key} 每日明细">
            <span class="cal-month-name">${m.month_num}月</span>
            <span class="cal-month-val ${txtCls}">${valStr}</span>
          </div>
        `;
      }
    });

    let yearsStripHtml = '';
    if (yrs.length > 1) {
      yearsStripHtml = `<div class="cal-years-strip">` +
        yrs.map(y => {
          const yVal = (masked || this.metricMode === 'pct') ? fmtPct(y.pnl_pct, true) : fmtMoney(y.pnl, true);
          const cls = y.year === this.activeYearKey ? 'cal-year-chip active' : 'cal-year-chip';
          return `<button type="button" class="${cls}" data-pick-year="${y.year}">${y.year} (${yVal})</button>`;
        }).join('') +
        `</div>`;
    }

    this.mount.innerHTML = `
      <div class="cal-nav-bar">
        <div class="cal-pager">
          <button type="button" class="cal-nav-btn" id="calPrevYearBtn" ${yIdx <= 0 ? 'disabled' : ''} title="上一年">◀</button>
          <span class="cal-period-title">${yObj.year}年</span>
          <button type="button" class="cal-nav-btn" id="calNextYearBtn" ${yIdx >= yrs.length - 1 ? 'disabled' : ''} title="下一年">▶</button>
        </div>
        <div class="cal-summary-text">
          全年累计：<span class="${sumCls}">${sumMain}</span>
        </div>
      </div>
      <div class="cal-months-grid">${monthsHtml}</div>
      ${yearsStripHtml}
    `;

    document.getElementById('calPrevYearBtn').addEventListener('click', () => {
      if (yIdx > 0) {
        this.activeYearKey = yrs[yIdx - 1].year;
        this.render();
      }
    });
    document.getElementById('calNextYearBtn').addEventListener('click', () => {
      if (yIdx < yrs.length - 1) {
        this.activeYearKey = yrs[yIdx + 1].year;
        this.render();
      }
    });

    this.mount.querySelectorAll('[data-jump-month]').forEach(el => {
      el.addEventListener('click', () => {
        this.activeMonthKey = el.getAttribute('data-jump-month');
        this.viewKind = 'month';
        if (this.onJumpToMonthView) this.onJumpToMonthView();
        this.render();
      });
    });

    this.mount.querySelectorAll('[data-pick-year]').forEach(btn => {
      btn.addEventListener('click', () => {
        this.activeYearKey = btn.getAttribute('data-pick-year');
        this.render();
      });
    });
  }
}
