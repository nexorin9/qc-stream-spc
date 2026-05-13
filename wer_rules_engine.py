"""
Western Electric Rules (WER) 告警规则引擎

WER规则:
- 规则1: 连续1点超出μ±3σ
- 规则2: 连续2点在μ±2σ外
- 规则3: 连续4点在μ±1σ外
- 规则4: 连续8点在中心线同一侧

参考: Western Electric Company 1956 Rules (SPC圣经)
"""
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any


@dataclass
class WERResult:
    """WER规则检查结果"""
    is_alarm: bool                      # 是否有告警（任一规则触发）
    triggered_rules: List[str]          # 触发的规则列表
    rule_statuses: Dict[str, bool]      # 每条规则的当前状态
    observation_count: int              # 当前观测数量


class WERRulesEngine:
    """
    Western Electric Rules (WER) 告警规则引擎

    维护最近N个观测值（动态窗口），检查4条告警规则
    """

    # 规则名称常量
    RULE_1 = "R1_single_beyond_3sigma"    # 1点超出μ±3σ
    RULE_2 = "R2_two_of_three_beyond_2sigma"  # 2点都在μ±2σ外
    RULE_3 = "R3_four_of_five_beyond_1sigma"  # 4点都在μ±1σ外
    RULE_4 = "R4_eight_consecutive_one_side"  # 8点在同一侧

    def __init__(self, mu0: float = 0.0, sigma: float = 1.0):
        """
        初始化WER规则引擎

        Args:
            mu0: 中心线（目标值）
            sigma: 标准差
        """
        # 参数校验
        if sigma <= 0:
            raise ValueError(f"sigma 必须 > 0, 当前值: {sigma}")

        self.mu0 = mu0
        self.sigma = sigma

        # 观测历史（动态扩容的列表）
        self._observations: List[float] = []

        # 各规则的计数状态
        self._rule1_count = 0   # 用于规则2：连续2点在μ±2σ外
        self._rule2_zone_count = 0  # 用于规则3：连续4点在μ±1σ外
        self._rule4_consecutive_count = 0  # 用于规则4：连续同一侧

    def reset(self) -> None:
        """重置引擎状态"""
        self._observations.clear()
        self._rule1_count = 0
        self._rule2_zone_count = 0
        self._rule4_consecutive_count = 0

    def add_observation(self, value: float) -> WERResult:
        """
        添加观测值并检查所有规则

        Args:
            value: 新观测值

        Returns:
            WERResult: 包含告警状态和触发规则
        """
        if not isinstance(value, (int, float)):
            raise ValueError(f"value 必须是数值类型，当前类型: {type(value)}")

        self._observations.append(value)
        obs_count = len(self._observations)

        # 计算各控制限
        ucl_3sigma = self.mu0 + 3 * self.sigma
        lcl_3sigma = self.mu0 - 3 * self.sigma
        ucl_2sigma = self.mu0 + 2 * self.sigma
        lcl_2sigma = self.mu0 - 2 * self.sigma
        ucl_1sigma = self.mu0 + self.sigma
        lcl_1sigma = self.mu0 - self.sigma

        # 各规则触发状态
        rule1_triggered = False
        rule2_triggered = False
        rule3_triggered = False
        rule4_triggered = False

        # === 规则1: 1点超出μ±3σ ===
        if value > ucl_3sigma or value < lcl_3sigma:
            rule1_triggered = True

        # === 规则2: 2点都在μ±2σ外 ===
        # 需要检查最近2个点是否都在±2σ之外
        if obs_count >= 2:
            last_two = self._observations[-2:]
            if all(v > ucl_2sigma or v < lcl_2sigma for v in last_two):
                rule2_triggered = True

        # === 规则3: 4点都在μ±1σ外 ===
        # 需要检查最近4个点是否都在±1σ之外
        if obs_count >= 4:
            last_four = self._observations[-4:]
            if all(v > ucl_1sigma or v < lcl_1sigma for v in last_four):
                rule3_triggered = True

        # === 规则4: 8点在中心线同一侧 ===
        if obs_count >= 8:
            last_eight = self._observations[-8:]
            # 检查是否全部大于mu0（在上侧）或全部小于mu0（在下侧）
            if all(v > self.mu0 for v in last_eight) or all(v < self.mu0 for v in last_eight):
                rule4_triggered = True

        # 汇总结果
        triggered_rules = []
        if rule1_triggered:
            triggered_rules.append(self.RULE_1)
        if rule2_triggered:
            triggered_rules.append(self.RULE_2)
        if rule3_triggered:
            triggered_rules.append(self.RULE_3)
        if rule4_triggered:
            triggered_rules.append(self.RULE_4)

        rule_statuses = {
            self.RULE_1: rule1_triggered,
            self.RULE_2: rule2_triggered,
            self.RULE_3: rule3_triggered,
            self.RULE_4: rule4_triggered,
        }

        is_alarm = len(triggered_rules) > 0

        return WERResult(
            is_alarm=is_alarm,
            triggered_rules=triggered_rules,
            rule_statuses=rule_statuses,
            observation_count=obs_count
        )

    @property
    def observations(self) -> List[float]:
        """获取所有观测值（只读）"""
        return self._observations.copy()

    def get_recent_observations(self, n: int) -> List[float]:
        """
        获取最近n个观测值

        Args:
            n: 需要获取的数量

        Returns:
            最近n个观测值（如果不足n个，返回全部）
        """
        return self._observations[-n:] if n <= len(self._observations) else self._observations.copy()

    def get_statistics(self) -> Dict[str, Any]:
        """
        获取当前统计信息

        Returns:
            包含观测数量、最近值、各规则状态等
        """
        if not self._observations:
            return {
                'observation_count': 0,
                'recent_values': [],
                'mu0': self.mu0,
                'sigma': self.sigma,
                'rule_statuses': {self.RULE_1: False, self.RULE_2: False, self.RULE_3: False, self.RULE_4: False}
            }

        return {
            'observation_count': len(self._observations),
            'recent_values': self._observations[-5:],  # 最近5个值
            'mu0': self.mu0,
            'sigma': self.sigma,
            'rule_statuses': {
                self.RULE_1: self._check_rule1(),
                self.RULE_2: self._check_rule2(),
                self.RULE_3: self._check_rule3(),
                self.RULE_4: self._check_rule4(),
            }
        }

    def _check_rule1(self) -> bool:
        """检查规则1当前状态"""
        if not self._observations:
            return False
        latest = self._observations[-1]
        return latest > self.mu0 + 3 * self.sigma or latest < self.mu0 - 3 * self.sigma

    def _check_rule2(self) -> bool:
        """检查规则2当前状态"""
        if len(self._observations) < 2:
            return False
        last_two = self._observations[-2:]
        ucl = self.mu0 + 2 * self.sigma
        lcl = self.mu0 - 2 * self.sigma
        return all(v > ucl or v < lcl for v in last_two)

    def _check_rule3(self) -> bool:
        """检查规则3当前状态"""
        if len(self._observations) < 4:
            return False
        last_four = self._observations[-4:]
        ucl = self.mu0 + self.sigma
        lcl = self.mu0 - self.sigma
        return all(v > ucl or v < lcl for v in last_four)

    def _check_rule4(self) -> bool:
        """检查规则4当前状态"""
        if len(self._observations) < 8:
            return False
        last_eight = self._observations[-8:]
        return all(v > self.mu0 for v in last_eight) or all(v < self.mu0 for v in last_eight)

    def to_dict(self) -> dict:
        """序列化当前状态"""
        return {
            'mu0': self.mu0,
            'sigma': self.sigma,
            'observations': self._observations.copy(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'WERRulesEngine':
        """从字典恢复引擎状态"""
        engine = cls(mu0=data['mu0'], sigma=data['sigma'])
        for obs in data.get('observations', []):
            engine.add_observation(obs)
        return engine

    def __repr__(self) -> str:
        obs_count = len(self._observations)
        status = self.get_statistics()
        rule_str = ", ".join([f"{k.split('_')[1]}: {'触发' if v else '正常'}" for k, v in status['rule_statuses'].items()])
        return f"WERRulesEngine(n={obs_count}, {rule_str})"


if __name__ == '__main__':
    print("=== Western Electric Rules 引擎演示 ===")
    print()

    engine = WERRulesEngine(mu0=100, sigma=5)

    # 模拟数据：正常波动
    print("阶段1: 正常波动（20个点，μ=100）")
    import random
    random.seed(42)

    for i in range(20):
        value = 100 + random.gauss(0, 5)
        result = engine.add_observation(value)
        if result.is_alarm:
            print(f"  观测{i+1:2d}: value={value:6.2f} -> 告警! 触发: {result.triggered_rules}")
        else:
            print(f"  观测{i+1:2d}: value={value:6.2f} -> 正常")

    print()
    print(f"当前状态: {engine}")
    print()

    # 重置并测试规则4（8点同一侧）
    print("阶段2: 测试规则4 - 连续8点上升")
    engine.reset()
    random.seed(200)
    values = [100, 101, 102, 103, 104, 105, 106, 107, 108]
    for i, value in enumerate(values):
        result = engine.add_observation(value)
        status = "告警!" if result.is_alarm else "正常"
        print(f"  观测{i+1}: value={value} -> {status} 触发: {result.triggered_rules}")

    print()
    print(f"最终状态: {engine}")

    print()
    print("=== 各规则触发条件 ===")
    print("规则1: 1点超出 μ±3σ (即 >115 或 <85)")
    print("规则2: 连续2点都在 μ±2σ 外 (即 >110 或 <90)")
    print("规则3: 连续4点都在 μ±1σ 外 (即 >101 或 <99)")
    print("规则4: 连续8点都在中心线同一侧")