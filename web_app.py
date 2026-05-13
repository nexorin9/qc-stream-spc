"""
Web可选前端界面（Flask/ECharts）
在不想用CLI时可通过浏览器查看监控面板
"""
import os
import json
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path

from flask import Flask, render_template, jsonify, request, send_from_directory
import pandas as pd

# 导入项目模块
from data_models import IndicatorRecord
from csv_importer import CsvImporter
from spc_stream_engine import SPCStreamEngine
from department_view import DepartmentView
from alert_notifier import AlertNotifier, AlertSeverity
from config_manager import ConfigManager


# 创建Flask应用
app = Flask(__name__,
            template_folder='templates',
            static_folder='static')

# 配置
app.config['JSON_AS_ASCII'] = False
app.config['JSON_SORT_KEYS'] = False

# 全局状态存储
_global_state = {
    'data_loaded': False,
    'data_path': None,
    'records': [],
    'departments': [],
    'indicators': [],
    'department_view': None,
    'alert_history': [],
    'last_refresh': None,
}


def get_data_dir() -> str:
    """获取数据目录"""
    return os.path.join(os.path.dirname(__file__), 'data')


def get_template_dir() -> str:
    """获取模板目录"""
    return os.path.join(os.path.dirname(__file__), 'templates')


# 路由：主页/仪表盘
@app.route('/')
def index():
    """主仪表盘页面"""
    template_path = os.path.join(get_template_dir(), 'web_dashboard.html.j2')
    return render_template('web_dashboard.html.j2',
                           page_title='QC-Stream-SPC 质控指标监控面板')


# 路由：加载数据
@app.route('/api/load', methods=['POST'])
def api_load_data():
    """
    加载CSV数据文件

    请求体: { "csv_path": "path/to/data.csv" }
    """
    data = request.get_json()
    csv_path = data.get('csv_path', '')

    if not csv_path:
        return jsonify({'success': False, 'error': '未提供 csv_path'})

    # 如果是相对路径，尝试相对于当前目录
    if not os.path.isabs(csv_path):
        possible_path = os.path.join(os.getcwd(), csv_path)
        if os.path.exists(possible_path):
            csv_path = possible_path

    if not os.path.exists(csv_path):
        return jsonify({'success': False, 'error': f'文件不存在: {csv_path}'})

    try:
        # 使用CsvImporter加载数据
        importer = CsvImporter()
        records = importer.import_csv(csv_path)

        if not records:
            return jsonify({'success': False, 'error': '文件中没有有效记录'})

        # 提取科室和指标列表
        departments = sorted(set(r.department for r in records))
        indicators = sorted(set(r.indicator_name for r in records))

        # 创建科室聚合视图
        dept_view = DepartmentView(departments, indicators)

        # 初始化全局状态
        _global_state['data_loaded'] = True
        _global_state['data_path'] = csv_path
        _global_state['records'] = records
        _global_state['departments'] = departments
        _global_state['indicators'] = indicators
        _global_state['department_view'] = dept_view
        _global_state['alert_history'] = []
        _global_state['last_refresh'] = datetime.now().isoformat()

        return jsonify({
            'success': True,
            'data': {
                'total_records': len(records),
                'departments': departments,
                'indicators': indicators,
                'data_path': csv_path,
            }
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


# 路由：获取当前状态
@app.route('/api/status', methods=['GET'])
def api_get_status():
    """
    获取所有指标的当前SPC状态

    返回: { departments: [...], indicators: [...], states: {...} }
    """
    if not _global_state['data_loaded']:
        return jsonify({'success': False, 'error': '数据未加载，请先调用 /api/load'})

    dept_view = _global_state['department_view']
    departments = _global_state['departments']
    indicators = _global_state['indicators']

    # 构建状态字典
    states = {}
    for (dept, ind), state in dept_view._engines.items():
        key = f"{dept}|{ind}"
        stats = state.spc_engine.get_current_stats()
        ctrl_limits = state.spc_engine.get_control_limits()

        states[key] = {
            'department': dept,
            'indicator': ind,
            'last_value': state.last_value,
            'observation_count': state.observation_count,
            'is_alarm': state.is_alarm,
            'alarm_level': state.alarm_level,
            'triggered_rules': state.triggered_rules,
            'mode': stats.get('mode', 'ewma'),
            'ewma_value': stats.get('ewma_value'),
            'cusum_plus': stats.get('cusum_plus'),
            'cusum_minus': stats.get('cusum_minus'),
            'control_limits': ctrl_limits,
            'wer_triggered': stats.get('wer_triggered', {}),
        }

    return jsonify({
        'success': True,
        'data': {
            'departments': departments,
            'indicators': indicators,
            'states': states,
            'last_refresh': _global_state['last_refresh'],
        }
    })


# 路由：更新单个指标
@app.route('/api/update', methods=['POST'])
def api_update():
    """
    更新指定科室-指标的值

    请求体: { "department": "内科", "indicator": "平均住院日", "value": 5.2 }
    """
    if not _global_state['data_loaded']:
        return jsonify({'success': False, 'error': '数据未加载'})

    data = request.get_json()
    department = data.get('department')
    indicator = data.get('indicator')
    value = data.get('value')

    if not all([department, indicator, value]):
        return jsonify({'success': False, 'error': '缺少 department/indicator/value'})

    try:
        value = float(value)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'error': 'value 必须是数值'})

    dept_view = _global_state['department_view']
    triggered = dept_view.update_single(department, indicator, value)

    # 获取更新后的状态
    key = (department, indicator)
    state = dept_view._engines.get(key)
    result = {
        'triggered': triggered,
        'alarm_level': state.alarm_level if state else 0,
        'triggered_rules': state.triggered_rules if state else [],
    }

    # 如果触发了告警，记录到历史
    if triggered and state:
        alert_entry = {
            'timestamp': datetime.now().isoformat(),
            'department': department,
            'indicator': indicator,
            'value': value,
            'alarm_level': state.alarm_level,
            'triggered_rules': state.triggered_rules,
        }
        _global_state['alert_history'].append(alert_entry)

    _global_state['last_refresh'] = datetime.now().isoformat()

    return jsonify({'success': True, 'data': result})


