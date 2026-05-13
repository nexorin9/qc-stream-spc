"""
param_tuner.py 测试
测试SPC参数自动调优模块
"""
import os
import sys
import json
import tempfile
from datetime import datetime, timedelta
from collections import defaultdict

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from param_tuner import ParamTuner, TuningResult, TuneResult
from data_models import IndicatorRecord


def create_test_csv(tmp_path: str, has_breach: bool = True) -> str:
    """创建测试用CSV文件"""
    csv_path = os.path.join(tmp_path, 'test_data.csv')

    # 12个月数据，1个科室，1个指标
    start_date = datetime(2025, 1, 1)

    with open(csv_path, 'w', encoding='utf-8') as f:
        f.write('department,indicator,value,timestamp\n')

        for i in range(12):
            date_str = (start_date + timedelta(days=i * 30)).strftime('%Y-%m-%d')

            if has_breach and i >= 8:
                # 最后几个月有异常（均值漂移）
                value = 120 + (i - 8) * 5  # 漂移越来越大
            else:
                value = 100 + (hash(str(i)) % 10 - 5) * 0.5

            f.write(f'内科,平均住院日,{value:.2f},{date_str}\n')

    return csv_path


def test_param_tuner_initialization():
    """测试ParamTuner初始化"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)

        tuner = ParamTuner(csv_path=csv_path, mode='ewma')

        assert tuner.mode == 'ewma'
        assert len(tuner.records) == 12
        assert len(tuner.grouped) == 1  # 1个科室×1个指标组合
        assert tuner.false_positive_weight == 2.0

        print("✓ ParamTuner初始化正常")


def test_ewma_lambda_range():
    """测试EWMA lambda参数范围"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)

        tuner = ParamTuner(csv_path=csv_path, mode='ewma')

        assert 0.05 in tuner._ewma_lambda_range
        assert 0.2 in tuner._ewma_lambda_range
        assert 0.5 in tuner._ewma_lambda_range
        assert len(tuner._ewma_lambda_range) == 8

        print("✓ EWMA lambda参数范围正常")


def test_cusum_param_range():
    """测试CUSUM参数范围"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)

        tuner = ParamTuner(csv_path=csv_path, mode='cusum')

        assert 0.25 in tuner._cusum_k_range
        assert 0.5 in tuner._cusum_k_range
        assert 4.0 in tuner._cusum_h_range
        assert 5.0 in tuner._cusum_h_range

        print("✓ CUSUM参数范围正常")


def test_tune_ewma_basic():
    """测试EWMA调优基础功能"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)

        tuner = ParamTuner(csv_path=csv_path, mode='ewma')

        # 执行调优
        result = tuner.tune_ewma()

        assert isinstance(result, TuneResult)
        assert result.mode == 'ewma'
        assert 'lambda_' in result.best_params
        assert 'l' in result.best_params
        assert result.best_score is not None
        assert len(result.all_results) == len(tuner._ewma_lambda_range) * len(tuner._ewma_l_range)
        assert result.tuning_time_seconds > 0

        print(f"✓ EWMA调优完成，最优lambda={result.best_params['lambda_']}, L={result.best_params['l']}")


def test_tune_cusum_basic():
    """测试CUSUM调优基础功能"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)

        tuner = ParamTuner(csv_path=csv_path, mode='cusum')

        # 执行调优
        result = tuner.tune_cusum()

        assert isinstance(result, TuneResult)
        assert result.mode == 'cusum'
        assert 'k' in result.best_params
        assert 'h' in result.best_params
        assert result.best_score is not None
        assert len(result.all_results) == len(tuner._cusum_k_range) * len(tuner._cusum_h_range)

        print(f"✓ CUSUM调优完成，最优k={result.best_params['k']}, h={result.best_params['h']}")


def test_tuning_result_scoring():
    """测试调优结果评分机制"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)

        tuner = ParamTuner(csv_path=csv_path, mode='ewma')
        result = tuner.tune_ewma()

        # 验证结果按score排序
        scores = [r.score for r in result.all_results]
        assert scores == sorted(scores, reverse=True)

        # 验证最优结果score最高
        assert result.all_results[0].score == result.best_score

        print("✓ 评分机制正常，结果已按score降序排列")


