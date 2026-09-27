# PharmaIntel 备份恢复指南

本文档提供 PharmaIntel 仿制药情报平台的备份策略、备份操作流程和恢复操作指南。

---

## 目录

1. [备份策略概述](#1-备份策略概述)
2. [数据库备份](#2-数据库备份)
3. [配置文件备份](#3-配置文件备份)
4. [报告和缓存备份](#4-报告和缓存备份)
5. [备份验证流程](#5-备份验证流程)
6. [恢复操作步骤](#6-恢复操作步骤)
7. [自动化备份配置](#7-自动化备份配置)

---

## 1. 备份策略概述

### 1.1 备份范围

| 备份类型 | 数据内容 | 备份频率 | 保留周期 | 优先级 |
|----------|----------|----------|----------|--------|
| 数据库 | SQLite 数据库文件 | 每日 | 30 天 | 高 |
| 配置文件 | .env、nginx 配置等 | 每日 | 90 天 | 高 |
| 报告文件 | 生成的 Word 报告 | 每日 | 60 天 | 中 |
| 缓存数据 | PDF 缓存、API 缓存 | 每周 | 14 天 | 低 |
| 日志文件 | 应用日志 | 每周 | 30 天 | 低 |

### 1.2 备份方式

| 方式 | 适用场景 | 优点 | 缺点 |
|------|----------|------|------|
| 全量备份 | 定期完整备份 | 恢复简单 | 占用空间大 |
| 增量备份 | 频繁备份 | 占用空间小 | 恢复复杂 |
| 差异备份 | 中等频率 | 平衡 | 需要基础备份 |

### 1.3 存储位置

```
本地备份目录：
  /opt/backups/pharmaintel/
    ├── database/          # 数据库备份
    ├── config/            # 配置文件备份
    ├── reports/           # 报告备份
    ├── cache/             # 缓存备份
    └── logs/              # 日志备份

远程备份（推荐）：
  - 对象存储（OSS/S3）
  - NAS 存储
  - 异地灾备中心
```

### 1.4 备份命名规范

```
格式：{类型}_{名称}_{日期}_{时间}.{扩展名}

示例：
  db_pharmaintel_20260331_030000.db
  config_env_20260331_030000.tar.gz
  reports_20260331_030000.tar.gz
```

---

## 2. 数据库备份

### 2.1 数据库文件位置

```
data/pharmaintel.db        # 主数据库文件
data/pharmaintel.db-wal    # WAL 日志文件（如果使用 WAL 模式）
data/pharmaintel.db-shm    # 共享内存文件
```

### 2.2 手动备份方法

#### 方法一：直接复制（简单）

```bash
# 停止服务（确保数据一致性）
docker-compose stop backend

# 创建备份目录
mkdir -p /opt/backups/pharmaintel/database

# 复制数据库文件
cp data/pharmaintel.db /opt/backups/pharmaintel/database/pharmaintel_$(date +%Y%m%d_%H%M%S).db

# 重启服务
docker-compose start backend
```

#### 方法二：SQLite 在线备份（推荐）

```bash
# 使用 SQLite 的 backup API（无需停止服务）
sqlite3 data/pharmaintel.db ".backup '/opt/backups/pharmaintel/database/pharmaintel_$(date +%Y%m%d_%H%M%S).db'"
```

#### 方法三：使用 Python 脚本

```python
#!/usr/bin/env python3
"""
backup_database.py - 数据库备份脚本
"""

import os
import sys
import shutil
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from db import Database, get_database

def backup_database(backup_dir: str = None) -> str:
    """
    备份数据库
    
    Args:
        backup_dir: 备份目录路径
        
    Returns:
        备份文件路径
    """
    if backup_dir is None:
        backup_dir = Path(__file__).parent.parent / "data" / "backups"
    
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"pharmaintel_{timestamp}.db"
    
    db = get_database()
    result = db.backup(str(backup_path))
    
    print(f"数据库备份完成: {result}")
    return result

if __name__ == "__main__":
    backup_path = backup_database()
    print(f"备份文件: {backup_path}")
```

### 2.3 数据库备份脚本

```bash
#!/bin/bash
# backup_database.sh - 数据库自动备份脚本

set -e

BACKUP_DIR="/opt/backups/pharmaintel/database"
DB_PATH="/opt/pharmaintel/data/pharmaintel.db"
RETENTION_DAYS=30
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/pharmaintel_${TIMESTAMP}.db"

mkdir -p "$BACKUP_DIR"

echo "开始数据库备份: $TIMESTAMP"

if [ -f "$DB_PATH" ]; then
    sqlite3 "$DB_PATH" ".backup '$BACKUP_FILE'"
    
    SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
    echo "备份完成: $BACKUP_FILE ($SIZE)"
    
    find "$BACKUP_DIR" -name "*.db" -mtime +$RETENTION_DAYS -delete
    echo "已清理 $RETENTION_DAYS 天前的旧备份"
else
    echo "错误: 数据库文件不存在"
    exit 1
fi
```

### 2.4 数据库完整性检查

```bash
# 检查备份文件完整性
sqlite3 /opt/backups/pharmaintel/database/pharmaintel_20260331.db "PRAGMA integrity_check;"

# 预期输出: ok

# 检查数据库结构
sqlite3 /opt/backups/pharmaintel/database/pharmaintel_20260331.db ".schema"

# 检查记录数
sqlite3 /opt/backups/pharmaintel/database/pharmaintel_20260331.db "SELECT COUNT(*) FROM queries;"
```

---

## 3. 配置文件备份

### 3.1 需要备份的配置文件

| 文件 | 路径 | 说明 |
|------|------|------|
| 环境变量 | `.env`, `.env.production` | API Key 等敏感配置 |
| Nginx 配置 | `nginx/nginx.prod.conf` | 反向代理配置 |
| Docker 配置 | `docker-compose.yml`, `docker-compose.prod.yml` | 容器编排配置 |
| 日志配置 | `logging.ini` | 日志级别和格式 |
| Systemd 服务 | `/etc/systemd/system/pharmaintel.service` | 服务配置 |

### 3.2 配置文件备份脚本

```bash
#!/bin/bash
# backup_config.sh - 配置文件备份脚本

set -e

BACKUP_DIR="/opt/backups/pharmaintel/config"
PROJECT_DIR="/opt/pharmaintel"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/config_${TIMESTAMP}.tar.gz"

mkdir -p "$BACKUP_DIR"

echo "开始配置文件备份: $TIMESTAMP"

tar -czf "$BACKUP_FILE" \
    -C "$PROJECT_DIR" \
    .env \
    .env.production \
    .env.local \
    docker-compose.yml \
    docker-compose.prod.yml \
    nginx/ \
    logging.ini \
    2>/dev/null || true

if [ -f "/etc/systemd/system/pharmaintel.service" ]; then
    tar -rf "${BACKUP_FILE%.tar.gz}.tar" \
        -C /etc/systemd/system \
        pharmaintel.service 2>/dev/null || true
    gzip -f "${BACKUP_FILE%.tar.gz}.tar"
fi

SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
echo "备份完成: $BACKUP_FILE ($SIZE)"

find "$BACKUP_DIR" -name "config_*.tar.gz" -mtime +90 -delete
echo "已清理 90 天前的旧备份"
```

### 3.3 敏感配置处理

```bash
# 加密备份（使用 GPG）
gpg --symmetric --cipher-algo AES256 \
    --output "${BACKUP_FILE}.gpg" \
    "$BACKUP_FILE"

# 解密备份
gpg --decrypt --output "$BACKUP_FILE" "${BACKUP_FILE}.gpg"
```

---

## 4. 报告和缓存备份

### 4.1 报告文件备份

```bash
#!/bin/bash
# backup_reports.sh - 报告文件备份脚本

set -e

BACKUP_DIR="/opt/backups/pharmaintel/reports"
OUTPUT_DIR="/opt/pharmaintel/output"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/reports_${TIMESTAMP}.tar.gz"

mkdir -p "$BACKUP_DIR"

echo "开始报告文件备份: $TIMESTAMP"

tar -czf "$BACKUP_FILE" \
    -C "$OUTPUT_DIR" \
    --exclude="*.tmp" \
    --exclude="~$*" \
    .

SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
echo "备份完成: $BACKUP_FILE ($SIZE)"

find "$BACKUP_DIR" -name "reports_*.tar.gz" -mtime +60 -delete
echo "已清理 60 天前的旧备份"
```

### 4.2 缓存备份（可选）

```bash
#!/bin/bash
# backup_cache.sh - 缓存文件备份脚本

set -e

BACKUP_DIR="/opt/backups/pharmaintel/cache"
CACHE_DIR="/opt/pharmaintel/cache"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/cache_${TIMESTAMP}.tar.gz"

mkdir -p "$BACKUP_DIR"

echo "开始缓存文件备份: $TIMESTAMP"

tar -czf "$BACKUP_FILE" \
    -C "$CACHE_DIR" \
    --exclude="*.pdf.json" \
    .

SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
echo "备份完成: $BACKUP_FILE ($SIZE)"

find "$BACKUP_DIR" -name "cache_*.tar.gz" -mtime +14 -delete
echo "已清理 14 天前的旧备份"
```

---

## 5. 备份验证流程

### 5.1 自动验证脚本

```bash
#!/bin/bash
# verify_backup.sh - 备份验证脚本

set -e

BACKUP_DIR="/opt/backups/pharmaintel"
LOG_FILE="/var/log/pharmaintel/backup_verify.log"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

verify_database_backup() {
    local db_backup=$(ls -t "$BACKUP_DIR/database/"*.db 2>/dev/null | head -1)
    
    if [ -z "$db_backup" ]; then
        log "错误: 未找到数据库备份文件"
        return 1
    fi
    
    log "验证数据库备份: $db_backup"
    
    local integrity=$(sqlite3 "$db_backup" "PRAGMA integrity_check;" 2>&1)
    if [ "$integrity" = "ok" ]; then
        log "数据库完整性检查: 通过"
    else
        log "错误: 数据库完整性检查失败 - $integrity"
        return 1
    fi
    
    local count=$(sqlite3 "$db_backup" "SELECT COUNT(*) FROM queries;")
    log "查询记录数: $count"
    
    local size=$(du -h "$db_backup" | cut -f1)
    log "备份文件大小: $size"
    
    return 0
}

verify_config_backup() {
    local config_backup=$(ls -t "$BACKUP_DIR/config/"*.tar.gz 2>/dev/null | head -1)
    
    if [ -z "$config_backup" ]; then
        log "错误: 未找到配置备份文件"
        return 1
    fi
    
    log "验证配置备份: $config_backup"
    
    local temp_dir=$(mktemp -d)
    tar -tzf "$config_backup" > /dev/null 2>&1
    
    if [ $? -eq 0 ]; then
        log "配置备份完整性: 通过"
    else
        log "错误: 配置备份完整性检查失败"
        rm -rf "$temp_dir"
        return 1
    fi
    
    rm -rf "$temp_dir"
    return 0
}

verify_reports_backup() {
    local reports_backup=$(ls -t "$BACKUP_DIR/reports/"*.tar.gz 2>/dev/null | head -1)
    
    if [ -z "$reports_backup" ]; then
        log "警告: 未找到报告备份文件"
        return 0
    fi
    
    log "验证报告备份: $reports_backup"
    
    tar -tzf "$reports_backup" > /dev/null 2>&1
    
    if [ $? -eq 0 ]; then
        log "报告备份完整性: 通过"
    else
        log "错误: 报告备份完整性检查失败"
        return 1
    fi
    
    return 0
}

main() {
    log "========== 开始备份验证 =========="
    
    local errors=0
    
    verify_database_backup || ((errors++))
    verify_config_backup || ((errors++))
    verify_reports_backup || ((errors++))
    
    log "========== 验证完成 =========="
    
    if [ $errors -eq 0 ]; then
        log "所有备份验证通过"
        exit 0
    else
        log "发现 $errors 个验证错误"
        exit 1
    fi
}

main
```

### 5.2 验证检查项

| 检查项 | 检查方法 | 通过标准 |
|--------|----------|----------|
| 文件存在 | `ls -la` | 备份文件存在 |
| 文件大小 | `du -h` | 大小 > 0 |
| 数据库完整性 | `PRAGMA integrity_check` | 返回 "ok" |
| 数据库记录数 | `SELECT COUNT(*)` | 记录数 > 0 |
| 压缩文件完整性 | `tar -tzf` | 无错误输出 |
| 文件权限 | `ls -la` | 可读可写 |

---

## 6. 恢复操作步骤

### 6.1 数据库恢复

#### 完整恢复流程

```bash
# 1. 停止服务
docker-compose stop backend

# 2. 备份当前数据库（以防万一）
cp data/pharmaintel.db data/pharmaintel.db.broken

# 3. 恢复数据库
cp /opt/backups/pharmaintel/database/pharmaintel_20260331.db data/pharmaintel.db

# 4. 验证恢复的数据库
sqlite3 data/pharmaintel.db "PRAGMA integrity_check;"

# 5. 重启服务
docker-compose start backend

# 6. 验证服务正常
curl http://localhost:18765/health
```

#### 使用 Python 恢复

```python
#!/usr/bin/env python3
"""
restore_database.py - 数据库恢复脚本
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from db import Database

def restore_database(backup_path: str) -> bool:
    """
    从备份恢复数据库
    
    Args:
        backup_path: 备份文件路径
        
    Returns:
        恢复是否成功
    """
    db = Database()
    
    try:
        result = db.restore(backup_path)
        print(f"数据库恢复成功: {backup_path}")
        return result
    except Exception as e:
        print(f"数据库恢复失败: {e}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python restore_database.py <backup_file>")
        sys.exit(1)
    
    backup_file = sys.argv[1]
    restore_database(backup_file)
```

### 6.2 配置文件恢复

```bash
# 1. 解压备份文件
tar -xzf /opt/backups/pharmaintel/config/config_20260331.tar.gz -C /tmp/

# 2. 检查配置差异
diff /tmp/.env /opt/pharmaintel/.env

# 3. 恢复配置文件
cp /tmp/.env /opt/pharmaintel/.env
cp /tmp/docker-compose.yml /opt/pharmaintel/docker-compose.yml
cp -r /tmp/nginx/ /opt/pharmaintel/nginx/

# 4. 重启服务使配置生效
docker-compose down
docker-compose up -d
```

### 6.3 报告文件恢复

```bash
# 1. 创建临时目录
mkdir -p /tmp/reports_restore

# 2. 解压备份文件
tar -xzf /opt/backups/pharmaintel/reports/reports_20260331.tar.gz -C /tmp/reports_restore/

# 3. 恢复报告文件
cp -r /tmp/reports_restore/* /opt/pharmaintel/output/

# 4. 清理临时文件
rm -rf /tmp/reports_restore
```

### 6.4 完整灾难恢复

```bash
#!/bin/bash
# disaster_recovery.sh - 完整灾难恢复脚本

set -e

BACKUP_DATE=$1
BACKUP_DIR="/opt/backups/pharmaintel"
PROJECT_DIR="/opt/pharmaintel"

if [ -z "$BACKUP_DATE" ]; then
    echo "用法: $0 <备份日期 YYYYMMDD>"
    exit 1
fi

echo "========== 开始灾难恢复 =========="
echo "备份日期: $BACKUP_DATE"

echo "1. 停止服务..."
docker-compose -f "$PROJECT_DIR/docker-compose.yml" down

echo "2. 恢复数据库..."
DB_BACKUP=$(ls "$BACKUP_DIR/database/pharmaintel_${BACKUP_DATE}"*.db 2>/dev/null | head -1)
if [ -n "$DB_BACKUP" ]; then
    cp "$DB_BACKUP" "$PROJECT_DIR/data/pharmaintel.db"
    echo "数据库恢复完成: $DB_BACKUP"
else
    echo "警告: 未找到数据库备份"
fi

echo "3. 恢复配置文件..."
CONFIG_BACKUP=$(ls "$BACKUP_DIR/config/config_${BACKUP_DATE}"*.tar.gz 2>/dev/null | head -1)
if [ -n "$CONFIG_BACKUP" ]; then
    tar -xzf "$CONFIG_BACKUP" -C "$PROJECT_DIR"
    echo "配置恢复完成: $CONFIG_BACKUP"
else
    echo "警告: 未找到配置备份"
fi

echo "4. 恢复报告文件..."
REPORTS_BACKUP=$(ls "$BACKUP_DIR/reports/reports_${BACKUP_DATE}"*.tar.gz 2>/dev/null | head -1)
if [ -n "$REPORTS_BACKUP" ]; then
    tar -xzf "$REPORTS_BACKUP" -C "$PROJECT_DIR/output/"
    echo "报告恢复完成: $REPORTS_BACKUP"
else
    echo "警告: 未找到报告备份"
fi

echo "5. 验证数据库..."
sqlite3 "$PROJECT_DIR/data/pharmaintel.db" "PRAGMA integrity_check;"

echo "6. 启动服务..."
docker-compose -f "$PROJECT_DIR/docker-compose.yml" up -d

echo "7. 验证服务..."
sleep 10
curl -s http://localhost:18765/health

echo "========== 恢复完成 =========="
```

### 6.5 恢复验证清单

| 验证项 | 命令 | 预期结果 |
|--------|------|----------|
| 服务健康 | `curl /health` | `{"status": "ok"}` |
| 数据库连接 | `curl /api/stats` | 返回统计数据 |
| 数据源状态 | `curl /api/sources/check` | 数据源可用 |
| 历史数据 | 查询数据库记录 | 记录存在 |
| 报告下载 | 下载测试报告 | 文件可下载 |

---

## 7. 自动化备份配置

### 7.1 定时任务配置

```bash
# 编辑 crontab
crontab -e

# 添加以下定时任务
# 每天凌晨 3 点执行数据库备份
0 3 * * * /opt/pharmaintel/scripts/backup_database.sh >> /var/log/pharmaintel/backup.log 2>&1

# 每天凌晨 3:30 执行配置备份
30 3 * * * /opt/pharmaintel/scripts/backup_config.sh >> /var/log/pharmaintel/backup.log 2>&1

# 每天凌晨 4 点执行报告备份
0 4 * * * /opt/pharmaintel/scripts/backup_reports.sh >> /var/log/pharmaintel/backup.log 2>&1

# 每天凌晨 5 点验证备份
0 5 * * * /opt/pharmaintel/scripts/verify_backup.sh >> /var/log/pharmaintel/backup_verify.log 2>&1

# 每周日凌晨 2 点执行缓存备份
0 2 * * 0 /opt/pharmaintel/scripts/backup_cache.sh >> /var/log/pharmaintel/backup.log 2>&1
```

### 7.2 统一备份脚本

```bash
#!/bin/bash
# backup_all.sh - 统一备份脚本

set -e

SCRIPT_DIR=$(dirname "$0")
LOG_FILE="/var/log/pharmaintel/backup.log"
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')

log() {
    echo "[$TIMESTAMP] $1" | tee -a "$LOG_FILE"
}

log "========== 开始全量备份 =========="

log "1. 数据库备份..."
"$SCRIPT_DIR/backup_database.sh"

log "2. 配置文件备份..."
"$SCRIPT_DIR/backup_config.sh"

log "3. 报告文件备份..."
"$SCRIPT_DIR/backup_reports.sh"

log "4. 备份验证..."
"$SCRIPT_DIR/verify_backup.sh"

log "========== 备份完成 =========="

TOTAL_SIZE=$(du -sh /opt/backups/pharmaintel/ | cut -f1)
log "备份总大小: $TOTAL_SIZE"
```

### 7.3 远程备份同步

```bash
#!/bin/bash
# sync_to_remote.sh - 远程备份同步脚本

set -e

BACKUP_DIR="/opt/backups/pharmaintel"
REMOTE_HOST="backup-server.example.com"
REMOTE_DIR="/backups/pharmaintel"

echo "开始同步备份到远程服务器..."

rsync -avz --delete \
    --exclude="*.tmp" \
    "$BACKUP_DIR/" \
    "$REMOTE_HOST:$REMOTE_DIR/"

echo "同步完成"
```

### 7.4 备份监控告警

```bash
#!/bin/bash
# check_backup_status.sh - 备份状态检查脚本

BACKUP_DIR="/opt/backups/pharmaintel"
ALERT_EMAIL="ops@example.com"
MAX_AGE_HOURS=26

check_backup_age() {
    local latest=$(find "$BACKUP_DIR/database" -name "*.db" -type f -printf '%T@ %p\n' 2>/dev/null | sort -n | tail -1)
    
    if [ -z "$latest" ]; then
        echo "错误: 未找到数据库备份文件"
        return 1
    fi
    
    local timestamp=$(echo "$latest" | cut -d' ' -f1)
    local now=$(date +%s)
    local age_hours=$(( (now - timestamp) / 3600 ))
    
    if [ $age_hours -gt $MAX_AGE_HOURS ]; then
        echo "警告: 最新备份已超过 $age_hours 小时"
        return 1
    fi
    
    echo "最新备份: $(echo "$latest" | cut -d' ' -f2-)"
    echo "备份时间: ${age_hours} 小时前"
    return 0
}

if ! check_backup_age; then
    echo "备份状态异常，发送告警邮件..."
    echo "PharmaIntel 备份状态异常" | mail -s "备份告警" "$ALERT_EMAIL"
    exit 1
fi
```

---

## 相关文档

- [运维手册](./OPERATIONS_MANUAL.md)
- [故障排查指南](./TROUBLESHOOTING.md)
- [部署指南](./DEPLOYMENT_GUIDE.md)

---

**文档版本**: 1.0  
**最后更新**: 2026-03-31  
**维护者**: PharmaIntel Team
