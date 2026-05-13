"""
测试多指标批量回溯模式
"""
import os
import sys
import json
import tempfile
from datetime import datetime, timedelta

# 确保项目路径在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from batch_dryrun import BatchDryRunner, BatchDryRunResult
from data_models import IndicatorRecord


def test_batch_dry_runner_init():
    """测试BatchDryRunner初始化"""
    csv_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'data',
        'sample_indicators.csv'
    )
    runner = BatchDryRunner(
        csv_path=csv_path,
        spc_engine_params={'mode': 'ewma', 'lambda_': 0.2},
        max_workers=2
    )
    assert runner.max_workers == 2
    assert runner.params['mode'] == 'ewma'
    print("[PASS] test_batch_dry_runner_init")


def test_batch_dry_runner_result_structure():
    """测试BatchDryRunResult数据结构"""
    result = BatchDryRunResult()
    assert result.total_indicators == 0
    assert result.total_breaches == 0
    assert result.avg_lead_days == 0.0
    assert isinstance(result.top5_indicators, list)
    assert isinstance(result.department_ranking, list)
    print("[PASS] test_batch_dry_runner_result_structure")


def test_batch_dry_runner_run_all():
    """测试批量回溯执行"""
    csv_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'data',
        'sample_indicators.csv'
    )

    if not os.path.exists(csv_path):
        print(f"[SKIP] 测试数据不存在: {csv_path}")
        return

    runner = BatchDryRunner(
        csv_path=csv_path,
        spc_engine_params={
            'mode': 'ewma',
            'lambda_': 0.2,
            'breach_threshold': 3.0,
        },
        max_workers=2
    )

    result = runner.run_all()

    assert result.total_indicators > 0, "应有指标数据"
    assert result.total_breaches >= 0, "突破次数应>=0"
    assert result.total_alarms >= 0, "告警次数应>=0"
    assert result.execution_time_seconds > 0, "应有执行时间"
    assert isinstance(result.top5_indicators, list), "Top5应是列表"
    assert isinstance(result.department_ranking, list), "科室排名应是列表"

    print(f"[PASS] test_batch_dry_runner_run_all")
    print(f"   分析了 {result.total_indicators} 个指标")
    print(f"   执行耗时 {result.execution_time_seconds:.2f} 秒")


def test_batch_dry_runner_aggregation():
    """测试结果聚合功能"""
    csv_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'data',
        'sample_indicators.csv'
    )

    if not os.path.exists(csv_path):
        print(f"[SKIP] 测试数据不存在: {csv_path}")
        return

    runner = BatchDryRunner(
        csv_path=csv_path,
        max_workers=2
    )

    result = runner.run_all()

    # 验证Top5和Worst5
    if len(result.top5_indicators) > 0:
        assert 'department' in result.top5_indicators[0]
        assert 'indicator_name' in result.top5_indicators[0]
        assert 'avg_lead_days' in result.top5_indicators[0]

    # 验证科室排名
    for dept in result.department_ranking:
        assert 'department' in dept
        assert 'total_breaches' in dept

    print("[PASS] test_batch_dry_runner_aggregation")


def test_batch_dry_runner_cusum_mode():
    """测试CUSUM模式批量回溯"""
    csv_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'data',
        'sample_indicators.csv'
    )

    if not os.path.exists(csv_path):
        print(f"[SKIP] 测试数据不存在: {csv_path}")
        return

    runner = BatchDryRunner(
        csv_path=csv_path,
        spc_engine_params={
            'mode': 'cusum',
            'cusum_k': 0.5,
            'cusum_h': 5.0,
            'breach_threshold': 3.0,
        },
        max_workers=2
    )

    result = runner.run_all()

    assert result.total_indicators > 0, "应有指标数据"
    print(f"[PASS] test_batch_dry_runner_cusum_mode")


def test_batch_dry_runner_save_report():
    """测试报告保存功能"""
    csv_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'data',
        'sample_indicators.csv'
    )

    if not os.path.exists(csv_path):
        print(f"[SKIP] 测试数据不存在: {csv_path}")
        return

    runner = BatchDryRunner(
        csv_path=csv_path,
        max_workers=2
    )

    result = runner.run_all()

    # 创建临时文件
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        temp_path = f.name

    try:
        runner.save_report(temp_path)
        assert os.path.exists(temp_path), "报告文件应已创建"

        # 验证JSON格式
        with open(temp_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            assert 'total_indicators' in data
            assert 'top5_indicators' in data

        print(f"[PASS] test_batch_dry_runner_save_report")
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def test_result_to_dict():
    """测试结果序列化"""
    result = BatchDryRunResult(
        total_indicators=10,
        total_breaches=5,
        total_alarms=20,
        avg_lead_days=2.5,
        execution_time_seconds=1.5,
        run_time=datetime.now().isoformat(),
    )

    d = result.to_dict()
    assert d['total_indicators'] == 10
    assert d['total_breaches'] == 5
    assert d['avg_lead_days'] == 2.5
    assert d['execution_time_seconds'] == 1.5
    print("[PASS] test_result_to_dict")


def run_all_tests():
    """运行所有测试"""
    print("\n=== Batch Dry-Run 测试 ===\n")

    tests = [
        test_batch_dry_runner_init,
        test_batch_dry_runner_result_structure,
        test_batch_dry_runner_run_all,
        test_batch_dry_runner_aggregation,
        test_batch_dry_runner_cusum_mode,
        test_batch_dry_runner_save_report,
        test_result_to_dict,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"[FAIL] {test.__name__}: {e}")
            failed += 1

    print(f"\n=== 测试结果: {passed} 通过, {failed} 失败 ===\n")
    return failed == 0


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)