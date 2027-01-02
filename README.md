<div align="center">
  <img width="108" height="108" alt="MusicBot Logo" src="docs/images/logo.png" />

  <h1>MusicBot</h1>

  <p>
    <strong>Feature-rich, multi-server Discord music bot with Lavalink &amp; FFmpeg playback, audio filters, multilingual controls, and a React web dashboard.</strong>
  </p>

  <p>
    <a href="https://github.com/Marton252/MusicBot/releases/latest"><img alt="Latest Release" src="https://img.shields.io/github/v/release/Marton252/MusicBot?style=flat&color=4285F4&label=release" /></a>
    <a href="https://github.com/Marton252/MusicBot/actions/workflows/ci.yml"><img alt="CI Status" src="https://img.shields.io/github/actions/workflow/status/Marton252/MusicBot/ci.yml?branch=main&style=flat&label=CI" /></a>
    <a href="https://python.org"><img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat&logo=python&logoColor=white" /></a>
    <a href="https://ghcr.io/marton252/musicbot"><img alt="Docker GHCR" src="https://img.shields.io/badge/Docker-ghcr.io-2496ED?style=flat&logo=docker&logoColor=white" /></a>
    <a href="LICENSE"><img alt="GPL-3.0 License" src="https://img.shields.io/github/license/Marton252/MusicBot?style=flat&color=10A37F" /></a>
  </p>

  <p>
    <a href="#quick-start">Quick Start</a> &bull;
    <a href="#key-features">Features</a> &bull;
    <a href="#commands">Commands</a> &bull;
    <a href="#dashboard">Dashboard</a> &bull;
    <a href="#architecture">Architecture</a> &bull;
    <a href="#privacy--security">Security</a> &bull;
    <a href="#testing">Testing</a>
  </p>
</div>

<br />

<div align="center">
  <img alt="MusicBot Live React Web Dashboard" src="docs/images/dashboard.png" width="100%" />
  <sub><em>Real-time React + Tailwind CSS Web Dashboard showing server metrics, Lavalink v4 node status, CPU/RAM/Ping performance charts, and live log streaming.</em></sub>
</div>

<br />

**MusicBot** is a self-hosted, multi-server Discord music bot built with **Python 3.12 (`discord.py`)**, **Lavalink / Wavelink**, and a **Quart + React / Vite** web dashboard. It delivers slash-command playback across YouTube, SoundCloud, and Spotify, real-time audio filters, persistent saved queues in SQLite, English/Hungarian localization, and production-ready multi-arch Docker deployments via GHCR.

> **Self-Hosted & Hardened:** Runs entirely on your own infrastructure with bcrypt-hashed dashboard credentials, signed session cookies, login rate limiting, Content Security Policy (CSP), WebSocket `Origin` validation, strict media URL allowlisting, and isolated Lavalink Docker networking. See [SECURITY.md](SECURITY.md) for full details.

---

## Key Features

- **Slash-Command Music Controls** — Concise top-level Discord slash commands with live autocomplete for search queries and saved queues.
- **Interactive Now-Playing Panel** — Persistent control embed with pause/resume, skip, stop, queue viewer, shuffle, repeat, volume, audio filters, lyrics, and bug reporting.
- **Multi-Source Playback** — Supports YouTube, SoundCloud, and Spotify via Lavalink v4 (default) or the built-in `yt-dlp` + FFmpeg fallback backend.
- **Real-Time Audio Filters** — Switch cleanly between `none`, `bassboost`, `nightcore`, `vaporwave`, `karaoke`, and `8d`.
- **Persistent Saved Queues** — Save, list, and reload server playlists anytime with `/save`, `/saved`, and `/load` backed by SQLite.
- **Real-Time React Web Dashboard** — Live telemetry (uptime, latency, guilds, voice clients, CPU/RAM history), WebSocket log streaming with severity filtering, restart controls, and role-based user management.
- **Multilingual Support** — Per-server localization for **English** and **Hungarian** (`/language`).
- **Production Automation** — Automated CI (Gitleaks, Python unit tests, dashboard lint/build, Docker dry-run), CodeQL scanning, monthly grouped Dependabot updates, and multi-arch (`amd64` / `arm64`) GHCR container releases with SLSA provenance.

