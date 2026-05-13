"""
SQLite Storage Module for SPC State and Alert Persistence
实现SPC状态和告警历史的持久化存储，支持断点续传和历史查询
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass


@dataclass
class AlertRecord:
    """告警记录数据类"""
    id: Optional[int]
    department: str
    indicator: str
    alert_time: str
    severity: str  # INFO, WARNING, CRITICAL
    triggered_rules: str  # JSON string of triggered rules
    spc_value: Optional[float] = None
    z_score: Optional[float] = None


class Storage:
    """
    SQLite存储模块

    功能：
    - 持久化SPC状态，支持CLI断点续传
    - 存储告警历史，支持时间范围和科室过滤查询
    """

    def __init__(self, db_path: str = "data/spc_state.db"):
        """
        初始化存储模块

        Args:
            db_path: 数据库文件路径
        """
        self.db_path = db_path
        self._ensure_db_dir()
        self._init_db()

    def _ensure_db_dir(self):
        """确保数据库目录存在"""
        db_dir = Path(self.db_path).parent
        db_dir.mkdir(parents=True, exist_ok=True)

    def _get_connection(self) -> sqlite3.Connection:
        """获取数据库连接"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """初始化数据库表结构"""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # SPC状态表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS spc_states (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    department TEXT,
                    indicator TEXT
                )
            """)

            # 告警历史表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    department TEXT NOT NULL,
                    indicator TEXT NOT NULL,
                    alert_time TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    triggered_rules TEXT,
                    spc_value REAL,
                    z_score REAL
                )
            """)

            # 创建索引加速查询
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_alerts_department_indicator
                ON alerts(department, indicator)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_alerts_alert_time
                ON alerts(alert_time)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_spc_states_key
                ON spc_states(key)
            """)

            conn.commit()

    def save_state(self, key: str, value: Dict[str, Any], timestamp: Optional[str] = None,
                   department: Optional[str] = None, indicator: Optional[str] = None) -> bool:
        """
        保存SPC状态

        Args:
            key: 状态键（如 "department_indicator" 格式）
            value: 状态值（字典，会序列化为JSON）
            timestamp: 时间戳（默认为当前时间）
            department: 科室名称
            indicator: 指标名称

        Returns:
            是否保存成功
        """
        if timestamp is None:
            timestamp = datetime.now().isoformat()

        value_json = json.dumps(value, ensure_ascii=False)

        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT OR REPLACE INTO spc_states (key, value, timestamp, department, indicator)
                    VALUES (?, ?, ?, ?, ?)
                """, (key, value_json, timestamp, department, indicator))
                conn.commit()
            return True
        except Exception as e:
            print(f"保存状态失败: {e}")
            return False

    def load_state(self, key: str) -> Optional[Dict[str, Any]]:
        """
        加载SPC状态

        Args:
            key: 状态键

        Returns:
            状态值（字典），如果不存在则返回None
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT value, timestamp FROM spc_states WHERE key = ?
                """, (key,))
                row = cursor.fetchone()

                if row:
                    return json.loads(row["value"])
                return None
        except Exception as e:
            print(f"加载状态失败: {e}")
            return None

    def delete_state(self, key: str) -> bool:
        """
        删除SPC状态

        Args:
            key: 状态键

        Returns:
            是否删除成功
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM spc_states WHERE key = ?", (key,))
                conn.commit()
            return True
        except Exception as e:
            print(f"删除状态失败: {e}")
            return False

    def list_states(self, department: Optional[str] = None,
                    indicator: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        列出所有SPC状态

        Args:
            department: 可选，按科室过滤
            indicator: 可选，按指标过滤

        Returns:
            状态列表
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                query = "SELECT key, value, timestamp, department, indicator FROM spc_states"
                params = []
                conditions = []

                if department:
                    conditions.append("department = ?")
                    params.append(department)
                if indicator:
                    conditions.append("indicator = ?")
                    params.append(indicator)

                if conditions:
                    query += " WHERE " + " AND ".join(conditions)

                cursor.execute(query, params)
                rows = cursor.fetchall()

                return [
                    {
                        "key": row["key"],
                        "value": json.loads(row["value"]),
                        "timestamp": row["timestamp"],
                        "department": row["department"],
                        "indicator": row["indicator"]
                    }
                    for row in rows
                ]
        except Exception as e:
            print(f"列出状态失败: {e}")
            return []

    def save_alert(self, department: str, indicator: str, alert_time: str,
                   severity: str, triggered_rules: List[str],
                   spc_value: Optional[float] = None,
                   z_score: Optional[float] = None) -> Optional[int]:
        """
        保存告警记录

        Args:
            department: 科室名称
            indicator: 指标名称
            alert_time: 告警时间（ISO格式字符串）
            severity: 告警级别（INFO, WARNING, CRITICAL）
            triggered_rules: 触发的规则列表
            spc_value: SPC统计量值
            z_score: Z分数（EWMA模式）

        Returns:
            插入记录的ID，失败返回None
        """
        triggered_rules_json = json.dumps(triggered_rules, ensure_ascii=False)

        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO alerts (department, indicator, alert_time, severity, triggered_rules, spc_value, z_score)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (department, indicator, alert_time, severity, triggered_rules_json, spc_value, z_score))
                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            print(f"保存告警失败: {e}")
            return None

    def query_alerts(self, start_time: Optional[str] = None,
                     end_time: Optional[str] = None,
                     department: Optional[str] = None,
                     indicator: Optional[str] = None,
                     severity: Optional[str] = None,
                     limit: int = 100) -> List[AlertRecord]:
        """
        查询告警历史

        Args:
            start_time: 开始时间（ISO格式）
            end_time: 结束时间（ISO格式）
            department: 科室名称过滤
            indicator: 指标名称过滤
            severity: 告警级别过滤
            limit: 返回记录数量限制

        Returns:
            告警记录列表
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                query = "SELECT * FROM alerts WHERE 1=1"
                params = []

                if start_time:
                    query += " AND alert_time >= ?"
                    params.append(start_time)
                if end_time:
                    query += " AND alert_time <= ?"
                    params.append(end_time)
                if department:
                    query += " AND department = ?"
                    params.append(department)
                if indicator:
                    query += " AND indicator = ?"
                    params.append(indicator)
                if severity:
                    query += " AND severity = ?"
                    params.append(severity)

                query += f" ORDER BY alert_time DESC LIMIT {limit}"

                cursor.execute(query, params)
                rows = cursor.fetchall()

                return [
                    AlertRecord(
                        id=row["id"],
                        department=row["department"],
                        indicator=row["indicator"],
                        alert_time=row["alert_time"],
                        severity=row["severity"],
                        triggered_rules=row["triggered_rules"],
                        spc_value=row["spc_value"],
                        z_score=row["z_score"]
                    )
                    for row in rows
                ]
        except Exception as e:
            print(f"查询告警失败: {e}")
            return []

    def get_alert_statistics(self, department: Optional[str] = None,
                             indicator: Optional[str] = None) -> Dict[str, Any]:
        """
        获取告警统计信息

        Args:
            department: 科室名称过滤
            indicator: 指标名称过滤

        Returns:
            统计信息字典
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                base_where = ""
                params = []
                if department:
                    base_where = " WHERE department = ?"
                    params = [department]
                if indicator:
                    if base_where:
                        base_where += " AND indicator = ?"
                    else:
                        base_where = " WHERE indicator = ?"
                    params.append(indicator)

                # 总告警数
                cursor.execute(f"SELECT COUNT(*) as total FROM alerts{base_where}", params)
                total = cursor.fetchone()["total"]

                # 各级别告警数
                severity_stats = {}
                for sev in ["INFO", "WARNING", "CRITICAL"]:
                    cursor.execute(
                        f"SELECT COUNT(*) as count FROM alerts{base_where + ' AND severity = ?' if base_where else ' WHERE severity = ?'}",
                        params + [sev]
                    )
                    severity_stats[sev] = cursor.fetchone()["count"]

                # 最近24小时告警数
                last_24h_condition = "alert_time >= datetime('now', '-1 day')"
                if base_where:
                    last_24h_query = f"SELECT COUNT(*) as count FROM alerts{base_where} AND {last_24h_condition}"
                else:
                    last_24h_query = f"SELECT COUNT(*) as count FROM alerts WHERE {last_24h_condition}"
                cursor.execute(last_24h_query, params)
                last_24h = cursor.fetchone()["count"]

                return {
                    "total": total,
                    "by_severity": severity_stats,
                    "last_24h": last_24h
                }
        except Exception as e:
            print(f"获取统计信息失败: {e}")
            return {"total": 0, "by_severity": {}, "last_24h": 0}

    def clear_old_alerts(self, days: int = 90) -> int:
        """
        清除旧告警记录

        Args:
            days: 保留最近多少天的记录

        Returns:
            删除的记录数
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    DELETE FROM alerts
                    WHERE alert_time < datetime('now', ?)
                """, (f"-{days} days",))
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            print(f"清除旧告警失败: {e}")
            return 0

    def clear_old_states(self, days: int = 30) -> int:
        """
        清除旧状态记录

        Args:
            days: 保留最近多少天的记录

        Returns:
            删除的记录数
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    DELETE FROM spc_states
                    WHERE timestamp < datetime('now', ?)
                """, (f"-{days} days",))
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            print(f"清除旧状态失败: {e}")
            return 0

    def close(self):
        """关闭数据库连接（此方法保留以兼容旧代码）"""
        pass  # sqlite3.Connection 自动管理连接
