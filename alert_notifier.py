"""
告警推送模块（CLI通知）
实现AlertNotifier类，支持在SPC流式监控触发WER告警时输出醒目通知
"""
import sys
from enum import Enum
from typing import Optional

try:
    from rich.alert import Alert
    from rich.panel import Panel
    from rich.text import Text
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

try:
    import winsound
    WINDOWS_SOUND_AVAILABLE = True
except ImportError:
    WINDOWS_SOUND_AVAILABLE = False


class AlertSeverity(Enum):
    """告警级别枚举"""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertNotifier:
    """
    CLI告警推送器

    支持：
    - Rich弹窗通知（醒目弹窗）
    - 终端颜色面板通知（蓝/黄/红区分级别）
    - Windows声音提示（可选）
    """

    # 颜色映射
    SEVERITY_COLORS = {
        AlertSeverity.INFO: "blue",
        AlertSeverity.WARNING: "yellow",
        AlertSeverity.CRITICAL: "red",
    }

    # 告警级别标题
    SEVERITY_TITLES = {
        AlertSeverity.INFO: "ℹ️ INFO - 信息提示",
        AlertSeverity.WARNING: "⚠️ WARNING - 预警通知",
        AlertSeverity.CRITICAL: "🚨 CRITICAL - 紧急告警",
    }

    # 告警图标
    SEVERITY_ICONS = {
        AlertSeverity.INFO: "🔵",
        AlertSeverity.WARNING: "🟡",
        AlertSeverity.CRITICAL: "🔴",
    }

    def __init__(self, enable_sound: bool = True, enable_color: bool = True):
        """
        初始化告警推送器

        Args:
            enable_sound: 是否启用声音提示（默认True）
            enable_color: 是否启用颜色高亮（默认True）
        """
        self.enable_sound = enable_sound and WINDOWS_SOUND_AVAILABLE
        self.enable_color = enable_color
        self._alert_count = 0  # 统计告警数量

    @property
    def alert_count(self) -> int:
        """获取已发送的告警总数"""
        return self._alert_count

    def notify(self, alert_message: str, severity: AlertSeverity = AlertSeverity.INFO) -> None:
        """
        发送告警通知

        Args:
            alert_message: 告警消息内容
            severity: 告警级别（INFO/WARNING/CRITICAL）
        """
        self._alert_count += 1

        # 发送声音提示
        if self.enable_sound:
            self._play_sound(severity)

        # 发送颜色面板通知
        if self.enable_color:
            self._send_panel_notification(alert_message, severity)
        else:
            # 无颜色模式，只打印纯文本
            print(f"[{severity.value.upper()}] {alert_message}")

    def _play_sound(self, severity: AlertSeverity) -> None:
        """播放声音提示"""
        if not WINDOWS_SOUND_AVAILABLE:
            return

        try:
            if severity == AlertSeverity.CRITICAL:
                # 紧急告警：蜂鸣声（重复3次）
                for _ in range(3):
                    winsound.MessageBeep(winsound.MB_ICONHAND)
            elif severity == AlertSeverity.WARNING:
                # 预警：警告音（重复2次）
                for _ in range(2):
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            else:
                # 信息提示：普通提示音（1次）
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            # 声音播放失败不影响主流程
            pass

    def _send_panel_notification(self, message: str, severity: AlertSeverity) -> None:
        """
        使用Rich Panel发送带颜色的告警面板

        Args:
            message: 告警消息
            severity: 告警级别
        """
        if not RICH_AVAILABLE:
            # Rich不可用时，回退到普通打印
            print(f"[{severity.value.upper()}] {message}")
            return

        try:
            # 构建告警面板标题
            title = self.SEVERITY_TITLES.get(severity, "告警通知")

            # 获取颜色
            color = self.SEVERITY_COLORS.get(severity, "white")

            # 创建Rich Text
            text = Text(message)

            # 创建Panel
            panel = Panel(
                text,
                title=title,
                border_style=color,
                padding=(1, 1),
            )

            # 打印面板
            print(panel)

        except Exception as e:
            # 回退到普通打印
            print(f"[{severity.value.upper()}] {message}")

    def notify_wer_alert(
        self,
        department: str,
        indicator: str,
        triggered_rules: list,
        ewma_value: Optional[float] = None,
        cusum_value: Optional[float] = None,
        mode: str = "ewma"
    ) -> None:
        """
        发送WER规则触发告警（便捷方法）

        Args:
            department: 科室名称
            indicator: 指标名称
            triggered_rules: 触发的WER规则列表
            ewma_value: 当前EWMA值（EWMA模式）
            cusum_value: 当前CUSUM值（CUSUM模式）
            mode: SPC模式（ewma/cusum）
        """
        # 构建告警消息
        rules_str = ", ".join([str(r) for r in triggered_rules])
        message_parts = [
            f"科室：{department}",
            f"指标：{indicator}",
            f"触发规则：{rules_str}",
        ]

        if mode == "ewma" and ewma_value is not None:
            message_parts.append(f"当前EWMA值：{ewma_value:.4f}")
        elif mode == "cusum" and cusum_value is not None:
            message_parts.append(f"当前CUSUM值：{cusum_value:.4f}")

        message = " | ".join(message_parts)

        # 根据触发规则数量决定告警级别
        if len(triggered_rules) >= 2:
            severity = AlertSeverity.CRITICAL
        elif len(triggered_rules) == 1:
            severity = AlertSeverity.WARNING
        else:
            severity = AlertSeverity.INFO

        self.notify(message, severity)

    def notify_threshold_breach(
        self,
        department: str,
        indicator: str,
        value: float,
        control_limit: float,
        sigma: float
    ) -> None:
        """
        发送控制限突破告警（便捷方法）

        Args:
            department: 科室名称
            indicator: 指标名称
            value: 当前值
            control_limit: 控制限
            sigma: 标准差
        """
        deviation = (value - control_limit) / sigma if sigma > 0 else 0
        message = (
            f"科室：{department} | 指标：{indicator} | "
            f"当前值：{value:.4f} | 突破控制限：{control_limit:.4f} | "
            f"偏离：{deviation:.2f}σ"
        )
        self.notify(message, AlertSeverity.CRITICAL)

    def notify_stream_start(
        self,
        department: str,
        indicator: str,
        mode: str,
        mu0: float,
        sigma: float
    ) -> None:
        """
        发送流式监控启动通知（便捷方法）

        Args:
            department: 科室名称
            indicator: 指标名称
            mode: SPC模式
            mu0: 中心线值
            sigma: 标准差
        """
        message = (
            f"开始监控：{department} - {indicator} | "
            f"模式：{mode.upper()} | μ₀={mu0:.4f} | σ={sigma:.4f}"
        )
        self.notify(message, AlertSeverity.INFO)

    def reset_count(self) -> None:
        """重置告警计数"""
        self._alert_count = 0

    def get_notification_summary(self) -> str:
        """获取告警统计摘要"""
        return f"已发送 {self._alert_count} 条告警通知"