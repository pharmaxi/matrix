# PharmaIntel Frontend Dockerfile
# Multi-stage build for optimized production image
# Build: docker build --build-arg NODE_VERSION=24 -t pharmaintel-frontend:prod .

ARG NODE_VERSION=24

# Stage 1: Build React application
FROM node:${NODE_VERSION}-alpine as builder

WORKDIR /app

ARG NPM_REGISTRY=https://registry.npmjs.org

RUN npm install -g pnpm@11.25.0

RUN pnpm config set registry ${NPM_REGISTRY}

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml .npmrc ./

RUN pnpm install --frozen-lockfile

COPY . .

ARG VITE_API_URL=
ENV VITE_API_URL=${VITE_API_URL}

RUN pnpm build

# Stage 2: Production image with Nginx
FROM nginx:alpine as runtime

LABEL maintainer="PharmaIntel Team"
LABEL version="2.5.0"
LABEL description="PharmaIntel Frontend - Nginx Server"
LABEL org.opencontainers.image.source="https://github.com/pharmaintel/pharmaintel"
LABEL org.opencontainers.image.description="Production frontend image for PharmaIntel"
LABEL org.opencontainers.image.licenses="MIT"

RUN apk add --no-cache curl tzdata && \
    rm -rf /var/cache/apk/*

RUN addgroup -g 1000 -S nginxuser && \
    adduser -S -D -H -u 1000 -h /var/cache/nginx -s /sbin/nologin -G nginxuser -g nginxuser nginxuser

COPY --from=builder /app/dist /usr/share/nginx/html

COPY nginx.conf /etc/nginx/conf.d/default.conf

RUN chown -R nginxuser:nginxuser /usr/share/nginx/html && \
    chown -R nginxuser:nginxuser /var/cache/nginx && \
    chown -R nginxuser:nginxuser /var/log/nginx && \
    chown -R nginxuser:nginxuser /etc/nginx/conf.d

RUN touch /var/run/nginx.pid && \
    chown -R nginxuser:nginxuser /var/run/nginx.pid

RUN sed -i 's/user nginx;/user nginxuser;/' /etc/nginx/nginx.conf

USER nginxuser

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