def test_false_positive_weight():
    """测试误报率权重配置"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)

        tuner = ParamTuner(csv_path=csv_path, mode='ewma')

        # 更改权重
        tuner.false_positive_weight = 5.0
        assert tuner.false_positive_weight == 5.0

        # 重新调优
        result = tuner.tune_ewma()

        # 验证结果存在
        assert result.best_score is not None

        print("✓ 误报率权重配置正常")


def test_save_results():
    """测试结果保存功能"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)
        output_path = os.path.join(tmp_dir, 'tuning_result.json')

        tuner = ParamTuner(csv_path=csv_path, mode='ewma')
        result = tuner.tune_ewma()

        # 保存结果
        tuner.save_results(result, output_path)

        # 验证文件存在
        assert os.path.exists(output_path)

        # 验证JSON内容
        with open(output_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        assert data['mode'] == 'ewma'
        assert 'lambda_' in data['best_params']
        assert 'l' in data['best_params']
        assert 'best_score' in data
        assert 'top5_results' in data
        assert len(data['top5_results']) == 5

        print("✓ 结果保存功能正常，JSON格式正确")


def test_print_recommendation():
    """测试推荐参数输出"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = create_test_csv(tmp_dir)

        tuner = ParamTuner(csv_path=csv_path, mode='ewma')
        result = tuner.tune_ewma()

        # 测试打印推荐（无异常即通过）
        tuner.print_recommendation(result)

        print("✓ 推荐参数输出正常")


def test_multiple_departments():
    """测试多科室数据调优"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = os.path.join(tmp_dir, 'multi_dept.csv')

        # 创建多科室数据
        with open(csv_path, 'w', encoding='utf-8') as f:
            f.write('department,indicator,value,timestamp\n')

            start_date = datetime(2025, 1, 1)
            for dept in ['内科', '外科', '儿科']:
                for i in range(12):
                    date_str = (start_date + timedelta(days=i * 30)).strftime('%Y-%m-%d')
                    value = 100 + (hash(f'{dept}{i}') % 10 - 5) * 0.5
                    f.write(f'{dept},平均住院日,{value:.2f},{date_str}\n')

        tuner = ParamTuner(csv_path=csv_path, mode='ewma')
        assert len(tuner.grouped) == 3  # 3个科室

        result = tuner.tune_ewma()
        assert result is not None

        print("✓ 多科室数据调优正常")


def test_empty_data_handling():
    """测试空数据处理"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_path = os.path.join(tmp_dir, 'empty.csv')

        # 创建空文件
        with open(csv_path, 'w', encoding='utf-8') as f:
            f.write('department,indicator,value,timestamp\n')

        try:
            tuner = ParamTuner(csv_path=csv_path, mode='ewma')
            # 空数据应该被正确处理（grouped为空）
            assert len(tuner.grouped) == 0
            print("✓ 空数据处理正常")
        except ValueError:
            # 抛出异常也是合理的
            print("✓ 空数据正确抛出异常")


def run_all_tests():
    """运行所有测试"""
    print("="*60)
    print("param_tuner 模块测试")
    print("="*60)
    print()

    test_param_tuner_initialization()
    test_ewma_lambda_range()
    test_cusum_param_range()
    test_tune_ewma_basic()
    test_tune_cusum_basic()
    test_tuning_result_scoring()
    test_false_positive_weight()
    test_save_results()
    test_print_recommendation()
    test_multiple_departments()
    test_empty_data_handling()

    print()
    print("="*60)
    print("所有测试通过!")
    print("="*60)


if __name__ == '__main__':
    run_all_tests()