from dataclasses import dataclass, field


@dataclass(frozen=True)
class AssetSpec:
    code: str
    name: str
    exchange_prefix: str


@dataclass(frozen=True)
class StrategyConfig:
    version: str
    core_dividend: AssetSpec
    core_dividend_weight: float
    trend_candidates: tuple[AssetSpec, ...]
    defensive_bond: AssetSpec
    trend_window: int
    vol_window: int
    target_vol: float
    vol_floor: float
    max_total_risk_weight: float
    switch_buffer: float
    drift_tolerance: float
    stop_ma_ratio: float
    cost_bps: float
    trading_days_per_year: int = 243

    @property
    def max_trend_weight(self) -> float:
        return round(self.max_total_risk_weight - self.core_dividend_weight, 6)


V1_0_CONFIG = StrategyConfig(
    version="v1.0",
    core_dividend=AssetSpec(code="512890", name="红利低波ETF", exchange_prefix="sh"),
    core_dividend_weight=0.15,
    trend_candidates=(
        AssetSpec(code="159915", name="创业板ETF", exchange_prefix="sz"),
        AssetSpec(code="518880", name="黄金ETF", exchange_prefix="sh"),
    ),
    defensive_bond=AssetSpec(code="511220", name="城投债ETF", exchange_prefix="sh"),
    trend_window=40,
    vol_window=20,
    target_vol=0.10,
    vol_floor=0.08,
    max_total_risk_weight=0.70,
    switch_buffer=0.02,
    drift_tolerance=0.10,
    stop_ma_ratio=0.985,
    cost_bps=5.0,
)

STRATEGY_REGISTRY: dict[str, StrategyConfig] = {
    "v1.0": V1_0_CONFIG,
}
