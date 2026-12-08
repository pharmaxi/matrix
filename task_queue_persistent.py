"""
task_queue_persistent.py — 持久化任务队列（SQLite后端）

解决技术债务 TD-02：内存任务队列重启丢失问题

特性：
- SQLite 持久化存储，重启不丢失
- 自动清理过期任务（默认7天）
- 完全兼容原有 tasks dict 接口
- 支持并发访问（线程安全）

使用方法：
    from task_queue_persistent import PersistentTaskQueue
    
    # 替换原有 tasks = {}
    tasks = PersistentTaskQueue("data/tasks.db")
    
    # 接口与原 dict 完全兼容：
    tasks[task_id] = {"status": "PENDING", ...}
    task = tasks[task_id]
    del tasks[task_id]
    len(tasks)
    for tid, t in tasks.items(): ...
    
迁移说明：
    1. 在 server.py 第198行将 `tasks: dict = {}` 替换为：
       from task_queue_persistent import PersistentTaskQueue
       tasks = PersistentTaskQueue("data/tasks.db")
    2. 无需修改其他代码，接口完全兼容
"""

import sqlite3
import json
import time
import threading
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Iterator, Tuple
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class PersistentTaskQueue:
    """
    持久化任务队列，接口兼容 Python dict。
    
    使用 SQLite 后端存储任务数据，支持：
    - 增删改查（CRUD）
    - 自动过期清理
    - 线程安全
    - 数据完整性保障
    """
    
    def __init__(self, db_path: str = "data/tasks.db", ttl_days: int = 7):
        """
        初始化持久化任务队列。
        
        Args:
            db_path: SQLite数据库文件路径
            ttl_days: 任务保留天数（超过此时间自动清理）
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_days * 24 * 3600
        self._local = threading.local()
        
        # 初始化数据库表
        self._init_db()
        
        # 启动时清理过期任务
        self.cleanup_expired()
        
        logger.info(f"PersistentTaskQueue 初始化完成: {self.db_path} (TTL={ttl_days}天)")
    
    @property
    def _conn(self) -> sqlite3.Connection:
        """线程本地连接（每个线程独立连接）"""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(
                str(self.db_path),
                timeout=30.0,
                check_same_thread=False,
                isolation_level=None  # 自动提交模式
            )
            self._local.conn.row_factory = sqlite3.Row
            # 启用 WAL 模式提升并发性能
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA synchronous=NORMAL")
        
        return self._local.conn
    
    def _init_db(self) -> None:
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    data TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    status TEXT DEFAULT 'PENDING'
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_tasks_status 
                ON tasks(status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_tasks_created_at 
                ON tasks(created_at)
            """)
            conn.commit()
        finally:
            conn.close()
    
    def __setitem__(self, task_id: str, data: Dict[str, Any]) -> None:
        """创建或更新任务（兼容 dict[task_id] = data）"""
        now = time.time()
        target_status = data.get("status", "PENDING")

        logger.info(f"[PTQ-setitem] 📍 开始写入: task_id={task_id}, target_status={target_status}")

        def _safe_serialize(obj):
            """安全序列化，处理特殊类型"""
            def json_serializer(o):
                if hasattr(o, 'isoformat'):
                    return o.isoformat()
                if isinstance(o, (set, frozenset)):
                    return list(o)
                if callable(o):
                    return f"<callable:{getattr(o, '__name__', 'unknown')}>"
                return str(o)

            try:
                result = json.dumps(obj, ensure_ascii=False, default=json_serializer)
                logger.info(f"[PTQ-serialize] ✅ 序列化成功: 长度={len(result)} 字符")
                return result
            except Exception as e:
                logger.error(f"[PTQ-serialize] ❌ 主序列化失败: {e}", exc_info=True)
                try:
                    safe_data = {
                        "_serialization_error": str(e),
                        "_original_keys": list(obj.keys()) if hasattr(obj, 'keys') else [],
                        "status": obj.get("status", "PENDING"),
                        "message": obj.get("message", ""),
                        "drug_name": obj.get("drug_name", ""),
                    }
                    if target_status and target_status != "PENDING":
                        safe_data["status"] = target_status
                    fallback_result = json.dumps(safe_data, ensure_ascii=False)
                    logger.warning(f"[PTQ-serialize] ⚠️ 使用降级序列化，保留 status={target_status}")
                    return fallback_result
                except Exception as e2:
                    logger.error(f"[PTQ-serialize] ❌ 降级序列化也失败: {e2}", exc_info=True)
                    return json.dumps({"_error": f"序列化完全失败: {e2}", "status": target_status}, ensure_ascii=False)

        data_json = _safe_serialize(data)

        logger.info(f"[PTQ-setitem] 📝 准备执行 SQL: data_json长度={len(data_json)}, status={target_status}")

        try:
            cursor = self._conn.execute("""
                INSERT INTO tasks (task_id, data, created_at, updated_at, status)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    data = excluded.data,
                    updated_at = excluded.updated_at,
                    status = excluded.status
                WHERE tasks.status != 'CANCELLED' OR excluded.status = 'CANCELLED'
            """, (task_id, data_json, now, now, target_status))

            logger.info(f"[PTQ-setitem] ✅ SQL 执行成功: rowcount={cursor.rowcount}")

            verify_row = self._conn.execute(
                "SELECT status, length(data) as data_len FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()

            if verify_row:
                logger.info(f"[PTQ-setitem] 🔍 数据库验证: db_status={verify_row['status']}, data_len={verify_row['data_len']}")
                if verify_row['status'] != target_status:
                    logger.error(f"[PTQ-setitem] ❌❌ 数据库状态不匹配! expected={target_status}, actual={verify_row['status']}")
            else:
                logger.error(f"[PTQ-setitem] ❌ 验证查询未找到记录: task_id={task_id}")

        except Exception as sql_err:
            logger.error(f"[PTQ-setitem] ❌ SQL 执行失败: {sql_err}", exc_info=True)
            raise
    
    def __getitem__(self, task_id: str) -> Dict[str, Any]:
        """获取任务数据（兼容 dict[task_id]）"""
        row = self._conn.execute(
            "SELECT data FROM tasks WHERE task_id = ?", (task_id,)
        ).fetchone()
        
        if not row:
            raise KeyError(f"Task '{task_id}' not found")
        
        return json.loads(row['data'])
    
    def __delitem__(self, task_id: str) -> None:
        """删除任务（兼容 del dict[task_id]）"""
        cursor = self._conn.execute(
            "DELETE FROM tasks WHERE task_id = ?", (task_id,)
        )
        if cursor.rowcount == 0:
            raise KeyError(f"Task '{task_id}' not found")
    
    def __contains__(self, task_id: str) -> bool:
        """检查任务是否存在（兼容 task_id in dict）"""
        row = self._conn.execute(
            "SELECT 1 FROM tasks WHERE task_id = ? LIMIT 1", (task_id,)
        ).fetchone()
        return row is not None
    
    def __len__(self) -> int:
        """返回任务总数（兼容 len(dict)）"""
        row = self._conn.execute("SELECT COUNT(*) as cnt FROM tasks").fetchone()
        return row['cnt']
    
    def __iter__(self) -> Iterator[str]:
        """迭代所有任务ID（兼容 for task_id in dict）"""
        rows = self._conn.execute("SELECT task_id FROM tasks").fetchall()
        return (row['task_id'] for row in rows)
    
    def items(self) -> Iterator[Tuple[str, Dict[str, Any]]]:
        """返回 (task_id, data) 对（兼容 dict.items()）"""
        rows = self._conn.execute(
            "SELECT task_id, data FROM tasks ORDER BY created_at DESC"
        ).fetchall()
        for row in rows:
            yield row['task_id'], json.loads(row['data'])
    
    def values(self) -> Iterator[Dict[str, Any]]:
        """返回所有任务数据（兼容 dict.values()）"""
        rows = self._conn.execute(
            "SELECT data FROM tasks ORDER BY created_at DESC"
        ).fetchall()
        for row in rows:
            yield json.loads(row['data'])
    
    def keys(self) -> Iterator[str]:
        """返回所有任务ID（兼容 dict.keys()）"""
        return self.__iter__()
    
    def get(self, task_id: str, default: Any = None) -> Optional[Dict[str, Any]]:
        """安全获取任务（兼容 dict.get()）"""
        try:
            return self.__getitem__(task_id)
        except KeyError:
            return default
    
    def update(self, task_id: str, **kwargs) -> None:
        logger.info(f"[PTQ-update] 📍 开始更新任务: task_id={task_id}, kwargs={list(kwargs.keys())}")

        row = self._conn.execute(
            "SELECT data FROM tasks WHERE task_id = ?", (task_id,)
        ).fetchone()

        if not row:
            raise KeyError(f"Task '{task_id}' not found")

        existing = json.loads(row['data'])
        if existing.get('status') == 'CANCELLED':
            return
        logger.info(f"[PTQ-update] 📥 读取到现有数据: keys={list(existing.keys())}, current_status={existing.get('status')}")

        target_status = kwargs.get('status')

        existing.update(kwargs)
        existing['updated_at'] = time.time()

        logger.info(f"[PTQ-update] 📤 合并后数据: keys={list(existing.keys())}, new_status={existing.get('status')}")

        if target_status and existing.get('status') != target_status:
            logger.warning(f"[PTQ-update] ⚠️ status 未正确合并，手动修正: {existing.get('status')} -> {target_status}")
            existing['status'] = target_status

        try:
            self.__setitem__(task_id, existing)
            logger.info(f"[PTQ-update] ✅ __setitem__ 调用成功完成")

            verification = self.get(task_id)
            if verification.get('status') == 'CANCELLED':
                return
            logger.info(f"[PTQ-update] 🔍 写入验证: status={verification.get('status')}, has_result={'result' in verification}")

            if target_status is not None and verification.get('status') != target_status:
                logger.error(f"[PTQ-update] ❌❌ 状态更新最终验证失败: expected={target_status}, actual={verification.get('status')}")
                try:
                    self._conn.execute(
                        "UPDATE tasks SET status=?, updated_at=? WHERE task_id=?",
                        (target_status, time.time(), task_id)
                    )
                    logger.info(f"[PTQ-update] ✅ 直接 SQL 更新 status 成功: {target_status}")
                except Exception as direct_sql_err:
                    logger.error(f"[PTQ-update] ❌ 直接 SQL 更新也失败: {direct_sql_err}", exc_info=True)
                    raise RuntimeError(f"Status update failed via all methods: expected {target_status}, got {verification.get('status')}")
        except Exception as e:
            logger.error(f"[PTQ-update] ❌ __setitem__ 失败: {e}", exc_info=True)
            raise
    
    def cancel(self, task_id: str) -> Dict[str, Any]:
        """Atomically cancel an active task; terminal states are preserved."""
        now = time.time()
        self._conn.execute(
            "UPDATE tasks SET status='CANCELLED', updated_at=?, "
            "data=json_set(data, '$.status', 'CANCELLED', '$.message', '查询已取消', '$.updated_at', ?) "
            "WHERE task_id=? AND status IN ('PENDING', 'RUNNING')",
            (now, now, task_id),
        )
        return self[task_id]

    def cleanup_expired(self) -> int:
        """清理过期任务，返回清理数量"""
        cutoff = time.time() - self.ttl_seconds
        cursor = self._conn.execute(
            "DELETE FROM tasks WHERE updated_at < ? OR created_at < ?",
            (cutoff, cutoff)
        )
        deleted = cursor.rowcount
        if deleted > 0:
            logger.info(f"已清理 {deleted} 个过期任务")
        return deleted
    
    def get_stats(self) -> Dict[str, Any]:
        """获取任务统计信息"""
        stats = {}
        
        # 总数和各状态计数
        row = self._conn.execute("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status='PENDING' THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN status='RUNNING' THEN 1 ELSE 0 END) as running,
                SUM(CASE WHEN status='DONE' THEN 1 ELSE 0 END) as done,
                SUM(CASE WHEN status='ERROR' THEN 1 ELSE 0 END) as error
            FROM tasks
        """).fetchone()
        
        stats = {
            'total': row['total'] or 0,
            'pending': row['pending'] or 0,
            'running': row['running'] or 0,
            'done': row['done'] or 0,
            'error': row['error'] or 0,
        }
        
        # 最近任务
        recent_rows = self._conn.execute("""
            SELECT task_id, status, created_at 
            FROM tasks 
            ORDER BY created_at DESC 
            LIMIT 10
        """).fetchall()
        
        stats['recent_tasks'] = [
            {
                'task_id': r['task_id'],
                'status': r['status'],
                'created_at': r['created_at'],
            }
            for r in recent_rows
        ]
        
        return stats
    
    def close(self) -> None:
        """关闭数据库连接"""
        if hasattr(self._local, 'conn') and self._local.conn:
            self._local.conn.close()
            self._local.conn = None


# 兼容性别名
TaskQueue = PersistentTaskQueue


def migrate_from_dict(old_tasks: Dict[str, Dict], db_path: str = "data/tasks.db") -> PersistentTaskQueue:
    """
    从旧版内存字典迁移数据到持久化队列。
    
    Args:
        old_tasks: 原有的 tasks 字典
        db_path: 新的数据库路径
    
    Returns:
        新的 PersistentTaskQueue 实例（已包含迁移的数据）
    """
    queue = PersistentTaskQueue(db_path)
    
    migrated = 0
    for task_id, data in old_tasks.items():
        queue[task_id] = data
        migrated += 1
    
    logger.info(f"已从内存字典迁移 {migrated} 个任务到持久化存储")
    return queue
