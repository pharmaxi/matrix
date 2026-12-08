import re
import json
import logging
from typing import Dict, Any
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


class ResultPersister:
    def __init__(self, output_base: Path):
        self.output_base = output_base
        self.output_base.mkdir(parents=True, exist_ok=True)

    def save(self, drug_name: str, result: Dict[str, Any]) -> Path:
        safe_name = re.sub(r'[\\/:*?"<>|]', "_", drug_name)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{safe_name}_llm_analysis_{timestamp}.json"
        output_path = self.output_base / filename

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False, default=str)

        logger.info(f"[ResultPersister] 分析结果已保存: {output_path}")
        return output_path
