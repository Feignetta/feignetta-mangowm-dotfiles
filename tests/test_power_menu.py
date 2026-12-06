import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class PowerMenuTests(unittest.TestCase):
    def setUp(self):
        self.menu = module('power_menu', 'power-menu.py')
        self.temp = tempfile.TemporaryDirectory(prefix='victoria power ')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)

    def test_concatenated_layout_objects(self):
        entries = self.menu.parse_layout(
            '{"label":"lock","text":"LOCK","action":"lock"}\n'
            '{"label":"reboot","action":"reboot"}')
        self.assertEqual([entry['label'] for entry in entries], ['lock', 'reboot'])
        self.assertEqual(entries[0]['text'], 'LOCK')
        self.assertEqual(entries[1]['text'], 'reboot')

    def test_layout_skips_incomplete_entries(self):
        entries = self.menu.parse_layout(
            '{"label":"lock"}\n{"label":"ok","action":"true"}')
        self.assertEqual(entries, [{'label': 'ok', 'text': 'ok', 'action': 'true'}])

    def test_broken_layout_falls_back_to_managed_actions(self):
        path = self.home / 'layout'
        path.write_text('{broken')
        stderr = io.StringIO()
        with patch.object(sys, 'stderr', stderr):
            entries = self.menu.load_entries(path)
        self.assertEqual([entry['label'] for entry in entries],
                         ['lock', 'logout', 'suspend', 'hibernate', 'shutdown', 'reboot'])
        self.assertIn('using built-in actions', stderr.getvalue())

    def test_missing_layout_uses_defaults_without_warning(self):
        stderr = io.StringIO()
        with patch.object(sys, 'stderr', stderr):
            entries = self.menu.load_entries(self.home / 'missing')
        self.assertEqual(len(entries), 6)
        self.assertEqual(stderr.getvalue(), '')

    def test_vim_moves_stop_at_edges(self):
        move = self.menu.move_focus
        self.assertEqual(move(0, 'h', 6), 0)
        self.assertEqual(move(0, 'l', 6), 1)
        self.assertEqual(move(2, 'l', 6), 2)
        self.assertEqual(move(0, 'j', 6), 3)
        self.assertEqual(move(3, 'j', 6), 3)
        self.assertEqual(move(3, 'k', 6), 0)
        self.assertEqual(move(0, 'k', 6), 0)
        self.assertEqual(move(1, 'Down', 6), 4)
        self.assertEqual(move(4, 'Up', 6), 1)
        self.assertEqual(move(4, 'KP_Left', 6), 3)
        self.assertEqual(move(3, 'KP_Right', 6), 4)
        self.assertEqual(move(5, 'KP_Right', 6), 5)

    def test_vim_moves_clamp_an_incomplete_last_row(self):
        move = self.menu.move_focus
        self.assertEqual(move(2, 'j', 5), 4)
        self.assertEqual(move(4, 'j', 5), 4)
        self.assertEqual(move(4, 'k', 5), 1)
        self.assertEqual(move(3, 'l', 5), 4)
        self.assertEqual(move(4, 'l', 5), 4)

    def test_tab_cycles(self):
        self.assertEqual(self.menu.cycle_focus(5, 1, 6), 0)
        self.assertEqual(self.menu.cycle_focus(0, -1, 6), 5)

    def test_colors_parse_and_fallback(self):
        colors = self.menu.parse_colors(
            '@define-color background #123456;\n'
            '@define-color color5 #abcdef;\n')
        self.assertEqual(colors['background'], '#123456')
        self.assertEqual(colors['color5'], '#abcdef')
        path = self.home / 'colors.css'
        path.write_text('@define-color color5 #fedcba;\n')
        loaded = self.menu.load_colors(path)
        self.assertEqual(loaded['color5'], '#fedcba')
        self.assertEqual(loaded['foreground'], self.menu.FALLBACK_COLORS['foreground'])

    def test_selected_style_uses_readable_foreground(self):
        css = self.menu.focus_css({
            'background': '#000000',
            'foreground': '#ffffff',
            'color5': '#ff0000',
            'color13': '#333333',
        })
        self.assertIn('button.selected', css)
        self.assertIn('color: #ffffff', css)
        self.assertIn('border-color: #ff0000', css)
        self.assertNotIn('#333333', css)

    def test_action_runs_through_shell_and_detaches(self):
        with patch.object(self.menu.subprocess, 'Popen') as popen:
            self.menu.spawn_action('python3 ~/script.py')
        popen.assert_called_once_with(
            ['/bin/sh', '-c', 'python3 ~/script.py'],
            stdin=subprocess.DEVNULL, start_new_session=True)

    def test_check_mode_needs_no_display(self):
        layout = self.home / 'layout'
        layout.write_text('{"label":"one","action":"true"}\n'
                          '{"label":"two","action":"true"}\n')
        result = subprocess.run(
            [sys.executable, str(ROOT / 'scripts/power-menu.py'),
             '--layout', str(layout), '--check'],
            capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('2 actions: one, two', result.stdout)

    def test_bar_power_buttons_open_vim_menu(self):
        quickshell = (ROOT / 'config/quickshell/shell.qml').read_text()
        waybar = (ROOT / 'config/waybar/config.jsonc').read_text()
        self.assertIn('power-menu.py', quickshell)
        self.assertNotIn('["wlogout"]', quickshell)
        self.assertIn('power-menu.py', waybar)
        self.assertNotIn('"on-click": "wlogout"', waybar)

    def test_script_is_executable(self):
        self.assertTrue((ROOT / 'scripts/power-menu.py').stat().st_mode & 0o111)


if __name__ == '__main__':
    unittest.main()
