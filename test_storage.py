"""
测试SQLite存储模块
"""

import os
import sys
import tempfile
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from storage import Storage, AlertRecord


class TestStorage:
    """测试Storage类"""

    @pytest.fixture
    def temp_db(self):
        """创建临时数据库"""
        temp_dir = tempfile.mkdtemp()
        db_path = os.path.join(temp_dir, "test_spc.db")
        yield db_path
        shutil.rmtree(temp_dir)

    @pytest.fixture
    def storage(self, temp_db):
        """创建Storage实例"""
        return Storage(temp_db)

    def test_init_creates_database(self, temp_db):
        """测试初始化创建数据库（sqlite3.connect在第一次连接时创建文件）"""
        # 先验证目录存在
        assert os.path.exists(os.path.dirname(temp_db))
        # Storage初始化时会调用_init_db()，其中_get_connection()会创建数据库文件
        storage = Storage(temp_db)
        # 触发连接（初始化时会创建表）
        storage._init_db()
        # 验证数据库文件已创建
        assert os.path.exists(temp_db)

    def test_init_creates_tables(self, storage):
        """测试初始化创建表"""
        import sqlite3
        conn = sqlite3.connect(storage.db_path)
        cursor = conn.cursor()

        # 检查spc_states表
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='spc_states'
        """)
        assert cursor.fetchone() is not None

        # 检查alerts表
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='alerts'
        """)
        assert cursor.fetchone() is not None

        conn.close()

    def test_save_and_load_state(self, storage):
        """测试保存和加载状态"""
        key = "内科_平均住院日"
        value = {
            "ewma_value": 5.2,
            "z_score": 1.5,
            "mode": "ewma",
            "lambda": 0.3
        }

        # 保存状态
        result = storage.save_state(key, value, department="内科", indicator="平均住院日")
        assert result is True

        # 加载状态
        loaded = storage.load_state(key)
        assert loaded is not None
        assert loaded["ewma_value"] == 5.2
        assert loaded["z_score"] == 1.5
        assert loaded["mode"] == "ewma"

    def test_load_nonexistent_state(self, storage):
        """测试加载不存在的状态"""
        result = storage.load_state("nonexistent_key")
        assert result is None

    def test_save_state_overwrites(self, storage):
        """测试保存状态覆盖旧值"""
        key = "test_key"

        storage.save_state(key, {"value": 1})
        storage.save_state(key, {"value": 2})

        loaded = storage.load_state(key)
        assert loaded["value"] == 2

    def test_delete_state(self, storage):
        """测试删除状态"""
        key = "内科_平均住院日"
        storage.save_state(key, {"ewma_value": 5.2})

        # 删除前存在
        assert storage.load_state(key) is not None

        # 删除
        result = storage.delete_state(key)
        assert result is True

        # 删除后不存在
        assert storage.load_state(key) is None

    def test_list_states(self, storage):
        """测试列出所有状态"""
        # 保存多个状态
        storage.save_state("内科_平均住院日", {"value": 1}, department="内科", indicator="平均住院日")
        storage.save_state("外科_手术量", {"value": 2}, department="外科", indicator="手术量")
        storage.save_state("内科_死亡率", {"value": 3}, department="内科", indicator="死亡率")

        # 列出全部
        states = storage.list_states()
        assert len(states) == 3

        # 按科室过滤
        states = storage.list_states(department="内科")
        assert len(states) == 2

        # 按指标过滤
        states = storage.list_states(indicator="平均住院日")
        assert len(states) == 1

    def test_save_alert(self, storage):
        """测试保存告警"""
        alert_id = storage.save_alert(
            department="内科",
            indicator="平均住院日",
            alert_time=datetime.now().isoformat(),
            severity="WARNING",
            triggered_rules=["WER Rule 2", "WER Rule 4"],
            spc_value=6.5,
            z_score=2.1
        )

        assert alert_id is not None
        assert isinstance(alert_id, int)

    def test_query_alerts_no_filter(self, storage):
        """测试查询告警（无过滤条件）"""
        # 保存多条告警
        now = datetime.now()
        for i in range(5):
            storage.save_alert(
                department="内科",
                indicator="平均住院日",
                alert_time=(now - timedelta(hours=i)).isoformat(),
                severity="WARNING" if i % 2 == 0 else "INFO",
                triggered_rules=[f"Rule {i}"]
            )

        alerts = storage.query_alerts()
        assert len(alerts) == 5

    def test_query_alerts_by_department(self, storage):
        """测试按科室查询告警"""
        now = datetime.now()
        storage.save_alert("内科", "平均住院日", now.isoformat(), "WARNING", ["Rule 1"])
        storage.save_alert("外科", "手术量", now.isoformat(), "INFO", ["Rule 2"])

        alerts = storage.query_alerts(department="内科")
        assert len(alerts) == 1
        assert alerts[0].department == "内科"

    def test_query_alerts_by_severity(self, storage):
        """测试按告警级别查询"""
        now = datetime.now()
        storage.save_alert("内科", "平均住院日", now.isoformat(), "INFO", ["Rule 1"])
        storage.save_alert("内科", "死亡率", now.isoformat(), "CRITICAL", ["Rule 2"])

        alerts = storage.query_alerts(severity="CRITICAL")
        assert len(alerts) == 1
        assert alerts[0].severity == "CRITICAL"

    def test_query_alerts_time_range(self, storage):
        """测试按时间范围查询告警"""
        now = datetime.now()
        storage.save_alert("内科", "平均住院日", now.isoformat(), "WARNING", ["Rule 1"])

        yesterday = now - timedelta(days=2)
        storage.save_alert("内科", "死亡率", yesterday.isoformat(), "INFO", ["Rule 2"])

        # 查询最近24小时
        alerts = storage.query_alerts(
            start_time=(now - timedelta(hours=24)).isoformat()
        )
        assert len(alerts) == 1

    def test_query_alerts_limit(self, storage):
        """测试告警查询限制"""
        now = datetime.now()
        for i in range(10):
            storage.save_alert(
                "内科", "平均住院日", now.isoformat(),
                "INFO", [f"Rule {i}"]
            )

        alerts = storage.query_alerts(limit=5)
        assert len(alerts) == 5

    def test_get_alert_statistics(self, storage):
        """测试获取告警统计"""
        now = datetime.now()
        for i in range(5):
            severity = ["INFO", "WARNING", "CRITICAL"][i % 3]
            storage.save_alert(
                "内科", "平均住院日", now.isoformat(),
                severity, ["Rule 1"]
            )

        stats = storage.get_alert_statistics(department="内科", indicator="平均住院日")
        assert stats["total"] == 5
        assert stats["by_severity"]["INFO"] == 2
        assert stats["by_severity"]["WARNING"] == 2
        assert stats["by_severity"]["CRITICAL"] == 1

    def test_clear_old_alerts(self, storage):
        """测试清除旧告警"""
        now = datetime.now()

        # 保存近期告警
        storage.save_alert(
            "内科", "平均住院日", now.isoformat(),
            "WARNING", ["Rule 1"]
        )

        # 保存旧告警（100天前）
        old_time = now - timedelta(days=100)
        storage.save_alert(
            "内科", "死亡率", old_time.isoformat(),
            "INFO", ["Rule 2"]
        )

        # 清除90天前的告警
        deleted = storage.clear_old_alerts(days=90)
        assert deleted == 1

        # 近期告警应保留
        alerts = storage.query_alerts(department="内科")
        assert len(alerts) == 1

    def test_clear_old_states(self, storage):
        """测试清除旧状态"""
        now = datetime.now()

        # 保存近期状态
        storage.save_state("key1", {"value": 1})

        # 保存旧状态（100天前）- 手动插入
        import sqlite3
        conn = sqlite3.connect(storage.db_path)
        cursor = conn.cursor()
        old_time = (now - timedelta(days=100)).isoformat()
        cursor.execute("""
            INSERT INTO spc_states (key, value, timestamp)
            VALUES (?, ?, ?)
        """, ("old_key", '{"value": 2}', old_time))
        conn.commit()
        conn.close()

        # 清除30天前的状态
        deleted = storage.clear_old_states(days=30)
        assert deleted == 1

        # 旧状态应被删除
        assert storage.load_state("old_key") is None

        # 新状态应保留
        assert storage.load_state("key1") is not None

    def test_alert_record_dataclass(self, storage):
        """测试AlertRecord数据类"""
        alert_id = storage.save_alert(
            department="内科",
            indicator="平均住院日",
            alert_time=datetime.now().isoformat(),
            severity="WARNING",
            triggered_rules=["Rule 1", "Rule 2"],
            spc_value=5.5,
            z_score=1.8
        )

        alerts = storage.query_alerts()
        assert len(alerts) == 1

        alert = alerts[0]
        assert isinstance(alert, AlertRecord)
        assert alert.department == "内科"
        assert alert.indicator == "平均住院日"
        assert alert.severity == "WARNING"
        assert "Rule 1" in alert.triggered_rules
        assert alert.spc_value == 5.5
        assert alert.z_score == 1.8


