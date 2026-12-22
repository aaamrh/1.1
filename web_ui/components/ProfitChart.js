import { fmtExactMoney, fmtPct, isDarkMode, isPrivacyHidden, pnlClass } from '../utils/format.js';
import { ProfitCalendar } from './ProfitCalendar.js';

const COLOR_ABOVE = '#E5483B';  // 高于投入本金：暖朱红
const COLOR_BELOW = '#219B67';  // 低于投入本金：翡翠绿
const COLOR_HS300 = '#7356DF';  // 同期沪深300对比曲线：柔和紫罗兰

export class ProfitChart {
  constructor({ mount }) {
    this.mount = mount;
    this.displayTab = 'curve';   // 'curve' (走势曲线) | 'calendar' (盈亏日历)
    this.periodMode = 'daily';   // 曲线模式: 'daily' | 'monthly' | 'yearly'
    this.calScope = 'month';     // 日历模式: 'month' (月历每日) | 'year' (年历每年)
    this.sourceMode = 'account'; // 'account' | 'benchmark12y'
    this.metricMode = 'amount';  // 'amount' | 'pct'
    this.showHs300 = false;
    this.userToggledHs300 = false;
    this.accountCurve = null;
    this.benchmarkCurve = null;
    this.coords = [];
    this.svgW = 600;
    this.svgH = 196;
    this.renderShell();
  }

