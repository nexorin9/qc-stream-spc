"""
QC-Stream-SPC CLI 完整帮助文档和命令补全模块
提供详细的中文帮助说明和高级CLI功能
"""
from click import Context
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

console = Console()


# ========== 详细帮助文本 ==========

HELP_TEXT = {
    'load': """
[bold cyan]load[/bold cyan] - 加载数据文件

[bold]用法:[/bold]
  qc-stream-spc load <csv_path> [--sheet <sheet_name>]

[bold]参数:[/bold]
  csv_path          CSV或Excel文件路径（必填）
  --sheet, -s       Excel文件中的Sheet名称（可选）

[bold]示例:[/bold]
  qc-stream-spc load data/sample_indicators.csv
  qc-stream-spc load data/report.xlsx --sheet 2024_01

[bold]说明:[/bold]
  加载CSV或Excel格式的质控指标数据。
  支持的文件格式：CSV (.csv)、Excel (.xlsx, .xls)
  数据应包含：科室、指标名、指标值、时间戳 字段
""",

    'list-indicators': """
[bold cyan]list-indicators[/bold cyan] - 列出所有可用指标

[bold]用法:[/bold]
  qc-stream-spc list-indicators [--department <dept_name>]

[bold]参数:[/bold]
  --department, -d   筛选特定科室（可选）

[bold]示例:[/bold]
  qc-stream-spc list-indicators
  qc-stream-spc list-indicators -d 内科

[bold]说明:[/bold]
  列出所有可用的科室×指标组合及每个组合的记录数。
  使用 --department 筛选可查看特定科室的指标。
""",

    'select': """
[bold cyan]select[/bold cyan] - 选择要监控的指标

[bold]用法:[/bold]
  qc-stream-spc select <department> <indicator>
                   [--mode <ewma|cusum>]
                   [--mu0 <value>]
                   [--sigma <value>]

[bold]参数:[/bold]
  department        科室名称（必填）
  indicator         指标名称（必填）
  --mode, -m        SPC模式：ewma 或 cusum（默认: ewma）
  --mu0             中心线值（默认从数据估算）
  --sigma           标准差（默认从数据估算）

[bold]示例:[/bold]
  qc-stream-spc select 内科 平均住院日
  qc-stream-spc select 内科 平均住院日 --mode cusum
  qc-stream-spc select 外科 手术感染率 --mu0 1.5 --sigma 0.3

[bold]说明:[/bold]
  选择要监控的科室+指标组合，并设置SPC参数。
  SPC（统计过程控制）参数说明：
  - EWMA模式：适合检测长期漂移，lambda越小越敏感
  - CUSUM模式：适合检测突然的均值偏移
""",

    'start-stream': """
[bold cyan]start-stream[/bold cyan] - 启动流式监控模式

[bold]用法:[/bold]
  qc-stream-spc start-stream
               [--mode <ewma|cusum>]
               [--interval <seconds>]
               [--limit <count>]
               [--quiet]

[bold]参数:[/bold]
  --mode, -m        SPC模式（默认使用select时的模式）
  --interval, -i    每条记录输出间隔秒数（默认: 0.5，设为0即时输出）
  --limit, -l       限制处理记录数（默认处理全部）
  --quiet, -q       静默模式，只显示告警不显示正常记录

[bold]示例:[/bold]
  qc-stream-spc start-stream
  qc-stream-spc start-stream --mode cusum --interval 0.2
  qc-stream-spc start-stream --limit 50 --quiet
  qc-stream-spc start-stream -m ewma -i 0 -l 100

[bold]说明:[/bold]
  启动流式SPC监控，实时显示每个观测值的统计结果。
  触发告警时显示：EWMA/CUSUM值、Z分数/CuCd、触发的WER规则
  使用 --quiet 可以在大量数据时只关注告警事件。
""",

    'status': """
[bold cyan]status[/bold cyan] - 显示当前SPC状态

[bold]用法:[/bold]
  qc-stream-spc status

[bold]示例:[/bold]
  qc-stream-spc status

[bold]说明:[/bold]
  显示当前选中指标的SPC状态，包括：
  - 监控指标（科室/指标）
  - SPC模式（EWMA/CUSUM）
  - 当前观测数、EWMA值/CUSUM值、Z分数/CuCd
  - 控制限（UCL/LCL）
  - WER规则触发状态
""",

    'config-show': """
[bold cyan]config-show[/bold cyan] - 显示SPC参数配置

[bold]用法:[/bold]
  qc-stream-spc config-show [--format <table|yaml|json>]

[bold]参数:[/bold]
  --format, -f      输出格式：table（默认）、yaml、json

[bold]示例:[/bold]
  qc-stream-spc config-show
  qc-stream-spc config-show --format yaml

[bold]说明:[/bold]
  显示当前SPC参数配置，包括：
  - EWMA参数：lambda、mu0、sigma、l（控制限倍数）
  - CUSUM参数：mu0、sigma、k（检测敏感度）、h（控制限）
""",

    'examples': """
[bold cyan]examples[/bold cyan] - 显示使用示例

[bold]用法:[/bold]
  qc-stream-spc examples

[bold]示例:[/bold]
  qc-stream-spc examples

[bold]说明:[/bold]
  打印常用命令的使用示例，包括：
  - 数据加载与指标查看
  - 指标选择与流式监控
  - 配置查看与批量回溯
""",

    'dryrun': """
[bold cyan]dryrun[/bold cyan] - 历史数据回溯分析

[bold]用法:[/bold]
  qc-stream-spc dryrun [--output <report_path>]

[bold]参数:[/bold]
  --output, -o      输出HTML报告路径（默认: spc_report_YYYYMMDD_HHMMSS.html）

[bold]示例:[/bold]
  qc-stream-spc dryrun
  qc-stream-spc dryrun --output my_report.html

[bold]说明:[/bold]
  对历史数据进行回溯分析，计算：
  - 每个指标的突破控制限时间点
  - WER规则首次触发的预警提前天数
  - 预警漏报率统计
""",

    'batch-dryrun': """
[bold cyan]batch-dryrun[/bold cyan] - 批量回溯所有指标

[bold]用法:[/bold]
  qc-stream-spc batch-dryrun <csv_path> [--output <report_path>]

[bold]参数:[/bold]
  csv_path          CSV文件路径
  --output, -o      输出报告路径（默认: batch_report_YYYYMMDD_HHMMSS.html）

[bold]示例:[/bold]
  qc-stream-spc batch-dryrun data/sample_indicators.csv
  qc-stream-spc batch-dryrun data/sample_indicators.csv --output batch.html

[bold]说明:[/bold]
  对CSV中的所有科室×指标组合并行执行回溯分析，
  生成综合报告，包含：
  - 平均预警提前天数统计
  - 漏报率排名
  - 预警最准的Top5指标
  - 科室预警排名
""",

    'export-alerts': """
[bold cyan]export-alerts[/bold cyan] - 导出告警历史为CSV

[bold]用法:[/bold]
  qc-stream-spc export-alerts [--output <csv_path>]

[bold]参数:[/bold]
  --output, -o      输出CSV文件路径（默认: alerts_YYYYMMDD_HHMMSS.csv）

[bold]示例:[/bold]
  qc-stream-spc export-alerts
  qc-stream-spc export-alerts --output my_alerts.csv

[bold]说明:[/bold]
  将告警历史导出为CSV文件，包含字段：
  - 科室、指标名、告警时间、严重级别、触发的WER规则
""",

    'export-status': """
[bold cyan]export-status[/bold cyan] - 导出当前指标状态为CSV

[bold]用法:[/bold]
  qc-stream-spc export-status [--output <csv_path>]

[bold]参数:[/bold]
  --output, -o      输出CSV文件路径（默认: status_YYYYMMDD_HHMMSS.csv）

[bold]示例:[/bold]
  qc-stream-spc export-status
  qc-stream-spc export-status --output my_status.csv

[bold]说明:[/bold]
  将当前所有指标的SPC状态导出为CSV文件。
""",

    'tune-params': """
[bold cyan]tune-params[/bold cyan] - SPC参数自动调优

[bold]用法:[/bold]
  qc-stream-spc tune-params <csv_path>
                        --mode <ewma|cusum>
                        --department <dept>
                        --indicator <ind>

[bold]参数:[/bold]
  csv_path          CSV文件路径
  --mode, -m        SPC模式：ewma 或 cusum
  --department      科室名称
  --indicator       指标名称

[bold]示例:[/bold]
  qc-stream-spc tune-params data/sample_indicators.csv \\
      --mode ewma --department 内科 --indicator 平均住院日

[bold]说明:[/bold]
  对已知有问题的时间段进行参数网格搜索，
  找出「预警提前量最大且误报最少」的最优参数。
  输出推荐参数值，可复制到配置文件使用。
""",

    'web-server': """
[bold cyan]web-server[/bold cyan] - 启动Web仪表盘

[bold]用法:[/bold]
  qc-stream-spc web-server [--port <port>]

[bold]参数:[/bold]
  --port, -p        服务器端口（默认: 5000）

[bold]示例:[/bold]
  qc-stream-spc web-server
  qc-stream-spc web-server --port 8080

[bold]说明:[/bold]
  启动Flask Web服务器，提供可视化仪表盘：
  - 实时SPC控制图
  - 科室预警卡片
  - 告警历史查询
  浏览器访问 http://localhost:5000 查看。
""",
}


