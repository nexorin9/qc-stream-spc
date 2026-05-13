"""
EWMA统计引擎
Exponentially Weighted Moving Average (指数加权移动平均) 流式检测
"""
import math
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class EWMAResult:
    """EWMA更新结果"""
    ewma_value: float      # 当前EWMA值
    z_score: float         # Z分数 (ewma_value - mu0) / sigma_adj
    is_breach: bool        # 是否突破控制限
    observation_count: int # 当前观测数量


class EWMAEngine:
    """
    EWMA 指数加权移动平均引擎

    EWMA_t = λ * x_t + (1-λ) * EWMA_{t-1}

    控制限: μ ± L * σ * sqrt(λ/(2-λ))

    其中 L 通常为 3（对应3σ控制限）
    """

    def __init__(self, lambda_: float = 0.2, mu0: float = 0.0, sigma: float = 1.0, l: float = 3.0):
        """
        初始化EWMA引擎

        Args:
            lambda_: 平滑系数 λ ∈ (0, 1]，值越小对历史数据越敏感
            mu0: 中心线（目标值/均值）
            sigma: 标准差
            l: 控制限系数（默认3，对应3σ）
        """
        # 参数校验
        if not (0 < lambda_ <= 1):
            raise ValueError(f"lambda_ 必须 ∈ (0, 1], 当前值: {lambda_}")
        if sigma <= 0:
            raise ValueError(f"sigma 必须 > 0, 当前值: {sigma}")
        if l <= 0:
            raise ValueError(f"l 必须 > 0, 当前值: {l}")

        self.lambda_ = lambda_
        self.mu0 = mu0
        self.sigma = sigma
        self.l = l

        # 流式状态
        self._ewma: Optional[float] = None
        self._count: int = 0

        # 计算EWMA的标准差调整因子
        # Var(EWMA_t) = σ² * λ/(2-λ) * [1 - (1-λ)^(2t)]
        # 当t较大时，趋近于 σ² * λ/(2-λ)
        self._sigma_ewma_asymptotic = sigma * self._compute_lambda_factor()

    def _compute_lambda_factor(self) -> float:
        """计算 λ/(2-λ) 并开平方根 -> sqrt(λ/(2-λ))"""
        return math.sqrt(self.lambda_ / (2 - self.lambda_))

    def reset(self) -> None:
        """重置引擎状态"""
        self._ewma = None
        self._count = 0

    def update(self, value: float) -> EWMAResult:
        """
        更新EWMA统计量

        Args:
            value: 新观测值

        Returns:
            EWMAResult: 包含当前EWMA值、Z分数、是否突破控制限
        """
        if not isinstance(value, (int, float)):
            raise ValueError(f"value 必须是数值类型，当前类型: {type(value)}")

        self._count += 1

        if self._ewma is None:
            # 第一个观测值直接作为EWMA初始值
            self._ewma = value
        else:
            # EWMA_t = λ * x_t + (1-λ) * EWMA_{t-1}
            self._ewma = self.lambda_ * value + (1 - self.lambda_) * self._ewma

        # 计算调整后的标准差（有限样本情况）
        # Var(EWMA_t) = σ² * λ/(2-λ) * [1 - (1-λ)^(2t)]
        decay_factor = 1 - (1 - self.lambda_) ** (2 * self._count)
        sigma_ewma = self.sigma * self._compute_lambda_factor() * decay_factor

        # Z分数: (EWMA - μ0) / σ_ewma
        # 使用渐近标准差作为近似（更稳定的检测）
        z_score = (self._ewma - self.mu0) / self._sigma_ewma_asymptotic if self._sigma_ewma_asymptotic > 0 else 0.0

        # 判断是否突破控制限
        # 控制限 = μ0 ± l * σ * sqrt(λ/(2-λ))
        ucl = self.mu0 + self.l * self._sigma_ewma_asymptotic
        lcl = self.mu0 - self.l * self._sigma_ewma_asymptotic
        is_breach = self._ewma > ucl or self._ewma < lcl

        return EWMAResult(
            ewma_value=self._ewma,
            z_score=z_score,
            is_breach=is_breach,
            observation_count=self._count
        )

    @property
    def current_ewma(self) -> Optional[float]:
        """获取当前EWMA值"""
        return self._ewma

    @property
    def observation_count(self) -> int:
        """获取当前观测数量"""
        return self._count

    def get_control_limits(self) -> Tuple[float, float]:
        """
        获取控制限（上控限和下控限）

        Returns:
            (UCL, LCL): 上控制限和下控制限
        """
        ucl = self.mu0 + self.l * self._sigma_ewma_asymptotic
        lcl = self.mu0 - self.l * self._sigma_ewma_asymptotic
        return (ucl, lcl)

    def to_dict(self) -> dict:
        """序列化当前状态"""
        return {
            'lambda_': self.lambda_,
            'mu0': self.mu0,
            'sigma': self.sigma,
            'l': self.l,
            'ewma_value': self._ewma,
            'observation_count': self._count,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'EWMAEngine':
        """从字典恢复引擎状态"""
        engine = cls(
            lambda_=data['lambda_'],
            mu0=data['mu0'],
            sigma=data['sigma'],
            l=data['l']
        )
        engine._ewma = data.get('ewma_value')
        engine._count = data.get('observation_count', 0)
        return engine


if __name__ == '__main__':
    # 简单演示
    import math

    print("=== EWMA 引擎演示 ===")
    print("场景: 正常值(μ=100, σ=5) 连续观测，然后出现均值漂移(μ→110)")
    print()

    engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=5, l=3)
    ucl, lcl = engine.get_control_limits()
    print(f"控制限: UCL={ucl:.2f}, LCL={lcl:.2f}")
    print()

    # 前20个正常值
    print("前20个正常值:")
    for i in range(1, 21):
        value = 100 + (hash(str(i)) % 10 - 5) * 0.5  # 围绕100波动
        result = engine.update(value)
        status = "⚠️ 突破!" if result.is_breach else "正常"
        print(f"  观测{i:2d}: value={value:6.2f}, EWMA={result.ewma_value:6.2f}, Z={result.z_score:6.2f}, {status}")

    print()
    print("连续10个漂移值(μ=110):")
    # 重置引擎重新开始
    engine.reset()
    for i in range(1, 11):
        value = 110 + (hash(str(i)) % 10 - 5) * 0.5  # 围绕110波动
        result = engine.update(value)
        status = "⚠️ 突破!" if result.is_breach else "正常"
        print(f"  观测{i:2d}: value={value:6.2f}, EWMA={result.ewma_value:6.2f}, Z={result.z_score:6.2f}, {status}")

    print()
    print("=== Z分数随漂移累积而上升 ===")
    print("验证: 当 process mean 漂移时，EWMA Z分数应该持续上升并最终触发告警")