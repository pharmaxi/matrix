# PharmaIntel 运维手册

本文档提供 PharmaIntel 仿制药情报平台的日常运维操作指南，包括检查清单、服务管理、日志分析和监控指标解读。

---

## 目录

1. [日常运维检查清单](#1-日常运维检查清单)
2. [服务启动/停止流程](#2-服务启动停止流程)
3. [日志查看和分析](#3-日志查看和分析)
4. [监控指标解读](#4-监控指标解读)
5. [日常维护任务](#5-日常维护任务)
6. [应急响应流程](#6-应急响应流程)

---

## 1. 日常运维检查清单

### 1.1 每日检查清单

| 检查项 | 检查方法 | 正常标准 | 异常处理 |
|--------|----------|----------|----------|
| 服务健康状态 | `curl http://localhost:18765/health` | 返回 `{"status": "ok"}` | 重启服务 |
| 磁盘空间 | `df -h` | 使用率 < 80% | 清理日志/缓存 |
| 内存使用 | `free -h` | 使用率 < 85% | 检查内存泄漏 |
| 错误日志 | `tail -100 logs/pharmaintel_error.log` | 无 ERROR 级别日志 | 排查问题 |
| 任务队列 | `curl http://localhost:18765/api/stats` | pending < 10 | 检查任务积压 |

### 1.2 每周检查清单

| 检查项 | 检查方法 | 正常标准 | 异常处理 |
|--------|----------|----------|----------|
| 数据库大小 | `du -sh data/pharmaintel.db` | < 500MB | 清理历史数据 |
| 缓存目录 | `du -sh cache/` | < 2GB | 清理过期缓存 |
| 输出目录 | `du -sh output/` | < 5GB | 归档旧报告 |
| 日志文件大小 | `du -sh logs/` | < 1GB | 日志轮转 |
| 备份完整性 | 检查备份目录 | 备份文件存在 | 重新备份 |

### 1.3 每月检查清单

| 检查项 | 检查方法 | 正常标准 | 异常处理 |
|--------|----------|----------|----------|
| API Key 有效期 | 检查各 API Key 状态 | 未过期 | 更新配置 |
| SSL 证书有效期 | `openssl s_client -connect domain:443` | > 30天 | 续期证书 |
| 依赖包更新 | `pip list --outdated` | 无高危漏洞 | 更新依赖 |
| 性能基准测试 | 运行性能测试脚本 | 响应时间 < 60s | 性能调优 |
| 安全审计 | 检查安全告警日志 | 无高危告警 | 安全加固 |

### 1.4 快速检查脚本

```bash
#!/bin/bash
# daily_check.sh - 每日运维检查脚本

echo "=== PharmaIntel 每日检查报告 ==="
echo "检查时间: $(date '+%Y-%m-%d %H:%M:%S')"
echo ""

echo "1. 服务状态检查"
HEALTH=$(curl -s http://localhost:18765/health)
if echo "$HEALTH" | grep -q '"status":"ok"'; then
    echo "   ✅ 服务运行正常"
else
    echo "   ❌ 服务异常: $HEALTH"
fi

echo ""
echo "2. 磁盘空间检查"
DISK_USAGE=$(df -h / | awk 'NR==2 {print $5}' | tr -d '%')
if [ "$DISK_USAGE" -lt 80 ]; then
    echo "   ✅ 磁盘使用率: ${DISK_USAGE}%"
else
    echo "   ⚠️ 磁盘使用率过高: ${DISK_USAGE}%"
fi

echo ""
echo "3. 内存使用检查"
MEM_USAGE=$(free | awk '/Mem:/ {printf "%.0f", $3/$2 * 100}')
if [ "$MEM_USAGE" -lt 85 ]; then
    echo "   ✅ 内存使用率: ${MEM_USAGE}%"
else
    echo "   ⚠️ 内存使用率过高: ${MEM_USAGE}%"
fi

echo ""
echo "4. 错误日志检查"
ERROR_COUNT=$(grep -c "ERROR" logs/pharmaintel_error.log 2>/dev/null || echo "0")
if [ "$ERROR_COUNT" -eq 0 ]; then
    echo "   ✅ 无错误日志"
else
    echo "   ⚠️ 发现 $ERROR_COUNT 条错误日志"
    echo "   最近错误:"
    tail -5 logs/pharmaintel_error.log 2>/dev/null | head -3
fi

echo ""
echo "5. 任务队列检查"
TASKS=$(curl -s http://localhost:18765/api/stats 2>/dev/null)
PENDING=$(echo "$TASKS" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('tasks',{}).get('pending',0))" 2>/dev/null || echo "N/A")
if [ "$PENDING" != "N/A" ] && [ "$PENDING" -lt 10 ]; then
    echo "   ✅ 待处理任务: $PENDING"
else
    echo "   ⚠️ 待处理任务过多: $PENDING"
fi

echo ""
echo "=== 检查完成 ==="
```

---

## 2. 服务启动/停止流程

### 2.1 Docker 部署环境

#### 启动服务

```bash
# 进入项目目录
cd /opt/pharmaintel

# 启动所有服务
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看启动日志
docker-compose logs -f
```

#### 停止服务

```bash
# 优雅停止（等待任务完成）
docker-compose stop

# 强制停止
docker-compose down

# 停止并清理数据（谨慎使用）
docker-compose down -v
```

#### 重启服务

```bash
# 重启所有服务
docker-compose restart

# 重启单个服务
docker-compose restart backend
docker-compose restart frontend
docker-compose restart nginx
```

### 2.2 本地部署环境

#### 启动服务

```bash
# 激活虚拟环境
source .venv/bin/activate  # Linux/macOS
# 或
.\.venv\Scripts\activate   # Windows

# 启动后端服务
python server.py

# 另开终端启动前端（开发模式）
cd pharmaintel-ui
pnpm dev
```

#### 停止服务

```bash
# 查找进程
ps aux | grep "python server.py"

# 优雅停止
kill -TERM <PID>

# 强制停止
kill -KILL <PID>
```

#### Systemd 服务管理（Linux 生产环境）

```bash
# 启动服务
sudo systemctl start pharmaintel

# 停止服务
sudo systemctl stop pharmaintel

# 重启服务
sudo systemctl restart pharmaintel

# 查看状态
sudo systemctl status pharmaintel

# 查看日志
sudo journalctl -u pharmaintel -f
```

### 2.3 服务启动顺序

```
1. Redis（如果使用）
   ↓
2. 后端服务（FastAPI）
   ↓
3. 前端服务（Nginx）
   ↓
4. 反向代理（Nginx Gateway）
```

### 2.4 启动验证

```bash
# 1. 检查后端健康
curl http://localhost:18765/health
# 预期: {"status": "ok", "version": "2.7.0"}

# 2. 检查 API 文档
curl http://localhost:18765/docs
# 预期: 返回 HTML 内容

# 3. 检查数据源
curl http://localhost:18765/api/sources/check
# 预期: 返回各数据源健康状态

# 4. 检查前端
curl http://localhost/
# 预期: 返回 HTML 内容
```

---

## 3. 日志查看和分析

### 3.1 日志文件位置

| 日志文件 | 路径 | 说明 |
|----------|------|------|
| 主日志 | `logs/pharmaintel.log` | 所有级别日志 |
| 错误日志 | `logs/pharmaintel_error.log` | ERROR 及以上级别 |
| 访问日志 | `/var/log/nginx/access.log` | Nginx 访问日志 |
| Docker 日志 | `docker-compose logs` | 容器标准输出 |

### 3.2 日志格式

日志采用结构化 JSON 格式：

```json
{
  "timestamp": "2026-03-31T12:00:00.000Z",
  "level": "INFO",
  "logger": "server",
  "message": "数据源查询完成",
  "module": "server",
  "function": "safe_server_query",
  "line": 328,
  "context": {
    "request_id": "abc12345"
  },
  "extra": {
    "source": "FDA",
    "drug_name": "metformin",
    "status": "success"
  }
}
```

### 3.3 常用日志查看命令

#### 查看实时日志

```bash
# 实时查看主日志
tail -f logs/pharmaintel.log

# 实时查看错误日志
tail -f logs/pharmaintel_error.log

# Docker 环境实时日志
docker-compose logs -f backend
```

#### 按级别过滤

```bash
# 查看所有 ERROR 日志
grep '"level": "ERROR"' logs/pharmaintel.log

# 查看所有 WARNING 日志
grep '"level": "WARNING"' logs/pharmaintel.log

# 查看最近 100 条错误
tail -100 logs/pharmaintel_error.log | jq .
```

#### 按时间过滤

```bash
# 查看今天的日志
grep "2026-03-31" logs/pharmaintel.log

# 查看最近 1 小时的日志
find logs/ -name "*.log" -mmin -60 -exec tail {} \;

# 查看特定时间段的日志
awk '/2026-03-31T10:00/,/2026-03-31T11:00/' logs/pharmaintel.log
```

#### 按关键词搜索

```bash
# 搜索特定药品的查询日志
grep "metformin" logs/pharmaintel.log

# 搜索特定数据源的日志
grep '"source": "FDA"' logs/pharmaintel.log

# 搜索超时错误
grep "TimeoutError\|timeout" logs/pharmaintel.log

# 搜索特定请求 ID
grep "request_id.*abc12345" logs/pharmaintel.log
```

### 3.4 日志分析脚本

```python
#!/usr/bin/env python3
"""
log_analyzer.py - 日志分析工具
"""

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

def analyze_log(log_file: str):
    """分析日志文件"""
    levels = Counter()
    sources = Counter()
    errors = []
    
    with open(log_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                entry = json.loads(line.strip())
                levels[entry.get('level', 'UNKNOWN')] += 1
                
                if 'extra' in entry:
                    source = entry['extra'].get('source')
                    if source:
                        sources[source] += 1
                
                if entry.get('level') == 'ERROR':
                    errors.append({
                        'time': entry.get('timestamp'),
                        'message': entry.get('message'),
                        'module': entry.get('module'),
                    })
            except json.JSONDecodeError:
                continue
    
    print("=== 日志分析报告 ===\n")
    
    print("日志级别分布:")
    for level, count in levels.most_common():
        print(f"  {level}: {count}")
    
    print("\n数据源查询统计:")
    for source, count in sources.most_common():
        print(f"  {source}: {count}")
    
    print(f"\n最近 10 条错误:")
    for err in errors[-10:]:
        print(f"  [{err['time']}] {err['module']}: {err['message'][:80]}")

if __name__ == '__main__':
    log_file = sys.argv[1] if len(sys.argv) > 1 else 'logs/pharmaintel.log'
    analyze_log(log_file)
```

### 3.5 日志轮转配置

日志轮转在 `logging_config.py` 中配置：

```python
# 按大小轮转
max_bytes = 10 * 1024 * 1024  # 10MB
backup_count = 10             # 保留 10 个备份

# 按时间轮转
when = "midnight"             # 每天午夜轮转
backup_count = 30             # 保留 30 天
```

Linux logrotate 配置 (`/etc/logrotate.d/pharmaintel`)：

```
/var/log/pharmaintel/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    create 0640 www-data www-data
    postrotate
        systemctl reload pharmaintel > /dev/null 2>&1 || true
    endscript
}
```

---

## 4. 监控指标解读

### 4.1 系统指标

#### CPU 使用率

| 指标 | 正常范围 | 警告阈值 | 危险阈值 |
|------|----------|----------|----------|
| CPU 使用率 | < 50% | 50% - 80% | > 80% |
| 负载均衡 | < 核心数 | 核心数 - 2*核心数 | > 2*核心数 |

```bash
# 查看 CPU 使用率
top -bn1 | head -5

# 查看负载
cat /proc/loadavg
```

#### 内存使用率

| 指标 | 正常范围 | 警告阈值 | 危险阈值 |
|------|----------|----------|----------|
| 内存使用率 | < 70% | 70% - 85% | > 85% |
| Swap 使用 | < 10% | 10% - 30% | > 30% |

```bash
# 查看内存使用
free -h

# 查看进程内存排序
ps aux --sort=-%mem | head -10
```

#### 磁盘使用率

| 指标 | 正常范围 | 警告阈值 | 危险阈值 |
|------|----------|----------|----------|
| 磁盘使用率 | < 70% | 70% - 85% | > 85% |
| inode 使用率 | < 70% | 70% - 85% | > 85% |

```bash
# 查看磁盘使用
df -h

# 查看 inode 使用
df -i

# 查看目录大小
du -sh /opt/pharmaintel/*
```

### 4.2 应用指标

#### 任务统计

通过 `/api/stats` 接口获取：

```json
{
  "tasks": {
    "total": 150,
    "pending": 2,
    "running": 1,
    "completed": 147
  }
}
```

| 指标 | 正常范围 | 警告阈值 | 说明 |
|------|----------|----------|------|
| pending | < 10 | > 20 | 任务积压 |
| running | < 5 | > 10 | 并发过高 |
| completed/total | > 90% | < 80% | 成功率 |

#### 缓存统计

通过 `/api/cache/stats` 接口获取：

```json
{
  "enabled": true,
  "stats": {
    "hits": 1500,
    "misses": 200,
    "hit_rate": 0.88,
    "size": 150
  }
}
```

| 指标 | 正常范围 | 警告阈值 | 说明 |
|------|----------|----------|------|
| hit_rate | > 70% | < 50% | 缓存效率 |
| size | < max_size | = max_size | 缓存已满 |

#### 数据源健康

通过 `/api/sources/check` 接口获取：

```json
{
  "sources": [
    {
      "id": "fda_drugs",
      "status": "healthy",
      "response_time": 0.35,
      "message": "正常"
    }
  ]
}
```

| 指标 | 正常范围 | 警告阈值 | 说明 |
|------|----------|----------|------|
| status | healthy | error | 连接状态 |
| response_time | < 1s | > 3s | 响应时间 |

### 4.3 数据库指标

```bash
# 数据库大小
sqlite3 data/pharmaintel.db "SELECT page_count * page_size / 1024 / 1024 AS size_mb FROM pragma_page_count(), pragma_page_size();"

# 查询记录数
sqlite3 data/pharmaintel.db "SELECT COUNT(*) FROM queries;"

# 数据库完整性检查
sqlite3 data/pharmaintel.db "PRAGMA integrity_check;"
```

### 4.4 监控告警规则

#### Prometheus 告警规则示例

```yaml
groups:
  - name: pharmaintel
    rules:
      - alert: ServiceDown
        expr: up{job="pharmaintel"} == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "PharmaIntel 服务不可用"
          
      - alert: HighErrorRate
        expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.1
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "错误率过高"
          
      - alert: HighMemoryUsage
        expr: (node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes) / node_memory_MemTotal_bytes > 0.85
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "内存使用率过高"
          
      - alert: DiskSpaceLow
        expr: (node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"}) < 0.15
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "磁盘空间不足"
```

---

## 5. 日常维护任务

### 5.1 缓存清理

```bash
# 清理过期缓存（API 方式）
curl -X POST http://localhost:18765/api/cache/cleanup

# 手动清理文件缓存（超过 7 天）
find cache/ -type f -mtime +7 -delete

# 清空所有缓存（谨慎使用）
curl -X POST http://localhost:18765/api/cache/clear
```

### 5.2 数据库维护

```bash
# 数据库优化（VACUUM）
sqlite3 data/pharmaintel.db "VACUUM;"

# 更新统计信息（ANALYZE）
sqlite3 data/pharmaintel.db "ANALYZE;"

# 检查数据库完整性
sqlite3 data/pharmaintel.db "PRAGMA integrity_check;"

# 重建索引
sqlite3 data/pharmaintel.db "REINDEX;"
```

### 5.3 日志清理

```bash
# 清理超过 30 天的日志
find logs/ -name "*.log.*" -mtime +30 -delete

# 压缩旧日志
gzip logs/*.log.1

# 清空当前日志（谨慎使用）
truncate -s 0 logs/pharmaintel.log
```

### 5.4 输出目录清理

```bash
# 查看输出目录大小
du -sh output/

# 归档超过 30 天的报告
find output/ -name "*.docx" -mtime +30 -exec mv {} archive/ \;

# 删除临时文件
find output/ -name "*.tmp" -delete
find output/ -name "~$*" -delete
```

### 5.5 定时任务配置

```bash
# 编辑 crontab
crontab -e

# 添加定时任务
# 每天凌晨 3 点执行备份
0 3 * * * /opt/pharmaintel/scripts/backup.sh >> /var/log/pharmaintel/backup.log 2>&1

# 每小时清理过期缓存
0 * * * * curl -s -X POST http://localhost:18765/api/cache/cleanup > /dev/null

# 每周日凌晨 4 点执行数据库优化
0 4 * * 0 sqlite3 /opt/pharmaintel/data/pharmaintel.db "VACUUM; ANALYZE;"
```

---

## 6. 应急响应流程

### 6.1 服务故障响应

```
1. 确认故障现象
   ↓
2. 检查服务状态
   curl http://localhost:18765/health
   ↓
3. 查看错误日志
   tail -100 logs/pharmaintel_error.log
   ↓
4. 尝试重启服务
   docker-compose restart backend
   ↓
5. 验证恢复
   curl http://localhost:18765/health
   ↓
6. 记录故障原因和解决方案
```

### 6.2 数据源故障响应

```
1. 确认故障数据源
   curl http://localhost:18765/api/sources/check
   ↓
2. 检查网络连通性
   curl -I https://api.fda.gov
   ↓
3. 检查 API Key 配置
   查看环境变量配置
   ↓
4. 临时禁用故障数据源
   修改 .env 文件中的 ENABLE_* 配置
   ↓
5. 重启服务
   ↓
6. 监控恢复情况
```

### 6.3 磁盘空间不足响应

```
1. 确认磁盘使用情况
   df -h
   ↓
2. 找出大文件/目录
   du -sh /* | sort -rh | head -10
   ↓
3. 清理缓存
   find cache/ -type f -mtime +7 -delete
   ↓
4. 清理日志
   find logs/ -name "*.log.*" -mtime +7 -delete
   ↓
5. 归档旧报告
   mv output/*.docx archive/
   ↓
6. 验证空间释放
   df -h
```

### 6.4 内存不足响应

```
1. 确认内存使用情况
   free -h
   ↓
2. 查看内存占用进程
   ps aux --sort=-%mem | head -10
   ↓
3. 检查是否有内存泄漏
   监控进程内存增长趋势
   ↓
4. 重启服务释放内存
   docker-compose restart backend
   ↓
5. 调整内存限制
   修改 docker-compose.yml 中的资源限制
```

### 6.5 应急联系人

| 角色 | 联系方式 | 负责范围 |
|------|----------|----------|
| 运维负责人 | ops@example.com | 服务故障、基础设施 |
| 开发负责人 | dev@example.com | 代码问题、Bug 修复 |
| 安全负责人 | security@example.com | 安全事件、漏洞响应 |

---

## 相关文档

- [备份恢复指南](./BACKUP_RESTORE.md)
- [故障排查指南](./TROUBLESHOOTING.md)
- [性能调优指南](./PERFORMANCE_TUNING.md)
- [部署指南](./DEPLOYMENT_GUIDE.md)
- [API 错误码文档](./API_ERROR_CODES.md)

---

**文档版本**: 1.0  
**最后更新**: 2026-03-31  
**维护者**: PharmaIntel Team
