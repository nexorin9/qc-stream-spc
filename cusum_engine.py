"""
CUSUM统计引擎
Cumulative Sum Control Chart (累积和控制图) 流式检测
"""
import math
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class CUSUMResult:
    """CUSUM更新结果"""
    cusum_plus: float       # 正向累积和 Cu（追踪正向偏移）
    cusum_minus: float      # 负向累积和 Cd（追踪负向偏移）
    is_breach: bool         # 是否突破控制限
    breach_type: Optional[str]  # 突破类型: 'upper' / 'lower' / None
    observation_count: int  # 当前观测数量


class CUSUMEngine:
    """
    CUSUM 累积和控制图引擎

    CUSUM (Cumulative Sum Control Chart) 追踪观测值与目标值的累积偏差

    双向CUSUM:
    - Cu (upper): 追踪正向偏移 (x > μ0 + k)
    - Cd (lower): 追踪负向偏移 (x < μ0 - k)

    控制限 h: 通常设为 4-5（对应 4-5σ）

    告警条件: Cu > h 或 Cd > h
    """

    def __init__(self, mu0: float = 0.0, sigma: float = 1.0, k: float = 0.5, h: float = 5.0):
        """
        初始化CUSUM引擎

        Args:
            mu0: 中心线（目标值/均值）
            sigma: 标准差
            k: 偏移检测敏感度参数（通常设为 0.5 或 1.0）
                - k 值越大，对小偏移越不敏感
                - k 越小（接近0），对小偏移越敏感
            h: 控制限（通常设为 4 或 5）
                - h 越大，误报率越低但检测延迟越高
                - h 越小，检测越快但误报率上升
        """
        # 参数校验
        if sigma <= 0:
            raise ValueError(f"sigma 必须 > 0, 当前值: {sigma}")
        if k < 0:
            raise ValueError(f"k 必须 >= 0, 当前值: {k}")
        if h <= 0:
            raise ValueError(f"h 必须 > 0, 当前值: {h}")

        self.mu0 = mu0
        self.sigma = sigma
        self.k = k
        self.h = h

        # 流式状态
        self._cu: float = 0.0   # 正向累积和
        self._cd: float = 0.0   # 负向累积和
        self._count: int = 0

    def reset(self) -> None:
        """重置引擎状态"""
        self._cu = 0.0
        self._cd = 0.0
        self._count = 0

    def update(self, value: float) -> CUSUMResult:
        """
        更新CUSUM统计量

        Args:
            value: 新观测值

        Returns:
            CUSUMResult: 包含 Cu、Cd、是否突破控制限、突破类型
        """
        if not isinstance(value, (int, float)):
            raise ValueError(f"value 必须是数值类型，当前类型: {type(value)}")

        self._count += 1

        # 计算与目标值的偏差
        deviation = value - self.mu0

        # CUSUM 递归公式:
        # Cu_t = max(0, Cu_{t-1} + x_t - μ0 - k)
        # Cd_t = max(0, Cd_{t-1} + μ0 - k - x_t)

        # 正向累积和（检测正向偏移）
        self._cu = max(0, self._cu + deviation - self.k)

        # 负向累积和（检测负向偏移）
        self._cd = max(0, self._cd - deviation - self.k)

        # 判断是否突破控制限
        is_breach = False
        breach_type = None

        if self._cu > self.h:
            is_breach = True
            breach_type = 'upper'
        elif self._cd > self.h:
            is_breach = True
            breach_type = 'lower'

        return CUSUMResult(
            cusum_plus=self._cu,
            cusum_minus=self._cd,
            is_breach=is_breach,
            breach_type=breach_type,
            observation_count=self._count
        )

    @property
    def current_cusum_plus(self) -> float:
        """获取当前正向CUSUM值"""
        return self._cu

    @property
    def current_cusum_minus(self) -> float:
        """获取当前负向CUSUM值"""
        return self._cd

    @property
    def observation_count(self) -> int:
        """获取当前观测数量"""
        return self._count

    def get_control_limit(self) -> float:
        """
        获取控制限

        Returns:
            h: 控制限值
        """
        return self.h

    def to_dict(self) -> dict:
        """序列化当前状态"""
        return {
            'mu0': self.mu0,
            'sigma': self.sigma,
            'k': self.k,
            'h': self.h,
            'cusum_plus': self._cu,
            'cusum_minus': self._cd,
            'observation_count': self._count,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'CUSUMEngine':
        """从字典恢复引擎状态"""
        engine = cls(
            mu0=data['mu0'],
            sigma=data['sigma'],
            k=data['k'],
            h=data['h']
        )
        engine._cu = data.get('cusum_plus', 0.0)
        engine._cd = data.get('cusum_minus', 0.0)
        engine._count = data.get('observation_count', 0)
        return engine


if __name__ == '__main__':
    print("=== CUSUM 引擎演示 ===")
    print("场景: 正常值(μ=100, σ=5) 连续观测，然后出现均值漂移(μ→105)")
    print()

    # 参数: k=0.5 (半 sigma), h=5 (5σ控制限)
    engine = CUSUMEngine(mu0=100, sigma=5, k=0.5, h=5)
    print(f"CUSUM参数: μ0={engine.mu0}, σ={engine.sigma}, k={engine.k}, h={engine.h}")
    print()

    # 前20个正常值
    print("前20个正常值:")
    import random
    random.seed(42)
    for i in range(1, 21):
        value = 100 + random.gauss(0, 5)  # N(100, 5)
        result = engine.update(value)
        status = "⚠️ 突破!" if result.is_breach else "正常"
        print(f"  观测{i:2d}: value={value:6.2f}, Cu={result.cusum_plus:6.2f}, Cd={result.cusum_minus:6.2f}, {status}")

    print()
    print("连续15个漂移值(μ=105):")
    engine.reset()
    random.seed(100)
    for i in range(1, 16):
        value = 105 + random.gauss(0, 5)  # N(105, 5), 漂移了1个sigma
        result = engine.update(value)
        status = "⚠️ 突破!" if result.is_breach else "正常"
        print(f"  观测{i:2d}: value={value:6.2f}, Cu={result.cusum_plus:6.2f}, Cd={result.cusum_minus:6.2f}, {status}")

    print()
    print("=== 验证：CUSUM在检测持续性偏移时比单独看每个值更敏感 ===")