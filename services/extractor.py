import asyncio
import concurrent.futures
import ipaddress
import logging
import re
import socket
import threading
import time
from difflib import SequenceMatcher
from urllib.parse import parse_qs, urlparse

import spotipy
import yt_dlp
from spotipy.oauth2 import SpotifyClientCredentials

from config import (
    COOKIES_FILE,
    COOKIES_FROM_BROWSER,
    MAX_PLAYLIST_SIZE,
    SPOTIFY_CLIENT_ID,
    SPOTIFY_CLIENT_SECRET,
)

logger = logging.getLogger('MusicBot.Extractor')

# Dedicated thread pool for slow yt-dlp operations
_ytdl_executor = concurrent.futures.ThreadPoolExecutor(
    max_workers=4, thread_name_prefix="ytdl"
)
_CACHE_TTL_SECONDS = 300
_CACHE_MAX_SIZE = 512
_info_cache: dict[str, tuple[float, dict]] = {}
_SUPPORTED_EXTERNAL_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "music.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "soundcloud.com",
    "www.soundcloud.com",
    "m.soundcloud.com",
    "on.soundcloud.com",
    "open.spotify.com",
}
_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "music.youtube.com",
    "m.youtube.com",
}
_SOUNDCLOUD_HOSTS = {
    "soundcloud.com",
    "www.soundcloud.com",
    "m.soundcloud.com",
}


