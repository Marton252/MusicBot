# Security Policy

## Privacy & Security Architecture

**MusicBot** is designed to be fully self-hosted with defense-in-depth defaults across both the Discord bot and the web dashboard:

- **Self-hosted data ownership:** All persistent state (guild language settings, saved queues, and dashboard user accounts) is stored locally in SQLite. MusicBot sends no telemetry or usage analytics to any third-party server.
- **Dashboard authentication & session security:**
  - Dashboard passwords are hashed with `bcrypt` (enforcing bcrypt's 72-byte input limit and offloading hashing to worker threads to avoid blocking the event loop), and weak initial admin passwords are rejected on startup.
  - Sessions use signed cookies (`DASHBOARD_SECRET_KEY`) and are automatically invalidated when a user's username or password changes.
  - Login attempts are rate-limited with constant-time-safe handling to prevent username enumeration, and `X-Forwarded-For` / Cloudflare headers are only trusted from explicitly configured `TRUSTED_PROXY_IPS`.
- **HTTP, TLS & WebSocket hardening:**
  - Strict Content Security Policy (CSP) headers protect against `Host` header injection and XSS.
  - WebSocket endpoints validate the `Origin` header to mitigate Cross-Site WebSocket Hijacking (CSWSH).
  - Automatically generated self-signed TLS certificates include proper SAN entries (`127.0.0.1`, `::1`) and write `key.pem` atomically with `0600` permissions.
- **Media URL & Lavalink isolation:**
  - External media URLs are restricted to supported music platforms (YouTube, SoundCloud, Spotify), rejecting non-unicast/multicast IP addresses, control characters, and `..` path traversal.
  - Lavalink HTTP source loading is disabled in the example configuration, and `docker-compose.example.yml` isolates Lavalink on `audio_net` using `expose` (never publishing port `2333` to the host or internet).
- **Supply-chain & CI protections:**
  - Every push and PR runs Gitleaks secret scanning, CodeQL static analysis (`python`, `javascript-typescript`, `actions`), unit tests, and Docker build checks.
  - Published GHCR container releases (`v*` tags) include SLSA build provenance attestations.

## Supported Versions

| Version | Supported |
| --- | --- |
| `2.x` (latest release) | Yes |
| `< 2.0` | No |

## Reporting a Vulnerability

If you discover a security vulnerability in MusicBot, please **do not** open a public GitHub issue.

Instead, report it privately via **GitHub Security Advisories**:
- Go to **Security → Advisories → Report a vulnerability** in the `Marton252/MusicBot` repository.

Please include:
- A clear description of the vulnerability and potential impact.
- Reproduction steps or a minimal proof of concept.
- Your MusicBot version, deployment mode (Docker / local), and Python / Node.js versions (with all tokens and passwords redacted).

You can expect an acknowledgment within 72 hours and coordinated disclosure once a fix is verified and released.
