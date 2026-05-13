"""
质控指标流式漂流预警引擎 - Rich CLI交互工具
支持数据加载、指标选择、流式监控、状态查看
"""
import os
import sys
import time
import json
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeRemainingColumn
from rich.panel import Panel
from rich import box
import yaml

# 导入项目模块
from data_models import IndicatorRecord
from csv_importer import CsvImporter
from spc_stream_engine import SPCStreamEngine, SPCMode
from stream_simulator import DataStreamSimulator
from cli_help import print_help, print_all_commands_help, get_command_help_summary
from web_app import run_server


console = Console()

# 状态文件路径（用于命令间持久化）
STATE_FILE = os.path.join(os.path.dirname(__file__), '.cli_state.json')


class SPCCliState:
    """CLI全局状态"""

    def __init__(self):
        self.csv_path: str = None
        self.simulator: DataStreamSimulator = None
        self.importer: CsvImporter = None
        self.selected_department: str = None
        self.selected_indicator: str = None
        self.spc_engine: SPCStreamEngine = None
        self.mode: str = 'ewma'
        self.records_loaded: int = 0
        self.alerts_triggered: int = 0

    def reset(self):
        """重置状态"""
        self.csv_path = None
        self.simulator = None
        self.importer = None
        self.selected_department = None
        self.selected_indicator = None
        self.spc_engine = None
        self.mode = 'ewma'
        self.records_loaded = 0
        self.alerts_triggered = 0

    def save(self):
        """保存状态到文件（用于跨命令持久化）"""
        state_data = {
            'csv_path': self.csv_path,
            'selected_department': self.selected_department,
            'selected_indicator': self.selected_indicator,
            'mode': self.mode,
            'records_loaded': self.records_loaded,
            'alerts_triggered': self.alerts_triggered,
        }
        # 只保存路径等信息，不保存引擎对象（需要重新初始化）
        try:
            with open(STATE_FILE, 'w', encoding='utf-8') as f:
                json.dump(state_data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def load(self):
        """从文件加载状态"""
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self.csv_path = data.get('csv_path')
                self.selected_department = data.get('selected_department')
                self.selected_indicator = data.get('selected_indicator')
                self.mode = data.get('mode', 'ewma')
                self.records_loaded = data.get('records_loaded', 0)
                self.alerts_triggered = data.get('alerts_triggered', 0)
                return True
            except Exception:
                return False
        return False


def restore_session_state(cli_state):
    """恢复会话状态（重新初始化simulator和engine）"""
    if cli_state.csv_path and os.path.exists(cli_state.csv_path):
        try:
            # 恢复simulator
            cli_state.simulator = DataStreamSimulator(cli_state.csv_path)
            cli_state.importer = CsvImporter()

            # 如果有选中的指标，恢复SPC引擎
            if cli_state.selected_department and cli_state.selected_indicator:
                groups = cli_state.simulator.get_available_groups()
                if (cli_state.selected_department, cli_state.selected_indicator) in groups:
                    records = cli_state.simulator.get_group_records(
                        cli_state.selected_department,
                        cli_state.selected_indicator
                    )
                    if records:
                        import statistics
                        values = [float(r.get('value', 0)) for r in records if r.get('value')]
                        if values:
                            est_mu0 = statistics.mean(values)
                            est_sigma = statistics.stdev(values) if len(values) > 1 else 1.0

                            cli_state.spc_engine = SPCStreamEngine(
                                mode=cli_state.mode,
                                lambda_=0.2,
                                ewma_mu0=est_mu0,
                                ewma_sigma=est_sigma,
                                ewma_l=3.0,
                                cusum_mu0=est_mu0,
                                cusum_sigma=est_sigma,
                                cusum_k=0.5,
                                cusum_h=5.0
                            )

                            # 处理所有已有数据，重建状态
                            for record in records:
                                value = float(record.get('value', 0))
                                cli_state.spc_engine.update(value)

            return True
        except Exception as e:
            console.print(f"[yellow]警告:[/yellow] 恢复会话失败: {e}")
            return False
    return False


# 全局状态实例
cli_state = SPCCliState()


def load_config(config_path: str = None) -> dict:
    """加载配置文件"""
    if config_path is None:
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'default_config.yaml')

    if os.path.exists(config_path):
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    else:
        # 返回默认配置
        return {
            'ewma': {
                'lambda_': 0.2,
                'mu0': 0.0,
                'sigma': 1.0,
                'l': 3.0
            },
            'cusum': {
                'mu0': 0.0,
                'sigma': 1.0,
                'k': 0.5,
                'h': 5.0
            }
        }


