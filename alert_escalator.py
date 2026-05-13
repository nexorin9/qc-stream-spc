"""
告警升级规则模块
当同一指标连续多日触发告警时，自动升级告警级别（INFO→WARNING→CRITICAL）
"""
from dataclasses import dataclass
from typing import Optional, Dict, List
from enum import Enum

from alert_notifier import AlertNotifier, AlertSeverity


class AlertEscalator:
    """
    告警升级规则处理器

    升级规则：
    - 连续3天WARNING → 升级为CRITICAL
    - 连续5天INFO → 升级为WARNING

    降级规则：
    - 连续3天无告警 → 降级恢复
    """

    def __init__(
        self,
        consecutive_warning_threshold: int = 3,
        consecutive_info_threshold: int = 5,
        consecutive_clear_threshold: int = 3,
    ):
        """
        初始化告警升级器

        Args:
            consecutive_warning_threshold: 连续WARNING天数阈值（默认3天→CRITICAL）
            consecutive_info_threshold: 连续INFO天数阈值（默认5天→WARNING）
            consecutive_clear_threshold: 连续无告警天数阈值（默认3天→降级恢复）
        """
        self.consecutive_warning_threshold = consecutive_warning_threshold
        self.consecutive_info_threshold = consecutive_info_threshold
        self.consecutive_clear_threshold = consecutive_clear_threshold

        # 跟踪每个(department, indicator)的连续告警天数
        self._consecutive_days: Dict[str, int] = {}
        # 跟踪每个(department, indicator)的历史告警级别
        self._level_history: Dict[str, List[AlertSeverity]] = {}
        # 跟踪每个(department, indicator)的上次告警时间
        self._last_alert_time: Dict[str, int] = {}

    def _make_key(self, department: str, indicator: str) -> str:
        """生成唯一键"""
        return f"{department}|{indicator}"

    def should_escalate(
        self,
        current_level: AlertSeverity,
        consecutive_days: int
    ) -> Optional[AlertSeverity]:
        """
        判断是否需要升级告警级别

        Args:
            current_level: 当前告警级别
            consecutive_days: 连续告警天数

        Returns:
            新的告警级别（如果需要升级），否则返回None
        """
        if current_level == AlertSeverity.CRITICAL:
            # 已是最高级别，不再升级
            return None

        if current_level == AlertSeverity.WARNING:
            # WARNING级别，连续超过阈值则升级到CRITICAL
            if consecutive_days >= self.consecutive_warning_threshold:
                return AlertSeverity.CRITICAL

        if current_level == AlertSeverity.INFO:
            # INFO级别，连续超过阈值则升级到WARNING
            if consecutive_days >= self.consecutive_info_threshold:
                return AlertSeverity.WARNING

        return None

    def should_deescalate(
        self,
        consecutive_clear_days: int
    ) -> bool:
        """
        判断是否需要降级恢复

        Args:
            consecutive_clear_days: 连续无告警天数

        Returns:
            True如果需要降级恢复
        """
        return consecutive_clear_days >= self.consecutive_clear_threshold

    def record_alert(
        self,
        department: str,
        indicator: str,
        alert_time: int,
        severity: AlertSeverity
    ) -> None:
        """
        记录一次告警

        Args:
            department: 科室名称
            indicator: 指标名称
            alert_time: 告警时间（可以用天数序号）
            severity: 告警级别
        """
        key = self._make_key(department, indicator)

        # 初始化
        if key not in self._consecutive_days:
            self._consecutive_days[key] = 0
            self._level_history[key] = []
            self._last_alert_time[key] = 0

        # 如果是新的时间点（非连续），重置计数
        if alert_time != self._last_alert_time[key] + 1:
            self._consecutive_days[key] = 1
        else:
            self._consecutive_days[key] += 1

        self._last_alert_time[key] = alert_time
        self._level_history[key].append(severity)

        # 保持历史记录在合理范围内（最多保留100条）
        if len(self._level_history[key]) > 100:
            self._level_history[key] = self._level_history[key][-100:]

    def record_clear(self, department: str, indicator: str, clear_time: int) -> None:
        """
        记录一次正常（无告警）

        Args:
            department: 科室名称
            indicator: 指标名称
            clear_time: 当前时间（可以用天数序号）
        """
        key = self._make_key(department, indicator)

        # 初始化
        if key not in self._consecutive_days:
            self._consecutive_days[key] = 0
            self._level_history[key] = []
            self._last_alert_time[key] = 0

        # 如果是连续的时间点
        if clear_time == self._last_alert_time[key] + 1:
            # 重置连续天数为0（正常）
            self._consecutive_days[key] = 0
            self._last_alert_time[key] = clear_time
            self._level_history[key] = []
        elif clear_time != self._last_alert_time[key]:
            # 非连续，重置
            self._consecutive_days[key] = 0
            self._last_alert_time[key] = clear_time
            self._level_history[key] = []

    def get_escalated_level(
        self,
        department: str,
        indicator: str,
        current_level: AlertSeverity,
        current_time: int
    ) -> AlertSeverity:
        """
        获取升级后的告警级别

        Args:
            department: 科室名称
            indicator: 指标名称
            current_level: 当前告警级别
            current_time: 当前时间

        Returns:
            升级后的告警级别
        """
        key = self._make_key(department, indicator)

        # 记录当前为告警
        self.record_alert(department, indicator, current_time, current_level)

        # 获取连续告警天数
        consecutive_days = self._consecutive_days.get(key, 0)

        # 检查是否需要升级
        new_level = self.should_escalate(current_level, consecutive_days)
        if new_level is not None:
            return new_level

        return current_level

    def process_alert(
        self,
        department: str,
        indicator: str,
        current_time: int,
        current_level: AlertSeverity
    ) -> AlertSeverity:
        """
        处理告警，决定最终输出级别

        Args:
            department: 科室名称
            indicator: 指标名称
            current_time: 当前时间
            current_level: 当前告警级别

        Returns:
            经过升级规则处理后的最终告警级别
        """
        key = self._make_key(department, indicator)

        # 先记录当前告警（这会更新consecutive_days）
        self.record_alert(department, indicator, current_time, current_level)

        # 获取更新后的连续天数
        consecutive_days = self._consecutive_days.get(key, 0)

        # 检查是否需要升级（基于更新后的连续天数）
        if current_level == AlertSeverity.INFO:
            if consecutive_days >= self.consecutive_info_threshold:
                return AlertSeverity.WARNING

        elif current_level == AlertSeverity.WARNING:
            if consecutive_days >= self.consecutive_warning_threshold:
                return AlertSeverity.CRITICAL

        return current_level

    def reset(self, department: str = None, indicator: str = None) -> None:
        """
        重置升级器状态

        Args:
            department: 科室名称（可选，为None则重置所有）
            indicator: 指标名称（可选，为None则重置所有）
        """
        if department is None or indicator is None:
            # 重置所有
            self._consecutive_days.clear()
            self._level_history.clear()
            self._last_alert_time.clear()
        else:
            key = self._make_key(department, indicator)
            self._consecutive_days.pop(key, None)
            self._level_history.pop(key, None)
            self._last_alert_time.pop(key, None)

    def get_statistics(self, department: str = None, indicator: str = None) -> Dict:
        """
        获取升级器统计信息

        Args:
            department: 科室名称（可选）
            indicator: 指标名称（可选）

        Returns:
            统计信息字典
        """
        if department is not None and indicator is not None:
            key = self._make_key(department, indicator)
            return {
                'consecutive_days': self._consecutive_days.get(key, 0),
                'history_length': len(self._level_history.get(key, [])),
                'last_alert_time': self._last_alert_time.get(key, None),
            }

        # 返回所有
        return {
            'tracked_count': len(self._consecutive_days),
            'consecutive_days': dict(self._consecutive_days),
        }