# 路由：批量更新（处理一批记录）
@app.route('/api/batch-update', methods=['POST'])
def api_batch_update():
    """
    批量更新记录（用于流式处理一批数据）

    请求体: { "records": [{ "department": "...", "indicator": "...", "value": ... }, ...] }
    """
    if not _global_state['data_loaded']:
        return jsonify({'success': False, 'error': '数据未加载'})

    data = request.get_json()
    records = data.get('records', [])

    if not records:
        return jsonify({'success': False, 'error': 'records 为空'})

    try:
        dept_view = _global_state['department_view']
        alarm_map = dept_view.update_all(records)

        # 记录告警
        for (dept, ind), triggered in alarm_map.items():
            if triggered:
                state = dept_view._engines.get((dept, ind))
                if state:
                    alert_entry = {
                        'timestamp': datetime.now().isoformat(),
                        'department': dept,
                        'indicator': ind,
                        'value': state.last_value,
                        'alarm_level': state.alarm_level,
                        'triggered_rules': state.triggered_rules,
                    }
                    _global_state['alert_history'].append(alert_entry)

        _global_state['last_refresh'] = datetime.now().isoformat()

        return jsonify({
            'success': True,
            'data': {
                'processed_count': len(records),
                'alarmed_count': sum(1 for v in alarm_map.values() if v),
            }
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


# 路由：获取告警历史
@app.route('/api/alerts', methods=['GET'])
def api_get_alerts():
    """
    获取告警历史

    查询参数:
        start_time: 开始时间（ISO格式）
        end_time: 结束时间（ISO格式）
        department: 科室过滤（可选）
        limit: 返回条数限制（默认100）
    """
    if not _global_state['data_loaded']:
        return jsonify({'success': False, 'error': '数据未加载'})

    start_time = request.args.get('start_time')
    end_time = request.args.get('end_time')
    department = request.args.get('department')
    limit = int(request.args.get('limit', 100))

    alerts = _global_state['alert_history']

    # 时间过滤
    if start_time:
        alerts = [a for a in alerts if a['timestamp'] >= start_time]
    if end_time:
        alerts = [a for a in alerts if a['timestamp'] <= end_time]

    # 科室过滤
    if department:
        alerts = [a for a in alerts if a['department'] == department]

    # 限制条数
    alerts = alerts[-limit:]

    return jsonify({
        'success': True,
        'data': {
            'alerts': alerts,
            'total_count': len(_global_state['alert_history']),
        }
    })


# 路由：切换SPC模式
@app.route('/api/mode', methods=['POST'])
def api_set_mode():
    """
    切换SPC模式

    请求体: { "mode": "ewma" 或 "cusum" }
    """
    if not _global_state['data_loaded']:
        return jsonify({'success': False, 'error': '数据未加载'})

    data = request.get_json()
    mode = data.get('mode', 'ewma')

    if mode not in ('ewma', 'cusum'):
        return jsonify({'success': False, 'error': 'mode 必须是 ewma 或 cusum'})

    dept_view = _global_state['department_view']
    dept_view.set_mode(mode)

    _global_state['last_refresh'] = datetime.now().isoformat()

    return jsonify({'success': True, 'data': {'mode': mode}})


# 路由：获取汇总统计
@app.route('/api/summary', methods=['GET'])
def api_get_summary():
    """获取全局汇总统计"""
    if not _global_state['data_loaded']:
        return jsonify({'success': False, 'error': '数据未加载'})

    dept_view = _global_state['department_view']
    normal, warning, alarm = dept_view.render_summary()

    return jsonify({
        'success': True,
        'data': {
            'total_indicators': len(dept_view._engines),
            'normal_count': normal,
            'warning_count': warning,
            'alarm_count': alarm,
            'alert_history_count': len(_global_state['alert_history']),
            'last_refresh': _global_state['last_refresh'],
        }
    })


# 路由：获取科室详情
@app.route('/api/department/<dept_name>', methods=['GET'])
def api_get_department(dept_name):
    """获取特定科室的详情"""
    if not _global_state['data_loaded']:
        return jsonify({'success': False, 'error': '数据未加载'})

    dept_view = _global_state['department_view']

    # 检查科室是否存在
    if dept_name not in _global_state['departments']:
        return jsonify({'success': False, 'error': f'科室不存在: {dept_name}'})

    summary = dept_view.get_department_summary(dept_name)

    # 获取该科室所有指标的状态
    states = []
    for (dept, ind), state in dept_view._engines.items():
        if dept == dept_name:
            stats = state.spc_engine.get_current_stats()
            states.append({
                'indicator': ind,
                'last_value': state.last_value,
                'observation_count': state.observation_count,
                'is_alarm': state.is_alarm,
                'alarm_level': state.alarm_level,
                'triggered_rules': state.triggered_rules,
                'ewma_value': stats.get('ewma_value'),
                'cusum_plus': stats.get('cusum_plus'),
                'cusum_minus': stats.get('cusum_minus'),
            })

    return jsonify({
        'success': True,
        'data': {
            'department': dept_name,
            'summary': summary,
            'states': states,
        }
    })


# 路由：重置所有状态
@app.route('/api/reset', methods=['POST'])
def api_reset():
    """重置所有SPC引擎状态"""
    if not _global_state['data_loaded']:
        return jsonify({'success': False, 'error': '数据未加载'})

    dept_view = _global_state['department_view']

    # 重置每个引擎
    for state in dept_view._engines.values():
        state.spc_engine.reset()
        state.last_value = 0.0
        state.observation_count = 0
        state.is_alarm = False
        state.alarm_level = 0
        state.triggered_rules = []

    _global_state['alert_history'] = []
    _global_state['last_refresh'] = datetime.now().isoformat()

    return jsonify({'success': True, 'data': {'message': '状态已重置'}})


# 路由：从CSV重新加载
@app.route('/api/reload', methods=['POST'])
def api_reload():
    """重新加载上次加载的CSV文件"""
    if not _global_state['data_path']:
        return jsonify({'success': False, 'error': '没有已加载的文件'})

    return api_load_data()


# 健康检查
@app.route('/health', methods=['GET'])
def health():
    """健康检查端点"""
    return jsonify({
        'status': 'ok',
        'data_loaded': _global_state['data_loaded'],
        'timestamp': datetime.now().isoformat(),
    })


def create_app() -> Flask:
    """创建并配置Flask应用"""
    return app


def run_server(host: str = '127.0.0.1', port: int = 5000, debug: bool = False):
    """
    运行Web服务器

    Args:
        host: 监听地址
        port: 监听端口
        debug: 是否开启调试模式
    """
    app.run(host=host, port=port, debug=debug)


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='QC-Stream-SPC Web服务器')
    parser.add_argument('--host', default='127.0.0.1', help='监听地址 (默认: 127.0.0.1)')
    parser.add_argument('--port', type=int, default=5000, help='监听端口 (默认: 5000)')
    parser.add_argument('--debug', action='store_true', help='开启调试模式')

    args = parser.parse_args()

    print(f"启动 QC-Stream-SPC Web服务器...")
    print(f"访问地址: http://{args.host}:{args.port}")
    print(f"按 Ctrl+C 停止服务器")

    run_server(host=args.host, port=args.port, debug=args.debug)