---

## Quick Start

### Requirements

| Tool | Version | Notes |
| --- | --- | --- |
| **Python** | `3.12+` | Required for local development |
| **Node.js** | `22` recommended | Required to build the React dashboard (`dash-ui`) |
| **FFmpeg** | Latest stable on `PATH` | Required for FFmpeg fallback playback |
| **Docker** | Compose v2 *(optional)* | Recommended for self-contained Bot + Lavalink deployment |

### Docker (Recommended)

Use the published multi-arch image from [**GitHub Container Registry**](https://ghcr.io/marton252/musicbot):

```bash
mkdir musicbot && cd musicbot
curl -O https://raw.githubusercontent.com/Marton252/MusicBot/main/.env.example
curl -O https://raw.githubusercontent.com/Marton252/MusicBot/main/docker-compose.example.yml
mkdir -p lavalink
curl -o lavalink/application.yml.example https://raw.githubusercontent.com/Marton252/MusicBot/main/lavalink/application.yml.example

cp .env.example .env
cp docker-compose.example.yml docker-compose.yml

# Edit .env (set DISCORD_TOKEN, CLIENT_ID, DASHBOARD_ADMIN_PASSWORD, LAVALINK_PASSWORD), then start:
docker compose up -d
```

The copied compose file starts both the bot and the internal Lavalink node, pins an immutable GHCR image digest, persists SQLite data in a Docker volume, and exposes `${DASHBOARD_PORT:-25825}` for the dashboard. Set a strong `LAVALINK_PASSWORD` in `.env` before starting; the example intentionally has no shared default password.

> **Reverse-Proxy Note:** The repository's `docker-compose.yml` is a separate local reverse-proxy variant expecting an external `proxy_net`. Use `docker-compose.example.yml` for the self-contained bot + Lavalink stack.

Docker networking is split intentionally:
- `bot` joins `dashboard_net` and `audio_net`.
- `lavalink` joins only `audio_net` and uses `expose` (not `ports`), keeping port `2333` unreachable from the host or internet.
- Do not set `internal: true` on `audio_net`, as Lavalink requires outbound internet access for media resolution and plugin checks.
- Behind a reverse proxy, attach only the `bot` service / `dashboard_net` to the proxy network.

Quick health checks after startup:

```bash
docker compose exec bot getent hosts lavalink
docker compose logs -f --tail=100 lavalink
docker compose logs -f --tail=100 bot
```

Healthy startup shows `Lavalink is ready to accept connections` in the Lavalink logs and `Connected to Lavalink node` in the bot logs.

### Local Development

```bash
git clone https://github.com/Marton252/MusicBot.git
cd MusicBot

python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set at least:

```env
DISCORD_TOKEN=your_discord_bot_token
CLIENT_ID=your_discord_application_client_id
DASHBOARD_ADMIN_PASSWORD=change_this_to_a_strong_password
```

Build the React dashboard once, then launch the bot:

```bash
cd dash-ui
npm ci
npm run build
cd ..

python bot.py
```

The dashboard is served at `https://localhost:25825` by default (self-signed TLS certificates are generated automatically on first run). For local playback without a Lavalink v4 node, set `MUSIC_BACKEND=ffmpeg`.

---

## Commands

### Music Commands

| Command | What it does |
| --- | --- |
| `/play <query>` | Plays a URL or search query (or appends to queue) with autocomplete. |
| `/skip` | Skips the current track. |
| `/stop` | Stops playback, clears the queue, and disconnects from voice. |
| `/nowplaying` | Displays or refreshes the interactive player panel. |
| `/queue action:view` | Shows the current queue. |
| `/queue action:clear` | Clears all queued tracks. |
| `/queue action:remove index:2` | Removes a single track from the queue. |
| `/queue action:move index:2 target:1` | Moves a queued track to a new position. |
| `/filter <filter>` | Applies `none`, `bassboost`, `nightcore`, `vaporwave`, `karaoke`, or `8d`. |
| `/save <name>` | Saves the current queue for this server. |
| `/load <name>` | Loads a previously saved queue. |
| `/saved` | Lists all saved queues on this server. |

### General Commands

| Command | Permission | What it does |
| --- | --- | --- |
| `/help` | Everyone | Shows the interactive help panel. |
| `/ping` | Everyone | Shows current bot latency. |
| `/lyrics [query]` | Everyone | Fetches lyrics via Genius for the current track or a search query. |
| `/report` | Everyone | Opens a bug report modal. |
| `/language <English/Magyar>` | Manage Server | Sets the server's display language. |
| `/setup_report` | Administrator | Sends a persistent report button panel. |

---

## Dashboard

The web dashboard is a React + Vite + Tailwind CSS application served over HTTPS by the Quart/Hypercorn backend.

| Area | Capabilities |
| --- | --- |
| **Live Stats** | Uptime, ping, guilds, users, voice clients, RAM/CPU usage, and rolling metric history. |
| **Live Logs** | Real-time WebSocket log stream with severity filtering and ring-buffer management. |
| **Controls** | Bot restart endpoint and operational controls for authorized accounts. |
| **User Management** | Admin-managed dashboard users with granular per-user permissions. |
| **Security** | Signed session cookies, bcrypt hashes, login rate limiting, trusted-proxy handling, and strict CSP. |

### Key Environment Variables

| Variable | Purpose |
| --- | --- |
| `DASHBOARD_PORT` | Dashboard HTTPS port (default `25825`). |
| `DASHBOARD_BIND` | Bind address (default `0.0.0.0`; use `127.0.0.1` for local-only access). |
| `DASHBOARD_ADMIN_USER` | Initial administrator username. |
| `DASHBOARD_ADMIN_PASSWORD` | Initial administrator password (weak defaults are rejected). |
| `DASHBOARD_SECRET_KEY` | Keeps signed sessions and encrypted dashboard state stable across restarts. |
| `TRUSTED_PROXY_IPS` | Enables trusted `X-Forwarded-For` / Cloudflare IP resolution only for listed proxies. |
| `MUSIC_BACKEND` | `lavalink` (default), `ffmpeg` (built-in fallback), or `auto`. |
| `LAVALINK_HOST` / `LAVALINK_PORT` | Lavalink v4 node address (default `lavalink:2333` in Docker Compose). |
| `LAVALINK_PASSWORD` | Required shared secret for bot & Lavalink; empty/placeholder values abort startup. |
| `LAVALINK_SECURE` | Enables HTTPS/WSS when connecting to an external TLS Lavalink node. |
| `LAVALINK_CONNECT_RETRIES` / `DELAY` | Startup connection retry count and interval while Lavalink warms up. |

See [`.env.example`](.env.example) for the complete configuration reference.

---

## Architecture

```mermaid
flowchart TD
    Discord["Discord Slash Commands"] --> Cogs["cogs/music.py + cogs/general.py"]
    Cogs --> Player["services/player.py"]
    Cogs --> MusicDomain["services/music/*"]
    Cogs --> Extractor["services/extractor.py"]
    Cogs --> Lyrics["services/lyrics.py"]

    Player --> Lavalink["Lavalink v4 Node"]
    Player --> Voice["Discord Voice + FFmpeg Fallback"]
    Extractor --> Media["yt-dlp (YouTube / SoundCloud)"]
    Extractor --> Spotify["Spotify Metadata"]
    Lyrics --> Genius["Genius API"]

    Bot["bot.py (AutoShardedBot)"] --> Cogs
    Bot --> Dashboard["services/web_dashboard.py"]
    Dashboard --> UI["dash-ui (React / Vite)"]
    Dashboard --> DB["services/database.py (SQLite)"]
    Cogs --> DB
```

```text
MusicBot/
├── bot.py                     # AutoShardedBot entry point and lifecycle management
├── config.py                  # Environment configuration & validation
├── generate_cert.py           # Atomic self-signed TLS certificate generator (0600 keys)
├── cogs/                      # Discord slash commands & persistent UI interactions
├── services/
│   ├── music/                 # Queue, playback state, backends, Lavalink, policies, UI helpers
│   ├── player.py              # Voice playback lifecycle & FFmpeg source handling
│   ├── extractor.py           # Allowlisted YouTube / SoundCloud / Spotify extraction & TTL cache
│   ├── lyrics.py              # Genius lyrics lookup & bounded cache
│   ├── web_dashboard.py       # Quart API, auth, WebSocket telemetry/logs, CSP & proxy hardening
│   └── database.py            # Persistent SQLite guild settings, users, and saved queues
├── dash-ui/                   # React 19 + TypeScript + Vite + Tailwind CSS dashboard frontend
├── lavalink/                  # Example Lavalink v4 configuration
├── locales/                   # English (en.json) and Hungarian (hu.json) translations
├── tests/                     # Python unittest suite covering domain logic & dashboard security
└── docs/
    └── images/                # Portfolio logo & social preview assets
```

Core developer and architecture conventions are documented in [AGENTS.md](AGENTS.md).

---

## Privacy & Security

- **Self-hosted data ownership:** Guild preferences, saved queues, and dashboard accounts live solely in your local SQLite database — zero external telemetry or third-party analytics.
- **Hardened web dashboard:** Bcrypt password hashing (enforced 72-byte limit, worker-thread execution), login rate limiting, `TRUSTED_PROXY_IPS` validation, strict CSP headers, and WebSocket `Origin` (CSWSH) checks.
- **Restricted media & network boundaries:** Strict allowlist for supported music URLs (blocking non-unicast/multicast IPs, control characters, and path traversal) plus isolated Lavalink Docker networking (`audio_net`).
- **Signed container provenance:** Tagged `v*` container releases published to GHCR include cryptographic SLSA build provenance attestations.

For full architectural security details and private vulnerability reporting, see [**SECURITY.md**](SECURITY.md).

---

## Testing

The CI workflow runs Gitleaks secret scanning, Python syntax/unit tests, React dashboard lint/build, and a Docker build dry run on every push and pull request.

```bash
# Backend syntax & unit tests
python -m py_compile bot.py config.py generate_cert.py
python -m compileall cogs/ services/ tests/ -q
python -m unittest discover -s tests -v

# Dashboard lint & production build
cd dash-ui
npm ci
npm run lint
npm run build
```

See [**TESTING.md**](TESTING.md) for test coverage conventions and mocking guidelines.

---

## Releases & Docker Tags

Version tags (`v*`) trigger multi-arch (`linux/amd64`, `linux/arm64`) builds and publish images to [**GitHub Container Registry**](https://ghcr.io/marton252/musicbot):

| Tag | Meaning |
| --- | --- |
| `latest` | Most recent stable release image. |
| `2.2.4` | Specific patch release (`v2.2.4`). |
| `2.2` | Latest patch in the `2.2.x` minor line. |
| `2` | Latest release in major version `2` (Lavalink default). |
| `1.0.4` | Final pre-Lavalink-default `1.x` release. |

```bash
docker compose logs -f
docker compose restart
docker compose pull && docker compose up -d
docker compose down
```

---

## Contributing & Changelog

- Read [**CONTRIBUTING.md**](CONTRIBUTING.md) for development setup, code conventions, and PR checklists.
- See [**CHANGELOG.md**](CHANGELOG.md) for full release history.

## License

Licensed under the [**GNU General Public License v3.0 (`GPL-3.0-only`)**](LICENSE).
