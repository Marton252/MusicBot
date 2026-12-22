import hashlib
import hmac
import unittest
from unittest.mock import patch

from quart.testing.connections import WebsocketDisconnectError

from services.web_dashboard import DashboardServer, RateLimiter, _encrypt_password


class _FakeProcess:
    def cpu_percent(self, interval=None):
        return 0.0

    def memory_info(self):
        class Info:
            rss = 0

        return Info()


class _FakeDB:
    def __init__(self):
        self.user = {
            "id": 1,
            "username": "admin",
            "password_hash": "hash",
            "is_admin": True,
            "can_restart": True,
            "can_view_logs": True,
            "session_version": 0,
            "password_encrypted": "",
        }
        self.created_users = []
        self.updated_users = []

    async def upsert_admin_user(self, username, password_hash, password_encrypted="", password_changed=True):
        return None

    async def get_dashboard_user(self, username):
        if username == self.user["username"]:
            return dict(self.user)
        return None

    async def create_dashboard_user(self, username, password_hash, password_encrypted, can_restart, can_view_logs):
        user = {
            "id": len(self.created_users) + 2,
            "username": username,
            "password_hash": password_hash,
            "password_encrypted": password_encrypted,
            "is_admin": False,
            "can_restart": can_restart,
            "can_view_logs": can_view_logs,
            "session_version": 0,
        }
        self.created_users.append(user)
        return dict(user)

    async def update_dashboard_user(self, user_id, **kwargs):
        self.updated_users.append((user_id, kwargs))
        if "password_hash" in kwargs:
            self.user["session_version"] += 1
        return True

    async def list_dashboard_users(self):
        return [
            {
                "id": 1,
                "username": "admin",
                "is_admin": True,
                "can_restart": True,
                "can_view_logs": True,
                "created_at": "2026-05-06",
                "password_encrypted": "",
            }
        ]


class _FakeBot:
    def __init__(self):
        self.guilds = []
        self.voice_clients = []
        self.latency = 0
        self.db = _FakeDB()


class DashboardSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def test_rate_limiter_resets_successful_login_key(self):
        limiter = RateLimiter(max_attempts=2, window_seconds=300)
        limiter.record_attempt("client")
        limiter.record_attempt("client")
        self.assertTrue(limiter.is_rate_limited("client"))

        limiter.reset("client")

        self.assertFalse(limiter.is_rate_limited("client"))

    async def test_legacy_cookie_decodes_with_session_version_zero(self):
        server = DashboardServer(_FakeBot(), 25825, "admin", "password")
        token = server.signer.create_token("admin", True, True, True)
        payload, _signature = token.rsplit(".", 1)
        legacy_payload = ":".join(payload.split(":")[:-1])
        legacy_signature = hmac.new(
            server.signer._key, legacy_payload.encode(), hashlib.sha256
        ).hexdigest()

        decoded = server.signer.decode_token(f"{legacy_payload}.{legacy_signature}")

        self.assertEqual(decoded["session_version"], 0)

    async def test_password_change_invalidates_existing_http_session(self):
        bot = _FakeBot()
        server = DashboardServer(bot, 25825, "admin", "password")
        token = server.signer.create_token("admin", True, True, True, session_version=0)
        bot.db.user["session_version"] = 1

        response = await server.app.test_client().get(
            "/api/me", headers={"Cookie": f"DASH_SESSION={token}"}
        )

        self.assertEqual(response.status_code, 401)

    async def test_rate_limiter_preserves_future_lockout_after_base_window(self):
        limiter = RateLimiter(max_attempts=2, window_seconds=10)
        limiter._attempts["client"] = [0.0, 0.1]
        limiter._lockout_until["client"] = 20.0
        limiter._lockout_count["client"] = 2

        with patch("services.web_dashboard.time.monotonic", return_value=11.0):
            self.assertTrue(limiter.is_rate_limited("client"))

    async def test_untrusted_forwarded_for_is_ignored(self):
        server = DashboardServer(_FakeBot(), 25825, "admin", "password")
        server._process = _FakeProcess()

        async with server.app.test_request_context(
            "/api/login",
            method="POST",
            headers={"X-Forwarded-For": "198.51.100.7"},
        ):
            self.assertEqual(server._get_client_ip(), "unknown")

    async def test_stats_include_safe_audio_status(self):
        server = DashboardServer(_FakeBot(), 25825, "admin", "password")
        server._process = _FakeProcess()

        stats = server._get_stats()

        self.assertIn("sampled_at", stats)
        self.assertIn("audio", stats)
        self.assertIn("configured_backend", stats["audio"])
        self.assertIn("effective_backend", stats["audio"])
        self.assertIn("lavalink_uri", stats["audio"])
        self.assertNotIn("password", stats["audio"]["lavalink_uri"].lower())

    async def test_stats_history_uses_timestamped_bucket_averages(self):
        history = [
            (1.0, 10.0, 100.0, 20),
            (2.0, 30.0, 200.0, 40),
            (3.0, 50.0, 300.0, 60),
            (4.0, 70.0, 400.0, 80),
        ]

        sampled = DashboardServer._downsample_stats_history(history, max_points=2)

        self.assertEqual(sampled, [(2.0, 20.0, 150.0, 30), (4.0, 60.0, 350.0, 70)])

    async def test_users_endpoint_preserves_admin_password_display(self):
        bot = _FakeBot()
        server = DashboardServer(bot, 25825, "admin", "password")
        bot.db.user["password_encrypted"] = _encrypt_password(server.fernet, "visible-secret")
        bot.db.list_dashboard_users = lambda: _list_users(bot.db.user)  # type: ignore[method-assign]
        token = server.signer.create_token("admin", True, True, True)

        client = server.app.test_client()
        response = await client.get("/api/users", headers={"Cookie": f"DASH_SESSION={token}"})
        payload = await response.get_json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload[0]["password_display"], "visible-secret")
        self.assertNotIn("password_encrypted", payload[0])

    async def test_create_user_rejects_string_booleans(self):
        bot = _FakeBot()
        server = DashboardServer(bot, 25825, "admin", "password")
        token = server.signer.create_token("admin", True, True, True)

        client = server.app.test_client()
        response = await client.post(
            "/api/users",
            headers={"Cookie": f"DASH_SESSION={token}", "X-CSRF-Protection": "1"},
            json={
                "username": "operator",
                "password": "secret1",
                "can_restart": "false",
                "can_view_logs": True,
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(bot.db.created_users, [])

    async def test_update_user_rejects_string_booleans_and_blank_username(self):
        bot = _FakeBot()
        server = DashboardServer(bot, 25825, "admin", "password")
        token = server.signer.create_token("admin", True, True, True)

        client = server.app.test_client()
        bool_response = await client.put(
            "/api/users/2",
            headers={"Cookie": f"DASH_SESSION={token}", "X-CSRF-Protection": "1"},
            json={"can_view_logs": "false"},
        )
        blank_response = await client.put(
            "/api/users/2",
            headers={"Cookie": f"DASH_SESSION={token}", "X-CSRF-Protection": "1"},
            json={"username": "   "},
        )

        self.assertEqual(bool_response.status_code, 400)
        self.assertEqual(blank_response.status_code, 400)
        self.assertEqual(bot.db.updated_users, [])

    async def test_websocket_uses_live_db_permissions_on_first_payload(self):
        bot = _FakeBot()
        bot.db.user["can_view_logs"] = False
        server = DashboardServer(bot, 25825, "admin", "password")
        server._process = _FakeProcess()
        token = server.signer.create_token("admin", True, True, True)

        client = server.app.test_client()
        async with client.websocket("/ws", headers={"Cookie": f"DASH_SESSION={token}"}) as ws:
            payload = await ws.receive_json()

        self.assertFalse(payload["user"]["can_view_logs"])
        self.assertNotIn("new_logs", payload)
        self.assertNotIn("full_logs", payload)

    async def test_websocket_rejects_deleted_user_before_first_payload(self):
        bot = _FakeBot()
        server = DashboardServer(bot, 25825, "admin", "password")
        token = server.signer.create_token("ghost", True, True, True)

        client = server.app.test_client()
        with self.assertRaises(WebsocketDisconnectError):
            async with client.websocket("/ws", headers={"Cookie": f"DASH_SESSION={token}"}) as ws:
                await ws.receive_json()

    async def test_websocket_rejects_mismatched_origin(self):
        bot = _FakeBot()
        server = DashboardServer(bot, 25825, "admin", "password")
        token = server.signer.create_token("admin", True, True, True)

        client = server.app.test_client()
        with self.assertRaises(WebsocketDisconnectError):
            async with client.websocket(
                "/ws",
                headers={
                    "Cookie": f"DASH_SESSION={token}",
                    "Origin": "https://evil.example",
                },
            ) as ws:
                await ws.receive_json()

    async def test_login_and_user_create_reject_overlong_and_malformed_payloads(self):
        bot = _FakeBot()
        server = DashboardServer(bot, 25825, "admin", "password")
        token = server.signer.create_token("admin", True, True, True)
        client = server.app.test_client()

        non_dict_resp = await client.post("/api/login", json=["not", "a", "dict"])
        self.assertEqual(non_dict_resp.status_code, 400)

        non_str_resp = await client.post("/api/login", json={"username": 123, "password": ["x"]})
        self.assertEqual(non_str_resp.status_code, 400)

        long_pw_login = await client.post(
            "/api/login",
            json={"username": "admin", "password": "a" * 80},
        )
        self.assertEqual(long_pw_login.status_code, 401)

        long_pw_create = await client.post(
            "/api/users",
            headers={"Cookie": f"DASH_SESSION={token}", "X-CSRF-Protection": "1"},
            json={"username": "operator", "password": "a" * 80},
        )
        self.assertEqual(long_pw_create.status_code, 400)

    async def test_csp_ignores_malicious_host_header(self):
        server = DashboardServer(_FakeBot(), 25825, "admin", "password")
        client = server.app.test_client()

        resp = await client.get(
            "/healthz",
            headers={"Host": "evil.example; script-src 'unsafe-inline'"},
        )

        csp = resp.headers.get("Content-Security-Policy", "")
        self.assertNotIn("evil.example", csp)
        self.assertIn("connect-src 'self' https://cloudflareinsights.com;", csp)

    async def test_trusted_proxy_uses_rightmost_untrusted_forwarded_for(self):
        import ipaddress
        from quart import request as quart_request

        server = DashboardServer(_FakeBot(), 25825, "admin", "password")
        server.trusted_proxy_networks = [ipaddress.ip_network("10.0.0.0/8")]

        async with server.app.test_request_context(
            "/api/login",
            method="POST",
            headers={"X-Forwarded-For": "198.51.100.1, 203.0.113.9, 10.0.0.5"},
        ):
            quart_request.remote_addr = "10.0.0.2"
            self.assertEqual(server._get_client_ip(), "203.0.113.9")

    async def test_memory_log_handler_streams_after_ring_buffer_fills(self):
        import logging
        from services.web_dashboard import MemoryLogHandler

        handler = MemoryLogHandler(capacity=3)
        for i in range(5):
            record = logging.LogRecord("test", logging.INFO, "", 0, f"msg-{i}", (), None)
            handler.emit(record)

        initial, seq, is_reset = handler.get_since(0)
        self.assertTrue(is_reset)
        self.assertEqual(len(initial), 3)
        self.assertIn("msg-4", initial[-1])

        record = logging.LogRecord("test", logging.INFO, "", 0, "msg-5", (), None)
        handler.emit(record)
        delta, next_seq, is_reset2 = handler.get_since(seq)
        self.assertFalse(is_reset2)
        self.assertEqual(next_seq, seq + 1)
        self.assertEqual(len(delta), 1)
        self.assertIn("msg-5", delta[0])


async def _list_users(user):
    return [
        {
            "id": user["id"],
            "username": user["username"],
            "is_admin": user["is_admin"],
            "can_restart": user["can_restart"],
            "can_view_logs": user["can_view_logs"],
            "created_at": "2026-05-06",
            "password_encrypted": user["password_encrypted"],
        }
    ]


if __name__ == "__main__":
    unittest.main()
