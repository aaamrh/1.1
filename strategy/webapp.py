from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import webbrowser
from strategy.config import STRATEGY_REGISTRY, StrategyConfig
from strategy.data import DEFAULT_CACHE_DIR, QuoteItem, load_dataset_20yr
from strategy.engine import BacktestResult, evaluate_period, run_backtest
from strategy.portfolio import (
    DEFAULT_PORTFOLIO_PATH,
    GitSyncResult,
    build_rebalance_order,
    fetch_quotes_with_cache_backup,
    list_all_specs,
    load_portfolio,
    save_portfolio,
    sync_portfolio_to_git,
)

INDEX_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>A股场内ETF策略操作台</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect x='2' y='2' width='28' height='28' rx='8' fill='%23F04E37' stroke='%231A1A1A' stroke-width='2.5'/%3E%3Cpath d='M7 21 L13 15 L18 18 L25 10' fill='none' stroke='%23FFFFFF' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/%3E%3Ccircle cx='25' cy='10' r='2.5' fill='%23F5C242' stroke='%231A1A1A' stroke-width='1.5'/%3E%3C/svg%3E">
<style>
  :root {
    --bg-cream: #F5EFE6;
    --dot-color: #D6CEC2;
    --ink: #1A1A1A;
    --paper: #FFFFFF;
    --paper-soft: #FAF7F2;
    --coral: #F04E37;
    --coral-soft: #FFF0ED;
    --cobalt: #2546F0;
    --cobalt-hover: #1B36C9;
    --cobalt-soft: #EEF2FF;
    --mint: #1E9E63;
    --mint-soft: #E9FBF2;
    --purple: #7356DF;
    --amber: #F5C242;
    --amber-soft: #FFF8E1;
    --muted: #5C5852;
    --line-light: #EAE4DA;
    --border-w: 2px;
    --shadow-md: 4px 4px 0px #1A1A1A;
    --shadow-sm: 3px 3px 0px #1A1A1A;
    --cursor-default: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'%3E%3Cpath d='M4 3 L4 19 L8.6 14.8 L11.8 21 L14.6 19.6 L11.4 13.5 L17.5 13.5 Z' fill='%23FFFDF9' stroke='%231A1A1A' stroke-width='2' stroke-linejoin='round'/%3E%3C/svg%3E") 3 2, auto;
    --cursor-pointer: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'%3E%3Cpath d='M4 3 L4 19 L8.6 14.8 L11.8 21 L14.6 19.6 L11.4 13.5 L17.5 13.5 Z' fill='%23F04E37' stroke='%231A1A1A' stroke-width='2' stroke-linejoin='round'/%3E%3Ccircle cx='18.5' cy='5.5' r='3' fill='%23F5C242' stroke='%231A1A1A' stroke-width='1.6'/%3E%3C/svg%3E") 3 2, pointer;
    --cursor-text: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'%3E%3Cpath d='M8 4 H16 M12 4 V20 M8 20 H16' fill='none' stroke='%231A1A1A' stroke-width='2.4' stroke-linecap='round'/%3E%3C/svg%3E") 12 12, text;
  }
  html {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    cursor: var(--cursor-default);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Microsoft YaHei", "PingFang SC", -apple-system, sans-serif;
    background-color: var(--bg-cream);
    background-image: radial-gradient(var(--dot-color) 1.35px, transparent 1.35px);
    background-size: 20px 20px;
    color: var(--ink);
    line-height: 1.5;
    cursor: var(--cursor-default);
  }
  button, a, label, .tab-pill, .tiny-link, .hud-auto-chip, .step-adj {
    cursor: var(--cursor-pointer);
  }
  ::-webkit-scrollbar {
    width: 10px;
    height: 10px;
  }
  ::-webkit-scrollbar-track {
    background: var(--bg-cream);
  }
  ::-webkit-scrollbar-thumb {
    background: #C8BFB2;
    border: 2px solid var(--bg-cream);
    border-radius: 999px;
  }
  ::-webkit-scrollbar-thumb:hover {
    background: #9E9589;
  }

  .num {
    font-variant-numeric: tabular-nums;
  }
  .wrap {
    max-width: 1160px;
    margin: 0 auto;
    padding: 26px 18px 56px;
  }
  .hero-header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    margin-bottom: 22px;
  }
  .eyebrow-pill {
    display: inline-block;
    background: var(--ink);
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 800;
    padding: 4px 11px;
    border-radius: 7px;
    letter-spacing: 0.5px;
    margin-bottom: 8px;
  }
  .hero-title-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
  }
  .hero-title {
    margin: 0;
    font-size: 30px;
    font-weight: 900;
    letter-spacing: -0.5px;
    line-height: 1.2;
  }
  .hero-title .accent {
    color: var(--coral);
  }
  .badge-purple {
    display: inline-block;
    background: var(--purple);
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 700;
    padding: 4px 12px;
    border-radius: 7px;
    border: 1.5px solid var(--ink);
    box-shadow: 2px 2px 0px var(--ink);
    font-variant-numeric: tabular-nums;
  }

  /* 右上角极简一体化悬浮胶囊 (紧凑单胶囊，浓缩70%宽度) */
  .hud-pill {
    position: fixed;
    top: 16px;
    right: 22px;
    z-index: 90;
    display: inline-flex;
    align-items: center;
    height: 40px;
    gap: 8px;
    background: var(--paper);
    border: 2px solid var(--ink);
    border-radius: 999px;
    padding: 0 6px 0 13px;
    box-shadow: 3px 3px 0px var(--ink);
    font-variant-numeric: tabular-nums;
    user-select: none;
  }
  @media (min-width: 861px) {
    .hero-header {
      padding-right: 216px;
    }
  }
  @media (max-width: 860px) {
    .hud-pill {
      position: static;
    }
  }
  .hud-time-wrap {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 13px;
    font-weight: 800;
  }
  #quoteClockText {
    display: inline-block;
    min-width: 62px;
    text-align: center;
    font-variant-numeric: tabular-nums;
  }
  .live-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #27C93F;
    border: 1.5px solid var(--ink);
    flex-shrink: 0;
    transition-property: transform, background-color;
    transition-duration: 180ms;
  }
  body.is-busy .live-dot {
    background: var(--amber);
    transform: scale(1.2);
  }
  .hud-divider {
    width: 1.5px;
    height: 16px;
    background: var(--line-light);
  }
  .hud-auto-chip {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    height: 26px;
    min-width: 48px;
    padding: 0 9px;
    border-radius: 999px;
    border: 1.5px solid var(--ink);
    background: var(--mint-soft);
    color: #096B3E;
    font-family: inherit;
    font-size: 12px;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
    transition-property: background-color, color, transform;
    transition-duration: 140ms;
  }
  .hud-auto-chip.paused {
    background: #EFECE6;
    color: var(--muted);
  }
  .hud-auto-chip:active {
    transform: scale(0.94);
  }
  .hud-refresh-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    padding: 0;
    border-radius: 50%;
    border: 1.5px solid var(--ink);
    background: var(--cobalt);
    color: #FFFFFF;
    outline: none;
    transition-property: transform, background-color;
    transition-duration: 140ms;
  }
  .hud-refresh-btn:hover {
    background: var(--cobalt-hover);
    transform: rotate(35deg);
  }
  .hud-refresh-btn:active {
    transform: scale(0.92);
  }
  .hud-refresh-btn svg {
    width: 14px;
    height: 14px;
  }
  body.is-busy .hud-refresh-btn svg {
    animation: spin360 0.65s cubic-bezier(0.45, 0.05, 0.55, 0.95) infinite;
  }

  /* 单一状态反馈浮层：合并 Uiverse 弹跳方块加载态与完成提示态，杜绝双框重叠 */
  .notice-pop {
    position: fixed;
    top: 64px;
    right: 22px;
    z-index: 100;
    display: inline-flex;
    align-items: center;
    gap: 11px;
    min-height: 44px;
    background: var(--paper);
    color: var(--ink);
    border: 2px solid var(--ink);
    border-radius: 12px;
    padding: 9px 16px 10px 14px;
    box-shadow: 4px 4px 0px var(--ink);
    opacity: 0;
    visibility: hidden;
    pointer-events: none;
    transform: translateY(-8px) scale(0.95);
    transition-property: opacity, transform, visibility, background-color, color, box-shadow;
    transition-duration: 180ms;
    transition-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  }
  .notice-pop.visible {
    opacity: 1;
    visibility: visible;
    transform: translateY(0) scale(1);
  }
  .notice-pop.is-toast {
    background: var(--ink);
    color: #FFFFFF;
    box-shadow: 4px 4px 0px var(--coral);
    padding: 9px 16px 9px 13px;
  }
  .uiv-cube {
    width: 18px;
    height: 18px;
    position: relative;
    margin-bottom: 4px;
    flex-shrink: 0;
  }
  .notice-pop.is-toast .uiv-cube {
    display: none;
  }
  .notice-done-dot {
    display: none;
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: #27C93F;
    border: 1.5px solid #FFFFFF;
    color: var(--ink);
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .notice-pop.is-toast .notice-done-dot {
    display: inline-flex;
  }
  .uiv-cube::before {
    content: "";
    width: 18px;
    height: 4px;
    background: rgba(26, 26, 26, 0.24);
    position: absolute;
    top: 23px;
    left: 0;
    border-radius: 50%;
    animation: uivShadow 0.5s linear infinite;
  }
  .uiv-cube::after {
    content: "";
    width: 100%;
    height: 100%;
    background: var(--coral);
    border: 1.5px solid var(--ink);
    box-sizing: border-box;
    position: absolute;
    top: 0;
    left: 0;
    border-radius: 3px;
    animation: uivJump 0.5s linear infinite;
  }
  .uiv-text {
    font-size: 13px;
    font-weight: 800;
    color: inherit;
    white-space: nowrap;
  }

  /* 首屏加载遮罩 (同款大号 Uiverse 弹跳变形方块) */
  .boot-overlay {
    position: fixed;
    inset: 0;
    z-index: 120;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 24px;
    background: rgba(245, 239, 230, 0.92);
    backdrop-filter: blur(6px);
    transition-property: opacity, visibility;
    transition-duration: 240ms;
    transition-timing-function: ease-out;
  }
  .boot-overlay.done {
    opacity: 0;
    visibility: hidden;
    pointer-events: none;
  }
  .uiv-cube-lg {
    width: 44px;
    height: 44px;
    position: relative;
  }
  .uiv-cube-lg::before {
    content: "";
    width: 44px;
    height: 6px;
    background: rgba(26, 26, 26, 0.22);
    position: absolute;
    top: 56px;
    left: 0;
    border-radius: 50%;
    animation: uivShadow 0.5s linear infinite;
  }
  .uiv-cube-lg::after {
    content: "";
    width: 100%;
    height: 100%;
    background: var(--coral);
    border: 2px solid var(--ink);
    box-sizing: border-box;
    position: absolute;
    top: 0;
    left: 0;
    border-radius: 5px;
    animation: uivJumpLg 0.5s linear infinite;
  }

  @keyframes uivJump {
    15% { border-bottom-right-radius: 3px; }
    25% { transform: translateY(4px) rotate(22.5deg); }
    50% { transform: translateY(8px) scale(1, 0.88) rotate(45deg); border-bottom-right-radius: 16px; }
    75% { transform: translateY(4px) rotate(67.5deg); }
    100% { transform: translateY(0) rotate(90deg); }
  }
  @keyframes uivJumpLg {
    15% { border-bottom-right-radius: 4px; }
    25% { transform: translateY(9px) rotate(22.5deg); }
    50% { transform: translateY(18px) scale(1, 0.88) rotate(45deg); border-bottom-right-radius: 36px; }
    75% { transform: translateY(9px) rotate(67.5deg); }
    100% { transform: translateY(0) rotate(90deg); }
  }
  @keyframes uivShadow {
    0%, 100% { transform: scale(1, 1); }
    50% { transform: scale(1.24, 1); }
  }
  @keyframes spin360 {
    0% { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
  }

  /* Uiverse (satyamchaudharydev/red-cow-21) 窗口顶栏双向弹性伸缩流光条 */
  @keyframes uivSweep {
    0% { left: 0; right: auto; width: 0%; }
    50% { left: 0; right: auto; width: 100%; }
    50.1% { left: auto; right: 0; width: 100%; }
    100% { left: auto; right: 0; width: 0%; }
  }

  /* 数字跳动脉冲与操作阶梯入场动画 */
  @keyframes numPop {
    0% { transform: translateY(2px) scale(0.985); }
    55% { transform: translateY(-1px) scale(1.025); }
    100% { transform: translateY(0) scale(1); }
  }
  .num-ticking {
    display: inline-block;
    animation: numPop 0.36s cubic-bezier(0.22, 1, 0.36, 1);
  }
  @keyframes stepSlideIn {
    0% { opacity: 0; transform: translateY(10px); }
    100% { opacity: 1; transform: translateY(0); }
  }
  .anim-enter {
    animation: stepSlideIn 0.28s cubic-bezier(0.22, 1, 0.36, 1) both;
  }
  .anim-d1 { animation-delay: 45ms; }
  .anim-d2 { animation-delay: 90ms; }
  .anim-d3 { animation-delay: 135ms; }

  .btn {
    outline: none;
    font-family: inherit;
    border: var(--border-w) solid var(--ink);
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 14px;
    font-weight: 800;
    box-shadow: var(--shadow-sm);
    transition-property: transform, box-shadow, background-color;
    transition-duration: 120ms;
    transition-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  }
  .btn:hover {
    transform: translate(-1px, -1px);
    box-shadow: 4px 4px 0px var(--ink);
  }
  .btn:active {
    transform: translate(2px, 2px);
    box-shadow: 1px 1px 0px var(--ink);
  }
  .btn-white {
    background: var(--paper);
    color: var(--ink);
  }
  .btn-cobalt {
    width: 100%;
    background: var(--cobalt);
    color: #FFFFFF;
    font-size: 15px;
    padding: 12px 18px;
    box-shadow: var(--shadow-md);
  }
  .btn-cobalt:hover { background: var(--cobalt-hover); }
  .btn-ink {
    background: var(--ink);
    color: #FFFFFF;
    border-radius: 999px;
    padding: 6px 14px;
    font-size: 12px;
    box-shadow: 2px 2px 0px var(--coral);
    white-space: nowrap;
    flex-shrink: 0;
  }
  .btn-coral {
    background: var(--coral);
    color: #FFFFFF;
    padding: 9px 16px;
  }

  /* 顶部4格盈亏看板 */
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 14px;
    margin-bottom: 20px;
  }
  @media (max-width: 960px) {
    .kpi-grid { grid-template-columns: repeat(2, 1fr); }
  }
  @media (max-width: 540px) {
    .kpi-grid { grid-template-columns: 1fr; }
  }
  .kpi-card {
    position: relative;
    background: var(--paper);
    border: var(--border-w) solid var(--ink);
    border-radius: 14px;
    padding: 15px 17px;
    box-shadow: var(--shadow-md);
    transition-property: transform, box-shadow;
    transition-duration: 160ms;
    transition-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  }
  .kpi-card:hover {
    transform: translateY(-2px);
    box-shadow: 5px 6px 0px var(--ink);
  }
  .kpi-label {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 13px;
    font-weight: 700;
    color: var(--muted);
    margin-bottom: 6px;
  }
  .kpi-value {
    font-size: 24px;
    font-weight: 900;
    letter-spacing: -0.3px;
    font-variant-numeric: tabular-nums;
  }
  .kpi-sub {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    margin-top: 4px;
    font-variant-numeric: tabular-nums;
  }
  .pnl-up { color: var(--coral); }
  .pnl-down { color: var(--mint); }
  .pnl-flat { color: var(--ink); }

  /* 复古描边桌面窗口容器 */
  .win-box {
    background: var(--paper);
    border: 2.5px solid var(--ink);
    border-radius: 16px;
    box-shadow: 5px 5px 0px var(--ink);
    margin-bottom: 22px;
  }
  .win-bar {
    position: relative;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 9px 15px;
    background: #EFEAE1;
    border-bottom: 2px solid var(--ink);
    border-radius: 13.5px 13.5px 0 0;
    overflow: hidden;
  }
  .win-bar::after {
    content: "";
    position: absolute;
    bottom: 0;
    left: 0;
    height: 3px;
    width: 0%;
    background: linear-gradient(90deg, var(--cobalt), var(--coral));
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.15s ease;
  }
  body.is-busy .win-bar::after {
    opacity: 1;
    animation: uivSweep 0.9s ease-in-out infinite;
  }
  .win-dots {
    display: flex;
    gap: 7px;
  }
  .win-dot {
    width: 12px;
    height: 12px;
    border-radius: 50%;
    border: 1.5px solid var(--ink);
  }
  .dot-r { background: #FF5F56; }
  .dot-y { background: #FFBD2E; }
  .dot-g { background: #27C93F; }
  .win-title {
    font-size: 13px;
    font-weight: 800;
    color: var(--ink);
  }
  .win-spacer {
    width: 50px;
    flex-shrink: 0;
  }
  .win-body {
    padding: 18px 20px;
  }

  .main-grid {
    display: grid;
    grid-template-columns: 492px 1fr;
    gap: 20px;
    align-items: start;
  }
  @media (max-width: 960px) {
    .main-grid { grid-template-columns: 1fr; }
  }

  .hint-bar {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    background: var(--paper-soft);
    border-radius: 8px;
    padding: 7px 11px;
    margin-bottom: 10px;
  }
  .etf-item-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    padding: 11px 8px;
    border-bottom: 1.5px solid var(--line-light);
    transition-property: opacity, background-color, transform;
    transition-duration: 180ms;
    transition-timing-function: ease-out;
  }
  .etf-item-row.is-held {
    background: #FFF9EB;
    border-radius: 9px;
  }
  .etf-item-row.is-empty {
    opacity: 0.74;
  }
  .etf-item-row.is-empty:focus-within,
  .etf-item-row.is-empty:hover {
    opacity: 1;
  }
  .held-badge {
    display: inline-block;
    background: var(--mint);
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 800;
    padding: 1px 7px;
    border-radius: 6px;
    border: 1.5px solid var(--ink);
    box-shadow: 1.5px 1.5px 0px var(--ink);
    margin-left: 4px;
    line-height: 1.35;
  }
  .etf-identity {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 800;
    font-size: 15px;
  }
  .role-dot {
    width: 12px;
    height: 12px;
    border-radius: 50%;
    border: 1.5px solid var(--ink);
    flex-shrink: 0;
  }
  .etf-sub-line {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    margin-top: 3px;
    padding-left: 20px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  /* 带 ±1手 快捷加减微调的数字输入组合 */
  .stepper-group {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    flex-shrink: 0;
  }
  .step-adj {
    width: 25px;
    height: 32px;
    border-radius: 7px;
    border: 1.5px solid #CFC8BC;
    background: var(--paper);
    color: var(--ink);
    font-size: 15px;
    font-weight: 900;
    line-height: 1;
    padding: 0;
    transition-property: background-color, border-color, transform;
    transition-duration: 110ms;
  }
  .step-adj:hover {
    border-color: var(--ink);
    background: var(--cobalt-soft);
  }
  .step-adj:active {
    transform: scale(0.90);
  }
  input[type="number"] {
    cursor: var(--cursor-text);
    font-family: inherit;
    font-variant-numeric: tabular-nums;
    width: 86px;
    padding: 6px 8px;
    font-size: 15px;
    font-weight: 800;
    color: var(--ink);
    background: var(--paper-soft);
    border: 1.5px solid #CFC8BC;
    border-radius: 8px;
    text-align: right;
    outline: none;
    transition-property: background-color, border-color, box-shadow;
    transition-duration: 140ms;
  }
  input[type="number"]:focus {
    background: #FFFFFF;
    border-color: var(--ink);
    box-shadow: 2px 2px 0px var(--cobalt);
  }

  .cash-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin: 14px 0 16px;
  }
  .cash-field {
    background: var(--paper-soft);
    border-radius: 10px;
    padding: 10px 12px;
  }
  .cash-field label {
    display: block;
    font-size: 12px;
    font-weight: 800;
    color: var(--muted);
    margin-bottom: 5px;
  }
  .cash-field input[type="number"] {
    width: 100%;
    background: #FFFFFF;
    text-align: left;
  }

  /* 右侧结论与分步卡片 */
  .status-banner {
    border: 2px solid var(--ink);
    border-radius: 11px;
    padding: 13px 16px;
    font-size: 15px;
    font-weight: 900;
    box-shadow: var(--shadow-sm);
    margin-bottom: 16px;
  }
  .status-ok { background: var(--mint-soft); color: #096B3E; }
  .status-buy { background: var(--cobalt-soft); color: #1934B8; }
  .status-warn { background: var(--amber-soft); color: #8C5800; }

  .step-card {
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 14px;
  }
  .step-sell { background: var(--coral-soft); }
  .step-buy { background: var(--cobalt-soft); }
  .step-alert { background: var(--amber-soft); }
  .step-head {
    display: inline-block;
    background: var(--ink);
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 800;
    padding: 3px 10px;
    border-radius: 6px;
    margin-bottom: 8px;
  }
  .step-sell .step-head { background: var(--coral); }
  .step-buy .step-head { background: var(--cobalt); }
  .step-alert .step-head { background: #D97706; }

  .action-item {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding: 9px 4px;
    border-bottom: 1px solid rgba(26, 26, 26, 0.08);
    font-size: 14px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }
  .action-item:last-child { border-bottom: none; padding-bottom: 2px; }
  .action-qty {
    font-size: 15px;
    font-weight: 900;
  }

  .commit-footer {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding-top: 14px;
    margin-top: 14px;
    border-top: 1.5px dashed #CFC8BC;
  }

  /* 带弹性缩放过渡动画的 Popconfirm 气泡确认框 */
  .popconfirm {
    position: absolute;
    right: 0;
    bottom: calc(100% + 10px);
    width: 315px;
    background: var(--paper);
    border: 2px solid var(--ink);
    border-radius: 12px;
    padding: 14px;
    box-shadow: 4px 4px 0px var(--ink);
    z-index: 50;
    opacity: 0;
    visibility: hidden;
    pointer-events: none;
    transform: translateY(8px) scale(0.94);
    transform-origin: bottom right;
    transition-property: opacity, transform, visibility;
    transition-duration: 170ms;
    transition-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  }
  .popconfirm.pop-top-left {
    transform-origin: top left;
    transform: translateY(-6px) scale(0.94);
  }
  .popconfirm.open {
    opacity: 1;
    visibility: visible;
    pointer-events: auto;
    transform: translateY(0) scale(1);
  }
  .popconfirm-title {
    font-size: 14px;
    font-weight: 900;
    margin-bottom: 8px;
  }
  .popconfirm-actions {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 10px;
  }
  .btn-mini {
    font-family: inherit;
    font-size: 13px;
    font-weight: 800;
    padding: 5px 12px;
    border-radius: 7px;
    border: 2px solid var(--ink);
    box-shadow: 2px 2px 0px var(--ink);
    transition-property: transform, box-shadow;
    transition-duration: 100ms;
  }
  .btn-mini:active {
    transform: translate(1px, 1px);
    box-shadow: 1px 1px 0px var(--ink);
  }
  .btn-mini-cancel { background: var(--paper); color: var(--ink); }
  .btn-mini-ok { background: var(--coral); color: #FFFFFF; }

  /* 底部单窗口切换标签与面板过渡 */
  .tab-switch {
    display: inline-flex;
    gap: 8px;
  }
  .tab-pill {
    font-family: inherit;
    font-size: 12px;
    font-weight: 800;
    padding: 4px 12px;
    border-radius: 7px;
    border: 1.5px solid var(--ink);
    background: var(--paper);
    color: var(--ink);
    transition-property: background-color, color, transform;
    transition-duration: 130ms;
  }
  .tab-pill:active { transform: scale(0.96); }
  .tab-pill.active {
    background: var(--ink);
    color: #FFFFFF;
  }
  .tab-pane-anim {
    animation: stepSlideIn 0.22s cubic-bezier(0.22, 1, 0.36, 1) both;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }
  th, td {
    padding: 10px 9px;
    border-bottom: 1px solid var(--line-light);
    text-align: right;
    font-weight: 700;
  }
  th:first-child, td:first-child,
  th:nth-child(2), td:nth-child(2) { text-align: left; }
  th {
    color: var(--muted);
    font-weight: 800;
    border-bottom: 2px solid var(--ink);
  }
  tr:last-child td { border-bottom: none; }
  tbody tr {
    transition: background-color 0.14s ease;
  }
  tbody tr:hover {
    background-color: #FAF6ED !important;
  }
  .tiny-link {
    font-size: 12px;
    color: var(--cobalt);
    text-decoration: underline;
    background: none;
    border: none;
    font-weight: 800;
    padding: 0;
  }

  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
      animation-duration: 0.01ms !important;
      transition-duration: 0.01ms !important;
    }
  }
</style>
</head>
<body>
<!-- 首屏 Uiverse 弹跳变形几何方块加载层 -->
<div class="boot-overlay" id="bootOverlay">
  <div class="uiv-cube-lg"></div>
  <div class="uiv-text" style="margin-top:12px;">正在同步行情与持仓账本...</div>
</div>

<!-- 单一一体化右上角反馈浮层（加载态与完成提示态共用同一节点，永不重叠） -->
<div class="notice-pop" id="noticeBox" aria-live="polite">
  <div class="uiv-cube"></div>
  <span class="notice-done-dot">
    <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round">
      <polyline points="20 6 9 17 4 12"/>
    </svg>
  </span>
  <span class="uiv-text" id="noticeText">正在更新最新报价...</span>
</div>

<div class="wrap">
  <div class="hero-header">
    <div>
      <div class="eyebrow-pill">策略 <span id="verText">v1.0</span> · 免印花税场内组合</div>
      <div class="hero-title-row">
        <h1 class="hero-title">A股ETF<span class="accent">盈亏与月度操作台</span></h1>
        <span class="badge-purple" id="metricsBadge">加载20年基准数据...</span>
      </div>
    </div>

    <!-- 浓缩简化后的单颗一体化右上角悬浮胶囊 -->
    <div class="hud-pill" id="hudPill">
      <div class="hud-time-wrap" id="quoteDateTooltip" title="最新盘口报价时间">
        <span class="live-dot"></span>
        <span id="quoteClockText">--:--:--</span>
      </div>
      <span class="hud-divider"></span>
      <button type="button" class="hud-auto-chip" id="autoToggleBtn" onclick="toggleAutoRefresh()" title="1分钟自动刷新已开启（点击暂停或开启）">
        <span id="countdownText">60s</span>
      </button>
      <button type="button" class="hud-refresh-btn" id="refreshBtn" onclick="manualRefreshQuotes()" title="立即刷新最新价格">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <path d="M21 12a9 9 0 0 0-15.36-6.36L3 8"/>
          <polyline points="3 3 3 8 8 8"/>
          <path d="M3 12a9 9 0 0 0 15.36 6.36L21 16"/>
          <polyline points="16 16 21 16 21 21"/>
        </svg>
      </button>
    </div>
  </div>

  <!-- 顶部4格账户总盈亏看板 -->
  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">
        <span>账户当前总资产</span>
        <span>市值 + 现金</span>
      </div>
      <div class="kpi-value" id="kpiTotalAssets">¥0</div>
      <div class="kpi-sub">持仓市值 <span id="kpiHoldVal">¥0</span> · 可用资金 <span id="kpiCashVal">¥0</span></div>
    </div>

    <div class="kpi-card">
      <div class="kpi-label">
        <span>累计投入总本金</span>
        <button class="tiny-link" onclick="toggleBasePop(event)">校准本金</button>
      </div>
      <div class="kpi-value" id="kpiNetInvested">¥0</div>
      <div class="kpi-sub">新转入工资自动累加，不混淆盈亏</div>

      <div class="popconfirm pop-top-left" id="basePopBox" onclick="event.stopPropagation()" style="left:0; right:auto; bottom:auto; top:calc(100% + 8px);">
        <div class="popconfirm-title">校准历史累计投入本金（元）</div>
        <input type="number" id="overrideInvestedInput" min="0" step="100" style="width:100%; text-align:left;">
        <div class="popconfirm-actions">
          <button class="btn-mini btn-mini-cancel" onclick="closeBasePop()">取消</button>
          <button class="btn-mini btn-mini-ok" onclick="confirmBaseInvested()">确定保存</button>
        </div>
      </div>
    </div>

    <div class="kpi-card">
      <div class="kpi-label">
        <span>累计净收益 / 亏损</span>
        <span class="num" id="kpiTotalPctBadge">0.00%</span>
      </div>
      <div class="kpi-value pnl-flat" id="kpiTotalPnl">¥0</div>
      <div class="kpi-sub" id="kpiSinceLast">较上次保存变动：¥0</div>
    </div>

    <div class="kpi-card">
      <div class="kpi-label">
        <span>今日盘中浮动盈亏</span>
        <span class="num" id="kpiTodayPctBadge">0.00%</span>
      </div>
      <div class="kpi-value pnl-flat" id="kpiTodayPnl">¥0</div>
      <div class="kpi-sub">对比昨日收盘市值涨跌</div>
    </div>
  </div>

  <!-- 主双栏操作窗口 -->
  <div class="main-grid">
    <div class="win-box">
      <div class="win-bar">
        <div class="win-dots">
          <span class="win-dot dot-r"></span>
          <span class="win-dot dot-y"></span>
          <span class="win-dot dot-g"></span>
        </div>
        <span class="win-title">我的持仓股数与资金账本</span>
        <span class="win-spacer"></span>
      </div>
      <div class="win-body">
        <div class="hint-bar" id="savedStamp">首次建仓保持股数为 0，在下方“本月新增转入本金”填入投入金额即可。</div>
        <div id="holdingsInputs"></div>

        <div class="cash-grid">
          <div class="cash-field">
            <label for="cashInput">账上原有剩余现金（元）</label>
            <input type="number" id="cashInput" min="0" step="10" value="0" oninput="onFormEdited()">
          </div>
          <div class="cash-field" style="background:var(--cobalt-soft);">
            <label for="addedCapInput">本月新增转入本金/工资（元）</label>
            <input type="number" id="addedCapInput" step="100" value="0" oninput="onFormEdited()">
          </div>
        </div>

        <button class="btn btn-cobalt" id="planBtn" onclick="computePlan()">生成操作单（仅试算 · 未确认买入前不记录）</button>

        <div style="margin-top:12px; display:flex; justify-content:space-between; align-items:center;">
          <span style="font-size:12px; font-weight:700; color:var(--muted);">随便试算不留垃圾记录 · 真买了在右侧点确认</span>
          <button class="btn btn-ink" onclick="saveManualInputs()">手动校准持仓并同步 Git</button>
        </div>
      </div>
    </div>

    <div class="win-box">
      <div class="win-bar">
        <div class="win-dots">
          <span class="win-dot dot-r"></span>
          <span class="win-dot dot-y"></span>
          <span class="win-dot dot-g"></span>
        </div>
        <span class="win-title">本月执行结论与分步操作单（信号基准日：<span id="asOfDate">--</span>）</span>
        <span class="win-spacer"></span>
      </div>
      <div class="win-body" id="planResultBox">
        <div class="hint-bar">正在核算当前最优买卖方案...</div>
      </div>
    </div>
  </div>

  <!-- 底部整合桌面窗口：对照表与正式交易记录 -->
  <div class="win-box">
    <div class="win-bar">
      <div class="win-dots">
        <span class="win-dot dot-r"></span>
        <span class="win-dot dot-y"></span>
        <span class="win-dot dot-g"></span>
      </div>
      <div class="tab-switch">
        <button class="tab-pill active" id="tabBtnCompare" onclick="switchTab('compare')">四只ETF持仓盈亏与对照表</button>
        <button class="tab-pill" id="tabBtnHistory" onclick="switchTab('history')">已确认成交记录 (<span id="histCount">0</span>)</button>
      </div>
      <span class="win-spacer"></span>
    </div>

    <div class="win-body tab-pane-anim" id="paneCompare" style="position:relative; padding:12px 20px;">
      <div class="popconfirm pop-top-left" id="costPopBox" onclick="event.stopPropagation()" style="left:220px; right:auto; bottom:auto; top:12px;">
        <div class="popconfirm-title" id="costPopTitle">校准成本单价</div>
        <input type="number" id="costPopInput" min="0.001" step="0.001" style="width:100%; text-align:left;">
        <div class="popconfirm-actions">
          <button class="btn-mini btn-mini-cancel" onclick="closeCostPop()">取消</button>
          <button class="btn-mini btn-mini-ok" onclick="confirmCostPrice()">确定保存</button>
        </div>
      </div>
      <div style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>代码</th>
            <th>场内名称</th>
            <th>最新单价 (今日涨跌)</th>
            <th>成本单价</th>
            <th>单只浮动盈亏</th>
            <th>现有股数 (占比)</th>
            <th>目标占比</th>
            <th>调整后股数</th>
            <th>本次变动</th>
          </tr>
        </thead>
        <tbody id="compareTableBody"></tbody>
      </table>
      </div>
    </div>

    <div class="win-body tab-pane-anim" id="paneHistory" style="display:none; overflow-x:auto; padding:12px 20px;">
      <table>
        <thead>
          <tr>
            <th>确认成交时间</th>
            <th>本次仓位变动内容</th>
            <th>累计投入总本金</th>
            <th>当时账户总资产</th>
            <th>累计净收益 / 亏损</th>
            <th>累计总收益率</th>
          </tr>
        </thead>
        <tbody id="historyTableBody"></tbody>
      </table>
    </div>
  </div>
</div>

<script>
const ROLE_COLORS = {
  '512890': '#F5C242',
  '159915': '#2546F0',
  '518880': '#F04E37',
  '511220': '#27C97F'
};

let appSpecs = [];
let latestQuotes = {};
let savedPortfolio = null;
let lastOrder = null;
let editingCostCode = '';
let autoRefreshEnabled = true;
let secondsLeft = 60;
let timerHandle = null;
let toastTimer = null;
let isBusy = false;
const activeAnimations = new WeakMap();

function waitMs(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

function setLoadingState(active, labelText = '正在更新最新报价...', keepForToast = false) {
  isBusy = active;
  document.body.classList.toggle('is-busy', active);
  const box = document.getElementById('noticeBox');
  const txt = document.getElementById('noticeText');
  if (active) {
    if (toastTimer) {
      clearTimeout(toastTimer);
      toastTimer = null;
    }
    txt.textContent = labelText;
    box.classList.remove('is-toast');
    box.classList.add('visible');
  } else if (!keepForToast) {
    box.classList.remove('visible', 'is-toast');
  }
}

/* 数字平滑滚动跳动切换引擎 */
function animateNumber(el, targetVal, formatter, duration = 460) {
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

function switchTab(which) {
  const isComp = which === 'compare';
  const pComp = document.getElementById('paneCompare');
  const pHist = document.getElementById('paneHistory');
  pComp.style.display = isComp ? 'block' : 'none';
  pHist.style.display = isComp ? 'none' : 'block';
  const activePane = isComp ? pComp : pHist;
  activePane.classList.remove('tab-pane-anim');
  void activePane.offsetWidth;
  activePane.classList.add('tab-pane-anim');
  document.getElementById('tabBtnCompare').classList.toggle('active', isComp);
  document.getElementById('tabBtnHistory').classList.toggle('active', !isComp);
}

function showToast(msg) {
  const box = document.getElementById('noticeBox');
  const txt = document.getElementById('noticeText');
  txt.textContent = msg;
  box.classList.add('is-toast', 'visible');
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    if (!isBusy) {
      box.classList.remove('visible', 'is-toast');
    }
    toastTimer = null;
  }, 2200);
}

function fmtMoney(val, signed = false) {
  const absVal = Math.abs(val);
  const str = absVal >= 100 ? Math.round(absVal).toLocaleString() : absVal.toFixed(2);
  if (!signed) return '¥' + (val < -0.005 ? '-' : '') + str;
  if (val > 0.005) return '+¥' + str;
  if (val < -0.005) return '-¥' + str;
  return '¥0';
}

function fmtPct(ratio, signed = true) {
  const v = (ratio * 100).toFixed(2) + '%';
  if (!signed) return v;
  if (ratio > 0.00005) return '+' + v;
  return v;
}

function pnlClass(val) {
  if (val > 0.005) return 'pnl-up';
  if (val < -0.005) return 'pnl-down';
  return 'pnl-flat';
}

function stepShares(code, delta) {
  const el = document.getElementById('sh_' + code);
  if (!el) return;
  const curr = parseInt(el.value || '0', 10);
  const base = isNaN(curr) || curr < 0 ? 0 : Math.floor(curr / 100) * 100;
  el.value = Math.max(0, base + delta);
  onFormEdited();
}

function renderHoldingsForm(specs, holdings, quotes) {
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
            <span>${sp.code} ${sp.name}</span>
            <span class="held-badge" id="badge_${sp.code}" style="display:none;">持仓中</span>
          </div>
          <div class="etf-sub-line">
            <span id="price_${sp.code}">¥0.000</span>
            <span id="chg_${sp.code}" style="margin-left:4px;">0.00%</span>
            <span style="margin-left:5px;">· <span id="lots_${sp.code}">0</span> 手 (市值 <span id="mval_${sp.code}">¥0</span>)</span>
          </div>
        </div>
        <div class="stepper-group">
          <button type="button" class="step-adj" title="减少1手(100股)" onclick="stepShares('${sp.code}', -100)">−</button>
          <input type="number" id="sh_${sp.code}" min="0" step="100" value="0" oninput="onFormEdited()">
          <button type="button" class="step-adj" title="增加1手(100股)" onclick="stepShares('${sp.code}', 100)">+</button>
        </div>
      `;
      box.appendChild(div);
    });
  }

  specs.forEach(sp => {
    const sh = holdings[sp.code] || 0;
    const q = quotes[sp.code] || { price: 0, day_change_pct: 0 };
    const p = q.price || 0;
    const chg = q.day_change_pct || 0;
    const isHeld = sh > 0;

    const rowEl = document.getElementById('row_' + sp.code);
    if (rowEl) rowEl.className = 'etf-item-row ' + (isHeld ? 'is-held' : 'is-empty');

    const badgeEl = document.getElementById('badge_' + sp.code);
    if (badgeEl) badgeEl.style.display = isHeld ? 'inline-block' : 'none';

    animateNumber(document.getElementById('price_' + sp.code), p, v => '¥' + v.toFixed(3), 380);
    const chgEl = document.getElementById('chg_' + sp.code);
    if (chgEl) {
      chgEl.className = pnlClass(chg);
      chgEl.textContent = fmtPct(chg);
    }
    const lotsEl = document.getElementById('lots_' + sp.code);
    if (lotsEl) lotsEl.textContent = String(Math.floor(sh / 100));
    animateNumber(document.getElementById('mval_' + sp.code), Math.round(sh * p), v => '¥' + Math.round(v).toLocaleString(), 360);
    const inputEl = document.getElementById('sh_' + sp.code);
    if (inputEl && document.activeElement !== inputEl) {
      inputEl.value = sh;
    }
  });
}

function collectFormInputs() {
  const holdings = {};
  appSpecs.forEach(sp => {
    const el = document.getElementById('sh_' + sp.code);
    const v = parseInt(el ? el.value : '0', 10);
    holdings[sp.code] = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
  });
  const cashRaw = parseFloat(document.getElementById('cashInput').value || '0');
  const addRaw = parseFloat(document.getElementById('addedCapInput').value || '0');
  return {
    holdings,
    available_cash: isNaN(cashRaw) || cashRaw < 0 ? 0 : cashRaw,
    added_capital: isNaN(addRaw) ? 0 : addRaw
  };
}

function onFormEdited() {
  appSpecs.forEach(sp => {
    const el = document.getElementById('sh_' + sp.code);
    const v = parseInt(el ? el.value : '0', 10);
    const sh = isNaN(v) || v < 0 ? 0 : Math.floor(v / 100) * 100;
    const p = (latestQuotes[sp.code] && latestQuotes[sp.code].price) || 0;
    const isHeld = sh > 0;
    const rowEl = document.getElementById('row_' + sp.code);
    if (rowEl) rowEl.className = 'etf-item-row ' + (isHeld ? 'is-held' : 'is-empty');
    const badgeEl = document.getElementById('badge_' + sp.code);
    if (badgeEl) badgeEl.style.display = isHeld ? 'inline-block' : 'none';
    const lotsEl = document.getElementById('lots_' + sp.code);
    if (lotsEl) lotsEl.textContent = String(Math.floor(sh / 100));
    animateNumber(document.getElementById('mval_' + sp.code), Math.round(sh * p), v => '¥' + Math.round(v).toLocaleString(), 280);
  });
}

function renderKpiAndHistory(pnl, historyList) {
  const fullStamp = pnl.quote_time || '--';
  const shortTime = fullStamp.includes(' ') ? fullStamp.split(' ')[1] : fullStamp;
  document.getElementById('quoteClockText').textContent = shortTime;
  document.getElementById('quoteDateTooltip').title = '最新盘口报价时间：' + fullStamp;

  animateNumber(document.getElementById('kpiTotalAssets'), pnl.total_assets, v => fmtMoney(v, false));
  animateNumber(document.getElementById('kpiHoldVal'), pnl.holdings_value, v => fmtMoney(v, false));
  animateNumber(document.getElementById('kpiCashVal'), pnl.cash_total, v => fmtMoney(v, false));
  animateNumber(document.getElementById('kpiNetInvested'), pnl.net_invested, v => fmtMoney(v, false));

  const totEl = document.getElementById('kpiTotalPnl');
  totEl.className = 'kpi-value ' + pnlClass(pnl.total_pnl);
  animateNumber(totEl, pnl.total_pnl, v => fmtMoney(v, true));
  const totPctEl = document.getElementById('kpiTotalPctBadge');
  totPctEl.className = 'num ' + pnlClass(pnl.total_pnl);
  animateNumber(totPctEl, pnl.total_pnl_pct, v => fmtPct(v, true));
  document.getElementById('kpiSinceLast').textContent =
    `较上次保存变动：${fmtMoney(pnl.since_last_pnl, true)}`;

  const dayEl = document.getElementById('kpiTodayPnl');
  dayEl.className = 'kpi-value ' + pnlClass(pnl.today_pnl);
  animateNumber(dayEl, pnl.today_pnl, v => fmtMoney(v, true));
  const dayPctEl = document.getElementById('kpiTodayPctBadge');
  dayPctEl.className = 'num ' + pnlClass(pnl.today_pnl);
  animateNumber(dayPctEl, pnl.today_pnl_pct, v => fmtPct(v, true));

  const hBody = document.getElementById('historyTableBody');
  const count = historyList ? historyList.length : 0;
  document.getElementById('histCount').textContent = count;
  hBody.innerHTML = '';
  if (count === 0) {
    hBody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--muted);">暂无确认成交记录</td></tr>`;
    return;
  }
  [...historyList].reverse().forEach(item => {
    const cls = pnlClass(item.total_pnl);
    const desc = item.trade_summary || '确认更新持仓';
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><strong>${item.saved_date}</strong></td>
      <td>${desc}</td>
      <td>${fmtMoney(item.net_invested)}</td>
      <td><strong>${fmtMoney(item.total_assets)}</strong></td>
      <td class="${cls}">${fmtMoney(item.total_pnl, true)}</td>
      <td class="${cls}">${fmtPct(item.total_pnl_pct, true)}</td>
    `;
    hBody.appendChild(tr);
  });
}

function renderOrder(order, historyList, animateSteps = false) {
  lastOrder = order;
  document.getElementById('asOfDate').textContent = order.as_of_date;
  renderKpiAndHistory(order.pnl, historyList);

  const e0 = animateSteps ? ' anim-enter' : '';
  const e1 = animateSteps ? ' anim-enter anim-d1' : '';
  const e2 = animateSteps ? ' anim-enter anim-d2' : '';
  const e3 = animateSteps ? ' anim-enter anim-d3' : '';

  const box = document.getElementById('planResultBox');
  if (order.status === 'EMPTY') {
    box.innerHTML = `<div class="status-banner status-warn${e0}">${order.headline}</div>`;
  } else {
    let bCls = 'status-ok';
    if (order.status === 'REBALANCE') bCls = 'status-warn';
    if (order.status === 'INITIAL_BUILD' || order.status === 'CASH_TOPUP_ONLY') bCls = 'status-buy';

    let html = `<div class="status-banner ${bCls}${e0}">${order.headline}</div>`;

    if (order.sells && order.sells.length > 0) {
      html += `<div class="step-card step-sell${e1}"><div class="step-head">第一步 · 先卖出释放资金</div>`;
      order.sells.forEach(s => {
        html += `<div class="action-item">
          <span>${s.code} ${s.name} <small style="color:var(--muted);">参考价 ¥${s.latest_price.toFixed(3)}</small></span>
          <span class="action-qty pnl-up">卖出 ${s.shares} 股（${s.lots} 手 · 约 ${fmtMoney(s.estimated_amount)}）</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (order.buys && order.buys.length > 0) {
      const headText = (order.sells && order.sells.length > 0)
        ? '第二步 · 再用可用资金买入'
        : '买入清单 · 在手机股票APP按整手委托';
      html += `<div class="step-card step-buy${e2}"><div class="step-head">${headText}</div>`;
      order.buys.forEach(b => {
        html += `<div class="action-item">
          <span>${b.code} ${b.name} <small style="color:var(--muted);">参考价 ¥${b.latest_price.toFixed(3)}</small></span>
          <span class="action-qty" style="color:var(--cobalt);">买入 ${b.shares} 股（${b.lots} 手 · 约 ${fmtMoney(b.estimated_amount)}）</span>
        </div>`;
      });
      html += `</div>`;
    }

    if (order.stop_alert_code && order.stop_alert_price) {
      html += `<div class="step-card step-alert${e2}">
        <div class="step-head">第三步 · 手机APP到价提醒</div>
        <div style="font-size:14px; font-weight:700;">
          请为 <strong>${order.stop_alert_code} ${order.stop_alert_name}</strong> 设置跌破提醒：
          <strong style="color:var(--coral); font-size:16px;">¥${order.stop_alert_price.toFixed(3)}</strong>。
          若月中某交易日下午 14:55 确认价格仍低于该数值，当日 15:05 收盘后打开本页面执行更换。
        </div>
      </div>`;
    }

    if (order.status !== 'HOLD_NO_ACTION') {
      html += `
      <div class="commit-footer${e3}">
        <div style="font-size:13px; font-weight:700;">
          成交后预计剩余现金 <strong>${fmtMoney(order.projected_cash)}</strong> · 累计本金记为 <strong>${fmtMoney(order.projected_net_invested)}</strong>
        </div>
        <button class="btn btn-coral" onclick="openCommitPop(event)">我已按单确认买入/卖出（记录新仓位并同步 Git）</button>

        <div class="popconfirm" id="commitPopBox" onclick="event.stopPropagation()">
          <div class="popconfirm-title">确认已完成交易并同步到 GitHub？</div>
          <div style="font-size:12px; font-weight:700; color:var(--muted); margin-bottom:6px;">成交后账上剩余零头现金（元）：</div>
          <input type="number" id="projCashInput" min="0" step="0.01" value="${order.projected_cash.toFixed(2)}" style="width:100%; text-align:left; margin-bottom:8px;">
          <label style="display:flex; align-items:center; gap:6px; font-size:12px; font-weight:800;">
            <input type="checkbox" id="pushGitChk" checked style="accent-color:var(--cobalt);">
            <span>同时 git commit & push 同步至远程仓库</span>
          </label>
          <div class="popconfirm-actions">
            <button class="btn-mini btn-mini-cancel" onclick="closeCommitPop()">取消</button>
            <button class="btn-mini btn-mini-ok" id="confirmPushBtn" onclick="confirmSaveProjected()">确定保存并推送</button>
          </div>
        </div>
      </div>`;
    }
    box.innerHTML = html;
  }

  const tbody = document.getElementById('compareTableBody');
  const tableBuilt = order.rows.length > 0 && document.getElementById('cmp_tr_' + order.rows[0].code) !== null;
  if (!tableBuilt) {
    tbody.innerHTML = '';
    order.rows.forEach(r => {
      const tr = document.createElement('tr');
      tr.id = 'cmp_tr_' + r.code;
      tr.innerHTML = `
        <td><strong>${r.code}</strong></td>
        <td id="cmp_name_${r.code}"></td>
        <td><span id="cmp_price_${r.code}">¥0.000</span> <span id="cmp_day_${r.code}"></span></td>
        <td id="cmp_cost_${r.code}">--</td>
        <td id="cmp_pnl_${r.code}">--</td>
        <td id="cmp_curr_${r.code}">0 (0.0%)</td>
        <td><strong id="cmp_tgt_${r.code}">0.0%</strong></td>
        <td><strong id="cmp_after_${r.code}">0 (0手)</strong></td>
        <td id="cmp_delta_${r.code}">不变</td>
      `;
      tbody.appendChild(tr);
    });
  }

  order.rows.forEach(r => {
    let deltaText = '不变';
    let deltaStyle = 'color:var(--muted);';
    if (r.delta_shares > 0) {
      deltaText = `+${r.delta_shares}股 (+${r.delta_shares/100}手)`;
      deltaStyle = 'color:var(--cobalt); font-weight:900;';
    } else if (r.delta_shares < 0) {
      deltaText = `${r.delta_shares}股 (${r.delta_shares/100}手)`;
      deltaStyle = 'color:var(--coral); font-weight:900;';
    }
    const dayCls = pnlClass(r.day_change_pct);
    const holdCls = pnlClass(r.holding_pnl);
    const isHeld = r.current_shares > 0;
    const heldTag = isHeld ? ` <span class="held-badge">持仓中</span>` : '';
    const costHtml = isHeld
      ? `¥${r.cost_price.toFixed(3)} <button class="tiny-link" style="margin-left:4px;" onclick="openCostPop(event, '${r.code}', '${r.name}', ${r.cost_price})">修改</button>`
      : '--';

    const tr = document.getElementById('cmp_tr_' + r.code);
    if (tr) tr.style.background = isHeld ? '#FFFDF6' : '';
    document.getElementById('cmp_name_' + r.code).innerHTML = `${r.name}${heldTag}`;
    animateNumber(document.getElementById('cmp_price_' + r.code), r.latest_price, v => '¥' + v.toFixed(3), 380);
    const dayEl = document.getElementById('cmp_day_' + r.code);
    dayEl.className = dayCls;
    dayEl.textContent = `(${fmtPct(r.day_change_pct)})`;
    document.getElementById('cmp_cost_' + r.code).innerHTML = costHtml;

    const pnlEl = document.getElementById('cmp_pnl_' + r.code);
    pnlEl.className = holdCls;
    if (isHeld) {
      animateNumber(pnlEl, r.holding_pnl, v => `${fmtMoney(v, true)} (${fmtPct(r.holding_pnl_pct)})`, 380);
    } else {
      delete pnlEl.dataset.numVal;
      pnlEl.textContent = '--';
    }

    document.getElementById('cmp_curr_' + r.code).textContent = `${r.current_shares} (${(r.current_weight*100).toFixed(1)}%)`;
    document.getElementById('cmp_tgt_' + r.code).textContent = `${(r.target_weight*100).toFixed(1)}%`;
    animateNumber(document.getElementById('cmp_after_' + r.code), r.after_shares, v => `${Math.round(v)} (${Math.round(v/100)}手)`, 360);
    const deltaEl = document.getElementById('cmp_delta_' + r.code);
    deltaEl.setAttribute('style', deltaStyle);
    deltaEl.textContent = deltaText;
  });
}

function closeAllPops() {
  closeCommitPop();
  closeBasePop();
  closeCostPop();
}
function openCommitPop(ev) {
  if (ev) ev.stopPropagation();
  closeBasePop();
  closeCostPop();
  const el = document.getElementById('commitPopBox');
  if (el) el.classList.add('open');
}
function closeCommitPop() {
  const el = document.getElementById('commitPopBox');
  if (el) el.classList.remove('open');
}
function toggleBasePop(ev) {
  if (ev) ev.stopPropagation();
  closeCommitPop();
  closeCostPop();
  const el = document.getElementById('basePopBox');
  if (!el) return;
  if (el.classList.contains('open')) {
    el.classList.remove('open');
  } else {
    document.getElementById('overrideInvestedInput').value =
      ((lastOrder && lastOrder.pnl) ? lastOrder.pnl.net_invested : 0).toFixed(2);
    el.classList.add('open');
  }
}
function closeBasePop() {
  const el = document.getElementById('basePopBox');
  if (el) el.classList.remove('open');
}
function openCostPop(ev, code, name, currCost) {
  if (ev) ev.stopPropagation();
  closeCommitPop();
  closeBasePop();
  editingCostCode = code;
  document.getElementById('costPopTitle').textContent = `校准 ${code} ${name} 成本单价（元）`;
  document.getElementById('costPopInput').value = Number(currCost).toFixed(3);
  document.getElementById('costPopBox').classList.add('open');
}
function closeCostPop() {
  const el = document.getElementById('costPopBox');
  if (el) el.classList.remove('open');
}

document.addEventListener('click', () => closeAllPops());
document.addEventListener('keydown', ev => {
  if (ev.key === 'Escape') closeAllPops();
});

async function confirmCostPrice() {
  if (!editingCostCode) return;
  const val = parseFloat(document.getElementById('costPopInput').value || '0');
  if (isNaN(val) || val <= 0) return;
  const curr = collectFormInputs();
  const overrides = {};
  overrides[editingCostCode] = val;
  setLoadingState(true, '正在同步成本单价...');
  const [res] = await Promise.all([
    fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: curr.holdings,
        available_cash: curr.available_cash,
        cost_prices_override: overrides,
        record_snapshot: false,
        push_git: true
      })
    }),
    waitMs(450)
  ]);
  const respData = await res.json();
  savedPortfolio = respData.portfolio;
  closeCostPop();
  setLoadingState(false, '', true);
  showToast(respData.git_sync ? respData.git_sync.message : '成本单价已更新');
  await computePlan(false);
}

async function confirmBaseInvested() {
  const val = parseFloat(document.getElementById('overrideInvestedInput').value || '0');
  const cleanVal = isNaN(val) || val < 0 ? 0 : val;
  const curr = collectFormInputs();
  setLoadingState(true, '正在同步累计本金...');
  const [res] = await Promise.all([
    fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: curr.holdings,
        available_cash: curr.available_cash,
        net_invested_capital: cleanVal,
        record_snapshot: false,
        push_git: true
      })
    }),
    waitMs(450)
  ]);
  const respData = await res.json();
  savedPortfolio = respData.portfolio;
  document.getElementById('addedCapInput').value = 0;
  closeBasePop();
  setLoadingState(false, '', true);
  showToast(respData.git_sync ? respData.git_sync.message : '累计投入总本金已校准');
  await computePlan(false);
}

