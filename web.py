import argparse
from strategy.config import STRATEGY_REGISTRY
from strategy.portfolio import DEFAULT_PORTFOLIO_PATH
from strategy.webapp import launch_web_app


def main() -> None:
    parser = argparse.ArgumentParser(description="启动A股场内ETF策略本地可视化网页操作台")
    parser.add_argument("--version", type=str, default="v1.0", choices=list(STRATEGY_REGISTRY.keys()), help="策略版本号")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="本地监听地址")
    parser.add_argument("--port", type=int, default=8765, help="本地监听端口(填0则自动分配空闲端口)")
    parser.add_argument("--portfolio", type=str, default=DEFAULT_PORTFOLIO_PATH, help="本地持仓账本JSON文件路径")
    parser.add_argument("--no-browser", action="store_true", help="启动时不自动弹出浏览器")
    args = parser.parse_args()
    launch_web_app(
        version=args.version,
        host=args.host,
        port=args.port,
        open_browser=not args.no_browser,
        portfolio_path=args.portfolio,
    )


if __name__ == "__main__":
    main()
