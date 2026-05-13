"""
流式SPC引擎整合器
整合EWMA引擎、CUSUM引擎、WER规则引擎为统一接口
支持双模式切换（EWMA模式/CUSUM模式）
"""
from dataclasses import dataclass
from typing import Optional, Dict, Any, Union
from enum import Enum

from ewma_engine import EWMAEngine, EWMAResult
from cusum_engine import CUSUMEngine, CUSUMResult
from wer_rules_engine import WERRulesEngine, WERResult


class SPCMode(Enum):
    """SPC模式枚举"""
    EWMA = "ewma"
    CUSUM = "cusum"


@dataclass
class SPCStreamResult:
    """流式SPC引擎统一输出结果"""
    mode: str                           # 当前模式: 'ewma' 或 'cusum'
    # EWMA结果（EWMA模式时）
    ewma_result: Optional[EWMAResult] = None
    # CUSUM结果（CUSUM模式时）
    cusum_result: Optional[CUSUMResult] = None
    # WER规则结果（两种模式都适用）
    wer_result: Optional[WERResult] = None
    # 综合告警状态
    is_alarm: bool = False
    # 告警严重程度: 0=正常, 1=INFO, 2=WARNING, 3=CRITICAL
    alarm_level: int = 0
    # 触发规则数
    triggered_rule_count: int = 0


