"""
流式数据模拟器（时间推进引擎）
支持手动推进时间戳和时间窗口聚合
"""
import csv
from typing import Optional, Dict, List, Any, Generator, Tuple
from datetime import datetime, timedelta
from collections import defaultdict
import os


class DataStreamSimulator:
    """
    流式数据模拟器

    从CSV文件读取数据，以流式方式逐条输出
    支持：时间窗口聚合、科室×指标分组、流速控制
    """

    def __init__(self, csv_path: str, timestamp_col: str = 'timestamp',
                 department_col: str = 'department',
                 indicator_col: str = 'indicator_name',
                 value_col: str = 'value'):
        """
        初始化流式模拟器

        Args:
            csv_path: CSV文件路径
            timestamp_col: 时间戳列名
            department_col: 科室列名
            indicator_col: 指标名列
            value_col: 数值列名
        """
        self.csv_path = csv_path
        self.timestamp_col = timestamp_col
        self.department_col = department_col
        self.indicator_col = indicator_col
        self.value_col = value_col

        self._data: List[Dict[str, Any]] = []
        self._current_index: int = 0
        self._tick_interval: float = 0.0  # 秒，0表示即时

        # 分组索引
        self._group_index: Dict[Tuple[str, str], int] = {}

        # 加载数据
        self._load_data()

    def _load_data(self) -> None:
        """加载CSV数据"""
        if not os.path.exists(self.csv_path):
            raise FileNotFoundError(f"CSV文件不存在: {self.csv_path}")

        self._data = []
        with open(self.csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 尝试转换数值
                try:
                    row[self.value_col] = float(row[self.value_col])
                except (ValueError, KeyError):
                    pass
                self._data.append(row)

        # 建立分组索引
        self._group_index.clear()
        for i, row in enumerate(self._data):
            key = (row.get(self.department_col, ''), row.get(self.indicator_col, ''))
            if key not in self._group_index:
                self._group_index[key] = i

    def reset(self) -> None:
        """重置模拟器到初始位置"""
        self._current_index = 0

    @property
    def total_records(self) -> int:
        """总记录数"""
        return len(self._data)

    @property
    def remaining_records(self) -> int:
        """剩余记录数"""
        return len(self._data) - self._current_index

    def set_tick_interval(self, seconds: float) -> None:
        """
        设置输出间隔（用于CLI演示）

        Args:
            seconds: 每次next_tick之间的间隔秒数，0表示即时
        """
        self._tick_interval = max(0, seconds)

    def get_available_groups(self) -> List[Tuple[str, str]]:
        """
        获取所有可用的（科室，指标）组合

        Returns:
            [(department, indicator), ...] 列表
        """
        return list(self._group_index.keys())

    def get_group_records(self, department: str, indicator: str) -> List[Dict[str, Any]]:
        """
        获取指定（科室，指标）组合的所有记录

        Args:
            department: 科室名
            indicator: 指标名

        Returns:
            按时间排序的记录列表
        """
        key = (department, indicator)
        if key not in self._group_index:
            return []

        # 收集该组所有记录
        records = [row for row in self._data
                   if row.get(self.department_col) == department
                   and row.get(self.indicator_col) == indicator]

        # 按时间戳排序
        try:
            records.sort(key=lambda x: x.get(self.timestamp_col, ''))
        except Exception:
            pass

        return records

    def next_tick(self) -> Optional[Dict[str, Any]]:
        """
        获取下一条记录

        Returns:
            下一条记录Dict，或None（如果已到末尾）
        """
        if self._current_index >= len(self._data):
            return None

        record = self._data[self._current_index]
        self._current_index += 1
        return record

    def next_tick_by_group(self) -> Generator[Tuple[Tuple[str, str], Dict[str, Any]], None, None]:
        """
        按（科室，指标）分组依次输出流

        Yields:
            ((department, indicator), record) 元组
        """
        # 按科室×指标分组输出
        groups = defaultdict(list)
        for i in range(self._current_index, len(self._data)):
            row = self._data[i]
            key = (row.get(self.department_col, ''), row.get(self.indicator_col, ''))
            groups[key].append(row)

        for key, records in sorted(groups.items()):
            for record in records:
                self._current_index += 1
                yield (key, record)

    def get_stream_by_group(self, department: str, indicator: str) -> Generator[Dict[str, Any], None, None]:
        """
        获取指定（科室，指标）的流式数据

        Args:
            department: 科室名
            indicator: 指标名

        Yields:
            记录Dict
        """
        records = self.get_group_records(department, indicator)
        for record in records:
            yield record

    def get_window_stats(self, window_size: str = 'M',
                         department: Optional[str] = None,
                         indicator: Optional[str] = None) -> Dict[str, Any]:
        """
        获取时间窗口统计

        Args:
            window_size: 窗口大小
                'D' = 按天
                'W' = 按周
                'M' = 按月
                'Q' = 按季度
            department: 可选，筛选科室
            indicator: 可选，筛选指标

        Returns:
            {timestamp: {mean, std, min, max, count}, ...}
        """
        # 筛选数据
        data = self._data
        if department:
            data = [r for r in data if r.get(self.department_col) == department]
        if indicator:
            data = [r for r in data if r.get(self.indicator_col) == indicator]

        # 按时间窗口聚合
        windows: Dict[str, List[float]] = defaultdict(list)

        for row in data:
            ts_str = row.get(self.timestamp_col, '')
            if not ts_str:
                continue

            # 解析时间戳并确定窗口
            window_key = self._get_window_key(ts_str, window_size)
            if window_key is not None:
                try:
                    windows[window_key].append(float(row[self.value_col]))
                except (ValueError, KeyError):
                    pass

        # 计算统计量
        result = {}
        for window_ts, values in sorted(windows.items()):
            if values:
                result[window_ts] = {
                    'mean': sum(values) / len(values),
                    'std': self._compute_std(values),
                    'min': min(values),
                    'max': max(values),
                    'count': len(values)
                }

        return result

    def _get_window_key(self, ts_str: str, window_size: str) -> Optional[str]:
        """
        根据时间戳和窗口大小获取窗口键

        Args:
            ts_str: 时间戳字符串
            window_size: 窗口大小标识

        Returns:
            窗口键字符串（如 '2024-01'）
        """
        # 尝试解析时间戳
        for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y-%m-%d %H:%M:%S', '%Y/%m/%d %H:%M:%S', '%Y-%m']:
            try:
                dt = datetime.strptime(ts_str, fmt)
                if window_size == 'D':
                    return dt.strftime('%Y-%m-%d')
                elif window_size == 'W':
                    # 按ISO周
                    return dt.strftime('%Y-W%W')
                elif window_size == 'M':
                    return dt.strftime('%Y-%m')
                elif window_size == 'Q':
                    quarter = (dt.month - 1) // 3 + 1
                    return f"{dt.year}-Q{quarter}"
                else:
                    return ts_str
            except ValueError:
                continue

        return None

    def _compute_std(self, values: List[float]) -> float:
        """计算标准差"""
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
        return variance ** 0.5

    def iter_all(self) -> Generator[Dict[str, Any], None, None]:
        """
        遍历所有数据（不移动游标）

        Yields:
            记录Dict
        """
        for row in self._data:
            yield row

    def get_departments(self) -> List[str]:
        """获取所有科室列表"""
        depts = set()
        for row in self._data:
            dept = row.get(self.department_col)
            if dept:
                depts.add(dept)
        return sorted(list(depts))

    def get_indicators(self) -> List[str]:
        """获取所有指标列表"""
        inds = set()
        for row in self._data:
            ind = row.get(self.indicator_col)
            if ind:
                inds.add(ind)
        return sorted(list(inds))


if __name__ == '__main__':
    # 演示用法
    import sys
    import os

    # 尝试使用示例数据
    sample_path = os.path.join(os.path.dirname(__file__), 'data', 'sample_indicators.csv')

    if os.path.exists(sample_path):
        print("=== 流式模拟器演示 ===")
        print(f"数据文件: {sample_path}")
        print()

        sim = DataStreamSimulator(sample_path)
        print(f"总记录数: {sim.total_records}")
        print(f"可用科室: {sim.get_departments()}")
        print(f"可用指标: {sim.get_indicators()}")
        print(f"可用分组: {sim.get_available_groups()}")
        print()

        # 演示next_tick
        print("阶段1: next_tick 流式输出（前5条）")
        sim.reset()
        for i in range(5):
            record = sim.next_tick()
            if record:
                print(f"  [{i+1}] {record.get('department')}/{record.get('indicator_name')}: {record.get('value')}")

        print()

        # 演示按组输出
        print("阶段2: 按组输出（内科/平均住院日）")
        dept, ind = '内科', '平均住院日'
        records = sim.get_group_records(dept, ind)
        print(f"  {dept}/{ind} 共有 {len(records)} 条记录")
        for i, rec in enumerate(records[:3]):
            print(f"    [{i+1}] {rec.get('timestamp')}: {rec.get('value')}")

        print()

        # 演示窗口统计
        print("阶段3: 月度窗口统计")
        stats = sim.get_window_stats('M')
        for window, stat in list(stats.items())[:3]:
            print(f"  {window}: mean={stat['mean']:.2f}, std={stat['std']:.2f}, n={stat['count']}")

    else:
        print(f"示例数据不存在: {sample_path}")
        print("请先运行其他模块生成示例数据")