@dataclass
class EscalationConfig:
    """告警升级配置"""
    consecutive_warning_threshold: int = 3
    consecutive_info_threshold: int = 5
    consecutive_clear_threshold: int = 3
    enabled: bool = True


def parse_escalation_config(
    warning_threshold: int = 3,
    info_threshold: int = 5,
    clear_threshold: int = 3,
) -> EscalationConfig:
    """
    解析告警升级配置

    Args:
        warning_threshold: 连续WARNING天数阈值
        info_threshold: 连续INFO天数阈值
        clear_threshold: 连续无告警天数阈值

    Returns:
        EscalationConfig对象
    """
    return EscalationConfig(
        consecutive_warning_threshold=warning_threshold,
        consecutive_info_threshold=info_threshold,
        consecutive_clear_threshold=clear_threshold,
    )


if __name__ == '__main__':
    print("=== 告警升级规则演示 ===")
    print()

    # 创建升级器（使用较小阈值方便演示）
    escalator = AlertEscalator(
        consecutive_warning_threshold=2,
        consecutive_info_threshold=2,
        consecutive_clear_threshold=2,
    )

    print("场景1: INFO连续告警升级")
    print("-" * 40)
    current = AlertSeverity.INFO
    for day in range(1, 5):
        result = escalator.process_alert("内科", "平均住院日", day, current)
        status = "→ 升级!" if result != current else ""
        print(f"  第{day}天 INFO告警 → 最终级别: {result.value} {status}")
        current = result

    print()
    print("场景2: WARNING连续告警升级")
    print("-" * 40)
    escalator.reset()
    current = AlertSeverity.WARNING
    for day in range(1, 5):
        result = escalator.process_alert("外科", "手术感染率", day, current)
        status = "→ 升级!" if result != current else ""
        print(f"  第{day}天 WARNING告警 → 最终级别: {result.value} {status}")
        current = result

    print()
    print("场景3: 正常降级恢复")
    print("-" * 40)
    escalator.reset()
    print(f"  重置后统计: {escalator.get_statistics('内科', '平均住院日')}")

    print()
    print("=== 演示完成 ===")