"""
测试 HTML 报告生成器
"""
import os
import sys
import json
import tempfile
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from report_generator import ReportGenerator


def test_report_generator_init():
    """测试 ReportGenerator 初始化"""
    generator = ReportGenerator()
    assert generator is not None
    assert generator.output_dir.exists()
    print("[PASS] ReportGenerator 初始化")


def test_generate_filename():
    """测试文件名生成"""
    generator = ReportGenerator()
    filename = generator._generate_filename('test_report')
    assert filename.startswith('test_report_')
    assert filename.endswith('.html')
    print("[PASS] 文件名生成")


def test_embed_echarts():
    """测试 ECharts 内嵌"""
    generator = ReportGenerator()
    html = '<html><head><script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script></head><body></body></html>'
    result = generator._embed_echarts(html)
    assert 'cdn.jsdelivr.net' not in result
    assert 'echarts' in result
    print("[PASS] ECharts 内嵌")


def test_add_print_styles():
    """测试打印样式添加"""
    generator = ReportGenerator()
    html = '<html><head></head><body></body></html>'
    result = generator._add_print_styles(html)
    assert '@media print' in result
    assert 'print-color-adjust' in result
    print("[PASS] 打印样式添加")


def test_generate_dryrun_report_single():
    """测试生成单个 Dry-Run 报告"""
    generator = ReportGenerator(output_dir=tempfile.mkdtemp())

    dryrun_result = {
        'department': '内科',
        'indicator_name': '平均住院日',
        'mode': 'ewma',
        'current_value': 5.2,
        'z_score': 1.5,
        'total_observations': 100,
        'alarm_level': 1,
        'wer_status': {
            'rule1_triggered': False,
            'rule2_triggered': False,
            'rule3_triggered': True,
            'rule4_triggered': False
        },
        'params': {'lambda_': 0.2, 'mu0': 5.0, 'sigma': 0.5},
        'observations': [f'Day {i}' for i in range(100)],
        'ewma_values': [5.0 + 0.1 * (i % 10) for i in range(100)],
        'alarm_points': [{'index': 45, 'label': '规则3触发'}],
        'recent_alerts': [
            {'time': '2026-05-01', 'message': '连续4点在1σ外', 'severity': 'warning'}
        ]
    }

    output_path = generator.generate_dryrun_report(dryrun_result)
    assert os.path.exists(output_path)
    assert output_path.endswith('.html')

    # 验证文件内容
    with open(output_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert '内科' in content
    assert '平均住院日' in content
    assert '@media print' in content  # 打印样式

    print(f"[PASS] 生成单个 Dry-Run 报告: {output_path}")


def test_generate_dryrun_report_batch():
    """测试生成批量 Dry-Run 报告"""
    generator = ReportGenerator(output_dir=tempfile.mkdtemp())

    dryrun_results = [
        {
            'department': '内科',
            'indicator_name': '平均住院日',
            'mode': 'ewma',
            'current_value': 5.2,
            'z_score': 1.5,
            'total_observations': 100,
            'alarm_level': 1,
            'wer_status': {
                'rule1_triggered': False,
                'rule2_triggered': False,
                'rule3_triggered': True,
                'rule4_triggered': False
            },
            'params': {'lambda_': 0.2, 'mu0': 5.0, 'sigma': 0.5},
            'observations': [f'Day {i}' for i in range(100)],
            'ewma_values': [5.0 + 0.1 * (i % 10) for i in range(100)],
            'alarm_points': [{'index': 45, 'label': '规则3触发'}],
            'recent_alerts': [],
            'breach_time': '2026-04-15'
        },
        {
            'department': '外科',
            'indicator_name': '手术感染率',
            'mode': 'ewma',
            'current_value': 2.1,
            'z_score': 2.1,
            'total_observations': 100,
            'alarm_level': 2,
            'wer_status': {
                'rule1_triggered': True,
                'rule2_triggered': False,
                'rule3_triggered': False,
                'rule4_triggered': False
            },
            'params': {'lambda_': 0.2, 'mu0': 2.0, 'sigma': 0.1},
            'observations': [f'Day {i}' for i in range(100)],
            'ewma_values': [2.0 + 0.05 * (i % 10) for i in range(100)],
            'alarm_points': [],
            'recent_alerts': [],
            'breach_time': '2026-04-10'
        }
    ]

    output_path = generator.generate_dryrun_report(dryrun_results)
    assert os.path.exists(output_path)

    # 验证文件内容
    with open(output_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert '内科' in content
    assert '外科' in content
    assert '批量回溯汇总' in content

    print(f"[PASS] 生成批量 Dry-Run 报告: {output_path}")


def test_generate_realtime_report():
    """测试生成实时监控报告"""
    generator = ReportGenerator(output_dir=tempfile.mkdtemp())

    realtime_status = {
        'department': '内科',
        'indicator_name': '平均住院日',
        'mode': 'ewma',
        'current_value': 5.8,
        'z_score': 2.5,
        'observation_count': 150,
        'alarm_level': 2,
        'wer_status': {
            'rule1_triggered': False,
            'rule2_triggered': True,
            'rule3_triggered': True,
            'rule4_triggered': False
        },
        'params': {'lambda_': 0.2, 'mu0': 5.0, 'sigma': 0.5},
        'observations': [f'Day {i}' for i in range(150)],
        'ewma_values': [5.0 + 0.1 * (i % 10) for i in range(150)],
        'alarm_points': [{'index': 45, 'label': '规则3触发'}],
        'recent_alerts': [
            {'time': '2026-05-01', 'message': '连续4点在1σ外', 'severity': 'warning'},
            {'time': '2026-05-02', 'message': '连续2点在2σ外', 'severity': 'warning'}
        ],
        'department_status': [
            {'name': '内科', 'status': 'warning', 'current_value': '5.8', 'triggered_rules': 2},
            {'name': '外科', 'status': 'normal', 'current_value': '4.8', 'triggered_rules': 0}
        ]
    }

    output_path = generator.generate_realtime_report(realtime_status)
    assert os.path.exists(output_path)

    # 验证文件内容
    with open(output_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert '内科' in content
    assert '平均住院日' in content
    assert 'WARNING' in content or '告警' in content or '预警' in content

    print(f"[PASS] 生成实时监控报告: {output_path}")


def test_custom_output_path():
    """测试自定义输出路径"""
    with tempfile.TemporaryDirectory() as tmpdir:
        generator = ReportGenerator(output_dir=tmpdir)
        custom_path = os.path.join(tmpdir, 'my_custom_report.html')

        dryrun_result = {
            'department': '测试科室',
            'indicator_name': '测试指标',
            'mode': 'ewma',
            'current_value': 5.0,
            'z_score': 0.0,
            'total_observations': 50,
            'alarm_level': 0,
            'wer_status': {
                'rule1_triggered': False,
                'rule2_triggered': False,
                'rule3_triggered': False,
                'rule4_triggered': False
            },
            'params': {'lambda_': 0.2, 'mu0': 5.0, 'sigma': 0.5},
            'observations': [],
            'ewma_values': [],
            'alarm_points': [],
            'recent_alerts': []
        }

        output_path = generator.generate_dryrun_report(dryrun_result, custom_path)
        assert output_path == custom_path
        assert os.path.exists(output_path)
        print("[PASS] 自定义输出路径")


def test_build_context_methods():
    """测试上下文构建方法"""
    generator = ReportGenerator()

    # 测试 _build_dryrun_context
    result = {
        'department': '内科',
        'indicator_name': '平均住院日',
        'mode': 'ewma',
        'current_value': 5.2,
        'z_score': 1.5,
        'total_observations': 100,
        'alarm_level': 1,
        'wer_status': {
            'rule1_triggered': False,
            'rule2_triggered': False,
            'rule3_triggered': True,
            'rule4_triggered': False
        },
        'params': {'lambda_': 0.2, 'mu0': 5.0, 'sigma': 0.5},
        'observations': [f'Day {i}' for i in range(100)],
        'ewma_values': [5.0 + 0.1 * (i % 10) for i in range(100)],
        'alarm_points': [{'index': 45, 'label': '规则3触发'}],
        'recent_alerts': [{'time': '2026-05-01', 'message': '连续4点在1σ外', 'severity': 'warning'}]
    }
    context = generator._build_dryrun_context(result)
    assert context['department'] == '内科'
    assert context['indicator_name'] == '平均住院日'
    assert context['alarm_level'] == 1
    print("[PASS] 上下文构建方法")


def run_all_tests():
    """运行所有测试"""
    print("=" * 50)
    print("运行 ReportGenerator 测试")
    print("=" * 50)

    test_report_generator_init()
    test_generate_filename()
    test_embed_echarts()
    test_add_print_styles()
    test_generate_dryrun_report_single()
    test_generate_dryrun_report_batch()
    test_generate_realtime_report()
    test_custom_output_path()
    test_build_context_methods()

    print("=" * 50)
    print("所有测试通过!")
    print("=" * 50)


if __name__ == '__main__':
    run_all_tests()