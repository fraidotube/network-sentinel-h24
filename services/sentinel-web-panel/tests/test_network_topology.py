import importlib.util
import os
import sys
import tempfile
import unittest
from datetime import timedelta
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
            {"mac": "02:00:00:00:00:31", "name": "Camera Ospiti", "category": "network", "registered": True, "final_status": "online"},
            {"mac": "02:00:00:00:00:32", "name": "Pending", "registered": False},
            {"mac": "02:00:00:00:00:33", "name": "Sentinel", "registered": True, "is_sentinel_host": True},
            {"mac": "02:00:00:00:00:34", "name": "Mirror", "registered": True, "is_security_sensor_endpoint": True},
        ])
        self.assertEqual(len(rows), 2)
        camera = next(item for item in rows if item["mac"].endswith("31"))
        self.assertEqual(camera["final_status"], "up")
        self.assertEqual(camera["category"], "network")
        self.assertEqual(camera["type"], "device")
        sensor = next(item for item in rows if item["mac"].endswith("34"))
        self.assertTrue(sensor["is_security_sensor_endpoint"])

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

    def test_canvas_payload_preserves_declared_unmanaged_and_span_fields(self):
        payload = web.topology_canvas_payload(
            {"nodes": [{"id": "gs105", "type": "unmanaged_switch", "ports": 0, "physical_ports": 5, "physical_port_labels": {"5": "Console"}}],
             "links": [], "port_assignments": [{"node_id": "switch", "port": 8, "role": "sensor", "sensor_target_device_id": "02:00:00:00:00:35", "sensor_host_node_id": "host"}],
             "wireless_assignments": [], "passive_assignments": [{"device_id": "02:00:00:00:00:36", "parent_node_id": "gs105", "parent_port": 5}]},
            [], {"ports": []},
        )
        self.assertEqual(5, payload["topology"]["nodes"][0]["physical_ports"])
        self.assertEqual(0, payload["topology"]["nodes"][0]["ports"])
        self.assertEqual("Nessun dato porte osservato", payload["topology"]["nodes"][0]["telemetry_status"])
        self.assertEqual("02:00:00:00:00:35", payload["topology"]["port_assignments"][0]["sensor_target_device_id"])
        self.assertEqual(5, payload["topology"]["passive_assignments"][0]["parent_port"])

    def test_canvas_payload_separates_reachability_from_snmp_telemetry(self):
        payload = web.topology_canvas_payload(
            {"nodes": [{"id": "switch-fixture", "type": "switch", "snmp_status": "verified"}], "links": [], "port_assignments": []},
            [], {"ports": [{"node_id": "switch-fixture", "port_number": 1, "oper_status": 1}]},
        )
        node = payload["topology"]["nodes"][0]
        self.assertIsNone(node["device_status"])
        self.assertEqual("verified", node["snmp_status"])
        self.assertEqual("Stato SNMP osservato negli ultimi 10 minuti", node["telemetry_status"])

    def test_canvas_payload_uses_recent_snmp_and_separates_host_and_sensor_sources(self):
        now = web.datetime.now(web.timezone.utc).isoformat()
        payload = web.topology_canvas_payload(
            {"nodes": [
                {"id": "switch", "type": "switch", "snmp_status": "verified"},
                {"id": "unmanaged", "type": "unmanaged_switch", "physical_ports": 5},
                {"id": "host", "type": "sentinel_host"},
            ], "links": [], "port_assignments": [
                {"node_id": "switch", "port": 8, "role": "sensor", "sensor_target_device_id": "02:00:00:00:00:35", "sensor_host_node_id": "host"}
            ]},
            [], {"ports": [{"node_id": "switch", "port_number": 1, "oper_status": 1}, {"node_id": "switch", "port_number": 8, "oper_status": 2}]},
            {"updated_at": now, "runtime": {"state": "up"}, "external_watchdog": {"state": "down", "source": "watchdog fixture"}},
            {"available": True, "generated_at": now, "sensor": {"eve_present": True, "stats": {"kernel_packets": 42}}},
        )
        nodes = {item["id"]: item for item in payload["topology"]["nodes"]}
        self.assertTrue(nodes["switch"]["snmp_observed"])
        self.assertEqual("Stato SNMP osservato negli ultimi 10 minuti", nodes["switch"]["telemetry_status"])
        self.assertEqual("up", nodes["host"]["host_local_status"])
        self.assertEqual("down", nodes["host"]["host_external_status"])
        self.assertFalse(nodes["unmanaged"]["snmp_observed"])
        self.assertIsNone(nodes["unmanaged"]["device_status"])
        self.assertTrue(payload["security_sensor"]["snapshot_available"])
        self.assertTrue(payload["security_sensor"]["eve_present"])
        self.assertTrue(payload["security_sensor"]["last_stats_available"])

    def test_stale_host_status_is_not_shown_as_current(self):
        stale = (web.datetime.now(web.timezone.utc) - timedelta(minutes=5)).isoformat()
        payload = web.topology_canvas_payload(
            {"nodes": [{"id": "host", "type": "sentinel_host"}], "links": [], "port_assignments": []},
            [], {"ports": []}, {"updated_at": stale, "runtime": {"state": "up"}}, None,
        )
        self.assertEqual("unknown", payload["topology"]["nodes"][0]["host_local_status"])

    def test_topology_page_renders_interactive_and_confirmed_controls(self):
        context = {
            "title": "Rete", "username": "test", "csrf_token": "fixture", "visual_mode": "normal",
            "active": "network", "unread_count": 0, "panel_version": web.VERSION,
            "assignment_message": None, "assignment_ok": False, "rollback_message": None,
            "rollback_ok": False, "readiness": None, "topology_available": True,
            "devices_available": True, "nodes": [{"id": "ap-fixture", "name": "AP fixture", "type": "access_point"}],
            "topology_counts": {"infrastructure": 1, "clients": 1, "links": 0, "unassigned": 1, "sensors": 0},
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
        self.assertIn("topology.js?v=0.23.0-alpha9", html)
        self.assertEqual(html.count("data-topology-assignment-form"), 1)
        self.assertIn("data-assignment-cancel", html)
        self.assertIn("data-topology-auto-layout", html)
        self.assertIn("data-topology-fullscreen", html)
        self.assertIn("topology-detail-panel", html)
        self.assertIn("Dispositivi non assegnati", html)
        self.assertIn("Binding infrastrutturale", html)
        self.assertIn("Porta fisica", html)
        self.assertIn("Nascondi Wi-Fi offline", html)

    def test_confirmed_assignment_uses_existing_api_and_preserves_policy(self):
        device_reads = 0
        async def fake_get(path, authenticated=False):
            nonlocal device_reads
            if path == "/api/v1/devices/02:00:00:00:00:36":
                device_reads += 1
                if device_reads == 1:
                    return {"available": True, "data": {"registered": True, "attachment_type": "none"}}
                return {"available": True, "data": {"registered": True, "attachment_type": "wired", "parent_node_id": "switch-fixture", "parent_port": 1}}
            if path == "/api/v1/network-topology":
                return {"available": True, "data": {"nodes": [{"id": "switch-fixture", "type": "switch", "ports": 2}], "port_assignments": []}}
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
        self.assertEqual(set(sent), {"attachment_type", "parent_node_id", "parent_port", "assignment_source"})

    def test_assignment_readback_mismatch_is_not_reported_as_success(self):
        device_reads = 0
        async def fake_get(path, authenticated=False):
            nonlocal device_reads
            if path == "/api/v1/devices/02:00:00:00:00:39":
                device_reads += 1
                attachment = "none" if device_reads == 1 else "wired"
                return {"available": True, "data": {"registered": True, "attachment_type": attachment, "parent_node_id": "switch-fixture", "parent_port": 2}}
            if path == "/api/v1/network-topology":
                return {"available": True, "data": {"nodes": [{"id": "switch-fixture", "type": "switch", "ports": 2}], "port_assignments": []}}
            raise AssertionError(path)
        write = AsyncMock(return_value={"ok": True, "data": {"status": "updated"}})
        payload = {"csrf_token": "fixture", "device_mac": "02:00:00:00:00:39", "attachment_type": "wired", "parent_node_id": "switch-fixture", "parent_port": "1", "confirm_assignment": "on"}
        with patch.object(web, "require_controlled_write", return_value={"username": "fixture"}), \
             patch.object(web, "sentinel_get", side_effect=fake_get), \
             patch.object(web, "sentinel_controlled_put", write), \
             patch.object(web, "audit"):
            response = TestClient(web.app).post("/network/topology/assign", data=payload, follow_redirects=False)
        self.assertIn("assignment=failed", response.headers["location"])

    def test_device_topology_form_uses_dedicated_endpoint_and_readback(self):
        async def fake_get(path, authenticated=False):
            self.assertEqual(path, "/api/v1/devices/02:00:00:00:00:3a")
            return {"available": True, "data": {"registered": True, "attachment_type": "passive", "parent_node_id": "gs105-fixture", "parent_port": 5}}

        write = AsyncMock(return_value={"ok": True, "data": {"status": "updated"}})
        payload = {"csrf_token": "fixture", "attachment_type": "passive", "parent_node_id": "gs105-fixture", "parent_port": "5", "confirm_save": "yes"}
        with patch.object(web, "require_controlled_write", return_value={"username": "fixture"}), \
             patch.object(web, "sentinel_get", side_effect=fake_get), \
             patch.object(web, "sentinel_controlled_put", write), \
             patch.object(web, "audit"):
            response = TestClient(web.app).post("/devices/02:00:00:00:00:3a/topology", data=payload, follow_redirects=False)
        self.assertIn("topology_ok", response.headers["location"])
        self.assertEqual(write.await_args.args[0], "/api/v1/devices/02:00:00:00:00:3a/topology-attachment")
        self.assertEqual(set(write.await_args.args[1]), {"attachment_type", "parent_node_id", "parent_port", "assignment_source"})

    def test_device_topology_form_reports_failed_readback(self):
        async def fake_get(path, authenticated=False):
            return {"available": True, "data": {"registered": True, "attachment_type": "none", "parent_node_id": None, "parent_port": None}}

        with patch.object(web, "require_controlled_write", return_value={"username": "fixture"}), \
             patch.object(web, "sentinel_get", side_effect=fake_get), \
             patch.object(web, "sentinel_controlled_put", AsyncMock(return_value={"ok": True, "data": {"status": "updated"}})), \
             patch.object(web, "audit"):
            response = TestClient(web.app).post("/devices/02:00:00:00:00:3a/topology", data={"csrf_token": "fixture", "attachment_type": "passive", "parent_node_id": "gs105-fixture", "parent_port": "5", "confirm_save": "yes"}, follow_redirects=False)
        self.assertIn("write_failed", response.headers["location"])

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
