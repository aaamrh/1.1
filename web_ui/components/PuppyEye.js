import { isPrivacyHidden } from '../utils/format.js';

export class PuppyEye {
  constructor({ mount, onToggle }) {
    this.mount = mount;
    this.onToggle = onToggle;

    this.targetX = 0;
    this.targetY = 0;
    this.currX = 0;
    this.currY = 0;
    this.rafId = null;
    this.blinkTimer = null;

    this.render();
    this.bindEvents();
    this.syncMaskState(false);
    this.scheduleNextBlink();
  }

  render() {
    // 绘本风坐姿小白狗：平头顶 + 橘色倒三角折耳 + 3/4 圆鼓吻部与超大黑鼻头 + 紧挨竖条黑豆眼 + 单爪捂眼
    this.mount.innerHTML = `
      <button type="button" class="puppy-global-btn" id="globalPrivacyBtn" aria-label="切换隐藏金额与标的代码">
        <svg class="puppy-book-svg" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <!-- 绘本姜黄色/夜蓝色手绘小方格背景 -->
          <rect class="pbook-frame" x="3" y="3" width="58" height="58" rx="11"/>

          <!-- 翘起的橘棕色月牙小尾巴 -->
          <path class="pbook-tail"
            d="M 47.5 52.5 C 53.5 52.2, 57.5 47.2, 56.8 40.5 C 54.5 45.2, 51.2 48.2, 46.5 49.2 Z"/>

          <!-- 纯白坐姿身体与后腿弧线 -->
          <g class="pbook-body">
            <path d="M 25.5 34.5 L 25.0 55.2 C 25.0 56.5, 49.5 56.5, 49.5 54.2 C 50.2 47.5, 46.2 40.5, 43.2 31.8 Z"
              fill="#FFFFFF" stroke="#1A1A1A" stroke-width="2.4" stroke-linejoin="round"/>
            <!-- 后腿折叠弧线 -->
            <path d="M 38.2 55.4 C 38.0 47.2, 45.2 46.2, 47.6 51.8"
              fill="none" stroke="#1A1A1A" stroke-width="2.1" stroke-linecap="round"/>
            <!-- 左前腿站立线与脚趾短线 -->
            <path d="M 31.2 43.5 L 31.2 55.4 M 27.3 53.2 L 27.3 55.5 M 29.3 53.2 L 29.3 55.5"
              fill="none" stroke="#1A1A1A" stroke-width="1.9" stroke-linecap="round"/>
            <!-- 右前腿平时并排站立（捂眼时抬起隐藏） -->
            <g class="pbook-leg-r-rest">
              <path d="M 36.8 43.5 L 36.8 55.4 M 33.2 53.2 L 33.2 55.5 M 35.1 53.2 L 35.1 55.5"
                fill="none" stroke="#1A1A1A" stroke-width="1.9" stroke-linecap="round"/>
            </g>
          </g>

          <!-- 绘本小狗头部：平头顶 + 左侧圆鼓吻部 + 超大纯黑椭圆鼻 + 双三角折耳 + 竖豆豆眼 -->
          <g class="pbook-head-wrap" id="pupHeadWrap">
            <!-- 左后方橘色倒三角折耳 -->
            <path class="pbook-ear pbook-ear-l"
              d="M 20.5 14.8 L 12.8 16.4 L 16.6 25.8 L 21.8 19.5 Z"/>

            <!-- 平头顶与 3/4 圆鼓口鼻一体纯白头部 -->
            <g id="pupFaceGroup">
              <path d="M 19.8 14.8 Q 33.0 14.2 45.5 15.0 L 43.8 32.8 C 39.5 36.2, 31.0 37.8, 22.0 37.0 C 13.0 36.2, 10.8 25.2, 18.8 23.2 Z"
                fill="#FFFFFF" stroke="#1A1A1A" stroke-width="2.4" stroke-linejoin="round"/>

              <!-- 睁眼态：绘本标志性两颗紧挨纯黑小竖条豆豆眼（随鼠标平滑移动追视） -->
              <g class="pbook-eyes-open" id="pupEyesOpen">
                <g id="pupPupilGroup">
                  <ellipse cx="27.8" cy="20.6" rx="1.45" ry="2.55" fill="#1A1A1A"/>
                  <ellipse cx="32.4" cy="20.6" rx="1.45" ry="2.55" fill="#1A1A1A"/>
                </g>
              </g>

              <!-- 闭眼态：绘本原画同款 > < 折线眯眼 -->
              <g class="pbook-eyes-shut" id="pupEyesShut">
                <path d="M 25.8 19.2 L 28.8 20.8 L 25.8 22.4" fill="none" stroke="#1A1A1A" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>
                <path d="M 34.4 19.2 L 31.4 20.8 L 34.4 22.4" fill="none" stroke="#1A1A1A" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>
              </g>

              <!-- 超大颗纯黑椭圆鼻头与嘴角微笑小勾（带轻微视差） -->
              <g id="pupMuzzle">
                <ellipse cx="19.6" cy="29.4" rx="5.3" ry="4.4" transform="rotate(-8 19.6 29.4)" fill="#1A1A1A"/>
                <path d="M 26.8 32.5 Q 28.8 35.4 30.8 32.8" fill="none" stroke="#1A1A1A" stroke-width="2.0" stroke-linecap="round"/>
              </g>
            </g>

            <!-- 右侧前景橘色倒三角折耳 -->
            <path class="pbook-ear pbook-ear-r"
              d="M 38.6 14.9 L 49.4 15.8 L 44.8 28.6 L 38.5 20.4 Z"/>

            <!-- 单只右前爪抬起斜捂住额头豆豆眼（腿根与纯白身体自然衔接不封底线，带绘本浅粉小肉垫） -->
            <g class="pbook-paw-cover" id="pupPawCover">
              <path d="M 39.6 46.5 C 42.0 37.0, 40.8 25.6, 36.2 21.0 C 32.4 17.3, 25.0 16.6, 22.6 19.8 C 21.0 21.9, 22.3 25.5, 25.8 25.9 C 29.6 26.3, 32.8 28.6, 33.5 36.5 L 33.6 46.5"
                fill="#FFFFFF" stroke="#1A1A1A" stroke-width="2.25" stroke-linecap="round" stroke-linejoin="round"/>
              <!-- 绘本图2同款浅粉小肉垫与脚趾豆 -->
              <ellipse cx="27.8" cy="22.4" rx="2.3" ry="1.5" transform="rotate(-12 27.8 22.4)" fill="#F29C96"/>
              <circle cx="24.6" cy="20.6" r="0.85" fill="#F29C96"/>
              <circle cx="24.3" cy="22.7" r="0.85" fill="#F29C96"/>
              <circle cx="25.6" cy="24.4" r="0.8" fill="#F29C96"/>
            </g>
          </g>
        </svg>
      </button>
    `;

    this.btnEl = this.mount.querySelector('#globalPrivacyBtn');
    this.pupilGroupEl = this.mount.querySelector('#pupPupilGroup');
    this.muzzleEl = this.mount.querySelector('#pupMuzzle');
    this.faceGroupEl = this.mount.querySelector('#pupFaceGroup');
    this.eyesOpenEl = this.mount.querySelector('#pupEyesOpen');
  }

