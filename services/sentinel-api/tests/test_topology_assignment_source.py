import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException


API_DIR = Path(__file__).resolve().parents[1]
_DATA = tempfile.TemporaryDirectory(prefix="sentinel-topology-api-")
os.environ["DATA_DIR"] = _DATA.name
sys.path.insert(0, str(API_DIR))
_SPEC = importlib.util.spec_from_file_location("sentinel_api_topology_fixture", API_DIR / "app.py")
assert _SPEC and _SPEC.loader
api = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = api
_SPEC.loader.exec_module(api)


def topology_fixture():
    return {
        "version": 1,
        "updated_at": None,
        "nodes": [{"id": "ap-fixture", "name": "AP fixture", "type": "access_point", "ports": 0}],
        "links": [],
        "port_assignments": [],
        "wireless_assignments": [],
        "passive_assignments": [],
    }


class AssignmentSourceTests(unittest.TestCase):
    def test_confirmed_manual_wifi_source_survives_persistence(self):
        topology = api.apply_device_attachment(
            topology_fixture(), "02:00:00:00:00:21", "wifi", "ap-fixture", None
        )
        saved = api.save_network_topology(topology)
        self.assertEqual(saved["wireless_assignments"][0]["assignment_source"], "manual")
        self.assertEqual(
            api.device_attachment("02:00:00:00:00:21", api.network_topology())["assignment_source"],
            "manual",
        )

    def test_legacy_binding_without_provenance_is_unknown(self):
        topology = topology_fixture()
        topology["wireless_assignments"] = [{"device_id": "02:00:00:00:00:22", "parent_node_id": "ap-fixture"}]
        self.assertEqual(api.device_attachment("02:00:00:00:00:22", topology)["assignment_source"], "unknown")

    def test_old_client_round_trip_preserves_unchanged_source(self):
        previous = topology_fixture()
        previous["wireless_assignments"] = [{"device_id": "02:00:00:00:00:23", "parent_node_id": "ap-fixture", "assignment_source": "manual"}]
        incoming = topology_fixture()
        incoming["wireless_assignments"] = [{"device_id": "02:00:00:00:00:23", "parent_node_id": "ap-fixture", "assignment_source": "unknown"}]
        saved = api.preserve_topology_assignment_sources(incoming, previous)
        self.assertEqual(saved["wireless_assignments"][0]["assignment_source"], "manual")

    def test_changed_binding_does_not_inherit_old_source(self):
        previous = topology_fixture()
        previous["wireless_assignments"] = [{"device_id": "02:00:00:00:00:24", "parent_node_id": "ap-fixture", "assignment_source": "manual"}]
        incoming = topology_fixture()
        incoming["wireless_assignments"] = [{"device_id": "02:00:00:00:00:25", "parent_node_id": "ap-fixture", "assignment_source": "unknown"}]
        saved = api.preserve_topology_assignment_sources(incoming, previous)
        self.assertEqual(saved["wireless_assignments"][0]["assignment_source"], "unknown")

    def test_wired_binding_rejects_sensor_port(self):
        topology = topology_fixture()
        topology["nodes"] = [{"id": "switch-fixture", "name": "Switch fixture", "type": "switch", "ports": 2}]
        topology["port_assignments"] = [{"node_id": "switch-fixture", "port": 1, "role": "sensor", "device_id": None}]
        with self.assertRaises(HTTPException) as raised:
            api.apply_device_attachment(topology, "02:00:00:00:00:26", "wired", "switch-fixture", 1)
        self.assertEqual(raised.exception.status_code, 409)
        self.assertIsNone(topology["port_assignments"][0]["device_id"])

    def test_existing_profile_payload_defaults_to_manual(self):
        request = api.DeviceMonitoringProfileRequest(
            notifications_enabled=True,
            impact="none",
            attachment_type="wifi",
            parent_node_id="ap-fixture",
        )
        self.assertEqual(request.assignment_source, "manual")

    def test_profile_endpoint_rejects_unproven_automatic_source(self):
        mac = "02:00:00:00:00:27"
        request = api.DeviceMonitoringProfileRequest(
            notifications_enabled=True,
            impact="none",
            attachment_type="wifi",
            parent_node_id="ap-fixture",
            assignment_source="automatic",
        )
        with patch.object(api, "authorized_hosts", return_value={mac: {}}), \
             patch.object(api, "state_for_mac", return_value={}):
            with self.assertRaises(HTTPException) as raised:
                api.update_device_monitoring_profile(mac, request)
        self.assertEqual(raised.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
