import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('bar_backend', Path(__file__).resolve().parents[1] / 'config/quickshell/backend.py')
backend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backend)

class SamplingTests(unittest.TestCase):
    def setUp(self):
        backend.command_cache.clear()
        backend.network_status_previous = (0.0, {})

    def test_cache_expires_and_does_not_repeat_external_commands(self):
        with patch.object(backend.time, 'monotonic', side_effect=[0, 2, 31]), patch.object(backend, 'run', side_effect=['first', 'second']) as run:
            self.assertEqual(backend.cached('pactl', 'get-default-sink', ttl=30), 'first')
            self.assertEqual(backend.cached('pactl', 'get-default-sink', ttl=30), 'first')
            self.assertEqual(backend.cached('pactl', 'get-default-sink', ttl=30), 'second')
            self.assertEqual(run.call_count, 2)

    def test_sample_spawns_no_audio_or_notification_processes(self):
        # Audio comes from Quickshell's PipeWire service and DND from a swaync/
        # Quickshell subscription, so a sample may only run the cached network commands.
        sampler = backend.Sampler()
        with patch.object(backend, 'run', return_value='') as run:
            data = sampler.sample()
        self.assertTrue({'cpu', 'memory', 'temperature', 'network', 'networkIcon', 'battery', 'focus'} <= set(data))
        self.assertFalse(any(call.args[0] in ('pactl', 'swaync-client', 'wpctl') for call in run.call_args_list))

    def test_network_snapshot_uses_status_module_and_caches(self):
        status = {'text': 'E', 'tooltip': 'Ethernet · enp1s0 · 192.0.2.2/24', 'class': 'ethernet'}
        module = Mock()
        module.network_status.return_value = status
        with patch.object(backend, 'network_status_module', module), \
             patch.object(backend.time, 'monotonic', side_effect=[10, 11]):
            self.assertEqual(backend.network_snapshot(ttl=5), status)
            self.assertEqual(backend.network_snapshot(ttl=5), status)
        module.network_status.assert_called_once()

    def test_network_snapshot_falls_back_offline(self):
        module = Mock()
        module.network_status.side_effect = OSError('ip missing')
        with patch.object(backend, 'network_status_module', module), \
             patch.object(backend.time, 'monotonic', return_value=10):
            status = backend.network_snapshot(ttl=0)
        self.assertEqual(status['class'], 'offline')
        self.assertEqual(status['text'], '\U000f092d')


class SensorTests(unittest.TestCase):
    """CPU temperature: hwmon driver first, thermal zones next, nothing in a bare VM."""

    def fake_sys(self, root, hwmon=None, zones=()):
        import tempfile
        sys_root = Path(root)
        for i, (name, value) in enumerate([hwmon] if hwmon else []):
            d = sys_root / f'hwmon/hwmon{i}'; d.mkdir(parents=True)
            (d / 'name').write_text(name + '\n'); (d / 'temp1_input').write_text(f'{value}\n')
        for i, (kind, value) in enumerate(zones):
            d = sys_root / f'thermal/thermal_zone{i}'; d.mkdir(parents=True)
            (d / 'type').write_text(kind + '\n'); (d / 'temp').write_text(f'{value}\n')
        (sys_root / 'hwmon').mkdir(exist_ok=True); (sys_root / 'thermal').mkdir(exist_ok=True)
        real = backend.Path
        return lambda p: real(str(p).replace('/sys/class', str(sys_root)))

    def find(self, **layout):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            remap = self.fake_sys(root, **layout)
            with patch.object(backend, 'Path', side_effect=remap):
                found = backend.find_sensor()
                return None if found is None else Path(str(found)).parent.name

    def test_cpu_driver_wins(self):
        self.assertEqual(self.find(hwmon=('k10temp', 45000), zones=[('acpitz', 30000)]), 'hwmon0')

    def test_thermal_zone_fallback(self):
        self.assertEqual(self.find(zones=[('iwlwifi_1', 40000), ('x86_pkg_temp', 52000)]), 'thermal_zone1')

    def test_vm_without_sensors_hides_the_module(self):
        self.assertIsNone(self.find(zones=[('acpitz', 0)]))


class ShellQmlTests(unittest.TestCase):
    def test_network_chip_is_icon_only_with_tooltip(self):
        text = (Path(__file__).resolve().parents[1] / 'config/quickshell/shell.qml').read_text()
        self.assertIn('root.data.networkIcon', text)
        self.assertIn('root.data.networkTip', text)
        self.assertIn('root.data.networkClass', text)
        self.assertNotIn('root.data.network||', text)

    def test_bar_uses_a_tinted_container_and_primary_accent(self):
        text = (Path(__file__).resolve().parents[1] / 'config/quickshell/shell.qml').read_text()
        self.assertIn('property color barBg: palette.color13 || palette.background', text)
        self.assertIn('property color accent: prefs.color_mode === "fixed" ? prefs.accent : palette.color5', text)
        self.assertIn('color:Qt.alpha(root.barBg,root.prefs.opacity||0.95)', text)
        self.assertIn('surface:root.barBg', text)
