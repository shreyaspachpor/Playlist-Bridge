# PlaylistBridge

[![CI/CD](https://github.com/shreyaspachpor/Playlist-Bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/shreyaspachpor/Playlist-Bridge/actions/workflows/ci.yml)

Move playlists between **Spotify** and **YouTube Music**, in either direction. PlaylistBridge finds each song on the other service, builds the new playlist song by song while you watch, and sets aside anything it can't match so you can pick the right version yourself.

**Live:** https://playlist-bridge-three.vercel.app · **API:** https://playlist-bridge.onrender.com/docs

## Features

- **Both directions.** Spotify → YouTube Music and YouTube Music → Spotify.
- **Up to 1,000 songs per playlist**, matched on title, artist and length.
- **Nothing goes missing quietly.** Unmatched songs land in a report with suggested alternatives and a manual search.
- **Transfer history** with per-song results.
- **No passwords.** Sign-in happens on Spotify's and Google's own pages (OAuth); tokens are encrypted at rest with Fernet.
- **Light, dark and system themes**, a `⌘K` command palette, and liquid-glass controls.

## Architecture

```mermaid
flowchart LR
  U[Browser] -->|HTTPS| V[Vercel<br/>React + Vite SPA]
  V -->|REST /api| R[Render<br/>FastAPI + Uvicorn]
  R --> S[(Supabase Postgres<br/>via Supavisor pooler)]
  R --> SP[Spotify Web API]
  R --> YT[YouTube Data API<br/>+ ytmusicapi]
  R -.optional.-> RD[(Redis cache)]
```

| Layer | Stack | Hosting |
| --- | --- | --- |
| Frontend | React 19, Vite 8, Tailwind CSS 4, TanStack Query, Motion, [Liquid Glass UI](https://liquidglass.onemorethink.dev) (WebGL2) | Vercel |
| Backend | FastAPI, SQLAlchemy 2, httpx, ytmusicapi, cryptography (Fernet), slowapi rate limits | Render (Python 3.14) |
| Database | PostgreSQL 17 | Supabase |
| Cache | Redis when `REDIS_URL` is set, in-memory otherwise | — |

### Repository layout

```
backend/
  server.py            FastAPI app, CORS, /api/health, startup schema sync
  api/                 auth.py, playlists.py, transfers.py (routers)
  services/            spotify_service.py, youtube_service.py, matching_engine.py
  core/                config, database, security (session + token encryption), cache
  models/              SQLAlchemy models and Pydantic schemas
  tests/               pytest suite (SQLite, no network)
frontend/
  src/App.jsx          routes: landing, onboarding, dashboard, transfer, report
  src/components/      TransferDemo, CommandPalette, ManualMatchModal, ui/, liquid-glass/
  public/              OAuth callback pages
render.yaml            Render service definition
.github/workflows/     CI/CD
```

## Run it locally

Requirements: Node 24, Python 3.11+ (3.14 in production).

```bash
# 1. Frontend dependencies (package.json lives at the repo root)
npm install

# 2. Backend
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cd ..

# 3. Both servers: Vite on https://localhost:5173, FastAPI on http://127.0.0.1:5000
npm run dev
```

Vite proxies `/api` to the backend. It serves HTTPS when `frontend/certs/localhost.pem` exists (Spotify requires an HTTPS redirect URI); create one with [mkcert](https://github.com/FiloSottile/mkcert) if you need real Spotify sign-in.

**Without API keys** the backend runs in *sandbox mode*: Spotify and YouTube calls are replaced by realistic fake data, so the whole flow works offline.

### Environment variables

Backend (`.env` at the repo root, or the Render dashboard):

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | prod | Postgres URL. On Render use Supabase's **pooler** host (`*.pooler.supabase.com:6543`), not `db.*.supabase.co`, which is IPv6-only. Defaults to local SQLite. |
| `FERNET_KEY` | prod | Encrypts stored OAuth tokens. Generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. The app refuses to start on Render without it. |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | for real Spotify | From the Spotify developer dashboard. |
| `SPOTIFY_REDIRECT_URI` | for real Spotify | e.g. `https://playlist-bridge-three.vercel.app/spotify-callback.html`. Must match the dashboard exactly. |
| `YOUTUBE_CLIENT_ID` / `YOUTUBE_CLIENT_SECRET` | for real YouTube | Google Cloud OAuth client (TV/limited-input device flow). |
| `FRONTEND_URL` | optional | Extra allowed CORS origins, comma-separated. |
| `REDIS_URL` | optional | Shared cache; falls back to in-memory. |

Frontend (Vercel project settings):

| Variable | Notes |
| --- | --- |
| `VITE_API_URL` | Backend base URL, e.g. `https://playlist-bridge.onrender.com`. Empty in local dev (the Vite proxy is used). |

## Tests and checks

```bash
cd backend && python -m pytest -q     # API, auth, ownership checks, schema sync
npm run lint                          # ESLint (React hooks rules)
npm run build                         # production bundle
```

## CI/CD

`.github/workflows/ci.yml` runs on every push and pull request:

1. **Frontend:** `npm ci`, lint and build.
2. **Backend:** pytest on Python 3.14.
3. **Deploy (master only, after both pass):** builds and deploys the frontend to Vercel production.
   Needs a `VERCEL_TOKEN` repository secret (Vercel → Account Settings → Tokens). Without it the step is skipped with a warning.

The backend deploys from Render's own GitHub integration on pushes that touch `backend/`. In the Render dashboard set **Auto-Deploy → After CI checks pass** so a failing build never reaches production. Render health-checks `GET /api/health`.

## Database schema

Tables are created on startup, and any model column missing from an existing table is added (additive only, idempotent). For renames, type changes or drops, move to Alembic.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Render deploy fails, logs show `tenant/user ... not found` | The Supabase free project is **paused** after a week of inactivity. Restore it in the Supabase dashboard, then redeploy. |
| `Network is unreachable` connecting to Postgres | `DATABASE_URL` points at Supabase's direct (IPv6) host. Use the pooler URL. |
| `No module named 'psycopg'` | SQLAlchemy 2.1 defaults to psycopg 3. The app pins `postgresql+psycopg2://` automatically; keep `psycopg2-binary` in requirements. |
| Spotify login returns `INVALID_CLIENT: Invalid redirect URI` | `SPOTIFY_REDIRECT_URI` must exactly match one registered in the Spotify dashboard. |
| First request after a while is slow | Render's free plan sleeps after 15 minutes idle; the first request wakes it (about 30–60 s). |

More: [incident postmortem](./docs/incident_postmortem.md).

## License

Code in `frontend/src/components/liquid-glass/` is from [Liquid Glass UI](https://github.com/bilalgursen/liquid-glass) (MIT). Photos in `frontend/public/img/` are from [Unsplash](https://unsplash.com) (Unsplash License). PlaylistBridge is not affiliated with Spotify or YouTube.
