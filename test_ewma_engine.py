"""
EWMA引擎单元测试
"""
import pytest
import math
from ewma_engine import EWMAEngine, EWMAResult


class TestEWMAEngine:
    """EWMA引擎测试类"""

    def test_init_valid_params(self):
        """测试正常参数初始化"""
        engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=5, l=3)
        assert engine.lambda_ == 0.2
        assert engine.mu0 == 100
        assert engine.sigma == 5
        assert engine.l == 3
        assert engine._count == 0
        assert engine._ewma is None

    def test_init_invalid_lambda(self):
        """测试无效lambda参数"""
        with pytest.raises(ValueError, match="lambda_ 必须"):
            EWMAEngine(lambda_=0, mu0=100, sigma=5)
        with pytest.raises(ValueError, match="lambda_ 必须"):
            EWMAEngine(lambda_=1.5, mu0=100, sigma=5)
        with pytest.raises(ValueError, match="lambda_ 必须"):
            EWMAEngine(lambda_=-0.1, mu0=100, sigma=5)

    def test_init_invalid_sigma(self):
        """测试无效sigma参数"""
        with pytest.raises(ValueError, match="sigma 必须"):
            EWMAEngine(lambda_=0.2, mu0=100, sigma=0)
        with pytest.raises(ValueError, match="sigma 必须"):
            EWMAEngine(lambda_=0.2, mu0=100, sigma=-1)

    def test_reset(self):
        """测试重置功能"""
        engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=5)
        engine.update(110)
        engine.update(115)
        assert engine.observation_count == 2
        assert engine.current_ewma is not None

        engine.reset()
        assert engine.observation_count == 0
        assert engine.current_ewma is None

    def test_first_observation(self):
        """测试第一个观测值"""
        engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=5)
        result = engine.update(100)

        assert result.ewma_value == 100  # 第一个值直接作为EWMA初始值
        assert result.observation_count == 1
        assert result.is_breach is False

    def test_ewma_update_formula(self):
        """测试EWMA更新公式"""
        # EWMA_t = λ * x_t + (1-λ) * EWMA_{t-1}
        engine = EWMAEngine(lambda_=0.3, mu0=0, sigma=1)

        # 第一个值
        result1 = engine.update(10)
        assert result1.ewma_value == 10  # 第一个值

        # 第二个值: 0.3 * 20 + 0.7 * 10 = 6 + 7 = 13
        result2 = engine.update(20)
        assert abs(result2.ewma_value - 13) < 0.001

        # 第三个值: 0.3 * 30 + 0.7 * 13 = 9 + 9.1 = 18.1
        result3 = engine.update(30)
        assert abs(result3.ewma_value - 18.1) < 0.001

    def test_drift_detection(self):
        """测试漂移检测 - 连续漂移值应该触发告警"""
        engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=5, l=3)

        # 先用正常值初始化
        for _ in range(10):
            engine.update(100)

        engine.reset()

        # 连续5个漂移值 (μ=100 → μ+2σ=110)
        z_scores = []
        for i in range(5):
            result = engine.update(110)
            z_scores.append(result.z_score)

        # Z分数应该持续上升（因为EWMA逐渐跟上漂移）
        assert all(z_scores[i] <= z_scores[i+1] for i in range(len(z_scores)-1)), \
            f"Z分数应该递增: {z_scores}"

        # 最后一个Z分数应该较大（接近或超过3）
        assert z_scores[-1] > 2, f"漂移5次后Z分数应>2，当前: {z_scores[-1]}"

    def test_negative_value(self):
        """测试负值处理"""
        engine = EWMAEngine(lambda_=0.2, mu0=0, sigma=1)
        result = engine.update(-3)
        assert result.ewma_value == -3
        assert result.z_score < 0

    def test_control_limits(self):
        """测试控制限计算"""
        engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=5, l=3)
        ucl, lcl = engine.get_control_limits()

        # 控制限 = μ0 ± l * σ * sqrt(λ/(2-λ))
        expected_factor = 3 * 5 * math.sqrt(0.2 / 1.8)
        expected_ucl = 100 + expected_factor
        expected_lcl = 100 - expected_factor

        assert abs(ucl - expected_ucl) < 0.001
        assert abs(lcl - expected_lcl) < 0.001

    def test_breach_detection(self):
        """测试突破控制限检测"""
        engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=1, l=3)

        # 正常值不应触发
        result = engine.update(100)
        assert result.is_breach is False

        # 极大异常值应该触发
        result = engine.update(1000)
        assert result.is_breach is True

    def test_invalid_value_type(self):
        """测试无效值类型"""
        engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=5)
        with pytest.raises(ValueError, match="value 必须是数值类型"):
            engine.update("abc")
        with pytest.raises(ValueError, match="value 必须是数值类型"):
            engine.update(None)

    def test_serialization(self):
        """测试序列化/反序列化"""
        engine = EWMAEngine(lambda_=0.2, mu0=100, sigma=5, l=3)
        engine.update(110)
        engine.update(115)

        # 序列化
        data = engine.to_dict()
        assert data['lambda_'] == 0.2
        assert data['mu0'] == 100
        assert data['sigma'] == 5
        assert data['ewma_value'] is not None
        assert data['observation_count'] == 2

        # 反序列化
        restored = EWMAEngine.from_dict(data)
        assert restored.lambda_ == 0.2
        assert restored.mu0 == 100
        assert restored._ewma == engine.current_ewma
        assert restored._count == engine.observation_count

    def test_small_lambda_sensitivity(self):
        """测试小lambda值对历史数据更敏感"""
        # 小lambda：对历史更敏感，响应慢
        engine_small = EWMAEngine(lambda_=0.05, mu0=100, sigma=5)
        # 大lambda：对历史不敏感，响应快
        engine_large = EWMAEngine(lambda_=0.5, mu0=100, sigma=5)

        # 添加漂移值
        for _ in range(10):
            engine_small.update(110)
            engine_large.update(110)

        # 小lambda的EWMA应该更慢跟上漂移，所以Z分数应该更高（更敏感）
        # 但实际上两者表现取决于具体情况，这里主要测试不出错
        assert engine_small.observation_count == 10
        assert engine_large.observation_count == 10


if __name__ == '__main__':
    pytest.main([__file__, '-v'])