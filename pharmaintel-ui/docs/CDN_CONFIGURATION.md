# CDN 配置指南

本文档介绍如何为 PharmaIntel 前端应用配置 CDN（内容分发网络）。

## 目录

1. [CDN 配置步骤](#cdn-配置步骤)
2. [缓存策略](#缓存策略)
3. [回源配置](#回源配置)
4. [构建与部署](#构建与部署)
5. [常见 CDN 服务商配置](#常见-cdn-服务商配置)

---

## CDN 配置步骤

### 1. 选择 CDN 服务商

推荐的 CDN 服务商：
- **阿里云 CDN** - 国内访问优化
- **腾讯云 CDN** - 国内访问优化
- **Cloudflare** - 全球加速，免费套餐可用
- **AWS CloudFront** - AWS 生态集成
- **七牛云 CDN** - 国内访问优化

### 2. 配置环境变量

在 `.env.production` 文件中设置 CDN 基础路径：

```bash
# CDN 基础路径
VITE_CDN_BASE_URL=https://cdn.example.com/pharmaintel/
```

### 3. 构建项目

使用 CDN 配置构建：

```bash
# 方式一：直接设置环境变量
VITE_CDN_BASE_URL=https://cdn.example.com/pharmaintel/ npm run build:prod

# 方式二：使用构建脚本
CDN_URL=https://cdn.example.com/pharmaintel/ npm run build:cdn
```

### 4. 上传静态资源

将构建产物上传到 CDN：

```bash
# 上传 dist 目录下的所有文件到 CDN
# 具体命令取决于 CDN 服务商
```

---

## 缓存策略

### 推荐缓存配置

| 文件类型 | 路径模式 | 缓存时间 | 说明 |
|---------|---------|---------|------|
| JS/CSS（带哈希） | `/assets/**/*.js`, `/assets/**/*.css` | 1年 | 内容哈希保证唯一性 |
| 图片资源 | `/assets/images/**/*` | 1年 | 内容哈希保证唯一性 |
| 字体文件 | `/assets/fonts/**/*` | 1年 | 内容哈希保证唯一性 |
| HTML 入口 | `/index.html` | 不缓存或短缓存 | 入口文件需要及时更新 |

### Nginx 缓存配置示例

```nginx
# 静态资源长期缓存
location ~* ^/assets/ {
    expires 1y;
    add_header Cache-Control "public, immutable";
    access_log off;
}

# HTML 文件不缓存
location ~* \.html$ {
    expires -1;
    add_header Cache-Control "no-cache, no-store, must-revalidate";
    add_header Pragma "no-cache";
}

# 启用 Gzip 压缩
gzip on;
gzip_vary on;
gzip_min_length 1024;
gzip_proxied any;
gzip_types text/plain text/css text/xml text/javascript application/javascript application/json application/xml;
gzip_comp_level 6;

# 启用 Brotli 压缩（如果支持）
brotli on;
brotli_comp_level 6;
brotli_types text/plain text/css text/xml text/javascript application/javascript application/json application/xml;
```

### CDN 缓存规则配置

```
# 阿里云 CDN 缓存规则示例
目录: /assets/
缓存时间: 1年

文件类型: .html
缓存时间: 0秒（不缓存）

文件类型: .js, .css
缓存时间: 1年
```

---

## 回源配置

### 回源策略

1. **回源 Host**：设置为源站域名
2. **回源协议**：推荐 HTTPS
3. **回源超时**：建议 30 秒
4. **回源重试**：建议 3 次

### 回源缓存配置

```nginx
# 源站 Nginx 配置
server {
    listen 443 ssl http2;
    server_name origin.example.com;

    # SSL 配置
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    # 静态资源目录
    root /var/www/pharmaintel/dist;

    # 预压缩文件支持
    gzip_static on;
    brotli_static on;

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

### 回源请求头配置

建议 CDN 添加以下回源请求头：

```
X-Forwarded-Proto: https
X-Real-IP: $client_ip
X-Forwarded-For: $client_ip
```

---

## 构建与部署

### 构建命令

```bash
# 开发构建
npm run build

# 生产构建（启用优化）
npm run build:prod

# 构建分析（可视化分析包大小）
npm run build:analyze

# CDN 构建
npm run build:cdn
```

### 部署流程

1. **构建项目**
   ```bash
   npm run build:prod
   ```

2. **上传到 CDN**
   ```bash
   # 使用阿里云 OSS 命令行工具
   aliyun oss cp -r dist/ oss://your-bucket/pharmaintel/ --update

   # 或使用 AWS S3
   aws s3 sync dist/ s3://your-bucket/pharmaintel/ --delete
   ```

3. **刷新 CDN 缓存**
   ```bash
   # 阿里云 CDN 刷新
   aliyun cdn RefreshObjectCaches --ObjectPath https://cdn.example.com/pharmaintel/index.html
   ```

### CI/CD 集成示例

```yaml
# GitHub Actions 示例
name: Deploy to CDN

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Setup Node.js
        uses: actions/setup-node@v3
        with:
          node-version: '18'

      - name: Install dependencies
        run: cd pharmaintel-ui && npm ci

      - name: Build with CDN
        run: cd pharmaintel-ui && npm run build:cdn
        env:
          CDN_URL: ${{ secrets.CDN_URL }}

      - name: Upload to CDN
        run: |
          # 上传命令根据 CDN 服务商调整
          echo "Upload to CDN"
```

---

## 常见 CDN 服务商配置

### 阿里云 CDN

1. 登录阿里云控制台
2. 进入 CDN 控制台
3. 添加域名，配置源站
4. 配置缓存规则：
   - `/assets/**` 缓存 365 天
   - `/*.html` 不缓存
5. 开启 HTTPS，配置证书
6. 开启 Gzip/Brotli 压缩

### 腾讯云 CDN

1. 登录腾讯云控制台
2. 进入 CDN 控制台
3. 添加域名，配置源站
4. 配置节点缓存过期配置
5. 开启 HTTPS 配置
6. 开启智能压缩

### Cloudflare

1. 添加站点到 Cloudflare
2. 更新域名 DNS 服务器
3. 配置 Page Rules：
   - `*/assets/*` - Cache Level: Cache Everything, Edge Cache TTL: 1 year
   - `*/index.html` - Cache Level: Bypass
4. 开启 Auto Minify
5. 开启 Brotli

### AWS CloudFront

1. 创建 CloudFront 分配
2. 配置源站（S3 或自定义源）
3. 配置缓存行为：
   - Default TTL: 0
   - `/assets/*` 缓存策略：CachingOptimized
4. 配置 Lambda@Edge 处理 SPA 路由
5. 配置 HTTPS 证书

---

## 性能优化建议

### 1. 启用 HTTP/2 或 HTTP/3

确保 CDN 支持 HTTP/2 或 HTTP/3，以实现多路复用。

### 2. 启用预连接

在 `index.html` 中添加预连接：

```html
<head>
  <link rel="preconnect" href="https://cdn.example.com">
  <link rel="dns-prefetch" href="https://cdn.example.com">
</head>
```

### 3. 资源预加载

```html
<head>
  <link rel="preload" href="https://cdn.example.com/assets/vendor/vendor-react-[hash].js" as="script">
  <link rel="preload" href="https://cdn.example.com/assets/styles/index-[hash].css" as="style">
</head>
```

### 4. 启用 Gzip/Brotli 压缩

构建时已自动生成 `.gz` 和 `.br` 压缩文件，确保 CDN 正确返回：

- 客户端支持 Brotli 时返回 `.br` 文件
- 客户端支持 Gzip 时返回 `.gz` 文件
- 否则返回原始文件

---

## 监控与告警

### 推荐监控指标

- CDN 命中率（建议 > 95%）
- 回源带宽
- 平均响应时间
- 错误率（4xx/5xx）

### 告警配置

- 命中率低于 90% 时告警
- 回源失败率高于 1% 时告警
- 响应时间超过 1 秒时告警

---

## 故障排查

### 常见问题

1. **资源 404 错误**
   - 检查 CDN 路径配置
   - 确认文件已正确上传

2. **缓存未生效**
   - 检查缓存规则配置
   - 确认响应头包含正确的 Cache-Control

3. **跨域问题**
   - 配置 CDN CORS 规则
   - 确保字体文件允许跨域访问

### CORS 配置示例

```nginx
# Nginx CORS 配置
location ~* \.(woff2?|ttf|otf|eot)$ {
    add_header Access-Control-Allow-Origin "*";
    add_header Access-Control-Allow-Methods "GET, OPTIONS";
    add_header Access-Control-Allow-Headers "Origin, Content-Type, Accept";
}
```

---

## 相关文档

- [Vite 构建配置](https://vitejs.dev/guide/build.html)
- [阿里云 CDN 文档](https://help.aliyun.com/product/27099.html)
- [Cloudflare 文档](https://developers.cloudflare.com/)
