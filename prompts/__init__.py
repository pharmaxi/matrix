from pathlib import Path
import yaml

_PROMPTS_DIR = Path(__file__).parent

_cache = None


def _load_all() -> dict:
    global _cache
    if _cache is not None:
        return _cache
    yaml_file = _PROMPTS_DIR / "report_prompts.yaml"
    with open(yaml_file, "r", encoding="utf-8") as f:
        _cache = yaml.safe_load(f)
    return _cache


def load_prompt(category: str, key: str) -> str:
    data = _load_all()
    return data.get(category, {}).get(key, "")


def load_prompt_template(category: str, key: str) -> str:
    return load_prompt(category, key)


def clear_cache():
    global _cache
    _cache = None