# ========== 命令组 ==========

@click.group()
@click.version_option(version='1.0.0')
@click.option('--quiet', '-q', is_flag=True, help='静默模式，只保留告警输出')
@click.option('--output-json', is_flag=True, help='输出JSON格式结果')
@click.pass_context
def cli(ctx, quiet, output_json):
    """
    QC-Stream-SPC 质控指标流式漂流预警引擎

    质控指标流式检测工具，支持EWMA/CUSUM统计过程控制和Western Electric Rules告警规则。
    用于实时监控科室指标，提前发现异常趋势。

    使用 [bold]qc-stream-spc help [command][/bold] 查看特定命令的详细帮助。
    """
    ctx.ensure_object(dict)
    ctx.obj['quiet'] = quiet
    ctx.obj['output_json'] = output_json


# ========== load 命令 ==========

@cli.command('load')
@click.argument('csv_path', type=click.Path(exists=True))
@click.option('--sheet', '-s', default=None, help='Excel文件中的Sheet名称（可选）')
def load(csv_path, sheet):
    """加载数据文件（CSV或Excel）"""
    console.print(f"\n[bold cyan]加载数据文件:[/bold cyan] {csv_path}")

    importer = CsvImporter()
    simulator = DataStreamSimulator(csv_path)

    # 统计信息
    departments = simulator.get_departments()
    indicators = simulator.get_indicators()
    total_records = simulator.total_records

    cli_state.csv_path = csv_path
    cli_state.simulator = simulator
    cli_state.importer = importer
    cli_state.records_loaded = total_records

    # 保存状态
    cli_state.save()

    console.print(f"[green]✓[/green] 成功加载 {total_records} 条记录")
    console.print(f"[green]✓[/green] 科室数量: {len(departments)}")
    console.print(f"[green]✓[/green] 指标数量: {len(indicators)}")
    console.print()

    # 显示前几个科室和指标
    if departments:
        console.print(f"[bold]可用科室:[/bold] {', '.join(departments[:5])}" +
                     (f" ... 等{len(departments)}个" if len(departments) > 5 else ""))
    if indicators:
        console.print(f"[bold]可用指标:[/bold] {', '.join(indicators[:5])}" +
                     (f" ... 等{len(indicators)}个" if len(indicators) > 5 else ""))


# ========== list-indicators 命令 ==========

@cli.command('list-indicators')
@click.option('--department', '-d', default=None, help='筛选特定科室')
def list_indicators(department):
    """列出所有可用的指标（科室×指标组合）"""
    # 尝试恢复会话状态
    cli_state.load()
    if cli_state.simulator is None and cli_state.csv_path:
        restore_session_state(cli_state)

    if cli_state.simulator is None:
        console.print("[red]错误:[/red] 请先使用 load 命令加载数据")
        return

    groups = cli_state.simulator.get_available_groups()

    if department:
        groups = [g for g in groups if g[0] == department]
        if not groups:
            console.print(f"[yellow]警告:[/yellow] 未找到科室 '{department}' 的指标")
            return

    # 创建表格
    table = Table(title="可用指标列表", box=box.ROUNDED)
    table.add_column("科室", style="cyan")
    table.add_column("指标", style="green")
    table.add_column("记录数", justify="right", style="yellow")

    for dept, ind in groups:
        # 统计该组合的记录数
        records = cli_state.simulator.get_group_records(dept, ind)
        table.add_row(dept, ind, str(len(records)))

    console.print(table)
    console.print(f"\n[dim]共 {len(groups)} 个指标组合[/dim]")


# ========== select 命令 ==========

