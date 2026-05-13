"""
CSV导入器
支持字段名标准化和多Sheet导入
"""
import pandas as pd
from pathlib import Path
from typing import List, Dict, Optional, Union
from datetime import datetime

from data_models import IndicatorRecord


class CsvImporter:
    """CSV/XLSX 导入器，支持字段名标准化"""

    # 标准字段名映射（兼容不同HIS导出格式）
    FIELD_MAPPINGS = {
        # 科室相关
        '科室': 'department',
        '科室名称': 'department',
        'department': 'department',
        'dept': 'department',
        'dept_name': 'department',
        # 指标名相关
        '指标': 'indicator_name',
        '指标名称': 'indicator_name',
        'indicator': 'indicator_name',
        'indicator_name': 'indicator_name',
        '指标名': 'indicator_name',
        '项目': 'indicator_name',
        '项目名称': 'indicator_name',
        # 值相关
        '值': 'value',
        '数值': 'value',
        'value': 'value',
        'val': 'value',
        '指标值': 'value',
        # 时间相关
        '时间': 'timestamp',
        '日期': 'timestamp',
        'timestamp': 'timestamp',
        '时间戳': 'timestamp',
        '记录时间': 'timestamp',
        '统计日期': 'timestamp',
        '上报日期': 'timestamp',
        # 单位
        '单位': 'unit',
        'unit': 'unit',
        # 分类
        '分类': 'category',
        'category': 'category',
        '指标分类': 'category',
        # 来源
        '来源': 'source',
        'source': 'source',
        '数据来源': 'source',
    }

    # 时间格式列表
    TIME_FORMATS = [
        '%Y-%m-%d',
        '%Y-%m-%d %H:%M:%S',
        '%Y/%m/%d',
        '%Y/%m/%d %H:%M:%S',
        '%Y%m%d',
        '%Y-%m',
        '%m/%d/%Y',
    ]

    def __init__(self):
        """初始化导入器"""
        self.last_import_df: Optional[pd.DataFrame] = None
        self.field_mapping_used: Dict[str, str] = {}

    def _normalize_field_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """标准化字段名"""
        normalized_cols = {}
        self.field_mapping_used = {}

        for col in df.columns:
            col_lower = col.strip().lower()
            if col_lower in self.FIELD_MAPPINGS:
                normalized_cols[col] = self.FIELD_MAPPINGS[col_lower]
                self.field_mapping_used[col] = self.FIELD_MAPPINGS[col_lower]
            elif col_lower.replace(' ', '') in self.FIELD_MAPPINGS:
                normalized_cols[col] = self.FIELD_MAPPINGS[col_lower.replace(' ', '')]
                self.field_mapping_used[col] = self.FIELD_MAPPINGS[col_lower.replace(' ', '')]
            else:
                # 尝试模糊匹配
                for key, value in self.FIELD_MAPPINGS.items():
                    if key in col_lower or col_lower in key:
                        normalized_cols[col] = value
                        self.field_mapping_used[col] = value
                        break

        df = df.rename(columns=normalized_cols)
        return df

    def _parse_timestamp(self, value: Union[str, datetime]) -> datetime:
        """解析时间戳"""
        if isinstance(value, datetime):
            return value

        if pd.isna(value):
            return datetime.now()

        value_str = str(value).strip()

        for fmt in self.TIME_FORMATS:
            try:
                return datetime.strptime(value_str, fmt)
            except ValueError:
                continue

        # 默认值
        return datetime.now()

    def _parse_value(self, value: Union[float, int, str]) -> float:
        """解析指标值"""
        if pd.isna(value):
            raise ValueError("指标值不能为空")

        try:
            return float(value)
        except (ValueError, TypeError):
            raise ValueError(f"无法将值转换为浮点数: {value}")

    def import_csv(self, file_path: str, **kwargs) -> List[IndicatorRecord]:
        """
        导入CSV文件

        Args:
            file_path: CSV文件路径
            **kwargs: 额外参数传给 pandas.read_csv

        Returns:
            IndicatorRecord 列表
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # 读取CSV
        df = pd.read_csv(file_path, **kwargs)

        # 标准化字段名
        df = self._normalize_field_names(df)

        # 检查必需字段
        required_fields = ['department', 'indicator_name', 'value', 'timestamp']
        missing_fields = [f for f in required_fields if f not in df.columns]
        if missing_fields:
            raise ValueError(f"缺少必需字段: {missing_fields}, 当前字段: {list(df.columns)}")

        # 转换记录
        records = []
        for _, row in df.iterrows():
            try:
                record = IndicatorRecord(
                    department=str(row['department']).strip(),
                    indicator_name=str(row['indicator_name']).strip(),
                    value=self._parse_value(row['value']),
                    timestamp=self._parse_timestamp(row['timestamp']),
                    unit=row.get('unit'),
                    category=row.get('category'),
                    source=row.get('source'),
                    notes=row.get('notes'),
                )
                records.append(record)
            except Exception as e:
                # 跳过无效记录，但记录警告
                import warnings
                warnings.warn(f"跳过无效记录 (行 {_ + 1}): {e}")

        self.last_import_df = df
        return records

    def import_excel(self, file_path: str, sheet_name: Union[str, int, List] = None, **kwargs) -> Dict[str, List[IndicatorRecord]]:
        """
        导入Excel文件（支持多Sheet）

        Args:
            file_path: Excel文件路径
            sheet_name: Sheet名称或索引，None表示全部Sheet
            **kwargs: 额外参数

        Returns:
            dict: {sheet_name: [IndicatorRecord]} 或 {'default': [IndicatorRecord]}
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        if sheet_name is None:
            # 读取所有Sheet
            excel_file = pd.ExcelFile(file_path)
            sheets = excel_file.sheet_names
        elif isinstance(sheet_name, list):
            sheets = sheet_name
        else:
            sheets = [sheet_name]

        result = {}
        for sheet in sheets:
            try:
                df = pd.read_excel(file_path, sheet_name=sheet, **kwargs)
                df = self._normalize_field_names(df)

                required_fields = ['department', 'indicator_name', 'value', 'timestamp']
                missing_fields = [f for f in required_fields if f not in df.columns]
                if missing_fields:
                    # 这个Sheet可能不包含完整数据，跳过
                    continue

                records = []
                for _, row in df.iterrows():
                    try:
                        record = IndicatorRecord(
                            department=str(row['department']).strip(),
                            indicator_name=str(row['indicator_name']).strip(),
                            value=self._parse_value(row['value']),
                            timestamp=self._parse_timestamp(row['timestamp']),
                            unit=row.get('unit'),
                            category=row.get('category'),
                            source=row.get('source'),
                            notes=row.get('notes'),
                        )
                        records.append(record)
                    except Exception:
                        continue

                result[sheet] = records
            except Exception as e:
                import warnings
                warnings.warn(f"读取Sheet '{sheet}' 失败: {e}")

        if len(result) == 1:
            return {'default': list(result.values())[0]}

        return result

    def get_import_stats(self) -> Dict:
        """获取上次导入的统计信息"""
        if self.last_import_df is None:
            return {}

        return {
            'total_rows': len(self.last_import_df),
            'columns': list(self.last_import_df.columns),
            'field_mapping': self.field_mapping_used,
        }