import argparse
from strategy import (
    STRATEGY_REGISTRY,
    evaluate_period,
    generate_execution_plan,
    load_dataset_20yr,
    run_backtest,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="A股场内ETF投资策略回测与月度执行指令生成工具")
    parser.add_argument("--version", type=str, default="v1.0", choices=list(STRATEGY_REGISTRY.keys()), help="策略版本号")
    parser.add_argument("--money", type=float, default=0.0, help="投入总本金元数，例如 100000")
    parser.add_argument("--held", type=str, default="", help="当前手里持有的顺势代码(159915或518880)")
    parser.add_argument("--trades", action="store_true", help="输出最近10年全部顺势买卖记录")
    args = parser.parse_args()

    cfg = STRATEGY_REGISTRY[args.version]
    df_rets = load_dataset_20yr()
    bt = run_backtest(df_rets, cfg)

    segments = [
        evaluate_period(bt, "2007-01-04", "2016-12-31", "更前面10年: 2007-2016"),
        evaluate_period(bt, "2015-01-01", "2026-12-31", "最近12年:   2015-2026"),
        evaluate_period(bt, "2007-01-04", "2026-12-31", "完整20年:   2007-2026"),
    ]

    print(f"==================== 20年历史回测成绩核验 (策略版本 {cfg.version}) ====================")
    for seg in segments:
        print(f"[{seg.label}] ({seg.start_date} ~ {seg.end_date})")
        print(
            f"  年化收益率: {seg.cagr*100:5.2f}% | 最大回撤: {seg.max_drawdown*100:6.2f}% | "
            f"夏普比率: {seg.sharpe:.2f} | 盈利年份: {seg.win_years}/{seg.total_years} | "
            f"滚动1年胜率: {seg.rolling_1y_win_rate*100:.1f}%"
        )

    if args.trades:
        recent_rounds = [r for r in bt.trade_rounds if r.entry_date >= "2017-01-01"]
        print(f"\n==================== 最近10年顺势买卖记录 (共 {len(recent_rounds)} 轮) ====================")
        for idx, r in enumerate(recent_rounds, 1):
            adj_text = " / ".join(r.adjustments) if r.adjustments else "无"
            print(
                f"  {idx:2d} | {r.code} {r.name:<6} | 买入:{r.entry_date} (占比{r.entry_weight*100:4.1f}%) | "
                f"卖出:{r.exit_date} ({r.exit_reason}) | 品种涨跌:{r.asset_return*100:+6.2f}% | 中途调整:{adj_text}"
            )

    plan = generate_execution_plan(bt, capital=args.money, user_held_code=args.held.strip())
    print(f"\n================ 最终执行指令 (基于 {plan.as_of_date} 最新收盘数据) ================")
    for line in plan.lines:
        if plan.capital > 0.0:
            print(
                f"  {line.code} {line.name:<7} : {line.target_weight*100:5.1f}%  --> "
                f"约买入 {line.suggested_shares:6d} 股 ({line.suggested_lots:3d} 手, 约 {line.estimated_amount:8.0f} 元) | {line.note}"
            )
        else:
            print(f"  {line.code} {line.name:<7} : {line.target_weight*100:5.1f}%  | {line.note}")
    print("  (若顺势品种代码与上月相同，且账户现有占比与上述百分比相差不到10%，无需交易)")


if __name__ == "__main__":
    main()