def print_help(command: str = None):
    """打印帮助文本"""
    if command and command in HELP_TEXT:
        console.print(Panel(
            HELP_TEXT[command].strip(),
            title=f"[bold]{command.upper()}[/bold] 命令帮助",
            border_style="blue"
        ))
    else:
        # 打印所有命令帮助
        for cmd, text in HELP_TEXT.items():
            console.print(Panel(
                text.strip(),
                title=f"[bold]{cmd.upper()}[/bold] 命令帮助",
                border_style="blue"
            ))
            console.print()


def get_command_help_summary():
    """获取命令帮助摘要"""
    summary = """
[bold cyan]QC-Stream-SPC 质控指标流式漂流预警引擎[/bold cyan]

[bold]数据命令:[/bold]
  load              加载数据文件（CSV或Excel）
  list-indicators   列出所有可用指标

[bold]监控命令:[/bold]
  select            选择要监控的指标
  start-stream      启动流式监控模式
  status            显示当前SPC状态

[bold]配置命令:[/bold]
  config-show       显示SPC参数配置
  examples          显示使用示例

[bold]分析命令:[/bold]
  dryrun            历史数据回溯分析
  batch-dryrun      批量回溯所有指标
  tune-params       SPC参数自动调优

[bold]导出命令:[/bold]
  export-alerts     导出告警历史为CSV
  export-status     导出当前指标状态为CSV

[bold]Web服务:[/bold]
  web-server        启动Web仪表盘

[bold]帮助:[/bold]
  help <command>    显示特定命令的帮助
  version           显示版本信息
"""
    return summary


def print_all_commands_help():
    """打印所有命令的简略帮助"""
    console.print(Panel(
        get_command_help_summary().strip(),
        title="QC-Stream-SPC 命令帮助",
        border_style="cyan"
    ))