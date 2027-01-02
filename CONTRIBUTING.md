# Contributing to MusicBot

Thank you for your interest in contributing to **MusicBot**!

## Prerequisites

- **[Python 3.12+](https://www.python.org/downloads/)**
- **[Node.js 22](https://nodejs.org/)** *(for `dash-ui` frontend changes)*
- **[FFmpeg](https://ffmpeg.org/)** available on `PATH` *(for local FFmpeg fallback testing)*
- **[Docker](https://docs.docker.com/get-docker/) with Compose v2** *(optional — for containerized Bot + Lavalink testing)*

## Local Development Workflow

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Linux/macOS
# .venv\Scripts\activate         # Windows

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Run Python syntax checks and unit tests
python -m py_compile bot.py config.py generate_cert.py
python -m compileall cogs/ services/ tests/ -q
python -m unittest discover -s tests -v

# 4. Lint and build the React dashboard
cd dash-ui
npm ci
npm run lint
npm run build
```

See [TESTING.md](TESTING.md) and [AGENTS.md](AGENTS.md) for testing conventions and architectural guidelines.

## Repository Architecture

| Folder / File | Responsibility |
| --- | --- |
| `bot.py`, `config.py` | `AutoShardedBot` startup, cog loading, and environment configuration validation. |
| `cogs/` | Discord slash commands (`music.py`, `general.py`) and interactive UI views/modals. |
| `services/music/` | Playback domain models: queue, session facade, Lavalink/FFmpeg backends, policies, filters, and Discord UI builders. |
| `services/player.py` | Voice connection lifecycle, playback loop, and FFmpeg source handling. |
| `services/extractor.py` | Allowlisted YouTube, SoundCloud, and Spotify track/playlist extraction with TTL caching. |
| `services/lyrics.py` | Genius lyrics integration with bounded TTL cache. |
| `services/web_dashboard.py` | Quart HTTPS API, authentication, WebSocket telemetry/log streaming, and security middleware. |
| `services/database.py` | SQLite persistence for guild settings, dashboard users, and saved queues. |
| `dash-ui/` | React + TypeScript + Vite + Tailwind CSS web dashboard frontend. |
| `locales/` | English (`en.json`) and Hungarian (`hu.json`) localization strings. |
| `tests/` | `unittest` suite covering domain logic, database CRUD, extractor/lyrics caches, and dashboard security. |

## Pull Request Checklist

1. Keep changes focused and well-scoped.
2. Ensure Python syntax checks (`py_compile` / `compileall`) and `python -m unittest discover -s tests -v` pass cleanly.
3. For `dash-ui` changes, ensure `npm run lint` and `npm run build` succeed with zero errors and attach before/after screenshots.
4. Keep localization files (`locales/en.json` and `locales/hu.json`) in sync when adding user-facing strings.
5. Never commit `.env` files, Discord tokens, TLS private keys, SQLite databases, or real credentials.
