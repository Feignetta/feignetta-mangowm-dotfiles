"""Wallpaper picker listing and thumbnail cache, without touching the desktop."""
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]


def png(width=8, height=8):
    def chunk(kind, data):
        return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff)
    raw = b''.join(b'\x00' + bytes((x * 20) % 256 for x in range(width * 3)) for _ in range(height))
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('!2I5B', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


class WallpaperPickerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='victoria picker ')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / 'bin'
        self.bin.mkdir()
        self.folder = self.home / 'wallpapers'
        self.folder.mkdir()
        (self.folder / 'one.png').write_bytes(png())
        (self.folder / 'two.png').write_bytes(png())
        (self.folder / 'notes.txt').write_text('not an image')
        self.env = dict(os.environ, HOME=str(self.home),
                        XDG_CACHE_HOME=str(self.home / 'cache'),
                        PATH=str(self.bin) + os.pathsep + os.environ.get('PATH', ''),
                        VICTORIA_WALLPAPER_DIR=str(self.folder))
        self.env.pop('WAYLAND_DISPLAY', None)

    def command(self, name, body):
        path = self.bin / name
        path.write_text('#!/bin/sh\nset -eu\n' + body)
        path.chmod(0o755)

    def run_picker(self, *args):
        return subprocess.run(['python3', str(ROOT / 'scripts/wallpaper-picker.py'), *args],
                              env=self.env, capture_output=True, text=True, timeout=20)

    def test_list_filters_images_and_builds_thumbnails(self):
        result = self.run_picker('list', '--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['folder'], str(self.folder.resolve()))
        self.assertEqual([item['name'] for item in data['wallpapers']], ['one', 'two'])
        try:
            import PIL  # noqa: F401
            thumbnails = True
        except ImportError:
            thumbnails = False
        for item in data['wallpapers']:
            self.assertTrue(Path(item['thumb']).is_file())
            if thumbnails:
                self.assertRegex(item['thumb'], r'wallpaper-thumbs')
            else:
                self.assertEqual(item['thumb'], item['path'])

    def test_apply_rejects_a_missing_wallpaper(self):
        result = self.run_picker('apply', str(self.folder / 'missing.png'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Wallpaper not found', result.stderr)

    def test_apply_renders_colors_while_waypaper_runs(self):
        scripts = self.home / '.config/mango/scripts'
        scripts.mkdir(parents=True)
        reload = scripts / 'theme-reload.sh'
        reload.write_text('#!/bin/sh\nprintf "theme %s\\n" "$1" >> "$HOME/order"\n')
        reload.chmod(0o755)
        self.command('waypaper', 'printf "waypaper-start\\n" >> "$HOME/order"\n'
                                 'sleep 0.3\nprintf "waypaper-end\\n" >> "$HOME/order"\n')
        image = self.folder / 'one.png'
        result = self.run_picker('apply', str(image))
        self.assertEqual(result.returncode, 0, result.stderr)
        order = (self.home / 'order').read_text().splitlines()
        self.assertIn('waypaper-start', order)
        self.assertIn(f'theme {image.resolve()}', order)
        self.assertLess(order.index(f'theme {image.resolve()}'), order.index('waypaper-end'))

    def test_open_targets_the_mango_quickshell_instance(self):
        config = self.home / '.config/mango/quickshell'
        config.mkdir(parents=True)
        self.command('quickshell',
                     'printf "%s\\n" "$@" > "$HOME/quickshell-args"\n')
        result = self.run_picker('open')
        self.assertEqual(result.returncode, 0, result.stderr)
        args = (self.home / 'quickshell-args').read_text().splitlines()
        self.assertEqual(args[:3], ['ipc', '-p', str(config)])
        self.assertEqual(args[3:], ['call', 'wallpaper', 'toggle'])

    def test_open_falls_back_to_rofi_when_the_ipc_target_is_missing(self):
        # Quickshell returns zero even when the target is unknown.
        self.command('quickshell', 'echo "Target not found."\n')
        self.command('rofi', 'cat >/dev/null\nprintf "one\\n"\n')
        self.command('waypaper', 'printf "%s\\n" "$*" > "$HOME/waypaper-args"\n')
        result = self.run_picker('open')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.folder.resolve() / 'one.png'),
                      (self.home / 'waypaper-args').read_text())

    def test_open_does_not_launch_rofi_when_quickshell_succeeds(self):
        self.command('quickshell', 'exit 0\n')
        self.command('rofi', 'touch "$HOME/rofi-called"\nexit 1\n')
        result = self.run_picker('open')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.home / 'rofi-called').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
