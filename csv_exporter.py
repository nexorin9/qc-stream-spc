"""
CSV Exporter Module
导出告警历史、指标状态、回溯报告为CSV文件
"""
import csv
from typing import List, Dict, Any, Optional
from datetime import datetime
import os


class CsvExporter:
    """CSV导出器"""

    def __init__(self, output_dir: str = "."):
        """
        初始化导出器

        Args:
            output_dir: 输出目录，默认为当前目录
        """
        self.output_dir = output_dir

    def _ensure_output_dir(self, output_path: str) -> None:
        """确保输出目录存在"""
        directory = os.path.dirname(output_path)
        if directory and not os.path.exists(directory):
            os.makedirs(directory, exist_ok=True)

    def export_alerts(
        self,
        alerts: List[Dict[str, Any]],
        output_path: Optional[str] = None
    ) -> str:
        """
        导出告警历史为CSV文件

        Args:
            alerts: 告警列表，每条告警为字典，包含以下字段：
                - department: 科室名称
                - indicator: 指标名称
                - alert_time: 告警时间
                - severity: 严重级别（INFO/WARNING/CRITICAL）
                - triggered_rules: 触发的规则列表
                - value: 告警时的指标值（可选）
                - z_score / cusum_value: 统计量（可选）
            output_path: 输出文件路径，若为None则自动生成

        Returns:
            输出文件路径
        """
        if not alerts:
            raise ValueError("告警列表为空")

        if output_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = os.path.join(self.output_dir, f"alerts_{timestamp}.csv")

        self._ensure_output_dir(output_path)

        # 中文表头映射
        headers = [
            "科室",
            "指标名称",
            "告警时间",
            "严重级别",
            "触发规则",
            "指标值",
            "统计量",
            "统计量类型"
        ]

        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(headers)

            for alert in alerts:
                # 处理统计量
                stats_value = alert.get('z_score') or alert.get('cusum_value', '')
                stats_type = ''
                if 'z_score' in alert:
                    stats_type = 'EWMA Z-Score'
                elif 'cusum_value' in alert:
                    stats_type = 'CUSUM'

                # 处理触发规则
                rules = alert.get('triggered_rules', [])
                if isinstance(rules, list):
                    rules_str = ';'.join(str(r) for r in rules)
                else:
                    rules_str = str(rules)

                row = [
                    alert.get('department', ''),
                    alert.get('indicator', ''),
                    alert.get('alert_time', ''),
                    alert.get('severity', ''),
                    rules_str,
                    alert.get('value', ''),
                    stats_value,
                    stats_type
                ]
                writer.writerow(row)

        return output_path

    def export_status(
        self,
        status_data: Dict[str, Any],
        output_path: Optional[str] = None
    ) -> str:
        """
        导出当前指标状态为CSV文件

        Args:
            status_data: 状态数据字典，包含以下字段：
                - department: 科室名称
                - indicator: 指标名称
                - mode: SPC模式（ewma/cusum）
                - current_value: 当前统计量
                - mu0: 目标均值
                - sigma: 标准差
                - alert_count: 累计告警次数
                - rules_triggered: 触发的规则列表
            output_path: 输出文件路径，若为None则自动生成

        Returns:
            输出文件路径
        """
        if output_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = os.path.join(self.output_dir, f"status_{timestamp}.csv")

        self._ensure_output_dir(output_path)

        # 中文表头
        headers = [
            "科室",
            "指标名称",
            "SPC模式",
            "当前统计量",
            "目标均值(mu0)",
            "标准差(sigma)",
            "累计告警次数",
            "触发规则"
        ]

        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(headers)

            # 支持单条或列表格式
            if isinstance(status_data, dict) and 'department' in status_data:
                status_data = [status_data]

            for status in status_data:
                rules = status.get('rules_triggered', [])
                if isinstance(rules, list):
                    rules_str = ';'.join(str(r) for r in rules)
                else:
                    rules_str = str(rules)

                row = [
                    status.get('department', ''),
                    status.get('indicator', ''),
                    status.get('mode', ''),
                    status.get('current_value', ''),
                    status.get('mu0', ''),
                    status.get('sigma', ''),
                    status.get('alert_count', 0),
                    rules_str
                ]
                writer.writerow(row)

        return output_path

    def export_dryrun(
        self,
        dryrun_results: List[Dict[str, Any]],
        output_path: Optional[str] = None
    ) -> str:
        """
        导出回溯报告为CSV文件

        Args:
            dryrun_results: 回溯结果列表，每条结果为字典，包含：
                - department: 科室名称
                - indicator: 指标名称
                - total_breach_points: 总突破点数
                - total_alerts: 总预警次数
                - avg_lead_days: 平均预警提前天数
                - max_lead_days: 最长预警提前天数
                - miss_rate: 漏报率
                - first_alert_date: 首次预警日期（可选）
                - first_breach_date: 首次突破日期（可选）
            output_path: 输出文件路径，若为None则自动生成

        Returns:
            输出文件路径
        """
        if not dryrun_results:
            raise ValueError("回溯结果列表为空")

        if output_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = os.path.join(self.output_dir, f"dryrun_{timestamp}.csv")

        self._ensure_output_dir(output_path)

        # 中文表头
        headers = [
            "科室",
            "指标名称",
            "突破点总数",
            "预警总次数",
            "平均预警提前天数",
            "最长预警提前天数",
            "漏报率",
            "首次预警日期",
            "首次突破日期"
        ]

        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(headers)

            for result in dryrun_results:
                row = [
                    result.get('department', ''),
                    result.get('indicator', ''),
                    result.get('total_breach_points', 0),
                    result.get('total_alerts', 0),
                    result.get('avg_lead_days', 0),
                    result.get('max_lead_days', 0),
                    result.get('miss_rate', 0),
                    result.get('first_alert_date', ''),
                    result.get('first_breach_date', '')
                ]
                writer.writerow(row)

        return output_path

    def export_department_summary(
        self,
        summary_data: List[Dict[str, Any]],
        output_path: Optional[str] = None
    ) -> str:
        """
        导出门诊科室汇总为CSV文件

        Args:
            summary_data: 科室汇总列表，每条为字典，包含：
                - department: 科室名称
                - total_indicators: 监控指标数
                - alert_count: 累计告警次数
                - critical_count: 严重告警次数
                - avg_severity_score: 平均严重度评分
                - top_alert_indicators: 告警最多的指标列表（可选）
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        if not summary_data:
            raise ValueError("汇总数据为空")

        if output_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = os.path.join(self.output_dir, f"dept_summary_{timestamp}.csv")

        self._ensure_output_dir(output_path)

        # 中文表头
        headers = [
            "科室名称",
            "监控指标数",
            "累计告警次数",
            "严重告警次数",
            "平均严重度评分",
            "告警最多的指标"
        ]

        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(headers)

            for summary in summary_data:
                # 处理指标列表
                indicators = summary.get('top_alert_indicators', [])
                if isinstance(indicators, list):
                    indicators_str = ';'.join(str(i) for i in indicators)
                else:
                    indicators_str = str(indicators)

                row = [
                    summary.get('department', ''),
                    summary.get('total_indicators', 0),
                    summary.get('alert_count', 0),
                    summary.get('critical_count', 0),
                    summary.get('avg_severity_score', 0),
                    indicators_str
                ]
                writer.writerow(row)

        return output_path


def export_alerts_cli(alerts: List[Dict], output: str = "alerts.csv") -> None:
    """导出告警历史CLI便捷函数"""
    exporter = CsvExporter()
    result_path = exporter.export_alerts(alerts, output)
    print(f"告警历史已导出到: {result_path}")


def export_status_cli(status_data: Dict, output: str = "status.csv") -> None:
    """导出状态CLI便捷函数"""
    exporter = CsvExporter()
    result_path = exporter.export_status(status_data, output)
    print(f"状态数据已导出到: {result_path}")


def export_dryrun_cli(results: List[Dict], output: str = "dryrun.csv") -> None:
    """导出回溯报告CLI便捷函数"""
    exporter = CsvExporter()
    result_path = exporter.export_dryrun(results, output)
    print(f"回溯报告已导出到: {result_path}")