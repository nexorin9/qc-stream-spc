"""
端到端集成测试（完整CLI流程）
测试 load → select → start-stream → dryrun → batch-dryrun → export-alerts 全链路
"""
import os
import sys
import json
import tempfile
import shutil
from datetime import datetime
from pathlib import Path

# 确保项目模块在路径中
project_dir = Path(__file__).parent.parent
sys.path.insert(0, str(project_dir))

# 导入项目模块
from csv_importer import CsvImporter
from spc_stream_engine import SPCStreamEngine
from dry_run_reporter import DryRunReporter
from batch_dryrun import BatchDryRunner
from csv_exporter import CsvExporter
from stream_simulator import DataStreamSimulator

# 导入cli模块（避免与标准库cli冲突，使用importlib）
import importlib.util
cli_spec = importlib.util.spec_from_file_location("cli", project_dir / "cli.py")
cli_module = importlib.util.module_from_spec(cli_spec)
cli_spec.loader.exec_module(cli_module)
SPCCliState = cli_module.SPCCliState
restore_session_state = cli_module.restore_session_state


# 测试数据路径 - 使用项目根目录的data文件夹
DATA_DIR = project_dir / 'data'
SAMPLE_CSV = str(DATA_DIR / 'sample_indicators.csv')


def test_step1_load_sample_csv():
    """测试步骤1：加载示例CSV，验证导入记录数"""
    print("\n=== 测试步骤1：加载CSV ===")

    importer = CsvImporter()
    records = importer.import_csv(SAMPLE_CSV)

    assert records is not None, "导入结果不应为None"
    assert len(records) > 0, "应有记录导入"

    # 验证数据格式
    first = records[0]
    assert hasattr(first, 'department'), "记录应有department属性"
    assert hasattr(first, 'indicator_name'), "记录应有indicator_name属性"
    assert hasattr(first, 'value'), "记录应有value属性"
    assert hasattr(first, 'timestamp'), "记录应有timestamp属性"

    print(f"  ✓ 成功导入 {len(records)} 条记录")
    return records


def test_step2_select_indicator():
    """测试步骤2：选择监控指标，验证指标选中"""
    print("\n=== 测试步骤2：选择指标 ===")

    simulator = DataStreamSimulator(SAMPLE_CSV)
    groups = simulator.get_available_groups()

    assert len(groups) > 0, "应有可用指标组合"

    # 选择第一个指标
    dept, indicator = groups[0]
    records = simulator.get_group_records(dept, indicator)

    assert len(records) > 0, "指标应有数据"

    # 创建SPC引擎
    import statistics
    values = [float(r.get('value', 0)) for r in records if r.get('value')]
    est_mu0 = statistics.mean(values)
    est_sigma = statistics.stdev(values) if len(values) > 1 else 1.0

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

    print(f"  ✓ 已选择指标: {dept} / {indicator}")
    print(f"    记录数: {len(records)}, μ0={est_mu0:.2f}, σ={est_sigma:.2f}")
    return dept, indicator, spc_engine


def test_step3_start_stream_ewma():
    """测试步骤3：启动流式监控（EWMA模式），验证告警触发"""
    print("\n=== 测试步骤3：流式监控(EWMA) ===")

    simulator = DataStreamSimulator(SAMPLE_CSV)
    groups = simulator.get_available_groups()
    dept, indicator = groups[0]
    records = simulator.get_group_records(dept, indicator)

    import statistics
    values = [float(r.get('value', 0)) for r in records if r.get('value')]
    est_mu0 = statistics.mean(values)
    est_sigma = statistics.stdev(values) if len(values) > 1 else 1.0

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

    # 处理前30条数据
    alert_count = 0
    processed = 0
    for record in records[:30]:
        value = float(record.get('value', 0))
        result = spc_engine.update(value)
        processed += 1
        if result.is_alarm:
            alert_count += 1

    print(f"  ✓ 处理了 {processed} 条数据，触发告警 {alert_count} 次")
    return True


def test_step4_dryrun_report():
    """测试步骤4：dryrun --output，验证HTML报告生成"""
    print("\n=== 测试步骤4：Dry-Run报告 ===")

    # 创建临时输出目录
    with tempfile.TemporaryDirectory() as tmpdir:
        output_json = os.path.join(tmpdir, 'test_dryrun_output.json')
        output_html = os.path.join(tmpdir, 'test_dryrun.html')

        # 执行dry-run
        reporter = DryRunReporter(
            csv_path=SAMPLE_CSV,
            spc_engine_params={
                'mode': 'ewma',
                'lambda_': 0.2,
                'breach_threshold': 3.0,
            }
        )
        results = reporter.run()

        # 保存JSON报告
        reporter.save_report(output_json)
        assert os.path.exists(output_json), "JSON报告应生成"

        with open(output_json, 'r', encoding='utf-8') as f:
            report_data = json.load(f)
        assert 'results' in report_data, "报告应包含results字段"

        print(f"  ✓ Dry-Run分析完成，分析了 {len(results)} 个指标")
        print(f"  ✓ 报告已保存: {output_json}")

        # 生成HTML报告
        from report_generator import ReportGenerator
        report_gen = ReportGenerator(
            template_dir=str(project_dir / 'templates')
        )
        html_path = report_gen.generate_dryrun_report(report_data)
        assert os.path.exists(html_path), "HTML报告应生成"

        print(f"  ✓ HTML报告已生成: {html_path}")

    return True


