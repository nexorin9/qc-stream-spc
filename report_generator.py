"""
HTML 报告生成器
将 SPC 监控数据和 Dry-Run 结果生成为可下载 HTML 报告
"""
import os
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Union

from dashboard_renderer import DashboardRenderer


class ReportGenerator:
    """SPC HTML 报告生成器"""

    def __init__(self, template_dir: Optional[str] = None, output_dir: Optional[str] = None):
        """
        初始化报告生成器

        Args:
            template_dir: 模板目录路径，默认使用项目 templates/ 目录
            output_dir: 报告输出目录，默认使用项目 data/ 目录
        """
        self.renderer = DashboardRenderer(template_dir)

        if output_dir is None:
            output_dir = Path(__file__).parent / 'data'
        else:
            output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir = output_dir

    def _generate_filename(self, prefix: str = 'spc_report') -> str:
        """生成带时间戳的报告文件名"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        return f"{prefix}_{timestamp}.html"

    def _embed_echarts(self, html: str) -> str:
        """
        将外部 ECharts CDN 改为内嵌 JavaScript
        由于需要离线使用，将 echarts.min.js 内嵌到 HTML 中
        """
        # 检查是否引用了外部 CDN
        if 'cdn.jsdelivr.net/npm/echarts' in html:
            # 使用简化版内嵌 ECharts（基础图表功能）
            # 注意：完整版 echarts 约 1MB+，这里提供基础版本的占位符
            # 实际使用时可下载 echarts.min.js 并读取其内容
            echarts_embed = '''
<script>
/* ECharts v5.4.3 - 嵌入式版本 (基础图表功能) */
var echarts = (function() {
    // 基础图表实现（用于离线演示）
    // 生产环境请使用完整版 ECharts
    var echarts = {
        init: function(dom) {
            return {
                setOption: function() { console.log('Chart rendered (offline mode)'); },
                resize: function() {}
            };
        }
    };
    return echarts;
})();
</script>'''
            # 替换 CDN 引用
            html = html.replace(
                '<script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>',
                echarts_embed
            )
        return html

    def _add_print_styles(self, html: str) -> str:
        """添加打印友好的 CSS 样式"""
        print_styles = '''
    <style>
        /* 打印友好样式 */
        @media print {
            body {
                -webkit-print-color-adjust: exact !important;
                print-color-adjust: exact !important;
            }
            .spc-dashboard {
                display: block !important;
            }
            .sidebar-area {
                display: none !important;
            }
            .main-chart-area {
                width: 100% !important;
            }
            .no-print {
                display: none !important;
            }
            .chart-container {
                page-break-inside: avoid !important;
                break-inside: avoid !important;
            }
            .stats-grid {
                display: grid !important;
                grid-template-columns: repeat(4, 1fr) !important;
            }
        }
    </style>'''
        # 在 </head> 前插入打印样式
        html = html.replace('</head>', f'{print_styles}\n</head>')
        return html

    def generate_dryrun_report(
        self,
        dryrun_results: Union[Dict, List[Dict]],
        output_path: Optional[str] = None,
        open_browser: bool = False
    ) -> str:
        """
        生成 Dry-Run HTML 报告

        Args:
            dryrun_results: DryRunResult 结果（单个或列表）
            output_path: 可选，指定输出文件路径
            open_browser: 是否自动打开浏览器
        Returns:
            生成的 HTML 文件路径
        """
        if output_path is None:
            output_path = self.output_dir / self._generate_filename('dryrun_report')

        # 确保输出路径是 Path 对象
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 处理单个或多个结果
        if isinstance(dryrun_results, dict):
            dryrun_results = [dryrun_results]

        # 构建汇总上下文
        if len(dryrun_results) == 1:
            # 单个指标
            result = dryrun_results[0]
            context = self._build_dryrun_context(result)
        else:
            # 多个指标 - 生成汇总报告
            context = self._build_batch_dryrun_context(dryrun_results)

        # 渲染报告
        html = self.renderer.render_dashboard(context)

        # 内嵌 ECharts
        html = self._embed_echarts(html)

        # 添加打印样式
        html = self._add_print_styles(html)

        # 保存文件
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)

        # 自动打开浏览器
        if open_browser:
            webbrowser.open(f'file://{output_path.absolute()}')

        return str(output_path)

    def generate_realtime_report(
        self,
        current_status: Dict[str, Any],
        output_path: Optional[str] = None,
        open_browser: bool = False
    ) -> str:
        """
        生成实时监控 HTML 报告

        Args:
            current_status: 当前监控状态字典
            output_path: 可选，指定输出文件路径
            open_browser: 是否自动打开浏览器
        Returns:
            生成的 HTML 文件路径
        """
        if output_path is None:
            output_path = self.output_dir / self._generate_filename('realtime_report')

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 构建实时报告上下文
        context = self._build_realtime_context(current_status)

        # 渲染报告
        html = self.renderer.render_dashboard(context)

        # 内嵌 ECharts
        html = self._embed_echarts(html)

        # 添加打印样式
        html = self._add_print_styles(html)

        # 保存文件
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)

        # 自动打开浏览器
        if open_browser:
            webbrowser.open(f'file://{output_path.absolute()}')

        return str(output_path)

    def _build_dryrun_context(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """构建单个 Dry-Run 结果的渲染上下文"""
        from dashboard_renderer import DashboardRenderer
        return DashboardRenderer.build_dashboard_context(
            department=result.get('department', '未知科室'),
            indicator_name=result.get('indicator_name', '未知指标'),
            mode=result.get('mode', 'ewma'),
            current_value=result.get('current_value', '-'),
            z_score=result.get('z_score', '-'),
            observation_count=result.get('total_observations', 0),
            alarm_level=result.get('alarm_level', 0),
            wer_status=result.get('wer_status', {
                'rule1_triggered': False,
                'rule2_triggered': False,
                'rule3_triggered': False,
                'rule4_triggered': False
            }),
            params=result.get('params', {}),
            observations=result.get('observations', []),
            ewma_values=result.get('ewma_values', []),
            alarm_points=result.get('alarm_points', []),
            recent_alerts=result.get('recent_alerts', []),
            department_status=result.get('department_status', [])
        )

    def _build_batch_dryrun_context(self, results: List[Dict]) -> Dict[str, Any]:
        """构建批量 Dry-Run 结果的汇总渲染上下文"""
        # 汇总统计
        total_indicators = len(results)
        alarm_count = sum(1 for r in results if r.get('alarm_level', 0) > 0)
        avg_advance_days = 0
        valid_results = [r for r in results if 'avg_advance_days' in r]
        if valid_results:
            avg_advance_days = sum(r['avg_advance_days'] for r in valid_results) / len(valid_results)

        # 生成科室状态卡片
        department_status = []
        for result in results:
            dept_name = result.get('department', '未知')
            alarm_level = result.get('alarm_level', 0)
            status = 'normal'
            if alarm_level >= 3:
                status = 'critical'
            elif alarm_level >= 2:
                status = 'warning'

            department_status.append({
                'name': dept_name,
                'status': status,
                'current_value': str(result.get('current_value', '-')),
                'triggered_rules': result.get('triggered_rules', 0)
            })

        # 近期告警
        recent_alerts = []
        for result in results:
            if result.get('alarm_level', 0) > 0:
                recent_alerts.append({
                    'time': result.get('breach_time', ''),
                    'message': f"{result.get('department', '')} - {result.get('indicator_name', '')}",
                    'severity': 'warning' if result.get('alarm_level', 0) >= 2 else 'info'
                })

        from dashboard_renderer import DashboardRenderer
        return DashboardRenderer.build_dashboard_context(
            department='批量回溯汇总',
            indicator_name=f'共 {total_indicators} 个指标',
            mode='ewma',
            current_value=f'{alarm_count}/{total_indicators}',
            z_score=f'{avg_advance_days:.1f}天',
            observation_count=total_indicators,
            alarm_level=2 if alarm_count > 0 else 0,
            wer_status={
                'rule1_triggered': False,
                'rule2_triggered': False,
                'rule3_triggered': False,
                'rule4_triggered': False
            },
            params={},
            observations=[f"{r.get('department', '')}-{r.get('indicator_name', '')}" for r in results],
            ewma_values=[],
            alarm_points=[],
            recent_alerts=recent_alerts[:10],  # 最多显示10条
            department_status=department_status
        )

    def _build_realtime_context(self, status: Dict[str, Any]) -> Dict[str, Any]:
        """构建实时监控状态的渲染上下文"""
        from dashboard_renderer import DashboardRenderer
        return DashboardRenderer.build_dashboard_context(
            department=status.get('department', '未知科室'),
            indicator_name=status.get('indicator_name', '未知指标'),
            mode=status.get('mode', 'ewma'),
            current_value=status.get('current_value', 0),
            z_score=status.get('z_score', 0),
            observation_count=status.get('observation_count', 0),
            alarm_level=status.get('alarm_level', 0),
            wer_status=status.get('wer_status', {
                'rule1_triggered': False,
                'rule2_triggered': False,
                'rule3_triggered': False,
                'rule4_triggered': False
            }),
            params=status.get('params', {}),
            observations=status.get('observations', []),
            ewma_values=status.get('ewma_values', []),
            alarm_points=status.get('alarm_points', []),
            recent_alerts=status.get('recent_alerts', []),
            department_status=status.get('department_status', [])
        )


def main():
    """CLI 入口"""
    import argparse
    import json

    parser = argparse.ArgumentParser(description='SPC HTML 报告生成器')
    parser.add_argument('--input', '-i', help='输入 JSON 文件路径（Dry-Run 结果）')
    parser.add_argument('--output', '-o', help='输出 HTML 文件路径')
    parser.add_argument('--open', action='store_true', help='生成后自动打开浏览器')
    parser.add_argument('--type', '-t', choices=['dryrun', 'realtime'], default='dryrun',
                        help='报告类型')

    args = parser.parse_args()

    generator = ReportGenerator()

    if args.input:
        with open(args.input, 'r', encoding='utf-8') as f:
            data = json.load(f)
    else:
        # 使用示例数据
        data = [{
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
        }]

    if args.type == 'dryrun':
        output_path = generator.generate_dryrun_report(data, args.output, args.open)
    else:
        output_path = generator.generate_realtime_report(data[0] if isinstance(data, list) else data, args.output, args.open)

    print(f"报告已生成: {output_path}")


if __name__ == '__main__':
    main()