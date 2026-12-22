import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient


WEB_DIR = Path(__file__).resolve().parents[1]
_DATA = tempfile.TemporaryDirectory(prefix="sentinel-topology-web-")
os.environ["WEB_DATA_DIR"] = _DATA.name
_SPEC = importlib.util.spec_from_file_location("sentinel_web_topology_fixture", WEB_DIR / "app.py")
assert _SPEC and _SPEC.loader
web = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = web
_SPEC.loader.exec_module(web)


class NetworkTopologyViewTests(unittest.TestCase):
    def test_device_view_excludes_unregistered_and_host_rows(self):
        rows = web.topology_device_views([
            {"mac": "02:00:00:00:00:31", "name": "Registered", "registered": True, "final_status": "online"},
            {"mac": "02:00:00:00:00:32", "name": "Pending", "registered": False},
            {"mac": "02:00:00:00:00:33", "name": "Sentinel", "registered": True, "is_sentinel_host": True},
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["final_status"], "up")
        self.assertEqual(rows[0]["assignment_source"], "unknown")

    def test_canvas_payload_omits_raw_ip_and_notes(self):
        payload = web.topology_canvas_payload(
            {"nodes": [{"id": "switch-fixture", "type": "switch", "device_id": "02:00:00:00:00:34", "ip": "192.0.2.9", "notes": "private"}],
             "links": [], "port_assignments": [], "wireless_assignments": [], "passive_assignments": []},
            [], {"ports": []},
        )
        node = payload["topology"]["nodes"][0]
        self.assertTrue(node["device_binding_configured"])
        self.assertNotIn("ip", node)
        self.assertNotIn("notes", node)

    def test_topology_page_renders_interactive_and_confirmed_controls(self):
        context = {
            "title": "Rete", "username": "test", "csrf_token": "fixture", "visual_mode": "normal",
            "active": "network", "unread_count": 0, "panel_version": web.VERSION,
            "assignment_message": None, "assignment_ok": False, "rollback_message": None,
            "rollback_ok": False, "readiness": None, "topology_available": True,
            "devices_available": True, "nodes": [{"id": "ap-fixture", "name": "AP fixture", "type": "access_point"}],
            "links": [], "port_assignments": [], "wireless_assignments": [], "passive_assignments": [],
            "unassigned_devices": [{"mac": "02:00:00:00:00:35", "name": "Fixture", "final_status": "up"}],
            "canvas_data": {"topology": {"nodes": [], "links": [], "port_assignments": [], "wireless_assignments": [], "passive_assignments": []}, "devices": [], "ports": []},
            "metrics_available": False, "metrics": None, "history_available": True, "history": [],
            "format_datetime": lambda value, fallback="—": fallback,
        }
        html = web.templates.get_template("network.html").render(**context)
        self.assertIn("network-topology-canvas", html)
        self.assertIn("draggable=\"true\"", html)
        self.assertIn("confirm_assignment", html)
        self.assertIn("topology.js?v=0.22.0-alpha1", html)
        self.assertEqual(html.count("data-topology-assignment-form"), 1)
        self.assertIn("data-assignment-cancel", html)
        self.assertIn("data-topology-auto-layout", html)
        self.assertIn("data-topology-fullscreen", html)
        self.assertIn("topology-detail-panel", html)
        self.assertIn("Dispositivi non assegnati", html)

    def test_confirmed_assignment_uses_existing_api_and_preserves_policy(self):
        async def fake_get(path, authenticated=False):
            if path == "/api/v1/devices/02:00:00:00:00:36":
                return {"available": True, "data": {"registered": True, "attachment_type": "none"}}
            if path == "/api/v1/network-topology":
                return {"available": True, "data": {"nodes": [{"id": "switch-fixture", "type": "switch", "ports": 2}], "port_assignments": []}}
            if path.endswith("/notifications"):
                return {"available": True, "data": {"enabled": False, "impact": "warning"}}
            raise AssertionError("unexpected API fixture path")

        write = AsyncMock(return_value={"ok": True, "data": {"status": "updated"}})
        payload = {"csrf_token": "fixture", "device_mac": "02:00:00:00:00:36", "attachment_type": "wired", "parent_node_id": "switch-fixture", "parent_port": "1", "confirm_assignment": "on"}
        with patch.object(web, "require_controlled_write", return_value={"username": "fixture"}), \
             patch.object(web, "sentinel_get", side_effect=fake_get), \
             patch.object(web, "sentinel_controlled_put", write), \
             patch.object(web, "audit"):
            response = TestClient(web.app).post("/network/topology/assign", data=payload, follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertIn("assignment=saved", response.headers["location"])
        sent = write.await_args.args[1]
        self.assertEqual(sent["assignment_source"], "manual")
        self.assertFalse(sent["notifications_enabled"])
        self.assertEqual(sent["impact"], "warning")

    def test_occupied_port_is_not_overwritten(self):
        async def fake_get(path, authenticated=False):
            if path == "/api/v1/devices/02:00:00:00:00:37":
                return {"available": True, "data": {"registered": True, "attachment_type": "none"}}
            if path == "/api/v1/network-topology":
                return {"available": True, "data": {"nodes": [{"id": "switch-fixture", "type": "switch", "ports": 2}], "port_assignments": [{"node_id": "switch-fixture", "port": 1, "device_id": "02:00:00:00:00:38"}]}}
            raise AssertionError("unexpected API fixture path")

        write = AsyncMock()
        payload = {"csrf_token": "fixture", "device_mac": "02:00:00:00:00:37", "attachment_type": "wired", "parent_node_id": "switch-fixture", "parent_port": "1", "confirm_assignment": "on"}
        with patch.object(web, "require_controlled_write", return_value={"username": "fixture"}), \
             patch.object(web, "sentinel_get", side_effect=fake_get), \
             patch.object(web, "sentinel_controlled_put", write), \
             patch.object(web, "audit"):
            response = TestClient(web.app).post("/network/topology/assign", data=payload, follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertIn("assignment=invalid", response.headers["location"])
        write.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