@cli.command('select')
@click.argument('department')
@click.argument('indicator')
@click.option('--mode', '-m', type=click.Choice(['ewma', 'cusum']), default='ewma',
              help='SPC模式（ewma或cusum）')
@click.option('--mu0', type=float, default=None, help='中心线值（默认从数据估算）')
@click.option('--sigma', type=float, default=None, help='标准差（默认从数据估算）')
def select(department, indicator, mode, mu0, sigma):
    """选择要监控的指标（科室+指标组合）"""
    # 尝试恢复会话状态
    cli_state.load()
    if cli_state.simulator is None and cli_state.csv_path:
        restore_session_state(cli_state)

    if cli_state.simulator is None:
        console.print("[red]错误:[/red] 请先使用 load 命令加载数据")
        return

    # 验证指标存在
    groups = cli_state.simulator.get_available_groups()
    if (department, indicator) not in groups:
        console.print(f"[red]错误:[/red] 未找到指标组合 '{department} / {indicator}'")
        console.print("使用 list-indicators 查看可用指标")
        return

    # 估算统计参数
    records = cli_state.simulator.get_group_records(department, indicator)
    if not records:
        console.print(f"[red]错误:[/red] 指标 '{department} / {indicator}' 无数据")
        return

    values = [float(r.get('value', 0)) for r in records if r.get('value')]
    if not values:
        console.print(f"[red]错误:[/red] 无法解析指标值")
        return

    # 计算默认参数
    import statistics
    est_mu0 = mu0 if mu0 is not None else statistics.mean(values)
    est_sigma = sigma if sigma is not None else statistics.stdev(values) if len(values) > 1 else 1.0

    # 创建SPC引擎
    if mode == 'ewma':
        spc_engine = SPCStreamEngine(
            mode='ewma',
            lambda_=0.2,
            ewma_mu0=est_mu0,
            ewma_sigma=est_sigma,
            ewma_l=3.0,
            cusum_mu0=est_mu0,
            cusum_sigma=est_sigma,
            cusum_k=0.5,
            cusum_h=5.0
        )
    else:
        spc_engine = SPCStreamEngine(
            mode='cusum',
            lambda_=0.2,
            ewma_mu0=est_mu0,
            ewma_sigma=est_sigma,
            ewma_l=3.0,
            cusum_mu0=est_mu0,
            cusum_sigma=est_sigma,
            cusum_k=0.5,
            cusum_h=5.0
        )

    # 保存状态
    cli_state.selected_department = department
    cli_state.selected_indicator = indicator
    cli_state.spc_engine = spc_engine
    cli_state.mode = mode
    cli_state.save()

    console.print(f"\n[green]✓[/green] 已选择监控指标")
    console.print(f"  [cyan]科室:[/cyan] {department}")
    console.print(f"  [cyan]指标:[/cyan] {indicator}")
    console.print(f"  [cyan]模式:[/cyan] {mode.upper()}")
    console.print(f"  [cyan]μ0 (中心线):[/cyan] {est_mu0:.2f}")
    console.print(f"  [cyan]σ (标准差):[/cyan] {est_sigma:.2f}")
    console.print()


# ========== start-stream 命令 ==========

@cli.command('start-stream')
@click.option('--mode', '-m', type=click.Choice(['ewma', 'cusum']),
              default=None, help='SPC模式（默认使用select时的模式）')
@click.option('--interval', '-i', type=float, default=0.5,
              help='每条记录输出间隔秒数（默认0.5秒，设为0即时输出）')
@click.option('--limit', '-l', type=int, default=None,
              help='限制处理记录数（默认处理全部）')
