"""
测试Web应用模块
"""
import pytest
import sys
import os
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

# 测试Flask应用创建
def test_web_app_import():
    """测试web_app模块可以正常导入"""
    from web_app import app, create_app
    assert app is not None
    assert create_app is not None


def test_app_config():
    """测试Flask应用配置"""
    from web_app import app
    assert app.config['JSON_AS_ASCII'] is False
    assert app.config['JSON_SORT_KEYS'] is False


def test_index_route():
    """测试主页路由"""
    from web_app import app
    client = app.test_client()
    response = client.get('/')
    # 路由存在，返回200或模板渲染相关错误
    assert response.status_code == 200


def test_health_route():
    """测试健康检查路由"""
    from web_app import app
    client = app.test_client()
    response = client.get('/health')
    assert response.status_code == 200
    data = response.get_json()
    assert data['status'] == 'ok'
    assert 'data_loaded' in data
    assert 'timestamp' in data


def test_api_load_with_valid_file():
    """测试加载有效CSV文件"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['data_path'] = None
    _global_state['records'] = []
    _global_state['departments'] = []
    _global_state['indicators'] = []
    _global_state['department_view'] = None
    _global_state['alert_history'] = []

    client = app.test_client()

    # 使用实际存在的示例文件
    sample_csv = 'data/sample_indicators.csv'
    if os.path.exists(sample_csv):
        response = client.post('/api/load',
                              json={'csv_path': sample_csv},
                              content_type='application/json')
        result = response.get_json()
        assert result['success'] is True
        assert 'departments' in result['data']
        assert len(result['data']['departments']) > 0


def test_api_status_requires_load():
    """测试状态API需要先加载数据"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['data_path'] = None
    _global_state['records'] = []
    _global_state['departments'] = []
    _global_state['indicators'] = []
    _global_state['department_view'] = None

    client = app.test_client()

    response = client.get('/api/status')
    result = response.get_json()

    # 未加载数据时应返回错误
    assert result['success'] is False
    assert 'error' in result


def test_api_alerts_requires_load():
    """测试告警API需要先加载数据"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['records'] = []
    _global_state['department_view'] = None

    client = app.test_client()

    response = client.get('/api/alerts')
    result = response.get_json()

    assert result['success'] is False


def test_api_mode_requires_load():
    """测试模式切换需要先加载数据"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['department_view'] = None

    client = app.test_client()

    response = client.post('/api/mode',
                          json={'mode': 'ewma'},
                          content_type='application/json')
    result = response.get_json()

    assert result['success'] is False


def test_api_mode_invalid_mode():
    """测试无效模式切换"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False

    client = app.test_client()

    response = client.post('/api/mode',
                          json={'mode': 'invalid'},
                          content_type='application/json')
    result = response.get_json()

    # 无效模式应返回错误
    assert result['success'] is False


def test_api_summary_requires_load():
    """测试汇总API需要先加载数据"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['department_view'] = None

    client = app.test_client()

    response = client.get('/api/summary')
    result = response.get_json()

    assert result['success'] is False


def test_api_update_requires_load():
    """测试更新API需要先加载数据"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['department_view'] = None

    client = app.test_client()

    response = client.post('/api/update',
                          json={'department': '内科', 'indicator': '平均住院日', 'value': 5.0},
                          content_type='application/json')
    result = response.get_json()

    assert result['success'] is False


def test_api_batch_update_requires_load():
    """测试批量更新API需要先加载数据"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False

    client = app.test_client()

    response = client.post('/api/batch-update',
                          json={'records': []},
                          content_type='application/json')
    result = response.get_json()

    # 未加载数据时应返回错误
    assert result['success'] is False


def test_api_reset_requires_load():
    """测试重置API需要先加载数据"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['department_view'] = None

    client = app.test_client()

    response = client.post('/api/reset')
    result = response.get_json()

    assert result['success'] is False


def test_api_reload_requires_path():
    """测试重新加载API需要先有加载路径"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['data_path'] = None

    client = app.test_client()

    response = client.post('/api/reload')
    result = response.get_json()

    assert result['success'] is False


def test_api_department_requires_load():
    """测试科室详情API需要先加载数据"""
    from web_app import app, _global_state

    # 重置全局状态
    _global_state['data_loaded'] = False
    _global_state['departments'] = []
    _global_state['department_view'] = None

    client = app.test_client()

    response = client.get('/api/department/内科')
    result = response.get_json()

    assert result['success'] is False


def test_run_server_function():
    """测试run_server函数存在"""
    from web_app import run_server
    assert callable(run_server)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])