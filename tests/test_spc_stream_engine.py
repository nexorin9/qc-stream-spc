"""
测试 SPC 流式引擎整合器
"""
import pytest
import random
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from spc_stream_engine import SPCStreamEngine, SPCMode
from ewma_engine import EWMAEngine
from cusum_engine import CUSUMEngine
from wer_rules_engine import WERRulesEngine


class TestSPCStreamEngine:
    """测试SPCStreamEngine类"""

    def test_init_ewma_mode(self):
        """测试EWMA模式初始化"""
        engine = SPCStreamEngine(
            mode='ewma',
            lambda_=0.2,
            ewma_mu0=100,
            ewma_sigma=5,
            ewma_l=3
        )
        assert engine.mode == 'ewma'

    def test_init_cusum_mode(self):
        """测试CUSUM模式初始化"""
        engine = SPCStreamEngine(
            mode='cusum',
            cusum_mu0=100,
            cusum_sigma=5,
            cusum_k=0.5,
            cusum_h=5
        )
        assert engine.mode == 'cusum'

    def test_init_invalid_mode(self):
        """测试无效模式"""
        with pytest.raises(ValueError):
            SPCStreamEngine(mode='invalid')

    def test_set_mode(self):
        """测试模式切换"""
        engine = SPCStreamEngine(mode='ewma')
        assert engine.mode == 'ewma'

        engine.set_mode('cusum')
        assert engine.mode == 'cusum'

        with pytest.raises(ValueError):
            engine.set_mode('invalid')

    def test_ewma_update(self):
        """测试EWMA模式更新"""
        engine = SPCStreamEngine(
            mode='ewma',
            lambda_=0.2,
            ewma_mu0=100,
            ewma_sigma=5,
            ewma_l=3
        )

        random.seed(42)
        for i in range(10):
            value = 100 + random.gauss(0, 5)
            result = engine.update(value)
            assert result.mode == 'ewma'
            assert result.ewma_result is not None
            assert result.cusum_result is None
            assert result.wer_result is not None

    def test_cusum_update(self):
        """测试CUSUM模式更新"""
        engine = SPCStreamEngine(
            mode='cusum',
            cusum_mu0=100,
            cusum_sigma=5,
            cusum_k=0.5,
            cusum_h=5
        )

        random.seed(42)
        for i in range(10):
            value = 100 + random.gauss(0, 5)
            result = engine.update(value)
            assert result.mode == 'cusum'
            assert result.ewma_result is None
            assert result.cusum_result is not None
            assert result.wer_result is not None

    def test_cusum_drift_detection(self):
        """测试CUSUM漂移检测"""
        engine = SPCStreamEngine(
            mode='cusum',
            cusum_mu0=100,
            cusum_sigma=5,
            cusum_k=0.5,
            cusum_h=5
        )

        # 前20个正常值
        random.seed(42)
        for i in range(20):
            value = 100 + random.gauss(0, 5)
            result = engine.update(value)
            # 正常值不应触发告警
            # 可能偶然触发WER规则，但不应对应CUSUM突破
            assert result.cusum_result.is_breach == (result.cusum_result.cusum_plus > 5 or result.cusum_result.cusum_minus > 5)

        # 连续漂移值（应触发告警）
        print("\n测试CUSUM漂移检测:")
        engine.reset()
        random.seed(100)
        triggered = False
        for i in range(15):
            value = 105 + random.gauss(0, 5)  # 漂移1个sigma
            result = engine.update(value)
            print(f"  观测{i+1}: value={value:.2f}, Cu={result.cusum_result.cusum_plus:.2f}, Cd={result.cusum_result.cusum_minus:.2f}, breach={result.cusum_result.is_breach}")
            if result.cusum_result.is_breach:
                triggered = True
                break

        assert triggered, "CUSUM应该检测到漂移"

    def test_ewma_drift_detection(self):
        """测试EWMA漂移检测"""
        engine = SPCStreamEngine(
            mode='ewma',
            lambda_=0.2,
            ewma_mu0=100,
            ewma_sigma=5,
            ewma_l=3
        )

        # 连续漂移值
        print("\n测试EWMA漂移检测:")
        random.seed(100)
        z_scores = []
        for i in range(20):
            value = 110 + random.gauss(0, 5)  # 漂移2个sigma
            result = engine.update(value)
            z_scores.append(result.ewma_result.z_score)
            print(f"  观测{i+1}: value={value:.2f}, EWMA={result.ewma_result.ewma_value:.2f}, Z={result.ewma_result.z_score:.2f}")

        # Z分数应该随时间累积并上升
        # 注意：EWMA对持续漂移敏感
        print(f"  最终Z分数: {z_scores[-1]:.2f}")
        print(f"  Z分数趋势: {'上升' if z_scores[-1] > z_scores[5] else '下降'}")

    def test_wer_integration(self):
        """测试WER规则集成"""
        engine = SPCStreamEngine(
            mode='ewma',
            ewma_mu0=100,
            ewma_sigma=5
        )

        # 正常值
        random.seed(42)
        for i in range(10):
            value = 100 + random.gauss(0, 5)
            result = engine.update(value)
            # 不应该有WER告警

        # 添加一个超3 sigma的异常值
        result = engine.update(130)  # 超出3sigma
        assert result.wer_result is not None

    def test_wer_rule4_trigger(self):
        """测试WER规则4触发（8点同一侧）"""
        engine = SPCStreamEngine(
            mode='ewma',
            ewma_mu0=100,
            ewma_sigma=5
        )

        # 连续8个上升点（全部严格大于mu0=100）
        values = [101, 102, 103, 104, 105, 106, 107, 108]
        print("\n测试WER规则4:")
        for i, value in enumerate(values):
            result = engine.update(value)
            print(f"  点{i+1}: value={value}, WER告警={result.wer_result.is_alarm}, 触发={result.wer_result.triggered_rules}")
            if i >= 7:
                assert result.wer_result.is_alarm, "规则4应在8点同一侧时触发"
                assert WERRulesEngine.RULE_4 in result.wer_result.triggered_rules

    def test_alarm_level_computation(self):
        """测试告警级别计算"""
        engine = SPCStreamEngine(
            mode='ewma',
            ewma_mu0=100,
            ewma_sigma=5
        )

        # 正常值
        result = engine.update(100)
        assert result.alarm_level == 0

        # 触发规则4（最高级别）
        engine.reset()
        for i in range(10):
            engine.update(108 + i * 0.5)

        # 最后应该触发规则4
        final_result = engine.update(115)
        print(f"\n规则4告警级别: {final_result.alarm_level}")
        # 规则4应产生较高告警级别

    def test_mode_switch_mid_stream(self):
        """测试流式过程中模式切换"""
        engine = SPCStreamEngine(mode='ewma', ewma_mu0=100, ewma_sigma=5)

        # EWMA模式处理一些数据
        random.seed(42)
        for i in range(10):
            engine.update(100 + random.gauss(0, 5))

        ewma_stats = engine.get_current_stats()

        # 切换到CUSUM模式
        engine.set_mode('cusum')

        # CUSUM模式处理数据
        for i in range(10):
            engine.update(105 + random.gauss(0, 5))

        cusum_stats = engine.get_current_stats()

        assert ewma_stats['mode'] == 'ewma'
        assert cusum_stats['mode'] == 'cusum'
        assert 'ewma_value' in ewma_stats
        assert 'cusum_plus' in cusum_stats

    def test_reset(self):
        """测试重置功能"""
        engine = SPCStreamEngine(mode='ewma', ewma_mu0=100, ewma_sigma=5)

        random.seed(42)
        for i in range(10):
            engine.update(100 + random.gauss(0, 5))

        assert engine.get_current_stats()['observation_count'] == 10

        engine.reset()
        assert engine.get_current_stats()['observation_count'] == 0

    def test_get_control_limits_ewma(self):
        """测试EWMA控制限获取"""
        engine = SPCStreamEngine(
            mode='ewma',
            lambda_=0.2,
            ewma_mu0=100,
            ewma_sigma=5,
            ewma_l=3
        )

        limits = engine.get_control_limits()
        assert limits['mode'] == 'ewma'
        assert 'ucl' in limits
        assert 'lcl' in limits
        assert limits['ucl'] > limits['lcl']

    def test_get_control_limits_cusum(self):
        """测试CUSUM控制限获取"""
        engine = SPCStreamEngine(
            mode='cusum',
            cusum_mu0=100,
            cusum_sigma=5,
            cusum_k=0.5,
            cusum_h=5
        )

        limits = engine.get_control_limits()
        assert limits['mode'] == 'cusum'
        assert 'h' in limits

    def test_serialization(self):
        """测试序列化/反序列化"""
        engine = SPCStreamEngine(
            mode='ewma',
            lambda_=0.3,
            ewma_mu0=100,
            ewma_sigma=5,
            ewma_l=3,
            cusum_mu0=100,
            cusum_sigma=5,
            cusum_k=0.5,
            cusum_h=5
        )

        # 添加一些数据
        random.seed(42)
        for i in range(10):
            engine.update(100 + random.gauss(0, 5))

        # 序列化
        state_dict = engine.to_dict()
        assert 'params' in state_dict
        assert 'mode' in state_dict
        assert 'ewma_state' in state_dict
        assert 'cusum_state' in state_dict
        assert 'wer_state' in state_dict

        # 反序列化
        engine2 = SPCStreamEngine.from_dict(state_dict)
        assert engine2.mode == engine.mode
        assert engine2._ewma_engine.lambda_ == engine._ewma_engine.lambda_
        assert engine2._ewma_engine.observation_count == engine._ewma_engine.observation_count

    def test_ewma_cusum_wer_combined_flow(self):
        """测试EWMA+CUSUM+WER联合流程"""
        engine = SPCStreamEngine(
            mode='ewma',
            lambda_=0.2,
            ewma_mu0=100,
            ewma_sigma=5,
            ewma_l=3,
            cusum_mu0=100,
            cusum_sigma=5,
            cusum_k=0.5,
            cusum_h=5
        )

        print("\n联合流程测试:")
        random.seed(42)

        for i in range(30):
            value = 100 + random.gauss(0, 5)
            result = engine.update(value)

            if i % 10 == 9 or result.is_alarm:
                print(f"  观测{i+1}: value={value:.2f}, EWMA={result.ewma_result.ewma_value if result.ewma_result else 'N/A':.2f}, "
                      f"WER告警={result.wer_result.is_alarm}, 告警级别={result.alarm_level}")

        # 切换到CUSUM继续
        engine.set_mode('cusum')
        print("\n切换到CUSUM模式后:")
        random.seed(100)
        for i in range(15):
            value = 105 + random.gauss(0, 5)
            result = engine.update(value)
            if i % 5 == 4 or result.is_alarm:
                print(f"  观测{i+1}: value={value:.2f}, Cu={result.cusum_result.cusum_plus:.2f}, "
                      f"Cd={result.cusum_result.cusum_minus:.2f}, 告警={result.is_alarm}")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])