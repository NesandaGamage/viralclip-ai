# Production Deployment Guide — ViralClip AI

> **Important:** Never run heavy video processing, FFmpeg rendering, or Whisper transcription inside GitHub Actions or GitHub Pages. Run the API server and dedicated `python -m app.worker` container on a cloud host with persistent storage or object storage.

## 1. Recommended Topology

| Component | Recommended Host | Notes |
| --- | --- | --- |
| Source Code & CI/CD | **GitHub + GitHub Actions** | Runs Ruff, pytest (with FFmpeg), TypeScript typecheck, Vite build, Docker checks |
| Database | **Supabase Postgres / Managed PostgreSQL 16** | Set `DATABASE_URL=postgresql+psycopg://...` |
| Backend API | **Railway / Fly.io / Render / Cloud Run / VPS** | Container from `ghcr.io/<owner>/<repo>/backend:latest` with `RUN_EMBEDDED_WORKER=false` |
| Background Worker | **Dedicated Worker Service (same image)** | Command: `python -m app.worker`, shared volume/object storage for media |
| Frontend SPA | **GitHub Pages / Vercel / Cloudflare Pages / Nginx** | Build-time `VITE_API_BASE_URL=https://api.your-domain.com` |

## 2. Required Production Environment Variables

Configure these in your cloud host secrets dashboard (never commit `.env`):

```env
APP_ENV=production
APP_DEBUG=false
FRONTEND_URL=https://your-frontend.example.com
BACKEND_PUBLIC_URL=https://api.your-domain.com
CORS_ORIGINS=https://your-frontend.example.com
JWT_SECRET_KEY=<48-byte random string>
TOKEN_ENCRYPTION_KEY=<Fernet key>
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/viralclip?sslmode=require
YOUTUBE_API_KEY=<YouTube Data API v3 key>
GOOGLE_CLIENT_ID=<OAuth 2.0 Client ID>
GOOGLE_CLIENT_SECRET=<OAuth 2.0 Client Secret>
GOOGLE_OAUTH_REDIRECT_URI=https://api.your-domain.com/api/youtube/oauth/callback
GEMINI_API_KEY=<optional>
OPENAI_API_KEY=<optional>
RUN_EMBEDDED_WORKER=false
```

## 3. Required GitHub Secrets

In your GitHub repository → **Settings → Secrets and variables → Actions**:
- `VITE_API_BASE_URL`: Public HTTPS URL of your deployed FastAPI backend (used by `deploy-frontend.yml`).
- `CLOUD_DEPLOY_WEBHOOK_URL`: Optional deploy hook triggered by `deploy-backend.yml` after pushing a new backend image to GHCR.

## 4. Database Initialization & Migrations

With `DATABASE_URL` pointing at PostgreSQL/Supabase:
```bash
cd backend
alembic upgrade head
# Or let FastAPI lifespan initialize missing tables on first boot:
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 5. YouTube API Verification & Quotas

- Default YouTube Data API v3 quota is **10,000 units/day**.
  - `search.list` ≈ 100 units
  - `videos.list` / `channels.list` ≈ 1 unit
  - `videos.insert` (upload Short) ≈ 1,600 units (~6 uploads/day on default quota)
- ViralClip AI tracks consumption in the `quota_usage` table and blocks calls before exhausting budget.
- For public publishing by multiple external creators, submit your Google Cloud OAuth consent screen for Google verification and request a YouTube API quota increase.
