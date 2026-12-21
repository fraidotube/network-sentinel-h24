from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import security_sensor as sensor  # noqa: E402


class Response:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int) -> bytes:
        return self.body


class UrlhausRefreshTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cache = Path(self.temp.name) / "urlhaus.txt"
        self.globals = {
            "URLHAUS_CACHE": sensor.URLHAUS_CACHE,
            "URLHAUS_ENABLED": sensor.URLHAUS_ENABLED,
            "URLHAUS_URL_TEMPLATE": sensor.URLHAUS_URL_TEMPLATE,
            "URLHAUS_AUTH_KEY": sensor.URLHAUS_AUTH_KEY,
            "URLHAUS_REFRESH_SECONDS": sensor.URLHAUS_REFRESH_SECONDS,
            "URLHAUS_STALE_SECONDS": sensor.URLHAUS_STALE_SECONDS,
            "urlhaus_domains": sensor.urlhaus_domains,
            "urlhaus_ips": sensor.urlhaus_ips,
            "urlhaus_last_update": sensor.urlhaus_last_update,
            "urlhaus_last_error": sensor.urlhaus_last_error,
            "urlhaus_status": sensor.urlhaus_status,
            "urlhaus_last_refresh_monotonic": sensor.urlhaus_last_refresh_monotonic,
        }
        sensor.URLHAUS_CACHE = self.cache
        sensor.URLHAUS_ENABLED = True
        sensor.URLHAUS_URL_TEMPLATE = "https://urlhaus-api.abuse.ch/v2/files/exports/{auth_key}/hostfile.txt"
        sensor.URLHAUS_AUTH_KEY = "test/key-secret"
        sensor.URLHAUS_REFRESH_SECONDS = 3600
        sensor.URLHAUS_STALE_SECONDS = 86400
        sensor.urlhaus_domains = set()
        sensor.urlhaus_ips = set()
        sensor.urlhaus_last_update = None
        sensor.urlhaus_last_error = None
        sensor.urlhaus_status = "not_checked"
        sensor.urlhaus_last_refresh_monotonic = 0

    def tearDown(self):
        for name, value in self.globals.items():
            setattr(sensor, name, value)
        self.temp.cleanup()

    def test_missing_key_skips_request_and_preserves_loaded_indicators(self):
        sensor.URLHAUS_AUTH_KEY = ""
        sensor.urlhaus_domains = {"old.example"}
        sensor.urlhaus_last_update = "2026-12-20T00:00:00+00:00"
        with patch.object(sensor.urllib.request, "urlopen") as open_url:
            sensor.refresh_urlhaus(force=True)
        open_url.assert_not_called()
        self.assertEqual(sensor.urlhaus_domains, {"old.example"})
        self.assertEqual(sensor.urlhaus_status, "auth_key_missing")
        self.assertEqual(sensor.urlhaus_last_update, "2026-12-20T00:00:00+00:00")

    def test_authenticated_endpoint_and_success_timestamp(self):
        captured = {}

        def fake_open(request, timeout):
            captured["url"] = request.full_url
            captured["timeout"] = timeout
            return Response(b"# feed\n0.0.0.0 bad.example\n")

        output = io.StringIO()
        with patch.object(sensor.urllib.request, "urlopen", side_effect=fake_open), contextlib.redirect_stdout(output):
            sensor.refresh_urlhaus(force=True)
        self.assertEqual(captured["url"], "https://urlhaus-api.abuse.ch/v2/files/exports/test%2Fkey-secret/hostfile.txt")
        self.assertEqual(sensor.urlhaus_domains, {"bad.example"})
        self.assertEqual(sensor.urlhaus_status, "ok")
        self.assertIsNotNone(sensor.urlhaus_last_update)
        self.assertNotIn("key-secret", output.getvalue())
        self.assertFalse(sensor.urlhaus_is_stale())

    def test_http_error_preserves_dataset_and_does_not_log_auth_key(self):
        sensor.urlhaus_domains = {"known.example"}
        previous_update = "2026-12-20T00:00:00+00:00"
        sensor.urlhaus_last_update = previous_update
        output = io.StringIO()
        error = urllib.error.HTTPError(
            "https://urlhaus-api.abuse.ch/v2/files/exports/test%2Fkey-secret/hostfile.txt",
            410,
            "Gone",
            {},
            None,
        )
        with patch.object(sensor.urllib.request, "urlopen", side_effect=error), contextlib.redirect_stdout(output):
            sensor.refresh_urlhaus(force=True)
        self.assertEqual(sensor.urlhaus_domains, {"known.example"})
        self.assertEqual(sensor.urlhaus_last_update, previous_update)
        self.assertEqual(sensor.urlhaus_status, "http_error")
        self.assertEqual(sensor.urlhaus_last_error, "HTTP 410")
        self.assertNotIn("key-secret", output.getvalue())

    def test_feed_stale_boundary_uses_last_successful_update(self):
        sensor.URLHAUS_STALE_SECONDS = 3600
        sensor.urlhaus_last_update = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        self.assertTrue(sensor.urlhaus_is_stale())
        sensor.urlhaus_last_update = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
        self.assertFalse(sensor.urlhaus_is_stale())

    def test_public_source_does_not_echo_invalid_custom_url(self):
        sensor.URLHAUS_URL_TEMPLATE = "https://example.test/v2/files/exports/test-key/hostfile.txt"
        self.assertEqual(sensor.urlhaus_public_source(), "invalid_urlhaus_template")
        self.assertNotIn("test-key", sensor.urlhaus_public_source())


if __name__ == "__main__":
    unittest.main()
