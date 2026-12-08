import json
import logging
from typing import Dict, Any, Optional
from pathlib import Path
from datetime import datetime

from .config import PipelineConfig

logger = logging.getLogger(__name__)


class DataCollector:
    def __init__(self, config: PipelineConfig):
        self.config = config
        self.sources_data_base = config.sources_data_base

    async def collect(self, drug_name: str) -> Dict[str, Dict[str, Any]]:
        collected = {}

        for source_dir, display_name in self.config.source_dirs.items():
            dir_path = self.sources_data_base / source_dir
            if not dir_path.exists():
                continue

            data_file = self._find_latest_data_file(dir_path, drug_name)

            if data_file and data_file.exists():
                try:
                    with open(data_file, "r", encoding="utf-8") as f:
                        data = json.load(f)

                    collected[source_dir] = {
                        "data": data,
                        "path": str(data_file),
                        "size_kb": round(data_file.stat().st_size / 1024, 2),
                        "display_name": display_name,
                        "collected_at": datetime.fromtimestamp(
                            data_file.stat().st_mtime
                        ).isoformat(),
                    }

                except Exception as e:
                    logger.warning(f"[DataCollector] 读取{source_dir}数据失败: {e}")

        logger.info(f"[DataCollector] 收集到 {len(collected)} 个数据源的数据")
        return collected

    def _find_latest_data_file(self, directory: Path, drug_name: str) -> Optional[Path]:
        pattern = f"{drug_name}*.json"
        files = sorted(
            directory.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True
        )
        return files[0] if files else None

    def build_sources_summary(self, collected: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "total_sources_found": len(collected),
            "sources_with_data": [k for k, v in collected.items() if v.get("data")],
            "total_data_size_kb": sum(
                v.get("size_kb", 0) for v in collected.values()
            ),
        }
