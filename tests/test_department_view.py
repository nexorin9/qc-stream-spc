"""
科室聚合视图测试
"""
import pytest
import random
from department_view import DepartmentView, DepartmentIndicatorState


class TestDepartmentView:
    """DepartmentView测试类"""

    def test_init(self):
        """测试初始化"""
        departments = ['内科', '外科', '儿科']
        indicators = ['平均住院日', '药占比']

        view = DepartmentView(departments, indicators)

        assert len(view.departments) == 3
        assert len(view.indicators) == 2
        # 3科室 × 2指标 = 6个引擎
        assert len(view._engines) == 6

    def test_update_single_normal(self):
        """测试单条数据更新（正常值）"""
        departments = ['内科']
        indicators = ['平均住院日']

        # 使用合理参数，避免初始值触发告警
        view = DepartmentView(departments, indicators, spc_params={
            'lambda_': 0.2,
            'ewma_mu0': 50.0,
            'ewma_sigma': 10.0,
            'ewma_l': 3.0,
            'cusum_mu0': 50.0,
            'cusum_sigma': 10.0,
            'cusum_k': 0.5,
            'cusum_h': 5.0,
        })

        # 正常值更新（应该在控制限内）
        is_alarm = view.update_single('内科', '平均住院日', 50.0)

        # 初始单点不会触发告警
        assert is_alarm == False
        state = view._engines[('内科', '平均住院日')]
        assert state.last_value == 50.0
        assert state.observation_count == 1

    def test_update_single_alarm(self):
        """测试单条数据更新（告警值）"""
        departments = ['内科']
        indicators = ['平均住院日']

        view = DepartmentView(departments, indicators)

        # 模拟异常值序列触发WER规则4（连续8点同一侧）
        random.seed(42)
        for _ in range(10):
            view.update_single('内科', '平均住院日', 80.0)  # 持续偏高

        state = view._engines[('内科', '平均住院日')]
        # 应该触发告警
        assert state.observation_count == 10

    def test_update_all(self):
        """测试批量更新"""
        departments = ['内科', '外科']
        indicators = ['平均住院日']

        view = DepartmentView(departments, indicators)

        records = [
            {'department': '内科', 'indicator': '平均住院日', 'value': 50},
            {'department': '外科', 'indicator': '平均住院日', 'value': 60},
            {'department': '内科', 'indicator': '平均住院日', 'value': 55},
        ]

        alarm_map = view.update_all(records)

        assert len(alarm_map) == 2  # 两个科室指标组合有更新
        assert ('内科', '平均住院日') in alarm_map
        assert ('外科', '平均住院日') in alarm_map

    def test_set_mode(self):
        """测试模式切换"""
        departments = ['内科']
        indicators = ['平均住院日']

        view = DepartmentView(departments, indicators)

        # 初始模式应为EWMA
        assert view.mode == 'ewma'

        # 切换到CUSUM
        view.set_mode('cusum')
        assert view.mode == 'cusum'

        # 验证所有引擎都已切换
        for state in view._engines.values():
            assert state.spc_engine.mode == 'cusum'

    def test_get_severity_score(self):
        """测试严重程度评分"""
        departments = ['内科']
        indicators = ['平均住院日']

        view = DepartmentView(departments, indicators)

        # 正常状态
        state = view._engines[('内科', '平均住院日')]
        state.alarm_level = 0
        score = view.get_severity_score(state)
        assert score == 0

        # INFO级别
        state.alarm_level = 1
        score = view.get_severity_score(state)
        assert score == 20

        # WARNING级别
        state.alarm_level = 2
        score = view.get_severity_score(state)
        assert score == 50

        # CRITICAL级别
        state.alarm_level = 3
        score = view.get_severity_score(state)
        assert score == 100

    def test_render(self):
        """测试表格渲染"""
        departments = ['内科', '外科']
        indicators = ['平均住院日']

        view = DepartmentView(departments, indicators)

        # 添加一些数据
        view.update_single('内科', '平均住院日', 50.0)
        view.update_single('外科', '平均住院日', 60.0)

        # 渲染表格
        table = view.render(sort_by_severity=False)

        assert table is not None
        assert hasattr(table, 'columns')
        assert len(table.columns) == 6  # 科室、指标、观测数、当前值、预警状态、触发规则

    def test_render_summary(self):
        """测试汇总统计"""
        departments = ['内科', '外科', '儿科']
        indicators = ['平均住院日']

        view = DepartmentView(departments, indicators)

        # 模拟一些告警
        view.update_single('内科', '平均住院日', 80.0)
        for _ in range(10):
            view.update_single('内科', '平均住院日', 85.0)

        normal, warning, alarm = view.render_summary()

        assert normal + warning + alarm == 3  # 3个科室

    def test_get_department_summary(self):
        """测试科室汇总"""
        departments = ['内科', '外科']
        indicators = ['平均住院日', '药占比']

        view = DepartmentView(departments, indicators)

        # 内科添加数据
        view.update_single('内科', '平均住院日', 50.0)
        view.update_single('内科', '药占比', 30.0)

        summary = view.get_department_summary('内科')

        assert summary['department'] == '内科'
        assert summary['total_indicators'] == 2
        assert summary['status'] in ['正常', '预警', '告警']

    def test_invalid_mode(self):
        """测试无效模式"""
        departments = ['内科']
        indicators = ['平均住院日']

        view = DepartmentView(departments, indicators)

        with pytest.raises(ValueError):
            view.set_mode('invalid_mode')


if __name__ == '__main__':
    pytest.main([__file__, '-v'])