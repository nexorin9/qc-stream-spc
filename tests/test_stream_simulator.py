"""
测试流式模拟器
"""
import pytest
import os
import sys
import tempfile
import csv
from datetime import datetime, timedelta

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stream_simulator import DataStreamSimulator


class TestDataStreamSimulator:
    """测试DataStreamSimulator类"""

    @pytest.fixture
    def sample_csv(self):
        """创建临时CSV文件用于测试"""
        data = [
            {'timestamp': '2024-01-01', 'department': '内科', 'indicator_name': '平均住院日', 'value': '5.2'},
            {'timestamp': '2024-01-01', 'department': '外科', 'indicator_name': '平均住院日', 'value': '6.1'},
            {'timestamp': '2024-01-02', 'department': '内科', 'indicator_name': '平均住院日', 'value': '5.3'},
            {'timestamp': '2024-01-02', 'department': '外科', 'indicator_name': '平均住院日', 'value': '6.0'},
            {'timestamp': '2024-02-01', 'department': '内科', 'indicator_name': '平均住院日', 'value': '5.5'},
            {'timestamp': '2024-02-01', 'department': '外科', 'indicator_name': '平均住院日', 'value': '6.3'},
            {'timestamp': '2024-01-01', 'department': '内科', 'indicator_name': '死亡率', 'value': '0.02'},
            {'timestamp': '2024-01-02', 'department': '内科', 'indicator_name': '死亡率', 'value': '0.01'},
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['timestamp', 'department', 'indicator_name', 'value'])
            writer.writeheader()
            writer.writerows(data)
            temp_path = f.name

        yield temp_path

        # 清理
        os.unlink(temp_path)

    def test_init(self, sample_csv):
        """测试初始化"""
        sim = DataStreamSimulator(sample_csv)
        assert sim.total_records == 8
        assert sim.remaining_records == 8

    def test_reset(self, sample_csv):
        """测试重置"""
        sim = DataStreamSimulator(sample_csv)
        sim.next_tick()
        sim.next_tick()
        assert sim.remaining_records == 6

        sim.reset()
        assert sim.remaining_records == 8

    def test_next_tick(self, sample_csv):
        """测试逐条输出"""
        sim = DataStreamSimulator(sample_csv)

        record = sim.next_tick()
        assert record is not None
        assert record['department'] == '内科'
        assert record['indicator_name'] == '平均住院日'
        assert record['value'] == 5.2  # 应该已转换为float

        record2 = sim.next_tick()
        assert record2['department'] == '外科'

    def test_next_tick_end(self, sample_csv):
        """测试到末尾后返回None"""
        sim = DataStreamSimulator(sample_csv)
        for _ in range(8):
            sim.next_tick()

        assert sim.next_tick() is None

    def test_get_available_groups(self, sample_csv):
        """测试获取可用分组"""
        sim = DataStreamSimulator(sample_csv)
        groups = sim.get_available_groups()

        assert ('内科', '平均住院日') in groups
        assert ('外科', '平均住院日') in groups
        assert ('内科', '死亡率') in groups

    def test_get_group_records(self, sample_csv):
        """测试获取指定分组记录"""
        sim = DataStreamSimulator(sample_csv)
        records = sim.get_group_records('内科', '平均住院日')

        assert len(records) == 3
        # 应该按时间排序
        timestamps = [r['timestamp'] for r in records]
        assert timestamps == sorted(timestamps)

    def test_get_group_records_nonexistent(self, sample_csv):
        """测试不存在的分组"""
        sim = DataStreamSimulator(sample_csv)
        records = sim.get_group_records('不存在的科室', '不存在的指标')
        assert len(records) == 0

    def test_get_departments(self, sample_csv):
        """测试获取科室列表"""
        sim = DataStreamSimulator(sample_csv)
        depts = sim.get_departments()
        assert '内科' in depts
        assert '外科' in depts

    def test_get_indicators(self, sample_csv):
        """测试获取指标列表"""
        sim = DataStreamSimulator(sample_csv)
        inds = sim.get_indicators()
        assert '平均住院日' in inds
        assert '死亡率' in inds

    def test_window_stats_monthly(self, sample_csv):
        """测试月度窗口统计"""
        sim = DataStreamSimulator(sample_csv)
        stats = sim.get_window_stats('M')

        assert '2024-01' in stats
        assert '2024-02' in stats

        # 2024-01应该有6条记录 (2天 × 3指标)
        assert stats['2024-01']['count'] == 6

    def test_window_stats_filtered(self, sample_csv):
        """测试窗口统计筛选"""
        sim = DataStreamSimulator(sample_csv)
        stats = sim.get_window_stats('M', department='内科')

        # 内科2024-01有4条: 2天 × (平均住院日 + 死亡率 + 感染率但感染率是2月的？)
        # 实际上：2024-01-01平均住院日, 2024-01-01死亡率, 2024-01-02平均住院日, 2024-01-02死亡率 = 4条
        assert stats['2024-01']['count'] == 4

    def test_set_tick_interval(self, sample_csv):
        """测试设置流速间隔"""
        sim = DataStreamSimulator(sample_csv)
        sim.set_tick_interval(1.0)
        assert sim._tick_interval == 1.0

        sim.set_tick_interval(0)
        assert sim._tick_interval == 0

    def test_get_stream_by_group(self, sample_csv):
        """测试按组流式输出"""
        sim = DataStreamSimulator(sample_csv)
        stream = sim.get_stream_by_group('内科', '平均住院日')

        records = list(stream)
        assert len(records) == 3

    def test_iter_all(self, sample_csv):
        """测试遍历所有数据"""
        sim = DataStreamSimulator(sample_csv)
        all_records = list(sim.iter_all())
        assert len(all_records) == 8

        # 验证游标未移动
        assert sim.remaining_records == 8


class TestDataStreamSimulatorWithRealData:
    """使用真实示例数据的测试"""

    def test_with_sample_data(self):
        """测试sample_indicators.csv"""
        sample_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data', 'sample_indicators.csv'
        )

        if not os.path.exists(sample_path):
            pytest.skip("sample_indicators.csv not found")

        sim = DataStreamSimulator(sample_path)
        assert sim.total_records > 0
        assert len(sim.get_departments()) > 0
        assert len(sim.get_indicators()) > 0

        # 测试窗口统计
        stats = sim.get_window_stats('M')
        assert len(stats) > 0


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])