  renderShell() {
    this.mount.innerHTML = `
      <div class="win-box" id="profitChartWin" style="margin-bottom:0;">
        <div class="win-bar">
          <div style="display:flex; align-items:center; gap:8px;">
            <div class="win-dots">
              <span class="win-dot dot-r"></span>
              <span class="win-dot dot-y"></span>
              <span class="win-dot dot-g"></span>
            </div>
            <div class="seg-group" id="displayTabGroup">
              <button type="button" class="seg-btn active" data-dtab="curve">收益曲线</button>
              <button type="button" class="seg-btn" data-dtab="calendar">盈亏日历</button>
            </div>
          </div>
          <div class="chart-toolbar">
            <div class="seg-group" id="chartPeriodGroup">
              <button type="button" class="seg-btn active" data-period="daily">日</button>
              <button type="button" class="seg-btn" data-period="monthly">月</button>
              <button type="button" class="seg-btn" data-period="yearly">年</button>
            </div>
            <div class="seg-group" id="calScopeGroup" style="display:none;">
              <button type="button" class="seg-btn active" data-cscope="month">月历</button>
              <button type="button" class="seg-btn" data-cscope="year">年历</button>
            </div>
            <div class="seg-group" id="chartSourceGroup">
              <button type="button" class="seg-btn active" data-src="account">我的账户</button>
              <button type="button" class="seg-btn" data-src="benchmark12y">12年基准</button>
            </div>
            <div class="seg-group" id="chartMetricGroup">
              <button type="button" class="seg-btn active" data-metric="amount">金额</button>
              <button type="button" class="seg-btn" data-metric="pct">收益率</button>
            </div>
          </div>
        </div>

        <div class="win-body" id="curveViewBody" style="padding:12px 16px 14px;">
          <div class="chart-summary-row">
            <div class="chart-legend">
              <span class="legend-item"><span class="legend-swatch" style="background:${COLOR_ABOVE};"></span>高于本金</span>
              <span class="legend-item"><span class="legend-swatch" style="background:${COLOR_BELOW};"></span>低于本金</span>
              <label class="hs300-check-label" title="以份额净值收益率对比同期沪深300涨跌幅">
                <input type="checkbox" id="toggleHs300Chk">
                <span>对比沪深300</span>
              </label>
            </div>
            <div class="chart-headline-metric" id="chartLatestHeadline">--</div>
          </div>
          <div class="chart-stage" id="chartStage">
            <svg id="profitSvg" viewBox="0 0 600 196" preserveAspectRatio="none"></svg>
            <div class="chart-tooltip" id="chartTooltip"></div>
          </div>
        </div>

        <div class="win-body tab-pane-anim" id="calendarViewBody" style="display:none; padding:12px 16px 14px;"></div>
      </div>
    `;

    this.calendar = new ProfitCalendar({
      mount: document.getElementById('calendarViewBody'),
    });
    this.calendar.onJumpToMonthView = () => {
      this.calScope = 'month';
      document.querySelectorAll('#calScopeGroup .seg-btn').forEach(b => {
        b.classList.toggle('active', b.getAttribute('data-cscope') === 'month');
      });
    };

    document.getElementById('displayTabGroup').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-dtab]');
      if (!btn) return;
      this.displayTab = btn.getAttribute('data-dtab');
      document.querySelectorAll('#displayTabGroup .seg-btn').forEach(b => {
        b.classList.toggle('active', b === btn);
      });
      const isCal = this.displayTab === 'calendar';
      document.getElementById('curveViewBody').style.display = isCal ? 'none' : 'block';
      document.getElementById('calendarViewBody').style.display = isCal ? 'block' : 'none';
      document.getElementById('chartPeriodGroup').style.display = isCal ? 'none' : 'inline-flex';
      document.getElementById('calScopeGroup').style.display = isCal ? 'inline-flex' : 'none';
      this.refreshActiveView();
    });

    document.getElementById('calScopeGroup').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-cscope]');
      if (!btn) return;
      this.calScope = btn.getAttribute('data-cscope');
      document.querySelectorAll('#calScopeGroup .seg-btn').forEach(b => {
        b.classList.toggle('active', b === btn);
      });
      this.calendar.setMode({ viewKind: this.calScope, metricMode: this.metricMode });
    });

    document.getElementById('chartPeriodGroup').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-period]');
      if (!btn) return;
      this.periodMode = btn.getAttribute('data-period');
      document.querySelectorAll('#chartPeriodGroup .seg-btn').forEach(b => {
        b.classList.toggle('active', b === btn);
      });
      this.draw();
    });

    document.getElementById('chartSourceGroup').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-src]');
      if (!btn) return;
      this.sourceMode = btn.getAttribute('data-src');
      document.querySelectorAll('#chartSourceGroup .seg-btn').forEach(b => {
        b.classList.toggle('active', b === btn);
      });
      if (!this.userToggledHs300 && this.effectiveMetricMode() === 'pct') {
        this.showHs300 = true;
      }
      this.syncHs300Ui();
      this.refreshActiveView();
    });

    document.getElementById('chartMetricGroup').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-metric]');
      if (!btn || btn.disabled) return;
      if (isPrivacyHidden() && btn.getAttribute('data-metric') === 'amount') return;
      this.metricMode = btn.getAttribute('data-metric');
      // 金额模式下绝不叠加沪深300曲线，对比指数严格限定于收益率视图
      if (this.metricMode === 'amount') {
        this.showHs300 = false;
      } else if (!this.userToggledHs300) {
        this.showHs300 = true;
      }
      this.syncMetricButtonsUi();
      this.syncHs300Ui();
      this.refreshActiveView();
    });

    document.getElementById('toggleHs300Chk').addEventListener('change', ev => {
      this.userToggledHs300 = true;
      this.showHs300 = ev.target.checked;
      // 勾选对比沪深300时自动切至份额净值收益率视图，不对比金额
      if (this.showHs300 && this.metricMode !== 'pct') {
        this.metricMode = 'pct';
      }
      this.syncMetricButtonsUi();
      this.refreshActiveView();
    });

    const stage = document.getElementById('chartStage');
    stage.addEventListener('mousemove', ev => this.handleHover(ev));
    stage.addEventListener('mouseleave', () => this.hideHover());
  }

  effectiveMetricMode() {
    return isPrivacyHidden() ? 'pct' : this.metricMode;
  }

  syncMetricButtonsUi() {
    const masked = isPrivacyHidden();
    const eff = this.effectiveMetricMode();
    document.querySelectorAll('#chartMetricGroup .seg-btn').forEach(b => {
      const m = b.getAttribute('data-metric');
      if (m === 'amount') {
        b.disabled = masked;
        b.title = masked ? '隐藏金额模式下仅展示收益率' : '';
      }
      b.classList.toggle('active', m === eff);
    });
  }

  shouldDrawHs300() {
    return this.showHs300 && this.effectiveMetricMode() === 'pct';
  }

  syncHs300Ui() {
    const chk = document.getElementById('toggleHs300Chk');
    if (chk) chk.checked = this.shouldDrawHs300();
  }

  refreshActiveView() {
    this.syncMetricButtonsUi();
    const effMetric = this.effectiveMetricMode();
    const srcObj = this.sourceMode === 'benchmark12y' ? this.benchmarkCurve : this.accountCurve;
    if (this.displayTab === 'calendar') {
      this.calendar.metricMode = effMetric;
      this.calendar.viewKind = this.calScope;
      this.calendar.setData(srcObj ? srcObj.calendar : null);
    } else {
      this.draw();
    }
  }

  update(accountCurve, benchmarkCurve) {
    this.accountCurve = accountCurve;
    if (benchmarkCurve) {
      this.benchmarkCurve = benchmarkCurve;
    }
    this.syncHs300Ui();
    this.refreshActiveView();
  }

  getActivePoints() {
    const srcObj = this.sourceMode === 'benchmark12y' ? this.benchmarkCurve : this.accountCurve;
    if (!srcObj) return [];
    if (srcObj.series && srcObj.series[this.periodMode]) {
      return srcObj.series[this.periodMode];
    }
    return srcObj.points || [];
  }

  draw() {
    const svg = document.getElementById('profitSvg');
    const headline = document.getElementById('chartLatestHeadline');
    const pts = this.getActivePoints();

    if (!pts || pts.length === 0) {
      headline.textContent = '尚无日度记录';
      svg.innerHTML = `
        <text x="300" y="102" text-anchor="middle" fill="#625D56" font-size="13" font-weight="800">
          确认建仓后自动按【日 / 月 / 年】生成本金分界红绿收益曲线
        </text>
      `;
      this.coords = [];
      return;
    }

    const lastPt = pts[pts.length - 1];
    const masked = isPrivacyHidden();
    const isAmt = this.effectiveMetricMode() === 'amount';
    const drawHs = this.shouldDrawHs300();
    const cls = pnlClass(lastPt.pnl_pct);
    headline.className = 'chart-headline-metric ' + (isAmt ? pnlClass(lastPt.pnl) : cls);
    if (drawHs) {
      const hsLastPct = lastPt.hs300_pnl_pct || 0;
      headline.innerHTML = `<span class="${cls}">净值收益率 ${fmtPct(lastPt.pnl_pct, true)}</span> <span style="color:${COLOR_HS300}; font-weight:800; margin-left:6px;">沪深300 ${fmtPct(hsLastPct, true)}</span>`;
    } else if (masked) {
      headline.textContent = fmtPct(lastPt.pnl_pct, true);
    } else {
      headline.textContent = isAmt
        ? `${fmtExactMoney(lastPt.pnl, true)} (${fmtPct(lastPt.pnl_pct, true)})`
        : `${fmtPct(lastPt.pnl_pct, true)} (${fmtExactMoney(lastPt.pnl, true)})`;
    }

    const W = this.svgW;
    const H = this.svgH;
    const padL = 64;
    const padR = 16;
    const padT = 14;
    const padB = 26;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const mainVals = pts.map(p => (isAmt ? p.pnl : p.pnl_pct * 100));
    const hsVals = pts.map(p => (p.hs300_pnl_pct || 0) * 100);
    const allVals = drawHs ? [...mainVals, ...hsVals] : mainVals;

    let minV = Math.min(0, ...allVals);
    let maxV = Math.max(0, ...allVals);
    if (Math.abs(maxV - minV) < 1e-6) {
      maxV += isAmt ? 10 : 1;
      minV -= isAmt ? 10 : 1;
    } else {
      const span = maxV - minV;
      maxV += span * 0.16;
      minV -= span * 0.16;
    }

    const xOf = i => (pts.length === 1 ? padL + plotW / 2 : padL + (i / (pts.length - 1)) * plotW);
    const yOf = v => padT + ((maxV - v) / (maxV - minV)) * plotH;
    const zeroY = Math.min(padT + plotH, Math.max(padT, yOf(0)));

    this.coords = pts.map((p, i) => {
      const v = mainVals[i];
      const hv = hsVals[i];
      return { x: xOf(i), y: yOf(v), hy: yOf(hv), raw: p, val: v, hval: hv };
    });

    let gridHtml = '';
    const dark = isDarkMode();
    const gridStroke = dark ? '#2B3140' : '#EAE4DA';
    const axisFill = dark ? '#9B958C' : '#625D56';
    const zeroStroke = dark ? '#9B958C' : '#1A1A1A';
    const dotBgFill = dark ? '#1C2029' : '#FFFFFF';
    const dotBorderStroke = dark ? '#ECE7DF' : '#1A1A1A';

    const ticks = 4;
    for (let k = 0; k <= ticks; k++) {
      const tv = minV + ((maxV - minV) * (ticks - k)) / ticks;
      const ty = yOf(tv);
      const label = isAmt
        ? (Math.abs(tv) >= 100 ? `${tv >= 0 ? '+' : ''}¥${Math.round(tv).toLocaleString()}` : `${tv > 0.04 ? '+' : ''}¥${tv.toFixed(1)}`)
        : `${tv > 0.004 ? '+' : ''}${tv.toFixed(2)}%`;
      gridHtml += `
        <line x1="${padL}" y1="${ty.toFixed(1)}" x2="${W - padR}" y2="${ty.toFixed(1)}" stroke="${gridStroke}" stroke-width="1"/>
        <text x="${padL - 7}" y="${(ty + 4).toFixed(1)}" text-anchor="end" fill="${axisFill}" font-size="10.5" font-weight="700">${label}</text>
      `;
    }

    gridHtml += `
      <line x1="${padL}" y1="${zeroY.toFixed(1)}" x2="${W - padR}" y2="${zeroY.toFixed(1)}" stroke="${zeroStroke}" stroke-width="1.3" stroke-dasharray="4 3" opacity="0.55"/>
    `;

    let xLabelsHtml = '';
    const maxLabels = 5;
    const step = Math.max(1, Math.ceil((pts.length - 1) / (maxLabels - 1)));
    const chosenIdx = new Set();
    for (let i = 0; i < pts.length; i += step) chosenIdx.add(i);
    chosenIdx.add(pts.length - 1);

    Array.from(chosenIdx).sort((a, b) => a - b).forEach((idx, pos, arr) => {
      if (pos > 0 && idx === pts.length - 1) {
        const prevIdx = arr[pos - 1];
        if (Math.abs(xOf(idx) - xOf(prevIdx)) < 54 && arr.length > 2) {
          return;
        }
      }
      const cx = xOf(idx);
      const anchor = idx === 0 ? 'start' : (idx === pts.length - 1 ? 'end' : 'middle');
      xLabelsHtml += `
        <text x="${cx.toFixed(1)}" y="${H - 6}" text-anchor="${anchor}" fill="${axisFill}" font-size="10.5" font-weight="700">${pts[idx].short_label}</text>
      `;
    });

    const linePts = this.coords.map(c => `${c.x.toFixed(2)},${c.y.toFixed(2)}`).join(' ');
    const firstC = this.coords[0];
    const lastC = this.coords[this.coords.length - 1];
    const areaPath = `M ${firstC.x.toFixed(2)} ${zeroY.toFixed(2)} L ` +
      this.coords.map(c => `${c.x.toFixed(2)} ${c.y.toFixed(2)}`).join(' L ') +
      ` L ${lastC.x.toFixed(2)} ${zeroY.toFixed(2)} Z`;

    let hs300LayerHtml = '';
    if (drawHs) {
      const hsPts = this.coords.map(c => `${c.x.toFixed(2)},${c.hy.toFixed(2)}`).join(' ');
      const hsCircles = this.coords.length <= 18
        ? this.coords.map(c => `<circle cx="${c.x.toFixed(2)}" cy="${c.hy.toFixed(2)}" r="2.8" fill="${dotBgFill}" stroke="${COLOR_HS300}" stroke-width="1.6"/>`).join('')
        : `<circle cx="${lastC.x.toFixed(2)}" cy="${lastC.hy.toFixed(2)}" r="3.4" fill="${COLOR_HS300}"/>`;
      hs300LayerHtml = `
        <polyline points="${hsPts}" fill="none" stroke="${COLOR_HS300}" stroke-width="1.9" stroke-dasharray="5 3.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.9"/>
        ${hsCircles}
      `;
    }

    let dotsHtml = '';
    if (this.coords.length <= 18) {
      this.coords.forEach(c => {
        const dotColor = c.raw.pnl >= -0.0001 ? COLOR_ABOVE : COLOR_BELOW;
        dotsHtml += `<circle cx="${c.x.toFixed(2)}" cy="${c.y.toFixed(2)}" r="3.5" fill="${dotBgFill}" stroke="${dotColor}" stroke-width="2.1"/>`;
      });
    } else {
      const endColor = lastC.raw.pnl >= -0.0001 ? COLOR_ABOVE : COLOR_BELOW;
      dotsHtml = `<circle cx="${lastC.x.toFixed(2)}" cy="${lastC.y.toFixed(2)}" r="4" fill="${endColor}" stroke="${dotBorderStroke}" stroke-width="1.4"/>`;
    }

    svg.innerHTML = `
      <defs>
        <clipPath id="clipAboveBase">
          <rect x="0" y="0" width="${W}" height="${zeroY.toFixed(2)}"/>
        </clipPath>
        <clipPath id="clipBelowBase">
          <rect x="0" y="${zeroY.toFixed(2)}" width="${W}" height="${(H - zeroY).toFixed(2)}"/>
        </clipPath>
        <linearGradient id="gradAboveRed" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${COLOR_ABOVE}" stop-opacity="0.24"/>
          <stop offset="100%" stop-color="${COLOR_ABOVE}" stop-opacity="0.02"/>
        </linearGradient>
        <linearGradient id="gradBelowGreen" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${COLOR_BELOW}" stop-opacity="0.02"/>
          <stop offset="100%" stop-color="${COLOR_BELOW}" stop-opacity="0.24"/>
        </linearGradient>
      </defs>
      ${gridHtml}
      ${xLabelsHtml}
      ${hs300LayerHtml}
      <g clip-path="url(#clipAboveBase)">
        <path d="${areaPath}" fill="url(#gradAboveRed)"/>
        <polyline points="${linePts}" fill="none" stroke="${COLOR_ABOVE}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
      </g>
      <g clip-path="url(#clipBelowBase)">
        <path d="${areaPath}" fill="url(#gradBelowGreen)"/>
        <polyline points="${linePts}" fill="none" stroke="${COLOR_BELOW}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
      </g>
      ${dotsHtml}
      <line id="chartHoverLine" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="${zeroStroke}" stroke-width="1.2" stroke-dasharray="3 3" visibility="hidden"/>
      <circle id="chartHoverHsDot" cx="0" cy="0" r="4.2" fill="${COLOR_HS300}" stroke="${dotBgFill}" stroke-width="1.5" visibility="hidden"/>
      <circle id="chartHoverDot" cx="0" cy="0" r="5" fill="${COLOR_ABOVE}" stroke="${dotBorderStroke}" stroke-width="1.6" visibility="hidden"/>
    `;
  }

  handleHover(ev) {
    if (this.displayTab !== 'curve' || !this.coords || this.coords.length === 0) return;
    const stage = document.getElementById('chartStage');
    const rect = stage.getBoundingClientRect();
    const relX = ((ev.clientX - rect.left) / rect.width) * this.svgW;

    let nearest = this.coords[0];
    let bestDist = Math.abs(relX - nearest.x);
    for (let i = 1; i < this.coords.length; i++) {
      const d = Math.abs(relX - this.coords[i].x);
      if (d < bestDist) {
        bestDist = d;
        nearest = this.coords[i];
      }
    }

    const p = nearest.raw;
    const dotFill = p.pnl >= -0.0001 ? COLOR_ABOVE : COLOR_BELOW;
    const hLine = document.getElementById('chartHoverLine');
    const hDot = document.getElementById('chartHoverDot');
    const hsDot = document.getElementById('chartHoverHsDot');
    if (hLine && hDot) {
      hLine.setAttribute('x1', nearest.x.toFixed(1));
      hLine.setAttribute('x2', nearest.x.toFixed(1));
      hLine.setAttribute('visibility', 'visible');
      hDot.setAttribute('cx', nearest.x.toFixed(1));
      hDot.setAttribute('cy', nearest.y.toFixed(1));
      hDot.setAttribute('fill', dotFill);
      hDot.setAttribute('visibility', 'visible');
    }
    const drawHs = this.shouldDrawHs300();
    if (hsDot) {
      if (drawHs) {
        hsDot.setAttribute('cx', nearest.x.toFixed(1));
        hsDot.setAttribute('cy', nearest.hy.toFixed(1));
        hsDot.setAttribute('visibility', 'visible');
      } else {
        hsDot.setAttribute('visibility', 'hidden');
      }
    }

    const masked = isPrivacyHidden();
    const isAmt = this.effectiveMetricMode() === 'amount';
    const cls = pnlClass(isAmt ? p.pnl : p.pnl_pct);
    const hsPct = p.hs300_pnl_pct || 0;
    const excessPct = p.pnl_pct - hsPct;
    const hsRowsHtml = drawHs
      ? `
        <div class="chart-tt-row"><span style="color:${COLOR_HS300};">同期沪深300</span><strong class="${pnlClass(hsPct)}">${fmtPct(hsPct, true)}</strong></div>
        <div class="chart-tt-row"><span>超额收益率</span><strong class="${pnlClass(excessPct)}">${fmtPct(excessPct, true)}</strong></div>
      `
      : '';

    const pnlRowHtml = (masked || !isAmt)
      ? `<div class="chart-tt-row"><span>净值收益率</span><strong class="${pnlClass(p.pnl_pct)}">${fmtPct(p.pnl_pct, true)}</strong></div>` +
        (!masked ? `<div class="chart-tt-row"><span>累计净盈亏</span><span class="${pnlClass(p.pnl)}">${fmtExactMoney(p.pnl, true)}</span></div>` : '')
      : `<div class="chart-tt-row"><span>累计净盈亏</span><strong class="${cls}">${fmtExactMoney(p.pnl, true)} (${fmtPct(p.pnl_pct, true)})</strong></div>`;

    const tt = document.getElementById('chartTooltip');
    tt.innerHTML = `
      <div class="chart-tt-date">${p.date}</div>
      <div class="chart-tt-row"><span>账户总资产</span><strong>${fmtExactMoney(p.total_assets)}</strong></div>
      <div class="chart-tt-row"><span>投入净本金</span><span>${fmtExactMoney(p.net_invested)}</span></div>
      ${pnlRowHtml}
      ${hsRowsHtml}
    `;
    tt.classList.add('show');

    const pxX = (nearest.x / this.svgW) * rect.width;
    const ttWidth = tt.offsetWidth || 225;
    const leftPos = pxX + ttWidth + 24 > rect.width
      ? Math.max(6, pxX - ttWidth - 12)
      : Math.max(6, pxX + 12);
    tt.style.left = `${leftPos}px`;
  }

  hideHover() {
    const hLine = document.getElementById('chartHoverLine');
    const hDot = document.getElementById('chartHoverDot');
    const hsDot = document.getElementById('chartHoverHsDot');
    if (hLine) hLine.setAttribute('visibility', 'hidden');
    if (hDot) hDot.setAttribute('visibility', 'hidden');
    if (hsDot) hsDot.setAttribute('visibility', 'hidden');
    const tt = document.getElementById('chartTooltip');
    if (tt) tt.classList.remove('show');
  }
}