async function loadInitialState() {
  const [res] = await Promise.all([fetch('/api/state'), waitMs(380)]);
  const data = await res.json();
  appSpecs = data.specs;
  latestQuotes = data.quotes;
  savedPortfolio = data.portfolio;
  document.getElementById('verText').textContent = data.version;
  document.getElementById('metricsBadge').textContent =
    `近12年年化 ${data.cagr_12y}% (回撤 ${data.mdd_12y}%) · 20年年化 ${data.cagr_20y}%`;
  if (savedPortfolio.updated_at) {
    document.getElementById('savedStamp').textContent =
      `已载入账本（上次同步：${savedPortfolio.updated_at}）`;
  }
  document.getElementById('cashInput').value = savedPortfolio.available_cash;
  document.getElementById('addedCapInput').value = 0;
  document.getElementById('bootOverlay').classList.add('done');
  renderHoldingsForm(appSpecs, savedPortfolio.holdings, latestQuotes);
  renderOrder(data.initial_order, savedPortfolio.history, true);
}

async function computePlan(showLoader = true) {
  if (showLoader && isBusy) return;
  const payload = collectFormInputs();
  if (showLoader) setLoadingState(true, '正在核算本月操作单...');
  const tasks = [
    fetch('/api/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })
  ];
  if (showLoader) tasks.push(waitMs(450));
  const [res] = await Promise.all(tasks);
  const data = await res.json();
  latestQuotes = data.quotes;
  savedPortfolio = data.portfolio;
  renderHoldingsForm(appSpecs, payload.holdings, latestQuotes);
  renderOrder(data.order, savedPortfolio.history, true);
  if (showLoader) setLoadingState(false);
}

async function manualRefreshQuotes(silent = false) {
  if (isBusy) return;
  secondsLeft = 60;
  const payload = collectFormInputs();
  setLoadingState(true, '正在拉取盘口最新报价...');
  const [res] = await Promise.all([
    fetch('/api/quotes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }),
    waitMs(500)
  ]);
  const data = await res.json();
  latestQuotes = data.quotes;
  savedPortfolio = data.portfolio;
  renderHoldingsForm(appSpecs, payload.holdings, latestQuotes);
  renderOrder(data.order, savedPortfolio.history, false);
  setLoadingState(false, '', !silent);
  if (!silent) showToast('已刷新盘口最新价格与盈亏');
}

async function saveManualInputs() {
  const curr = collectFormInputs();
  const effCash = Math.max(0, curr.available_cash + curr.added_capital);
  const baseInv = (savedPortfolio && savedPortfolio.net_invested_capital > 0)
    ? savedPortfolio.net_invested_capital + curr.added_capital
    : null;
  setLoadingState(true, '正在保存并推送到 GitHub...');
  const [res] = await Promise.all([
    fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: curr.holdings,
        available_cash: effCash,
        net_invested_capital: baseInv,
        record_snapshot: false,
        push_git: true
      })
    }),
    waitMs(500)
  ]);
  const respData = await res.json();
  savedPortfolio = respData.portfolio;
  document.getElementById('cashInput').value = savedPortfolio.available_cash;
  document.getElementById('addedCapInput').value = 0;
  const syncNote = respData.git_sync ? respData.git_sync.message : '本地已保存';
  document.getElementById('savedStamp').textContent =
    `${syncNote}（时间：${savedPortfolio.updated_at}）`;
  setLoadingState(false, '', true);
  showToast(syncNote);
  await computePlan(false);
}

