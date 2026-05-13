/**
 * ECharts 封装辅助函数
 * 用于 SPC 控制图和告警时间轴的渲染
 */

/**
 * 创建 SPC 控制图 ECharts 配置
 * @param {Object} data - 图表数据
 * @param {Array} data.observations - 观测点标签数组
 * @param {Array} data.ewmaValues - EWMA/CUSUM 值数组
 * @param {Object} data.controlLimits - 控制限参数
 * @param {Array} data.alarmPoints - 告警点位置
 * @returns {Object} ECharts 配置对象
 */
function createSPCControlChartOption(data) {
    const observations = data.observations || [];
    const values = data.ewmaValues || [];
    const limits = data.controlLimits || {};
    const alarmPoints = data.alarmPoints || [];

    // 计算Y轴范围
    const allValues = [...values, limits.mu0, limits.upper3sigma, limits.lower3sigma];
    const minVal = Math.min(...allValues);
    const maxVal = Math.max(...allValues);
    const padding = (maxVal - minVal) * 0.2;

    return {
        tooltip: {
            trigger: 'axis',
            axisPointer: {
                type: 'cross'
            },
            formatter: function(params) {
                const idx = params[0].dataIndex;
                const val = params[0].data;
                let html = `观测: ${observations[idx] || idx}<br/>`;
                html += `值: ${val.toFixed(4)}<br/>`;

                // 检查是否是告警点
                const alarm = alarmPoints.find(p => p.index === idx);
                if (alarm) {
                    html += `<span style="color:#e74c3c;font-weight:bold;">⚠ ${alarm.label}</span>`;
                }

                return html;
            }
        },
        legend: {
            data: ['EWMA/CUSUM值', '控制限'],
            top: 10
        },
        grid: {
            left: 60,
            right: 40,
            top: 50,
            bottom: 60
        },
        xAxis: {
            type: 'category',
            data: observations,
            name: '观测序号',
            boundaryGap: false,
            axisLabel: {
                rotate: 45,
                interval: Math.floor(observations.length / 20)
            }
        },
        yAxis: {
            type: 'value',
            name: '指标值',
            min: (minVal - padding).toFixed(2),
            max: (maxVal + padding).toFixed(2)
        },
        series: [
            // EWMA/CUSUM 折线
            {
                name: 'EWMA/CUSUM值',
                type: 'line',
                data: values,
                smooth: false,
                lineStyle: {
                    color: '#8e44ad',
                    width: 2
                },
                itemStyle: {
                    color: function(params) {
                        const alarm = alarmPoints.find(p => p.index === params.dataIndex);
                        return alarm ? '#e74c3c' : '#8e44ad';
                    },
                    symbolSize: function(params) {
                        const alarm = alarmPoints.find(p => p.index === params.dataIndex);
                        return alarm ? 10 : 6;
                    }
                },
                markArea: {
                    silent: true,
                    data: [
                        // 告警区域标记
                        ...alarmPoints.map(alarm => [{
                            xAxis: alarm.index - 0.5,
                            itemStyle: { color: 'rgba(231, 76, 60, 0.1)' }
                        }, {
                            xAxis: alarm.index + 0.5
                        }])
                    ]
                }
            },
            // 中心线 μ0
            {
                name: '中心线',
                type: 'line',
                data: Array(observations.length).fill(limits.mu0),
                lineStyle: { color: '#2c5aa0', width: 1, type: 'solid' },
                symbol: 'none',
                silent: true
            },
            // +1σ
            {
                name: '+1σ',
                type: 'line',
                data: Array(observations.length).fill(limits.upper1sigma),
                lineStyle: { color: '#27ae60', width: 1, type: 'dotted' },
                symbol: 'none',
                silent: true
            },
            // -1σ
            {
                name: '-1σ',
                type: 'line',
                data: Array(observations.length).fill(limits.lower1sigma),
                lineStyle: { color: '#27ae60', width: 1, type: 'dotted' },
                symbol: 'none',
                silent: true
            },
            // +2σ
            {
                name: '+2σ',
                type: 'line',
                data: Array(observations.length).fill(limits.upper2sigma),
                lineStyle: { color: '#f39c12', width: 1, type: 'dotted' },
                symbol: 'none',
                silent: true
            },
            // -2σ
            {
                name: '-2σ',
                type: 'line',
                data: Array(observations.length).fill(limits.lower2sigma),
                lineStyle: { color: '#f39c12', width: 1, type: 'dotted' },
                symbol: 'none',
                silent: true
            },
            // +3σ
            {
                name: '+3σ',
                type: 'line',
                data: Array(observations.length).fill(limits.upper3sigma),
                lineStyle: { color: '#e74c3c', width: 1, type: 'dashed' },
                symbol: 'none',
                silent: true
            },
            // -3σ
            {
                name: '-3σ',
                type: 'line',
                data: Array(observations.length).fill(limits.lower3sigma),
                lineStyle: { color: '#e74c3c', width: 1, type: 'dashed' },
                symbol: 'none',
                silent: true
            }
        ]
    };
}