  bindEvents() {
    this.btnEl.addEventListener('click', ev => {
      ev.stopPropagation();
      if (this.onToggle) this.onToggle();
    });

    this.btnEl.addEventListener('mouseenter', () => {
      this.btnEl.classList.add('is-hovered');
    });

    this.btnEl.addEventListener('mouseleave', () => {
      this.btnEl.classList.remove('is-hovered');
    });

    window.addEventListener(
      'mousemove',
      ev => {
        if (isPrivacyHidden()) return;
        this.computeLookTarget(ev.clientX, ev.clientY);
        this.ensureLoop();
      },
      { passive: true }
    );
  }

  computeLookTarget(clientX, clientY) {
    if (!this.btnEl) return;
    const rect = this.btnEl.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;

    const cx = rect.left + rect.width * 0.48;
    const cy = rect.top + rect.height * 0.36;
    const dx = clientX - cx;
    const dy = clientY - cy;
    const dist = Math.hypot(dx, dy);

    if (dist < 1) {
      this.targetX = 0;
      this.targetY = 0;
      return;
    }

    // 额头留白区豆豆眼平滑追视范围
    const maxRx = 3.2;
    const maxRy = 2.3;
    const factor = Math.min(1, dist / 240);
    this.targetX = (dx / dist) * maxRx * factor;
    this.targetY = (dy / dist) * maxRy * factor;
  }

