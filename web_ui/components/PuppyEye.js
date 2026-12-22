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
    this.isHovered = false;

    this.render();
    this.bindEvents();
    this.syncMaskState(false);
    this.scheduleNextBlink();
  }

  render() {
    this.mount.innerHTML = `
      <button type="button" class="puppy-eye-btn" id="kpiPrivacyBtn" aria-label="切换隐藏金额与标的代码">
        <svg class="puppy-svg" viewBox="0 0 64 54" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <g class="pup-head-wrap">
            <path class="pup-ear pup-ear-l"
              d="M 19.5 15.5 C 11 14.5, 6.8 22.5, 8 33.5 C 8.6 38.5, 13.8 39.2, 16.8 35 C 18.2 31.8, 18.6 23, 20.5 18 Z"/>
            <path class="pup-ear pup-ear-r"
              d="M 44.5 15.5 C 53 14.5, 57.2 22.5, 56 33.5 C 55.4 38.5, 50.2 39.2, 47.2 35 C 45.8 31.8, 45.4 23, 43.5 18 Z"/>

            <g class="pup-face-group" id="pupFaceGroup">
              <path class="pup-face"
                d="M 17 23 C 17 11.2, 47 11.2, 47 23 C 49.6 31.2, 47.4 43.8, 32 43.8 C 16.6 43.8, 14.4 31.2, 17 23 Z"/>
              <path class="pup-forehead-patch"
                d="M 21.5 14.8 C 27 12.2, 37 12.2, 42.5 14.8 C 39.5 18.5, 35.2 17.8, 32 15.6 C 28.8 17.8, 24.5 18.5, 21.5 14.8 Z"/>

              <ellipse class="pup-brow" cx="24" cy="18.6" rx="2.1" ry="1.25"/>
              <ellipse class="pup-brow" cx="40" cy="18.6" rx="2.1" ry="1.25"/>

              <ellipse class="pup-blush" cx="18.4" cy="33.6" rx="3.4" ry="2.0"/>
              <ellipse class="pup-blush" cx="45.6" cy="33.6" rx="3.4" ry="2.0"/>

              <g class="pup-eyes-open" id="pupEyesOpen">
                <ellipse cx="24" cy="26.6" rx="5.0" ry="5.4" fill="#FFFFFF" stroke="#1A1A1A" stroke-width="2"/>
                <ellipse cx="40" cy="26.6" rx="5.0" ry="5.4" fill="#FFFFFF" stroke="#1A1A1A" stroke-width="2"/>

                <g id="pupPupilL">
                  <circle cx="24" cy="26.6" r="3.15" fill="#1A1A1A"/>
                  <circle cx="25.15" cy="25.35" r="1.15" fill="#FFFFFF"/>
                  <circle cx="22.9" cy="27.8" r="0.55" fill="#FFFFFF" opacity="0.85"/>
                </g>

                <g id="pupPupilR">
                  <circle cx="40" cy="26.6" r="3.15" fill="#1A1A1A"/>
                  <circle cx="41.15" cy="25.35" r="1.15" fill="#FFFFFF"/>
                  <circle cx="38.9" cy="27.8" r="0.55" fill="#FFFFFF" opacity="0.85"/>
                </g>
              </g>

              <g class="pup-eyes-shut" id="pupEyesShut">
                <path d="M 19.6 26.8 Q 24 30.2 28.4 26.8" fill="none" stroke="#1A1A1A" stroke-width="2.25" stroke-linecap="round"/>
                <path d="M 35.6 26.8 Q 40 30.2 44.4 26.8" fill="none" stroke="#1A1A1A" stroke-width="2.25" stroke-linecap="round"/>
              </g>

              <g class="pup-muzzle" id="pupMuzzle">
                <path class="pup-tongue" d="M 30.2 37.3 C 30.2 40.7, 33.8 40.7, 33.8 37.3 Z"/>
                <path d="M 29.2 32.3 C 29.2 30.8, 34.8 30.8, 34.8 32.3 C 34.8 34.1, 33.2 35.3, 32 35.3 C 30.8 35.3, 29.2 34.1, 29.2 32.3 Z" fill="#1A1A1A"/>
                <ellipse cx="31.2" cy="32.0" rx="1.1" ry="0.52" fill="#FFFFFF" opacity="0.78"/>
                <path d="M 27.5 36.4 Q 29.8 38.6 32 36.2 Q 34.2 38.6 36.5 36.4" fill="none" stroke="#1A1A1A" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>
              </g>
            </g>

            <!-- 单只右前爪斜向伸上来捂住眼睛（圆润山竹三趾狗爪，无直角折弯） -->
            <g class="pup-paw-cover" id="pupPawCover">
              <path class="pup-paw-arm"
                d="M 46.5 45.2 C 50.2 38.8, 48.2 30.2, 42.4 25.4 C 36.2 20.6, 26.8 19.2, 20.2 20.8 C 16.4 21.7, 14.8 25.0, 16.2 27.8 C 15.2 29.8, 17.0 32.2, 19.8 32.0 C 21.2 33.6, 24.4 33.6, 26.8 32.0 C 31.8 31.6, 36.4 33.8, 38.6 38.8 C 39.8 41.6, 42.6 45.8, 46.5 45.2 Z"/>
              <!-- 爪背浅杏色小狗毛斑 -->
              <path d="M 32.5 22.4 C 37.8 23.2, 43.0 27.2, 45.4 33.5 C 46.2 36.0, 45.4 39.2, 43.6 39.8 C 41.4 36.2, 37.6 31.0, 31.8 29.4 C 29.2 28.6, 29.6 22.0, 32.5 22.4 Z"
                fill="#E5BC92" opacity="0.72"/>
              <!-- 爪尖微翻出的粉嫩小肉垫 -->
              <ellipse cx="23.4" cy="26.8" rx="2.7" ry="1.9" transform="rotate(-14 23.4 26.8)" fill="#F5ABA4" opacity="0.9"/>
              <circle cx="19.2" cy="24.5" r="1.05" fill="#F5ABA4" opacity="0.9"/>
              <circle cx="18.6" cy="27.4" r="1.05" fill="#F5ABA4" opacity="0.9"/>
              <circle cx="20.4" cy="29.8" r="1.0" fill="#F5ABA4" opacity="0.9"/>
              <!-- 圆润脚趾分界线 -->
              <path d="M 16.3 27.7 L 19.2 27.3 M 19.8 31.8 L 21.6 29.8" stroke="#1A1A1A" stroke-width="1.5" stroke-linecap="round"/>
            </g>
          </g>

          <!-- 平时乖巧扒在窗台下沿的两只小爪尖（单爪捂眼时右爪抬起隐藏，只留左爪扒台沿） -->
          <g class="pup-paw-rest-l">
            <ellipse cx="18.2" cy="46.2" rx="5.3" ry="3.8" fill="#FFFDF8" stroke="#1A1A1A" stroke-width="2.05"/>
            <path d="M 16.5 44.1 V 47.4 M 19.9 44.1 V 47.4" stroke="#1A1A1A" stroke-width="1.45" stroke-linecap="round"/>
          </g>
          <g class="pup-paw-rest-r">
            <ellipse cx="45.8" cy="46.2" rx="5.3" ry="3.8" fill="#FFFDF8" stroke="#1A1A1A" stroke-width="2.05"/>
            <path d="M 44.1 44.1 V 47.4 M 47.5 44.1 V 47.4" stroke="#1A1A1A" stroke-width="1.45" stroke-linecap="round"/>
          </g>
        </svg>
      </button>
    `;

    this.btnEl = this.mount.querySelector('#kpiPrivacyBtn');
    this.pupilLEl = this.mount.querySelector('#pupPupilL');
    this.pupilREl = this.mount.querySelector('#pupPupilR');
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
      this.isHovered = true;
      this.btnEl.classList.add('is-hovered');
    });

    this.btnEl.addEventListener('mouseleave', () => {
      this.isHovered = false;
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

    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + rect.height * 0.48;
    const dx = clientX - cx;
    const dy = clientY - cy;
    const dist = Math.hypot(dx, dy);

    if (dist < 1) {
      this.targetX = 0;
      this.targetY = 0;
      return;
    }

    // 随距离平滑过渡，最大眼球移动半径约 2.45 SVG 单位
    const maxR = 2.45;
    const factor = Math.min(1, dist / 190);
    this.targetX = (dx / dist) * maxR * factor;
    this.targetY = (dy / dist) * (maxR * 0.9) * factor;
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
      const alpha = 1 - Math.pow(0.00015, dt);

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
    if (this.pupilLEl && this.pupilREl) {
      const pTf = `translate(${gx.toFixed(2)} ${gy.toFixed(2)})`;
      this.pupilLEl.setAttribute('transform', pTf);
      this.pupilREl.setAttribute('transform', pTf);
    }
    if (this.muzzleEl) {
      const mx = gx * 0.42;
      const my = gy * 0.32;
      this.muzzleEl.setAttribute('transform', `translate(${mx.toFixed(2)} ${my.toFixed(2)})`);
    }
    if (this.faceGroupEl) {
      const fx = gx * 0.22;
      const fy = gy * 0.16;
      this.faceGroupEl.setAttribute('transform', `translate(${fx.toFixed(2)} ${fy.toFixed(2)})`);
    }
  }

  scheduleNextBlink() {
    if (this.blinkTimer) clearTimeout(this.blinkTimer);
    const delay = 3200 + Math.random() * 2800;
    this.blinkTimer = setTimeout(() => {
      if (!isPrivacyHidden() && this.eyesOpenEl) {
        this.eyesOpenEl.classList.add('is-blinking');
        setTimeout(() => {
          if (this.eyesOpenEl) this.eyesOpenEl.classList.remove('is-blinking');
        }, 135);
      }
      this.scheduleNextBlink();
    }, delay);
  }

  syncMaskState(animate = true) {
    if (!this.btnEl) return;
    const masked = isPrivacyHidden();
    this.btnEl.classList.toggle('is-covering', masked);
    this.btnEl.title = masked
      ? '小狗正捂眼隐藏金额与标的代码（点击松开小爪恢复显示）'
      : '点击让小狗捂住眼睛（隐藏全部金额与标的代码，仅展示收益率）';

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
