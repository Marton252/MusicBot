# Changelog

All notable changes to **MusicBot** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Open-Source Community & Portfolio Standardization**: Added `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, `.github/CODEOWNERS`, `.github/PULL_REQUEST_TEMPLATE.md`, structured GitHub Issue Forms, `.github/release.yml`, and portfolio visual assets (`docs/images/logo.png`, `docs/images/social-preview.png`).
- **SLSA Build Provenance Attestations**: Added `actions/attest-build-provenance@v4` to `docker-publish.yml` for tagged multi-arch GHCR container releases.

### Changed
- **License**: Switched project license to **GNU General Public License v3.0 (`GPL-3.0-only`)**.
- **Dependabot & Workflows**: Aligned Dependabot to monthly minor/patch grouped updates (`open-pull-requests-limit: 1`) and unified GitHub Actions workflows with portfolio standards.

## [2.2.4] - 2026-12-22

### Security
- Restricted external media URLs to supported music services (YouTube, SoundCloud, Spotify including `/intl-*` links), disabled Lavalink HTTP source loading, rejected multicast/non-unicast IPs, control characters, and `..` path traversal, and validated stream-refresh URLs on filter restart.
- Hardened Web Dashboard against CSP `Host` header injection, WebSocket CSWSH (`Origin` validation), spoofed `X-Forwarded-For` rate-limit bypasses behind trusted proxies, timing-based username enumeration, and malformed JSON payloads.
- Enforced bcrypt 72-byte password limits (fixing `bcrypt>=5.1.0` `ValueError` crashes), offloaded bcrypt to worker threads, and invalidated sessions on username changes.
- Fixed self-signed TLS cert SANs (`IPAddress` for `127.0.0.1` / `::1`) and created `key.pem` atomically with `0600` permissions.

### Fixed
- Fixed `GuildMusicSession` slotted dataclass `AttributeError` affecting Now Playing panels and `/load`.
- Fixed live WebSocket log streaming and dashboard log clearing after the 500-line ring buffer fills.
- Enforced same-voice-channel checks on music UI buttons/selects, fixed `on_lyrics` race crashes and embed title limits, prevented repeat-mode track duplication on FFmpeg filter restarts, and skipped unresolved saved-queue items.
- Fixed dashboard WebSocket `1008` logout handling, live permission syncing, timer cleanup, and non-JSON error handling.
- Bounded extractor/lyrics caches and stopped Spotify playlist/album pagination at `MAX_PLAYLIST_SIZE`.

### Changed
- Updated Python dependencies (`yt-dlp`, `cryptography`, `bcrypt`, `aioquic`, `davey`, `lyricsgenius`, `python-dotenv`), React dashboard packages (`vite`, `react`, `framer-motion`, `lucide-react`, `eslint`), Docker base images, and GitHub Actions.

## [2.2.3] - 2026-09-24

### Security
- Hardened security and deployment defaults across Docker Compose, Lavalink networking, and dashboard configuration.

## [2.2.2] - 2026-09-24

### Changed
- Release `v2.2.2` maintenance update and dependency lockfile fixes for Linux native dashboard builds.

## [2.2.1] - 2026-05-06

### Fixed
- Fixed visual polish issues in the React web dashboard.

## [2.2.0] - 2026-05-06

### Changed
- Improved web dashboard UX and flattened Discord music slash commands into concise top-level commands.

## [2.1.0] - 2026-05-06

### Changed
- Improved Docker deployment setup and web dashboard user experience.

## [2.0.0] - 2026-05-06

### Added
- **Lavalink v4 Audio Backend**: Added Lavalink/Wavelink as the default audio playback backend alongside the built-in FFmpeg fallback.

## [1.0.4] - 2026-05-06

### Changed
- Improved GitHub Actions CI, Docker publishing, and repository automation workflows.

## [1.0.3] - 2026-05-06

### Changed
- Refactored music bot architecture into modular `services/music/` components and added the Python `unittest` suite.

## [1.0.2] - 2026-04-23

### Added
- Implemented persistent SQLite database service (`services/database.py`) for guild settings, saved queues, and dashboard users, and updated dashboard bind address defaults.

## [1.0.1] - 2026-04-22

### Fixed
- Fixed Genius lyrics integration.

## [1.0.0] - 2026-04-22

### Added
- Initial public release of MusicBot with Discord slash commands, FFmpeg streaming, audio filters, bilingual English/Hungarian support, and React web dashboard.
