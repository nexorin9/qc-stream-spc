"""
测试告警升级规则模块（AlertEscalator）
"""
import pytest
from alert_escalator import AlertEscalator, EscalationConfig, parse_escalation_config
from alert_notifier import AlertSeverity


class TestAlertEscalatorInit:
    """测试AlertEscalator初始化"""

    def test_default_init(self):
        """测试默认初始化"""
        escalator = AlertEscalator()
        assert escalator.consecutive_warning_threshold == 3
        assert escalator.consecutive_info_threshold == 5
        assert escalator.consecutive_clear_threshold == 3

    def test_custom_thresholds(self):
        """测试自定义阈值"""
        escalator = AlertEscalator(
            consecutive_warning_threshold=5,
            consecutive_info_threshold=7,
            consecutive_clear_threshold=2
        )
        assert escalator.consecutive_warning_threshold == 5
        assert escalator.consecutive_info_threshold == 7
        assert escalator.consecutive_clear_threshold == 2


class TestAlertEscalatorShouldEscalate:
    """测试should_escalate方法"""

    def test_no_escalate_for_critical(self):
        """CRITICAL级别不再升级"""
        escalator = AlertEscalator()
        result = escalator.should_escalate(AlertSeverity.CRITICAL, 10)
        assert result is None

    def test_warning_to_critical(self):
        """WARNING连续超过阈值升级到CRITICAL"""
        escalator = AlertEscalator(consecutive_warning_threshold=3)
        # 未达阈值
        result = escalator.should_escalate(AlertSeverity.WARNING, 2)
        assert result is None
        # 达到阈值
        result = escalator.should_escalate(AlertSeverity.WARNING, 3)
        assert result == AlertSeverity.CRITICAL

    def test_info_to_warning(self):
        """INFO连续超过阈值升级到WARNING"""
        escalator = AlertEscalator(consecutive_info_threshold=5)
        # 未达阈值
        result = escalator.should_escalate(AlertSeverity.INFO, 4)
        assert result is None
        # 达到阈值
        result = escalator.should_escalate(AlertSeverity.INFO, 5)
        assert result == AlertSeverity.WARNING


class TestAlertEscalatorShouldDeescalate:
    """测试should_deescalate方法"""

    def test_should_deescalate(self):
        """连续无告警超过阈值需要降级"""
        escalator = AlertEscalator(consecutive_clear_threshold=3)
        # 未达阈值
        result = escalator.should_deescalate(2)
        assert result is False
        # 达到阈值
        result = escalator.should_deescalate(3)
        assert result is True


class TestAlertEscalatorRecord:
    """测试record_alert和record_clear方法"""

    def test_record_alert_increments_consecutive(self):
        """记录告警增加连续天数"""
        escalator = AlertEscalator()
        escalator.record_alert("内科", "平均住院日", 1, AlertSeverity.INFO)
        stats = escalator.get_statistics("内科", "平均住院日")
        assert stats['consecutive_days'] == 1

    def test_record_alert_consecutive_days(self):
        """连续记录告警连续天数递增"""
        escalator = AlertEscalator()
        escalator.record_alert("内科", "平均住院日", 1, AlertSeverity.INFO)
        escalator.record_alert("内科", "平均住院日", 2, AlertSeverity.INFO)
        escalator.record_alert("内科", "平均住院日", 3, AlertSeverity.INFO)
        stats = escalator.get_statistics("内科", "平均住院日")
        assert stats['consecutive_days'] == 3

    def test_record_alert_non_consecutive_resets(self):
        """非连续告警重置连续天数"""
        escalator = AlertEscalator()
        escalator.record_alert("内科", "平均住院日", 1, AlertSeverity.INFO)
        escalator.record_alert("内科", "平均住院日", 2, AlertSeverity.INFO)
        # 跳过了第3天
        escalator.record_alert("内科", "平均住院日", 4, AlertSeverity.INFO)
        stats = escalator.get_statistics("内科", "平均住院日")
        assert stats['consecutive_days'] == 1

    def test_record_clear(self):
        """记录正常"""
        escalator = AlertEscalator()
        escalator.record_alert("内科", "平均住院日", 1, AlertSeverity.INFO)
        escalator.record_clear("内科", "平均住院日", 2)
        stats = escalator.get_statistics("内科", "平均住院日")
        assert stats['consecutive_days'] == 0


