"""
CSV导入器单元测试
"""
import sys
import os
from pathlib import Path
from datetime import datetime

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from csv_importer import CsvImporter
from data_models import IndicatorRecord


def test_basic_csv_import():
    """测试基本CSV导入"""
    importer = CsvImporter()
    csv_path = Path(__file__).parent.parent / "data" / "sample_indicators.csv"

    records = importer.import_csv(str(csv_path))

    assert len(records) > 0, "应该能导入数据"
    assert all(isinstance(r, IndicatorRecord) for r in records), "所有记录应该是 IndicatorRecord"

    # 检查第一条记录
    first = records[0]
    assert first.department, "科室不能为空"
    assert first.indicator_name, "指标名不能为空"
    assert isinstance(first.value, (int, float)), "值应该是数值"
    assert isinstance(first.timestamp, datetime), "时间戳应该是 datetime"

    print(f"✓ 基本导入测试通过: {len(records)} 条记录")


def test_field_mapping():
    """测试字段名映射（模拟不同HIS格式）"""
    importer = CsvImporter()

    # 创建测试数据（带不同字段名）
    test_csv = """科室名称,指标,数值,统计日期
内科,平均住院日,5.5,2025-01-01
外科,平均住院日,8.0,2025-01-01
"""

    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        f.write(test_csv)
        temp_path = f.name

    try:
        records = importer.import_csv(temp_path)

        assert len(records) == 2, "应该导入2条记录"
        assert records[0].department == "内科", "科室名称应正确映射"
        assert records[0].indicator_name == "平均住院日", "指标应正确映射"
        assert records[0].value == 5.5, "数值应正确映射"

        print("✓ 字段映射测试通过")
    finally:
        os.unlink(temp_path)


def test_missing_value_handling():
    """测试缺失值处理"""
    importer = CsvImporter()

    # 测试缺失值跳过
    test_csv = """department,indicator_name,value,timestamp
内科,平均住院日,5.5,2025-01-01
外科,平均住院日,,2025-01-01
儿科,平均住院日,4.8,2025-01-01
"""

    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        f.write(test_csv)
        temp_path = f.name

    try:
        records = importer.import_csv(temp_path)

        # 应该跳过缺失值的记录，保留2条
        assert len(records) == 2, "缺失值的记录应该被跳过"
        assert records[0].department == "内科"
        assert records[1].department == "儿科"

        print("✓ 缺失值处理测试通过")
    finally:
        os.unlink(temp_path)


def test_time_formats():
    """测试多种时间格式"""
    importer = CsvImporter()

    test_csv = """department,indicator_name,value,timestamp
内科,平均住院日,5.5,2025-01-01
外科,平均住院日,8.0,2025/02/01
儿科,平均住院日,4.8,20250201
"""

    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        f.write(test_csv)
        temp_path = f.name

    try:
        records = importer.import_csv(temp_path)
        assert len(records) == 3, "应该导入3条记录"

        # 检查时间戳都已解析
        for r in records:
            assert isinstance(r.timestamp, datetime), f"时间戳应该是 datetime: {r.timestamp}"

        print("✓ 时间格式解析测试通过")
    finally:
        os.unlink(temp_path)


def test_import_stats():
    """测试导入统计信息"""
    importer = CsvImporter()
    csv_path = Path(__file__).parent.parent / "data" / "sample_indicators.csv"

    records = importer.import_csv(str(csv_path))
    stats = importer.get_import_stats()

    assert stats['total_rows'] == len(records), "统计行数应该一致"
    assert 'field_mapping' in stats, "应该有字段映射信息"

    print(f"✓ 导入统计测试通过: {stats}")


if __name__ == "__main__":
    test_basic_csv_import()
    test_field_mapping()
    test_missing_value_handling()
    test_time_formats()
    test_import_stats()
    print("\n=== 所有测试通过 ===")