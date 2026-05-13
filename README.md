# 质控指标流式漂流预警引擎（QC-Stream-SPC）

## 项目背景

在医院的单病种质量管理中，传统做法是「等月报超限再报警」——数据滞后、介入窗口短，质控办往往在问题已经发生后才能发现。本项目将统计过程控制（SPC）引入质控指标监控，用 EWMA/CUSUM 流式检测算法在指标突破控制限之前提前预警，争取宝贵的干预窗口期。

## 核心功能

- **流式 SPC 引擎**：支持 EWMA（指数加权移动平均）和 CUSUM（累积和控制图）双模式
- **Western Electric Rules 告警规则**：4 条经典规则实时检测异常趋势
- **Rich CLI 交互工具**：命令行流式监控，带颜色和进度展示
- **多科室聚合视图**：并行监控多指标，表格化展示告警状态矩阵
- **历史回溯模式（Dry-Run）**：对历史数据回溯，统计预警提前天数
- **HTML 可视化预警面板**：ECharts 图表 + Jinja2 模板生成可下载报表
- **SPC 参数自动调优**：网格搜索最优 EWMA lambda 或 CUSUM K/h 参数
- **告警升级规则**：连续告警自动升级严重级别
- **CSV/JSON 多格式导出**：告警历史、指标状态、回溯报告导出

## 技术栈

- Python 3.8+
- Rich CLI（命令行美化）
- Pandas（数据处理）
- NumPy / SciPy / StatsModels（SPC 统计引擎）
- Jinja2（HTML 模板）
- ECharts（可视化图表）
- Click（CLI 框架）
- SQLite（可选持久化存储）

## 安装

```bash
pip install -r requirements.txt
```

## 快速开始

### 1. 加载数据

```bash
python -m qc_stream_spc.cli load data/sample_indicators.csv
```

### 2. 查看可用指标

```bash
python -m qc_stream_spc.cli list-indicators
```

### 3. 选择监控指标

```bash
python -m qc_stream_spc.cli select 内科 平均住院日
```

### 4. 启动流式监控

```bash
python -m qc_stream_spc.cli start-stream --mode=ewma
```

### 5. 历史回溯

```bash
python -m qc_stream_spc.cli dryrun --output=report.html
```

### 6. 批量回溯所有指标

```bash
python -m qc_stream_spc.cli batch-dryrun data/sample_indicators.csv --output=batch_report.html
```

## SPC 参数配置

### EWMA 模式参数

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| lambda | 衰减因子，越小对历史越敏感 | 0.1~0.3 |
| mu0 | 目标均值（历史均值） | 从历史数据计算 |
| sigma | 标准差 | 从历史数据计算 |

### CUSUM 模式参数

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| mu0 | 目标均值 | 从历史数据计算 |
| sigma | 标准差 | 从历史数据计算 |
| k | 偏移检测敏感度 | 通常 0.5 |
| h | 控制限 | 通常 4~5 |

## 报告解读

### 预警提前天数

在 Dry-Run 报告中，「预警提前天数」指 WER 规则首次触发日到指标实际突破控制限日的间隔天数。正值表示提前预警，负值表示漏报。

### WER 规则触发状态

- **规则 1**：连续 1 点超出 μ±3σ（最严重）
- **规则 2**：连续 2 点在 μ±2σ 外
- **规则 3**：连续 4 点在 μ±1σ 外
- **规则 4**：连续 8 点在中心线同一侧

## 常见问题

**Q: 误报率高怎么办？**
A: 尝试增大 EWMA 的 lambda 值（或 CUSUM 的 h 值），降低敏感度。

**Q: 如何确定初始参数？**
A: 使用 `tune-params` 命令对已知有问题的时间段进行参数调优。

**Q: 数据格式有什么要求？**
A: CSV 或 Excel 格式，需包含：科室、指标名、指标值、时间戳四列。

## 项目结构

```
qc-stream-spc/
├── README.md
├── requirements.txt
├── .gitignore
├── buymeacoffee.png
├── data/                    # 示例数据
│   ├── sample_indicators.csv
│   └── sample_stream_sequence.csv
├── templates/               # HTML 模板
│   ├── spc_dashboard.html.j2
│   └── spc_control_chart.html.j2
├── static/                  # 静态资源
│   ├── report_styles.css
│   └── echarts-adapter.js
├── config/                  # 配置文件
│   ├── ewma_default.yaml
│   └── cusum_default.yaml
├── qc_stream_spc/           # 源码包
│   ├── data_models.py
│   ├── csv_importer.py
│   ├── ewma_engine.py
│   ├── cusum_engine.py
│   ├── wer_rules_engine.py
│   ├── spc_stream_engine.py
│   ├── stream_simulator.py
│   ├── cli.py
│   ├── alert_notifier.py
│   ├── config_manager.py
│   ├── department_view.py
│   ├── report_generator.py
│   ├── dry_run_reporter.py
│   ├── batch_dryrun.py
│   ├── param_tuner.py
│   ├── alert_escalator.py
│   ├── csv_exporter.py
│   ├── web_app.py
│   ├── dashboard_renderer.py
│   ├── cli_help.py
│   └── __init__.py
└── tests/                   # 测试
    ├── test_csv_importer.py
    ├── test_ewma_engine.py
    ├── test_cusum_engine.py
    ├── test_wer_rules_engine.py
    ├── test_spc_stream_engine.py
    ├── test_stream_simulator.py
    ├── test_config_manager.py
    ├── test_storage.py
    ├── test_full_pipeline.py
    └── test_performance.py
```

## 项目截图

### CLI 流式监控

```
┌─────────────────────────────────────────────────────────────┐
│  QC-Stream-SPC 流式监控                                     │
├─────────────────────────────────────────────────────────────┤
│  科室: 内科  指标: 平均住院日  模式: EWMA                   │
│  ─────────────────────────────────────────────────────────  │
│  EWMA值: 5.23  Z分数: 1.85  控制限: μ±3σ                  │
│  WER规则: [✓规则1] [✓规则2] [✗规则3] [✗规则4]            │
│  ─────────────────────────────────────────────────────────  │
│  ▶ 数据流进行中...  120/365 条                              │
│  [████████████████████░░░░░] 32.9%                          │
└─────────────────────────────────────────────────────────────┘
```

### 多科室预警矩阵

```
┌─────────┬──────────┬──────────┬──────────┬──────────┐
│ 科室    │  平均住院日  │  院内感染率  │  手术死亡率  │ 状态  │
├─────────┼──────────┼──────────┼──────────┼──────────┤
│ 内科    │    🟡     │    🟢     │    🟢     │  预警  │
│ 外科    │    🟢     │    🟢     │    🔴     │  告警  │
│ 儿科    │    🟢     │    🟢     │    🟢     │  正常  │
└─────────┴──────────┴──────────┴──────────┴──────────┘
```

### Web 仪表盘

Web 仪表盘提供交互式 SPC 控制图、科室预警卡片和告警历史时间轴。使用 `python -m qc_stream_spc.cli web-server` 启动。

![SPC Dashboard](docs/demo_dashboard.png)

## 许可

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
