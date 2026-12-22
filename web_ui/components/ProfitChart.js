import { fmtExactMoney, fmtPct, pnlClass } from '../utils/format.js';

export class ProfitChart {
  constructor({ mount }) {
    this.mount = mount;
    this.sourceMode = 'account'; // 'account' | 'benchmark12y'
    this.metricMode = 'amount';  // 'amount' | 'pct'
    this.accountCurve = null;
    this.benchmarkCurve = null;
    this.coords = [];
    this.renderShell();
  }

  renderShell() {
    this.mount.innerHTML = `
      <div class="win-box" id="profitChartWin">
        <div class="win-bar">
          <div class="win-dots">
            <span class="win-dot dot-r"></span>
            <span class="win-dot dot-y"></span>
            <span class="win-dot dot-g"></span>
          </div>
          <span class="win-title">账户真实净收益走势曲线</span>
          <div class="chart-toolbar">
            <div class="seg-group" id="chartSourceGroup">
              <button type="button" class="seg-btn active" data-src="account">我的账户收益</button>
              <button type="button" class="seg-btn" data-src="benchmark12y">策略近12年复利基准</button>
            </div>
            <div class="seg-group" id="chartMetricGroup">
              <button type="button" class="seg-btn active" data-metric="amount">净收益额 (元)</button>
              <button type="button" class="seg-btn" data-metric="pct">累计收益率 (%)</button>
            </div>
          </div>
        </div>
        <div class="win-body" style="padding:14px 20px 16px;">
          <div class="chart-summary-row">
            <div class="chart-formula-hint" id="chartExplainText">
              核算口径：每日净收益 = 当日总资产(各ETF市值 + 剩余现金) − 累计投入总本金（手续费已反映在剩余现金中，修改单只成本价或新充本金均不会扭曲总收益）
            </div>
            <div class="chart-headline-metric" id="chartLatestHeadline">--</div>
          </div>
          <div class="chart-stage" id="chartStage">
            <svg id="profitSvg" viewBox="0 0 1060 220" preserveAspectRatio="none"></svg>
            <div class="chart-tooltip" id="chartTooltip"></div>
          </div>
        </div>
      </div>
    `;

    document.getElementById('chartSourceGroup').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-src]');
      if (!btn) return;
      this.sourceMode = btn.getAttribute('data-src');
      document.querySelectorAll('#chartSourceGroup .seg-btn').forEach(b => {
        b.classList.toggle('active', b === btn);
      });
      this.draw();
    });

    document.getElementById('chartMetricGroup').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-metric]');
      if (!btn) return;
      this.metricMode = btn.getAttribute('data-metric');
      document.querySelectorAll('#chartMetricGroup .seg-btn').forEach(b => {
        b.classList.toggle('active', b === btn);
      });
      this.draw();
    });

    const stage = document.getElementById('chartStage');
    stage.addEventListener('mousemove', ev => this.handleHover(ev));
    stage.addEventListener('mouseleave', () => this.hideHover());
  }

  update(accountCurve, benchmarkCurve) {
    this.accountCurve = accountCurve;
    if (benchmarkCurve) {
      this.benchmarkCurve = benchmarkCurve;
    }
    this.draw();
  }

  getActivePoints() {
    if (this.sourceMode === 'benchmark12y') {
      return (this.benchmarkCurve && this.benchmarkCurve.points) ? this.benchmarkCurve.points : [];
    }
    return (this.accountCurve && this.accountCurve.points) ? this.accountCurve.points : [];
  }

  draw() {
    const svg = document.getElementById('profitSvg');
    const explain = document.getElementById('chartExplainText');
    const headline = document.getElementById('chartLatestHeadline');
    const pts = this.getActivePoints();

    if (this.sourceMode === 'account') {
      explain.textContent =
        '核算口径：每日净收益 = 当日总资产(各ETF市值 + 剩余现金) − 累计投入总本金（手续费已自动扣减在现金内，改成本单价或加仓本金不失真）';
    } else {
      const baseCap = (this.benchmarkCurve && this.benchmarkCurve.base_capital) || 10000;
      explain.textContent =
        `策略历史基准：按当前本金规模 ¥${Math.round(baseCap).toLocaleString()} 自 2015-01 起模拟 v1.0 策略月度复利轨迹（已扣除双边交易成本）`;
    }

    if (!pts || pts.length === 0) {
      headline.textContent = '尚无持仓数据';
      svg.innerHTML = `
        <text x="530" y="112" text-anchor="middle" fill="#5C5852" font-size="14" font-weight="800">
          填入投入本金并确认首次建仓后，此处自动生成每日真实收益走势曲线（也可点击右上角查看策略近12年复利基准）
        </text>
      `;
      this.coords = [];
      return;
    }

    const lastPt = pts[pts.length - 1];
    const isAmt = this.metricMode === 'amount';
    const lastVal = isAmt ? lastPt.pnl : lastPt.pnl_pct;
    const cls = pnlClass(lastPt.pnl);
    headline.className = 'chart-headline-metric ' + cls;
    headline.textContent = isAmt
      ? `最新累计净收益：${fmtExactMoney(lastPt.pnl, true)} (${fmtPct(lastPt.pnl_pct, true)})`
      : `最新资金加权收益率：${fmtPct(lastPt.pnl_pct, true)} (${fmtExactMoney(lastPt.pnl, true)})`;

    const W = 1060;
    const H = 220;
    const padL = 72;
    const padR = 24;
    const padT = 18;
    const padB = 30;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const vals = pts.map(p => (isAmt ? p.pnl : p.pnl_pct * 100));
    let minV = Math.min(0, ...vals);
    let maxV = Math.max(0, ...vals);
    if (Math.abs(maxV - minV) < 1e-6) {
      maxV += isAmt ? 10 : 1;
      minV -= isAmt ? 10 : 1;
    } else {
      const span = maxV - minV;
      maxV += span * 0.12;
      minV -= span * 0.10;
    }

    const xOf = i => (pts.length === 1 ? padL + plotW / 2 : padL + (i / (pts.length - 1)) * plotW);
    const yOf = v => padT + ((maxV - v) / (maxV - minV)) * plotH;
    const zeroY = yOf(0);

    this.coords = pts.map((p, i) => {
      const v = isAmt ? p.pnl : p.pnl_pct * 100;
      return { x: xOf(i), y: yOf(v), raw: p, val: v };
    });

    const strokeColor = lastVal >= -0.00001
      ? (this.sourceMode === 'benchmark12y' ? '#2546F0' : '#F04E37')
      : '#1E9E63';
    const gradId = 'profitAreaGrad';

    let gridHtml = '';
    const ticks = 4;
    for (let k = 0; k <= ticks; k++) {
      const tv = minV + ((maxV - minV) * (ticks - k)) / ticks;
      const ty = yOf(tv);
      const label = isAmt
        ? (Math.abs(tv) >= 100 ? `¥${Math.round(tv).toLocaleString()}` : `¥${tv.toFixed(1)}`)
        : `${tv.toFixed(2)}%`;
      gridHtml += `
        <line x1="${padL}" y1="${ty.toFixed(1)}" x2="${W - padR}" y2="${ty.toFixed(1)}" stroke="#EAE4DA" stroke-width="1"/>
        <text x="${padL - 8}" y="${(ty + 4).toFixed(1)}" text-anchor="end" fill="#5C5852" font-size="11" font-weight="700">${label}</text>
      `;
    }

    if (minV < 0 && maxV > 0) {
      gridHtml += `
        <line x1="${padL}" y1="${zeroY.toFixed(1)}" x2="${W - padR}" y2="${zeroY.toFixed(1)}" stroke="#1A1A1A" stroke-width="1.3" stroke-dasharray="4 4" opacity="0.55"/>
      `;
    }

    let xLabelsHtml = '';
    const maxLabels = 7;
    const step = Math.max(1, Math.ceil((pts.length - 1) / (maxLabels - 1)));
    const chosenIdx = new Set();
    for (let i = 0; i < pts.length; i += step) chosenIdx.add(i);
    chosenIdx.add(pts.length - 1);

    Array.from(chosenIdx).sort((a, b) => a - b).forEach((idx, pos, arr) => {
      if (pos > 0 && idx === pts.length - 1) {
        const prevIdx = arr[pos - 1];
        if (Math.abs(xOf(idx) - xOf(prevIdx)) < 58 && arr.length > 2) {
          return;
        }
      }
      const cx = xOf(idx);
      const anchor = idx === 0 ? 'start' : (idx === pts.length - 1 ? 'end' : 'middle');
      xLabelsHtml += `
        <text x="${cx.toFixed(1)}" y="${H - 7}" text-anchor="${anchor}" fill="#5C5852" font-size="11" font-weight="700">${pts[idx].short_label}</text>
      `;
    });

    const linePts = this.coords.map(c => `${c.x.toFixed(2)},${c.y.toFixed(2)}`).join(' ');
    const firstC = this.coords[0];
    const lastC = this.coords[this.coords.length - 1];
    const baseLineY = Math.min(padT + plotH, Math.max(padT, zeroY));
    const areaPath = `M ${firstC.x.toFixed(2)} ${baseLineY.toFixed(2)} L ` +
      this.coords.map(c => `${c.x.toFixed(2)} ${c.y.toFixed(2)}`).join(' L ') +
      ` L ${lastC.x.toFixed(2)} ${baseLineY.toFixed(2)} Z`;

    let dotsHtml = '';
    if (this.coords.length <= 24) {
      this.coords.forEach(c => {
        dotsHtml += `<circle cx="${c.x.toFixed(2)}" cy="${c.y.toFixed(2)}" r="3.6" fill="#FFFFFF" stroke="${strokeColor}" stroke-width="2.2"/>`;
      });
    } else {
      dotsHtml = `<circle cx="${lastC.x.toFixed(2)}" cy="${lastC.y.toFixed(2)}" r="4.2" fill="${strokeColor}" stroke="#1A1A1A" stroke-width="1.6"/>`;
    }

    svg.innerHTML = `
      <defs>
        <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${strokeColor}" stop-opacity="0.24"/>
          <stop offset="100%" stop-color="${strokeColor}" stop-opacity="0.02"/>
        </linearGradient>
      </defs>
      ${gridHtml}
      ${xLabelsHtml}
      <path d="${areaPath}" fill="url(#${gradId})"/>
      <polyline points="${linePts}" fill="none" stroke="${strokeColor}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
      ${dotsHtml}
      <line id="chartHoverLine" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#1A1A1A" stroke-width="1.4" stroke-dasharray="3 3" visibility="hidden"/>
      <circle id="chartHoverDot" cx="0" cy="0" r="5.5" fill="${strokeColor}" stroke="#1A1A1A" stroke-width="2" visibility="hidden"/>
    `;
  }

  handleHover(ev) {
    if (!this.coords || this.coords.length === 0) return;
    const stage = document.getElementById('chartStage');
    const rect = stage.getBoundingClientRect();
    const relX = ((ev.clientX - rect.left) / rect.width) * 1060;

    let nearest = this.coords[0];
    let bestDist = Math.abs(relX - nearest.x);
    for (let i = 1; i < this.coords.length; i++) {
      const d = Math.abs(relX - this.coords[i].x);
      if (d < bestDist) {
        bestDist = d;
        nearest = this.coords[i];
      }
    }

    const hLine = document.getElementById('chartHoverLine');
    const hDot = document.getElementById('chartHoverDot');
    if (hLine && hDot) {
      hLine.setAttribute('x1', nearest.x.toFixed(1));
      hLine.setAttribute('x2', nearest.x.toFixed(1));
      hLine.setAttribute('visibility', 'visible');
      hDot.setAttribute('cx', nearest.x.toFixed(1));
      hDot.setAttribute('cy', nearest.y.toFixed(1));
      hDot.setAttribute('visibility', 'visible');
    }

    const p = nearest.raw;
    const cls = pnlClass(p.pnl);
    const tt = document.getElementById('chartTooltip');
    tt.innerHTML = `
      <div class="chart-tt-date">${p.date} · ${p.note}</div>
      <div class="chart-tt-row"><span>账户总资产</span><strong>${fmtExactMoney(p.total_assets)}</strong></div>
      <div class="chart-tt-row"><span>累计投入本金</span><span>${fmtExactMoney(p.net_invested)}</span></div>
      <div class="chart-tt-row"><span>累计净收益</span><strong class="${cls}">${fmtExactMoney(p.pnl, true)}</strong></div>
      <div class="chart-tt-row"><span>累计收益率</span><strong class="${cls}">${fmtPct(p.pnl_pct, true)}</strong></div>
    `;
    tt.classList.add('show');

    const pxX = (nearest.x / 1060) * rect.width;
    const ttWidth = tt.offsetWidth || 220;
    const leftPos = pxX + ttWidth + 28 > rect.width
      ? Math.max(8, pxX - ttWidth - 14)
      : Math.max(8, pxX + 14);
    tt.style.left = `${leftPos}px`;
  }

  hideHover() {
    const hLine = document.getElementById('chartHoverLine');
    const hDot = document.getElementById('chartHoverDot');
    if (hLine) hLine.setAttribute('visibility', 'hidden');
    if (hDot) hDot.setAttribute('visibility', 'hidden');
    const tt = document.getElementById('chartTooltip');
    if (tt) tt.classList.remove('show');
  }
}