async function confirmSaveProjected() {
  if (!lastOrder) return;
  const cashEl = document.getElementById('projCashInput');
  const cashVal = cashEl ? parseFloat(cashEl.value || '0') : lastOrder.projected_cash;
  const pushChk = document.getElementById('pushGitChk');
  const wantPush = pushChk ? pushChk.checked : true;
  const btn = document.getElementById('confirmPushBtn');
  if (btn) {
    btn.disabled = true;
    btn.textContent = wantPush ? '正在推送 Git...' : '正在保存...';
  }
  setLoadingState(true, wantPush ? '正在保存新仓位并推送 GitHub...' : '正在保存新仓位...');
  const [res] = await Promise.all([
    fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        holdings: lastOrder.projected_holdings,
        available_cash: isNaN(cashVal) || cashVal < 0 ? 0 : cashVal,
        net_invested_capital: lastOrder.projected_net_invested,
        record_snapshot: true,
        push_git: wantPush
      })
    }),
    waitMs(500)
  ]);
  const respData = await res.json();
  savedPortfolio = respData.portfolio;
  closeCommitPop();
  document.getElementById('cashInput').value = savedPortfolio.available_cash;
  document.getElementById('addedCapInput').value = 0;
  const syncNote = respData.git_sync ? respData.git_sync.message : '已归档最新持仓';
  document.getElementById('savedStamp').textContent =
    `${syncNote}（时间：${savedPortfolio.updated_at}）`;
  renderHoldingsForm(appSpecs, savedPortfolio.holdings, latestQuotes);
  setLoadingState(false, '', true);
  showToast(syncNote);
  await computePlan(false);
}