def _is_public_unicast_ip(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True only for globally routable unicast addresses."""
    return (
        address.is_global
        and not address.is_private
        and not address.is_loopback
        and not address.is_link_local
        and not address.is_multicast
        and not address.is_reserved
        and not address.is_unspecified
    )


def _is_supported_music_path(hostname: str, path: str, query: str) -> bool:
    path = path.rstrip("/") or "/"
    if ".." in path.split("/"):
        return False
    if hostname in _YOUTUBE_HOSTS:
        return (
            (path == "/watch" and bool(parse_qs(query).get("v")))
            or bool(re.fullmatch(r"/(?:shorts|live|embed|v)/[^/]+", path))
            or (path == "/playlist" and bool(parse_qs(query).get("list")))
        )
    if hostname in {"youtu.be", "www.youtu.be"}:
        return bool(re.fullmatch(r"/[^/]+", path))
    if hostname in _SOUNDCLOUD_HOSTS:
        return bool(
            re.fullmatch(r"/[^/]+/(?:[^/]+|sets/[^/]+|[^/]+/sets/[^/]+)", path)
        )
    if hostname == "on.soundcloud.com":
        return bool(re.fullmatch(r"/[A-Za-z0-9_-]+", path))
    if hostname == "open.spotify.com":
        return bool(
            re.fullmatch(
                r"/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?(?:track|playlist|album)/[A-Za-z0-9]+",
                path,
                flags=re.IGNORECASE,
            )
        )
    return False


async def is_safe_external_url(url: str) -> bool:
    """Allow public URLs from supported music services only."""
    if not isinstance(url, str):
        return False
    url = url.strip()
    if not url or any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in url):
        return False
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not hostname:
        return False
    if parsed.username or parsed.password:
        return False

    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        return False
    if port != (443 if parsed.scheme == "https" else 80):
        return False

    hostname = hostname.rstrip(".").lower()
    if (
        hostname not in _SUPPORTED_EXTERNAL_HOSTS
        or not _is_supported_music_path(hostname, parsed.path, parsed.query)
    ):
        return False

    try:
        addresses = [ipaddress.ip_address(hostname)]
    except ValueError:
        loop = asyncio.get_running_loop()
        try:
            results = await loop.run_in_executor(
                None,
                lambda: socket.getaddrinfo(
                    hostname, port, type=socket.SOCK_STREAM
                ),
            )
        except (OSError, UnicodeError):
            return False
        try:
            addresses = [ipaddress.ip_address(result[4][0]) for result in results]
        except (IndexError, ValueError):
            return False

    return bool(addresses) and all(_is_public_unicast_ip(address) for address in addresses)

sp: spotipy.Spotify | None = None
if SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET:
    try:
        sp = spotipy.Spotify(
            auth_manager=SpotifyClientCredentials(
                client_id=SPOTIFY_CLIENT_ID,
                client_secret=SPOTIFY_CLIENT_SECRET,
                cache_handler=spotipy.cache_handler.MemoryCacheHandler(),
            )
        )
        logger.info("Spotify API configured successfully.")
    except Exception as e:
        logger.error("Failed to configure Spotify: %s", e)

YTDL_OPTIONS: dict = {
    'format': 'bestaudio/best',
    'extractaudio': True,
    'audioformat': 'mp3',
    'outtmpl': '%(extractor)s-%(id)s-%(title)s.%(ext)s',
    'restrictfilenames': True,
    'noplaylist': True,
    'ignoreerrors': False,
    'logtostderr': False,
    'quiet': True,
    'no_warnings': True,
    'default_search': 'auto',
    'source_address': '0.0.0.0',
}

if COOKIES_FROM_BROWSER:
    YTDL_OPTIONS['cookiesfrombrowser'] = (COOKIES_FROM_BROWSER,)
elif COOKIES_FILE:
    YTDL_OPTIONS['cookiefile'] = COOKIES_FILE


# ────────────────────────────────────────────────────────────────────────────────
# Scoring helpers
# ────────────────────────────────────────────────────────────────────────────────

def _title_similarity(query: str, title: str) -> float:
    """Score how well a result title matches the search query (0.0–1.0)."""
    return SequenceMatcher(None, query.lower().strip(), title.lower().strip()).ratio()


def _score_result(query: str, result: dict) -> float:
    """Score a search result for relevance to the query."""
    score = 0.0
    title = result.get('title', '')

    # Title similarity (0–1, weighted heavily)
    score += _title_similarity(query, title) * 10.0

    # Has valid duration (not 0 or missing → likely broken)
    if result.get('duration', 0) > 0:
        score += 2.0

    # Has thumbnail (quality indicator)
    if result.get('thumbnail'):
        score += 1.0

    # Has uploader info
    if result.get('uploader') and result['uploader'] != 'Unknown Artist':
        score += 0.5

    return score


# ────────────────────────────────────────────────────────────────────────────────
# Spotify helpers
# ────────────────────────────────────────────────────────────────────────────────

async def _spotify_track(track_id: str) -> dict | None:
    """Resolve a Spotify track ID to metadata."""
    if not sp:
        return None
    loop = asyncio.get_running_loop()
    try:
        info = await loop.run_in_executor(
            _ytdl_executor, lambda: sp.track(track_id)
        )
        artists = ", ".join(a['name'] for a in info.get('artists', []))
        images = info.get('album', {}).get('images', [])
        return {
            'name': info['name'],
            'artists': artists,
            'query': f"{info['name']} {artists}",
            'duration_ms': info.get('duration_ms', 0),
            'thumbnail': images[0]['url'] if images else None,
        }
    except Exception as e:
        logger.error("Spotify track resolution failed: %s", e)
        return None


async def _spotify_playlist_tracks(playlist_id: str) -> list[dict]:
    """Resolve every track in a Spotify playlist."""
    if not sp:
        return []
    loop = asyncio.get_running_loop()
    try:
        tracks: list[dict] = []
        results = await loop.run_in_executor(
            _ytdl_executor, lambda: sp.playlist_tracks(playlist_id)
        )
        while results and len(tracks) < MAX_PLAYLIST_SIZE:
            for item in results.get('items', []):
                if len(tracks) >= MAX_PLAYLIST_SIZE:
                    break
                t = item.get('track')
                if not t:
                    continue
                artists = ", ".join(a['name'] for a in t.get('artists', []))
                images = t.get('album', {}).get('images', [])
                tracks.append({
                    'name': t['name'],
                    'artists': artists,
                    'query': f"{t['name']} {artists}",
                    'thumbnail': images[0]['url'] if images else None,
                })
            # Spotify paginates — fetch next page if available and more tracks are needed
            if results.get('next') and len(tracks) < MAX_PLAYLIST_SIZE:
                results = await loop.run_in_executor(
                    _ytdl_executor, lambda r=results: sp.next(r)
                )
            else:
                break
        return tracks
    except Exception as e:
        logger.error("Spotify playlist resolution failed: %s", e)
        return []


async def _spotify_album_tracks(album_id: str) -> list[dict]:
    """Resolve every track in a Spotify album."""
    if not sp:
        return []
    loop = asyncio.get_running_loop()
    try:
        # Get album details for cover art
        album_info = await loop.run_in_executor(
            _ytdl_executor, lambda: sp.album(album_id)
        )
        album_images = album_info.get('images', [])
        album_thumb = album_images[0]['url'] if album_images else None

        tracks: list[dict] = []
        results = await loop.run_in_executor(
            _ytdl_executor, lambda: sp.album_tracks(album_id)
        )
        while results and len(tracks) < MAX_PLAYLIST_SIZE:
            for t in results.get('items', []):
                if len(tracks) >= MAX_PLAYLIST_SIZE:
                    break
                artists = ", ".join(a['name'] for a in t.get('artists', []))
                tracks.append({
                    'name': t['name'],
                    'artists': artists,
                    'query': f"{t['name']} {artists}",
                    'thumbnail': album_thumb,
                })
            if results.get('next') and len(tracks) < MAX_PLAYLIST_SIZE:
                results = await loop.run_in_executor(
                    _ytdl_executor, lambda r=results: sp.next(r)
                )
            else:
                break
        return tracks
    except Exception as e:
        logger.error("Spotify album resolution failed: %s", e)
        return []


async def _spotify_search(query: str) -> dict | None:
    """Search Spotify API for metadata (not playable — used for scoring)."""
    if not sp:
        return None
    loop = asyncio.get_running_loop()
    try:
        results = await loop.run_in_executor(
            _ytdl_executor, lambda: sp.search(q=query, type='track', limit=1)
        )
        items = results.get('tracks', {}).get('items', [])
        if not items:
            return None
        t = items[0]
        artists = ", ".join(a['name'] for a in t.get('artists', []))
        return {
            'name': t['name'],
            'artists': artists,
            'query': f"{t['name']} {artists}",
            'duration_ms': t.get('duration_ms', 0),
        }
    except Exception as e:
        logger.debug("Spotify API search failed: %s", e)
        return None


# ────────────────────────────────────────────────────────────────────────────────
# URL pattern helpers
# ────────────────────────────────────────────────────────────────────────────────

_RE_SPOTIFY_TRACK = re.compile(
    r"^https?://open\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?track/([a-zA-Z0-9]+)(?:[/?#].*)?$",
    flags=re.IGNORECASE,
)
_RE_SPOTIFY_PLAYLIST = re.compile(
    r"^https?://open\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?playlist/([a-zA-Z0-9]+)(?:[/?#].*)?$",
    flags=re.IGNORECASE,
)
_RE_SPOTIFY_ALBUM = re.compile(
    r"^https?://open\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?album/([a-zA-Z0-9]+)(?:[/?#].*)?$",
    flags=re.IGNORECASE,
)


def is_playlist_url(query: str) -> bool:
    """Check if the query is a Spotify playlist or album URL."""
    stripped = query.strip()
    return bool(_RE_SPOTIFY_PLAYLIST.match(stripped) or _RE_SPOTIFY_ALBUM.match(stripped))


def _detect_url_platform(url: str) -> str:
    """Detect platform from a URL string."""
    lower = url.lower()
    if "youtube" in lower or "youtu.be" in lower:
        return "YouTube"
    if "soundcloud" in lower:
        return "SoundCloud"
    if "spotify" in lower:
        return "Spotify"
    return "Unknown"


def _detect_platform(track: dict) -> str:
    """Detect platform from a track dict — prefers the explicit 'platform'
    field from the extractor, falls back to URL-based detection."""
    if track.get('platform'):
        return track['platform']
    url = track.get('webpage_url', '') or track.get('url', '')
    return _detect_url_platform(url)


def _prune_info_cache(now: float) -> None:
    expired = [k for k, (exp, _) in _info_cache.items() if exp <= now]
    for key in expired:
        _info_cache.pop(key, None)
    while len(_info_cache) >= _CACHE_MAX_SIZE:
        oldest_key = next(iter(_info_cache))
        _info_cache.pop(oldest_key, None)


def _cache_get(key: str) -> dict | None:
    item = _info_cache.get(key)
    if not item:
        return None
    expires_at, value = item
    if expires_at <= time.monotonic():
        _info_cache.pop(key, None)
        return None
    return value.copy()


def _cache_set(key: str, value: dict | None) -> None:
    if value:
        now = time.monotonic()
        if len(_info_cache) >= _CACHE_MAX_SIZE:
            _prune_info_cache(now)
        _info_cache[key] = (now + _CACHE_TTL_SECONDS, value.copy())


def shutdown_ytdl_executor() -> None:
    _ytdl_executor.shutdown(wait=False, cancel_futures=True)


# ────────────────────────────────────────────────────────────────────────────────
# YTDLSource — main extractor
# ────────────────────────────────────────────────────────────────────────────────

class YTDLSource:
    _local = threading.local()

    @classmethod
    def _get_ytdl(cls) -> yt_dlp.YoutubeDL:
        """Return a thread-local YoutubeDL instance (thread-safe)."""
        if not hasattr(cls._local, 'ytdl'):
            cls._local.ytdl = yt_dlp.YoutubeDL(YTDL_OPTIONS)
        return cls._local.ytdl

    # ── Single-platform search ────────────────────────────────────────────

    @classmethod
    async def _search_single(
        cls, search_query: str, platform: str,
    ) -> dict | None:
        """Run a single yt-dlp search and return the first result."""
        loop = asyncio.get_running_loop()
        try:
            data = await loop.run_in_executor(
                _ytdl_executor,
                lambda: cls._get_ytdl().extract_info(search_query, download=False),
            )
        except Exception as e:
            logger.debug("Search failed on %s: %s", platform, e)
            return None

        if not data:
            return None
        if 'entries' in data:
            entries = data['entries'] or []
            data = next((entry for entry in entries if entry), None)
            if not data:
                return None
        if not data.get('url'):
            return None

        return {
            'url': data['url'],
            'webpage_url': data.get('webpage_url', search_query),
            'title': data.get('title') or 'Unknown Title',
            'thumbnail': data.get('thumbnail'),
            'duration': data.get('duration') or 0,
            'uploader': data.get('uploader') or 'Unknown Artist',
            'platform': platform,
        }

    # ── Multi-platform search ─────────────────────────────────────────────

    @classmethod
    async def _multi_search(cls, query: str) -> dict | None:
        """Search YouTube + SoundCloud in parallel, optionally use Spotify
        metadata for scoring.  Returns the best match."""

        yt_task = asyncio.create_task(
            cls._search_single(f"ytsearch:{query}", "YouTube")
        )
        sc_task = asyncio.create_task(
            cls._search_single(f"scsearch:{query}", "SoundCloud")
        )
        sp_task = asyncio.create_task(_spotify_search(query)) if sp else None

        yt_result, sc_result = await asyncio.gather(yt_task, sc_task)
        spotify_meta = await sp_task if sp_task else None

        # Collect & score candidates
        candidates: list[tuple[float, str, dict]] = []
        for platform, result in [("YouTube", yt_result), ("SoundCloud", sc_result)]:
            if not result:
                continue
            score = _score_result(query, result)

            # Boost if Spotify metadata confirms this is the right track
            if spotify_meta:
                sp_query = spotify_meta['query'].lower()
                res_title = result.get('title', '').lower()
                if _title_similarity(sp_query, res_title) > 0.6:
                    score += 3.0

            candidates.append((score, platform, result))
            logger.info(
                "Search result [%s] score=%.1f: %s",
                platform, score, result.get('title', '?'),
            )

        if not candidates:
            return None

        candidates.sort(key=lambda x: x[0], reverse=True)
        _best_score, best_platform, best_result = candidates[0]
        logger.info(
            "Best match: [%s] %s (score=%.1f)",
            best_platform, best_result.get('title'), _best_score,
        )
        return best_result

    # ── Direct URL extraction ─────────────────────────────────────────────

    @classmethod
    async def _extract_url(cls, url: str) -> dict | None:
        """Extract info from a direct URL (YT, SC, or any yt-dlp supported)."""
        loop = asyncio.get_running_loop()
        platform = _detect_url_platform(url)
        try:
            data = await loop.run_in_executor(
                _ytdl_executor,
                lambda: cls._get_ytdl().extract_info(url, download=False),
            )
        except Exception as e:
            host = urlparse(url).netloc or "unknown-host"
            logger.error("Failed to extract URL from %s: %s", host, e)
            return None

        if not data:
            return None
        if 'entries' in data:
            entries = data['entries'] or []
            data = next((entry for entry in entries if entry), None)
            if not data:
                return None
        if not data.get('url'):
            return None

        return {
            'url': data['url'],
            'webpage_url': data.get('webpage_url', url),
            'title': data.get('title') or 'Unknown Title',
            'thumbnail': data.get('thumbnail'),
            'duration': data.get('duration') or 0,
            'uploader': data.get('uploader') or 'Unknown Artist',
            'platform': platform,
        }

    # ── Public API: single track ──────────────────────────────────────────

    @classmethod
    async def extract_info(cls, query: str) -> dict | None:
        """Extract info for a single track.

        Handles:
        - Spotify track links → resolve via API, then multi-search YT+SC
        - YouTube / SoundCloud / other URLs → direct yt-dlp extraction
        - Plain text → multi-platform parallel search (YT + SC)
        """

        query = query.strip()
        cache_key = query.lower()
        cached = _cache_get(cache_key)
        if cached:
            return cached

        # ── Spotify track link ────────────────────────────────────────
        m = _RE_SPOTIFY_TRACK.match(query)
        if m:
            meta = await _spotify_track(m.group(1))
            if meta:
                logger.info("Resolved Spotify track → %s", meta['query'])
                result = await cls._multi_search(meta['query'])
                if result:
                    # Prefer Spotify thumbnail if the search result lacks one
                    if meta.get('thumbnail') and not result.get('thumbnail'):
                        result['thumbnail'] = meta['thumbnail']
                    _cache_set(cache_key, result)
                    return result
            # Fallback: try as raw text search
            result = await cls._multi_search(query)
            _cache_set(cache_key, result)
            return result

        # ── Direct URL (YouTube, SoundCloud, etc.) ────────────────────
        if cache_key.startswith(('http://', 'https://')):
            if not await is_safe_external_url(query):
                logger.warning("Rejected unsafe external URL request.")
                return None
            result = await cls._extract_url(query)
            _cache_set(cache_key, result)
            return result

        # ── Plain text search → multi-platform ────────────────────────
        result = await cls._multi_search(query)
        _cache_set(cache_key, result)
        return result

    # ── Public API: playlist / album ──────────────────────────────────────

    @classmethod
    async def extract_playlist(cls, query: str) -> list[dict] | None:
        """Extract track metadata from a Spotify playlist or album.

        Returns a list of dicts with ``query``, ``name``, ``artists``,
        and ``thumbnail`` keys — each must still be resolved to a playable
        stream via :meth:`extract_info` or :meth:`_search_single`.
        """
        stripped = query.strip()
        m = _RE_SPOTIFY_PLAYLIST.match(stripped)
        if m:
            tracks = await _spotify_playlist_tracks(m.group(1))
            return tracks[:MAX_PLAYLIST_SIZE] if tracks else None

        m = _RE_SPOTIFY_ALBUM.match(stripped)
        if m:
            tracks = await _spotify_album_tracks(m.group(1))
            return tracks[:MAX_PLAYLIST_SIZE] if tracks else None

        return None

    @classmethod
    async def resolve_playlist_track(cls, search_query: str) -> dict | None:
        """Fast resolver for playlist tracks — searches YouTube only for speed."""
        return await cls._search_single(f"ytsearch:{search_query}", "YouTube")
