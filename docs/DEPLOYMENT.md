# GeoSense AI — Production Deployment Guide

## 1. Architecture Overview

Production deployment uses `docker-compose.prod.yml` with six containerized services:
1. `db` (`postgis/postgis:16-3.4-alpine`) with persistent `geosense_prod_pgdata` volume
2. `redis` (`redis:7-alpine`) with AOF persistence and 512 MB LRU memory cap
3. `backend` (FastAPI + Uvicorn 4 workers + proxy headers)
4. `celery-worker` (4 background workers for ingestion, training, downscaling & reports)
5. `frontend` (Static Vite production bundle served via Nginx)
6. `nginx` (Reverse proxy routing `/api/*` → FastAPI and `/` → Frontend SPA with TLS termination)

---

## 2. Pre-Deployment Checklist

1. Create `backend/.env` from `backend/.env.example`:
   - Set `APP_ENV=production`, `DEBUG=false`, `COOKIE_SECURE=true`, `DEMO_MODE=false` (for live deployments).
   - Generate a cryptographically strong `JWT_SECRET_KEY`:
     ```bash
     python3 -c "import secrets; print(secrets.token_urlsafe(48))"
     ```
   - Set `CORS_ORIGINS` strictly to your HTTPS production domain (e.g. `https://geosense.yourdomain.edu`).
   - Configure strong `POSTGRES_USER` and `POSTGRES_PASSWORD`.
2. Verify configuration without exposing secrets:
   ```bash
   curl -s https://geosense.yourdomain.edu/api/v1/system/configuration-status | jq .
   ```

---

## 3. Deploying to a Linux VM

```bash
git clone <your-repo-url> geosense-ai
cd geosense-ai
export POSTGRES_USER=geosense
export POSTGRES_PASSWORD="<strong-password>"
export VITE_API_BASE_URL="/api/v1"

docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml exec backend python /app/scripts/migrate_db.py
```

---

## 4. HTTPS & Reverse Proxy Configuration

Mount Let's Encrypt certificates (`fullchain.pem`, `privkey.pem`) under `infrastructure/certs/` and enable the TLS server block in `infrastructure/nginx/geosense.conf`:

```nginx
server {
    listen 443 ssl http2;
    server_name geosense.yourdomain.edu;

    ssl_certificate /etc/nginx/certs/fullchain.pem;
    ssl_certificate_key /etc/nginx/certs/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    ...
}
```

---

## 5. Optional S3-Compatible Object Storage

Set `STORAGE_BACKEND=s3` along with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, and `AWS_S3_BUCKET` in `backend/.env` when storing large multi-year GeoTIFF archives off-host. Local persistent Docker volumes (`geosense_prod_storage`, `geosense_prod_artifacts`) are used by default with zero cloud charges.
