# PharmaIntel 故障排查指南

本文档提供 PharmaIntel 仿制药情报平台的常见问题诊断、错误码参考、日志分析技巧和应急处理流程。

---

## 目录

1. [常见问题诊断](#1-常见问题诊断)
2. [错误码参考](#2-错误码参考)
3. [日志分析技巧](#3-日志分析技巧)
4. [数据源故障排查](#4-数据源故障排查)
5. [服务故障排查](#5-服务故障排查)
6. [应急处理流程](#6-应急处理流程)

---

## 1. 常见问题诊断

### 1.1 服务启动失败

#### 症状
- 服务无法启动
- 启动后立即退出
- 端口被占用

#### 诊断步骤

```bash
# 1. 检查端口占用
netstat -tlnp | grep 18765
# 或
lsof -i :18765

# 2. 检查进程状态
ps aux | grep "python server.py"

# 3. 检查日志
tail -100 logs/pharmaintel_error.log

# 4. 检查配置文件
python -c "import config; config.validate_config()"

# 5. 检查依赖
pip check
```

#### 常见原因及解决方案

| 原因 | 解决方案 |
|------|----------|
| 端口被占用 | `kill -9 <PID>` 或修改 PORT 配置 |
| 配置文件错误 | 检查 .env 文件格式 |
| 依赖缺失 | `pip install -r requirements.txt` |
| 权限不足 | `chmod +x scripts/*.sh` |
| 内存不足 | 增加系统内存或调整配置 |

### 1.2 查询超时

#### 症状
- 查询请求长时间无响应
- 任务状态一直为 RUNNING
- 前端显示加载中

#### 诊断步骤

```bash
# 1. 检查任务状态
curl http://localhost:18765/api/stats

# 2. 检查数据源健康状态
curl http://localhost:18765/api/sources/check

# 3. 查看实时日志
tail -f logs/pharmaintel.log | grep -i timeout

# 4. 检查网络连通性
curl -I https://api.fda.gov
curl -I https://www.ema.europa.eu
curl -I https://pubmed.ncbi.nlm.nih.gov

# 5. 检查并发限制
grep "SERVER_MAX_CONCURRENT\|SERVER_QUERY_TIMEOUT" server.py
```

#### 常见原因及解决方案

| 原因 | 解决方案 |
|------|----------|
| 网络问题 | 检查网络连接，配置代理 |
| 数据源响应慢 | 增加超时时间 |
| 并发过高 | 降低并发数 |
| API 限流 | 降低请求频率 |

### 1.3 报告生成失败

#### 症状
- 报告生成报错
- 下载报告为空
- LLM 调用失败

#### 诊断步骤

```bash
# 1. 检查 LLM 配置
curl http://localhost:18765/api/config

# 2. 测试 LLM API 连接
curl -H "Authorization: Bearer $MINIMAX_API_KEY" \
     https://api.minimax.chat/v1/models

# 3. 查看错误日志
grep "LLM\|report\|generate" logs/pharmaintel_error.log

# 4. 检查输出目录权限
ls -la output/

# 5. 检查磁盘空间
df -h
```

#### 常见原因及解决方案

| 原因 | 解决方案 |
|------|----------|
| API Key 无效 | 检查并更新 API Key |
| API 配额用尽 | 等待配额重置或更换 API |
| 输出目录无权限 | `chmod 755 output/` |
| 磁盘空间不足 | 清理磁盘空间 |
| 模板文件缺失 | 检查模板目录 |

### 1.4 数据库错误

#### 症状
- 数据库连接失败
- 查询结果保存失败
- 数据库文件损坏

#### 诊断步骤

```bash
# 1. 检查数据库文件
ls -la data/pharmaintel.db

# 2. 检查数据库完整性
sqlite3 data/pharmaintel.db "PRAGMA integrity_check;"

# 3. 检查数据库锁
fuser data/pharmaintel.db

# 4. 检查数据库大小
du -h data/pharmaintel.db

# 5. 检查 WAL 文件
ls -la data/pharmaintel.db-*
```

#### 常见原因及解决方案

| 原因 | 解决方案 |
|------|----------|
| 数据库被锁定 | 关闭其他连接 |
| 文件权限问题 | `chmod 644 data/pharmaintel.db` |
| 磁盘空间不足 | 清理磁盘空间 |
| 数据库损坏 | 从备份恢复 |

### 1.5 前端无法访问

#### 症状
- 页面无法加载
- API 请求失败
- CORS 错误

#### 诊断步骤

```bash
# 1. 检查前端服务
curl http://localhost/

# 2. 检查后端 API
curl http://localhost:18765/health

# 3. 检查 Nginx 状态
systemctl status nginx
docker-compose ps nginx

# 4. 检查 Nginx 配置
nginx -t

# 5. 检查浏览器控制台
# 打开开发者工具查看错误信息
```

#### 常见原因及解决方案

| 原因 | 解决方案 |
|------|----------|
| Nginx 未启动 | `systemctl start nginx` |
| 配置错误 | 检查 nginx.conf |
| CORS 配置问题 | 检查 allow_origins 配置 |
| 防火墙阻止 | 开放相应端口 |

---

## 2. 错误码参考

### 2.1 HTTP 状态码

| 状态码 | 含义 | 常见原因 |
|--------|------|----------|
| 200 | OK | 请求成功 |
| 400 | Bad Request | 参数格式错误 |
| 404 | Not Found | 资源不存在 |
| 422 | Unprocessable Entity | 参数验证失败 |
| 429 | Too Many Requests | 请求频率超限 |
| 500 | Internal Server Error | 服务器内部错误 |
| 502 | Bad Gateway | 上游服务不可用 |
| 503 | Service Unavailable | 服务暂时不可用 |
| 504 | Gateway Timeout | 上游服务超时 |

### 2.2 应用错误码

#### 参数验证错误 (1xxx)

| 错误码 | 说明 | 解决方案 |
|--------|------|----------|
| `INVALID_DRUG_NAME` | 药品名称无效 | 提供有效的药品通用名 |
| `MISSING_DOSAGE_FORM` | 缺少剂型参数 | 提供剂型参数 |
| `INVALID_DOSAGE_FORM` | 剂型值无效 | 使用有效剂型值 |
| `INVALID_SPECIFICATION` | 规格格式无效 | 使用正确格式（如 500mg） |
| `VALIDATION_ERROR` | 参数验证失败 | 检查 details.errors |

#### 任务相关错误 (2xxx)

| 错误码 | 说明 | 解决方案 |
|--------|------|----------|
| `TASK_NOT_FOUND` | 任务不存在 | 检查 task_id 是否正确 |
| `TASK_EXPIRED` | 任务已过期 | 重新提交查询任务 |
| `TASK_FAILED` | 任务执行失败 | 查看服务器日志 |
| `TASK_TIMEOUT` | 任务执行超时 | 减少查询数据源或重试 |

#### 报告相关错误 (3xxx)

| 错误码 | 说明 | 解决方案 |
|--------|------|----------|
| `REPORT_NOT_FOUND` | 报告文件不存在 | 确认任务已完成 |
| `REPORT_GENERATION_FAILED` | 报告生成失败 | 检查 LLM 配置 |
| `REPORT_DOWNLOAD_ERROR` | 报告下载失败 | 稍后重试 |

#### 数据源错误 (4xxx)

| 错误码 | 说明 | 解决方案 |
|--------|------|----------|
| `SOURCE_UNAVAILABLE` | 数据源不可用 | 稍后重试 |
| `SOURCE_TIMEOUT` | 数据源查询超时 | 稍后重试 |
| `SOURCE_RATE_LIMITED` | 数据源请求受限 | 等待后重试 |
| `SOURCE_AUTH_ERROR` | 数据源认证失败 | 检查 API Key 配置 |

#### 系统错误 (5xxx)

| 错误码 | 说明 | 解决方案 |
|--------|------|----------|
| `INTERNAL_ERROR` | 服务器内部错误 | 联系技术支持 |
| `SERVICE_UNAVAILABLE` | 服务暂时不可用 | 稍后重试 |
| `CONFIGURATION_ERROR` | 系统配置错误 | 检查配置文件 |
| `STORAGE_ERROR` | 存储操作失败 | 检查磁盘空间 |

### 2.3 错误响应格式

```json
{
  "code": "VALIDATION_ERROR",
  "message": "参数验证失败",
  "details": {
    "errors": [
      "药品名称不能为空",
      "剂型格式不正确"
    ]
  }
}
```

---

## 3. 日志分析技巧

### 3.1 日志位置

| 日志类型 | 位置 | 说明 |
|----------|------|------|
| 应用主日志 | `logs/pharmaintel.log` | 所有级别日志 |
| 错误日志 | `logs/pharmaintel_error.log` | ERROR 及以上 |
| Docker 日志 | `docker logs <container>` | 容器输出 |
| Nginx 访问日志 | `/var/log/nginx/access.log` | HTTP 请求 |
| Nginx 错误日志 | `/var/log/nginx/error.log` | Nginx 错误 |

### 3.2 常用日志分析命令

#### 按级别过滤

```bash
# 统计各级别日志数量
grep -o '"level": "[^"]*"' logs/pharmaintel.log | sort | uniq -c

# 提取所有错误日志
jq 'select(.level == "ERROR")' logs/pharmaintel.log

# 提取警告和错误
jq 'select(.level == "ERROR" or .level == "WARNING")' logs/pharmaintel.log
```

#### 按时间过滤

```bash
# 查看特定时间段的日志
awk '/2026-03-31T10:00/,/2026-03-31T11:00/' logs/pharmaintel.log

# 查看最近 1 小时的日志
find logs/ -name "*.log" -mmin -60 -exec cat {} \;

# 按时间戳过滤（JSON 格式）
jq 'select(.timestamp >= "2026-03-31T10:00" and .timestamp <= "2026-03-31T11:00")' logs/pharmaintel.log
```

#### 按关键词搜索

```bash
# 搜索特定药品
grep "metformin" logs/pharmaintel.log | jq .

# 搜索特定数据源
grep '"source": "FDA"' logs/pharmaintel.log | jq .

# 搜索超时错误
grep -i "timeout\|timed out" logs/pharmaintel.log

# 搜索特定请求 ID
grep "abc12345" logs/pharmaintel.log | jq .

# 搜索异常堆栈
grep -A 20 "Traceback" logs/pharmaintel_error.log
```

#### 统计分析

```bash
# 统计各数据源查询次数
grep -o '"source": "[^"]*"' logs/pharmaintel.log | sort | uniq -c | sort -rn

# 统计错误类型分布
grep '"level": "ERROR"' logs/pharmaintel.log | jq -r '.message' | sort | uniq -c | sort -rn

# 统计每小时请求数
grep -o '"timestamp": "[^T]*T[^:]*' logs/pharmaintel.log | cut -d'"' -f4 | cut -d':' -f1 | sort | uniq -c

# 统计响应时间分布
grep "response_time" logs/pharmaintel.log | jq -r '.extra.response_time' | sort -n | awk '{sum+=$1; count++} END {print "avg:", sum/count, "total:", count}'
```

### 3.3 日志分析脚本

```python
#!/usr/bin/env python3
"""
troubleshoot_log.py - 日志故障排查脚本
"""

import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

def analyze_errors(log_file: str):
    """分析错误日志"""
    errors_by_type = Counter()
    errors_by_source = Counter()
    errors_by_hour = defaultdict(int)
    recent_errors = []
    
    with open(log_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                entry = json.loads(line.strip())
                
                if entry.get('level') == 'ERROR':
                    msg = entry.get('message', 'Unknown')
                    errors_by_type[msg[:80]] += 1
                    
                    if 'extra' in entry:
                        source = entry['extra'].get('source', 'Unknown')
                        errors_by_source[source] += 1
                    
                    timestamp = entry.get('timestamp', '')
                    if timestamp:
                        hour = timestamp[11:13]
                        errors_by_hour[hour] += 1
                    
                    if len(recent_errors) < 20:
                        recent_errors.append({
                            'time': timestamp,
                            'message': msg,
                            'module': entry.get('module', ''),
                        })
                        
            except json.JSONDecodeError:
                continue
    
    print("=" * 60)
    print("错误类型分布 (Top 10)")
    print("=" * 60)
    for msg, count in errors_by_type.most_common(10):
        print(f"  {count:4d}  {msg}")
    
    print("\n" + "=" * 60)
    print("按数据源分布")
    print("=" * 60)
    for source, count in errors_by_source.most_common():
        print(f"  {source:20s}  {count:4d}")
    
    print("\n" + "=" * 60)
    print("按小时分布")
    print("=" * 60)
    for hour in sorted(errors_by_hour.keys()):
        count = errors_by_hour[hour]
        bar = '#' * (count // 2)
        print(f"  {hour}:00  {count:4d}  {bar}")
    
    print("\n" + "=" * 60)
    print("最近 10 条错误")
    print("=" * 60)
    for err in recent_errors[-10:]:
        print(f"  [{err['time']}] {err['module']}: {err['message'][:60]}")

def analyze_performance(log_file: str):
    """分析性能日志"""
    response_times = defaultdict(list)
    
    with open(log_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                entry = json.loads(line.strip())
                
                if 'extra' in entry:
                    source = entry['extra'].get('source')
                    response_time = entry['extra'].get('response_time')
                    
                    if source and response_time:
                        response_times[source].append(response_time)
                        
            except json.JSONDecodeError:
                continue
    
    print("=" * 60)
    print("数据源响应时间统计")
    print("=" * 60)
    
    for source, times in sorted(response_times.items()):
        if times:
            avg = sum(times) / len(times)
            min_t = min(times)
            max_t = max(times)
            print(f"  {source:20s}  avg: {avg:.2f}s  min: {min_t:.2f}s  max: {max_t:.2f}s  count: {len(times)}")

if __name__ == '__main__':
    log_file = sys.argv[1] if len(sys.argv) > 1 else 'logs/pharmaintel.log'
    
    print("\n" + "=" * 60)
    print("PharmaIntel 日志故障排查报告")
    print("=" * 60)
    print(f"日志文件: {log_file}")
    print(f"分析时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    analyze_errors(log_file)
    print()
    analyze_performance(log_file)
```

---

## 4. 数据源故障排查

### 4.1 FDA 数据源

#### 故障现象
- FDA 查询返回空结果
- FDA API 响应超时
- FDA 数据解析错误

#### 排查步骤

```bash
# 1. 测试 FDA API 连接
curl -I "https://api.fda.gov/drug/label.json?limit=1"

# 2. 测试具体查询
curl "https://api.fda.gov/drug/label.json?search=generic_name:metformin&limit=1"

# 3. 检查 API 限流
curl -I "https://api.fda.gov/drug/label.json" | grep -i "rate\|limit"

# 4. 查看相关日志
grep "FDA\|fda_drugs" logs/pharmaintel.log | tail -50
```

#### 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| 429 Too Many Requests | 请求频率过高 | 降低请求频率 |
| 503 Service Unavailable | FDA 服务维护 | 等待恢复 |
| 空结果 | 查询词不匹配 | 使用正确的药品名 |
| 解析错误 | API 响应格式变化 | 更新解析代码 |

### 4.2 EMA 数据源

#### 故障现象
- EMA 网站无法访问
- EPAR 数据获取失败
- PDF 下载失败

#### 排查步骤

```bash
# 1. 测试 EMA 网站连接
curl -I "https://www.ema.europa.eu/en/medicines"

# 2. 测试 EPAR API
curl "https://www.ema.europa.eu/en/medicines/human/EPAR/?search=metformin"

# 3. 检查代理配置
echo $HTTP_PROXY $HTTPS_PROXY

# 4. 查看相关日志
grep "EMA\|ema" logs/pharmaintel.log | tail -50
```

#### 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| 连接超时 | 网络问题 | 配置代理 |
| 403 Forbidden | IP 被限制 | 更换 IP 或使用代理 |
| PDF 下载失败 | 文件不存在或权限问题 | 检查 URL 有效性 |

### 4.3 PubMed 数据源

#### 故障现象
- PubMed API 超时
- API Key 无效
- 搜索结果为空

#### 排查步骤

```bash
# 1. 测试 PubMed API
curl "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=metformin&retmax=1"

# 2. 测试带 API Key 的请求
curl "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=metformin&api_key=$PUBMED_API_KEY"

# 3. 检查 API Key 配置
grep PUBMED_API_KEY .env

# 4. 查看相关日志
grep "PubMed\|pubmed" logs/pharmaintel.log | tail -50
```

#### 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| API Key 无效 | Key 过期或错误 | 更新 API Key |
| 请求频率限制 | 超过限制（无 Key: 3/秒） | 配置 API Key（10/秒） |
| 搜索无结果 | 搜索词不匹配 | 调整搜索策略 |

### 4.4 CDE 数据源

#### 故障现象
- Playwright 启动失败
- 页面加载超时
- 元素定位失败

#### 排查步骤

```bash
# 1. 检查 Playwright 安装
python -c "from playwright.sync_api import sync_playwright; print('OK')"

# 2. 检查浏览器安装
playwright install chromium

# 3. 测试 CDE 网站连接
curl -I "https://www.chinadrugtrials.org.cn"

# 4. 查看相关日志
grep "CDE\|cde\|playwright" logs/pharmaintel.log | tail -50

# 5. 检查浏览器依赖（Linux）
ldd ~/.cache/ms-playwright/chromium-*/chrome
```

#### 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| Playwright 未安装 | 依赖缺失 | `pip install playwright && playwright install` |
| 浏览器启动失败 | 系统依赖缺失 | 安装系统依赖 |
| 页面超时 | 网站响应慢 | 增加超时时间 |
| 元素定位失败 | 页面结构变化 | 更新选择器 |

---

## 5. 服务故障排查

### 5.1 后端服务故障

#### 服务无响应

```bash
# 1. 检查进程状态
ps aux | grep "python server.py"
docker-compose ps backend

# 2. 检查端口监听
netstat -tlnp | grep 18765

# 3. 检查资源使用
top -p $(pgrep -f "python server.py")

# 4. 检查日志
tail -100 logs/pharmaintel_error.log
docker-compose logs --tail=100 backend

# 5. 尝试重启
docker-compose restart backend
```

#### 内存泄漏

```bash
# 1. 监控内存使用
watch -n 1 'ps aux | grep "python server.py" | awk "{print \$6}"'

# 2. 使用 memory_profiler
python -m memory_profiler server.py

# 3. 检查对象引用
python -c "import gc; gc.collect(); print(len(gc.get_objects()))"

# 4. 分析内存快照
# 安装: pip install meliae
python -c "from meliae import scanner; scanner.dump_all_objects('memory.dump')"
```

### 5.2 数据库故障

#### 数据库锁定

```bash
# 1. 检查锁定状态
sqlite3 data/pharmaintel.db "PRAGMA busy_timeout;"

# 2. 查找锁定进程
fuser -v data/pharmaintel.db
lsof data/pharmaintel.db

# 3. 检查 WAL 模式
sqlite3 data/pharmaintel.db "PRAGMA journal_mode;"

# 4. 强制检查点
sqlite3 data/pharmaintel.db "PRAGMA wal_checkpoint(TRUNCATE);"
```

#### 数据库损坏

```bash
# 1. 完整性检查
sqlite3 data/pharmaintel.db "PRAGMA integrity_check;"

# 2. 尝试恢复
sqlite3 data/pharmaintel.db ".recover" > recover.sql
sqlite3 data/pharmaintel_recovered.db < recover.sql

# 3. 从备份恢复
cp /opt/backups/pharmaintel/database/pharmaintel_latest.db data/pharmaintel.db
```

### 5.3 缓存故障

#### 缓存失效

```bash
# 1. 检查缓存状态
curl http://localhost:18765/api/cache/stats

# 2. 清理过期缓存
curl -X POST http://localhost:18765/api/cache/cleanup

# 3. 清空所有缓存
curl -X POST http://localhost:18765/api/cache/clear

# 4. 检查 Redis 连接（如果使用）
redis-cli ping
```

### 5.4 Docker 故障

#### 容器无法启动

```bash
# 1. 查看容器状态
docker-compose ps

# 2. 查看容器日志
docker-compose logs backend

# 3. 检查镜像
docker images | grep pharmaintel

# 4. 重新构建
docker-compose build --no-cache backend

# 5. 检查资源限制
docker stats
```

#### 网络问题

```bash
# 1. 检查网络
docker network ls
docker network inspect pharmaintel-network

# 2. 重建网络
docker-compose down
docker-compose up -d

# 3. 检查 DNS
docker exec pharmaintel-backend nslookup api.fda.gov
```

---

## 6. 应急处理流程

### 6.1 服务完全不可用

```
┌─────────────────────────────────────────────────────────────┐
│                     服务完全不可用                           │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ 1. 确认故障范围                                              │
│    - 检查健康端点: curl /health                              │
│    - 检查进程状态: docker-compose ps                         │
│    - 检查网络连接: ping, curl                                │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. 查看错误日志                                              │
│    - tail -100 logs/pharmaintel_error.log                    │
│    - docker-compose logs --tail=100 backend                  │
│    - journalctl -u pharmaintel -n 100                        │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. 尝试快速恢复                                              │
│    - 重启服务: docker-compose restart                        │
│    - 清理资源: 清理缓存、重启容器                             │
│    - 回滚版本: docker-compose down && docker-compose up      │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. 验证恢复                                                  │
│    - curl /health                                            │
│    - curl /api/sources/check                                 │
│    - 测试查询功能                                            │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. 记录和报告                                                │
│    - 记录故障时间、现象、原因                                 │
│    - 通知相关人员                                            │
│    - 制定预防措施                                            │
└─────────────────────────────────────────────────────────────┘
```

### 6.2 数据源大面积故障

```bash
#!/bin/bash
# emergency_disable_sources.sh - 紧急禁用故障数据源

# 检查各数据源状态
echo "检查数据源状态..."

FDA_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "https://api.fda.gov/drug/label.json?limit=1")
EMA_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "https://www.ema.europa.eu/en/medicines" --connect-timeout 5)
PUBMED_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=test&retmax=1")

# 根据状态禁用故障数据源
if [ "$FDA_STATUS" != "200" ]; then
    echo "FDA 数据源异常 ($FDA_STATUS)，禁用中..."
    sed -i 's/ENABLE_FDA_DRUGS=.*/ENABLE_FDA_DRUGS=False/' .env
fi

if [ "$EMA_STATUS" != "200" ]; then
    echo "EMA 数据源异常 ($EMA_STATUS)，禁用中..."
    sed -i 's/ENABLE_EMA=.*/ENABLE_EMA=False/' .env
fi

if [ "$PUBMED_STATUS" != "200" ]; then
    echo "PubMed 数据源异常 ($PUBMED_STATUS)，禁用中..."
    sed -i 's/ENABLE_PUBMED=.*/ENABLE_PUBMED=False/' .env
fi

# 重启服务
echo "重启服务..."
docker-compose restart backend

echo "完成"
```

### 6.3 数据丢失恢复

```bash
#!/bin/bash
# emergency_restore.sh - 紧急数据恢复

set -e

echo "========== 紧急数据恢复 =========="

# 1. 停止服务
echo "停止服务..."
docker-compose stop backend

# 2. 备份当前损坏的数据
echo "备份当前数据..."
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
mkdir -p /opt/backups/pharmaintel/emergency
cp data/pharmaintel.db "/opt/backups/pharmaintel/emergency/broken_${TIMESTAMP}.db" 2>/dev/null || true

# 3. 找到最新有效备份
echo "查找最新备份..."
LATEST_BACKUP=$(ls -t /opt/backups/pharmaintel/database/*.db 2>/dev/null | head -1)

if [ -z "$LATEST_BACKUP" ]; then
    echo "错误: 未找到备份文件"
    exit 1
fi

echo "使用备份: $LATEST_BACKUP"

# 4. 验证备份
echo "验证备份完整性..."
INTEGRITY=$(sqlite3 "$LATEST_BACKUP" "PRAGMA integrity_check;")
if [ "$INTEGRITY" != "ok" ]; then
    echo "错误: 备份文件损坏"
    exit 1
fi

# 5. 恢复数据
echo "恢复数据库..."
cp "$LATEST_BACKUP" data/pharmaintel.db

# 6. 重启服务
echo "启动服务..."
docker-compose start backend

# 7. 验证
sleep 5
echo "验证服务..."
curl -s http://localhost:18765/health

echo "========== 恢复完成 =========="
```

### 6.4 应急联系人

| 角色 | 姓名 | 联系方式 | 负责范围 |
|------|------|----------|----------|
| 运维负责人 | - | ops@example.com | 服务故障、基础设施 |
| 开发负责人 | - | dev@example.com | 代码问题、Bug 修复 |
| 安全负责人 | - | security@example.com | 安全事件、漏洞响应 |
| 值班人员 | - | oncall@example.com | 7x24 值班 |

---

## 相关文档

- [运维手册](./OPERATIONS_MANUAL.md)
- [备份恢复指南](./BACKUP_RESTORE.md)
- [API 错误码文档](./API_ERROR_CODES.md)
- [配置参数说明](./CONFIGURATION.md)

---

**文档版本**: 1.0  
**最后更新**: 2026-03-31  
**维护者**: PharmaIntel Team