/**
 * 创建告警时间轴 ECharts 配置
 * @param {Array} alertData - 告警数据数组
 * @returns {Object} ECharts 配置对象
 */
function createAlertTimelineOption(alertData) {
    if (!alertData || alertData.length === 0) {
        return {
            title: {
                text: '暂无告警数据',
                left: 'center',
                top: 'center',
                textStyle: { color: '#999', fontSize: 14 }
            }
        };
    }

    const categories = alertData.map(a => a.time || a.date);
    const events = alertData.map(a => a.event || '');
    const severityMap = {
        'critical': 3,
        'warning': 2,
        'info': 1
    };
    const values = alertData.map(a => severityMap[a.severity] || 0);

    return {
        tooltip: {
            trigger: 'item',
            formatter: function(params) {
                const alert = alertData[params.dataIndex];
                return `${alert.time || alert.date}<br/>${alert.event || ''}<br/><span style="color:#e74c3c;">严重程度: ${alert.severity}</span>`;
            }
        },
        grid: {
            left: 10,
            right: 40,
            top: 20,
            bottom: 30
        },
        xAxis: {
            type: 'category',
            data: categories,
            axisLabel: {
                rotate: 45,
                interval: Math.floor(categories.length / 10)
            }
        },
        yAxis: {
            type: 'value',
            min: 0,
            max: 4,
            show: false
        },
        series: [{
            type: 'scatter',
            symbolSize: function(value) {
                return value * 8;
            },
            data: values,
            itemStyle: {
                color: function(params) {
                    const severities = ['info', 'warning', 'critical'];
                    const sev = alertData[params.dataIndex].severity;
                    const colors = {
                        'info': '#3498db',
                        'warning': '#f39c12',
                        'critical': '#e74c3c'
                    };
                    return colors[sev] || '#3498db';
                }
            }
        }],
        graphic: alertData.map((alert, i) => ({
            type: 'text',
            left: 10 + (i * 30),
            top: 10,
            style: {
                text: alert.severity === 'critical' ? '!' : (alert.severity === 'warning' ? '⚠' : 'ℹ'),
                fontSize: 12,
                fontWeight: 'bold',
                fill: alert.severity === 'critical' ? '#e74c3c' : (alert.severity === 'warning' ? '#f39c12' : '#3498db')
            }
        }))
    };
}

/**
 * 渲染科室预警状态热力图
 * @param {HTMLElement} container - 容器元素
 * @param {Array} deptData - 科室数据 [{name, status, value}]
 */
function renderDeptHeatmap(container, deptData) {
    if (!container || !deptData || depts.length === 0) return;

    const statusColors = {
        'normal': '#27ae60',
        'info': '#3498db',
        'warning': '#f39c12',
        'critical': '#e74c3c'
    };

    let html = '<div class="department-grid">';
    deptData.forEach(dept => {
        const color = statusColors[dept.status] || statusColors.normal;
        html += `
            <div class="dept-card">
                <div class="dept-card-header">
                    <span class="dept-name">${dept.name}</span>
                    <span class="dept-status" style="background:${color};color:white;">
                        ${dept.status === 'critical' ? '告警' : (dept.status === 'warning' ? '预警' : '正常')}
                    </span>
                </div>
                <div class="dept-metrics">
                    <div class="metric-item">
                        <div class="metric-label">当前值</div>
                        <div class="metric-value">${dept.value}</div>
                    </div>
                    <div class="metric-item">
                        <div class="metric-label">触发规则</div>
                        <div class="metric-value">${dept.triggeredRules || 0}</div>
                    </div>
                </div>
            </div>
        `;
    });
    html += '</div>';
    container.innerHTML = html;
}

/**
 * 导出函数供全局使用
 */
window.createSPCControlChartOption = createSPCControlChartOption;
window.createAlertTimelineOption = createAlertTimelineOption;
window.renderDeptHeatmap = renderDeptHeatmap;