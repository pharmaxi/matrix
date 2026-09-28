# Shim: sources.config 透传到项目根 config
import sys
import importlib.util
from pathlib import Path

_root_dir = str(Path(__file__).parent.parent)
if _root_dir not in sys.path:
    sys.path.insert(0, _root_dir)

# 用 importlib 直接加载根目录的 config 模块（避免与自身名称冲突）
_spec = importlib.util.spec_from_file_location("_root_config", str(Path(_root_dir) / "config.py"))
_config_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_config_module)

# 将根config的所有公开属性复制到当前模块命名空间
for _attr_name in dir(_config_module):
    if not _attr_name.startswith('_'):
        globals()[_attr_name] = getattr(_config_module, _attr_name)

__all__ = [k for k in dir(_config_module) if not k.startswith('_')]
