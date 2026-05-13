# QC-Stream-SPC: Quality Control Indicator Streaming Early Warning Engine

## Project Background

In hospital single-disease quality management, the traditional approach is "waiting for monthly reports to exceed limits before alerting" — data lags behind, intervention windows are short, and the quality control office often only discovers problems after they have already occurred. This project introduces Statistical Process Control (SPC) into quality indicator monitoring, using EWMA/CUSUM streaming detection algorithms to provide early warnings before indicators breach control limits,争取宝贵的干预窗口期.

## Core Features

- **Streaming SPC Engine**: Supports dual modes — EWMA (Exponentially Weighted Moving Average) and CUSUM (Cumulative Sum Control Chart)
- **Western Electric Rules (WER) Alert Rules**: 4 classic rules for real-time anomaly trend detection
- **Rich CLI Interactive Tool**: Command-line streaming monitoring with colors and progress display
- **Multi-Department Aggregate View**: Parallel monitoring of multiple indicators with a tabular alert status matrix
- **Historical Backtracking Mode (Dry-Run)**: Backtrack historical data and calculate early warning lead days
- **HTML Visualization Alert Panel**: ECharts charts + Jinja2 templates generate downloadable reports
- **SPC Parameter Auto-Tuning**: Grid search for optimal EWMA lambda or CUSUM K/h parameters
- **Alert Escalation Rules**: Consecutive alerts automatically escalate severity levels
- **CSV/JSON Multi-Format Export**: Export alert history, indicator status, and backtracking reports

## Tech Stack

- Python 3.8+
- Rich CLI (command-line beautification)
- Pandas (data processing)
- NumPy / SciPy / StatsModels (SPC statistics engine)
- Jinja2 (HTML templates)
- ECharts (visualization charts)
- Click (CLI framework)
- SQLite (optional persistent storage)

## Installation

```bash
pip install -r requirements.txt
```

## Quick Start

### 1. Load Data

```bash
python -m qc_stream_spc.cli load data/sample_indicators.csv
```

### 2. List Available Indicators

```bash
python -m qc_stream_spc.cli list-indicators
```

### 3. Select Monitoring Indicator

```bash
python -m qc_stream_spc.cli select 内科 平均住院日
```

### 4. Start Streaming Monitoring

```bash
python -m qc_stream_spc.cli start-stream --mode=ewma
```

### 5. Historical Backtracking

```bash
python -m qc_stream_spc.cli dryrun --output=report.html
```

### 6. Batch Backtrack All Indicators

```bash
python -m qc_stream_spc.cli batch-dryrun data/sample_indicators.csv --output=batch_report.html
```

## SPC Parameter Configuration

### EWMA Mode Parameters

| Parameter | Description | Recommended Value |
|------|------|--------|
| lambda | Decay factor — smaller values are more sensitive to history | 0.1–0.3 |
| mu0 | Target mean (historical mean) | Calculated from historical data |
| sigma | Standard deviation | Calculated from historical data |

### CUSUM Mode Parameters

| Parameter | Description | Recommended Value |
|------|------|--------|
| mu0 | Target mean | Calculated from historical data |
| sigma | Standard deviation | Calculated from historical data |
| k | Offset detection sensitivity | Typically 0.5 |
| h | Control limit | Typically 4–5 |

## Report Interpretation

### Early Warning Lead Days

In Dry-Run reports, "early warning lead days" refers to the interval between the date when WER rules first trigger and the date when the indicator actually breaches the control limit. Positive values indicate early warning; negative values indicate a miss.

### WER Rule Trigger Status

- **Rule 1**: 1 consecutive point outside μ±3σ (most severe)
- **Rule 2**: 2 consecutive points outside μ±2σ
- **Rule 3**: 4 consecutive points outside μ±1σ
- **Rule 4**: 8 consecutive points on the same side of the center line

## FAQ

**Q: What if the false positive rate is high?**
A: Try increasing the EWMA lambda value (or CUSUM h value) to reduce sensitivity.

**Q: How do I determine initial parameters?**
A: Use the `tune-params` command to tune parameters against a known problematic time period.

**Q: What are the data format requirements?**
A: CSV or Excel format, must include: department, indicator name, indicator value, and timestamp — four columns.

## Project Structure

```
qc-stream-spc/
├── README.md
├── requirements.txt
├── .gitignore
├── buymeacoffee.png
├── data/                    # Sample data
│   ├── sample_indicators.csv
│   └── sample_stream_sequence.csv
├── templates/               # HTML templates
│   ├── spc_dashboard.html.j2
│   └── spc_control_chart.html.j2
├── static/                  # Static resources
│   ├── report_styles.css
│   └── echarts-adapter.js
├── config/                  # Configuration files
│   ├── ewma_default.yaml
│   └── cusum_default.yaml
├── qc_stream_spc/           # Source package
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
└── tests/                   # Tests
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

## Project Screenshots

### CLI Streaming Monitoring

```
┌─────────────────────────────────────────────────────────────┐
│  QC-Stream-SPC Streaming Monitoring                         │
├─────────────────────────────────────────────────────────────┤
│  Department: Internal Medicine  Indicator: Avg LOS  Mode: EWMA│
│  ─────────────────────────────────────────────────────────  │
│  EWMA Value: 5.23  Z-Score: 1.85  Control Limit: μ±3σ      │
│  WER Rules: [✓Rule1] [✓Rule2] [✗Rule3] [✗Rule4]           │
│  ─────────────────────────────────────────────────────────  │
│  ▶ Data streaming...  120/365 records                       │
│  [████████████████████░░░░░] 32.9%                          │
└─────────────────────────────────────────────────────────────┘
```

### Multi-Department Alert Matrix

```
┌─────────┬──────────┬──────────┬──────────┬──────────┐
│ Dept    │  Avg LOS │  Infection│ Mortality│  Status  │
├─────────┼──────────┼──────────┼──────────┼──────────┤
│ Internal│    🟡     │    🟢     │    🟢     │  Warning │
│ Surgery  │    🟢     │    🟢     │    🔴     │  Alert   │
│ Pediatrics│  🟢     │    🟢     │    🟢     │  Normal  │
└─────────┴──────────┴──────────┴──────────┴──────────┘
```

### Web Dashboard

The web dashboard provides interactive SPC control charts, department alert cards, and an alert history timeline. Start it with `python -m qc_stream_spc.cli web-server`.

![SPC Dashboard](docs/demo_dashboard.png)

## License

MIT License