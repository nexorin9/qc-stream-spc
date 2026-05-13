"""
质控指标数据模型
定义 IndicatorRecord 等数据结构
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any


@dataclass
class IndicatorRecord:
    """单条质控指标记录"""
    department: str           # 科室名称
    indicator_name: str       # 指标名称
    value: float             # 指标值
    timestamp: datetime       # 记录时间

    # 可选字段
    unit: Optional[str] = None            # 单位（如：天、%、元）
    category: Optional[str] = None         # 指标分类（如：效率、质量、安全）
    source: Optional[str] = None          # 数据来源（如：HIS、LIS、PACS）
    notes: Optional[str] = None          # 备注

    # 元数据
    extra: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        """数据类型校验"""
        if not isinstance(self.department, str) or not self.department.strip():
            raise ValueError("department 不能为空")
        if not isinstance(self.indicator_name, str) or not self.indicator_name.strip():
            raise ValueError("indicator_name 不能为空")
        if not isinstance(self.value, (int, float)):
            raise ValueError("value 必须是数值类型")

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式，便于序列化和导出"""
        result = {
            'department': self.department,
            'indicator_name': self.indicator_name,
            'value': self.value,
            'timestamp': self.timestamp.isoformat() if isinstance(self.timestamp, datetime) else str(self.timestamp),
            'unit': self.unit,
            'category': self.category,
            'source': self.source,
            'notes': self.notes,
        }
        result.update(self.extra)
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'IndicatorRecord':
        """从字典创建 IndicatorRecord"""
        timestamp = data.get('timestamp')
        if isinstance(timestamp, str):
            # 尝试多种时间格式
            for fmt in ['%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%Y/%m/%d', '%Y/%m/%d %H:%M:%S']:
                try:
                    timestamp = datetime.strptime(timestamp, fmt)
                    break
                except ValueError:
                    continue
            if isinstance(timestamp, str):
                timestamp = datetime.now()

        return cls(
            department=str(data.get('department', '')),
            indicator_name=str(data.get('indicator_name', '')),
            value=float(data.get('value', 0)),
            timestamp=timestamp,
            unit=data.get('unit'),
            category=data.get('category'),
            source=data.get('source'),
            notes=data.get('notes'),
            extra={k: v for k, v in data.items()
                   if k not in ['department', 'indicator_name', 'value', 'timestamp',
                               'unit', 'category', 'source', 'notes']}
        )


@dataclass
class SPCState:
    """SPC引擎状态快照（用于序列化/反序列化）"""
    department: str
    indicator_name: str
    mode: str  # 'ewma' or 'cusum'

    # EWMA 状态
    ewma_value: Optional[float] = None
    ewma_z_score: Optional[float] = None

    # CUSUM 状态
    cusum_plus: Optional[float] = None
    cusum_minus: Optional[float] = None

    # 告警状态
    is_breach: bool = False
    triggered_rules: list = field(default_factory=list)

    # 统计信息
    observation_count: int = 0
    last_update: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'department': self.department,
            'indicator_name': self.indicator_name,
            'mode': self.mode,
            'ewma_value': self.ewma_value,
            'ewma_z_score': self.ewma_z_score,
            'cusum_plus': self.cusum_plus,
            'cusum_minus': self.cusum_minus,
            'is_breach': self.is_breach,
            'triggered_rules': self.triggered_rules,
            'observation_count': self.observation_count,
            'last_update': self.last_update.isoformat() if self.last_update else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SPCState':
        last_update = data.get('last_update')
        if last_update and isinstance(last_update, str):
            try:
                last_update = datetime.fromisoformat(last_update)
            except ValueError:
                last_update = None

        return cls(
            department=data['department'],
            indicator_name=data['indicator_name'],
            mode=data['mode'],
            ewma_value=data.get('ewma_value'),
            ewma_z_score=data.get('ewma_z_score'),
            cusum_plus=data.get('cusum_plus'),
            cusum_minus=data.get('cusum_minus'),
            is_breach=data.get('is_breach', False),
            triggered_rules=data.get('triggered_rules', []),
            observation_count=data.get('observation_count', 0),
            last_update=last_update,
        )


@dataclass
class AlertRecord:
    """告警记录"""
    department: str
    indicator_name: str
    alert_time: datetime
    severity: str  # 'INFO', 'WARNING', 'CRITICAL'
    triggered_rules: list
    message: str
    value: Optional[float] = None
    ewma_value: Optional[float] = None
    cusum_plus: Optional[float] = None
    cusum_minus: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'department': self.department,
            'indicator_name': self.indicator_name,
            'alert_time': self.alert_time.isoformat() if isinstance(self.alert_time, datetime) else str(self.alert_time),
            'severity': self.severity,
            'triggered_rules': self.triggered_rules,
            'message': self.message,
            'value': self.value,
            'ewma_value': self.ewma_value,
            'cusum_plus': self.cusum_plus,
            'cusum_minus': self.cusum_minus,
        }