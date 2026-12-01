# M1 UI (G§4.4): multi-stage, pinned bases, non-root nginx on 8080.
#   docker build -t ui:<sha> services/ui
FROM node:24.20.0-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29.4-alpine
# Pull fixed Alpine packages (Trivy found fixable CRITICALs in brotli and openssl).
USER root
RUN apk upgrade --no-cache
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Writes /config.js from API_BASE_URL at start, so no address is baked in (CLAUDE.md §1.19).
COPY --chmod=0755 docker-entrypoint.sh /docker-entrypoint.d/40-write-config.sh
COPY --from=build /app/dist /usr/share/nginx/html
USER 101
EXPOSE 8080
