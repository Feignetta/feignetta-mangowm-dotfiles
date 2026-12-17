"""Exercise real deployment twice in an isolated HOME; forbid system commands."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='victoria deploy ')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / 'bin'; self.bin.mkdir()
        for name in ('sudo', 'pacman', 'systemctl', 'loginctl', 'git'):
            script = self.bin / name
            script.write_text('#!/bin/sh\necho forbidden >> "$HOME/forbidden"; exit 99\n')
            script.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), PATH=f'{self.bin}:/usr/bin:/bin',
                        XDG_CACHE_HOME=str(self.home / 'cache'), XDG_STATE_HOME=str(self.home / 'state'))
        # Keep this deployment test offline even on CI machines with real Wallust.
        script = self.bin / 'wallust'
        script.write_text('#!/bin/sh\nexit 0\n'); script.chmod(0o755)
        # Existing power menus are preserved and migrated instead of replaced.
        wlogout = self.home / '.config/wlogout'; wlogout.mkdir(parents=True)
        (wlogout / 'layout').write_text('{"label":"suspend","action":"loginctl suspend"}\n'
                                        '{"label":"hibernate","action":"systemctl hibernate"}\n'
                                        '{"label":"shutdown","action":"loginctl poweroff"}\n'
                                        '{"label":"reboot","action":"systemctl reboot"}\n')

    def run_install(self, *args):
        return subprocess.run(['bash', str(ROOT / 'install.sh'), *args], env=self.env,
                              text=True, capture_output=True, timeout=30)

    def test_deployment_preserves_preferences_and_backup(self):
        # Mock Wallust delegates rendering to the already tested deterministic fixture.
        from test_theme import ThemeTests
        theme = ThemeTests(); theme.setUp(); self.addCleanup(theme.doCleanups)
        (self.bin / 'wallust').write_text((theme.bin / 'wallust').read_text())
        mango = self.home / '.config/mango'; mango.mkdir(parents=True)
        (mango / 'config.conf').write_text('xkb_rules_layout=br\nxkb_rules_variant=\n'
                                           'new_is_master=0\nmouse_accel_speed=0.6\n'
                                           'mouse_accel_profile=1\npersonal_setting=keep\n'
                                           'source=./local/extra.conf\n')
        (mango / 'monitor.conf').write_text('monitorrule=DP-9,1920x1080@60,0.0,1\n')
        (mango / 'apps.conf').write_text('START_BROWSER=1\n')
        (mango / 'env.conf').write_text('env=LANG,pt_BR.UTF-8\nenv=LC_ALL,pt_BR.UTF-8\nenv=LANGUAGE,pt_BR\nenv=PERSONAL_SETTING,keep\n')
        (mango / 'bind.conf').write_text('# personal bindings\nbind=SUPER,space,spawn,rofi -show drun\n'
                                         'bind=SUPER,x,spawn,rofi -show run -theme /tmp/custom.rasi\n'
                                         'bind=SUPER,Escape,spawn,wlogout -p layer-shell\n'
                                         'bind=SUPER+CTRL,f,togglefakefullscreen\n')
        (mango / 'autostart.sh').write_text('#!/bin/sh\n# Preferências pessoais preservadas na atualização.\nexample-personal-command &\n# Show guided setup\npython3 victoria-controls.py --first-run &\n')
        (mango / 'rule.conf').write_text('# personal rules\n'
                                         'window_rule=tags:1,app_id:discord\n'
                                         'window_rule=tags:4,app_id:personal-app\n')
        (mango / 'waybar').mkdir()
        (mango / 'waybar/config.jsonc').write_text(
            '{"power":"loginctl poweroff","script":"WaybarCava.sh",'
            '"modules-right":["network","clock"],'
            '"network":{"format-wifi":"old","format-ethernet":"old",'
            '"format-disconnected":"old","interval":60}}')
        for run in range(2):
            result = self.run_install('--config-only')
            self.assertEqual(result.returncode, 0, result.stderr)
            environment = (mango / 'env.conf').read_text()
            self.assertIn('env=PERSONAL_SETTING,keep', environment)
            self.assertNotIn('pt_BR', environment)
            for name, value in [('LANG', 'C.UTF-8'), ('LC_ALL', 'C.UTF-8'), ('LANGUAGE', 'en'), ('LC_MESSAGES', 'C.UTF-8'), ('LC_TIME', 'C.UTF-8')]:
                self.assertEqual(environment.count(f'env={name},{value}'), 1)
            self.assertIn('xkb_rules_layout=br', (mango / 'local/input.conf').read_text())
            self.assertNotIn('xkb_rules_variant=', (mango / 'local/input.conf').read_text())
            self.assertIn('DP-9', (mango / 'local/monitor.conf').read_text())
            self.assertEqual((mango / 'apps.conf').read_text(), 'START_BROWSER=1\n')
            self.assertTrue((mango / 'bind.conf').read_text().startswith('# personal bindings\n'))
            self.assertEqual((mango / 'bind.conf').read_text().count('bind=SUPER,F1,'), 1)
            self.assertNotIn('bind=SUPER,slash,', (mango / 'bind.conf').read_text())
            binds = (mango / 'bind.conf').read_text()
            self.assertIn('bind=SUPER,space,spawn,rofi -show drun -theme ~/.config/mango/config/rofi/theme.rasi', binds)
            self.assertIn('bind=SUPER,x,spawn,rofi -show run -theme /tmp/custom.rasi', binds)
            self.assertIn('bind=SUPER+CTRL,f,spawn,python3 ~/.config/mango/scripts/wallpaper-picker.py open', binds)
            self.assertIn('bind=SUPER+CTRL+SHIFT,f,togglefakefullscreen', binds)
            self.assertNotIn('bind=SUPER+CTRL,f,togglefakefullscreen', binds)
            self.assertIn('bind=SUPER,Escape,spawn,python3 ~/.config/mango/scripts/power-menu.py', binds)
            self.assertNotIn('spawn,wlogout -p layer-shell', binds)
            self.assertTrue((mango / 'scripts/power-menu.py').is_file())
            self.assertTrue((mango / 'scripts/emoji-picker.sh').is_file())
            self.assertTrue(os.access(mango / 'scripts/emoji-picker.sh', os.X_OK))
            config = (mango / 'config.conf').read_text()
            self.assertIn('new_is_master=0', config)
            self.assertIn('mouse_accel_speed=0.6', config)
            self.assertIn('mouse_accel_profile=1', config)
            self.assertIn('personal_setting=keep', config)
            self.assertIn('source=./local/extra.conf', config)
            self.assertEqual(config.count('mouse_accel_speed='), 1)
            self.assertIn('blur=0', config)
            waybar = (mango / 'waybar/config.jsonc').read_text()
            self.assertIn('loginctl poweroff', waybar)
            self.assertIn('waybar-cava.sh', waybar)
            self.assertIn('network-status.py', waybar)
            self.assertNotIn('"network"', waybar)
            bar = json.loads(waybar)
            self.assertEqual(bar['modules-right'], ['custom/network', 'clock'])
            self.assertEqual(bar['custom/network']['interval'], 5)
            self.assertEqual(bar['custom/network']['return-type'], 'json')
            self.assertEqual(bar['power'], 'loginctl poweroff')
            self.assertEqual(bar['script'], 'waybar-cava.sh')
            self.assertTrue((mango / 'scripts/network-status.py').is_file())
            self.assertIn('network-status.py', (mango / 'quickshell/backend.py').read_text())
            self.assertIn('networkIcon', (mango / 'quickshell/shell.qml').read_text())
            picker = (mango / 'quickshell/WallpaperPicker.qml').read_text()
            for key in ('Qt.Key_H', 'Qt.Key_J', 'Qt.Key_K', 'Qt.Key_L',
                        'Keys.onReturnPressed', 'moveVertical',
                        'positionViewAtIndex', 'tile.selected', 'selectionLabel'):
                self.assertIn(key, picker)
            wlogout = (self.home / '.config/wlogout/layout').read_text()
            for action in ('suspend', 'hibernate', 'poweroff', 'reboot'):
                self.assertIn(f'session-controls.py {action}', wlogout)
                self.assertNotIn(f'loginctl {action}', wlogout)
                self.assertNotIn(f'systemctl {action}', wlogout)
            self.assertTrue((mango / 'config/nvim/init.lua').is_file())
            nvim_init = self.home / '.config/nvim/init.lua'
            tmux_conf = self.home / '.config/tmux/tmux.conf'
            if run == 0:
                self.assertEqual(nvim_init.read_text(), (ROOT / 'config/nvim/init.lua').read_text())
                self.assertTrue((self.home / '.config/nvim/lua/config/options.lua').is_file())
                self.assertTrue((self.home / '.config/tmux/plugins/tpm/tpm').is_file())
                self.assertEqual(tmux_conf.read_text(), (ROOT / 'config/tmux/tmux.conf').read_text())
                nvim_init.write_text('-- personal nvim config\n')
                tmux_conf.write_text(tmux_conf.read_text() + '\n# personal tmux setting\n')
            else:
                self.assertEqual(nvim_init.read_text(), '-- personal nvim config\n')
                self.assertIn('# personal tmux setting', tmux_conf.read_text())
            self.assertIn('BEGIN VICTORIA PALETTE', tmux_conf.read_text())
            self.assertTrue((self.home / '.config/tmux/victoria-colors.conf').is_file())
            self.assertTrue((self.home / '.config/nvim/colors/victoria.lua').is_file())
            (mango / 'local/custom.conf').write_text('gap_outer_horizontal=17\n')
        self.assertEqual((mango / 'local/custom.conf').read_text(), 'gap_outer_horizontal=17\n')
        backups = list((self.home / 'state/victoria/backups').glob('install-*'))
        self.assertEqual(len(backups), 2)
        self.assertTrue(any((b / '.config/mango/config.conf').read_text().startswith('xkb_rules_layout=br') for b in backups))
        self.assertTrue(any((b / '.config/nvim/init.lua').is_file() and
                            (b / '.config/tmux/tmux.conf').is_file() for b in backups))
        notifications = json.loads((self.home / '.config/swaync/config.json').read_text())
        self.assertIn('MON TUE', notifications['widget-config']['label#calendar']['text'])
        self.assertNotIn('/home/julia', json.dumps(notifications))
        self.assertTrue((self.home / '.config/swaync/style.css').is_file())
        self.assertTrue((self.home / '.config/matugen/config.toml').is_file())
        self.assertTrue((mango / 'config/matugen/templates/waybar-colors.css').is_file())
        self.assertTrue((self.home / '.config/zsh/victoria.zsh').is_file())
        self.assertIn('BEGIN VICTORIA ZSH', (self.home / '.zshrc').read_text())
        self.assertTrue((self.home / '.config/yazi/theme.toml').is_file())
        self.assertTrue((self.home / '.config/btop/themes/victoria.theme').is_file())
        self.assertTrue((self.home / '.config/bottom/bottom.toml').is_file())
        self.assertTrue((self.home / '.config/tmux/victoria-colors.conf').is_file())
        self.assertIn('style=kvantum', (self.home / '.config/qt5ct/qt5ct.conf').read_text())
        self.assertTrue((mango / 'config/rofi/wallpaper-picker.rasi').is_file())
        self.assertTrue((mango / 'scripts/wallpaper-picker.py').is_file())
        self.assertTrue((mango / 'scripts/wallpaper-watch.py').is_file())
        self.assertIn('wallpaper-watch.py', (mango / 'autostart.sh').read_text())
        self.assertTrue((mango / 'scripts/wallpaper-cache.py').is_file())
        self.assertIn('wallpaper-cache.py', (mango / 'autostart.sh').read_text())
        launcher = (mango / 'config/rofi/theme.rasi').read_text()
        self.assertNotIn('@import', launcher)
        self.assertIn('find the zen', launcher)
        self.assertIn('@selected-normal-background', launcher)
        self.assertIn('@background-color', launcher)
        self.assertIn('background-color:               #000000;', launcher)
        self.assertIn('foreground:                     #ffffff;', launcher)
        self.assertNotIn('rofi-dark-colors.rasi', launcher)
        self.assertIn('example-personal-command &', (mango / 'local/autostart.sh').read_text())
        self.assertNotIn('victoria-controls', (mango / 'local/autostart.sh').read_text())
        self.assertTrue((mango / 'rule.conf').read_text().startswith('# personal rules'))
        rules = (mango / 'rule.conf').read_text()
        self.assertNotIn('window_rule=tags:1,app_id:discord', rules)
        self.assertIn('window_rule=tags:4,app_id:personal-app', rules)
        self.assertIn('app_id:^bluetui$', rules)
        self.assertTrue((mango / 'config/hyprlock/hyprlock.conf').is_file())
        self.assertTrue((self.home / '.config/swaync/performance-on.svg').is_file())
        self.assertTrue((self.home / '.config/wlogout/icons/lock.svg').is_file())
        self.assertFalse((self.home / 'forbidden').exists())
        self.assertFalse((mango / 'tests').exists())
        self.assertFalse((mango / '.git').exists())
        self.assertFalse((mango / 'scripts/__pycache__').exists())
        self.assertTrue((self.home / '.local/share/icons/Animated-Mew-Cursor/index.theme').is_file())
        self.assertTrue((mango / 'config/terminal_configs/img_terminal/example.png').is_file())
        self.assertTrue((mango / 'scripts/waybar-cava.sh').stat().st_mode & 0o100)

    def test_dry_run_and_diagnostic_are_read_only(self):
        before = sorted(str(p.relative_to(self.home)) for p in self.home.rglob('*'))
        for args in [('--config-only', '--dry-run'), ('--diagnose', '--dry-run'), ('--diagnose',)]:
            result = self.run_install(*args)
            self.assertIn(result.returncode, (0, 1), result.stderr)
        self.assertEqual(before, sorted(str(p.relative_to(self.home)) for p in self.home.rglob('*')))
