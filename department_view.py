"""
科室聚合视图 - 多指标同时监控视图
使用Rich表格展示所有科室的当前预警状态
"""
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from rich.table import Table
from rich.console import Console
from rich import box

from spc_stream_engine import SPCStreamEngine


@dataclass
class DepartmentIndicatorState:
    """单个科室-指标的状态"""
    department: str
    indicator: str
    spc_engine: SPCStreamEngine
    last_value: float = 0.0
    observation_count: int = 0
    is_alarm: bool = False
    alarm_level: int = 0  # 0=正常, 1=INFO, 2=WARNING, 3=CRITICAL
    triggered_rules: List[str] = None

    def __post_init__(self):
        if self.triggered_rules is None:
            self.triggered_rules = []


class DepartmentView:
    """
    科室聚合视图

    多指标并行流式更新，在CLI中用表格展示所有科室的当前预警状态
    支持颜色编码和告警严重程度排序
    """

    def __init__(
        self,
        departments: List[str],
        indicators: List[str],
        spc_params: dict = None
    ):
        """
        初始化科室聚合视图

        Args:
            departments: 科室列表
            indicators: 指标列表
            spc_params: SPC引擎参数字典
        """
        self.departments = departments
        self.indicators = indicators
        self.sp_params = spc_params or {
            'lambda_': 0.2,
            'ewma_mu0': 0.0,
            'ewma_sigma': 1.0,
            'ewma_l': 3.0,
            'cusum_mu0': 0.0,
            'cusum_sigma': 1.0,
            'cusum_k': 0.5,
            'cusum_h': 5.0,
        }
        self.mode = 'ewma'

        # 维护每个(department, indicator)的独立SPC引擎
        self._engines: Dict[Tuple[str, str], DepartmentIndicatorState] = {}
        self._initialize_engines()

    def _initialize_engines(self):
        """初始化所有科室×指标的SPC引擎"""
        for dept in self.departments:
            for ind in self.indicators:
                key = (dept, ind)
                engine = SPCStreamEngine(
                    mode=self.mode,
                    lambda_=self.sp_params.get('lambda_', 0.2),
                    ewma_mu0=self.sp_params.get('ewma_mu0', 0.0),
                    ewma_sigma=self.sp_params.get('ewma_sigma', 1.0),
                    ewma_l=self.sp_params.get('ewma_l', 3.0),
                    cusum_mu0=self.sp_params.get('cusum_mu0', 0.0),
                    cusum_sigma=self.sp_params.get('cusum_sigma', 1.0),
                    cusum_k=self.sp_params.get('cusum_k', 0.5),
                    cusum_h=self.sp_params.get('cusum_h', 5.0),
                )
                self._engines[key] = DepartmentIndicatorState(
                    department=dept,
                    indicator=ind,
                    spc_engine=engine
                )

    def set_mode(self, mode: str):
        """切换SPC模式"""
        if mode not in ('ewma', 'cusum'):
            raise ValueError(f"mode 必须是 'ewma' 或 'cusum', 当前值: {mode}")
        self.mode = mode
        for state in self._engines.values():
            state.spc_engine.set_mode(mode)

    def update_single(self, department: str, indicator: str, value: float) -> bool:
        """
        更新单个科室-指标的值

        Args:
            department: 科室名称
            indicator: 指标名称
            value: 观测值

        Returns:
            是否触发告警
        """
        key = (department, indicator)
        if key not in self._engines:
            return False

        state = self._engines[key]
        result = state.spc_engine.update(value)

        state.last_value = value
        state.observation_count += 1
        state.is_alarm = result.is_alarm
        state.alarm_level = result.alarm_level
        state.triggered_rules = result.wer_result.triggered_rules if result.wer_result else []

        return result.is_alarm

    def update_all(self, records: List[dict]) -> Dict[Tuple[str, str], bool]:
        """
        批量更新所有科室-指标的流式结果

        Args:
            records: 记录列表，每个记录包含 department, indicator, value

        Returns:
            触发告警的(department, indicator)映射
        """
        alarm_map = {}
        for record in records:
            dept = record.get('department', '')
            ind = record.get('indicator', '')
            value = record.get('value', 0)

            if dept and ind:
                key = (dept, ind)
                if key in self._engines:
                    result = self.update_single(dept, ind, float(value))
                    alarm_map[key] = result

        return alarm_map

    def get_severity_score(self, state: DepartmentIndicatorState) -> int:
        """
        计算告警严重程度分数（用于排序）

        分数越高越严重：
        - CRITICAL (level=3) = 100
        - WARNING (level=2) = 50
        - INFO (level=1) = 20
        - 正常但EWMA/CUSUM breach = 10
        - 正常 = 0
        """
        if state.alarm_level == 3:
            return 100
        elif state.alarm_level == 2:
            return 50
        elif state.alarm_level == 1:
            return 20

        # 检查是否有EWMA/CUSUM breach
        stats = state.spc_engine.get_current_stats()
        if stats.get('ewma_value') is not None:
            # EWMA模式
            ctrl_limits = state.spc_engine.get_control_limits()
            ucl = ctrl_limits.get('ucl', 0)
            lcl = ctrl_limits.get('lcl', 0)
            if state.last_value > ucl or state.last_value < lcl:
                return 10

        return 0

    def render(self, sort_by_severity: bool = True) -> Table:
        """
        渲染科室聚合视图表格

        Args:
            sort_by_severity: 是否按告警严重程度排序

        Returns:
            Rich Table对象
        """
        table = Table(title="科室预警状态概览", box=box.ROUNDED)
        table.add_column("科室", style="cyan", no_wrap=True)
        table.add_column("指标", style="green", no_wrap=True)
        table.add_column("观测数", justify="right", style="dim")
        table.add_column("当前值", justify="right", style="white")
        table.add_column("预警状态", style="bold")
        table.add_column("触发规则", style="yellow")

        # 获取状态列表
        states = list(self._engines.values())

        # 排序
        if sort_by_severity:
            states.sort(key=self.get_severity_score, reverse=True)

        # 填充表格
        for state in states:
            severity = self.get_severity_score(state)

            # 状态颜色
            if severity >= 100:
                status_style = "red"
                status_text = "🔴 告警"
            elif severity >= 50:
                status_style = "yellow"
                status_text = "🟡 预警"
            elif severity >= 20:
                status_style = "blue"
                status_text = "🔵 提示"
            elif severity >= 10:
                status_style = "magenta"
                status_text = "⚠️ 超限"
            else:
                status_style = "green"
                status_text = "✓ 正常"

            # 触发规则字符串
            rules_str = ", ".join(state.triggered_rules) if state.triggered_rules else "-"

            table.add_row(
                state.department,
                state.indicator,
                str(state.observation_count),
                f"{state.last_value:.2f}",
                f"[{status_style}]{status_text}[/{status_style}]",
                rules_str
            )

        return table

    def render_summary(self) -> Tuple[int, int, int]:
        """
        渲染汇总统计

        Returns:
            (正常数, 预警数, 告警数)
        """
        normal = 0
        warning = 0
        alarm = 0

        for state in self._engines.values():
            severity = self.get_severity_score(state)
            if severity >= 100:
                alarm += 1
            elif severity >= 50:
                warning += 1
            else:
                normal += 1

        return normal, warning, alarm

    def get_department_summary(self, department: str) -> Dict[str, any]:
        """
        获取特定科室的汇总信息

        Args:
            department: 科室名称

        Returns:
            包含该科室所有指标状态的字典
        """
        dept_states = {
            k: v for k, v in self._engines.items()
            if k[0] == department
        }

        total = len(dept_states)
        alarm_count = sum(1 for s in dept_states.values() if self.get_severity_score(s) >= 100)
        warning_count = sum(1 for s in dept_states.values() if 50 <= self.get_severity_score(s) < 100)

        return {
            'department': department,
            'total_indicators': total,
            'alarming_indicators': alarm_count,
            'warning_indicators': warning_count,
            'status': '告警' if alarm_count > 0 else ('预警' if warning_count > 0 else '正常')
        }