class TestAlertEscalatorGetEscalatedLevel:
    """测试get_escalated_level方法"""

    def test_get_escalated_level_no_change(self):
        """未达到升级阈值时保持原级别"""
        escalator = AlertEscalator(consecutive_info_threshold=5)
        result = escalator.get_escalated_level(
            "内科", "平均住院日",
            AlertSeverity.INFO, 1
        )
        assert result == AlertSeverity.INFO

    def test_get_escalated_level_upgrades(self):
        """达到升级阈值时升级"""
        escalator = AlertEscalator(consecutive_info_threshold=3)
        # 先记录两天
        escalator.record_alert("内科", "平均住院日", 1, AlertSeverity.INFO)
        escalator.record_alert("内科", "平均住院日", 2, AlertSeverity.INFO)
        # 第三天升级
        result = escalator.get_escalated_level(
            "内科", "平均住院日",
            AlertSeverity.INFO, 3
        )
        assert result == AlertSeverity.WARNING


class TestAlertEscalatorProcessAlert:
    """测试process_alert方法"""

    def test_process_alert_info_to_warning(self):
        """INFO升级到WARNING"""
        escalator = AlertEscalator(
            consecutive_warning_threshold=3,
            consecutive_info_threshold=2
        )
        current = AlertSeverity.INFO
        # 第1次
        result = escalator.process_alert("内科", "平均住院日", 1, current)
        assert result == AlertSeverity.INFO
        # 第2次 - 达到阈值，升级
        result = escalator.process_alert("内科", "平均住院日", 2, current)
        assert result == AlertSeverity.WARNING

    def test_process_alert_warning_to_critical(self):
        """WARNING升级到CRITICAL"""
        escalator = AlertEscalator(
            consecutive_warning_threshold=2,
            consecutive_info_threshold=5
        )
        current = AlertSeverity.WARNING
        # 第1次
        result = escalator.process_alert("内科", "平均住院日", 1, current)
        assert result == AlertSeverity.WARNING
        # 第2次 - 达到阈值，升级
        result = escalator.process_alert("内科", "平均住院日", 2, current)
        assert result == AlertSeverity.CRITICAL

    def test_process_alert_critical_stays_critical(self):
        """CRITICAL保持不变"""
        escalator = AlertEscalator()
        result = escalator.process_alert("内科", "平均住院日", 1, AlertSeverity.CRITICAL)
        assert result == AlertSeverity.CRITICAL


class TestAlertEscalatorReset:
    """测试reset方法"""

    def test_reset_specific(self):
        """重置特定指标"""
        escalator = AlertEscalator()
        escalator.record_alert("内科", "平均住院日", 1, AlertSeverity.INFO)
        escalator.record_alert("外科", "手术感染率", 1, AlertSeverity.WARNING)

        escalator.reset("内科", "平均住院日")

        assert escalator.get_statistics("内科", "平均住院日")['consecutive_days'] == 0
        stats = escalator.get_statistics("外科", "手术感染率")
        assert stats['consecutive_days'] == 1

    def test_reset_all(self):
        """重置所有"""
        escalator = AlertEscalator()
        escalator.record_alert("内科", "平均住院日", 1, AlertSeverity.INFO)
        escalator.record_alert("外科", "手术感染率", 1, AlertSeverity.WARNING)

        escalator.reset()

        assert escalator.get_statistics()['tracked_count'] == 0


class TestAlertEscalatorStatistics:
    """测试get_statistics方法"""

    def test_empty_statistics(self):
        """空统计"""
        escalator = AlertEscalator()
        stats = escalator.get_statistics("内科", "平均住院日")
        assert stats['consecutive_days'] == 0

    def test_all_statistics(self):
        """全部统计"""
        escalator = AlertEscalator()
        escalator.record_alert("内科", "平均住院日", 1, AlertSeverity.INFO)

        stats = escalator.get_statistics()
        assert stats['tracked_count'] == 1


class TestEscalationConfig:
    """测试EscalationConfig"""

    def test_default_config(self):
        """默认配置"""
        config = EscalationConfig()
        assert config.consecutive_warning_threshold == 3
        assert config.consecutive_info_threshold == 5
        assert config.consecutive_clear_threshold == 3
        assert config.enabled is True

    def test_parse_config(self):
        """解析配置"""
        config = parse_escalation_config(
            warning_threshold=4,
            info_threshold=6,
            clear_threshold=2
        )
        assert config.consecutive_warning_threshold == 4
        assert config.consecutive_info_threshold == 6
        assert config.consecutive_clear_threshold == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])