class SPCStreamEngine:
    """
    流式SPC引擎整合器

    统一接口整合EWMA/CUSUM双模式和WER告警规则
    支持模式切换、参数配置、状态序列化
    """

    def __init__(
        self,
        mode: str = 'ewma',
        # EWMA参数
        lambda_: float = 0.2,
        ewma_mu0: float = 0.0,
        ewma_sigma: float = 1.0,
        ewma_l: float = 3.0,
        # CUSUM参数
        cusum_mu0: float = 0.0,
        cusum_sigma: float = 1.0,
        cusum_k: float = 0.5,
        cusum_h: float = 5.0,
    ):
        """
        初始化SPC流式引擎

        Args:
            mode: 模式选择，'ewma' 或 'cusum'
            # EWMA参数
            lambda_: EWMA平滑系数 (0, 1]
            ewma_mu0: EWMA中心线
            ewma_sigma: EWMA标准差
            ewma_l: EWMA控制限系数（默认3）
            # CUSUM参数
            cusum_mu0: CUSUM中心线
            cusum_sigma: CUSUM标准差
            cusum_k: CUSUM偏移检测敏感度
            cusum_h: CUSUM控制限
        """
        # 参数校验
        if mode not in ('ewma', 'cusum'):
            raise ValueError(f"mode 必须是 'ewma' 或 'cusum', 当前值: {mode}")

        self._mode = mode

        # 初始化EWMA引擎
        self._ewma_engine = EWMAEngine(
            lambda_=lambda_,
            mu0=ewma_mu0,
            sigma=ewma_sigma,
            l=ewma_l
        )

        # 初始化CUSUM引擎
        self._cusum_engine = CUSUMEngine(
            mu0=cusum_mu0,
            sigma=cusum_sigma,
            k=cusum_k,
            h=cusum_h
        )

        # WER引擎使用EWMA参数（mu0和sigma共用）
        # 因为WER是基于原始观测值的规则，应用于EWMA/CUSUM的输出
        # 这里mu0和sigma指的是输入数据的统计特征
        self._wer_engine = WERRulesEngine(mu0=ewma_mu0, sigma=ewma_sigma)

        # 保存参数（便于序列化）
        self._params = {
            'mode': mode,
            'lambda_': lambda_,
            'ewma_mu0': ewma_mu0,
            'ewma_sigma': ewma_sigma,
            'ewma_l': ewma_l,
            'cusum_mu0': cusum_mu0,
            'cusum_sigma': cusum_sigma,
            'cusum_k': cusum_k,
            'cusum_h': cusum_h,
        }

    @property
    def mode(self) -> str:
        """获取当前模式"""
        return self._mode

    def set_mode(self, mode: str) -> None:
        """
        切换SPC模式

        Args:
            mode: 'ewma' 或 'cusum'
        """
        if mode not in ('ewma', 'cusum'):
            raise ValueError(f"mode 必须是 'ewma' 或 'cusum', 当前值: {mode}")
        self._mode = mode

    def update(self, value: float) -> SPCStreamResult:
        """
        更新流式SPC统计量

        Args:
            value: 新观测值

        Returns:
            SPCStreamResult: 包含模式特定结果、WER结果、综合告警状态
        """
        # 1. 根据当前模式调用对应的SPC引擎
        if self._mode == SPCMode.EWMA.value:
            ewma_result = self._ewma_engine.update(value)
            cusum_result = None
        else:
            ewma_result = None
            cusum_result = self._cusum_engine.update(value)

        # 2. WER规则引擎检查（基于原始观测值）
        # WER规则应用于检测观测值的异常模式（无论使用何种SPC方法）
        wer_result = self._wer_engine.add_observation(value)

        # 3. 综合告警判断
        # 告警触发条件：
        # - WER规则触发（任何规则）
        # - EWMA/CUSUM突破控制限
        is_alarm = wer_result.is_alarm
        if ewma_result and ewma_result.is_breach:
            is_alarm = True
        if cusum_result and cusum_result.is_breach:
            is_alarm = True

        # 计算告警级别
        alarm_level = self._compute_alarm_level(wer_result, ewma_result, cusum_result)

        # 触发规则数
        triggered_rule_count = len(wer_result.triggered_rules) if wer_result.is_alarm else 0
        if ewma_result and ewma_result.is_breach:
            triggered_rule_count += 1
        if cusum_result and cusum_result.is_breach:
            triggered_rule_count += 1

        return SPCStreamResult(
            mode=self._mode,
            ewma_result=ewma_result,
            cusum_result=cusum_result,
            wer_result=wer_result,
            is_alarm=is_alarm,
            alarm_level=alarm_level,
            triggered_rule_count=triggered_rule_count,
        )

    def _compute_alarm_level(
        self,
        wer_result: WERResult,
        ewma_result: Optional[EWMAResult],
        cusum_result: Optional[CUSUMResult]
    ) -> int:
        """
        计算告警严重级别

        0: 正常
        1: INFO - 仅WER规则1触发（单点超3σ）
        2: WARNING - WER规则2/3触发，或EWMA/CUSUM轻微突破
        3: CRITICAL - WER规则4触发（8点同一侧），或EWMA/CUSUM显著突破
        """
        if not wer_result.is_alarm and not (ewma_result and ewma_result.is_breach) and not (cusum_result and cusum_result.is_breach):
            return 0

        # 检查是否有严重触发
        triggered = wer_result.triggered_rules if wer_result.is_alarm else []

        # 规则4（8点同一侧）是最严重的
        if WERRulesEngine.RULE_4 in triggered:
            return 3

        # 规则1（单点超3σ）次之
        if WERRulesEngine.RULE_1 in triggered:
            return 2

        # 规则2/3触发
        if wer_result.is_alarm:
            return 2

        # EWMA/CUSUM突破
        if (ewma_result and ewma_result.is_breach) or (cusum_result and cusum_result.is_breach):
            return 1

        return 0

    def reset(self) -> None:
        """重置所有引擎状态"""
        self._ewma_engine.reset()
        self._cusum_engine.reset()
        self._wer_engine.reset()

    def get_control_limits(self) -> Dict[str, float]:
        """
        获取当前模式的控制限

        Returns:
            包含UCL/LCL等控制限的字典
        """
        if self._mode == SPCMode.EWMA.value:
            ucl, lcl = self._ewma_engine.get_control_limits()
            return {
                'ucl': ucl,
                'lcl': lcl,
                'mu0': self._ewma_engine.mu0,
                'mode': 'ewma'
            }
        else:
            return {
                'h': self._cusum_engine.get_control_limit(),
                'mu0': self._cusum_engine.mu0,
                'sigma': self._cusum_engine.sigma,
                'mode': 'cusum'
            }

    def get_current_stats(self) -> Dict[str, Any]:
        """
        获取当前统计状态

        Returns:
            包含各引擎当前值的字典
        """
        stats = {
            'mode': self._mode,
            'observation_count': 0,
        }

        # EWMA状态
        if self._mode == SPCMode.EWMA.value:
            ewma_val = self._ewma_engine.current_ewma
            stats['ewma_value'] = ewma_val
            if ewma_val is not None:
                stats['z_score'] = ewma_val - self._ewma_engine.mu0
            else:
                stats['z_score'] = None
            stats['observation_count'] = self._ewma_engine.observation_count
        else:
            stats['cusum_plus'] = self._cusum_engine.current_cusum_plus
            stats['cusum_minus'] = self._cusum_engine.current_cusum_minus
            stats['observation_count'] = self._cusum_engine.observation_count

        # WER状态
        stats['wer_triggered'] = self._wer_engine.get_statistics()['rule_statuses']

        return stats

    def to_dict(self) -> dict:
        """
        序列化当前状态

        Returns:
            包含所有引擎状态的字典
        """
        return {
            'params': self._params,
            'mode': self._mode,
            'ewma_state': self._ewma_engine.to_dict(),
            'cusum_state': self._cusum_engine.to_dict(),
            'wer_state': self._wer_engine.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'SPCStreamEngine':
        """
        从字典恢复引擎状态

        Args:
            data: 序列化状态字典

        Returns:
            恢复的SPCStreamEngine实例
        """
        params = data['params']
        engine = cls(
            mode=params['mode'],
            lambda_=params['lambda_'],
            ewma_mu0=params['ewma_mu0'],
            ewma_sigma=params['ewma_sigma'],
            ewma_l=params['ewma_l'],
            cusum_mu0=params['cusum_mu0'],
            cusum_sigma=params['cusum_sigma'],
            cusum_k=params['cusum_k'],
            cusum_h=params['cusum_h'],
        )

        # 恢复EWMA状态
        engine._ewma_engine = EWMAEngine.from_dict(data['ewma_state'])

        # 恢复CUSUM状态
        engine._cusum_engine = CUSUMEngine.from_dict(data['cusum_state'])

        # 恢复WER状态
        engine._wer_engine = WERRulesEngine.from_dict(data['wer_state'])

        return engine


if __name__ == '__main__':
    import random

    print("=== SPC流式引擎整合器演示 ===")
    print()

    # 创建EWMA模式引擎
    engine = SPCStreamEngine(
        mode='ewma',
        lambda_=0.2,
        ewma_mu0=100,
        ewma_sigma=5,
        ewma_l=3,
        cusum_mu0=100,
        cusum_sigma=5,
        cusum_k=0.5,
        cusum_h=5
    )

    print(f"初始模式: {engine.mode}")
    print(f"EWMA控制限: {engine.get_control_limits()}")
    print()

    # 模拟正常值
    print("阶段1: 正常值 (μ=100, σ=5)")
    random.seed(42)
    for i in range(1, 21):
        value = 100 + random.gauss(0, 5)
        result = engine.update(value)
        if result.is_alarm:
            print(f"  观测{i:2d}: value={value:6.2f}, EWMA={result.ewma_result.ewma_value:6.2f}, Z={result.ewma_result.z_score:5.2f}, 告警! 级别={result.alarm_level}")
        else:
            print(f"  观测{i:2d}: value={value:6.2f}, EWMA={result.ewma_result.ewma_value:6.2f}, Z={result.ewma_result.z_score:5.2f}, 正常")

    print()

    # 切换到CUSUM模式
    print("阶段2: 切换到CUSUM模式")
    engine.set_mode('cusum')
    print(f"当前模式: {engine.mode}")
    print(f"CUSUM控制限: {engine.get_control_limits()}")
    print()

    # 模拟漂移值
    print("阶段3: 漂移值 (μ→105)")
    random.seed(100)
    for i in range(1, 16):
        value = 105 + random.gauss(0, 5)
        result = engine.update(value)
        status = "告警!" if result.is_alarm else "正常"
        print(f"  观测{i:2d}: value={value:6.2f}, Cu={result.cusum_result.cusum_plus:6.2f}, Cd={result.cusum_result.cusum_minus:6.2f}, {status}")

    print()

    # 测试序列化
    print("阶段4: 状态序列化与恢复")
    state_dict = engine.to_dict()
    print(f"序列化后状态包含 {len(state_dict)} 个键")

    # 恢复到新引擎
    engine2 = SPCStreamEngine.from_dict(state_dict)
    print(f"恢复后模式: {engine2.mode}")
    print(f"恢复后观测数: {engine2.get_current_stats()['observation_count']}")

    print()
    print("=== 演示完成 ===")