class TestStorageEdgeCases:
    """边界情况测试"""

    @pytest.fixture
    def temp_db(self):
        temp_dir = tempfile.mkdtemp()
        db_path = os.path.join(temp_dir, "edge_case.db")
        yield db_path
        shutil.rmtree(temp_dir)

    @pytest.fixture
    def storage(self, temp_db):
        return Storage(temp_db)

    def test_save_state_with_special_characters(self, storage):
        """测试保存包含特殊字符的状态"""
        key = "测试_科室_指标"
        value = {
            "name": "特殊字符: <>\"'&",
            "chinese": "中文测试"
        }
        result = storage.save_state(key, value)
        assert result is True

        loaded = storage.load_state(key)
        assert loaded["name"] == "特殊字符: <>\"'&"
        assert loaded["chinese"] == "中文测试"

    def test_empty_department_indicator(self, storage):
        """测试空科室和指标名"""
        storage.save_alert(
            department="",
            indicator="",
            alert_time=datetime.now().isoformat(),
            severity="INFO",
            triggered_rules=[]
        )
        alerts = storage.query_alerts()
        assert len(alerts) == 1
        assert alerts[0].department == ""

    def test_concurrent_access(self, storage):
        """测试并发访问（简单测试）"""
        import threading

        results = []

        def save_state(thread_id):
            for i in range(10):
                key = f"thread_{thread_id}_key_{i}"
                storage.save_state(key, {"thread": thread_id, "value": i})
                results.append(storage.load_state(key))

        threads = [threading.Thread(target=save_state, args=(i,)) for i in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(results) == 30


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
