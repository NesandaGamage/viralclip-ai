# ViralClip AI — Automated YouTube Shorts Studio

ViralClip AI is a production-oriented full-stack platform that discovers weekly trending long-form YouTube videos, analyzes authorised source footage using Whisper AI and OpenCV, automatically extracts sentence-complete vertical 9:16 Shorts (1080×1920) with animated captions via FFmpeg, and publishes directly to a connected YouTube channel via official OAuth 2.0 and the YouTube Data API v3.

> **Honesty & Compliance Guarantee**
> - **Zero fake stats or simulated uploads.** Every dashboard KPI, chart, upload, and transcript comes directly from the database, FFmpeg/OpenCV/Whisper, or official Google/YouTube APIs.
> - **Rights-gated processing.** Source videos require explicit copyright/permission confirmation before transcription, clipping, or rendering. ViralClip AI never downloads or re-uploads arbitrary third-party YouTube videos.
> - **No secrets in frontend or git.** All API keys and OAuth tokens stay strictly on the backend, with OAuth access/refresh tokens encrypted at rest via Fernet.

---

## Architecture

```text
viralclip-ai/
├── .github/workflows/       # CI (Ruff, pytest + FFmpeg, tsc, Vite, Docker), Android APK/AAB, GHCR, GH Pages
├── backend/                 # Python 3.12 + FastAPI + SQLAlchemy (PostgreSQL / SQLite)
│   ├── app/api/             # REST endpoints (auth + refresh, discovery, resumable upload, clips, youtube, jobs, analytics)
│   ├── app/core/            # Config (Capacitor CORS included), scrypt/JWT/Fernet security, database, quota & rate limiting
│   ├── app/models/          # ORM entities across discovery, sources, clips, uploads, analytics, jobs, refresh tokens
│   ├── app/services/        # YouTube v3 API, OAuth 2.0, Whisper, OpenCV, FFmpeg, AI analyzer, ASS/SRT/VTT captions
│   ├── app/worker.py        # Standalone background worker process (never run video jobs in GH Actions)
│   ├── alembic/             # Database migrations
│   └── tests/               # Pytest suite (13 tests incl. real FFmpeg/OpenCV 1080x1920 render & chunked uploads)
├── frontend/                # React 18 + TypeScript + Tailwind CSS v3 + Recharts + Capacitor 8 Android
│   ├── android/             # Native Android Studio project (com.viralclip.ai, API 29-36, APK & AAB)
│   └── capacitor.config.ts  # Capacitor 8 configuration & native plugin settings
├── docker-compose.yml       # PostgreSQL + FastAPI backend + dedicated worker + Nginx frontend
├── .env.example             # Safe configuration template
├── ANDROID_SETUP.md         # Android build, signing, emulator/device connectivity & install guide
└── DEPLOYMENT.md            # Production deployment instructions
```

---

## Core Features