  ensureLoop() {
    if (this.rafId !== null || isPrivacyHidden()) return;
    let lastTs = performance.now();
    const step = now => {
      if (isPrivacyHidden()) {
        this.rafId = null;
        return;
      }
      const dt = Math.min(0.06, Math.max(0.004, (now - lastTs) / 1000));
      lastTs = now;
      const alpha = 1 - Math.pow(0.00018, dt);

      this.currX += (this.targetX - this.currX) * alpha;
      this.currY += (this.targetY - this.currY) * alpha;

      const settled =
        Math.abs(this.targetX - this.currX) < 0.01 &&
        Math.abs(this.targetY - this.currY) < 0.01;

      if (settled) {
        this.currX = this.targetX;
        this.currY = this.targetY;
      }

      this.applyGazeTransform(this.currX, this.currY);

      if (settled) {
        this.rafId = null;
      } else {
        this.rafId = requestAnimationFrame(step);
      }
    };
    this.rafId = requestAnimationFrame(step);
  }

  applyGazeTransform(gx, gy) {
    if (this.pupilGroupEl) {
      this.pupilGroupEl.setAttribute('transform', `translate(${gx.toFixed(2)} ${gy.toFixed(2)})`);
    }
    if (this.muzzleEl) {
      const mx = gx * 0.45;
      const my = gy * 0.32;
      this.muzzleEl.setAttribute('transform', `translate(${mx.toFixed(2)} ${my.toFixed(2)})`);
    }
    if (this.faceGroupEl) {
      const fx = gx * 0.24;
      const fy = gy * 0.16;
      this.faceGroupEl.setAttribute('transform', `translate(${fx.toFixed(2)} ${fy.toFixed(2)})`);
    }
  }

  scheduleNextBlink() {
    if (this.blinkTimer) clearTimeout(this.blinkTimer);
    const delay = 3400 + Math.random() * 2800;
    this.blinkTimer = setTimeout(() => {
      if (!isPrivacyHidden() && this.eyesOpenEl) {
        this.eyesOpenEl.classList.add('is-blinking');
        setTimeout(() => {
          if (this.eyesOpenEl) this.eyesOpenEl.classList.remove('is-blinking');
        }, 130);
      }
      this.scheduleNextBlink();
    }, delay);
  }

  syncMaskState(animate = true) {
    if (!this.btnEl) return;
    const masked = isPrivacyHidden();
    this.btnEl.classList.toggle('is-covering', masked);
    this.btnEl.title = masked
      ? '小狗正单爪捂眼隐藏金额与代码（点击放下爪子恢复显示）'
      : '点击让小狗单爪捂眼（隐藏全部金额与标的代码，保留收益率）';

    if (masked) {
      if (this.rafId !== null) {
        cancelAnimationFrame(this.rafId);
        this.rafId = null;
      }
      this.applyGazeTransform(0, 0);
    } else if (animate) {
      this.ensureLoop();
    }
  }
}