@click.option('--quiet', '-q', is_flag=True, help='静默模式，只显示告警')
def start_stream(mode, interval, limit, quiet):
    """启动流式监控模式"""
    # 尝试恢复会话状态
    cli_state.load()
    if cli_state.simulator is None and cli_state.csv_path:
        restore_session_state(cli_state)

    if cli_state.simulator is None:
        console.print("[red]错误:[/red] 请先使用 load 命令加载数据")
        return

    if cli_state.spc_engine is None:
        console.print("[red]错误:[/red] 请先使用 select 命令选择监控指标")
        return

    # 模式切换
    if mode:
        cli_state.spc_engine.set_mode(mode)
        cli_state.mode = mode

    # 获取该指标的所有记录
    records = cli_state.simulator.get_group_records(
        cli_state.selected_department,
        cli_state.selected_indicator
    )

    if not records:
        console.print("[red]错误:[/red] 无数据可处理")
        return

    # 限制处理数量
    if limit:
        records = records[:limit]

    total = len(records)
    cli_state.alerts_triggered = 0

    console.print(f"\n[bold cyan]流式监控启动[/bold cyan]")
    console.print(f"  科室: {cli_state.selected_department}")
    console.print(f"  指标: {cli_state.selected_indicator}")
    console.print(f"  模式: {cli_state.mode.upper()}")
    console.print(f"  记录数: {total}")
    console.print(f"  间隔: {interval}秒")
    console.print()

    if not quiet:
        # 表头
        header = Panel(
            f"[bold]{'序号':>4} | {'观测值':>8} | {'EWMA/CUSUM':>12} | {'Z/Cu':>8} | {'告警':>6} | 触发规则[/]",
            style="blue"
        )
        console.print(header)

    alert_count = 0

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeRemainingColumn(),
        console=console,
        transient=True
    ) as progress:
        task = progress.add_task("监控进度", total=total)

        for i, record in enumerate(records):
            value = float(record.get('value', 0))

            # 更新SPC引擎
            result = cli_state.spc_engine.update(value)

            if result.is_alarm:
                alert_count += 1
                cli_state.alerts_triggered = alert_count

            # 输出
            if not quiet or result.is_alarm:
                if cli_state.mode == 'ewma':
                    stat_value = f"{result.ewma_result.ewma_value:.2f}" if result.ewma_result else "-"
                    stat2 = f"Z={result.ewma_result.z_score:.2f}" if result.ewma_result else ""
                else:
                    stat_value = f"Cu={result.cusum_result.cusum_plus:.2f}" if result.cusum_result else "-"
                    stat2 = f"Cd={result.cusum_result.cusum_minus:.2f}" if result.cusum_result else ""

                alarm_str = "[red]告警[/red]" if result.is_alarm else "[green]正常[/green]"
                rules_str = ", ".join(result.wer_result.triggered_rules) if result.wer_result and result.wer_result.triggered_rules else "-"

                timestamp = record.get('timestamp', f'{i+1}')
                console.print(
                    f"[{'red' if result.is_alarm else 'dim'}]"
                    f"{i+1:>4} | {value:>8.2f} | {stat_value:>12} | {stat2:>8} | {alarm_str:<6} | {rules_str}[/]"
                )

            progress.update(task, advance=1)

            # 控制输出间隔
            if interval > 0 and i < total - 1:
                time.sleep(interval)

    console.print()
    console.print(f"[bold]流式监控完成![/bold]")
    console.print(f"  总处理: {total} 条")
    console.print(f"  触发告警: {alert_count} 次")

    if alert_count > 0:
        console.print(f"[yellow]告警率: {alert_count/total*100:.1f}%[/yellow]")


# ========== status 命令 ==========

