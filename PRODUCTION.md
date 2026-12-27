# RegOps AI — Production Deployment Runbook

## 1. Quick Start (Docker Compose Production Stack)

```bash
export POSTGRES_PASSWORD="strong-random-password"
export REGOPS_API_KEYS="operator-key-1,operator-key-2"
export REGOPS_ADMIN_KEYS="admin-key-1"
export GROQ_API_KEY="your-groq-key"       # optional if LOCAL_ONLY=true
export GEMINI_API_KEY="your-gemini-key"   # optional if LOCAL_ONLY=true
export CORS_ORIGINS="https://regops.yourdomain.com"

docker compose -f docker-compose.prod.yml up -d --build
```

Services started:
- **PostgreSQL 16** (internal network only, healthchecked, persistent volume `postgres_data`)
- **Qdrant** (internal network only, persistent volume `qdrant_data`)
- **FastAPI API** (`:8000`, non-root `regops` user, JSON logs, `AUTH_ENABLED=true`, demo endpoints disabled, fail-fast Postgres checkpointer)
- **Nginx + React SPA** (`:80`, proxies `/api/` → `api:8000`, security headers enabled)

## 2. Environment Variables

| Variable | Production Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | `production` | Enables strict auth, disables demo routes & memory checkpointer fallback |
| `AUTH_ENABLED` | `true` (when prod) | Requires `X-API-Key` or `Authorization: Bearer <key>` on mutating routes |
| `REGOPS_API_KEYS` | *required* | Comma-separated operator/reviewer API keys (constant-time `hmac.compare_digest`) |
| `REGOPS_ADMIN_KEYS` | *required* | Comma-separated admin API keys |
| `ALLOW_DEMO_ENDPOINTS` | `false` (when prod) | Blocks `/demo/reset` & `/demo/seed` |
| `ALLOW_MEMORY_CHECKPOINTER_FALLBACK` | `false` (when prod) | Fails startup instead of silently losing paused human-review threads |
| `LOCAL_ONLY` | `false` | When `true`, blocks all Gemini/Groq calls across `extractor_node`, `differ_node`, SLM analyzer & Copilot |
| `MAX_UPLOAD_MB` | `25` | Hard PDF upload size cap (also validates `%PDF-` magic bytes & path safety) |
| `CORS_ORIGINS` | explicit origins | Comma-separated allowed browser origins |
| `LOG_FORMAT` / `LOG_LEVEL` | `json` / `INFO` | Structured JSON logs with `X-Request-ID`, method, path, status, latency_ms |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `10` / `20` | SQLAlchemy Postgres pool tuning (`pool_pre_ping=True`) |

## 3. Operational Endpoints

- `GET /health` — liveness/readiness probe checking Postgres and Qdrant (`503` if degraded)
- `GET /metrics` — Prometheus exposition format (`?format=json` for structured JSON)
- `GET /audit_log/verify` — cryptographically verifies the entire SHA-256 audit hash chain and returns `{valid, checked_entries, broken_at_id, reason}`
- `POST /upload/async` → `202 Accepted` with `job_id`; poll `GET /jobs/{job_id}` or `GET /jobs`

## 4. Production Hardening Checklist

- Terminate TLS at a reverse proxy / load balancer (Caddy, ALB, Cloudflare, Ingress) in front of `frontend:80` and restrict port `8000` to internal traffic.
- Back up `postgres_data` (daily `pg_dump` + PITR) and `qdrant_data` snapshots.
- Periodically verify `GET /audit_log/verify` from monitoring and archive chain tips to immutable storage (e.g. S3 Object Lock) for external anchoring.
- Run a dedicated worker queue (Celery/ARQ + Redis) when scaling beyond 1 API replica or ingesting 200+ page circulars concurrently.
