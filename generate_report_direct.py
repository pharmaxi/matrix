"""
直接生成报告，跳过交互式输入
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from main import run_query_async

async def main():
    drug_name = "褪黑素颗粒"
    dosage_form = "颗粒剂"
    specification = ""
    
    print(f"正在查询: {drug_name}")
    print(f"剂型: {dosage_form}")
    
    result = await run_query_async(drug_name, dosage_form, specification)
    
    print("\n查询完成!")
    print(f"报告位置: {result.get('report_path', '未知')}")
    
    return result

if __name__ == "__main__":
    result = asyncio.run(main())
