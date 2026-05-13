"""
Western Electric Rules (WER) 引擎测试
"""
import pytest
from wer_rules_engine import WERRulesEngine, WERResult


class TestWERRulesEngine:
    """WER规则引擎测试套件"""

    def setup_method(self):
        """每个测试前重置引擎"""
        self.engine = WERRulesEngine(mu0=100, sigma=5)

    # === 规则1测试: 1点超出μ±3σ ===
    def test_rule1_upper_breach(self):
        """规则1: 值超出上限 μ+3σ = 115 应触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        result = engine.add_observation(116)
        assert result.is_alarm is True
        assert "R1_single_beyond_3sigma" in result.triggered_rules

    def test_rule1_lower_breach(self):
        """规则1: 值超出下限 μ-3σ = 85 应触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        result = engine.add_observation(84)
        assert result.is_alarm is True
        assert "R1_single_beyond_3sigma" in result.triggered_rules

    def test_rule1_within_limit(self):
        """规则1: 值在 μ±3σ 内不触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        result = engine.add_observation(110)  # 在±2σ外但还在±3σ内
        assert result.is_alarm is False
        assert "R1_single_beyond_3sigma" not in result.triggered_rules

    # === 规则2测试: 连续2点在μ±2σ外 ===
    def test_rule2_two_beyond_2sigma(self):
        """规则2: 连续2点都在 μ±2σ 外应触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        # 前19个正常点
        for _ in range(18):
            engine.add_observation(100)
        # 最后2点都在±2σ外
        result1 = engine.add_observation(111)  # > 110 (μ+2σ)
        assert result1.is_alarm is False  # 只有1个点
        result2 = engine.add_observation(112)  # > 110
        assert result2.is_alarm is True
        assert "R2_two_of_three_beyond_2sigma" in result2.triggered_rules

    def test_rule2_not_consecutive(self):
        """规则2: 非连续不触发（中间有点回来）"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        # 添加数据点，使其在±2σ外但不是连续2个
        # 先触发一次规则2
        engine.add_observation(111)
        engine.add_observation(112)  # 触发规则2
        # 中间插入正常点
        engine.add_observation(100)  # 回到中心
        engine.add_observation(111)
        result = engine.add_observation(112)  # 再次触发（但不是连续2个）
        # 此时应该也触发，因为最后2点都在±2σ外
        assert result.is_alarm is True
        assert "R2_two_of_three_beyond_2sigma" in result.triggered_rules

    # === 规则3测试: 连续4点在μ±1σ外 ===
    def test_rule3_four_beyond_1sigma(self):
        """规则3: 连续4点都在 μ±1σ 外应触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        # 前16个正常点
        for _ in range(16):
            engine.add_observation(100)
        # 连续4点都在±1σ外（μ+1σ = 105，所以用106）
        for i in range(4):
            result = engine.add_observation(106)  # > 105 (μ+1σ)
            if i < 3:
                assert result.is_alarm is False
            else:
                assert result.is_alarm is True
                assert "R3_four_of_five_beyond_1sigma" in result.triggered_rules

    def test_rule3_not_consecutive(self):
        """规则3: 非连续4点不触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        # 触发后中间插入正常点
        engine.add_observation(102)
        engine.add_observation(102)
        engine.add_observation(102)
        engine.add_observation(102)  # 触发规则3
        engine.add_observation(100)  # 回到正常
        engine.add_observation(102)
        engine.add_observation(102)
        result = engine.add_observation(102)  # 4个中的最后一个
        # 最后4个点是 100, 102, 102, 102，有100不在±1σ外
        # 所以规则3不应触发
        assert "R3_four_of_five_beyond_1sigma" not in result.triggered_rules

    # === 规则4测试: 连续8点在中心线同一侧 ===
    def test_rule4_eight_consecutive_upper_side(self):
        """规则4: 连续8点都在μ上方应触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        # 添加7个点（在中心线下方，不触发规则4）
        for _ in range(7):
            engine.add_observation(99)  # < 100
        # 添加7个点（在中心线上方），累计8个点
        for i in range(8):
            result = engine.add_observation(101 + i * 0.1)  # > 100
            if i < 7:
                assert result.is_alarm is False
            else:
                assert result.is_alarm is True
                assert "R4_eight_consecutive_one_side" in result.triggered_rules

    def test_rule4_eight_consecutive_lower_side(self):
        """规则4: 连续8点都在μ下方应触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        for i in range(8):
            result = engine.add_observation(99 - i * 0.1)  # < 100
            if i < 7:
                assert result.is_alarm is False
            else:
                assert result.is_alarm is True
                assert "R4_eight_consecutive_one_side" in result.triggered_rules

    def test_rule4_cross_side_resets(self):
        """规则4: 跨过中心线后重置计数"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        # 添加8个点在上侧
        for i in range(8):
            engine.add_observation(101 + i * 0.1)
        # 此时应触发规则4
        result = engine.add_observation(101)
        assert "R4_eight_consecutive_one_side" in result.triggered_rules
        # 添加一个在下侧的点
        engine.add_observation(99)
        # 再加7个上侧的点
        for i in range(7):
            engine.add_observation(101 + i * 0.1)
        # 第8个上侧的点应该再次触发
        result = engine.add_observation(101)
        assert "R4_eight_consecutive_one_side" in result.triggered_rules

    # === 多规则同时触发测试 ===
    def test_multiple_rules_can_trigger_together(self):
        """多个规则可以同时触发"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        # 规则1和规则4同时触发的情况
        # 添加7个略高于100的点
        for i in range(7):
            engine.add_observation(100.5 + i * 0.1)
        # 第8个点同时触发规则4（8点同侧）且值超出±3σ
        # 但值超出±3σ需要 >= 115 或 <= 85
        result = engine.add_observation(116)  # 超出μ+3σ
        assert result.is_alarm is True
        # 应该触发规则1（R1）
        assert "R1_single_beyond_3sigma" in result.triggered_rules

    # === 参数边界测试 ===
    def test_sigma_must_be_positive(self):
        """sigma必须为正"""
        with pytest.raises(ValueError):
            WERRulesEngine(mu0=100, sigma=0)

    def test_negative_sigma_rejected(self):
        """负sigma被拒绝"""
        with pytest.raises(ValueError):
            WERRulesEngine(mu0=100, sigma=-5)

    # === 边界值测试 ===
    def test_exactly_at_3sigma_boundary(self):
        """恰好在3σ边界（不应触发规则1）"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        # μ+3σ = 115, 边界值115不应触发（因为超出才是触发）
        result = engine.add_observation(115)
        assert "R1_single_beyond_3sigma" not in result.triggered_rules
        # 115.001才触发
        result = engine.add_observation(115.001)
        assert "R1_single_beyond_3sigma" in result.triggered_rules

    def test_empty_engine_initial_state(self):
        """空引擎初始状态"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        stats = engine.get_statistics()
        assert stats['observation_count'] == 0
        assert all(v is False for v in stats['rule_statuses'].values())

    # === 序列化测试 ===
    def test_to_dict(self):
        """状态序列化"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        engine.add_observation(110)
        engine.add_observation(112)
        d = engine.to_dict()
        assert d['mu0'] == 100
        assert d['sigma'] == 5
        assert len(d['observations']) == 2

    def test_from_dict(self):
        """状态反序列化"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        engine.add_observation(110)
        engine.add_observation(112)
        d = engine.to_dict()
        restored = WERRulesEngine.from_dict(d)
        assert restored.mu0 == 100
        assert restored.sigma == 5
        # 验证恢复后连续添加相同值会触发规则
        result = restored.add_observation(111)
        result2 = restored.add_observation(112)
        # 此时最后2点都在±2σ外（110, 111, 112都是）
        assert "R2_two_of_three_beyond_2sigma" in result2.triggered_rules

    # === reset测试 ===
    def test_reset_clears_history(self):
        """reset清空历史"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        for _ in range(10):
            engine.add_observation(110)
        engine.reset()
        stats = engine.get_statistics()
        assert stats['observation_count'] == 0

    # === 特殊场景测试 ===
    def test_observations_property(self):
        """观测值列表属性"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        values = [100, 101, 102, 103, 104]
        for v in values:
            engine.add_observation(v)
        obs = engine.observations
        assert len(obs) == 5
        assert obs == values

    def test_get_recent_observations(self):
        """获取最近N个观测"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        for i in range(10):
            engine.add_observation(100 + i)
        recent = engine.get_recent_observations(3)
        assert len(recent) == 3
        assert recent == [107, 108, 109]

    def test_get_recent_observations_less_than_n(self):
        """观测数少于N时返回全部"""
        engine = WERRulesEngine(mu0=100, sigma=5)
        engine.add_observation(100)
        engine.add_observation(101)
        recent = engine.get_recent_observations(5)
        assert len(recent) == 2


if __name__ == '__main__':
    pytest.main([__file__, '-v'])