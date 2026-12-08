"""Explicit, bounded public DPD metadata pilot; outputs stay outside Git.

Example: python scripts/health_canada_pilot.py --drug "warfarin sodium"
         --din 02242929 --din 02245618 --out tmp/hc-pilot-new
Name discovery: omit --din. Limits are explicit, no PM PDF download is implied.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("matrix_health_canada_pilot_source", ROOT / "sources/health_canada.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drug", required=True)
    parser.add_argument("--din", action="append", default=[])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--max-products", type=int, default=5)
    parser.add_argument("--request-limit", type=int, default=40)
    args = parser.parse_args()
    if len(args.din) > 10:
        parser.error("at most ten explicit DINs per pilot")
    args.out.mkdir(parents=True, exist_ok=False)
    results = []
    for index, din in enumerate(args.din or [None], 1):
        result = await module.query(args.drug, din=din, max_products=args.max_products,
                                    request_limit=args.request_limit,
                                    raw_output_dir=args.out / f"query-{index:02d}-responses")
        target = args.out / f"query-{index:02d}.json"
        with target.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        results.append({"din": din, "status": result["status"], "products": len(result["products"]),
                        "coverage": result["coverage"], "output": str(target.resolve())})
        print(json.dumps(results[-1], ensure_ascii=False), flush=True)
    return 1 if any(x["status"] == "error" for x in results) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
