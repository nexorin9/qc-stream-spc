"""
SPC参数配置管理模块
支持YAML配置文件加载和CLI参数覆盖
"""
import os
from pathlib import Path
from typing import Dict, Any, Optional
import yaml


class ConfigValidationError(Exception):
    """配置校验异常"""
    pass


class ConfigManager:
    """SPC引擎参数配置管理器"""

    DEFAULT_EWMA_CONFIG = {
        'lambda_': 0.2,
        'mu0': 0.0,
        'sigma': 1.0,
        'l': 3.0
    }

    DEFAULT_CUSUM_CONFIG = {
        'mu0': 0.0,
        'sigma': 1.0,
        'k': 0.5,
        'h': 5.0
    }

    EWMA_CONFIG_PATH = Path(__file__).parent / 'config' / 'ewma_default.yaml'
    CUSUM_CONFIG_PATH = Path(__file__).parent / 'config' / 'cusum_default.yaml'

    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置管理器

        Args:
            config_path: 配置文件路径（YAML格式）
        """
        self.config_path = config_path
        self._config: Dict[str, Any] = {
            'ewma': dict(self.DEFAULT_EWMA_CONFIG),
            'cusum': dict(self.DEFAULT_CUSUM_CONFIG),
            'alert_escalation': {
                'warning_threshold': 3,
                'info_threshold': 5,
                'recovery_threshold': 3
            },
            'stream': {
                'default_interval': 0.5,
                'enable_colors': True,
                'enable_sound': False
            }
        }
        self._cli_overrides: Dict[str, Any] = {}

        if config_path and os.path.exists(config_path):
            self.load()

    def load(self) -> None:
        """从YAML文件加载配置"""
        if not self.config_path or not os.path.exists(self.config_path):
            return

        with open(self.config_path, 'r', encoding='utf-8') as f:
            loaded = yaml.safe_load(f)

        if loaded:
            self._merge_config(loaded)

    def save(self, path: Optional[str] = None) -> None:
        """
        保存配置到YAML文件

        Args:
            path: 保存路径（若为None则使用config_path）
        """
        save_path = path or self.config_path
        if not save_path:
            raise ValueError("No save path specified")

        os.makedirs(os.path.dirname(save_path), exist_ok=True)

        with open(save_path, 'w', encoding='utf-8') as f:
            yaml.dump(self._config, f, allow_unicode=True, default_flow_style=False)

    def get_params(self, engine_type: str = 'ewma') -> Dict[str, Any]:
        """
        获取指定引擎类型的参数

        Args:
            engine_type: 'ewma' 或 'cusum'

        Returns:
            参数字典（已合并CLI覆盖）
        """
        if engine_type not in ('ewma', 'cusum'):
            raise ValueError(f"Unknown engine type: {engine_type}")

        base_params = self._config.get(engine_type, {})
        cli_params = self._cli_overrides.get(engine_type, {})

        merged = dict(base_params)
        merged.update(cli_params)

        return merged

    def update_params(self, engine_type: str, params: Dict[str, Any]) -> None:
        """
        更新指定引擎类型的参数

        Args:
            engine_type: 'ewma' 或 'cusum'
            params: 参数字典
        """
        if engine_type not in ('ewma', 'cusum'):
            raise ValueError(f"Unknown engine type: {engine_type}")

        if engine_type not in self._config:
            self._config[engine_type] = {}

        self._config[engine_type].update(params)
        self._validate_engine_params(engine_type)

    def apply_cli_overrides(self, cli_args: Dict[str, Any]) -> None:
        """
        应用CLI参数覆盖

        Args:
            cli_args: CLI参数字典，例如 {'ewma_lambda': 0.3, 'cusum_k': 0.4}
        """
        ewma_mapping = {
            'ewma_lambda': 'lambda_',
            'ewma_mu0': 'mu0',
            'ewma_sigma': 'sigma',
            'ewma_l': 'l'
        }

        cusum_mapping = {
            'cusum_mu0': 'mu0',
            'cusum_sigma': 'sigma',
            'cusum_k': 'k',
            'cusum_h': 'h'
        }

        for cli_key, param_key in ewma_mapping.items():
            if cli_key in cli_args and cli_args[cli_key] is not None:
                if 'ewma' not in self._cli_overrides:
                    self._cli_overrides['ewma'] = {}
                self._cli_overrides['ewma'][param_key] = cli_args[cli_key]

        for cli_key, param_key in cusum_mapping.items():
            if cli_key in cli_args and cli_args[cli_key] is not None:
                if 'cusum' not in self._cli_overrides:
                    self._cli_overrides['cusum'] = {}
                self._cli_overrides['cusum'][param_key] = cli_args[cli_key]

    def _merge_config(self, loaded: Dict[str, Any]) -> None:
        """合并加载的配置到现有配置"""
        for section in ('ewma', 'cusum', 'alert_escalation', 'stream'):
            if section in loaded:
                if section not in self._config:
                    self._config[section] = {}
                self._config[section].update(loaded[section])

    def _validate_engine_params(self, engine_type: str) -> None:
        """校验引擎参数合法性"""
        params = self._config.get(engine_type, {})

        if engine_type == 'ewma':
            if 'lambda_' in params:
                lambda_ = params['lambda_']
                if not (0 < lambda_ <= 1):
                    raise ConfigValidationError(f"EWMA lambda_ must be in (0, 1], got {lambda_}")

            if 'sigma' in params:
                sigma = params['sigma']
                if sigma <= 0:
                    raise ConfigValidationError(f"sigma must be positive, got {sigma}")

            if 'mu0' in params:
                mu0 = params['mu0']
                if not isinstance(mu0, (int, float)):
                    raise ConfigValidationError(f"mu0 must be numeric, got {type(mu0)}")

        elif engine_type == 'cusum':
            if 'mu0' in params:
                mu0 = params['mu0']
                if not isinstance(mu0, (int, float)):
                    raise ConfigValidationError(f"mu0 must be numeric, got {type(mu0)}")

            if 'sigma' in params:
                sigma = params['sigma']
                if sigma <= 0:
                    raise ConfigValidationError(f"sigma must be positive, got {sigma}")

            if 'k' in params:
                k = params['k']
                if not (0.25 <= k <= 1.0):
                    raise ConfigValidationError(f"CUSUM k must be in [0.25, 1.0], got {k}")

            if 'h' in params:
                h = params['h']
                if not (3 <= h <= 8):
                    raise ConfigValidationError(f"CUSUM h must be in [3, 8], got {h}")

    @staticmethod
    def load_ewma_defaults() -> Dict[str, Any]:
        """加载EWMA默认配置"""
        if ConfigManager.EWMA_CONFIG_PATH.exists():
            with open(ConfigManager.EWMA_CONFIG_PATH, 'r', encoding='utf-8') as f:
                loaded = yaml.safe_load(f)
                if loaded:
                    return loaded
        return dict(ConfigManager.DEFAULT_EWMA_CONFIG)

    @staticmethod
    def load_cusum_defaults() -> Dict[str, Any]:
        """加载CUSUM默认配置"""
        if ConfigManager.CUSUM_CONFIG_PATH.exists():
            with open(ConfigManager.CUSUM_CONFIG_PATH, 'r', encoding='utf-8') as f:
                loaded = yaml.safe_load(f)
                if loaded:
                    return loaded
        return dict(ConfigManager.DEFAULT_CUSUM_CONFIG)