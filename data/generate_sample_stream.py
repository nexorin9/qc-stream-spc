"""生成示例流式数据"""
import csv
import os
import random
from datetime import datetime, timedelta

# 基础配置
departments = ['内科', '外科', '妇产科', '儿科', '急诊科', 'ICU', '神经科', '心内科', '呼吸科', '消化科', '骨科', '肿瘤科']
indicators = ['平均住院日', '死亡率', '感染率']

# 输出目录
output_dir = os.path.dirname(__file__)
output_path = os.path.join(output_dir, 'sample_stream_sequence.csv')

# 生成日期范围：2024年1月
start_date = datetime(2024, 1, 1)
num_days = 31

records = []

# 基础均值（各指标各科室的基础值）
base_values = {
    '内科': {'平均住院日': 8.5, '死亡率': 0.015, '感染率': 0.025},
    '外科': {'平均住院日': 10.2, '死亡率': 0.020, '感染率': 0.035},
    '妇产科': {'平均住院日': 5.5, '死亡率': 0.005, '感染率': 0.015},
    '儿科': {'平均住院日': 6.0, '死亡率': 0.008, '感染率': 0.020},
    '急诊科': {'平均住院日': 4.5, '死亡率': 0.030, '感染率': 0.040},
    'ICU': {'平均住院日': 15.0, '死亡率': 0.120, '感染率': 0.080},
    '神经科': {'平均住院日': 12.0, '死亡率': 0.035, '感染率': 0.030},
    '心内科': {'平均住院日': 9.0, '死亡率': 0.025, '感染率': 0.028},
    '呼吸科': {'平均住院日': 11.0, '死亡率': 0.040, '感染率': 0.045},
    '消化科': {'平均住院日': 8.0, '死亡率': 0.018, '感染率': 0.022},
    '骨科': {'平均住院日': 14.0, '死亡率': 0.010, '感染率': 0.025},
    '肿瘤科': {'平均住院日': 18.0, '死亡率': 0.080, '感染率': 0.050},
}

random.seed(42)

for day_offset in range(num_days):
    current_date = start_date + timedelta(days=day_offset)
    date_str = current_date.strftime('%Y-%m-%d')

    for dept in departments:
        for ind in indicators:
            base = base_values.get(dept, {}).get(ind, 10.0)

            # 添加随机波动
            if ind == '平均住院日':
                value = base + random.gauss(0, 0.8)
                value = max(2.0, min(30.0, value))  # 限制范围
            elif ind == '死亡率':
                value = base + random.gauss(0, 0.003)
                value = max(0, min(0.5, value))
            else:  # 感染率
                value = base + random.gauss(0, 0.005)
                value = max(0, min(0.3, value))

            records.append({
                'timestamp': date_str,
                'department': dept,
                'indicator_name': ind,
                'value': round(value, 3)
            })

# 写CSV
with open(output_path, 'w', encoding='utf-8', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=['timestamp', 'department', 'indicator_name', 'value'])
    writer.writeheader()
    writer.writerows(records)

print(f"已生成 {len(records)} 条记录到 {output_path}")
print(f"覆盖 {len(departments)} 个科室 × {len(indicators)} 个指标 × {num_days} 天")