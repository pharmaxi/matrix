"""
循环检测算法 - 防止重复执行相同请求

功能：
1. 基于LRU策略维护请求历史记录
2. 对请求参数进行哈希指纹识别
3. 检测重复/循环请求并自动跳过
4. 支持结果一致性校验（相同参数+相同结果=循环）

使用场景：
- 防止因网络重试导致的重复数据获取
- 避免相同参数的LLM重复调用
- 检测并拦截无限循环的流水线执行
"""

import hashlib
import json
from collections import deque
from datetime import datetime
from typing import Any

from logging_config import get_logger

logger = get_logger(__name__)


class LoopDetector:
    """
    循环检测算法 - 防止重复执行相同请求

    核心机制：
    - 使用deque实现LRU历史记录管理
    - 通过MD5哈希对参数和结果进行指纹化
    - 当相同参数请求超过阈值且最近两次结果一致时判定为循环

    使用示例：
        detector = LoopDetector(max_history=100, max_same_requests=2)

        # 检查是否为循环请求
        is_loop, message = detector.check({"drug": "阿托伐他汀", "source": "fda"})
        if is_loop:
            print(message)  # 跳过重复请求
            return cached_result

        # 执行正常逻辑后记录
        result = fetch_data(params)
        detector.record(params, result)
    """

    def __init__(self, max_history: int = 100, max_same_requests: int = 2):
        """
        初始化循环检测器

        Args:
            max_history: 保留的历史记录数（LRU策略，超出自动淘汰最旧记录）
            max_same_requests: 允许的最大相同请求次数（超过此次触发循环检测）
        """
        self._history: deque[dict] = deque(maxlen=max_history)
        self._max_same_requests = max_same_requests
        self._max_history = max_history

        logger.info(
            "循环检测器初始化完成",
            extra={
                "max_history": max_history,
                "max_same_requests": max_same_requests,
            }
        )

    def check(self, request_params: dict) -> tuple[bool, str | None]:
        """
        检查是否为循环请求

        判定逻辑：
        1. 计算当前请求参数的哈希指纹
        2. 在历史记录中查找相同参数的请求
        3. 如果相同参数请求次数 >= max_same_requests
           且最近两次执行结果完全一致 → 判定为循环

        Args:
            request_params: 请求参数字典

        Returns:
            (is_loop, message) 元组:
                - (True, "跳过重复请求..."): 检测到循环，应跳过此请求
                - (False, None): 正常请求，可以继续执行
        """
        params_hash = self._hash_params(request_params)

        same_requests = [r for r in self._history if r['params_hash'] == params_hash]

        if len(same_requests) >= self._max_same_requests:
            if len(same_requests) >= 2:
                last_result = same_requests[-1].get('result')
                prev_result = same_requests[-2].get('result')

                if last_result == prev_result:
                    logger.info(
                        f"循环检测触发: 参数 {params_hash} 已执行 {len(same_requests)} 次，"
                        f"最近两次结果一致",
                        extra={
                            "params_hash": params_hash,
                            "same_count": len(same_requests),
                            "result_hash": last_result,
                        }
                    )
                    return True, (
                        f"跳过重复请求 (原因: 循环检测, "
                        f"已执行{len(same_requests)}次, "
                        f"参数指纹: {params_hash})"
                    )

        return False, None

    def record(self, request_params: dict, result: Any):
        """
        记录一次请求及其结果

        将请求参数、执行时间、参数哈希和结果哈希存入历史队列。
        当队列满时，最旧的记录会被自动移除（LRU策略）。

        Args:
            request_params: 请求参数字典
            result: 请求执行结果（任意类型）
        """
        params_hash = self._hash_params(request_params)
        result_hash = self._hash_result(result)

        entry = {
            'timestamp': datetime.now().isoformat(),
            'params': request_params,
            'params_hash': params_hash,
            'result': result_hash,
        }

        self._history.append(entry)

        logger.debug(
            "请求已记录到循环检测历史",
            extra={
                "params_hash": params_hash,
                "result_hash": result_hash,
                "history_size": len(self._history),
            }
        )

    def _hash_params(self, params: dict) -> str:
        """
        对请求参数进行MD5哈希

        将参数字典按key排序后序列化为JSON字符串，
        再取MD5哈希的前12位作为指纹。

        Args:
            params: 参数字典

        Returns:
            12位十六进制哈希指纹
        """
        serialized = json.dumps(params, sort_keys=True, ensure_ascii=False)
        return hashlib.md5(serialized.encode('utf-8')).hexdigest()[:12]

    def _hash_result(self, result: Any) -> str:
        """
        对结果进行简化哈希

        将结果转换为字符串后取前100字符进行哈希，
        用于快速比较两次执行的结果是否一致。

        Args:
            result: 任意类型的执行结果

        Returns:
            12位十六进制哈希指纹
        """
        result_str = str(result)[:100] if result else ""
        return hashlib.md5(result_str.encode('utf-8')).hexdigest()[:12]

    @property
    def history_size(self) -> int:
        """当前历史记录数量"""
        return len(self._history)

    @property
    def stats(self) -> dict:
        """
        获取检测器统计信息

        Returns:
            包含配置和历史统计的字典
        """
        param_counts = {}
        for entry in self._history:
            h = entry['params_hash']
            param_counts[h] = param_counts.get(h, 0) + 1

        duplicates = sum(1 for c in param_counts.values() if c > 1)

        return {
            "max_history": self._max_history,
            "max_same_requests": self._max_same_requests,
            "current_history_size": len(self._history),
            "unique_param_hashes": len(param_counts),
            "duplicate_param_count": duplicates,
            "most_frequent_count": max(param_counts.values()) if param_counts else 0,
        }

    def clear(self):
        """清空所有历史记录"""
        self._history.clear()
        logger.info("循环检测器历史记录已清空")
