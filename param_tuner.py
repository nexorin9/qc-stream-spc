"""
SPC参数自动调优模块
对已知有问题的历史片段，自动搜索最优EWMA lambda或CUSUM K/h参数
"""
import json
import math
import os
import statistics
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
from itertools import product

from data_models import IndicatorRecord
from csv_importer import CsvImporter
from spc_stream_engine import SPCStreamEngine
from dry_run_reporter import DryRunReporter, BreachPoint


@dataclass
class TuningResult:
    """单个参数组合的调优结果"""
    params: Dict[str, float]
    avg_lead_days: float      # 平均预警提前天数
    max_lead_days: int        # 最长提前天数
    miss_rate: float          # 漏报率
    false_positive_rate: float # 误报率
    total_alarms: int         # 总告警数
    breach_count: int         # 突破次数
    score: float              # 综合评分


@dataclass
class TuneResult:
    """完整调优结果"""
    mode: str
    best_params: Dict[str, float]
    best_score: float
    all_results: List[TuningResult]
    tuning_time_seconds: float


class ParamTuner:
    """
    SPC参数自动调优器

    对已知有问题的历史片段进行网格搜索，
    找到「预警提前量最大且误报最少」的最优参数组合
    """

    def __init__(
        self,
        csv_path: str,
        mode: str = 'ewma',
        breach_threshold: float = 3.0
    ):
        """
        初始化参数调优器

        Args:
            csv_path: 历史数据CSV文件路径
            mode: 'ewma' 或 'cusum'
            breach_threshold: 突破判定阈值（控制限倍数）
        """
        self.csv_path = csv_path
        self.mode = mode
        self.breach_threshold = breach_threshold

        # 加载数据
        self._load_data()

        # EWMA参数搜索空间
        self._ewma_lambda_range = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5]
        self._ewma_l_range = [2.5, 3.0, 3.5]

        # CUSUM参数搜索空间
        self._cusum_k_range = [0.25, 0.5, 0.75, 1.0]
        self._cusum_h_range = [4.0, 5.0, 6.0]

        # 权重：误报率权重（可配置）
        self.false_positive_weight = 2.0

    def _load_data(self):
        """加载并预处理数据"""
        importer = CsvImporter()
        self.records = importer.import_csv(self.csv_path)

        if not self.records:
            raise ValueError(f"CSV文件为空或无法解析: {self.csv_path}")

        # 按科室×指标分组
        from collections import defaultdict
        self.grouped: Dict[Tuple[str, str], List[IndicatorRecord]] = defaultdict(list)
        for record in self.records:
            key = (record.department, record.indicator_name)
            self.grouped[key].append(record)

        # 按时间排序
        for recs in self.grouped.values():
            recs.sort(key=lambda r: r.timestamp)

    def _calculate_baseline(self, records: List[IndicatorRecord]) -> Tuple[float, float]:
        """计算基线统计量"""
        values = [r.value for r in records]
        mu0 = sum(values) / len(values)
        variance = sum((v - mu0) ** 2 for v in values) / len(values)
        sigma = variance ** 0.5
        if sigma == 0:
            sigma = 1.0
        return mu0, sigma

    def _run_stream_analysis(
        self,
        records: List[IndicatorRecord],
        params: Dict[str, float]
    ) -> Tuple[int, List[Dict[str, Any]], List[BreachPoint]]:
        """
        对单指标运行流式分析

        Returns:
            (breach_count, alarms, breach_points)
        """
        if len(records) < 5:
            return 0, [], []

        mu0, sigma = self._calculate_baseline(records)

        if self.mode == 'ewma':
            engine = SPCStreamEngine(
                mode='ewma',
                lambda_=params.get('lambda_', 0.2),
                ewma_mu0=mu0,
                ewma_sigma=sigma,
                ewma_l=params.get('l', 3.0),
                cusum_mu0=mu0,
                cusum_sigma=sigma,
                cusum_k=params.get('k', 0.5),
                cusum_h=params.get('h', 5.0),
            )
        else:
            engine = SPCStreamEngine(
                mode='cusum',
                lambda_=params.get('lambda_', 0.2),
                ewma_mu0=mu0,
                ewma_sigma=sigma,
                ewma_l=params.get('l', 3.0),
                cusum_mu0=mu0,
                cusum_sigma=sigma,
                cusum_k=params.get('k', 0.5),
                cusum_h=params.get('h', 5.0),
            )
            engine.set_mode('cusum')

        alarms: List[Dict[str, Any]] = []
        alarm_times: List[datetime] = []
        breach_points: List[BreachPoint] = []
        pending_breach: Optional[BreachPoint] = None

        for record in records:
            result = engine.update(record.value)

            if result.is_alarm:
                alarm_info = {
                    'timestamp': record.timestamp,
                    'value': record.value,
                }
                alarms.append(alarm_info)
                alarm_times.append(record.timestamp)

                if pending_breach is None:
                    pending_breach = BreachPoint(
                        department=record.department,
                        indicator_name=record.indicator_name,
                        breach_time=record.timestamp,
                        breach_value=record.value,
                        rule_triggered=','.join(result.wer_result.triggered_rules) if result.wer_result else 'UNKNOWN',
                        prior_alarm_time=record.timestamp,
                        prior_alarm_value=record.value,
                    )

            # 检测突破
            if pending_breach:
                ucl = mu0 + self.breach_threshold * sigma
                lcl = mu0 - self.breach_threshold * sigma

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

        return len(breach_points), alarms, breach_points

    def _evaluate_params(
        self,
        params: Dict[str, float]
    ) -> TuningResult:
        """
        评估一组参数的性能

        Returns:
            TuningResult: 包含各项指标的评估结果
        """
        total_lead_days = 0
        total_lead_count = 0
        max_lead = 0
        total_breach_count = 0
        total_alarms = 0
        warned_breaches = 0

        for (dept, indicator), records in self.grouped.items():
            breach_count, alarms, breach_points = self._run_stream_analysis(records, params)

            total_breach_count += breach_count
            total_alarms += len(alarms)

            for bp in breach_points:
                if bp.lead_days > 0:
                    total_lead_days += bp.lead_days
                    total_lead_count += 1
                    max_lead = max(max_lead, bp.lead_days)
                    warned_breaches += 1

        # 计算平均值
        avg_lead = total_lead_days / total_lead_count if total_lead_count > 0 else 0
        miss_rate = 1.0 - (warned_breaches / total_breach_count) if total_breach_count > 0 else 1.0
        false_positive_rate = (total_alarms - warned_breaches) / total_alarms if total_alarms > 0 else 0

        # 综合评分
        score = avg_lead - self.false_positive_weight * false_positive_rate * 10

        return TuningResult(
            params=params,
            avg_lead_days=avg_lead,
            max_lead_days=max_lead,
            miss_rate=miss_rate,
            false_positive_rate=false_positive_rate,
            total_alarms=total_alarms,
            breach_count=total_breach_count,
            score=score
        )

    def tune_ewma(self) -> TuneResult:
        """
        网格搜索最优EWMA参数

        Returns:
            TuneResult: 包含最优参数和完整搜索结果
        """
        print("开始EWMA参数调优...")
        print(f"  lambda范围: {self._ewma_lambda_range}")
        print(f"  L范围: {self._ewma_l_range}")

        start_time = datetime.now()
        results: List[TuningResult] = []

        # 生成参数组合
        param_combinations = list(product(self._ewma_lambda_range, self._ewma_l_range))
        total_combinations = len(param_combinations)

        print(f"  共 {total_combinations} 种参数组合")

        for i, (lambda_, l) in enumerate(param_combinations, 1):
            params = {'lambda_': lambda_, 'l': l}
            result = self._evaluate_params(params)
            results.append(result)

            if i % 10 == 0 or i == total_combinations:
                print(f"  进度: {i}/{total_combinations} ({i*100//total_combinations}%)")

        # 找最优
        results.sort(key=lambda x: x.score, reverse=True)
        best = results[0]

        elapsed = (datetime.now() - start_time).total_seconds()

        print(f"\n最优参数: lambda={best.params['lambda_']}, L={best.params['l']}")
        print(f"  平均预警提前: {best.avg_lead_days:.1f} 天")
        print(f"  漏报率: {best.miss_rate*100:.1f}%")
        print(f"  误报率: {best.false_positive_rate*100:.1f}%")
        print(f"  综合评分: {best.score:.2f}")
        print(f"  耗时: {elapsed:.1f}秒")

        return TuneResult(
            mode='ewma',
            best_params=best.params,
            best_score=best.score,
            all_results=results,
            tuning_time_seconds=elapsed
        )

    def tune_cusum(self) -> TuneResult:
        """
        网格搜索最优CUSUM参数

        Returns:
            TuneResult: 包含最优参数和完整搜索结果
        """
        print("开始CUSUM参数调优...")
        print(f"  K范围: {self._cusum_k_range}")
        print(f"  h范围: {self._cusum_h_range}")

        start_time = datetime.now()
        results: List[TuningResult] = []

        # 生成参数组合
        param_combinations = list(product(self._cusum_k_range, self._cusum_h_range))
        total_combinations = len(param_combinations)

        print(f"  共 {total_combinations} 种参数组合")

        for i, (k, h) in enumerate(param_combinations, 1):
            params = {'k': k, 'h': h}
            result = self._evaluate_params(params)
            results.append(result)

            if i % 10 == 0 or i == total_combinations:
                print(f"  进度: {i}/{total_combinations} ({i*100//total_combinations}%)")

        # 找最优
        results.sort(key=lambda x: x.score, reverse=True)
        best = results[0]

        elapsed = (datetime.now() - start_time).total_seconds()

        print(f"\n最优参数: k={best.params['k']}, h={best.params['h']}")
        print(f"  平均预警提前: {best.avg_lead_days:.1f} 天")
        print(f"  漏报率: {best.miss_rate*100:.1f}%")
        print(f"  误报率: {best.false_positive_rate*100:.1f}%")
        print(f"  综合评分: {best.score:.2f}")
        print(f"  耗时: {elapsed:.1f}秒")

        return TuneResult(
            mode='cusum',
            best_params=best.params,
            best_score=best.score,
            all_results=results,
            tuning_time_seconds=elapsed
        )

    def tune(self) -> TuneResult:
        """
        执行调优（根据当前模式选择EWMA或CUSUM）

        Returns:
            TuneResult: 调优结果
        """
        if self.mode == 'ewma':
            return self.tune_ewma()
        else:
            return self.tune_cusum()

    def save_results(self, result: TuneResult, output_path: str) -> None:
        """
        保存调优结果到JSON文件

        Args:
            result: 调优结果
            output_path: 输出文件路径
        """
        output_data = {
            'mode': result.mode,
            'best_params': result.best_params,
            'best_score': round(result.best_score, 4),
            'tuning_time_seconds': round(result.tuning_time_seconds, 2),
            'total_combinations_tested': len(result.all_results),
            'top5_results': [
                {
                    'params': r.params,
                    'avg_lead_days': round(r.avg_lead_days, 2),
                    'max_lead_days': r.max_lead_days,
                    'miss_rate': round(r.miss_rate, 4),
                    'false_positive_rate': round(r.false_positive_rate, 4),
                    'score': round(r.score, 4),
                }
                for r in result.all_results[:5]
            ],
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

    def print_recommendation(self, result: TuneResult) -> None:
        """
        打印推荐参数和使用建议

        Args:
            result: 调优结果
        """
        print("\n" + "="*60)
        print("参数推荐")
        print("="*60)

        if result.mode == 'ewma':
            print(f"\n推荐EWMA参数配置:")
            print(f"  lambda = {result.best_params['lambda_']}  # 平滑系数，越小越敏感")
            print(f"  L = {result.best_params['l']}             # 控制限系数（3σ）")
            print("\n应用到config/ewma_default.yaml:")
            print(f"  lambda_: {result.best_params['lambda_']}")
            print(f"  l: {result.best_params['l']}")
        else:
            print(f"\n推荐CUSUM参数配置:")
            print(f"  k = {result.best_params['k']}  # 偏移检测敏感度，越小越敏感")
            print(f"  h = {result.best_params['h']}  # 控制限，越小检测越快但误报越高")
            print("\n应用到config/cusum_default.yaml:")
            print(f"  k: {result.best_params['k']}")
            print(f"  h: {result.best_params['h']}")

        print("\n评分说明:")
        print(f"  综合评分 = 平均预警提前天数 - {self.false_positive_weight} × 误报率×10")
        print(f"  当前最优评分: {result.best_score:.2f}")


def main():
    """CLI入口"""
    import argparse

    parser = argparse.ArgumentParser(
        description='SPC参数自动调优工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  python param_tuner.py data/sample_indicators.csv --mode=ewma
  python param_tuner.py data/sample_indicators.csv --mode=cusum --output=tuning_result.json
        '''
    )

    parser.add_argument('csv_path', help='历史数据CSV文件路径')
    parser.add_argument('--mode', '-m', choices=['ewma', 'cusum'], default='ewma',
                        help='SPC模式（默认ewma）')
    parser.add_argument('--output', '-o', default=None,
                        help='结果输出文件路径（JSON格式）')
    parser.add_argument('--weight', '-w', type=float, default=2.0,
                        help='误报率权重（默认2.0）')
    parser.add_argument('--department', '-d', default=None,
                        help='只分析特定科室')
    parser.add_argument('--indicator', '-i', default=None,
                        help='只分析特定指标')

    args = parser.parse_args()

    if not os.path.exists(args.csv_path):
        print(f"错误: 文件不存在 - {args.csv_path}")
        return

    print("="*60)
    print("SPC参数自动调优")
    print("="*60)
    print(f"数据文件: {args.csv_path}")
    print(f"模式: {args.mode.upper()}")
    print(f"误报权重: {args.weight}")
    print()

    # 创建调优器
    tuner = ParamTuner(
        csv_path=args.csv_path,
        mode=args.mode
    )
    tuner.false_positive_weight = args.weight

    # 科室/指标过滤
    if args.department or args.indicator:
        original_grouped = tuner.grouped
        from collections import defaultdict
        tuner.grouped = defaultdict(list)
        for (dept, ind), recs in original_grouped.items():
            if args.department and args.department != dept:
                continue
            if args.indicator and args.indicator != ind:
                continue
            tuner.grouped[(dept, ind)] = recs

        print(f"过滤后指标数: {len(tuner.grouped)}")

    # 执行调优
    result = tuner.tune()

    # 打印推荐
    tuner.print_recommendation(result)

    # 保存结果
    if args.output:
        tuner.save_results(result, args.output)
        print(f"\n结果已保存: {args.output}")
    else:
        # 默认保存到data目录
        default_output = os.path.join(
            os.path.dirname(__file__),
            'data',
            f'tuning_result_{args.mode}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
        )
        tuner.save_results(result, default_output)
        print(f"\n结果已保存: {default_output}")


if __name__ == '__main__':
    main()