@cli.command('status')
def status():
    """显示当前选中指标的SPC状态"""
    # 尝试恢复会话状态
    cli_state.load()
    if cli_state.spc_engine is None and cli_state.csv_path:
        restore_session_state(cli_state)

    if cli_state.spc_engine is None:
        console.print("[yellow]提示:[/yellow] 请先加载数据并选择监控指标")
        console.print("  1. load <csv_path>")
        console.print("  2. select <department> <indicator>")
        console.print("  3. status")
        return

    stats = cli_state.spc_engine.get_current_stats()
    control_limits = cli_state.spc_engine.get_control_limits()

    table = Table(title="当前SPC状态", box=box.ROUNDED)
    table.add_column("项目", style="cyan")
    table.add_column("值", style="green")

    table.add_row("监控指标", f"{cli_state.selected_department} / {cli_state.selected_indicator}")
    table.add_row("SPC模式", cli_state.mode.upper())
    table.add_row("观测数", str(stats.get('observation_count', 0)))

    if cli_state.mode == 'ewma':
        table.add_row("EWMA值", f"{stats.get('ewma_value', 0):.4f}")
        table.add_row("Z分数", f"{stats.get('z_score', 0):.4f}")
    else:
        table.add_row("CUSUM+ (Cu)", f"{stats.get('cusum_plus', 0):.4f}")
        table.add_row("CUSUM- (Cd)", f"{stats.get('cusum_minus', 0):.4f}")

    table.add_row("控制限", f"UCL={control_limits.get('ucl', control_limits.get('h', 0)):.4f}, "
                           f"LCL={control_limits.get('lcl', 'N/A')}")

    # WER规则状态
    wer_status = stats.get('wer_triggered', {})
    wer_str = ", ".join([f"{k}: {'触发' if v else '正常'}" for k, v in wer_status.items()])
    table.add_row("WER规则", wer_str if wer_str else "无触发")

    console.print(table)
    console.print()


# ========== config-show 命令 ==========

@cli.command('config-show')
@click.option('--format', '-f', type=click.Choice(['table', 'yaml', 'json']),
              default='table', help='输出格式')
def config_show(format):
    """显示当前SPC参数配置"""
    config = load_config()

    if cli_state.spc_engine:
        # 显示当前运行配置
        mode = cli_state.mode
        params = cli_state.spc_engine._params

        current_config = {
            'mode': mode,
            mode: {
                'mu0': params.get(f'{mode}_mu0') or params.get('ewma_mu0'),
                'sigma': params.get(f'{mode}_sigma') or params.get('ewma_sigma'),
            }
        }

        if mode == 'ewma':
            current_config['ewma']['lambda_'] = params.get('lambda_')
            current_config['ewma']['l'] = params.get('ewma_l')
        else:
            current_config['cusum']['k'] = params.get('cusum_k')
            current_config['cusum']['h'] = params.get('cusum_h')

        config = current_config

    if format == 'json':
        console.print(json.dumps(config, indent=2, ensure_ascii=False))
    elif format == 'yaml':
        console.print(yaml.dump(config, allow_unicode=True, default_flow_style=False))
    else:
        table = Table(title="SPC参数配置", box=box.ROUNDED)
        table.add_column("参数", style="cyan")
        table.add_column("值", style="green")

        if 'mode' in config:
            table.add_row("当前模式", config['mode'])

        if 'ewma' in config:
            for k, v in config['ewma'].items():
                table.add_row(f"EWMA.{k}", str(v))

        if 'cusum' in config:
            for k, v in config['cusum'].items():
                table.add_row(f"CUSUM.{k}", str(v))

        console.print(table)
        console.print()


# ========== examples 命令 ==========

@cli.command('examples')
def examples():
    """打印使用示例"""
    # 使用 cli_help 模块的函数
    print_all_commands_help()


# ========== help 命令 ==========

@cli.command('help')
@click.argument('command', required=False)
def help_cmd(command):
    """
    显示CLI帮助信息

    不带参数显示所有命令列表，带参数显示特定命令的详细帮助。
    """
    if command:
        print_help(command)
    else:
        print_all_commands_help()


# ========== web-server 命令 ==========

@cli.command('web-server')
@click.option('--host', '-h', default='127.0.0.1', help='监听地址 (默认: 127.0.0.1)')
@click.option('--port', '-p', type=int, default=5000, help='监听端口 (默认: 5000)')
@click.option('--debug', is_flag=True, help='开启调试模式')
def web_server(host, port, debug):
    """启动Web服务器（可选前端界面）"""
    console.print(f"\n[bold cyan]启动 QC-Stream-SPC Web服务器[/bold cyan]")
    console.print(f"  访问地址: http://{host}:{port}")
    console.print(f"  按 Ctrl+C 停止服务器")
    console.print()

    try:
        run_server(host=host, port=port, debug=debug)
    except KeyboardInterrupt:
        console.print("\n[yellow]Web服务器已停止[/yellow]")


# ========== main ==========

def main():
    """CLI入口"""
    cli()


if __name__ == '__main__':
    main()