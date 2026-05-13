"""
ConfigManager 单元测试
"""
import os
import sys
import tempfile
import pytest

sys.path.insert(0, os.path.dirname(__file__))
from config_manager import ConfigManager, ConfigValidationError


class TestConfigManager:
    """ConfigManager测试套件"""

    def test_init_empty(self):
        """测试空初始化"""
        cm = ConfigManager()
        ewma_params = cm.get_params('ewma')
        assert ewma_params['lambda_'] == 0.2
        assert ewma_params['mu0'] == 0.0
        assert ewma_params['sigma'] == 1.0

    def test_load_from_file(self):
        """测试从文件加载配置"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            f.write('ewma:\n  lambda_: 0.3\n  mu0: 10.0\n  sigma: 2.0\n')
            temp_path = f.name

        try:
            cm = ConfigManager(temp_path)
            ewma_params = cm.get_params('ewma')
            assert ewma_params['lambda_'] == 0.3
            assert ewma_params['mu0'] == 10.0
            assert ewma_params['sigma'] == 2.0
        finally:
            os.unlink(temp_path)

    def test_save_and_load(self):
        """测试保存和加载配置"""
        cm = ConfigManager()
        cm.update_params('ewma', {'lambda_': 0.4, 'mu0': 5.0})

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            temp_path = f.name

        try:
            cm.save(temp_path)
            cm2 = ConfigManager(temp_path)
            params = cm2.get_params('ewma')
            assert params['lambda_'] == 0.4
            assert params['mu0'] == 5.0
        finally:
            os.unlink(temp_path)

    def test_update_params(self):
        """测试更新参数"""
        cm = ConfigManager()
        cm.update_params('ewma', {'lambda_': 0.5})
        params = cm.get_params('ewma')
        assert params['lambda_'] == 0.5

    def test_validate_lambda(self):
        """测试lambda参数校验"""
        cm = ConfigManager()
        with pytest.raises(ConfigValidationError):
            cm.update_params('ewma', {'lambda_': 1.5})

    def test_validate_sigma_positive(self):
        """测试sigma必须为正"""
        cm = ConfigManager()
        with pytest.raises(ConfigValidationError):
            cm.update_params('ewma', {'sigma': 0})

    def test_validate_cusum_k_range(self):
        """测试CUSUM k参数范围校验"""
        cm = ConfigManager()
        with pytest.raises(ConfigValidationError):
            cm.update_params('cusum', {'k': 0.1})

    def test_validate_cusum_h_range(self):
        """测试CUSUM h参数范围校验"""
        cm = ConfigManager()
        with pytest.raises(ConfigValidationError):
            cm.update_params('cusum', {'h': 2.0})

    def test_cli_overrides(self):
        """测试CLI参数覆盖"""
        cm = ConfigManager()
        cm.apply_cli_overrides({
            'ewma_lambda': 0.35,
            'cusum_k': 0.6
        })

        ewma_params = cm.get_params('ewma')
        cusum_params = cm.get_params('cusum')

        assert ewma_params['lambda_'] == 0.35
        assert cusum_params['k'] == 0.6

    def test_cli_overrides_with_none(self):
        """测试CLI参数覆盖时None值不覆盖"""
        cm = ConfigManager()
        cm.update_params('ewma', {'lambda_': 0.3})

        cm.apply_cli_overrides({
            'ewma_lambda': None,
            'cusum_k': 0.7
        })

        ewma_params = cm.get_params('ewma')
        assert ewma_params['lambda_'] == 0.3

    def test_get_params_invalid_engine_type(self):
        """测试获取无效引擎类型参数"""
        cm = ConfigManager()
        with pytest.raises(ValueError):
            cm.get_params('invalid')

    def test_load_ewma_defaults(self):
        """测试静态加载EWMA默认配置"""
        defaults = ConfigManager.load_ewma_defaults()
        assert 'lambda_' in defaults
        assert 'mu0' in defaults
        assert 'sigma' in defaults

    def test_load_cusum_defaults(self):
        """测试静态加载CUSUM默认配置"""
        defaults = ConfigManager.load_cusum_defaults()
        assert 'k' in defaults
        assert 'h' in defaults

    def test_cusum_params_correct(self):
        """测试CUSUM默认参数正确"""
        cm = ConfigManager()
        params = cm.get_params('cusum')
        assert params['mu0'] == 0.0
        assert params['sigma'] == 1.0
        assert params['k'] == 0.5
        assert params['h'] == 5.0

    def test_alert_escalation_loaded(self):
        """测试告警升级配置加载"""
        cm = ConfigManager()
        assert cm._config['alert_escalation']['warning_threshold'] == 3
        assert cm._config['alert_escalation']['info_threshold'] == 5


if __name__ == '__main__':
    pytest.main([__file__, '-v'])