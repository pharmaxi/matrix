# PharmaIntel 部署常见问题解答

本文档收集了 PharmaIntel 部署过程中的常见问题及解决方案。

---

## 目录

1. [环境配置问题](#1-环境配置问题)
2. [服务启动问题](#2-服务启动问题)
3. [网络连接问题](#3-网络连接问题)
4. [Docker 部署问题](#4-docker-部署问题)
5. [性能问题](#5-性能问题)
6. [安全配置问题](#6-安全配置问题)
7. [故障排查步骤](#7-故障排查步骤)

---

## 1. 环境配置问题

### Q1.1: Python 版本过低怎么办？

**症状：**
```
Python 3.10.0
需要 Python 3.11 或更高版本
```

**原因：** 项目使用了 Python 3.11+ 的特性。

**解决方案：**

1. 卸载旧版本 Python
2. 从官网下载 Python 3.11+：https://www.python.org/downloads/
3. 安装时勾选 "Add Python to PATH"
4. 重新打开终端验证：

```bash
python --version
# 应显示：Python 3.11.x
```

---

### Q1.2: Node.js 未安装怎么办？

**症状：**
```
'node' 不是内部或外部命令
Node.js 未安装
```

**解决方案：**

1. 访问 https://nodejs.org/
2. 下载 LTS（长期支持）版本
3. 运行安装程序
4. 重新打开终端验证：

```bash
node --version
# 应显示：v18.x.x 或更高
```

---

### Q1.3: pip 安装依赖失败怎么办？

**症状：**
```
ERROR: Could not find a version that satisfies the requirement xxx
```

**可能原因：**
- 网络问题
- pip 版本过旧
- 权限不足

**解决方案：**

```bash
# 1. 升级 pip
python -m pip install --upgrade pip

# 2. 更换镜像源（国内用户推荐）
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple

# 3. 清除缓存重试
pip cache purge
pip install -r requirements.txt

# 4. 使用虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
.\.venv\Scripts\activate   # Windows
pip install -r requirements.txt
```

---

### Q1.4: Playwright 浏览器安装失败怎么办？

**症状：**
```
Error: Executable doesn't exist at ...\chromium.exe
```

**解决方案：**

```bash
# 方案 1：重新安装浏览器
playwright install chromium

# 方案 2：安装所有依赖
playwright install

# 方案 3：安装系统依赖（Linux）
playwright install-deps

# 方案 4：指定浏览器路径
export PLAYWRIGHT_BROWSERS_PATH=0
playwright install chromium
```

---

### Q1.5: API Key 验证失败怎么办？

**症状：**
- LLM 状态显示"失败"或"跳过"
- 报告没有 AI 整合内容
- 控制台显示 API 错误

**排查步骤：**

1. **检查配置文件**
   ```bash
   cat .env.local
   # 确认 MINIMAX_API_KEY 或 OPENAI_API_KEY 已设置
   ```

2. **验证 API Key 格式**
   - Minimax: 以 `eyJ` 开头的 JWT 格式
   - OpenAI: 以 `sk-` 开头

3. **测试 API 连通性**
   ```bash
   # Minimax 测试
   curl -X POST https://api.minimax.chat/v1/text/chatcompletion_v2 \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer $MINIMAX_API_KEY" \
     -d '{"model":"MiniMax-Text-01","messages":[{"role":"user","content":"Hello"}]}'
   ```

4. **检查账户余额**
   - 登录对应平台查看余额
   - 确保有足够额度

---

## 2. 服务启动问题

### Q2.1: 端口被占用怎么办？

**症状：**
```
OSError: [Errno 98] Address already in use
Address already in use: ('0.0.0.0', 18765)
```

**解决方案：**

**方案 A：查找并关闭占用程序**

```powershell
# Windows
netstat -ano | findstr :18765
taskkill /PID <进程ID> /F

# Mac/Linux
lsof -i :18765
kill -9 <进程ID>
```

**方案 B：修改端口**

```ini
# 编辑 .env.local
PORT=18766
```

---

### Q2.2: 服务启动后立即退出怎么办？

**症状：**
- 服务启动后立即退出
- 没有错误信息

**排查步骤：**

1. **查看详细日志**
   ```bash
   python server.py 2>&1 | tee server.log
   ```

2. **检查配置**
   ```bash
   python -c "from config import validate_config; validate_config()"
   ```

3. **检查依赖**
   ```bash
   pip list | grep -E "fastapi|uvicorn|httpx"
   ```

---

### Q2.3: 前端无法连接后端怎么办？

**症状：**
- 页面显示"服务器未连接"
- 查询按钮点击无反应
- 浏览器控制台显示网络错误

**排查步骤：**

1. **检查后端是否运行**
   ```bash
   curl http://localhost:18765/health
   # 应该返回 {"status": "ok"}
   ```

2. **检查前端配置**
   ```bash
   cat pharmaintel-ui/.env.development
   # 确认 VITE_API_URL=http://localhost:18765
   ```

3. **检查跨域配置**
   - 后端已配置 CORS
   - 如使用代理，检查代理配置

4. **检查防火墙**
   - Windows 防火墙可能拦截
   - 尝试关闭防火墙测试

---

### Q2.4: 内存不足怎么办？

**症状：**
```
MemoryError
JavaScript heap out of memory
```

**解决方案：**

**方案 A：增加系统内存**
- 物理内存升级
- 增加虚拟内存（交换空间）

**方案 B：减少并发**
```python
# server.py
EXECUTOR = ThreadPoolExecutor(max_workers=1)
```

**方案 C：限制浏览器内存**
```bash
# Docker 环境限制内存
docker run --memory=4g pharmaintel:latest
```

---

## 3. 网络连接问题

### Q3.1: 无法访问外部 API 怎么办？

**症状：**
```
ConnectionError: Failed to establish a connection
TimeoutError: Request timed out
```

**排查步骤：**

1. **检查网络连通性**
   ```bash
   ping api.fda.gov
   ping api.minimax.chat
   ping eutils.ncbi.nlm.nih.gov
   ```

2. **检查 DNS 解析**
   ```bash
   nslookup api.fda.gov
   ```

3. **配置代理（如需要）**
   ```bash
   export HTTP_PROXY=http://proxy.example.com:8080
   export HTTPS_PROXY=http://proxy.example.com:8080
   ```

---

### Q3.2: CDE 平台访问超时怎么办？

**症状：**
- CDE 数据源查询超时
- Playwright 浏览器错误

**解决方案：**

1. **增加超时时间**
   ```python
   # config.py
   CDE_PAGE_LOAD_TIMEOUT = 30000  # 30秒
   CDE_DETAIL_TIMEOUT = 30000
   ```

2. **检查网络稳定性**
   - CDE 平台偶尔不稳定
   - 建议在网络良好时查询

3. **使用缓存**
   - 系统会自动缓存查询结果
   - 重复查询会更快

---

### Q3.3: PubMed API 频率限制怎么办？

**症状：**
```
HTTP 429: Too Many Requests
```

**解决方案：**

1. **配置 PubMed API Key**
   ```ini
   # .env.local
   PUBMED_API_KEY=your-pubmed-api-key
   ```

2. **获取 API Key**
   - 访问 https://www.ncbi.nlm.nih.gov/account/settings/apikeys/
   - 创建 API Key

3. **减少请求频率**
   ```python
   # 增加请求间隔
   import time
   time.sleep(1)  # 每次请求间隔 1 秒
   ```

---

## 4. Docker 部署问题

### Q4.1: Docker 构建失败怎么办？

**症状：**
```
ERROR: failed to solve: process "/bin/sh -c pip install" did not complete successfully
```

**解决方案：**

1. **检查 Dockerfile 语法**
   ```bash
   docker build -t pharmaintel:latest . --no-cache
   ```

2. **检查网络连接**
   ```bash
   # 配置 Docker 代理
   mkdir -p ~/.docker
   echo '{"proxies":{"default":{"httpProxy":"http://proxy:8080"}}}' > ~/.docker/config.json
   ```

3. **清理 Docker 缓存**
   ```bash
   docker system prune -a
   docker builder prune
   ```

---

### Q4.2: Docker 容器启动后无法访问怎么办？

**症状：**
- 容器运行但无法访问服务
- curl 连接被拒绝

**排查步骤：**

1. **检查容器状态**
   ```bash
   docker ps
   docker logs pharmaintel-backend
   ```

2. **检查端口映射**
   ```bash
   docker port pharmaintel-backend
   ```

3. **检查网络配置**
   ```bash
   docker network ls
   docker network inspect bridge
   ```

4. **进入容器调试**
   ```bash
   docker exec -it pharmaintel-backend /bin/bash
   curl http://localhost:18765/health
   ```

---

### Q4.3: Docker 数据持久化问题怎么办？

**症状：**
- 容器重启后数据丢失
- 报告文件找不到

**解决方案：**

1. **检查 Volume 挂载**
   ```bash
   docker-compose config
   ```

2. **确保目录存在**
   ```bash
   mkdir -p data output cache
   ```

3. **检查权限**
   ```bash
   ls -la data output cache
   ```

---

### Q4.4: Docker 内存不足怎么办？

**症状：**
```
OOMKilled
Container killed due to memory limit
```

**解决方案：**

1. **增加内存限制**
   ```yaml
   # docker-compose.yml
   services:
     backend:
       deploy:
         resources:
           limits:
             memory: 4G
   ```

2. **Docker Desktop 设置**
   - 打开 Docker Desktop 设置
   - 增加 Memory 限制

---

## 5. 性能问题

### Q5.1: 查询速度慢怎么办？

**可能原因：**
- 网络延迟
- 数据源响应慢
- 并发请求过多

**优化建议：**

1. **启用缓存**
   - 系统默认启用缓存
   - 缓存有效期 7 天

2. **调整并发数**
   ```ini
   # .env.local
   MAX_CONCURRENT_REQUESTS=3  # 减少并发
   ```

3. **使用更快的 DNS**
   ```bash
   # Linux
   echo "nameserver 8.8.8.8" | sudo tee /etc/resolv.conf
   ```

---

### Q5.2: CPU 使用率过高怎么办？

**症状：**
- CPU 使用率持续 80%+
- 系统响应缓慢

**解决方案：**

1. **减少并发**
   ```ini
   MAX_CONCURRENT_REQUESTS=2
   ```

2. **限制进程数**
   ```python
   # server.py
   EXECUTOR = ThreadPoolExecutor(max_workers=2)
   ```

3. **使用负载均衡**
   - 部署多个实例
   - 使用 Nginx 负载均衡

---

### Q5.3: 磁盘空间不足怎么办？

**症状：**
```
OSError: [Errno 28] No space left on device
```

**解决方案：**

1. **清理缓存**
   ```bash
   # 清理超过 7 天的缓存
   find cache -type f -mtime +7 -delete
   ```

2. **清理报告**
   ```bash
   # 清理超过 30 天的报告
   find output -name "*.docx" -mtime +30 -delete
   ```

3. **清理 Docker**
   ```bash
   docker system prune -a
   ```

---

## 6. 安全配置问题

### Q6.1: 如何保护 API Key？

**最佳实践：**

1. **使用环境变量**
   ```bash
   export MINIMAX_API_KEY=your-key
   ```

2. **使用 .env.local 文件**
   - 该文件在 .gitignore 中
   - 不会被提交到版本控制

3. **定期轮换密钥**
   - 每 3-6 个月更换一次

4. **限制密钥权限**
   - 只授予必要的权限

---

### Q6.2: 如何配置 HTTPS？

**使用 Let's Encrypt：**

```bash
# 1. 安装 Certbot
sudo apt install certbot python3-certbot-nginx

# 2. 获取证书
sudo certbot --nginx -d your-domain.com

# 3. 自动续期
sudo certbot renew --dry-run
```

**使用自签名证书（测试）：**

```bash
# 生成证书
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout /etc/nginx/ssl/server.key \
  -out /etc/nginx/ssl/server.crt

# Nginx 配置
ssl_certificate /etc/nginx/ssl/server.crt;
ssl_certificate_key /etc/nginx/ssl/server.key;
```

---

### Q6.3: 如何限制访问来源？

**Nginx 配置：**

```nginx
# 仅允许特定 IP 访问
location /api/ {
    allow 192.168.1.0/24;
    allow 10.0.0.0/8;
    deny all;
    proxy_pass http://backend:18765;
}
```

**防火墙配置：**

```bash
# Linux (ufw)
sudo ufw allow from 192.168.1.0/24 to any port 18765

# Linux (firewalld)
sudo firewall-cmd --add-rich-rule='rule family="ipv4" source address="192.168.1.0/24" port protocol="tcp" port="18765" accept' --permanent
```

---

### Q6.4: 如何检查依赖安全漏洞？

**Python 依赖：**

```bash
# 安装安全扫描工具
pip install pip-audit safety

# 扫描漏洞
pip-audit
safety check
```

**Node.js 依赖：**

```bash
cd pharmaintel-ui
npm audit
npm audit fix
```

---

## 7. 故障排查步骤

### 7.1 通用排查流程

```
1. 检查服务状态
   └─> 服务是否运行？
       ├─> 否：启动服务
       └─> 是：继续排查

2. 检查日志
   └─> 有错误信息？
       ├─> 是：根据错误信息处理
       └─> 否：继续排查

3. 检查配置
   └─> 配置是否正确？
       ├─> 否：修正配置
       └─> 是：继续排查

4. 检查网络
   └─> 网络是否正常？
       ├─> 否：检查网络配置
       └─> 是：继续排查

5. 检查资源
   └─> 资源是否充足？
       ├─> 否：释放资源
       └─> 是：联系支持
```

### 7.2 日志查看命令

```bash
# 后端日志
tail -f /var/log/pharmaintel/app.log

# Docker 日志
docker-compose logs -f backend

# 系统日志
journalctl -u pharmaintel -f

# Nginx 日志
tail -f /var/log/nginx/error.log
tail -f /var/log/nginx/access.log
```

### 7.3 常用诊断命令

```bash
# 检查端口占用
netstat -tlnp | grep 18765

# 检查进程
ps aux | grep python

# 检查磁盘空间
df -h

# 检查内存使用
free -m

# 检查 CPU 使用
top -p $(pgrep -f server.py)
```

### 7.4 重置环境

如果问题无法解决，可以尝试重置环境：

```bash
# 1. 停止服务
docker-compose down  # Docker 部署
# 或
sudo systemctl stop pharmaintel  # 系统服务

# 2. 清理缓存
rm -rf cache/*
rm -rf output/*

# 3. 重新安装依赖
pip install -r requirements.txt --force-reinstall
cd pharmaintel-ui && pnpm install --force

# 4. 重新配置
cp .env.example .env.local
nano .env.local

# 5. 重启服务
docker-compose up -d
# 或
sudo systemctl start pharmaintel
```

---

## 相关文档

- [部署指南](./DEPLOYMENT_GUIDE.md)
- [配置参数说明](./CONFIGURATION.md)
- [部署检查清单](./DEPLOYMENT_CHECKLIST.md)

---

**文档版本**: 1.0  
**最后更新**: 2026-03-31  
**维护者**: PharmaIntel Team
