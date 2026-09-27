# Docker Deployment Guide

This guide explains how to deploy PharmaIntel using Docker.

## Prerequisites

- Docker 20.10+
- Docker Compose 2.0+
- 4GB+ RAM (for Playwright browser)
- 10GB+ disk space

## Quick Start

### 1. Build and Run (Development)

```bash
# Build the image
docker build -t pharmaintel:latest .

# Run the container
docker run -d \
  --name pharmaintel \
  -p 18765:18765 \
  -e MINIMAX_API_KEY=your_api_key \
  -v $(pwd)/output:/app/output \
  -v $(pwd)/cache:/app/cache \
  pharmaintel:latest
```

### 2. Using Docker Compose (Recommended)

```bash
# Development mode (API only)
docker-compose up -d

# Production mode (API + Frontend + Redis)
docker-compose --profile production up -d
```

### 3. Access the Application

- API: http://localhost:18765
- API Docs: http://localhost:18765/docs
- Frontend (production): http://localhost

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `PORT` | API server port | 18765 |
| `HOST` | API server host | 0.0.0.0 |
| `LLM_PROVIDER` | LLM provider (minimax/openai/anthropic) | minimax |
| `MINIMAX_API_KEY` | MiniMax API key | - |
| `OPENAI_API_KEY` | OpenAI API key | - |
| `ANTHROPIC_API_KEY` | Anthropic API key | - |

## Volume Mounts

| Path | Description |
|------|-------------|
| `/app/output` | Generated reports |
| `/app/cache` | API response cache |
| `/app/data` | SQLite database |

## Health Check

```bash
# Check container health
docker ps

# Manual health check
curl http://localhost:18765/health
```

## Logs

```bash
# View logs
docker logs pharmaintel

# Follow logs
docker logs -f pharmaintel
```

## Troubleshooting

### Playwright Browser Issues

If Playwright fails to start:

```bash
# Reinstall browsers
docker exec pharmaintel playwright install chromium --with-deps
```

### Memory Issues

If container runs out of memory:

```bash
# Increase Docker memory limit
docker run --memory=4g ...
```

### Network Issues

If API is not accessible:

```bash
# Check port binding
docker port pharmaintel

# Check network
docker network ls
```

## Production Deployment

### 1. Use HTTPS

Add SSL certificates and update nginx.conf:

```nginx
server {
    listen 443 ssl;
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
    # ...
}
```

### 2. Add Authentication

Implement JWT authentication in server.py.

### 3. Scale with Multiple Instances

```bash
docker-compose up -d --scale pharmaintel-api=3
```

### 4. Use External Database

Replace SQLite with PostgreSQL for better scalability.

## Updating

```bash
# Pull latest code
git pull

# Rebuild and restart
docker-compose build
docker-compose up -d
```

## Backup

```bash
# Backup data directory
docker run --rm -v pharmaintel_data:/data -v $(pwd):/backup \
  alpine tar czf /backup/backup.tar.gz /data
```