function isTradingSessionNow() {
  const now = new Date();
  const day = now.getDay();
  if (day === 0 || day === 6) return false;
  const mins = now.getHours() * 60 + now.getMinutes();
  return (mins >= 555 && mins <= 695) || (mins >= 775 && mins <= 910);
}

function fmtCountdown(sec) {
  return String(sec).padStart(2, '0') + 's';
}

function toggleAutoRefresh() {
  autoRefreshEnabled = !autoRefreshEnabled;
  secondsLeft = 60;
  const btn = document.getElementById('autoToggleBtn');
  btn.classList.toggle('paused', !autoRefreshEnabled);
  btn.title = autoRefreshEnabled
    ? '1分钟自动刷新已开启（点击暂停或开启）'
    : '1分钟自动刷新已暂停（点击重新开启）';
  document.getElementById('countdownText').textContent = autoRefreshEnabled ? fmtCountdown(60) : '已停';
}

function startPollingLoop() {
  if (timerHandle) clearInterval(timerHandle);
  timerHandle = setInterval(async () => {
    if (!autoRefreshEnabled) return;
    if (isBusy) return;
    secondsLeft -= 1;
    if (secondsLeft <= 0) {
      secondsLeft = 60;
      if (isTradingSessionNow()) {
        await manualRefreshQuotes(true);
      }
    }
    document.getElementById('countdownText').textContent = fmtCountdown(secondsLeft);
  }, 1000);
}

