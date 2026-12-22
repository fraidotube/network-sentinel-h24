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


def unmanaged_fixture(physical_ports=5):
    value = topology_fixture()
    value["nodes"] = [{"id": "gs105", "name": "Switch fixture", "type": "unmanaged_switch", "ports": 0, "physical_ports": physical_ports, "physical_port_labels": {}}]
    return value


class AssignmentSourceTests(unittest.TestCase):
    def test_unmanaged_known_and_unknown_physical_ports_round_trip(self):
        topology = unmanaged_fixture()
        topology["passive_assignments"] = [
            {"device_id": "02:00:00:00:00:31", "parent_node_id": "gs105", "parent_port": 5, "assignment_source": "manual"},
            {"device_id": "02:00:00:00:00:32", "parent_node_id": "gs105", "assignment_source": "unknown"},
        ]
        api.validate_topology(topology)
        self.assertEqual(api.device_attachment("02:00:00:00:00:31", topology)["parent_port"], 5)
        self.assertIsNone(api.device_attachment("02:00:00:00:00:32", topology)["parent_port"])

    def test_gs105_five_declared_ports_allow_explicit_playstation_port_five(self):
        topology = unmanaged_fixture(5)
        candidate = api.apply_device_attachment(topology, "02:00:00:00:00:33", "passive", "gs105", 5)
        api.validate_topology(candidate)
        self.assertEqual(0, candidate["nodes"][0]["ports"])
        self.assertEqual(5, candidate["nodes"][0]["physical_ports"])
        self.assertEqual(5, api.device_attachment("02:00:00:00:00:33", candidate)["parent_port"])

    def test_unmanaged_count_is_editable_without_becoming_snmp_ports(self):
        topology = unmanaged_fixture(0)
        with patch.object(api, "read_topology_for_enrichment", return_value=topology):
            saved = api.update_topology_node("gs105", api.TopologyNodeConfigurationRequest(name="GS105 fixture", physical_ports=5, physical_port_labels={"5": "PS4"}))
        self.assertEqual(5, saved["physical_ports"])
        self.assertEqual(0, saved["ports"])
        self.assertEqual({"5": "PS4"}, saved["physical_port_labels"])

    def test_unmanaged_port_count_cannot_hide_existing_manual_binding(self):
        topology = unmanaged_fixture(5)
        topology["passive_assignments"] = [{"device_id": "02:00:00:00:00:33", "parent_node_id": "gs105", "parent_port": 5}]
        with patch.object(api, "read_topology_for_enrichment", return_value=topology):
            with self.assertRaises(HTTPException):
                api.update_topology_node("gs105", api.TopologyNodeConfigurationRequest(physical_ports=4))

    def test_unmanaged_rejects_duplicate_declared_port_without_inventing_link_state(self):
        topology = unmanaged_fixture()
        topology["passive_assignments"] = [
            {"device_id": "02:00:00:00:00:31", "parent_node_id": "gs105", "parent_port": 5},
            {"device_id": "02:00:00:00:00:32", "parent_node_id": "gs105", "parent_port": 5},
        ]
        with self.assertRaises(HTTPException):
            api.validate_topology(topology)
        self.assertEqual(topology["nodes"][0]["ports"], 0)
        self.assertNotIn("link_state", topology["passive_assignments"][0])

    def test_unmanaged_rejects_declared_port_outside_count(self):
        with self.assertRaises(HTTPException):
            api.validate_topology({**unmanaged_fixture(), "passive_assignments": [{"device_id": "02:00:00:00:00:31", "parent_node_id": "gs105", "parent_port": 6}]})

    def test_sensor_span_target_is_separate_from_device_attachment(self):
        host_mac = "02:00:00:00:00:60"
        sensor_mac = "02:00:00:00:00:61"
        topology = {"version": 1, "nodes": [
            {"id": "host", "name": "Host", "type": "sentinel_host", "device_id": host_mac, "monitor": False, "monitoring_mode": "disabled", "ports": 0},
            {"id": "switch", "name": "Switch", "type": "switch", "ports": 8},
        ], "links": [], "port_assignments": [{"node_id": "switch", "port": 8, "role": "sensor", "device_id": None, "downstream_node_id": None, "upstream_node_id": None, "sensor_target_device_id": sensor_mac, "sensor_host_node_id": "host"}], "wireless_assignments": [], "passive_assignments": []}
        with patch.object(api, "authorized_hosts", return_value={host_mac: {}, sensor_mac: {}}):
            api.validate_topology(topology)
        self.assertEqual("none", api.device_attachment(sensor_mac, topology)["attachment_type"])
        self.assertIsNone(topology["port_assignments"][0]["device_id"])
        self.assertEqual(8, topology["nodes"][1]["ports"])

    def test_failed_assignment_does_not_mutate_existing_binding(self):
        topology = {"nodes": [{"id": "sw", "name": "Switch", "type": "switch", "ports": 1}], "links": [], "port_assignments": [{"node_id": "sw", "port": 1, "role": "sensor", "device_id": None}], "wireless_assignments": [], "passive_assignments": []}
        before = __import__("copy").deepcopy(topology)
        with self.assertRaises(HTTPException):
            api.apply_device_attachment(topology, "02:00:00:00:00:26", "wired", "sw", 1)
        self.assertEqual(topology, before)

    def test_topology_attachment_does_not_touch_device_policies_or_services(self):
        mac = "02:00:00:00:00:28"
        topology = topology_fixture()
        with patch.object(api, "authorized_hosts", return_value={mac: {"nickname": "Fixture", "category": "other"}}), \
             patch.object(api, "read_topology_for_enrichment", return_value=topology), \
             patch.object(api, "save_network_topology", side_effect=lambda value: value), \
             patch.object(api, "append_action"), \
             patch.object(api, "save_state_notification_preference", side_effect=AssertionError("topology changed notification policy")), \
             patch.object(api, "reconcile_device_services", side_effect=AssertionError("topology changed service controls")):
            result = api.update_device_topology_attachment(
                mac,
                api.DeviceTopologyAttachmentRequest(
                    attachment_type="wifi", parent_node_id="ap-fixture"
                ),
            )
        self.assertEqual(result["status"], "updated")
        self.assertEqual(result["attachment_type"], "wifi")

    def test_removing_topology_attachment_does_not_touch_device_policies_or_services(self):
        mac = "02:00:00:00:00:30"
        topology = topology_fixture()
        topology["wireless_assignments"] = [{"device_id": mac, "parent_node_id": "ap-fixture", "assignment_source": "manual"}]
        with patch.object(api, "authorized_hosts", return_value={mac: {"nickname": "Fixture", "category": "other"}}), \
             patch.object(api, "read_topology_for_enrichment", return_value=topology), \
             patch.object(api, "save_network_topology", side_effect=lambda value: value), \
             patch.object(api, "append_action"), \
             patch.object(api, "save_state_notification_preference", side_effect=AssertionError("topology removal changed notification policy")), \
             patch.object(api, "reconcile_device_services", side_effect=AssertionError("topology removal changed service controls")):
            result = api.update_device_topology_attachment(
                mac, api.DeviceTopologyAttachmentRequest(attachment_type="none")
            )
        self.assertEqual(result["status"], "updated")
        self.assertEqual(result["attachment_type"], "none")

    def test_rejected_topology_change_does_not_write_or_change_registered_device(self):
        mac = "02:00:00:00:00:29"
        topology = topology_fixture()
        authorized = {mac: {"nickname": "Fixture", "category": "other"}}
        with patch.object(api, "authorized_hosts", return_value=authorized), \
             patch.object(api, "read_topology_for_enrichment", return_value=topology), \
             patch.object(api, "save_network_topology", side_effect=AssertionError("rejected binding was persisted")), \
             patch.object(api, "append_action", side_effect=AssertionError("rejected binding was recorded as success")), \
             patch.object(api, "save_state_notification_preference", side_effect=AssertionError("rejected binding changed policy")):
            with self.assertRaises(HTTPException):
                api.update_device_topology_attachment(
                    mac,
                    api.DeviceTopologyAttachmentRequest(
                        attachment_type="wired", parent_node_id="ap-fixture", parent_port=1
                    ),
                )
        self.assertEqual(authorized[mac]["category"], "other")

    def test_attachment_fails_closed_when_topology_storage_is_unavailable(self):
        mac = "02:00:00:00:00:40"
        with patch.object(api, "authorized_hosts", return_value={mac: {"category": "other"}}), \
             patch.object(api, "read_topology_for_enrichment", return_value=None), \
             patch.object(api, "save_network_topology", side_effect=AssertionError("unavailable topology was replaced")), \
             patch.object(api, "save_state_notification_preference", side_effect=AssertionError("policy changed on topology failure")), \
             patch.object(api, "append_action", side_effect=AssertionError("failed write was logged as success")):
            with self.assertRaises(HTTPException) as raised:
                api.update_device_topology_attachment(
                    mac, api.DeviceTopologyAttachmentRequest(attachment_type="none")
                )
        self.assertEqual(raised.exception.status_code, 503)

    def test_node_configuration_fails_closed_when_topology_storage_is_unavailable(self):
        with patch.object(api, "read_topology_for_enrichment", return_value=None), \
             patch.object(api, "save_network_topology", side_effect=AssertionError("unavailable topology was replaced")):
            with self.assertRaises(HTTPException) as raised:
                api.update_topology_node(
                    "gs105", api.TopologyNodeConfigurationRequest(physical_ports=5)
                )
        self.assertEqual(raised.exception.status_code, 503)

    def test_port_configuration_fails_closed_when_topology_storage_is_unavailable(self):
        with patch.object(api, "read_topology_for_enrichment", return_value=None), \
             patch.object(api, "save_network_topology", side_effect=AssertionError("unavailable topology was replaced")):
            with self.assertRaises(HTTPException) as raised:
                api.update_topology_port("switch", 1, api.PortConfigurationRequest(role="access"))
        self.assertEqual(raised.exception.status_code, 503)

    def test_legacy_monitoring_profile_fails_before_policy_write_when_topology_is_unavailable(self):
        mac = "02:00:00:00:00:41"
        with patch.object(api, "authorized_hosts", return_value={mac: {"category": "other"}}), \
             patch.object(api, "state_for_mac", return_value={}), \
             patch.object(api, "read_topology_for_enrichment", return_value=None), \
             patch.object(api, "save_network_topology", side_effect=AssertionError("unavailable topology was replaced")), \
             patch.object(api, "save_state_notification_preference", side_effect=AssertionError("policy changed on topology failure")):
            with self.assertRaises(HTTPException) as raised:
                api.update_device_monitoring_profile(
                    mac,
                    api.DeviceMonitoringProfileRequest(
                        notifications_enabled=False,
                        attachment_type="none",
                    ),
                )
        self.assertEqual(raised.exception.status_code, 503)

    def test_registered_device_stays_in_core_when_topology_storage_fails(self):
        mac = "02:00:00:00:00:41"
        with patch.object(api, "authorized_hosts", return_value={mac: {"nickname": "Synthetic WiFi", "category": "mobile"}}), \
             patch.object(api, "device_states", return_value={mac: {"ip": "192.0.2.41", "hostname": "synthetic", "active": True}}), \
             patch.object(api, "load_json", return_value=[]), \
             patch.object(api, "conflict_macs", return_value=set()), \
             patch.object(api, "bulk_internet_states", return_value={}), \
             patch.object(api, "state_notification_preferences", return_value={mac: True}), \
             patch.object(api, "state_notification_policies", return_value={mac: {"impact": "none"}}), \
             patch.object(api, "read_topology_for_enrichment", return_value=None), \
             patch.object(api, "discovery_decisions", return_value={}), \
             patch.object(api, "reachability_for", return_value={"ping_reachable": True, "final_status": "ONLINE"}), \
             patch.object(api, "is_synthetic_mac", return_value=False):
            devices = api.merged_devices()
        self.assertEqual(len(devices), 1)
        self.assertTrue(devices[0]["registered"])
        self.assertEqual(devices[0]["attachment_type"], "none")
        self.assertTrue(devices[0]["online"])
        self.assertFalse(devices[0]["is_security_sensor_endpoint"])

    def test_system_status_remains_available_when_topology_is_unavailable(self):
        with patch.object(api, "read_topology_for_enrichment", return_value=None), \
             patch.object(api, "_monitoring_file_snapshot", return_value={"services": {}}), \
             patch.object(api, "_kuma_active_monitors", return_value=[]):
            result = api.system_status()
        self.assertFalse(result["topology_available"])
        self.assertIn("monitoring", result)
        self.assertIn("services", result)

    def test_inventory_enrichment_does_not_replace_malformed_topology_file(self):
        path = Path(_DATA.name) / "malformed-topology-fixture.json"
        path.write_text("{invalid-json", encoding="utf-8")
        with patch.dict(api.FILES, {"network_topology": path}):
            self.assertIsNone(api.read_topology_for_enrichment())
        self.assertEqual("{invalid-json", path.read_text(encoding="utf-8"))

    def test_discovered_lan_and_wifi_register_without_topology(self):
        for index, mac in enumerate(("02:00:00:00:00:51", "02:00:00:00:00:52")):
            with self.subTest(mac=mac), \
                 patch.object(api, "state_for_mac", return_value={"ip": f"192.0.2.{51 + index}", "hostname": f"synthetic-{index}"}), \
                 patch.object(api, "authorized_hosts", return_value={}), \
                 patch.object(api, "save_authorized"), \
                 patch.object(api, "clear_discovery_decision"), \
                 patch.object(api, "save_state_notification_preference"), \
                 patch.object(api, "append_action"), \
                 patch.object(api, "reconcile_device_services", return_value=[]), \
                 patch.object(api, "read_topology_for_enrichment", return_value=None):
                result = api.register_device(mac, api.RegisterRequest(category="other"))
            self.assertEqual(result["status"], "registered")
            self.assertEqual(result["mac"], mac)

    def test_pending_lan_and_wifi_remain_discoverable_without_topology_then_register(self):
        rows = [
            {"mac": "02:00:00:00:00:71", "hostname": "synthetic-lan", "ip": "192.0.2.71", "interface": "lan"},
            {"mac": "02:00:00:00:00:72", "hostname": "synthetic-wifi", "ip": "192.0.2.72", "interface": "wifi"},
        ]
        def fake_load(path, default):
            if path == api.FILES["pending"]:
                return rows
            if path == api.FILES["wol"]:
                return {"devices": {}}
            return default
        for row in rows:
            with self.subTest(interface=row["interface"]), \
                 patch.object(api, "authorized_hosts", return_value={}), \
                 patch.object(api, "device_states", return_value={}), \
                 patch.object(api, "load_json", side_effect=fake_load), \
                 patch.object(api, "conflict_macs", return_value=set()), \
                 patch.object(api, "bulk_internet_states", return_value={}), \
                 patch.object(api, "state_notification_preferences", return_value={}), \
                 patch.object(api, "state_notification_policies", return_value={}), \
                 patch.object(api, "read_topology_for_enrichment", return_value=None), \
                 patch.object(api, "discovery_decisions", return_value={}), \
                 patch.object(api, "reachability_for", return_value={"ping_reachable": None, "final_status": "PENDING"}), \
                 patch.object(api, "is_synthetic_mac", return_value=False):
                discovered = next(item for item in api.merged_devices() if item["mac"] == row["mac"])
            self.assertEqual("pending", discovered["discovery_status"])
            self.assertEqual("none", discovered["attachment_type"])
            with patch.object(api, "state_for_mac", return_value=row), \
                 patch.object(api, "authorized_hosts", return_value={}), \
                 patch.object(api, "save_authorized"), \
                 patch.object(api, "clear_discovery_decision"), \
                 patch.object(api, "save_state_notification_preference"), \
                 patch.object(api, "append_action"), \
                 patch.object(api, "reconcile_device_services", return_value=[]):
                result = api.register_device(row["mac"], api.RegisterRequest(category="other"))
            self.assertEqual("registered", result["status"])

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

    def test_removing_topology_attachment_preserves_registration_and_only_applies_profile_values(self):
        mac = "02:00:00:00:00:81"
        topology = topology_fixture()
        topology["wireless_assignments"] = [{"device_id": mac, "parent_node_id": "ap-fixture", "assignment_source": "manual"}]
        registered = {mac: {"nickname": "Synthetic", "category": "other"}}
        saved_policy = []
        saved_topologies = []
        with patch.object(api, "device_attachment", return_value={"attachment_type": "wifi"}), \
             patch.object(api, "state_for_mac", return_value={"ip": "192.0.2.81"}), \
             patch.object(api, "authorized_hosts", return_value=registered), \
             patch.object(api, "read_topology_for_enrichment", return_value=topology), \
             patch.object(api, "save_network_topology", side_effect=lambda value: saved_topologies.append(value) or value), \
             patch.object(api, "save_state_notification_preference", side_effect=lambda *args: saved_policy.append(args)), \
             patch.object(api, "append_action"), \
             patch.object(api, "reconcile_device_services") as services:
            result = api.update_device_monitoring_profile(mac, api.DeviceMonitoringProfileRequest(notifications_enabled=False, impact="warning", attachment_type="none"))
        self.assertEqual("updated", result["status"])
        self.assertIn(mac, registered)
        self.assertEqual([], saved_topologies[0]["wireless_assignments"])
        self.assertEqual(1, len(topology["wireless_assignments"]))
        self.assertEqual([(mac, False, "warning")], saved_policy)
        services.assert_not_called()

    def test_failed_topology_change_does_not_write_policy_or_services(self):
        mac = "02:00:00:00:00:82"
        topology = {"nodes": [{"id": "switch", "name": "Switch", "type": "switch", "ports": 1}], "links": [], "port_assignments": [{"node_id": "switch", "port": 1, "role": "sensor", "device_id": None}], "wireless_assignments": [], "passive_assignments": []}
        policy_write = unittest.mock.Mock()
        with patch.object(api, "device_attachment", return_value={"attachment_type": "none"}), \
             patch.object(api, "state_for_mac", return_value={"ip": "192.0.2.82"}), \
             patch.object(api, "authorized_hosts", return_value={mac: {"category": "other"}}), \
             patch.object(api, "read_topology_for_enrichment", return_value=topology), \
             patch.object(api, "save_network_topology") as topology_write, \
             patch.object(api, "save_state_notification_preference", policy_write), \
             patch.object(api, "append_action"):
            with self.assertRaises(HTTPException):
                api.update_device_monitoring_profile(mac, api.DeviceMonitoringProfileRequest(notifications_enabled=True, impact="none", attachment_type="wired", parent_node_id="switch", parent_port=1))
        topology_write.assert_not_called()
        policy_write.assert_not_called()

    def test_device_removal_core_operation_survives_unavailable_topology_storage(self):
        mac = "02:00:00:00:00:83"
        with patch.object(api, "state_for_mac", return_value={"ip": "192.0.2.83"}), \
             patch.object(api, "device_attachment", return_value={"attachment_type": "none"}), \
             patch.object(api, "remove_bound_services", return_value=[]), \
             patch.object(api, "authorized_hosts", return_value={mac: {"category": "other"}}), \
             patch.object(api, "save_authorized"), \
             patch.object(api, "clear_discovery_decision"), \
             patch.object(api, "load_json", side_effect=lambda path, default: default), \
             patch.object(api, "save_json"), \
             patch.object(api, "read_topology_for_enrichment", return_value=None), \
             patch.object(api, "append_action"):
            result = api.remove_device(mac, api.RemoveDeviceRequest())
        self.assertEqual("removed", result["status"])
        self.assertEqual("unavailable", result["topology_cleanup"])


if __name__ == "__main__":
    unittest.main()
