import { isDarkMode } from '../utils/format.js';

export class PullLamp {
  constructor({ mount, onToggleTheme }) {
    this.mount = mount;
    this.onToggleTheme = onToggleTheme;
    this.isPulling = false;
    this.render();
    this.bindEvents();
    this.syncThemeState();
  }

  render() {
    // 从视口顶边垂挂的老式拉绳吊灯：复古锥形灯罩 + 发光灯泡 + 可向下拉拽回弹的拉绳与木珠
    this.mount.innerHTML = `
      <button type="button" class="pull-lamp-btn" id="globalLampBtn" aria-label="拉绳切换开灯或关灯模式">
        <svg class="pull-lamp-svg" viewBox="0 0 46 68" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <!-- 顶部吸顶盘与吊线 -->
          <path d="M 16 1 H 30" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/>
          <line x1="23" y1="1" x2="23" y2="11" stroke="currentColor" stroke-width="2"/>

          <!-- 开灯时的柔和暖黄灯光扩散光晕 -->
          <circle class="lamp-glow-halo" cx="23" cy="27" r="14"/>

          <!-- 复古金属灯头座 -->
          <rect class="lamp-socket" x="19" y="10" width="8" height="5" rx="1.8"/>

          <!-- 右侧垂下的老式开关拉绳与拉珠（点击时向下拉拽再弹簧回弹） -->
          <g class="lamp-cord-group" id="lampCordGroup">
            <line class="lamp-cord-line" x1="33" y1="22" x2="33" y2="48"/>
            <circle class="lamp-cord-knot" cx="33" cy="37" r="1.3"/>
            <path class="lamp-cord-bead"
              d="M 30.2 50.5 C 30.2 47.6, 35.8 47.6, 35.8 50.5 C 35.8 53.8, 34.4 55.8, 33 55.8 C 31.6 55.8, 30.2 53.8, 30.2 50.5 Z"/>
          </g>

          <!-- 灯罩下方探出的半圆老式钨丝灯泡 -->
          <circle class="lamp-bulb" cx="23" cy="26.5" r="5.4"/>
          <path class="lamp-filament" d="M 21.2 26.5 Q 23 29.2 24.8 26.5" fill="none" stroke-width="1.2" stroke-linecap="round"/>

          <!-- 老式复古梯形灯罩 -->
          <path class="lamp-shade"
            d="M 17 14.5 H 29 L 36.5 25.5 C 37.2 26.5, 36.5 27.5, 35.2 27.5 H 10.8 C 9.5 27.5, 8.8 26.5, 9.5 25.5 Z"/>
          <line class="lamp-shade-rim" x1="10.5" y1="25.2" x2="35.5" y2="25.2"/>
        </svg>
      </button>
    `;

    this.btnEl = this.mount.querySelector('#globalLampBtn');
  }

  bindEvents() {
    this.btnEl.addEventListener('click', ev => {
      ev.stopPropagation();
      if (this.isPulling) return;
      this.isPulling = true;
      this.btnEl.classList.remove('is-pulling');
      void this.btnEl.offsetWidth;
      this.btnEl.classList.add('is-pulling');

      // 拉绳拽到底部顶点时触发开灯/关灯切换
      setTimeout(() => {
        if (this.onToggleTheme) this.onToggleTheme();
      }, 115);

      setTimeout(() => {
        this.btnEl.classList.remove('is-pulling');
        this.isPulling = false;
      }, 420);
    });
  }

  syncThemeState() {
    if (!this.btnEl) return;
    const dark = isDarkMode();
    this.btnEl.classList.toggle('is-off', dark);
    this.btnEl.title = dark
      ? '当前已关灯（暗夜模式）· 点击拉绳开灯'
      : '当前已开灯（日间模式）· 点击拉绳关灯';
  }
}
