"""
多指标批量回溯模式（Batch Dry-Run）
对所有可用指标并行执行Dry-Run分析，输出综合报告
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
from collections import defaultdict
import json
import os
from pathlib import Path

from data_models import IndicatorRecord
from csv_importer import CsvImporter
from spc_stream_engine import SPCStreamEngine
from dry_run_reporter import DryRunReporter, DryRunResult, BreachPoint


@dataclass
class BatchDryRunResult:
    """批量回溯结果汇总"""
    total_indicators: int = 0
    total_breaches: int = 0
    total_alarms: int = 0
    avg_lead_days: float = 0.0
    indicators_with_warnings: int = 0
    indicators_without_warnings: int = 0

    # Top N 指标
    top5_indicators: List[Dict[str, Any]] = field(default_factory=list)
    worst5_indicators: List[Dict[str, Any]] = field(default_factory=list)

    # 科室排名
    department_ranking: List[Dict[str, Any]] = field(default_factory=list)

    # 详细结果（字典格式）
    details: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    # 执行时间
    execution_time_seconds: float = 0.0
    run_time: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'total_indicators': self.total_indicators,
            'total_breaches': self.total_breaches,
            'total_alarms': self.total_alarms,
            'avg_lead_days': round(self.avg_lead_days, 2),
            'indicators_with_warnings': self.indicators_with_warnings,
            'indicators_without_warnings': self.indicators_without_warnings,
            'top5_indicators': self.top5_indicators,
            'worst5_indicators': self.worst5_indicators,
            'department_ranking': self.department_ranking,
            'details': self.details,
            'execution_time_seconds': round(self.execution_time_seconds, 2),
            'run_time': self.run_time,
        }


class BatchDryRunner:
    """
    多指标批量回溯执行器

    对CSV中的所有(department, indicator)组合并行执行Dry-Run分析，
    汇总结果并生成综合报告
    """

    def __init__(
        self,
        csv_path: str,
        spc_engine_params: Optional[Dict[str, Any]] = None,
        max_workers: int = 4
    ):
        """
        初始化批量回溯执行器

        Args:
            csv_path: CSV数据文件路径
            spc_engine_params: SPC引擎参数
            max_workers: 并行工作线程数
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
            'breach_threshold': 3.0,
        }
        self.max_workers = max_workers
        self.result = BatchDryRunResult()

    def run_all(self) -> BatchDryRunResult:
        """
        对所有指标执行批量回溯

        Returns:
            BatchDryRunResult: 批量回溯结果
        """
        start_time = datetime.now()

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

        # 转换为列表以支持并行
        indicator_groups = list(grouped.items())
        total_indicators = len(indicator_groups)

        print(f"开始批量回溯分析，共 {total_indicators} 个指标组合")
        print(f"使用 {self.max_workers} 个并行工作线程")

        # 并行执行回溯
        all_results: Dict[Tuple[str, str], DryRunResult] = {}
        completed = 0

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(self._analyze_indicator, dept, indicator, recs): (dept, indicator)
                for (dept, indicator), recs in indicator_groups
            }

            for future in as_completed(futures):
                dept, indicator = futures[future]
                try:
                    result = future.result()
                    all_results[(dept, indicator)] = result
                    completed += 1
                    print(f"[{completed}/{total_indicators}] {dept} - {indicator} 完成")
                except Exception as e:
                    print(f"[{completed}/{total_indicators}] {dept} - {indicator} 失败: {e}")

        # 汇总结果
        self._aggregate_results(all_results)

        # 记录执行时间
        end_time = datetime.now()
        self.result.execution_time_seconds = (end_time - start_time).total_seconds()
        self.result.run_time = end_time.isoformat()

        return self.result

    def _analyze_indicator(
        self,
        department: str,
        indicator_name: str,
        records: List[IndicatorRecord]
    ) -> DryRunResult:
        """
        对单个指标执行Dry-Run分析

        Args:
            department: 科室
            indicator_name: 指标名
            records: 按时间排序的记录

        Returns:
            DryRunResult: 回溯结果
        """
        # 创建独立的DryRunReporter实例
        reporter = DryRunReporter(
            csv_path=self.csv_path,
            spc_engine_params=self.params
        )

        # 直接对records进行分析（复用_analyze_indicator逻辑）
        return self._analyze_indicator_direct(department, indicator_name, records)

    def _analyze_indicator_direct(
        self,
        department: str,
        indicator_name: str,
        records: List[IndicatorRecord]
    ) -> DryRunResult:
        """
        直接分析单个指标（不依赖CSV文件）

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
            return result

        # 计算基线统计量
        values = [r.value for r in records]
        mu0 = sum(values) / len(values)
        variance = sum((v - mu0) ** 2 for v in values) / len(values)
        sigma = variance ** 0.5
        if sigma == 0:
            sigma = 1.0

        # 创建SPC引擎
        engine = SPCStreamEngine(
            mode=self.params.get('mode', 'ewma'),
            lambda_=self.params.get('lambda_', 0.2),
            ewma_mu0=mu0,
            ewma_sigma=sigma,
            ewma_l=self.params.get('breach_threshold', 3.0),
            cusum_mu0=mu0,
            cusum_sigma=sigma,
            cusum_k=self.params.get('cusum_k', 0.5),
            cusum_h=self.params.get('cusum_h', 5.0),
        )

        # 状态追踪
        alarms: List[Dict[str, Any]] = []
        first_alarm_time = None
        breach_points: List[BreachPoint] = []
        pending_breach: Optional[BreachPoint] = None
        breach_threshold = self.params.get('breach_threshold', 3.0)

        for record in records:
            spc_result = engine.update(record.value)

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

                if pending_breach is None:
                    pending_breach = BreachPoint(
                        department=department,
                        indicator_name=indicator_name,
                        breach_time=record.timestamp,
                        breach_value=record.value,
                        rule_triggered=','.join(spc_result.wer_result.triggered_rules) if spc_result.wer_result else 'UNKNOWN',
                        prior_alarm_time=record.timestamp,
                        prior_alarm_value=record.value,
                    )

            # 检测突破
            if pending_breach:
                ucl = mu0 + breach_threshold * sigma
                lcl = mu0 - breach_threshold * sigma

                if record.value < lcl or record.value > ucl:
                    pending_breach.breach_time = record.timestamp
                    pending_breach.breach_value = record.value
                else:
                    if pending_breach.prior_alarm_time:
                        lead_days = (pending_breach.breach_time - pending_breach.prior_alarm_time).days
                        if lead_days < 0:
                            lead_days = 0
                        pending_breach.lead_days = lead_days

                    breach_points.append(pending_breach)
                    pending_breach = None

        if pending_breach:
            if pending_breach.prior_alarm_time:
                lead_days = (pending_breach.breach_time - pending_breach.prior_alarm_time).days
                if lead_days < 0:
                    lead_days = 0
                pending_breach.lead_days = lead_days
            breach_points.append(pending_breach)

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

            warned_breaches = [bp for bp in breach_points if bp.lead_days > 0]
            result.miss_rate = 1.0 - (len(warned_breaches) / len(breach_points)) if breach_points else 0.0

        return result

    def _aggregate_results(
        self,
        all_results: Dict[Tuple[str, str], DryRunResult]
    ):
        """汇总所有指标的回溯结果"""
        self.result.total_indicators = len(all_results)

        total_breaches = 0
        total_alarms = 0
        all_lead_days = []
        indicators_with_warnings = 0
        indicators_without_warnings = 0

        indicator_scores = []
        dept_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            'total_breaches': 0,
            'total_alarms': 0,
            'avg_lead_days': 0.0,
            'breach_lead_days': [],
        })

        for (dept, indicator), r in all_results.items():
            total_breaches += r.breach_count
            total_alarms += r.total_alarms

            # 统计预警提前天数
            for bp in r.breach_points:
                if bp.lead_days > 0:
                    all_lead_days.append(bp.lead_days)
                    indicators_with_warnings += 1
                    dept_stats[dept]['breach_lead_days'].append(bp.lead_days)
                else:
                    indicators_without_warnings += 1

            dept_stats[dept]['total_breaches'] += r.breach_count
            dept_stats[dept]['total_alarms'] += r.total_alarms

            # 计算指标评分
            score = r.avg_lead_days if r.avg_lead_days > 0 else -r.miss_rate * 100
            indicator_scores.append({
                'department': dept,
                'indicator_name': indicator,
                'avg_lead_days': r.avg_lead_days,
                'max_lead_days': r.max_lead_days,
                'breach_count': r.breach_count,
                'total_alarms': r.total_alarms,
                'miss_rate': r.miss_rate,
                'score': score,
            })

            # 保存详细结果
            key = f"{dept}_{indicator}"
            self.result.details[key] = r.to_dict()

        self.result.total_breaches = total_breaches
        self.result.total_alarms = total_alarms
        self.result.avg_lead_days = sum(all_lead_days) / len(all_lead_days) if all_lead_days else 0.0
        self.result.indicators_with_warnings = indicators_with_warnings
        self.result.indicators_without_warnings = indicators_without_warnings

        # 计算科室排名
        for dept, stats in dept_stats.items():
            if stats['breach_lead_days']:
                stats['avg_lead_days'] = sum(stats['breach_lead_days']) / len(stats['breach_lead_days'])

        self.result.department_ranking = [
            {'department': dept, **stats}
            for dept, stats in sorted(
                dept_stats.items(),
                key=lambda x: x[1]['total_breaches'],
                reverse=True
            )
        ]

        # Top5 和 Worst5 指标
        indicator_scores.sort(key=lambda x: x['score'], reverse=True)
        self.result.top5_indicators = indicator_scores[:5]
        self.result.worst5_indicators = indicator_scores[-5:] if len(indicator_scores) >= 5 else indicator_scores

    def save_report(self, output_path: str) -> None:
        """
        保存批量回溯报告为JSON文件

        Args:
            output_path: 输出文件路径
        """
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(self.result.to_dict(), f, ensure_ascii=False, indent=2)

    def print_summary(self) -> None:
        """打印汇总报告到控制台"""
        r = self.result
        print("\n" + "=" * 60)
        print("批量回溯分析报告")
        print("=" * 60)
        print(f"总指标数: {r.total_indicators}")
        print(f"总突破次数: {r.total_breaches}")
        print(f"总告警次数: {r.total_alarms}")
        print(f"有预警的突破: {r.indicators_with_warnings}")
        print(f"无预警的突破（漏报）: {r.indicators_without_warnings}")
        print(f"平均预警提前天数: {r.avg_lead_days:.2f} 天")
        print(f"执行耗时: {r.execution_time_seconds:.2f} 秒")
        print()

        if r.top5_indicators:
            print("=== 预警最准的Top5指标 ===")
            for i, item in enumerate(r.top5_indicators, 1):
                print(f"{i}. {item['department']} - {item['indicator_name']}")
                print(f"   平均提前 {item['avg_lead_days']:.1f} 天，最大 {item['max_lead_days']} 天")
                print(f"   突破 {item['breach_count']} 次，漏报率 {item['miss_rate']*100:.1f}%")
            print()

        if r.worst5_indicators:
            print("=== 预警效果最差的指标 ===")
            for i, item in enumerate(r.worst5_indicators, 1):
                print(f"{i}. {item['department']} - {item['indicator_name']}")
                print(f"   平均提前 {item['avg_lead_days']:.1f} 天")
                print(f"   突破 {item['breach_count']} 次，漏报率 {item['miss_rate']*100:.1f}%")
            print()

        if r.department_ranking:
            print("=== 科室预警排名 ===")
            for i, dept in enumerate(r.department_ranking[:10], 1):
                print(f"{i}. {dept['department']}")
                print(f"   突破 {dept['total_breaches']} 次，告警 {dept['total_alarms']} 次")
                print(f"   平均预警提前 {dept['avg_lead_days']:.1f} 天")
            print()

        print("=" * 60)


def main():
    """CLI入口"""
    import sys
    import argparse

    parser = argparse.ArgumentParser(
        description='多指标批量回溯分析工具'
    )
    parser.add_argument(
        'csv_path',
        nargs='?',
        default=None,
        help='CSV数据文件路径'
    )
    parser.add_argument(
        '--output',
        '-o',
        default=None,
        help='输出报告路径（JSON格式）'
    )
    parser.add_argument(
        '--mode',
        default='ewma',
        choices=['ewma', 'cusum'],
        help='SPC模式（ewma或cusum）'
    )
    parser.add_argument(
        '--lambda',
        dest='lambda_',
        type=float,
        default=0.2,
        help='EWMA平滑系数 (0, 1]'
    )
    parser.add_argument(
        '--workers',
        type=int,
        default=4,
        help='并行工作线程数'
    )
    parser.add_argument(
        '--summary',
        action='store_true',
        help='打印汇总报告'
    )

    args = parser.parse_args()

    # 如果没有提供CSV路径，使用示例数据
    if not args.csv_path:
        args.csv_path = os.path.join(
            os.path.dirname(__file__),
            'data',
            'sample_indicators.csv'
        )

    if not os.path.exists(args.csv_path):
        print(f"错误: 文件不存在 - {args.csv_path}")
        sys.exit(1)

    print(f"数据文件: {args.csv_path}")
    print(f"SPC模式: {args.mode}")

    # 创建批量回溯执行器
    runner = BatchDryRunner(
        csv_path=args.csv_path,
        spc_engine_params={
            'mode': args.mode,
            'lambda_': args.lambda_,
            'breach_threshold': 3.0,
        },
        max_workers=args.workers
    )

    # 执行批量回溯
    print("\n开始批量回溯分析...")
    result = runner.run_all()

    # 打印汇总
    if args.summary:
        runner.print_summary()

    # 保存报告
    output_path = args.output
    if not output_path:
        output_path = os.path.join(
            os.path.dirname(__file__),
            'data',
            'sample_batch_output.json'
        )

    runner.save_report(output_path)
    print(f"\n报告已保存: {output_path}")


if __name__ == '__main__':
    main()