1. **Weekly Viral Video Discovery** — Searches the last 7 days across 11 niches (`Technology`, `Entertainment`, `Science`, `Education`, `Business`, `Podcasts`, `Gaming`, `Psychology`, `Interesting facts`, `News and documentaries`, `Space and science`) plus `AUTO DISCOVERY`. Ranks videos with a **0–100 Viral Potential Score** separating **Measured Stats (0–70)** (outlier ratio vs channel baseline, engagement rate, view velocity, recency) from **AI Prediction (0–30)** (hook curiosity framing, clip extraction richness, breakout momentum).
2. **Authorised Video Analysis** — Upload MP4/MOV/MKV/WebM/AVI source footage, confirm reuse rights, probe specs via FFprobe, extract 16 kHz audio via FFmpeg, transcribe with **Whisper AI** (`faster-whisper` local or OpenAI Whisper API), and detect scene transitions via **OpenCV**.
3. **Automatic Clip Extraction & 9:16 Rendering** — Selects variable-duration (15–60 s) sentence-complete candidate clips using **Gemini**, **OpenAI**, or the transparently labeled deterministic **`rule_based_nlp`** engine. Renders **1080×1920 MP4** via FFmpeg with OpenCV face/motion subject tracking, zero black bars, and synced AAC audio.
4. **Animated Captions & Subtitle Export** — Word/phrase-level sync, punctuation, keyword highlights, YouTube Shorts safe-zone positioning, **5 presets** (`Modern`, `Minimal`, `Bold Viral`, `Podcast`, `Documentary`), live browser overlay editor, ASS burn-in, and `.srt` / `.vtt` / `.ass` downloads.
5. **Metadata Optimization & Direct YouTube Publishing** — Generates non-clickbait titles, SEO descriptions, hashtags, tags, and pinned comments. Official **Google OAuth 2.0** (CSRF state, offline refresh tokens, Fernet encryption) + resumable **YouTube Data API v3** uploads (`private`, `unlisted`, `public`, immediate or scheduled) with quota enforcement and retries.
6. **Analytics Feedback Loop** — Syncs real Shorts views, likes, and comments from YouTube Data API v3, visualizes performance by caption preset with Recharts, and tunes future clip-selection weights automatically once 3+ Shorts have recorded views.

---

## Quick Start (Local Development)

### Prerequisites
- Python **3.11+**
- Node.js **20+**
- **FFmpeg** & **FFprobe** installed on `PATH` (plus `fonts-dejavu-core` / `fonts-liberation` on Linux for ASS caption burn-in)

### 1. Configure Environment
```bash
cp .env.example .env
```
Generate secure secrets for production (or leave blank in local dev to auto-generate gitignored dev keys under `data/`):
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2. Start Backend API
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs`

### 3. Start Frontend Dev Server
```bash
cd frontend
npm install
npm run dev
```
App URL: `http://localhost:5173`

### 4. Run Full Test & Quality Checks
```bash
# Backend
cd backend && source .venv/bin/activate
ruff check app tests
pytest -v

# Frontend
cd frontend
npm run typecheck
npm run build
```

---

## Configuring External API Credentials

| Variable | Purpose | Required? | Where to Obtain |
| --- | --- | --- | --- |
| `YOUTUBE_API_KEY` | Weekly 7-day trend discovery & channel outlier scoring | For Discover Trends | Google Cloud Console → Enable **YouTube Data API v3** → Credentials → Create API Key |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Official OAuth 2.0 YouTube channel connection & direct upload | For Uploading & Analytics Sync | Google Cloud Console → OAuth Consent Screen + OAuth 2.0 Client ID (Web app) with redirect URI `{BACKEND_PUBLIC_URL}/api/youtube/oauth/callback` |
| `GEMINI_API_KEY` | LLM semantic clip analysis & metadata generation | Optional (falls back to transparent `rule_based_nlp`) | Google AI Studio |
| `OPENAI_API_KEY` | OpenAI Whisper API & GPT clip/metadata analysis | Optional (`faster-whisper` runs locally without a key) | OpenAI Platform |
| `DATABASE_URL` | PostgreSQL / Supabase connection string | Optional (defaults to SQLite for local dev) | Supabase / Neon / Managed Postgres |

### Google OAuth 2.0 Scopes Used
- `https://www.googleapis.com/auth/youtube.upload`
- `https://www.googleapis.com/auth/youtube.readonly`
- `https://www.googleapis.com/auth/yt-analytics.readonly`

---

## Docker Compose (All Services)

```bash
cp .env.example .env
# Edit .env with your credentials and POSTGRES_PASSWORD
docker compose up --build
```
This runs:
- `postgres` (PostgreSQL 16)
- `backend` (FastAPI API server on `:8000`, embedded worker disabled)
- `worker` (Dedicated background worker running FFmpeg/OpenCV/Whisper/uploads)
- `frontend` (Nginx serving built React SPA & proxying `/api/` on `:80`)

See [DEPLOYMENT.md](DEPLOYMENT.md) for cloud deployment details.

---

## License

MIT — see [LICENSE](LICENSE).
