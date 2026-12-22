from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[3]
API_DIR = ROOT / "services" / "sentinel-api"


class ApiVersionContractTests(unittest.TestCase):
    def test_build_and_runtime_use_version_file(self):
        version = (API_DIR / "VERSION").read_text(encoding="utf-8").strip()
        source = (API_DIR / "app.py").read_text(encoding="utf-8")
        dockerfile = (API_DIR / "Dockerfile").read_text(encoding="utf-8")
        compose = (ROOT / "config" / "docker-compose.v2.example.yml").read_text(
            encoding="utf-8"
        )

        self.assertEqual(version, "7.1-alpha6")
        self.assertIn('API_VERSION = Path(__file__).with_name("VERSION")', source)
        self.assertIn("version=API_VERSION", source)
        self.assertIn('"version": API_VERSION', source)
        self.assertIn('"api": API_VERSION', source)
        self.assertIn("COPY app.py event_store.py VERSION ./", dockerfile)
        self.assertIn(f"image: network-sentinel-api:v{version}", compose)

    def test_android_and_web_consume_existing_version_payload_fields(self):
        android = (ROOT / "app" / "lib" / "main.dart").read_text(encoding="utf-8")
        web = (ROOT / "services" / "sentinel-web-panel" / "app.py").read_text(
            encoding="utf-8"
        )

        self.assertIn("health = Map<String, dynamic>.from", android)
        self.assertIn('versions = readiness.get("versions", {})', web)


if __name__ == "__main__":
    unittest.main()
