/**
 * Web前端JavaScript逻辑
 * QC-Stream-SPC Web仪表盘前端脚本
 */

// API请求工具函数
const API = {
    baseUrl: '',

    async request(endpoint, options = {}) {
        const url = this.baseUrl + endpoint;
        const defaultOptions = {
            headers: { 'Content-Type': 'application/json' },
        };
        const mergedOptions = { ...defaultOptions, ...options };

        try {
            const response = await fetch(url, mergedOptions);
            const data = await response.json();
            return data;
        } catch (error) {
            console.error('API请求失败:', error);
            throw error;
        }
    },

    async get(endpoint) {
        return this.request(endpoint, { method: 'GET' });
    },

    async post(endpoint, body) {
        return this.request(endpoint, {
            method: 'POST',
            body: JSON.stringify(body)
        });
    },

    async loadData(csvPath) {
        return this.post('/api/load', { csv_path: csvPath });
    },

    async getStatus() {
        return this.get('/api/status');
    },

    async getSummary() {
        return this.get('/api/summary');
    },

    async getAlerts(params = {}) {
        const queryString = new URLSearchParams(params).toString();
        return this.get('/api/alerts?' + queryString);
    },

    async updateValue(department, indicator, value) {
        return this.post('/api/update', {
            department, indicator, value
        });
    },

    async batchUpdate(records) {
        return this.post('/api/batch-update', { records });
    },

    async setMode(mode) {
        return this.post('/api/mode', { mode });
    },

    async reset() {
        return this.post('/api/reset');
    },

    async reload() {
        return this.post('/api/reload');
    },

    async getDepartment(deptName) {
        return this.get('/api/department/' + encodeURIComponent(deptName));
    }
};

// 工具函数
const Utils = {
    // 格式化数字
    formatNumber(num, decimals = 4) {
        if (num === null || num === undefined) return '-';
        return Number(num).toFixed(decimals);
    },

    // 格式化时间
    formatTime(isoString) {
        if (!isoString) return '-';
        return new Date(isoString).toLocaleTimeString();
    },

    // 格式化日期
    formatDate(isoString) {
        if (!isoString) return '-';
        return new Date(isoString).toLocaleDateString();
    },

    // 获取状态等级对应的样式类
    getStatusClass(level) {
        if (level >= 3) return 'critical';
        if (level === 2) return 'warning';
        if (level === 1) return 'info';
        return 'normal';
    },

    // 获取状态文字
    getStatusText(level) {
        if (level >= 3) return '告警';
        if (level === 2) return '预警';
        if (level === 1) return '提示';
        return '正常';
    },

    // 生成唯一ID
    generateId() {
        return Date.now().toString(36) + Math.random().toString(36).substr(2);
    }
};

// 图表配置工厂函数
const ChartFactory = {
    // 创建SPC控制图配置
    createSPCControlChartOption(data) {
        return {
            tooltip: {
                trigger: 'axis',
                axisPointer: { type: 'cross' }
            },
            legend: {
                data: ['EWMA/CUSUM值', '中心线', '+1σ', '+2σ', '+3σ'],
                top: 10
            },
            grid: { left: 60, right: 40, bottom: 60, top: 50 },
            xAxis: {
                type: 'category',
                data: data.observations || [],
                name: '观测序号'
            },
            yAxis: {
                type: 'value',
                name: '值'
            },
            dataZoom: [
                { type: 'inside', start: 0, end: 100 },
                { type: 'slider', start: 0, end: 100 }
            ],
            series: [
                {
                    name: 'EWMA/CUSUM值',
                    type: 'line',
                    data: data.ewmaValues || [],
                    smooth: true,
                    lineStyle: { color: '#8e44ad', width: 2 },
                    itemStyle: { color: '#8e44ad' }
                },
                {
                    name: '中心线',
                    type: 'line',
                    data: Array.isArray(data.ewmaValues) ?
                          data.ewmaValues.map(() => data.controlLimits.mu0) : [],
                    lineStyle: { color: '#2c5aa0', width: 2, type: 'solid' },
                    symbol: 'none'
                },
                {
                    name: '+1σ',
                    type: 'line',
                    data: Array.isArray(data.ewmaValues) ?
                          data.ewmaValues.map(() => data.controlLimits.upper1sigma) : [],
                    lineStyle: { color: '#27ae60', width: 1, type: 'dashed' },
                    symbol: 'none'
                },
                {
                    name: '+2σ',
                    type: 'line',
                    data: Array.isArray(data.ewmaValues) ?
                          data.ewmaValues.map(() => data.controlLimits.upper2sigma) : [],
                    lineStyle: { color: '#f39c12', width: 1, type: 'dashed' },
                    symbol: 'none'
                },
                {
                    name: '+3σ',
                    type: 'line',
                    data: Array.isArray(data.ewmaValues) ?
                          data.ewmaValues.map(() => data.controlLimits.upper3sigma) : [],
                    lineStyle: { color: '#e74c3c', width: 1, type: 'dashed' },
                    symbol: 'none'
                }
            ]
        };
    },

    // 创建告警时间轴配置
    createAlertTimelineOption(data) {
        const categories = data.map(d => d.time || '');
        const values = data.map(d => d.count || 0);

        return {
            tooltip: { trigger: 'axis' },
            grid: { left: 50, right: 20, bottom: 30, top: 20 },
            xAxis: { type: 'category', data: categories },
            yAxis: { type: 'value', name: '告警数' },
            series: [{
                type: 'line',
                data: values,
                areaStyle: { opacity: 0.3 },
                smooth: true,
                lineStyle: { color: '#e74c3c' },
                itemStyle: { color: '#e74c3c' }
            }]
        };
    },

    // 创建科室预警热力图配置
    createDeptHeatmapOption(departments, indicators, alarmData) {
        return {
            tooltip: {
                position: 'top',
                formatter: function(params) {
                    return departments[params.value[0]] + ' - ' +
                           indicators[params.value[1]] + '<br/>' +
                           '告警级别: ' + params.data[2];
                }
            },
            grid: { left: 100, right: 50, top: 50, bottom: 50 },
            xAxis: {
                type: 'category',
                data: indicators,
                name: '指标'
            },
            yAxis: {
                type: 'category',
                data: departments,
                name: '科室'
            },
            visualMap: {
                min: 0,
                max: 3,
                calculable: true,
                orient: 'horizontal',
                left: 'center',
                bottom: 0,
                inRange: {
                    color: ['#e8f8f0', '#fef9e7', '#f39c12', '#e74c3c']
                }
            },
            series: [{
                type: 'heatmap',
                data: alarmData.map(([d, i, v]) => [d, i, v]),
                label: { show: true },
                emphasis: {
                    itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.3)' }
                }
            }]
        };
    }
};

// 导出给全局使用
window.QCSPC = {
    API,
    Utils,
    ChartFactory
};