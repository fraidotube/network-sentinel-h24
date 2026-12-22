import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


TEST_DATA = tempfile.TemporaryDirectory(prefix="sentinel-topology-independence-")
os.environ["DATA_DIR"] = TEST_DATA.name
ROOT = Path(__file__).resolve().parents[3]
MONITOR_DIR = ROOT / "services" / "sentinel-event-monitor"
API_DIR = ROOT / "services" / "sentinel-api"
sys.path.insert(0, str(API_DIR))
sys.path.insert(0, str(MONITOR_DIR))

# The tests exercise API inventory/registration logic without a live FRITZ!Box.
fritz_stub = types.ModuleType("fritzconnection")
fritz_stub.FritzConnection = type("FritzConnection", (), {})
sys.modules.setdefault("fritzconnection", fritz_stub)

import event_monitor
from event_store import EventStore

spec = importlib.util.spec_from_file_location("sentinel_api_topology_e2e_fixture", API_DIR / "app.py")
assert spec and spec.loader
api = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = api
spec.loader.exec_module(api)


class TopologyIndependenceE2ETests(unittest.TestCase):
    def setUp(self):
        self.store = EventStore(Path(TEST_DATA.name) / f"events-{id(self)}.sqlite")
        self.db_patch = patch.object(event_monitor, "DB", self.store)
        self.db_patch.start()
        api.FILES["authorized"] = Path(TEST_DATA.name) / f"authorized-{id(self)}.json"
        api.FILES["pending"] = Path(TEST_DATA.name) / f"pending-{id(self)}.json"
        api.save_json(api.FILES["pending"], [
            {"mac": "02:00:00:00:00:91", "hostname": "Fixture LAN", "ip": "192.0.2.91", "interface": "lan"},
            {"mac": "02:00:00:00:00:92", "hostname": "Fixture WiFi", "ip": "192.0.2.92", "interface": "wifi"},
        ])

    def tearDown(self):
        self.db_patch.stop()

    def test_lan_and_wifi_discover_register_and_resolve_without_topology(self):
        rows = api.load_json(api.FILES["pending"], [])
        pending = {row["mac"]: row for row in rows}
        state = {"discoveries": {}}
        notified = []

        with patch.object(api, "device_states", return_value={}), \
             patch.object(api, "conflict_macs", return_value=set()), \
             patch.object(api, "bulk_internet_states", return_value={}), \
             patch.object(api, "state_notification_preferences", return_value={}), \
             patch.object(api, "state_notification_policies", return_value={}), \
             patch.object(api, "read_topology_for_enrichment", return_value=None), \
             patch.object(api, "discovery_decisions", return_value={}), \
             patch.object(api, "reachability_for", return_value={"ping_reachable": None, "final_status": "PENDING"}), \
             patch.object(api, "is_synthetic_mac", return_value=False):
            discovered = api.merged_devices()
            self.assertEqual({row["mac"] for row in discovered}, set(pending))
            self.assertTrue(all(row["discovery_status"] == "pending" for row in discovered))
            self.assertTrue(all(row["attachment_type"] == "none" for row in discovered))

            with patch.object(event_monitor, "pending_devices", return_value=pending), \
                 patch.object(event_monitor, "authorized_names", side_effect=lambda: {
                     mac: item.get("nickname", "") for mac, item in api.authorized_hosts().items()
                 }), \
                 patch.object(event_monitor, "ignored_discoveries", return_value=set()), \
                 patch.object(event_monitor, "emergency_active", return_value=False), \
                 patch.object(event_monitor, "notify", side_effect=lambda *args, **kwargs: notified.append(args) or ("ok", None, "ok", None)):
                event_monitor.process_discovery_poll(state)
                event_monitor.process_discovery_poll(state)
                self.assertEqual(len(notified), 2)
                for row in rows:
                    with patch.object(api, "state_for_mac", return_value=row), \
                         patch.object(api, "clear_discovery_decision"), \
                         patch.object(api, "save_state_notification_preference"), \
                         patch.object(api, "append_action"), \
                         patch.object(api, "reconcile_device_services", return_value=[]):
                        result = api.register_device(row["mac"], api.RegisterRequest(category="other"))
                    self.assertEqual(result["status"], "registered")
                registered = api.merged_devices()
                self.assertTrue(all(row["registered"] for row in registered))
                self.assertTrue(all(row["topology_available"] is False for row in registered))
                event_monitor.process_discovery_poll(state)

        with self.store.readonly_conn() as connection:
            events = connection.execute(
                "SELECT entity_id, lifecycle_status, channels_requested_json FROM events WHERE event_type='device.discovered' ORDER BY entity_id"
            ).fetchall()
        self.assertEqual(len(events), 2)
        self.assertTrue(all(row["lifecycle_status"] == "resolved" for row in events))
        self.assertTrue(all('"telegram"' in row["channels_requested_json"] and '"fcm"' in row["channels_requested_json"] for row in events))
        self.assertEqual(len(notified), 2, "repeat polling does not duplicate new-device notifications")


if __name__ == "__main__":
    unittest.main()
