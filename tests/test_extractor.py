import unittest
from unittest.mock import AsyncMock, patch

from services import extractor
from services.extractor import YTDLSource


class ExtractorTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        extractor._info_cache.clear()

    def test_detects_supported_platforms(self):
        self.assertEqual(extractor._detect_url_platform("https://youtube.com/watch?v=x"), "YouTube")
        self.assertEqual(extractor._detect_url_platform("https://youtu.be/x"), "YouTube")
        self.assertEqual(extractor._detect_url_platform("https://soundcloud.com/a/b"), "SoundCloud")
        self.assertEqual(extractor._detect_url_platform("https://open.spotify.com/track/abc"), "Spotify")
        self.assertEqual(extractor._detect_url_platform("https://example.com"), "Unknown")

    def test_detects_spotify_playlist_or_album_urls(self):
        self.assertTrue(extractor.is_playlist_url("https://open.spotify.com/playlist/abc123"))
        self.assertTrue(extractor.is_playlist_url("https://open.spotify.com/album/abc123"))
        self.assertFalse(extractor.is_playlist_url("https://open.spotify.com/track/abc123"))

    async def test_extract_info_caches_plain_text_queries(self):
        result = {
            "url": "https://stream.example/audio",
            "webpage_url": "https://example.test",
            "title": "Song",
            "duration": 123,
        }

        with patch.object(YTDLSource, "_multi_search", new=AsyncMock(return_value=result)) as search:
            first = await YTDLSource.extract_info("Song Name")
            second = await YTDLSource.extract_info("song name")

        self.assertEqual(first["title"], "Song")
        self.assertEqual(second["title"], "Song")
        self.assertIsNot(first, second)
        search.assert_awaited_once()

    async def test_extract_info_caches_direct_urls(self):
        result = {
            "url": "https://stream.example/audio",
            "webpage_url": "https://youtube.com/watch?v=x",
            "title": "Direct Song",
            "duration": 123,
        }

        with (
            patch.object(extractor, "is_safe_external_url", new=AsyncMock(return_value=True)),
            patch.object(YTDLSource, "_extract_url", new=AsyncMock(return_value=result)) as extract_url,
        ):
            first = await YTDLSource.extract_info("https://youtube.com/watch?v=x")
            second = await YTDLSource.extract_info("https://youtube.com/watch?v=x")

        self.assertEqual(first["title"], "Direct Song")
        self.assertEqual(second["title"], "Direct Song")
        extract_url.assert_awaited_once()

    async def test_external_url_policy_rejects_private_addresses(self):
        with patch.object(
            extractor.socket,
            "getaddrinfo",
            return_value=[(None, None, None, None, ("127.0.0.1", 80))],
        ):
            self.assertFalse(await extractor.is_safe_external_url("http://youtube.com/watch?v=x"))
        self.assertFalse(await extractor.is_safe_external_url("http://example.com:invalid/audio"))

    async def test_external_url_policy_rejects_untrusted_hosts_and_ports(self):
        self.assertFalse(await extractor.is_safe_external_url("https://attacker.example/redirect"))
        self.assertFalse(
            await extractor.is_safe_external_url("https://youtube.com.evil.example/watch?v=x")
        )
        self.assertFalse(await extractor.is_safe_external_url("https://youtube.com:8443/watch?v=x"))
        self.assertFalse(
            await extractor.is_safe_external_url(
                "https://youtube.com/redirect?q=http://127.0.0.1"
            )
        )
        self.assertFalse(await extractor.is_safe_external_url("https://[::1/watch?v=x"))

    async def test_external_url_policy_allows_public_supported_hosts(self):
        with patch(
            "services.extractor.socket.getaddrinfo",
            return_value=[(None, None, None, None, ("93.184.216.34", 443))],
        ):
            self.assertTrue(await extractor.is_safe_external_url("https://youtube.com/watch?v=x"))

    async def test_extract_info_rejects_private_url_before_loader(self):
        with patch.object(YTDLSource, "_extract_url", new=AsyncMock()) as extract_url:
            result = await YTDLSource.extract_info("http://127.0.0.1/audio")
            upper_result = await YTDLSource.extract_info("  HTTP://127.0.0.1/audio ")

        self.assertIsNone(result)
        self.assertIsNone(upper_result)
        extract_url.assert_not_awaited()

    async def test_external_url_policy_allows_intl_spotify_and_rejects_spoofed_or_multicast(self):
        with patch(
            "services.extractor.socket.getaddrinfo",
            return_value=[(None, None, None, None, ("93.184.216.34", 443))],
        ):
            self.assertTrue(
                await extractor.is_safe_external_url("https://open.spotify.com/intl-hu/track/abc123")
            )
            self.assertTrue(
                await extractor.is_safe_external_url("https://on.soundcloud.com/Abc_123-xyz")
            )
            self.assertFalse(
                await extractor.is_safe_external_url("https://youtube.com/shorts/..")
            )
            self.assertFalse(
                await extractor.is_safe_external_url("https://youtube.com/watch?v=x\r\nHost: evil")
            )

        with patch(
            "services.extractor.socket.getaddrinfo",
            return_value=[(None, None, None, None, ("224.0.0.1", 443))],
        ):
            self.assertFalse(await extractor.is_safe_external_url("https://youtube.com/watch?v=x"))

        self.assertTrue(extractor.is_playlist_url("https://open.spotify.com/intl-hu/playlist/abc123"))
        self.assertFalse(extractor.is_playlist_url("https://evil.example/spotify.com/playlist/abc123"))

    async def test_extract_url_handles_none_entries_and_missing_stream_url(self):
        class _FakeYTDL:
            def __init__(self, payload):
                self._payload = payload

            def extract_info(self, url, download=False):
                return self._payload

        with patch.object(YTDLSource, "_get_ytdl", return_value=_FakeYTDL({"entries": [None]})):
            self.assertIsNone(await YTDLSource._extract_url("https://youtube.com/watch?v=x"))

        with patch.object(YTDLSource, "_get_ytdl", return_value=_FakeYTDL({"title": "No URL"})):
            self.assertIsNone(await YTDLSource._extract_url("https://youtube.com/watch?v=x"))


if __name__ == "__main__":
    unittest.main()
