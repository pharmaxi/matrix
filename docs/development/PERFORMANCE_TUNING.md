# PharmaIntel 性能调优指南

本文档提供 PharmaIntel 仿制药情报平台的性能基准测试方法、资源配置优化、数据库优化和缓存优化策略。

---

## 目录

1. [性能基准测试](#1-性能基准测试)
2. [资源配置优化](#2-资源配置优化)
3. [数据库优化](#3-数据库优化)
4. [缓存优化](#4-缓存优化)
5. [网络和并发优化](#5-网络和并发优化)
6. [监控和告警](#6-监控和告警)

---

## 1. 性能基准测试

### 1.1 性能指标定义

| 指标 | 说明 | 目标值 |
|------|------|--------|
| 响应时间 | 从请求到响应的时间 | < 60s（完整查询） |
| 吞吐量 | 单位时间处理的请求数 | > 100 req/min |
| 并发数 | 同时处理的请求数 | > 10 |
| 错误率 | 失败请求占比 | < 1% |
| 资源利用率 | CPU/内存使用率 | < 80% |

### 1.2 基准测试工具

#### Apache Bench (ab)

```bash
# 安装
sudo apt install apache2-utils

# 健康检查端点测试
ab -n 1000 -c 10 http://localhost:18765/health

# API 端点测试
ab -n 100 -c 5 -p query.json -T application/json http://localhost:18765/query
```

#### wrk

```bash
# 安装
sudo apt install wrk

# 基本测试
wrk -t4 -c100 -d30s http://localhost:18765/health

# 带 Lua 脚本的 POST 测试
wrk -t4 -c10 -d30s -s post_query.lua http://localhost:18765/query
```

```lua
-- post_query.lua
wrk.method = "POST"
wrk.headers["Content-Type"] = "application/json"
wrk.body = '{"drug_name": "metformin"}'
```

#### Locust

```python
# locustfile.py
from locust import HttpUser, task, between

class PharmaIntelUser(HttpUser):
    wait_time = between(1, 3)
    
    @task(3)
    def health_check(self):
        self.client.get("/health")
    
    @task(1)
    def query_drug(self):
        self.client.post("/query", json={
            "drug_name": "metformin"
        })
    
    @task(1)
    def get_sources(self):
        self.client.get("/api/sources")
```

```bash
# 运行 Locust
locust -f locustfile.py --host http://localhost:18765
```

### 1.3 性能测试脚本

```python
#!/usr/bin/env python3
"""
performance_test.py - 性能基准测试脚本
"""

import asyncio
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

import httpx

BASE_URL = "http://localhost:18765"
TEST_DRUGS = ["metformin", "aspirin", "ibuprofen", "omeprazole", "simvastatin"]

async def test_health_check(client: httpx.AsyncClient, iterations: int = 100):
    """测试健康检查端点"""
    times = []
    
    for _ in range(iterations):
        start = time.time()
        response = await client.get(f"{BASE_URL}/health")
        elapsed = time.time() - start
        times.append(elapsed)
        
        if response.status_code != 200:
            print(f"健康检查失败: {response.status_code}")
    
    return {
        "endpoint": "/health",
        "iterations": iterations,
        "avg_time": statistics.mean(times),
        "min_time": min(times),
        "max_time": max(times),
        "p50": statistics.median(times),
        "p95": sorted(times)[int(len(times) * 0.95)],
        "p99": sorted(times)[int(len(times) * 0.99)],
    }

async def test_query_endpoint(client: httpx.AsyncClient, concurrent: int = 5):
    """测试查询端点"""
    times = []
    errors = 0
    
    async def single_query(drug_name: str):
        nonlocal errors
        start = time.time()
        try:
            response = await client.post(
                f"{BASE_URL}/query",
                json={"drug_name": drug_name},
                timeout=120.0
            )
            elapsed = time.time() - start
            times.append(elapsed)
            
            if response.status_code != 200:
                errors += 1
                
        except Exception as e:
            errors += 1
            print(f"查询错误: {e}")
    
    start_total = time.time()
    
    tasks = []
    for drug in TEST_DRUGS * (concurrent // len(TEST_DRUGS) + 1):
        tasks.append(single_query(drug))
        if len(tasks) >= concurrent:
            await asyncio.gather(*tasks)
            tasks = []
    
    if tasks:
        await asyncio.gather(*tasks)
    
    total_time = time.time() - start_total
    
    return {
        "endpoint": "/query",
        "concurrent": concurrent,
        "total_requests": len(times) + errors,
        "successful": len(times),
        "errors": errors,
        "total_time": total_time,
        "throughput": len(times) / total_time if total_time > 0 else 0,
        "avg_time": statistics.mean(times) if times else 0,
        "p50": statistics.median(times) if times else 0,
        "p95": sorted(times)[int(len(times) * 0.95)] if len(times) > 5 else 0,
    }

async def test_sources_check(client: httpx.AsyncClient, iterations: int = 50):
    """测试数据源检查端点"""
    times = []
    
    for _ in range(iterations):
        start = time.time()
        response = await client.get(f"{BASE_URL}/api/sources/check", timeout=60.0)
        elapsed = time.time() - start
        times.append(elapsed)
    
    return {
        "endpoint": "/api/sources/check",
        "iterations": iterations,
        "avg_time": statistics.mean(times),
        "min_time": min(times),
        "max_time": max(times),
        "p50": statistics.median(times),
    }

async def run_performance_test():
    """运行完整性能测试"""
    print("=" * 60)
    print("PharmaIntel 性能基准测试")
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    
    async with httpx.AsyncClient() as client:
        print("\n1. 健康检查端点测试...")
        health_result = await test_health_check(client, 100)
        print(f"   平均响应时间: {health_result['avg_time']*1000:.2f}ms")
        print(f"   P95 响应时间: {health_result['p95']*1000:.2f}ms")
        
        print("\n2. 数据源检查端点测试...")
        sources_result = await test_sources_check(client, 10)
        print(f"   平均响应时间: {sources_result['avg_time']:.2f}s")
        
        print("\n3. 查询端点测试...")
        query_result = await test_query_endpoint(client, concurrent=3)
        print(f"   成功请求: {query_result['successful']}")
        print(f"   错误请求: {query_result['errors']}")
        print(f"   吞吐量: {query_result['throughput']:.2f} req/s")
        print(f"   平均响应时间: {query_result['avg_time']:.2f}s")
    
    results = {
        "timestamp": datetime.now().isoformat(),
        "health_check": health_result,
        "sources_check": sources_result,
        "query": query_result,
    }
    
    output_file = Path("output/performance_test_report.json")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2, default=str)
    
    print(f"\n测试报告已保存: {output_file}")
    
    return results

if __name__ == "__main__":
    asyncio.run(run_performance_test())
```

### 1.4 性能基准参考值

| 场景 | 指标 | 开发环境 | 生产环境 |
|------|------|----------|----------|
| 健康检查 | 响应时间 | < 10ms | < 5ms |
| 数据源状态 | 响应时间 | < 15s | < 10s |
| 单数据源查询 | 响应时间 | < 30s | < 20s |
| 完整查询 | 响应时间 | < 90s | < 60s |
| 并发查询 | 吞吐量 | > 2 req/min | > 5 req/min |
| 错误率 | 百分比 | < 5% | < 1% |

---

## 2. 资源配置优化

### 2.1 Docker 资源限制

#### docker-compose.prod.yml 配置

```yaml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: "2.0"
          memory: 2G
        reservations:
          cpus: "0.5"
          memory: 512M
```

#### 资源限制说明

| 服务 | CPU 限制 | 内存限制 | 说明 |
|------|----------|----------|------|
| backend | 2.0 核 | 2GB | 主要计算服务 |
| frontend | 0.5 核 | 512MB | 静态文件服务 |
| redis | 1.0 核 | 256MB | 缓存服务 |
| nginx | 0.5 核 | 128MB | 反向代理 |

### 2.2 Python 进程优化

#### uvicorn 配置

```python
# 启动参数优化
uvicorn.run(
    app,
    host="0.0.0.0",
    port=18765,
    workers=2,              # 工作进程数（CPU 核心数）
    limit_concurrency=100,  # 最大并发连接
    timeout_keep_alive=30,  # Keep-alive 超时
    backlog=2048,           # 连接队列大小
)
```

#### 环境变量优化

```bash
# Python 优化
export PYTHONOPTIMIZE=1           # 启用优化
export PYTHONDONTWRITEBYTECODE=1  # 不生成 .pyc
export PYTHONUNBUFFERED=1         # 不缓冲输出

# 内存分配优化
export MALLOC_ARENA_MAX=2         # 限制内存分配区
export MALLOC_MMAP_THRESHOLD_=131072
```

### 2.3 系统参数优化

#### Linux 内核参数

```bash
# /etc/sysctl.conf

# 网络优化
net.core.somaxconn = 65535
net.core.netdev_max_backlog = 65535
net.ipv4.tcp_max_syn_backlog = 65535
net.ipv4.tcp_fin_timeout = 30
net.ipv4.tcp_keepalive_time = 300
net.ipv4.tcp_keepalive_probes = 5
net.ipv4.tcp_keepalive_intvl = 15

# 文件描述符
fs.file-max = 1000000

# 内存
vm.swappiness = 10
vm.dirty_ratio = 60
vm.dirty_background_ratio = 30
```

```bash
# 应用配置
sudo sysctl -p
```

#### 文件描述符限制

```bash
# /etc/security/limits.conf
* soft nofile 65535
* hard nofile 65535
* soft nproc 65535
* hard nproc 65535
```

### 2.4 内存优化

#### 内存使用分析

```python
# memory_profile.py
import tracemalloc
import sys

tracemalloc.start()

# 运行代码
from main import run_query_pipeline
result = run_query_pipeline("metformin")

# 获取内存快照
snapshot = tracemalloc.take_snapshot()
top_stats = snapshot.statistics('lineno')

for stat in top_stats[:10]:
    print(stat)
```

#### 内存优化建议

| 优化项 | 方法 | 效果 |
|--------|------|------|
| 减少大对象 | 使用生成器 | 减少内存峰值 |
| 及时释放 | 显式 del | 加速 GC |
| 连接池 | 复用连接 | 减少连接开销 |
| 缓存策略 | LRU 淘汰 | 控制内存增长 |

---

## 3. 数据库优化

### 3.1 SQLite 配置优化

#### 连接配置

```python
# db.py 优化配置
conn = sqlite3.connect(
    db_path,
    timeout=30.0,              # 连接超时
    check_same_thread=False,   # 多线程访问
    isolation_level=None       # 自动提交模式
)

# PRAGMA 优化
conn.execute("PRAGMA journal_mode=WAL")       # WAL 模式
conn.execute("PRAGMA synchronous=NORMAL")     # 同步模式
conn.execute("PRAGMA cache_size=10000")       # 缓存页数
conn.execute("PRAGMA temp_store=MEMORY")      # 临时存储在内存
conn.execute("PRAGMA mmap_size=268435456")    # 内存映射大小 (256MB)
conn.execute("PRAGMA page_size=4096")         # 页大小
conn.execute("PRAGMA busy_timeout=30000")     # 忙等待超时
```

#### PRAGMA 参数说明

| 参数 | 推荐值 | 说明 |
|------|--------|------|
| journal_mode | WAL | 写前日志，提高并发 |
| synchronous | NORMAL | 平衡性能和安全 |
| cache_size | 10000 | 缓存页数（约 40MB） |
| temp_store | MEMORY | 临时表存内存 |
| mmap_size | 268435456 | 内存映射大小 |
| busy_timeout | 30000 | 锁等待超时(ms) |

### 3.2 索引优化

#### 现有索引

```sql
-- 查询表索引
CREATE INDEX idx_products_query ON products(query_id);
CREATE INDEX idx_queries_drug ON queries(drug_name);
CREATE INDEX idx_queries_source ON queries(source);
CREATE INDEX idx_queries_fetched_at ON queries(fetched_at);
CREATE INDEX idx_queries_is_nda ON queries(is_nda);
CREATE INDEX idx_products_brand_name ON products(brand_name);
CREATE INDEX idx_products_manufacturer ON products(manufacturer);
CREATE INDEX idx_products_application_no ON products(application_no);
CREATE INDEX idx_queries_drug_source ON queries(drug_name, source);
CREATE INDEX idx_queries_drug_nda ON queries(drug_name, is_nda);
```

#### 索引使用分析

```sql
-- 分析查询计划
EXPLAIN QUERY PLAN SELECT * FROM queries WHERE drug_name = 'metformin';

-- 分析索引使用
ANALYZE;

-- 查看统计信息
SELECT * FROM sqlite_stat1;
```

### 3.3 查询优化

#### 优化查询语句

```python
# 不推荐：多次查询
for drug in drugs:
    result = db.get_query_by_drug(drug)

# 推荐：批量查询
def get_drugs_batch(drug_names: list) -> dict:
    placeholders = ','.join('?' * len(drug_names))
    query = f"""
        SELECT * FROM queries 
        WHERE drug_name IN ({placeholders})
        ORDER BY fetched_at DESC
    """
    with self._pool.get_connection() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, drug_names).fetchall()
        return [dict(r) for r in rows]
```

#### 分页查询

```python
def get_queries_paginated(page: int, page_size: int = 50) -> dict:
    offset = (page - 1) * page_size
    
    with self._pool.get_connection() as conn:
        conn.row_factory = sqlite3.Row
        
        total = conn.execute(
            "SELECT COUNT(*) FROM queries"
        ).fetchone()[0]
        
        rows = conn.execute("""
            SELECT * FROM queries
            ORDER BY fetched_at DESC
            LIMIT ? OFFSET ?
        """, (page_size, offset)).fetchall()
        
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": [dict(r) for r in rows]
        }
```

### 3.4 数据库维护

```bash
# 定期执行 VACUUM（优化空间）
sqlite3 data/pharmaintel.db "VACUUM;"

# 更新统计信息
sqlite3 data/pharmaintel.db "ANALYZE;"

# 重建索引
sqlite3 data/pharmaintel.db "REINDEX;"

# 检查完整性
sqlite3 data/pharmaintel.db "PRAGMA integrity_check;"

# 检查碎片
sqlite3 data/pharmaintel.db "PRAGMA freelist_count;"
```

---

## 4. 缓存优化

### 4.1 缓存架构

```
┌─────────────────────────────────────────────────────────────┐
│                        缓存架构                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│   请求 ──→ 内存缓存 (LRU) ──→ Redis (可选) ──→ 数据源      │
│              │                    │                         │
│              │                    │                         │
│              ▼                    ▼                         │
│          热数据               持久化缓存                     │
│          (快速访问)           (分布式共享)                   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 4.2 内存缓存配置

```python
# config.py 缓存配置
CACHE_ENABLED = True
CACHE_TYPE = "memory"        # memory / redis
CACHE_TTL = 300              # 默认 TTL (秒)
CACHE_MAX_SIZE = 1000        # 最大缓存条目
```

```python
# cache_manager.py 优化
class CacheManager:
    def __init__(self, max_size: int = 1000, default_ttl: int = 300):
        self._cache: OrderedDict = OrderedDict()
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._tags: Dict[str, set] = defaultdict(set)
        self._lock = threading.RLock()
    
    def get(self, key: str) -> Tuple[Any, bool]:
        with self._lock:
            if key not in self._cache:
                return None, False
            
            entry = self._cache[key]
            if entry['expires_at'] < time.time():
                self._delete_entry(key)
                return None, False
            
            self._cache.move_to_end(key)
            return entry['value'], True
```

### 4.3 Redis 缓存配置

#### Redis 安装和配置

```bash
# 安装 Redis
sudo apt install redis-server

# 配置文件 /etc/redis/redis.conf
maxmemory 256mb
maxmemory-policy allkeys-lru
save ""  # 禁用持久化（可选）
```

#### 应用配置

```python
# config.py
REDIS_URL = "redis://localhost:6379/0"

# cache_manager.py
import redis.asyncio as redis

class RedisCacheManager:
    def __init__(self, redis_url: str):
        self._redis = redis.from_url(redis_url)
    
    async def get(self, key: str) -> Tuple[Any, bool]:
        value = await self._redis.get(key)
        if value:
            return json.loads(value), True
        return None, False
    
    async def set(self, key: str, value: Any, ttl: int = 300):
        await self._redis.setex(key, ttl, json.dumps(value))
```

### 4.4 缓存策略

#### 缓存键设计

```python
# 查询缓存键
cache_key = f"query:{source}:{drug_name.lower()}"

# 示例
# query:fda_drugs:metformin
# query:ema:metformin
# query:pubmed:metformin
```

#### TTL 策略

| 数据类型 | TTL | 说明 |
|----------|-----|------|
| 药品基础信息 | 24h | 变化频率低 |
| FDA 数据 | 7d | 相对稳定 |
| EMA 数据 | 7d | 相对稳定 |
| PubMed 数据 | 24h | 可能更新 |
| 健康检查 | 0 | 不缓存 |

#### 缓存预热

```python
async def warmup_cache(drug_names: list):
    """缓存预热"""
    from sources import fda_drugs, ema, pubmed
    
    tasks = []
    for drug in drug_names:
        tasks.extend([
            fda_drugs.query(drug),
            ema.query(drug),
            pubmed.query(drug),
        ])
    
    await asyncio.gather(*tasks, return_exceptions=True)
```

### 4.5 缓存监控

```python
# 缓存统计
def get_cache_stats() -> dict:
    return {
        "enabled": CACHE_ENABLED,
        "type": CACHE_TYPE,
        "size": len(_cache),
        "max_size": CACHE_MAX_SIZE,
        "hits": _hits,
        "misses": _misses,
        "hit_rate": _hits / (_hits + _misses) if (_hits + _misses) > 0 else 0,
        "memory_size": get_memory_size(),
    }
```

---

## 5. 网络和并发优化

### 5.1 并发控制

#### 信号量控制

```python
# server.py 并发控制
SERVER_MAX_CONCURRENT = 10
SERVER_QUERY_TIMEOUT = 45
server_semaphore = asyncio.Semaphore(SERVER_MAX_CONCURRENT)

async def safe_server_query(source_name: str, query_fn, drug_name: str):
    async with server_semaphore:
        result = await asyncio.wait_for(
            query_fn(drug_name),
            timeout=SERVER_QUERY_TIMEOUT
        )
    return result
```

#### 并发参数调优

| 参数 | 默认值 | 推荐范围 | 说明 |
|------|--------|----------|------|
| SERVER_MAX_CONCURRENT | 10 | 5-20 | 最大并发查询 |
| SERVER_QUERY_TIMEOUT | 45s | 30-60s | 单次查询超时 |
| MAX_CONCURRENT_REQUESTS | 5 | 3-10 | 数据源并发 |

### 5.2 HTTP 客户端优化

```python
# 推荐配置
import httpx

async with httpx.AsyncClient(
    timeout=httpx.Timeout(30.0, connect=10.0),
    limits=httpx.Limits(
        max_connections=100,
        max_keepalive_connections=20,
        keepalive_expiry=30.0,
    ),
    http2=True,  # 启用 HTTP/2
) as client:
    response = await client.get(url)
```

### 5.3 连接池配置

```python
# 数据库连接池
class ConnectionPool:
    def __init__(self, db_path: str, pool_size: int = 5):
        self._pool = Queue(maxsize=pool_size)
        for _ in range(pool_size):
            self._pool.put(self._create_connection())
    
    @contextmanager
    def get_connection(self):
        conn = self._pool.get(timeout=30.0)
        try:
            yield conn
        finally:
            self._pool.put(conn)
```

### 5.4 Nginx 优化

```nginx
# nginx.conf 优化配置

worker_processes auto;
worker_rlimit_nofile 65535;

events {
    worker_connections 4096;
    use epoll;
    multi_accept on;
}

http {
    # 连接优化
    keepalive_timeout 65;
    keepalive_requests 1000;
    
    # 缓冲优化
    client_body_buffer_size 16k;
    client_max_body_size 10m;
    
    # 压缩
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types application/json application/javascript text/css;
    
    # 上游连接池
    upstream backend {
        server 127.0.0.1:18765;
        keepalive 32;
    }
    
    server {
        location /api/ {
            proxy_pass http://backend/;
            proxy_http_version 1.1;
            proxy_set_header Connection "";
            
            # 超时配置
            proxy_connect_timeout 60s;
            proxy_send_timeout 300s;
            proxy_read_timeout 300s;
        }
    }
}
```

---

## 6. 监控和告警

### 6.1 性能监控指标

| 指标类别 | 指标名称 | 采集方式 |
|----------|----------|----------|
| 系统资源 | CPU、内存、磁盘、网络 | Prometheus Node Exporter |
| 应用性能 | 响应时间、吞吐量、错误率 | 应用埋点 |
| 数据库 | 查询时间、连接数、锁等待 | SQLite PRAGMA |
| 缓存 | 命中率、内存使用 | 应用 API |

### 6.2 Prometheus 配置

```yaml
# prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'pharmaintel'
    static_configs:
      - targets: ['localhost:18765']
    metrics_path: '/metrics'
    
  - job_name: 'node'
    static_configs:
      - targets: ['localhost:9100']
```

### 6.3 性能告警规则

```yaml
# alert_rules.yml
groups:
  - name: performance
    rules:
      - alert: HighResponseTime
        expr: histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m])) > 30
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "响应时间过长"
          
      - alert: LowThroughput
        expr: rate(http_requests_total[5m]) < 0.5
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "吞吐量过低"
          
      - alert: HighErrorRate
        expr: rate(http_requests_total{status=~"5.."}[5m]) / rate(http_requests_total[5m]) > 0.01
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "错误率过高"
          
      - alert: CacheHitRateLow
        expr: cache_hit_rate < 0.5
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "缓存命中率过低"
```

### 6.4 性能调优检查清单

#### 日常检查

- [ ] 检查响应时间趋势
- [ ] 检查错误率变化
- [ ] 检查缓存命中率
- [ ] 检查资源使用率

#### 周检查

- [ ] 分析慢查询日志
- [ ] 检查数据库大小和增长
- [ ] 检查内存使用趋势
- [ ] 审查告警历史

#### 月检查

- [ ] 执行性能基准测试
- [ ] 对比历史性能数据
- [ ] 评估优化效果
- [ ] 更新性能目标

---

## 相关文档

- [运维手册](./OPERATIONS_MANUAL.md)
- [故障排查指南](./TROUBLESHOOTING.md)
- [配置参数说明](./CONFIGURATION.md)
- [部署指南](./DEPLOYMENT_GUIDE.md)

---

**文档版本**: 1.0  
**最后更新**: 2026-03-31  
**维护者**: PharmaIntel Team
