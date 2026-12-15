# VideoDL

Download playlists and tracks from YouTube, SoundCloud, and other yt-dlp-supported sites as tagged MP3s you download straight from the browser. Next.js UI + Python FastAPI backend with a durable SQLite download queue. No shared music library, no server-side library writes.

## Features

- **Load metadata**: Paste a playlist/track URL and review/edit album metadata and cover art
- **One-off download**: Download with live progress → reorder/edit tracks → **Download as MP3/ZIP**
- **Queue mode**: Add jobs to a durable background queue; the worker tags files in place
- **Current Queue** page with progress, cancel, retry, re-download, and history cleanup
- YouTube cookies for login-required content (dtp-os sync or manual upload)
- Public YouTube channel catalog export used by the dtp-os Twitch panel

## Requirements

- Docker and Docker Compose
- A playlist or track URL from a supported site

## Quick Start

1. Copy `.env.example` to `.env` (defaults work for local use).

2. Start:

```bash
# Local dev (web on 8546)
docker compose -f docker-compose.local.yml up --build

# Production-style compose with the nginx gateway (loopback)
docker compose up --build
```

3. Open:
   - **Local dev**: http://localhost:8546 (direct web port; no password unless `SITE_PASSWORD` is set)
   - **Production gateway** (loopback): http://127.0.0.1:8547
   - **API** (loopback only, cookie sync): http://127.0.0.1:8545

## Public hostname (Runtipi / Traefik)

To expose VideoDL on a custom domain like dtp-tunes (e.g. `videodl.waifu.bond`):

1. Set in `.env`:

```bash
VIDEODL_DOMAIN=videodl.example.com
SITE_PASSWORD=your-secure-password
```

2. Create a DNS **A record** for `VIDEODL_DOMAIN` → your public IP.

3. Start with the Runtipi overlay:

```bash
docker compose -f docker-compose.yml -f docker-compose.runtipi.yml up -d --build
```

4. Open `https://videodl.example.com` — sign in with `SITE_PASSWORD`.

See [`docs/RUNTIPI_DEPLOYMENT.md`](docs/RUNTIPI_DEPLOYMENT.md) for full DNS, Traefik, and troubleshooting steps.

## Password protection

When `SITE_PASSWORD` is set in `.env`, the Next.js UI shows a login screen (same
pattern as sway-drive). Leave it empty for local dev with no gate.

- Auth is UI-only (`localStorage` flag after `POST /api/auth`)
- The FastAPI API on loopback (`127.0.0.1:8545`) is separate — used by dtp-os cookie sync
- Rebuild/restart the `web` service after changing `SITE_PASSWORD`

## YouTube cookies (local)

yt-dlp uses `./data/cookies/youtube.cookies.txt` when that file exists (`COOKIES_DIR`).

The dtp-os Twitch panel also uses this loopback API to refresh a YouTube video catalog.
`POST /youtube/catalog` accepts `{"channel_url": "https://www.youtube.com/@SummerDanceForever"}`.
Poll `GET /youtube/catalog/{jobId}` for the completed `entries` of video IDs and durations
in seconds. The export reads the public Videos tab without cookies or media downloads.
On the public domain the same routes are proxied as `/api/youtube/catalog` (the gateway
sends everything except `/health` to the Next.js UI, which proxies `auth`, `cookies`,
`metadata`, `queue`, `progress`, and `youtube/catalog` to the API).

**Recommended (local Chrome):** open the dtp-os toolbar → **VideoDL Cookies** → **Sync now**. Stay signed in to YouTube in that Chrome profile. Optional auto-sync every 6 hours. The extension POSTs a Netscape cookie file to `http://127.0.0.1:8545/cookies/upload` — cookies never go through the Next.js UI.

**Manual:** export a Netscape `cookies.txt` and upload it on the home page.

VideoDL must be running for a sync to land. YouTube bot-checks can still fail even with fresh cookies.

## Download modes

| Mode | Behavior |
|------|----------|
| **One-off** | Enqueues `mode=oneOff`, polls that job, opens `/order?jobId=…` at `readyForReview`, then downloads the tagged MP3s from the review page |
| **Queue** | Enqueues `mode=queue`, resets the home form immediately, stays on `/`. Worker tags files in place and marks the job `completed`; download from Current Queue |

## Queue lifecycle

```
queued → downloading → readyForReview          # one-off (manual review)
queued → downloading → finalizing → completed  # queue auto-tag
failed / cancelled                             # terminal
```

- Startup recovers stale `downloading` / `finalizing` leases back to `queued`.
- Cancel stops queued jobs immediately and terminates an active yt-dlp process when possible.
- Retry requeues `failed` / `cancelled` jobs.
- Tagged files stay in `${DATA_DIR}/jobs/<jobId>/` until the job is removed from the queue. Durable state lives at `${DATA_DIR}/queue.sqlite3` (WAL). Back up that file with `data/` if you care about in-flight history.

## Project structure

```
dtp-videodl/
├── docker-compose.yml / docker-compose.local.yml / docker-compose.runtipi.yml
├── gateway/nginx.conf          # nginx reverse proxy (production)
├── docs/RUNTIPI_DEPLOYMENT.md  # custom domain + Traefik runbook
├── api/
│   ├── main.py                 # REST endpoints
│   └── app/
│       ├── queue_store.py      # SQLite queue
│       ├── queue_worker.py     # Bounded workers
│       ├── download_service.py
│       └── library_service.py  # Track tagging, ZIP creation, cleanup
├── ui/
│   ├── app/page.js             # Home (one-off + queue)
│   ├── app/order/              # One-off review / download
│   ├── app/queue/              # Current Queue
│   └── components/AppHeader.js
└── data/                       # jobs/, out/, queue.sqlite3
```

## Development / tests

```bash
cd api && pip install -r requirements.txt httpx pytest
DATA_DIR=/tmp/videodl-test pytest -q
cd ../ui && npm ci && npm run lint && npm run build
```

## Security notes

- VideoDL has **no user authentication** on the FastAPI loopback API (`127.0.0.1:8545`).
- Set `SITE_PASSWORD` before exposing the web UI on a public hostname.
- Keep the API port loopback-only; do not forward 8545 on your router.
- API port `8545` and gateway diagnostic port `8547` are bound to `127.0.0.1` only.
- Do not expose filesystem paths or cookies through the browser APIs.
- The dtp-os VideoDL Cookies tool may POST a Netscape cookie file to the loopback API only (`http://127.0.0.1` / `http://localhost`).

## Notes

- `api/requirements.txt` pins the `yt-dlp` version. When YouTube changes break metadata or downloads, bump that pin and rebuild: `docker compose build --no-cache api`.
- All processing happens locally — no cloud uploads of your media
- Ensure you have rights to download/convert the content
- Site terms of service and copyright laws may prohibit downloading content
- “Completed” means the tagged files are ready in the job directory for download from Current Queue
