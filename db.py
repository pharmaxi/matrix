"""
db.py — 结构化数据库（SQLite）- 性能优化版 + 安全防护

用途：每次查询结果持久化存储，方便后续查询和分析。
位置：data/pharmaintel.db（项目根目录的 data/ 下）

性能优化：
  - 连接池管理（线程安全）
  - 索引优化（queries, products 表）
  - 查询超时控制
  - 批量操作优化
  - 数据库备份/恢复功能

安全防护：
  - 所有查询使用参数化查询（防止 SQL 注入）
  - SQL 注入模式检测
  - 可疑查询日志记录
  - 输入参数验证

数据流：
  main.py run_query_pipeline()
    → db.save_query(drug_name, source, result_dict)
    → SQLite 持久落盘

查询示例：
  python -c "from db import Database; db = Database(); print(db.get_all_queries())"
"""

import json
import sqlite3
import os
import shutil
import threading
import time
import re
import logging
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional, Any, List, Dict, Tuple
from queue import Queue, Empty

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent / "data" / "pharmaintel.db"

DEFAULT_POOL_SIZE = 5
DEFAULT_TIMEOUT = 30.0

SQL_INJECTION_PATTERNS = [
    r"('\s*(or|and)\s*('|\"|[0-9]|true|false|null))",
    r"(union\s+(all\s+)?select)",
    r"(;\s*(drop|delete|truncate|update|insert|alter)\s)",
    r"(--\s*$|#\s*$)",
    r"(/\*.*\*/)",
    r"(exec\s*\(|execute\s*\()",
    r"(xp_cmdshell|sp_executesql)",
    r"(waitfor\s+delay|benchmark\s*\()",
    r"(load_file\s*\(|into\s+outfile)",
    r"('\s*;\s*--)",
    r"(\|\|.*select)",
    r"(concat\s*\(|group_concat\s*\()",
    r"(information_schema|sysobjects|syscolumns)",
    r"(char\s*\(|chr\s*\()",
]

suspicious_queries: List[Dict[str, Any]] = []


def detect_sql_injection(value: str) -> Tuple[bool, Optional[str]]:
    if not value:
        return False, None
    
    for pattern in SQL_INJECTION_PATTERNS:
        match = re.search(pattern, value, re.IGNORECASE)
        if match:
            return True, f"检测到 SQL 注入模式: {match.group()}"
    
    return False, None


def log_suspicious_query(query: str, params: tuple, reason: str) -> None:
    entry = {
        "query": query[:500],
        "params": str(params)[:200] if params else None,
        "reason": reason,
        "timestamp": time.time(),
    }
    suspicious_queries.append(entry)
    
    if len(suspicious_queries) > 1000:
        suspicious_queries.pop(0)
    
    logger.warning(f"[SQL 安全警告] {reason}")


def validate_db_input(value: str, field_name: str = "input") -> Tuple[bool, str]:
    if value is None:
        return True, ""
    
    if not isinstance(value, str):
        value = str(value)
    
    is_injection, pattern = detect_sql_injection(value)
    if is_injection:
        log_suspicious_query("", (value,), f"字段 {field_name} 包含可疑模式: {pattern}")
        return False, f"字段 {field_name} 包含非法字符"
    
    return True, ""


def get_suspicious_queries(limit: int = 100) -> List[Dict[str, Any]]:
    return suspicious_queries[-limit:]


