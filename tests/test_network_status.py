"""Regression tests for the Waybar network indicator and its config migration."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.dont_write_bytecode = True
import bar_config


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


network = load('network_status', ROOT / 'scripts/network-status.py')
controls = load('install_controls', ROOT / 'scripts/install-controls.py')


class NetworkStatusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='victoria network ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def iface(self, name, *, carrier='1', operstate='up', wireless=False,
              device=True, iftype='1'):
        path = self.root / name
        path.mkdir()
        (path / 'type').write_text(iftype + '\n')
        (path / 'carrier').write_text(carrier + '\n')
        (path / 'operstate').write_text(operstate + '\n')
        if wireless:
            (path / 'wireless').mkdir()
        if device:
            (path / 'device').mkdir()
        return path

    def test_ethernet_wins_when_both_are_connected(self):
        self.iface('enp1s0')
        self.iface('wlan0', wireless=True)
        status = network.network_status(
            self.root,
            {'enp1s0': ['192.168.1.10/24'], 'wlan0': ['192.168.1.20/24']},
            ssid='HomeNet')
        self.assertEqual(status['text'], network.ETHERNET_ICON)
        self.assertEqual(status['class'], 'ethernet')
        self.assertIn('enp1s0', status['tooltip'])
        self.assertIn('192.168.1.10/24', status['tooltip'])
        self.assertNotIn('wlan0', status['tooltip'])

    def test_wifi_online_without_ethernet(self):
        self.iface('enp1s0', carrier='0', operstate='down')
        self.iface('wlan0', wireless=True)
        status = network.network_status(
            self.root, {'wlan0': ['192.168.1.20/24']}, ssid='HomeNet')
        self.assertEqual(status['text'], network.WIFI_ICON)
        self.assertEqual(status['class'], 'wifi')
        self.assertIn('HomeNet', status['tooltip'])
        self.assertIn('wlan0', status['tooltip'])

    def test_offline_when_wifi_is_down(self):
        self.iface('enp1s0', carrier='0', operstate='down')
        self.iface('wlan0', carrier='0', operstate='dormant', wireless=True)
        status = network.network_status(self.root, {})
        self.assertEqual(status['text'], network.OFFLINE_ICON)
        self.assertEqual(status['class'], 'offline')
        self.assertIn('wlan0', status['tooltip'])

    def test_offline_without_adapter(self):
        self.iface('enp1s0', carrier='0', operstate='down')
        status = network.network_status(self.root, {})
        self.assertEqual(status['class'], 'offline')
        self.assertIn('no adapter', status['tooltip'])

    def test_link_without_address_falls_back_to_wifi(self):
        self.iface('enp1s0')
        self.iface('wlan0', wireless=True)
        status = network.network_status(
            self.root,
            {'enp1s0': ['169.254.10.20/16'], 'wlan0': ['192.168.1.20/24']},
            ssid='HomeNet')
        self.assertEqual(status['class'], 'wifi')
        self.assertIn('wlan0', status['tooltip'])

    def test_loopback_and_virtual_interfaces_are_ignored(self):
        self.iface('lo', device=False, iftype='772')
        self.iface('docker0', device=False)
        self.iface('veth123', device=False)
        self.iface('enp1s0', carrier='0', operstate='down')
        status = network.network_status(
            self.root,
            {'docker0': ['172.17.0.1/16'], 'veth123': ['172.18.0.2/16']})
        self.assertEqual(status['class'], 'offline')

    def test_usable_address(self):
        self.assertTrue(network.usable_address('192.168.1.10/24'))
        self.assertTrue(network.usable_address('2001:db8::1/64'))
        self.assertFalse(network.usable_address('127.0.0.1/8'))
        self.assertFalse(network.usable_address('169.254.1.1/16'))
        self.assertFalse(network.usable_address('fe80::1/64'))
        self.assertFalse(network.usable_address('not-an-ip'))

    def test_parse_addresses(self):
        data = [
            {'ifname': 'enp1s0', 'addr_info': [
                {'family': 'inet', 'local': '192.168.1.10', 'prefixlen': 24},
                {'family': 'inet6', 'local': 'fe80::1', 'prefixlen': 64},
            ]},
            {'ifname': 'lo', 'addr_info': [
                {'family': 'inet', 'local': '127.0.0.1', 'prefixlen': 8},
            ]},
        ]
        self.assertEqual(network.parse_addresses(data), {
            'enp1s0': ['192.168.1.10/24', 'fe80::1/64'],
            'lo': ['127.0.0.1/8'],
        })

    def test_json_output(self):
        self.iface('enp1s0')
        status = network.network_status(self.root, {'enp1s0': ['192.168.1.10/24']})
        payload = json.loads(json.dumps(status, ensure_ascii=False))
        self.assertEqual(set(payload), {'text', 'tooltip', 'class'})


class WaybarMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='victoria waybar ')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'config.jsonc'

    def test_pretty_printed_network_module_is_migrated(self):
        self.path.write_text('''{
    // Keep this comment.
    "modules-right": ["network", "clock"],
    "network": {
        "format-wifi": "old", // replaced
        "interval": 60
    },
    "clock": {"format": "{}"}
}
''')
        self.assertTrue(controls.migrate_waybar_network(self.path))
        text = self.path.read_text()
        self.assertIn('// Keep this comment.', text)
        self.assertIn('\n    "custom/network": {\n        "exec":', text)
        self.assertIn('network-status.py', text)
        self.assertNotIn('"network"', text)
        data = bar_config.parse(text)
        self.assertEqual(data['modules-right'], ['custom/network', 'clock'])
        self.assertEqual(data['custom/network']['interval'], 5)
        self.assertEqual(data['custom/network']['return-type'], 'json')
        self.assertEqual(data['clock']['format'], '{}')

    def test_one_line_network_module_is_migrated(self):
        self.path.write_text(
            '{"modules-right":["network","clock"],'
            '"network":{"interval":60},"clock":{"format":"{}"}}')
        self.assertTrue(controls.migrate_waybar_network(self.path))
        data = bar_config.parse(self.path.read_text())
        self.assertEqual(data['modules-right'], ['custom/network', 'clock'])
        self.assertEqual(data['custom/network']['interval'], 5)
        self.assertEqual(data['clock']['format'], '{}')

    def test_migration_is_idempotent_and_preserves_unrelated_config(self):
        self.path.write_text(
            '{"power":"loginctl poweroff","modules-right":["network"],'
            '"network":{"interval":60}}')
        self.assertTrue(controls.migrate_waybar_network(self.path))
        first = self.path.read_text()
        self.assertFalse(controls.migrate_waybar_network(self.path))
        self.assertEqual(self.path.read_text(), first)
        data = bar_config.parse(first)
        self.assertEqual(data['power'], 'loginctl poweroff')
        self.assertEqual(data['modules-right'], ['custom/network'])

    def test_config_without_network_is_untouched(self):
        original = '{"power":"loginctl poweroff"}'
        self.path.write_text(original)
        self.assertFalse(controls.migrate_waybar_network(self.path))
        self.assertEqual(self.path.read_text(), original)


if __name__ == '__main__':
    unittest.main(verbosity=2)