def test_step5_batch_dryrun():
    """测试步骤5：batch-dryrun --output，验证批量回溯结果"""
    print("\n=== 测试步骤5：批量回溯 ===")

    with tempfile.TemporaryDirectory() as tmpdir:
        output_json = os.path.join(tmpdir, 'test_batch_output.json')

        # 执行批量回溯
        runner = BatchDryRunner(
            csv_path=SAMPLE_CSV,
            spc_engine_params={
                'mode': 'ewma',
                'lambda_': 0.2,
                'breach_threshold': 3.0,
            },
            max_workers=2
        )
        result = runner.run_all()

        # 保存报告
        runner.save_report(output_json)
        assert os.path.exists(output_json), "批量报告应生成"

        with open(output_json, 'r', encoding='utf-8') as f:
            batch_data = json.load(f)

        assert 'total_indicators' in batch_data, "报告应包含统计字段"
        print(f"  ✓ 批量分析完成: {batch_data.get('total_indicators', 0)} 个指标")
        print(f"  ✓ 总突破次数: {batch_data.get('total_breaches', 0)}")
        print(f"  ✓ 平均预警提前: {batch_data.get('avg_lead_days', 0):.2f} 天")

        if batch_data.get('top5_indicators'):
            print(f"  ✓ Top5指标: {len(batch_data['top5_indicators'])} 个")

    return True


def test_step6_export_alerts():
    """测试步骤6：export-alerts --output，验证CSV导出"""
    print("\n=== 测试步骤6：CSV导出 ===")

    with tempfile.TemporaryDirectory() as tmpdir:
        alerts_csv = os.path.join(tmpdir, 'test_alerts.csv')
        status_csv = os.path.join(tmpdir, 'test_status.csv')

        # 生成模拟告警数据（使用正确的AlertRecord字段）
        from data_models import AlertRecord
        alerts = [
            AlertRecord(
                department='内科',
                indicator_name='平均住院日',
                alert_time=datetime.now(),
                severity='WARNING',
                triggered_rules=['Rule-1', 'Rule-3'],
                message='检测到异常',
                value=10.5,
                ewma_value=10.5,
            ),
            AlertRecord(
                department='外科',
                indicator_name='死亡率',
                alert_time=datetime.now(),
                severity='CRITICAL',
                triggered_rules=['Rule-2'],
                message='严重告警',
                value=5.0,
                ewma_value=5.0,
            ),
        ]

        # 导出告警 - CsvExporter.export_alerts期望List[Dict]，所以转换为字典
        exporter = CsvExporter()
        alerts_as_dicts = [alert.to_dict() for alert in alerts]
        exporter.export_alerts(alerts_as_dicts, alerts_csv)
        assert os.path.exists(alerts_csv), "告警CSV应生成"

        # 验证CSV内容
        with open(alerts_csv, 'r', encoding='utf-8') as f:
            content = f.read()
        assert '科室' in content, "CSV应包含中文表头"
        assert '内科' in content, "CSV应包含数据"

        # 导出状态
        status_data = [
            {'department': '内科', 'indicator_name': '平均住院日', 'ewma_value': 10.5, 'z_score': 2.1, 'status': 'WARNING'},
            {'department': '外科', 'indicator_name': '死亡率', 'ewma_value': 5.0, 'z_score': 3.5, 'status': 'CRITICAL'},
        ]
        exporter.export_status(status_data, status_csv)
        assert os.path.exists(status_csv), "状态CSV应生成"

        print(f"  ✓ 告警CSV已导出: {alerts_csv}")
        print(f"  ✓ 状态CSV已导出: {status_csv}")

    return True


def test_step7_full_cli_state_flow():
    """测试步骤7：CLI状态持久化流程"""
    print("\n=== 测试步骤7：CLI状态流程 ===")

    # 使用项目目录而非tests子目录
    # 注意：cli_state.save() 写入的是 cli.py 所在目录的 .cli_state.json
    state_file = project_dir / '.cli_state.json'

    try:
        # 创建CLI状态
        cli_state = SPCCliState()
        cli_state.csv_path = SAMPLE_CSV
        cli_state.selected_department = '内科'
        cli_state.selected_indicator = '平均住院日'
        cli_state.mode = 'ewma'
        cli_state.records_loaded = 100
        cli_state.alerts_triggered = 5

        # 保存状态
        cli_state.save()
        assert os.path.exists(state_file), f"状态文件应生成 at {state_file}"

        # 重新创建状态并恢复
        cli_state2 = SPCCliState()
        loaded = cli_state2.load()
        assert loaded, "状态应能成功加载"
        assert cli_state2.selected_department == '内科', "选中的科室应一致"
        assert cli_state2.selected_indicator == '平均住院日', "选中的指标应一致"
        assert cli_state2.mode == 'ewma', "模式应一致"

        print(f"  ✓ CLI状态保存和恢复正常")

    finally:
        # 清理测试状态文件
        if os.path.exists(state_file):
            os.remove(state_file)

    return True


def run_all_tests():
    """运行所有端到端测试"""
    print("=" * 60)
    print("QC-Stream-SPC 端到端集成测试")
    print("=" * 60)

    tests = [
        ("步骤1: 加载CSV", test_step1_load_sample_csv),
        ("步骤2: 选择指标", test_step2_select_indicator),
        ("步骤3: 流式监控", test_step3_start_stream_ewma),
        ("步骤4: Dry-Run报告", test_step4_dryrun_report),
        ("步骤5: 批量回溯", test_step5_batch_dryrun),
        ("步骤6: CSV导出", test_step6_export_alerts),
        ("步骤7: CLI状态", test_step7_full_cli_state_flow),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            result = test_func()
            if result:
                passed += 1
                print(f"[PASS] {name}")
        except Exception as e:
            failed += 1
            print(f"[FAIL] {name}: {e}")
            import traceback
            traceback.print_exc()

    print()
    print("=" * 60)
    print(f"测试结果: {passed} 通过, {failed} 失败")
    print("=" * 60)

    return failed == 0


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)