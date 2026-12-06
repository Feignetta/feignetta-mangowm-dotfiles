import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class EmojiPickerTests(unittest.TestCase):
    def test_wrapper_uses_rofi_and_theme(self):
        script = (ROOT / 'scripts/emoji-picker.sh').read_text()
        self.assertIn('rofimoji', script)
        self.assertIn('--selector rofi', script)
        self.assertIn('--action copy', script)
        self.assertIn('--clipboarder wl-copy', script)
        self.assertIn('emoji.rasi', script)
        self.assertTrue(os.access(ROOT / 'scripts/emoji-picker.sh', os.X_OK))

    def test_theme_uses_fixed_launcher_palette_and_room_for_emoji_names(self):
        theme = (ROOT / 'config/rofi/emoji.rasi').read_text()
        self.assertIn('@import "theme.rasi"', theme)
        self.assertNotIn('colors.rasi', theme)
        self.assertIn('width:', theme)
        self.assertIn('lines:', theme)

    def test_default_bind_and_package_are_present(self):
        binds = (ROOT / 'config/mango/bind.conf').read_text()
        self.assertIn('bind=SUPER+CTRL,e,spawn,$HOME/.config/mango/scripts/emoji-picker.sh',
                      binds)
        packages = (ROOT / 'installer/packages.sh').read_text()
        self.assertIn('rofimoji', packages)

    def test_wrapper_passes_theme_to_rofimoji(self):
        with tempfile.TemporaryDirectory(prefix='victoria emoji ') as temp:
            home = Path(temp)
            theme = home / '.config/mango/config/rofi/emoji.rasi'
            theme.parent.mkdir(parents=True)
            theme.write_text('')
            binary = home / 'bin'
            binary.mkdir()
            fake = binary / 'rofimoji'
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$HOME/args"\n')
            fake.chmod(0o755)
            env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME='',
                       PATH=f'{binary}:/usr/bin:/bin')
            result = subprocess.run(
                [str(ROOT / 'scripts/emoji-picker.sh')],
                env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            args = (home / 'args').read_text().splitlines()
            self.assertIn('--selector', args)
            self.assertIn('rofi', args)
            self.assertIn('--action', args)
            self.assertIn('copy', args)
            self.assertTrue(any('emoji.rasi' in arg for arg in args))


if __name__ == '__main__':
    unittest.main()
