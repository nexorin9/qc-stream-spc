"""
历史回溯报告生成器（Dry-Run Reporter）
对历史数据进行SPC分析，输出首次预警日距突破日的时差统计报告
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from collections import defaultdict
from pathlib import Path

from data_models import IndicatorRecord, AlertRecord, SPCState
from spc_stream_engine import SPCStreamEngine


@dataclass
class BreachPoint:
    """突破点信息"""
    department: str
    indicator_name: str
    breach_time: datetime
    breach_value: float
    rule_triggered: str
    prior_alarm_time: Optional[datetime] = None
    prior_alarm_value: Optional[float] = None
    lead_days: int = 0


@dataclass
class DryRunResult:
    """单个指标的回溯结果"""
    department: str
    indicator_name: str

    # 基础统计
    total_observations: int = 0
    date_range_start: Optional[datetime] = None
    date_range_end: Optional[datetime] = None

    # 突破点统计
    breach_count: int = 0
    breach_points: List[BreachPoint] = field(default_factory=list)

    # 预警统计
    total_alarms: int = 0
    first_alarm_time: Optional[datetime] = None

    # 时差统计（预警距突破的天数）
    avg_lead_days: float = 0.0
    max_lead_days: int = 0
    min_lead_days: int = 0

    # 漏报率
    miss_rate: float = 0.0

    # 预警详情
    alarm_details: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'department': self.department,
            'indicator_name': self.indicator_name,
            'total_observations': self.total_observations,
            'date_range': {
                'start': self.date_range_start.isoformat() if self.date_range_start else None,
                'end': self.date_range_end.isoformat() if self.date_range_end else None,
            },
            'breach_count': self.breach_count,
            'breach_points': [
                {
                    'breach_time': bp.breach_time.isoformat() if bp.breach_time else None,
                    'breach_value': bp.breach_value,
                    'rule_triggered': bp.rule_triggered,
                    'prior_alarm_time': bp.prior_alarm_time.isoformat() if bp.prior_alarm_time else None,
                    'lead_days': bp.lead_days,
                }
                for bp in self.breach_points
            ],
            'total_alarms': self.total_alarms,
            'first_alarm_time': self.first_alarm_time.isoformat() if self.first_alarm_time else None,
            'avg_lead_days': round(self.avg_lead_days, 2),
            'max_lead_days': self.max_lead_days,
            'min_lead_days': self.min_lead_days,
            'miss_rate': round(self.miss_rate, 4),
            'alarm_details': self.alarm_details,
        }


class DryRunReporter:
    """
    历史数据回溯报告生成器

    对历史CSV数据进行流式SPC分析，记录每个WER告警点和突破点，
    计算「首次预警日距突破日」的时差统计
    """

    def __init__(
        self,
        csv_path: str,
        spc_engine_params: Optional[Dict[str, Any]] = None
    ):
        """
        初始化回溯报告器

        Args:
            csv_path: 历史数据CSV文件路径
            spc_engine_params: SPC引擎参数
                - mode: 'ewma' 或 'cusum'
                - lambda_: EWMA平滑系数 (0, 1]
                - ewma_mu0: EWMA中心线
                - ewma_sigma: EWMA标准差
                - cusum_mu0, cusum_sigma, cusum_k, cusum_h: CUSUM参数
        """
        self.csv_path = csv_path
        self.params = spc_engine_params or {
            'mode': 'ewma',
            'lambda_': 0.2,
            'ewma_mu0': 0.0,
            'ewma_sigma': 1.0,
            'cusum_mu0': 0.0,
            'cusum_sigma': 1.0,
            'cusum_k': 0.5,
            'cusum_h': 5.0,
        }

        # 解析参数
        self.mode = self.params.get('mode', 'ewma')
        self.lambda_ = self.params.get('lambda_', 0.2)
        self.ewma_mu0 = self.params.get('ewma_mu0', 0.0)
        self.ewma_sigma = self.params.get('ewma_sigma', 1.0)
        self.cusum_mu0 = self.params.get('cusum_mu0', 0.0)
        self.cusum_sigma = self.params.get('cusum_sigma', 1.0)
        self.cusum_k = self.params.get('cusum_k', 0.5)
        self.cusum_h = self.params.get('cusum_h', 5.0)

        # 突破判定阈值（控制限倍数）
        self.breach_threshold = self.params.get('breach_threshold', 3.0)

        # 回溯结果
        self.results: Dict[Tuple[str, str], DryRunResult] = {}

    def run(self) -> Dict[Tuple[str, str], DryRunResult]:
        """
        执行回溯分析

        Returns:
            Dict: {(department, indicator_name): DryRunResult}
        """
        from csv_importer import CsvImporter

        # 导入数据
        importer = CsvImporter()
        records = importer.import_csv(self.csv_path)

        if not records:
            raise ValueError(f"CSV文件为空或无法解析: {self.csv_path}")

        # 按科室×指标分组
        grouped: Dict[Tuple[str, str], List[IndicatorRecord]] = defaultdict(list)
        for record in records:
            key = (record.department, record.indicator_name)
            grouped[key].append(record)

        # 对每个组合进行流式SPC分析
        for (dept, indicator), recs in grouped.items():
            # 按时间排序
            recs.sort(key=lambda r: r.timestamp)

            result = self._analyze_indicator(dept, indicator, recs)
            self.results[(dept, indicator)] = result

        return self.results

    def _analyze_indicator(
        self,
        department: str,
        indicator_name: str,
        records: List[IndicatorRecord]
    ) -> DryRunResult:
        """
        对单个指标进行流式SPC分析

        Args:
            department: 科室
            indicator_name: 指标名
            records: 按时间排序的记录

        Returns:
            DryRunResult: 回溯结果
        """
        result = DryRunResult(
            department=department,
            indicator_name=indicator_name,
            total_observations=len(records),
            date_range_start=records[0].timestamp if records else None,
            date_range_end=records[-1].timestamp if records else None,
        )

        if len(records) < 5:
            # 数据太少，无法进行有效的SPC分析
            return result

        # 计算基线统计量（用于设置控制限）
        values = [r.value for r in records]
        mu0 = sum(values) / len(values)
        # 使用样本标准差作为sigma
        variance = sum((v - mu0) ** 2 for v in values) / len(values)
        sigma = variance ** 0.5
        if sigma == 0:
            sigma = 1.0  # 避免除零

        # 创建SPC引擎（使用计算出的基线）
        engine = SPCStreamEngine(
            mode=self.mode,
            lambda_=self.lambda_,
            ewma_mu0=mu0,
            ewma_sigma=sigma,
            ewma_l=self.breach_threshold,
            cusum_mu0=mu0,
            cusum_sigma=sigma,
            cusum_k=self.cusum_k,
            cusum_h=self.cusum_h,
        )

        # 状态追踪
        alarms: List[Dict[str, Any]] = []
        first_alarm_time: Optional[datetime] = None

        # 突破点追踪
        breach_points: List[BreachPoint] = []
        pending_breach: Optional[BreachPoint] = None

        # 流式处理每条记录
        for record in records:
            spc_result = engine.update(record.value)

            # 记录告警
            if spc_result.is_alarm:
                alarm_info = {
                    'timestamp': record.timestamp,
                    'value': record.value,
                    'alarm_level': spc_result.alarm_level,
                    'triggered_rules': spc_result.wer_result.triggered_rules if spc_result.wer_result else [],
                    'ewma_value': spc_result.ewma_result.ewma_value if spc_result.ewma_result else None,
                    'cusum_plus': spc_result.cusum_result.cusum_plus if spc_result.cusum_result else None,
                    'cusum_minus': spc_result.cusum_result.cusum_minus if spc_result.cusum_result else None,
                }
                alarms.append(alarm_info)
                result.total_alarms += 1

                if first_alarm_time is None:
                    first_alarm_time = record.timestamp

                # 检查是否形成突破点（告警后连续超过控制限）
                if pending_breach is None and spc_result.is_alarm:
                    # 开始追踪潜在突破
                    pending_breach = BreachPoint(
                        department=department,
                        indicator_name=indicator_name,
                        breach_time=record.timestamp,
                        breach_value=record.value,
                        rule_triggered=','.join(spc_result.wer_result.triggered_rules) if spc_result.wer_result else 'UNKNOWN',
                        prior_alarm_time=record.timestamp,
                        prior_alarm_value=record.value,
                    )

            # 检测是否突破控制限（值持续偏离）
            if pending_breach:
                # 检查是否回到正常范围（突破结束）
                # 控制限：mu0 ± 3*sigma
                ucl = mu0 + self.breach_threshold * sigma
                lcl = mu0 - self.breach_threshold * sigma

                if record.value < lcl or record.value > ucl:
                    # 仍在偏离中，更新breach信息
                    pending_breach.breach_time = record.timestamp
                    pending_breach.breach_value = record.value
                else:
                    # 回到正常范围，结束当前突破
                    if pending_breach.prior_alarm_time:
                        lead_days = (pending_breach.breach_time - pending_breach.prior_alarm_time).days
                        if lead_days < 0:
                            lead_days = 0
                        pending_breach.lead_days = lead_days

                    breach_points.append(pending_breach)
                    pending_breach = None

        # 处理最后一个pending breach
        if pending_breach:
            if pending_breach.prior_alarm_time:
                lead_days = (pending_breach.breach_time - pending_breach.prior_alarm_time).days
                if lead_days < 0:
                    lead_days = 0
                pending_breach.lead_days = lead_days
            breach_points.append(pending_breach)

        # 更新结果
        result.breach_points = breach_points
        result.breach_count = len(breach_points)
        result.first_alarm_time = first_alarm_time
        result.alarm_details = alarms

        # 计算时差统计
        if breach_points:
            lead_days_list = [bp.lead_days for bp in breach_points if bp.lead_days > 0]
            if lead_days_list:
                result.avg_lead_days = sum(lead_days_list) / len(lead_days_list)
                result.max_lead_days = max(lead_days_list)
                result.min_lead_days = min(lead_days_list)

            # 计算漏报率（有预警的突破/总突破）
            warned_breaches = [bp for bp in breach_points if bp.lead_days > 0]
            result.miss_rate = 1.0 - (len(warned_breaches) / len(breach_points)) if breach_points else 0.0

        return result

    def get_summary(self) -> Dict[str, Any]:
        """
        获取汇总统计

        Returns:
            包含汇总统计的字典
        """
        if not self.results:
            return {}

        total_indicators = len(self.results)
        total_breaches = sum(r.breach_count for r in self.results.values())
        total_alarms = sum(r.total_alarms for r in self.results.values())

        # 计算平均预警提前天数
        all_lead_days = []
        for r in self.results.values():
            for bp in r.breach_points:
                if bp.lead_days > 0:
                    all_lead_days.append(bp.lead_days)

        avg_lead = sum(all_lead_days) / len(all_lead_days) if all_lead_days else 0

        # 找出预警最准的Top5指标
        indicator_scores = []
        for key, r in self.results.items():
            score = r.avg_lead_days if r.avg_lead_days > 0 else -r.miss_rate * 100
            indicator_scores.append((key, score, r))

        indicator_scores.sort(key=lambda x: x[1], reverse=True)
        top5 = [
            {
                'department': r.department,
                'indicator_name': r.indicator_name,
                'avg_lead_days': r.avg_lead_days,
                'breach_count': r.breach_count,
                'miss_rate': r.miss_rate,
            }
            for _, _, r in indicator_scores[:5]
        ]

        # 科室汇总
        dept_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            'total_breaches': 0,
            'total_alarms': 0,
            'avg_lead_days': 0,
        })

        for r in self.results.values():
            dept_stats[r.department]['total_breaches'] += r.breach_count
            dept_stats[r.department]['total_alarms'] += r.total_alarms

        for dept, stats in dept_stats.items():
            if stats['total_breaches'] > 0:
                # 计算该科室所有指标的加权平均
                leads = []
                for r in self.results.values():
                    if r.department == dept:
                        for bp in r.breach_points:
                            if bp.lead_days > 0:
                                leads.append(bp.lead_days)
                if leads:
                    dept_stats[dept]['avg_lead_days'] = sum(leads) / len(leads)

        # 排序科室（按告警数量）
        dept_ranking = [
            {'department': dept, **stats}
            for dept, stats in sorted(
                dept_stats.items(),
                key=lambda x: x[1]['total_breaches'],
                reverse=True
            )
        ]

        return {
            'total_indicators': total_indicators,
            'total_breaches': total_breaches,
            'total_alarms': total_alarms,
            'avg_lead_days': round(avg_lead, 2),
            'top5_indicators': top5,
            'department_ranking': dept_ranking,
        }

    def export_to_dict(self) -> Dict[str, Any]:
        """
        导出所有结果为字典格式

        Returns:
            包含完整回溯结果的字典
        """
        return {
            'params': self.params,
            'csv_path': str(self.csv_path),
            'run_time': datetime.now().isoformat(),
            'results': {
                f"{dept}_{indicator}": result.to_dict()
                for (dept, indicator), result in self.results.items()
            },
            'summary': self.get_summary(),
        }

    def save_report(self, output_path: str) -> None:
        """
        保存报告为JSON文件

        Args:
            output_path: 输出文件路径
        """
        import json

        output_data = self.export_to_dict()

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    import sys
    import os

    # 检查命令行参数
    if len(sys.argv) > 1:
        csv_path = sys.argv[1]
    else:
        # 使用示例数据
        csv_path = os.path.join(
            os.path.dirname(__file__),
            'data',
            'sample_indicators.csv'
        )

    if not os.path.exists(csv_path):
        print(f"错误: 文件不存在 - {csv_path}")
        sys.exit(1)

    print("=== 质控指标历史回溯分析 ===")
    print(f"数据文件: {csv_path}")
    print()

    # 创建回溯报告器
    reporter = DryRunReporter(
        csv_path=csv_path,
        spc_engine_params={
            'mode': 'ewma',
            'lambda_': 0.2,
            'ewma_mu0': 0.0,  # 将自动从数据计算
            'ewma_sigma': 1.0,  # 将自动从数据计算
            'breach_threshold': 3.0,
        }
    )

    # 执行回溯
    print("正在执行回溯分析...")
    results = reporter.run()
    print(f"分析完成，共 {len(results)} 个指标")
    print()

    # 输出汇总
    summary = reporter.get_summary()
    print("=== 汇总统计 ===")
    print(f"总指标数: {summary['total_indicators']}")
    print(f"总突破次数: {summary['total_breaches']}")
    print(f"总告警次数: {summary['total_alarms']}")
    print(f"平均预警提前天数: {summary['avg_lead_days']} 天")
    print()

    if summary['top5_indicators']:
        print("=== 预警最准的Top5指标 ===")
        for i, item in enumerate(summary['top5_indicators'], 1):
            print(f"{i}. {item['department']} - {item['indicator_name']}")
            print(f"   平均提前 {item['avg_lead_days']} 天，突破 {item['breach_count']} 次，漏报率 {item['miss_rate']*100:.1f}%")

    print()

    # 保存详细报告
    output_json = os.path.join(
        os.path.dirname(__file__),
        'data',
        'sample_dryrun_output.json'
    )
    reporter.save_report(output_json)
    print(f"详细报告已保存: {output_json}")