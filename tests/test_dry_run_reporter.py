"""
DryRunReporter测试
"""
import pytest
import os
import sys

# 添加项目根目录到path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dry_run_reporter import DryRunReporter, DryRunResult, BreachPoint


class TestDryRunReporter:
    """DryRunReporter测试类"""

    def test_init(self):
        """测试初始化"""
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data',
            'sample_indicators.csv'
        )

        reporter = DryRunReporter(
            csv_path=csv_path,
            spc_engine_params={
                'mode': 'ewma',
                'lambda_': 0.2,
                'ewma_mu0': 0.0,
                'ewma_sigma': 1.0,
                'breach_threshold': 3.0,
            }
        )

        assert reporter.csv_path == csv_path
        assert reporter.mode == 'ewma'
        assert reporter.lambda_ == 0.2

    def test_run_with_sample_data(self):
        """测试使用示例数据运行回溯"""
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data',
            'sample_indicators.csv'
        )

        if not os.path.exists(csv_path):
            pytest.skip("示例数据文件不存在")

        reporter = DryRunReporter(
            csv_path=csv_path,
            spc_engine_params={
                'mode': 'ewma',
                'lambda_': 0.2,
                'breach_threshold': 3.0,
            }
        )

        results = reporter.run()
        assert isinstance(results, dict)
        assert len(results) > 0

        # 检查结果结构
        for key, result in results.items():
            assert isinstance(key, tuple)
            assert isinstance(result, DryRunResult)
            assert result.department is not None
            assert result.indicator_name is not None

    def test_get_summary(self):
        """测试汇总统计"""
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data',
            'sample_indicators.csv'
        )

        if not os.path.exists(csv_path):
            pytest.skip("示例数据文件不存在")

        reporter = DryRunReporter(csv_path=csv_path)
        reporter.run()

        summary = reporter.get_summary()

        assert 'total_indicators' in summary
        assert 'total_breaches' in summary
        assert 'total_alarms' in summary
        assert 'avg_lead_days' in summary
        assert 'top5_indicators' in summary
        assert 'department_ranking' in summary

    def test_dry_run_result_to_dict(self):
        """测试DryRunResult序列化"""
        result = DryRunResult(
            department='内科',
            indicator_name='平均住院日',
            total_observations=100,
            breach_count=2,
            total_alarms=5,
            avg_lead_days=3.5,
            max_lead_days=7,
            min_lead_days=1,
            miss_rate=0.1,
        )

        result_dict = result.to_dict()

        assert result_dict['department'] == '内科'
        assert result_dict['indicator_name'] == '平均住院日'
        assert result_dict['total_observations'] == 100
        assert result_dict['avg_lead_days'] == 3.5

    def test_breach_point_lead_days(self):
        """测试突破点时差计算"""
        from datetime import datetime

        # 模拟：预警在1月10日，突破在1月15日，提前5天
        prior_time = datetime(2025, 1, 10)
        breach_time = datetime(2025, 1, 15)

        lead_days = (breach_time - prior_time).days
        assert lead_days == 5

    def test_export_to_dict(self):
        """测试导出为字典"""
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data',
            'sample_indicators.csv'
        )

        if not os.path.exists(csv_path):
            pytest.skip("示例数据文件不存在")

        reporter = DryRunReporter(csv_path=csv_path)
        reporter.run()

        export_data = reporter.export_to_dict()

        assert 'params' in export_data
        assert 'results' in export_data
        assert 'summary' in export_data
        assert 'run_time' in export_data

    def test_save_report(self, tmp_path):
        """测试保存报告"""
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data',
            'sample_indicators.csv'
        )

        if not os.path.exists(csv_path):
            pytest.skip("示例数据文件不存在")

        reporter = DryRunReporter(csv_path=csv_path)
        reporter.run()

        output_path = tmp_path / "test_report.json"
        reporter.save_report(str(output_path))

        assert output_path.exists()

    def test_cusum_mode(self):
        """测试CUSUM模式回溯"""
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data',
            'sample_indicators.csv'
        )

        if not os.path.exists(csv_path):
            pytest.skip("示例数据文件不存在")

        reporter = DryRunReporter(
            csv_path=csv_path,
            spc_engine_params={
                'mode': 'cusum',
                'cusum_mu0': 0.0,
                'cusum_sigma': 1.0,
                'cusum_k': 0.5,
                'cusum_h': 5.0,
            }
        )

        results = reporter.run()
        assert isinstance(results, dict)


class TestDryRunResultEdgeCases:
    """边界情况测试"""

    def test_empty_data(self):
        """测试空数据（只有表头）"""
        # 创建一个临时空CSV（只有表头）
        import tempfile
        import csv

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['department', 'indicator_name', 'value', 'timestamp'])
            temp_path = f.name

        try:
            reporter = DryRunReporter(csv_path=temp_path)
            # 空数据（只有表头）应该抛出ValueError
            with pytest.raises(ValueError, match="CSV文件为空或无法解析"):
                results = reporter.run()
        finally:
            os.unlink(temp_path)

    def test_single_observation(self):
        """测试单条数据"""
        result = DryRunResult(
            department='测试科',
            indicator_name='测试指标',
            total_observations=1,
        )

        assert result.total_observations == 1


if __name__ == '__main__':
    pytest.main([__file__, '-v'])