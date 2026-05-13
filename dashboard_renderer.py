"""
HTML 仪表盘渲染器
将 SPC 监控数据渲染为 HTML 报告
"""
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape


class DashboardRenderer:
    """SPC 仪表盘 HTML 渲染器"""

    def __init__(self, template_dir: Optional[str] = None):
        """
        初始化渲染器

        Args:
            template_dir: 模板目录路径，默认使用项目 templates/ 目录
        """
        if template_dir is None:
            template_dir = Path(__file__).parent / 'templates'
        else:
            template_dir = Path(template_dir)

        self.env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )

    def render_dashboard(
        self,
        context: Dict[str, Any],
        output_path: Optional[str] = None
    ) -> str:
        """
        渲染主仪表盘模板

        Args:
            context: 模板上下文数据
            output_path: 可选，输出文件路径
        Returns:
            渲染后的 HTML 字符串
        """
        template = self.env.get_template('spc_dashboard.html.j2')
        html = template.render(**context)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(html)

        return html

    def render_control_chart(
        self,
        context: Dict[str, Any],
        output_path: Optional[str] = None
    ) -> str:
        """
        渲染独立控制图模板

        Args:
            context: 模板上下文数据
            output_path: 可选，输出文件路径
        Returns:
            渲染后的 HTML 字符串
        """
        template = self.env.get_template('spc_control_chart.html.j2')
        html = template.render(**context)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(html)

        return html

    @staticmethod
    def build_dashboard_context(
        department: str,
        indicator_name: str,
        mode: str,
        current_value: float,
        z_score: float,
        observation_count: int,
        alarm_level: int,
        wer_status: Dict[str, bool],
        params: Dict[str, float],
        observations: List[str],
        ewma_values: List[float],
        alarm_points: List[Dict[str, Any]],
        recent_alerts: List[Dict[str, Any]],
        department_status: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        构建仪表盘渲染上下文

        Args:
            department: 科室名称
            indicator_name: 指标名称
            mode: SPC 模式 ('ewma' 或 'cusum')
            current_value: 当前 EWMA/CUSUM 值
            z_score: Z 分数
            observation_count: 已处理观测数
            alarm_level: 告警级别 (0=正常, 1=INFO, 2=WARNING, 3=CRITICAL)
            wer_status: WER 规则触发状态
            params: SPC 参数
            observations: 观测点标签列表
            ewma_values: EWMA/CUSUM 值列表
            alarm_points: 告警点列表 [{index, label}]
            recent_alerts: 近期告警列表
            department_status: 科室状态列表（可选）
        Returns:
            渲染上下文字典
        """
        return {
            'department': department,
            'indicator_name': indicator_name,
            'mode': mode,
            'current_value': f'{current_value:.4f}' if isinstance(current_value, float) else current_value,
            'z_score': f'{z_score:.4f}' if isinstance(z_score, float) else z_score,
            'observation_count': observation_count,
            'alarm_level': alarm_level,
            'update_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'wer_status': wer_status,
            'params': params,
            'observations': observations,
            'ewma_values': ewma_values,
            'alarm_points': alarm_points,
            'alert_timeline': recent_alerts,
            'recent_alerts': recent_alerts,
            'department_status': department_status or []
        }

    @staticmethod
    def build_control_chart_context(
        chart_id: str = 'spc_chart',
        chart_title: str = 'SPC 控制图',
        observations: List[str] = None,
        values: List[float] = None,
        control_limits: Dict[str, float] = None,
        mode_label: str = 'EWMA/CUSUM',
        x_axis_label: str = '观测序号',
        y_axis_label: str = '指标值',
        smooth: bool = False,
        alarm_points: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        构建控制图渲染上下文

        Args:
            chart_id: 图表容器 ID
            chart_title: 图表标题
            observations: 观测点标签列表
            values: 指标值列表
            control_limits: 控制限参数字典
            mode_label: 模式标签
            x_axis_label: X 轴标签
            y_axis_label: Y 轴标签
            smooth: 是否平滑曲线
            alarm_points: 告警点列表
        Returns:
            渲染上下文字典
        """
        return {
            'chart_id': chart_id,
            'chart_title': chart_title,
            'observations': observations or [],
            'values': values or [],
            'control_limits': control_limits or {
                'mu0': 0,
                'sigma': 1,
                'upper1sigma': 1,
                'lower1sigma': -1,
                'upper2sigma': 2,
                'lower2sigma': -2,
                'upper3sigma': 3,
                'lower3sigma': -3
            },
            'mode_label': mode_label,
            'x_axis_label': x_axis_label,
            'y_axis_label': y_axis_label,
            'smooth': smooth,
            'alarm_points': alarm_points or []
        }


def render_from_dryrun_results(
    dryrun_result,
    template_dir: Optional[str] = None
) -> str:
    """
    从 DryRun 结果生成 HTML 报告

    Args:
        dryrun_result: DryRunResult 对象或字典
        template_dir: 模板目录路径
    Returns:
        渲染后的 HTML 字符串
    """
    renderer = DashboardRenderer(template_dir)

    # 转换数据格式
    if hasattr(dryrun_result, '__dict__'):
        result_dict = dryrun_result.__dict__.copy()
    else:
        result_dict = dryrun_result.copy()

    # 提取告警历史
    alarm_history = []
    for bp in result_dict.get('breach_points', []):
        alarm_history.append({
            'time': bp.get('breach_time', ''),
            'event': f"突破 {bp.get('rule_triggered', '')}",
            'severity': 'warning'
        })

    # 构建上下文
    context = {
        'department': result_dict.get('department', ''),
        'indicator_name': result_dict.get('indicator_name', ''),
        'mode': 'ewma',
        'current_value': '-',
        'z_score': '-',
        'observation_count': result_dict.get('total_observations', 0),
        'alarm_level': 0,
        'update_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'wer_status': {
            'rule1_triggered': False,
            'rule2_triggered': False,
            'rule3_triggered': False,
            'rule4_triggered': False
        },
        'params': {},
        'observations': [f"obs_{i}" for i in range(result_dict.get('total_observations', 0))],
        'ewma_values': [],
        'alarm_points': [],
        'recent_alerts': alarm_history,
        'department_status': []
    }

    return renderer.render_dashboard(context)


# 示例用法
if __name__ == '__main__':
    # 示例：生成测试仪表盘
    context = DashboardRenderer.build_dashboard_context(
        department='内科',
        indicator_name='平均住院日',
        mode='ewma',
        current_value=5.2,
        z_score=1.5,
        observation_count=100,
        alarm_level=1,
        wer_status={
            'rule1_triggered': False,
            'rule2_triggered': False,
            'rule3_triggered': True,
            'rule4_triggered': False
        },
        params={'lambda_': 0.2, 'mu0': 5.0, 'sigma': 0.5},
        observations=[f'Day {i}' for i in range(100)],
        ewma_values=[5.0 + 0.1 * (i % 10) for i in range(100)],
        alarm_points=[{'index': 45, 'label': '规则3触发'}],
        recent_alerts=[
            {'time': '2026-05-01', 'message': '连续4点在1σ外', 'severity': 'warning'}
        ],
        department_status=[
            {'name': '内科', 'status': 'warning', 'current_value': '5.2', 'triggered_rules': 1},
            {'name': '外科', 'status': 'normal', 'current_value': '4.8', 'triggered_rules': 0}
        ]
    )

    renderer = DashboardRenderer()
    html = renderer.render_dashboard(context, 'test_dashboard.html')
    print(f"Dashboard generated: test_dashboard.html ({len(html)} bytes)")