def _ensure_db():
    """确保 data/ 目录和数据库存在"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


class ConnectionPool:
    """
    线程安全的 SQLite 连接池。
    
    特性：
      - 连接复用，减少开销
      - 线程安全
      - 自动超时回收
      - 支持上下文管理器
    """
    
    def __init__(self, db_path: str, pool_size: int = DEFAULT_POOL_SIZE, timeout: float = DEFAULT_TIMEOUT):
        self.db_path = db_path
        self.pool_size = pool_size
        self.timeout = timeout
        self._pool: Queue = Queue(maxsize=pool_size)
        self._lock = threading.Lock()
        self._created_connections = 0
        
        for _ in range(pool_size):
            self._pool.put(self._create_connection())
    
    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.db_path,
            timeout=self.timeout,
            check_same_thread=False,
            isolation_level=None
        )
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=10000")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA mmap_size=268435456")
        with self._lock:
            self._created_connections += 1
        return conn

    def _is_connection_alive(self, conn: sqlite3.Connection) -> bool:
        try:
            conn.execute("SELECT 1")
            return True
        except Exception:
            return False

    def _replace_connection(self, conn: sqlite3.Connection) -> sqlite3.Connection:
        try:
            conn.close()
        except Exception:
            pass
        with self._lock:
            self._created_connections -= 1
        return self._create_connection()

    @contextmanager
    def get_connection(self):
        conn = None
        try:
            conn = self._pool.get(timeout=self.timeout)
            if not self._is_connection_alive(conn):
                conn = self._replace_connection(conn)
            yield conn
        except Empty:
            raise TimeoutError(
                f"连接池耗尽：在 {self.timeout}s 内无法获取数据库连接"
            )
        finally:
            if conn is not None:
                try:
                    self._pool.put(conn, timeout=1.0)
                except Exception:
                    try:
                        conn.close()
                        with self._lock:
                            self._created_connections -= 1
                    except Exception:
                        pass

    def health_check(self) -> Dict[str, Any]:
        healthy = 0
        unhealthy = 0
        temp_conns = []

        while not self._pool.empty():
            try:
                conn = self._pool.get_nowait()
                if self._is_connection_alive(conn):
                    healthy += 1
                    temp_conns.append(conn)
                else:
                    unhealthy += 1
                    try:
                        conn.close()
                    except Exception:
                        pass
                    with self._lock:
                        self._created_connections -= 1
            except Exception:
                break

        for conn in temp_conns:
            try:
                self._pool.put(conn, timeout=1.0)
            except Exception:
                try:
                    conn.close()
                    with self._lock:
                        self._created_connections -= 1
                except Exception:
                    pass

        while self._pool.qsize() < self.pool_size and self._created_connections < self.pool_size:
            try:
                new_conn = self._create_connection()
                self._pool.put(new_conn, timeout=1.0)
            except Exception:
                break

        return {
            "healthy": healthy,
            "unhealthy": unhealthy,
            "pool_size": self.pool_size,
            "active_connections": self._created_connections,
        }
    
    def close_all(self):
        """关闭所有连接"""
        while not self._pool.empty():
            try:
                conn = self._pool.get_nowait()
                conn.close()
            except Exception:
                pass
        with self._lock:
            self._created_connections = 0
    
    @property
    def active_connections(self) -> int:
        """返回活跃连接数"""
        with self._lock:
            return self._created_connections


class Database:
    """
    结构化 SQLite 数据库封装 - 性能优化版。

    表结构：
      queries         — 每次查询记录
      products        — FDA products 列表（每个申请人的规格信息）
      raw_results     — 原始 JSON blob（方便后续扩展字段）

    性能优化：
      - 连接池管理
      - 索引优化
      - 查询超时
      - 批量操作
      - 备份/恢复

    设计原则：
      - 每次查询结果同时写 queries + products两张表
      - products 通过 query_id 关联到 queries
      - 不删历史记录（方便追溯）
    """

    def __init__(
        self, 
        path: str | None = None,
        pool_size: int = DEFAULT_POOL_SIZE,
        timeout: float = DEFAULT_TIMEOUT
    ):
        self.path = str(path or DB_PATH)
        self.timeout = timeout
        _ensure_db()
        self._pool = ConnectionPool(self.path, pool_size, timeout)
        self._init_schema()
        self._create_indexes()

    def _init_schema(self):
        """创建表结构（如已存在则跳过）"""
        with self._pool.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS queries (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_id        TEXT    UNIQUE NOT NULL,
                    drug_name       TEXT    NOT NULL,
                    source          TEXT    NOT NULL,
                    status          TEXT    NOT NULL,
                    brand_name      TEXT,
                    generic_name    TEXT,
                    manufacturer    TEXT,
                    application_no  TEXT,
                    is_nda         INTEGER DEFAULT 0,
                    fetched_at      TEXT    NOT NULL,
                    raw_json        TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_id        TEXT    NOT NULL,
                    brand_name      TEXT,
                    manufacturer    TEXT,
                    application_no  TEXT,
                    ndc_codes       TEXT,
                    route           TEXT,
                    product_type    TEXT,
                    source          TEXT    NOT NULL,
                    FOREIGN KEY (query_id) REFERENCES queries(query_id)
                )
            """)

    def _create_indexes(self):
        """创建性能优化索引"""
        with self._pool.get_connection() as conn:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_products_query ON products(query_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_drug ON queries(drug_name)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_source ON queries(source)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_fetched_at ON queries(fetched_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_is_nda ON queries(is_nda)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_products_brand_name ON products(brand_name)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_products_manufacturer ON products(manufacturer)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_products_application_no ON products(application_no)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_drug_source ON queries(drug_name, source)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_drug_nda ON queries(drug_name, is_nda)")

    @contextmanager
    def _execute(
        self, 
        query: str, 
        params: tuple = (), 
        fetch: bool = False,
        fetch_one: bool = False
    ):
        """执行查询的上下文管理器，带超时控制"""
        start_time = time.time()
        with self._pool.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(query, params)
                if fetch_one:
                    row = cursor.fetchone()
                    yield row
                elif fetch:
                    rows = cursor.fetchall()
                    yield rows
                else:
                    conn.commit()
                    yield cursor
            except sqlite3.Error as e:
                elapsed = time.time() - start_time
                if elapsed >= self.timeout:
                    raise TimeoutError(f"数据库查询超时 ({self.timeout}s): {query[:100]}...")
                raise e

    def save_query(
        self,
        drug_name: str,
        source: str,
        result: dict,
        query_id: str | None = None,
    ) -> str:
        """
        将单数据源查询结果写入数据库。

        Args:
            drug_name: 药名（英文通用名）
            source:    数据源名称，如 "FDA", "FDA Review", "EMA"
            result:    query() 返回的完整 dict
            query_id: 可选；外部指定 query_id（如已存在则更新）

        Returns:
            本次 query_id
        """
        is_valid, error = validate_db_input(drug_name, "drug_name")
        if not is_valid:
            raise ValueError(error)
        
        is_valid, error = validate_db_input(source, "source")
        if not is_valid:
            raise ValueError(error)
        
        import uuid
        query_id = query_id or f"{drug_name}_{source}_{datetime.now().strftime('%Y%m%d%H%M%S')}"

        status  = result.get("status", "unknown")
        openfda = result.get("openfda", {}) if isinstance(result.get("openfda"), dict) else {}
        best    = result

        app_no = best.get("application_number") or ""
        is_nda = 0 if app_no.upper().startswith("ANDA") else 1

        raw_json = json.dumps(result, ensure_ascii=False)

        with self._pool.get_connection() as conn:
            conn.execute("""
                INSERT INTO queries
                    (query_id, drug_name, source, status,
                     brand_name, generic_name, manufacturer,
                     application_no, is_nda, fetched_at, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(query_id) DO UPDATE SET
                    status=excluded.status,
                    raw_json=excluded.raw_json,
                    fetched_at=excluded.fetched_at
            """, (
                query_id,
                drug_name.lower(),
                source,
                status,
                best.get("brand_name") or "",
                best.get("generic_name") or "",
                best.get("manufacturer") or "",
                app_no,
                is_nda,
                datetime.now().isoformat(),
                raw_json,
            ))

            products = result.get("products", [])
            if not products and best.get("brand_name"):
                products = [best]

            for p in products:
                ndc_list = p.get("ndc_codes") or []
                ndc_str  = json.dumps(ndc_list, ensure_ascii=False)

                conn.execute("""
                    INSERT INTO products
                        (query_id, brand_name, manufacturer,
                         application_no, ndc_codes, route, product_type, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    query_id,
                    p.get("brand_name") or "",
                    p.get("manufacturer") or "",
                    p.get("application_number") or "",
                    ndc_str,
                    p.get("route") or "",
                    p.get("product_type") or "",
                    source,
                ))

        return query_id

    def save_batch(
        self,
        drug_name: str,
        all_results: dict[str, dict],
    ) -> str:
        """
        将本次查询的所有数据源结果批量写入数据库（优化版）。

        Args:
            drug_name: 药名
            all_results: {source_name: result_dict}

        Returns:
            本次批次 query_id（格式：drugname_YYYYMMDDHHMMSS）
        """
        is_valid, error = validate_db_input(drug_name, "drug_name")
        if not is_valid:
            raise ValueError(error)
        
        batch_id = f"{drug_name.lower()}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        batch_data = []
        for source, result in all_results.items():
            if isinstance(result, Exception):
                continue
            
            query_id = f"{batch_id}_{source}"
            status = result.get("status", "unknown")
            best = result
            app_no = best.get("application_number") or ""
            is_nda = 0 if app_no.upper().startswith("ANDA") else 1
            raw_json = json.dumps(result, ensure_ascii=False)
            
            batch_data.append({
                "query_id": query_id,
                "source": source,
                "status": status,
                "best": best,
                "app_no": app_no,
                "is_nda": is_nda,
                "raw_json": raw_json,
                "result": result,
            })
        
        with self._pool.get_connection() as conn:
            for data in batch_data:
                conn.execute("""
                    INSERT INTO queries
                        (query_id, drug_name, source, status,
                         brand_name, generic_name, manufacturer,
                         application_no, is_nda, fetched_at, raw_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(query_id) DO UPDATE SET
                        status=excluded.status,
                        raw_json=excluded.raw_json,
                        fetched_at=excluded.fetched_at
                """, (
                    data["query_id"],
                    drug_name.lower(),
                    data["source"],
                    data["status"],
                    data["best"].get("brand_name") or "",
                    data["best"].get("generic_name") or "",
                    data["best"].get("manufacturer") or "",
                    data["app_no"],
                    data["is_nda"],
                    datetime.now().isoformat(),
                    data["raw_json"],
                ))

                products = data["result"].get("products", [])
                if not products and data["best"].get("brand_name"):
                    products = [data["best"]]

                for p in products:
                    ndc_list = p.get("ndc_codes") or []
                    ndc_str = json.dumps(ndc_list, ensure_ascii=False)

                    conn.execute("""
                        INSERT INTO products
                            (query_id, brand_name, manufacturer,
                             application_no, ndc_codes, route, product_type, source)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        data["query_id"],
                        p.get("brand_name") or "",
                        p.get("manufacturer") or "",
                        p.get("application_number") or "",
                        ndc_str,
                        p.get("route") or "",
                        p.get("product_type") or "",
                        data["source"],
                    ))
        
        return batch_id

    def get_all_queries(self, limit: int = 50) -> list[dict]:
        """最近所有查询记录（最新在前）"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM queries
                ORDER BY fetched_at DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [dict(r) for r in rows]

    def get_query_by_drug(self, drug_name: str) -> list[dict]:
        """按药名查所有版本"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM queries
                WHERE drug_name = ?
                ORDER BY fetched_at DESC
            """, (drug_name.lower(),)).fetchall()
            return [dict(r) for r in rows]

    def get_products(self, query_id: str) -> list[dict]:
        """查指定 query_id 下的所有产品"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM products WHERE query_id = ?
            """, (query_id,)).fetchall()
            return [dict(r) for r in rows]

    def get_nda_only(self, drug_name: str) -> dict | None:
        """只取 NDA 原研药结果（忽略 ANDA）"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("""
                SELECT * FROM queries
                WHERE drug_name = ? AND is_nda = 1
                ORDER BY fetched_at DESC
                LIMIT 1
            """, (drug_name.lower(),)).fetchone()
            if row:
                return dict(row)
            return None

    def get_raw(self, query_id: str) -> dict | None:
        """取原始 JSON"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("""
                SELECT raw_json FROM queries WHERE query_id = ?
            """, (query_id,)).fetchone()
            if row and row["raw_json"]:
                return json.loads(row["raw_json"])
            return None

    def list_drugs(self) -> list[str]:
        """列出所有查询过的药名（去重）"""
        with self._pool.get_connection() as conn:
            cur = conn.execute(
                "SELECT DISTINCT drug_name FROM queries ORDER BY fetched_at DESC"
            )
            return [r[0] for r in cur.fetchall()]

    def search_by_source(self, source: str, limit: int = 100) -> list[dict]:
        """按数据源搜索查询记录"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM queries
                WHERE source = ?
                ORDER BY fetched_at DESC
                LIMIT ?
            """, (source, limit)).fetchall()
            return [dict(r) for r in rows]

    def search_by_date_range(
        self, 
        start_date: str, 
        end_date: str, 
        limit: int = 100
    ) -> list[dict]:
        """按日期范围搜索查询记录"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM queries
                WHERE fetched_at >= ? AND fetched_at <= ?
                ORDER BY fetched_at DESC
                LIMIT ?
            """, (start_date, end_date, limit)).fetchall()
            return [dict(r) for r in rows]

    def search_products_by_brand(self, brand_name: str) -> list[dict]:
        """按品牌名搜索产品"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM products
                WHERE brand_name LIKE ?
            """, (f"%{brand_name}%",)).fetchall()
            return [dict(r) for r in rows]

    def search_products_by_manufacturer(self, manufacturer: str) -> list[dict]:
        """按制造商搜索产品"""
        with self._pool.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM products
                WHERE manufacturer LIKE ?
            """, (f"%{manufacturer}%",)).fetchall()
            return [dict(r) for r in rows]

    def backup(self, backup_path: str | None = None) -> str:
        """
        备份数据库到指定路径。

        Args:
            backup_path: 备份文件路径，默认为 data/backups/pharmaintel_YYYYMMDD_HHMMSS.db

        Returns:
            备份文件路径

        Raises:
            IOError: 备份失败时抛出
        """
        if backup_path is None:
            backup_dir = Path(self.path).parent / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = str(backup_dir / f"pharmaintel_{timestamp}.db")
        
        backup_path = Path(backup_path)
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        
        with self._pool.get_connection() as conn:
            backup_conn = sqlite3.connect(str(backup_path))
            try:
                conn.backup(backup_conn)
                backup_conn.close()
            except Exception as e:
                backup_conn.close()
                raise IOError(f"数据库备份失败: {e}")
        
        return str(backup_path)

    def restore(self, backup_path: str) -> bool:
        """
        从备份恢复数据库。

        Args:
            backup_path: 备份文件路径

        Returns:
            恢复是否成功

        Raises:
            FileNotFoundError: 备份文件不存在
            IOError: 恢复失败时抛出
        """
        backup_file = Path(backup_path)
        if not backup_file.exists():
            raise FileNotFoundError(f"备份文件不存在: {backup_path}")
        
        self._pool.close_all()
        
        try:
            db_file = Path(self.path)
            temp_path = db_file.with_suffix(".tmp")
            
            shutil.copy2(backup_file, temp_path)
            
            if db_file.exists():
                db_file.unlink()
            
            temp_path.rename(db_file)
            
            self._pool = ConnectionPool(self.path, DEFAULT_POOL_SIZE, self.timeout)
            
            return True
        except Exception as e:
            raise IOError(f"数据库恢复失败: {e}")

    def vacuum(self) -> None:
        """执行 VACUUM 优化数据库空间"""
        with self._pool.get_connection() as conn:
            conn.execute("VACUUM")

    def analyze(self) -> None:
        """执行 ANALYZE 更新统计信息"""
        with self._pool.get_connection() as conn:
            conn.execute("ANALYZE")

    def get_stats(self) -> dict:
        """获取数据库统计信息"""
        with self._pool.get_connection() as conn:
            stats = {}
            
            queries_count = conn.execute(
                "SELECT COUNT(*) FROM queries"
            ).fetchone()[0]
            stats["total_queries"] = queries_count
            
            products_count = conn.execute(
                "SELECT COUNT(*) FROM products"
            ).fetchone()[0]
            stats["total_products"] = products_count
            
            drugs_count = conn.execute(
                "SELECT COUNT(DISTINCT drug_name) FROM queries"
            ).fetchone()[0]
            stats["unique_drugs"] = drugs_count
            
            sources = conn.execute(
                "SELECT DISTINCT source FROM queries"
            ).fetchall()
            stats["sources"] = [s[0] for s in sources]
            
            db_size = Path(self.path).stat().st_size if Path(self.path).exists() else 0
            stats["db_size_bytes"] = db_size
            stats["db_size_mb"] = round(db_size / (1024 * 1024), 2)
            
            stats["active_connections"] = self._pool.active_connections
            
            return stats

    def close(self) -> None:
        """关闭连接池"""
        self._pool.close_all()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


_db_instance: Database | None = None
_db_lock = threading.Lock()


def get_database(path: str | None = None) -> Database:
    """
    获取全局数据库实例（单例模式）。

    Args:
        path: 数据库路径（可选）

    Returns:
        Database 实例
    """
    global _db_instance
    with _db_lock:
        if _db_instance is None:
            _db_instance = Database(path)
        return _db_instance