if __name__ == '__main__':
    # 演示用法
    console = Console()

    departments = ['内科', '外科', '儿科', '妇产科', '急诊科']
    indicators = ['平均住院日', '药占比', '耗材比']

    # 创建视图（使用默认参数）
    view = DepartmentView(departments, indicators)

    # 模拟一些数据
    import random
    random.seed(42)

    # 正常数据
    for dept in departments[:3]:
        for ind in indicators:
            for _ in range(10):
                value = 50 + random.gauss(0, 5)
                view.update_single(dept, ind, value)

    # 触发告警的数据
    for _ in range(15):
        view.update_single('内科', '平均住院日', 70 + random.gauss(0, 2))
        view.update_single('急诊科', '药占比', 45 + random.gauss(0, 3))

    console.print("\n[bold cyan]科室聚合视图演示[/bold cyan]\n")

    # 渲染表格
    table = view.render(sort_by_severity=True)
    console.print(table)

    # 汇总统计
    normal, warning, alarm = view.render_summary()
    console.print(f"\n[dim]汇总: 正常={normal}, 预警={warning}, 告警={alarm}[/dim]")

    # 特定科室汇总
    neike_summary = view.get_department_summary('内科')
    console.print(f"\n[bold]内科汇总:[/bold] {neike_summary}")