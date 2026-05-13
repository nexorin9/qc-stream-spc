"""
性能基准测试
测试大数据量（1000条/10000条记录）下的处理速度，确保流式处理不死机
"""
import os
import sys
import time
import tempfile
import shutil
from pathlib import Path
from datetime import datetime
import statistics

# 确保项目模块在路径中
project_dir = Path(__file__).parent.parent
sys.path.insert(0, str(project_dir))

from csv_importer import CsvImporter
from spc_stream_engine import SPCStreamEngine
from stream_simulator import DataStreamSimulator
from batch_dryrun import BatchDryRunner


def gen_benchmark_data(n: int, departments: int, indicators: int, output_path: str):
    """
    生成大数据量模拟数据

    Args:
        n: 总记录数
        departments: 科室数量
        indicators: 每个科室的指标数量
        output_path: 输出CSV路径
    """
    import csv
    import random
    from datetime import timedelta

    total_combinations = departments * indicators
    records_per_combination = max(1, n // total_combinations)

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['科室', '指标名称', '值', '时间'])

        base_date = datetime(2024, 1, 1)

        dept_names = [f'科室{i}' for i in range(1, departments + 1)]
        indicator_names = [f'指标{i}' for i in range(1, indicators + 1)]

        for dept in dept_names:
            for indicator in indicator_names:
                # 模拟均值和标准差
                mu = 100 + random.random() * 50
                sigma = 5 + random.random() * 10

                for day in range(records_per_combination):
                    # 偶尔注入漂移
                    if random.random() < 0.05:
                        mu += sigma * 0.5

                    value = mu + random.gauss(0, sigma)
                    timestamp = base_date + timedelta(days=day)
                    writer.writerow([
                        dept,
                        indicator,
                        f'{value:.2f}',
                        timestamp.strftime('%Y-%m-%d')
                    ])


def benchmark_import(n: int, departments: int, indicators: int) -> float:
    """
    测试导入性能

    Returns:
        耗时（秒）
    """
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        temp_path = f.name

    try:
        # 生成测试数据
        gen_benchmark_data(n, departments, indicators, temp_path)

        # 测试导入
        importer = CsvImporter()
        start = time.time()
        records = importer.import_csv(temp_path)
        elapsed = time.time() - start

        print(f"  导入 {len(records)} 条记录耗时: {elapsed:.3f} 秒")

        # 验证
        assert len(records) > 0, "应有记录导入"

        return elapsed
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def benchmark_spc_processing(n: int, departments: int, indicators: int) -> float:
    """
    测试SPC流式处理性能

    Returns:
        耗时（秒）
    """
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        temp_path = f.name

    try:
        # 生成测试数据
        gen_benchmark_data(n, departments, indicators, temp_path)

        # 导入数据
        importer = CsvImporter()
        records = importer.import_csv(temp_path)

        # 创建SPC引擎
        values = [float(r.value) for r in records if r.value is not None]
        est_mu0 = statistics.mean(values[:100]) if len(values) >= 100 else statistics.mean(values)
        est_sigma = statistics.stdev(values[:100]) if len(values) >= 100 else 1.0

        spc_engine = SPCStreamEngine(
            mode='ewma',
            lambda_=0.2,
            ewma_mu0=est_mu0,
            ewma_sigma=est_sigma,
            ewma_l=3.0,
            cusum_mu0=est_mu0,
            cusum_sigma=est_sigma,
            cusum_k=0.5,
            cusum_h=5.0
        )

        # 测试流式处理
        start = time.time()
        for record in records:
            spc_engine.update(float(record.value))
        elapsed = time.time() - start

        print(f"  处理 {len(records)} 条记录SPC流式更新耗时: {elapsed:.3f} 秒")

        return elapsed
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def benchmark_batch_dryrun(n: int, departments: int, indicators: int) -> float:
    """
    测试Dry-Run批量回溯性能

    Returns:
        耗时（秒）
    """
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        temp_path = f.name

    try:
        # 生成测试数据（减少数据量以加快测试）
        gen_benchmark_data(n, departments, indicators, temp_path)

        # 测试批量回溯
        runner = BatchDryRunner(
            csv_path=temp_path,
            spc_engine_params={
                'mode': 'ewma',
                'lambda_': 0.2,
                'breach_threshold': 3.0,
            },
            max_workers=2
        )

        start = time.time()
        result = runner.run_all()
        elapsed = time.time() - start

        print(f"  批量回溯 {result.total_indicators} 个指标耗时: {elapsed:.3f} 秒")

        return elapsed
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def run_benchmarks():
    """运行所有性能基准测试"""
    print("=" * 60)
    print("QC-Stream-SPC 性能基准测试")
    print("=" * 60)

    benchmarks = []

    # 测试1：小数据量（1000条）
    print("\n--- 测试1：小数据量（1000条）---")
    t1 = benchmark_import(1000, 10, 5)
    t2 = benchmark_spc_processing(1000, 10, 5)
    t3 = benchmark_batch_dryrun(1000, 10, 5)
    benchmarks.append(('小数据量_导入', t1, 2.0))
    benchmarks.append(('小数据量_SPC处理', t2, 3.0))
    benchmarks.append(('小数据量_批量回溯', t3, 10.0))

    # 测试2：中等数据量（5000条）
    print("\n--- 测试2：中等数据量（5000条）---")
    t1 = benchmark_import(5000, 25, 10)
    t2 = benchmark_spc_processing(5000, 25, 10)
    t3 = benchmark_batch_dryrun(5000, 25, 10)
    benchmarks.append(('中等数据量_导入', t1, 3.0))
    benchmarks.append(('中等数据量_SPC处理', t2, 5.0))
    benchmarks.append(('中等数据量_批量回溯', t3, 20.0))

    # 测试3：大数据量（10000条）
    print("\n--- 测试3：大数据量（10000条）---")
    t1 = benchmark_import(10000, 50, 20)
    t2 = benchmark_spc_processing(10000, 50, 20)
    t3 = benchmark_batch_dryrun(10000, 50, 20)
    benchmarks.append(('大数据量_导入', t1, 5.0))
    benchmarks.append(('大数据量_SPC处理', t2, 10.0))
    benchmarks.append(('大数据量_批量回溯', t3, 30.0))

    # 汇总结果
    print("\n" + "=" * 60)
    print("性能基准测试结果汇总")
    print("=" * 60)
    print(f"{'测试项':<30} {'实际耗时':>10} {'阈值':>10} {'结果':>8}")
    print("-" * 60)

    all_passed = True
    for name, actual, threshold in benchmarks:
        passed = actual <= threshold
        status = "PASS" if passed else "FAIL"
        if not passed:
            all_passed = False
        print(f"{name:<30} {actual:>10.3f}s {threshold:>10.3f}s {status:>8}")

    print("-" * 60)

    if all_passed:
        print("所有性能测试通过！")
    else:
        print("部分性能测试未通过，请优化！")

    return all_passed


if __name__ == '__main__':
    success = run_benchmarks()
    sys.exit(0 if success else 1)