loadInitialState().then(() => startPollingLoop());
</script>
</body>
</html>
"""


class StrategyWebContext:
    def __init__(
        self,
        version: str = "v1.0",
        cache_dir: str = DEFAULT_CACHE_DIR,
        portfolio_path: str = DEFAULT_PORTFOLIO_PATH,
        use_live_quotes: bool = True,
    ) -> None:
        self.cfg: StrategyConfig = STRATEGY_REGISTRY[version]
        self.cache_dir = cache_dir
        self.portfolio_path = portfolio_path
        self.use_live_quotes = use_live_quotes
        self.bt: BacktestResult = run_backtest(load_dataset_20yr(cache_dir), self.cfg)
        self.m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "12y")
        self.m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "20y")
        self.latest_quotes: dict[str, QuoteItem] = fetch_quotes_with_cache_backup(
            self.cfg, self.cache_dir, use_live=self.use_live_quotes
        )

    def refresh_quotes(self) -> dict[str, QuoteItem]:
        self.latest_quotes = fetch_quotes_with_cache_backup(
            self.cfg, self.cache_dir, use_live=self.use_live_quotes
        )
        return self.latest_quotes

    def reload_daily_dataset(self) -> None:
        self.bt = run_backtest(load_dataset_20yr(self.cache_dir), self.cfg)
        self.m12 = evaluate_period(self.bt, "2015-01-01", "2026-12-31", "12y")
        self.m20 = evaluate_period(self.bt, "2007-01-04", "2026-12-31", "20y")
        self.refresh_quotes()

    def quotes_dict(self) -> dict[str, dict]:
        return {k: asdict(v) for k, v in self.latest_quotes.items()}

    def get_state_payload(self) -> dict:
        self.refresh_quotes()
        state = load_portfolio(self.cfg, self.portfolio_path)
        order = build_rebalance_order(
            self.bt,
            holdings=state.holdings,
            available_cash=state.available_cash,
            added_capital=0.0,
            saved_state=state,
            quotes=self.latest_quotes,
            cache_dir=self.cache_dir,
        )
        specs = [{"code": s.code, "name": s.name} for s in list_all_specs(self.cfg)]
        return {
            "version": self.cfg.version,
            "as_of_date": order.as_of_date,
            "cagr_12y": f"{self.m12.cagr * 100:.2f}",
            "mdd_12y": f"{self.m12.max_drawdown * 100:.2f}",
            "cagr_20y": f"{self.m20.cagr * 100:.2f}",
            "mdd_20y": f"{self.m20.max_drawdown * 100:.2f}",
            "specs": specs,
            "quotes": self.quotes_dict(),
            "portfolio": asdict(state),
            "initial_order": order.to_dict(),
        }


def create_http_server(
    host: str,
    port: int,
    ctx: StrategyWebContext,
) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _send_json(self, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            return json.loads(raw)

        def do_GET(self) -> None:
            if self.path == "/" or self.path.startswith("/?"):
                body = INDEX_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/state":
                self._send_json(ctx.get_state_payload())
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if self.path in ("/api/plan", "/api/quotes"):
                if self.path == "/api/quotes":
                    ctx.refresh_quotes()
                data = self._read_json_body()
                state = load_portfolio(ctx.cfg, ctx.portfolio_path)
                order = build_rebalance_order(
                    ctx.bt,
                    holdings=data.get("holdings", state.holdings),
                    available_cash=float(data.get("available_cash", state.available_cash)),
                    added_capital=float(data.get("added_capital", 0.0)),
                    saved_state=state,
                    quotes=ctx.latest_quotes,
                    cache_dir=ctx.cache_dir,
                )
                self._send_json(
                    {
                        "quotes": ctx.quotes_dict(),
                        "portfolio": asdict(state),
                        "order": order.to_dict(),
                    }
                )
                return
            if self.path == "/api/save":
                data = self._read_json_body()
                exec_prices = {code: q.price for code, q in ctx.latest_quotes.items()}
                raw_net = data.get("net_invested_capital")
                net_arg = float(raw_net) if raw_net is not None else None
                saved = save_portfolio(
                    ctx.cfg,
                    holdings=data.get("holdings", {}),
                    available_cash=float(data.get("available_cash", 0.0)),
                    path=ctx.portfolio_path,
                    net_invested_capital=net_arg,
                    execution_prices=exec_prices,
                    cost_prices_override=data.get("cost_prices_override"),
                    record_snapshot=bool(data.get("record_snapshot", False)),
                )
                if bool(data.get("push_git", False)):
                    git_res = sync_portfolio_to_git(ctx.portfolio_path)
                else:
                    git_res = GitSyncResult(synced=False, message="已保存至本地文件（未勾选 Git 推送）")
                self._send_json({"portfolio": asdict(saved), "git_sync": asdict(git_res)})
                return
            if self.path == "/api/refresh":
                ctx.reload_daily_dataset()
                as_of = ctx.bt.prices.index[-1].strftime("%Y-%m-%d")
                self._send_json({"as_of_date": as_of, "quotes": ctx.quotes_dict()})
                return
            self.send_response(404)
            self.end_headers()

    return ThreadingHTTPServer((host, port), Handler)


def launch_web_app(
    version: str = "v1.0",
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    portfolio_path: str = DEFAULT_PORTFOLIO_PATH,
) -> None:
    ctx = StrategyWebContext(version=version, portfolio_path=portfolio_path)
    server = create_http_server(host, port, ctx)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"策略可视化操作台已启动，浏览器访问地址: {url}")
    print("保持本窗口开启即可使用，关闭本窗口即停止本地网页服务。")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    server.serve_forever()
