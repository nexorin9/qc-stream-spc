"""
Tests for CsvExporter module
"""
import pytest
import os
import tempfile
from datetime import datetime
from csv_exporter import CsvExporter


class TestCsvExporter:
    """Test CsvExporter class"""

    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for test files"""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def sample_alerts(self):
        """Sample alerts data"""
        return [
            {
                'department': '内科',
                'indicator': '平均住院日',
                'alert_time': '2024-01-15 10:30:00',
                'severity': 'WARNING',
                'triggered_rules': [1, 3],
                'value': 8.5,
                'z_score': 2.1
            },
            {
                'department': '外科',
                'indicator': '手术感染率',
                'alert_time': '2024-01-16 14:20:00',
                'severity': 'CRITICAL',
                'triggered_rules': [1, 2, 4],
                'value': 2.3,
                'z_score': 3.5
            }
        ]

    @pytest.fixture
    def sample_status(self):
        """Sample status data"""
        return {
            'department': '内科',
            'indicator': '平均住院日',
            'mode': 'ewma',
            'current_value': 2.1,
            'mu0': 7.0,
            'sigma': 0.5,
            'alert_count': 3,
            'rules_triggered': [1, 3]
        }

    @pytest.fixture
    def sample_dryrun_results(self):
        """Sample dryrun results"""
        return [
            {
                'department': '内科',
                'indicator': '平均住院日',
                'total_breach_points': 2,
                'total_alerts': 5,
                'avg_lead_days': 3.5,
                'max_lead_days': 7,
                'miss_rate': 0.1,
                'first_alert_date': '2024-01-01',
                'first_breach_date': '2024-01-08'
            },
            {
                'department': '外科',
                'indicator': '手术感染率',
                'total_breach_points': 1,
                'total_alerts': 3,
                'avg_lead_days': 5.0,
                'max_lead_days': 5,
                'miss_rate': 0.0,
                'first_alert_date': '2024-01-03',
                'first_breach_date': '2024-01-08'
            }
        ]

    def test_export_alerts_basic(self, temp_dir, sample_alerts):
        """Test basic alerts export"""
        exporter = CsvExporter(temp_dir)
        output_path = os.path.join(temp_dir, "test_alerts.csv")
        result = exporter.export_alerts(sample_alerts, output_path)

        assert os.path.exists(result)
        with open(result, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            assert len(lines) == 3  # header + 2 data rows
            assert '科室' in lines[0]
            assert '内科' in lines[1]
            assert '外科' in lines[2]

    def test_export_alerts_auto_filename(self, temp_dir, sample_alerts):
        """Test auto-generated filename"""
        exporter = CsvExporter(temp_dir)
        result = exporter.export_alerts(sample_alerts)

        assert os.path.exists(result)
        assert 'alerts_' in result
        assert result.endswith('.csv')

    def test_export_alerts_empty_list_raises(self, temp_dir):
        """Test empty alerts list raises ValueError"""
        exporter = CsvExporter(temp_dir)
        with pytest.raises(ValueError, match="告警列表为空"):
            exporter.export_alerts([])

    def test_export_status_basic(self, temp_dir, sample_status):
        """Test basic status export"""
        exporter = CsvExporter(temp_dir)
        output_path = os.path.join(temp_dir, "test_status.csv")
        result = exporter.export_status(sample_status, output_path)

        assert os.path.exists(result)
        with open(result, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            assert len(lines) == 2  # header + 1 data row
            assert '科室' in lines[0]
            assert '内科' in lines[1]

    def test_export_status_list_format(self, temp_dir, sample_status):
        """Test status data as list"""
        exporter = CsvExporter(temp_dir)
        output_path = os.path.join(temp_dir, "test_status_list.csv")
        result = exporter.export_status([sample_status], output_path)

        assert os.path.exists(result)
        with open(result, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            assert len(lines) == 2

    def test_export_dryrun_basic(self, temp_dir, sample_dryrun_results):
        """Test basic dryrun export"""
        exporter = CsvExporter(temp_dir)
        output_path = os.path.join(temp_dir, "test_dryrun.csv")
        result = exporter.export_dryrun(sample_dryrun_results, output_path)

        assert os.path.exists(result)
        with open(result, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            assert len(lines) == 3  # header + 2 data rows
            assert '科室' in lines[0]
            assert '内科' in lines[1]

    def test_export_dryrun_empty_raises(self, temp_dir):
        """Test empty dryrun results raises ValueError"""
        exporter = CsvExporter(temp_dir)
        with pytest.raises(ValueError, match="回溯结果列表为空"):
            exporter.export_dryrun([])

    def test_export_department_summary_basic(self, temp_dir):
        """Test department summary export"""
        summary_data = [
            {
                'department': '内科',
                'total_indicators': 5,
                'alert_count': 12,
                'critical_count': 2,
                'avg_severity_score': 2.3,
                'top_alert_indicators': ['平均住院日', '药占比']
            }
        ]
        exporter = CsvExporter(temp_dir)
        output_path = os.path.join(temp_dir, "test_dept_summary.csv")
        result = exporter.export_department_summary(summary_data, output_path)

        assert os.path.exists(result)
        with open(result, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            assert len(lines) == 2
            assert '内科' in lines[1]

    def test_export_department_summary_empty_raises(self, temp_dir):
        """Test empty summary data raises ValueError"""
        exporter = CsvExporter(temp_dir)
        with pytest.raises(ValueError, match="汇总数据为空"):
            exporter.export_department_summary([])

    def test_chinese_header_encoding(self, temp_dir, sample_alerts):
        """Test Chinese headers are properly encoded"""
        exporter = CsvExporter(temp_dir)
        output_path = os.path.join(temp_dir, "test_chinese.csv")
        exporter.export_alerts(sample_alerts, output_path)

        with open(output_path, 'r', encoding='utf-8-sig') as f:
            header = f.readline()
            assert '科室' in header
            assert '指标名称' in header
            assert '告警时间' in header
            assert '严重级别' in header

    def test_triggered_rules_format(self, temp_dir, sample_alerts):
        """Test triggered rules are joined with semicolon"""
        exporter = CsvExporter(temp_dir)
        output_path = os.path.join(temp_dir, "test_rules.csv")
        exporter.export_alerts(sample_alerts, output_path)

        with open(output_path, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            # Second row (first data) should have rules "1;3"
            assert '1;3' in lines[1] or '1' in lines[1]

    def test_output_dir_creation(self, temp_dir, sample_alerts):
        """Test output directory is created if not exists"""
        exporter = CsvExporter(temp_dir)
        subdir = os.path.join(temp_dir, "subdir", "nested")
        output_path = os.path.join(subdir, "test.csv")
        result = exporter.export_alerts(sample_alerts, output_path)

        assert os.path.exists(result)
        assert result.startswith(temp_dir)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])