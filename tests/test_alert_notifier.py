"""
测试告警推送模块（AlertNotifier）
"""
import pytest
from unittest.mock import patch, MagicMock
import sys
import importlib.util


class TestAlertSeverity:
    """测试告警级别枚举"""

    def test_severity_values(self):
        """测试告警级别枚举值"""
        from alert_notifier import AlertSeverity
        assert AlertSeverity.INFO.value == "info"
        assert AlertSeverity.WARNING.value == "warning"
        assert AlertSeverity.CRITICAL.value == "critical"


class TestAlertNotifierInit:
    """测试AlertNotifier初始化"""

    def test_default_init(self):
        """测试默认初始化"""
        from alert_notifier import AlertNotifier
        notifier = AlertNotifier()
        assert notifier.alert_count == 0

    def test_enable_sound_false(self):
        """测试禁用声音"""
        from alert_notifier import AlertNotifier
        notifier = AlertNotifier(enable_sound=False)
        assert notifier.enable_sound is False

    def test_enable_color_false(self):
        """测试禁用颜色"""
        from alert_notifier import AlertNotifier
        notifier = AlertNotifier(enable_color=False)
        assert notifier.enable_color is False


class TestAlertNotifierNotify:
    """测试notify方法"""

    def _load_module_with_mocked_rich(self):
        """Helper to load alert_notifier module with mocked Rich"""
        with patch.dict('sys.modules', {'rich': MagicMock(), 'rich.alert': MagicMock(), 'rich.panel': MagicMock()}):
            spec = importlib.util.spec_from_file_location(
                "alert_notifier",
                "alert_notifier.py"
            )
            module = importlib.util.module_from_spec(spec)
            module.RICH_AVAILABLE = False
            spec.loader.exec_module(module)
            return module

    def test_notify_increments_count(self):
        """测试notify后计数增加"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier()
        notifier.notify("测试消息", module.AlertSeverity.INFO)
        assert notifier.alert_count == 1

    def test_notify_multiple(self):
        """测试多次notify"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier()
        notifier.notify("消息1", module.AlertSeverity.INFO)
        notifier.notify("消息2", module.AlertSeverity.WARNING)
        notifier.notify("消息3", module.AlertSeverity.CRITICAL)
        assert notifier.alert_count == 3

    def test_notify_no_color_mode(self):
        """测试无颜色模式下的notify"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier(enable_color=False)
        notifier.notify("测试消息", module.AlertSeverity.INFO)
        assert notifier.alert_count == 1


class TestAlertNotifierHelperMethods:
    """测试便捷方法"""

    def _load_module_with_mocked_rich(self):
        """Helper to load alert_notifier module with mocked Rich"""
        with patch.dict('sys.modules', {'rich': MagicMock(), 'rich.alert': MagicMock(), 'rich.panel': MagicMock()}):
            spec = importlib.util.spec_from_file_location(
                "alert_notifier",
                "alert_notifier.py"
            )
            module = importlib.util.module_from_spec(spec)
            module.RICH_AVAILABLE = False
            spec.loader.exec_module(module)
            return module

    def test_notify_wer_alert_warning(self):
        """测试WER告警便捷方法 - WARNING级别"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier()
        notifier.notify_wer_alert(
            department="内科",
            indicator="平均住院日",
            triggered_rules=["WER规则1"],
            ewma_value=5.234,
            mode="ewma"
        )
        assert notifier.alert_count == 1

    def test_notify_wer_alert_critical(self):
        """测试WER告警便捷方法 - CRITICAL级别（多条规则）"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier()
        notifier.notify_wer_alert(
            department="外科",
            indicator="手术感染率",
            triggered_rules=["WER规则1", "WER规则2"],
            mode="ewma"
        )
        assert notifier.alert_count == 1

    def test_notify_threshold_breach(self):
        """测试控制限突破告警"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier()
        notifier.notify_threshold_breach(
            department="ICU",
            indicator="死亡率",
            value=15.5,
            control_limit=10.0,
            sigma=2.5
        )
        assert notifier.alert_count == 1

    def test_notify_stream_start(self):
        """测试流式监控启动通知"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier()
        notifier.notify_stream_start(
            department="儿科",
            indicator="门诊量",
            mode="cusum",
            mu0=100.0,
            sigma=15.0
        )
        assert notifier.alert_count == 1


class TestAlertNotifierResetAndSummary:
    """测试重置和统计方法"""

    def _load_module_with_mocked_rich(self):
        """Helper to load alert_notifier module with mocked Rich"""
        with patch.dict('sys.modules', {'rich': MagicMock(), 'rich.alert': MagicMock(), 'rich.panel': MagicMock()}):
            spec = importlib.util.spec_from_file_location(
                "alert_notifier",
                "alert_notifier.py"
            )
            module = importlib.util.module_from_spec(spec)
            module.RICH_AVAILABLE = False
            spec.loader.exec_module(module)
            return module

    def test_reset_count(self):
        """测试告警计数重置"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier()
        notifier.notify("消息1", module.AlertSeverity.INFO)
        notifier.notify("消息2", module.AlertSeverity.WARNING)
        assert notifier.alert_count == 2

        notifier.reset_count()
        assert notifier.alert_count == 0

    def test_get_notification_summary(self):
        """测试告警统计摘要"""
        module = self._load_module_with_mocked_rich()
        notifier = module.AlertNotifier()
        notifier.notify("消息1", module.AlertSeverity.INFO)
        notifier.notify("消息2", module.AlertSeverity.INFO)

        summary = notifier.get_notification_summary()
        assert "2" in summary


class TestSeverityColorsAndIcons:
    """测试颜色和图标映射"""

    def test_severity_colors(self):
        """测试告警级别颜色映射"""
        from alert_notifier import AlertNotifier, AlertSeverity

        assert AlertNotifier.SEVERITY_COLORS[AlertSeverity.INFO] == "blue"
        assert AlertNotifier.SEVERITY_COLORS[AlertSeverity.WARNING] == "yellow"
        assert AlertNotifier.SEVERITY_COLORS[AlertSeverity.CRITICAL] == "red"

    def test_severity_titles(self):
        """测试告警级别标题"""
        from alert_notifier import AlertNotifier, AlertSeverity

        titles = AlertNotifier.SEVERITY_TITLES
        assert "INFO" in titles[AlertSeverity.INFO]
        assert "WARNING" in titles[AlertSeverity.WARNING]
        assert "CRITICAL" in titles[AlertSeverity.CRITICAL]

    def test_severity_icons(self):
        """测试告警级别图标"""
        from alert_notifier import AlertNotifier, AlertSeverity

        icons = AlertNotifier.SEVERITY_ICONS
        assert icons[AlertSeverity.INFO] == "🔵"
        assert icons[AlertSeverity.WARNING] == "🟡"
        assert icons[AlertSeverity.CRITICAL] == "🔴"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])