"""Exercise the complete setup/refresh path with a deterministic Wallust stand-in."""
import configparser
import ctypes
import ctypes.util
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="victoria's home ")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.mango = self.home / '.config/mango'
        shutil.copytree(ROOT / 'config/wallust', self.mango / 'config/wallust')
        shutil.copytree(ROOT / 'config/matugen', self.mango / 'config/matugen')
        shutil.copytree(ROOT / 'config/zsh', self.mango / 'config/zsh')
        (self.mango / 'waybar').mkdir()
        (self.mango / 'wallpaper').mkdir()
        (self.mango / 'wallpaper/wallpaper.jpg').write_bytes(b'image fixture')
        self.bin = self.home / 'bin'; self.bin.mkdir()
        self.cache = self.home / 'custom cache/wallust'
        self.env = dict(os.environ, HOME=str(self.home), PATH=f'{self.bin}:/usr/bin:/bin', XDG_CACHE_HOME=str(self.cache.parent))
        self.env.pop('WAYLAND_DISPLAY', None)
        self.env.pop('XDG_STATE_HOME', None)
        self.mock('wallust', '''#!/usr/bin/env python3
import json, os, re, sys, tomllib
from pathlib import Path
args=sys.argv
if '--version' in args:
    print('wallust ' + os.environ.get('TEST_WALLUST_VERSION', '4.1.0-alpha'))
    sys.exit(0)
assert '--skip-sequences' in args and '--no-hooks' in args
config=tomllib.loads(Path(args[args.index('--config-file')+1]).read_text())
if os.environ.get('TEST_WALLUST_VERSION', '').startswith('3.'):
    assert config['backend']=='resized' and config['palette']=='dark16' and 'style' not in config
else:
    assert config['backend']=='resized' and config['palette']=='kmeans' and config['style']=='dark'
root=Path(args[args.index('--templates-dir')+1])
colors={'background':'#111827','foreground':'#e5e7eb'}
colors.update({f'color{i}':f'#{i+80:02x}8090' for i in range(16)})
Path(os.environ['HOME'],'last-image').write_text(args[-1])
for template in config['templates'].values():
    text=(root/template['template']).read_text()
    def render(match):
        parts=match.group(1).strip().split('|')
        color=colors[parts[0].strip()]
        return color.lstrip('#') if len(parts)>1 else color
    text=re.sub(r'{{(.*?)}}',render,text)
    Path(template['target']).write_text(text)
''')

    def mock(self, name, source):
        p = self.bin / name; p.write_text(source); p.chmod(0o755)

    def mock_matugen(self):
        self.mock('matugen', '''#!/usr/bin/env python3
import json, os, re, sys, tomllib
from pathlib import Path
args=sys.argv
assert args[1]=='image'
if os.environ.get('TEST_MATUGEN_EXPECT_PNG'):
    assert args[2].endswith('.png'), args[2]
config=tomllib.loads(Path(args[args.index('--config')+1]).read_text())
assert config['config']['wallpaper']['set'] is False
if '--prefer' in args or '--source-color-index' in args:
    assert 'source_color_index' not in config['config']
colors={
 'surface':'#101418','on_surface':'#e5e7eb','surface_container_lowest':'#0b0e11',
 'error':'#ffb4ab','tertiary':'#b7c8e8','secondary':'#c3c7cf',
 'primary_container':'#2b4a6f','primary':'#a8c8ff','tertiary_container':'#3a4a63',
 'on_surface_variant':'#c3c7cf','outline':'#8d9199','error_container':'#93000a',
 'on_tertiary_container':'#d5e3ff','on_secondary_container':'#dfe2e8',
 'on_primary_container':'#d6e3ff','secondary_container':'#43474e',
 'inverse_primary':'#3a5f8f','on_primary':'#102f52','on_error':'#690005',
 'surface_container_high':'#282c31',
}
Path(os.environ['HOME'],'last-image').write_text(args[2])
with open(os.environ['HOME'] + '/matugen-runs', 'a') as stream:
    stream.write(args[2] + '\\n')
if '--type' in args:
    Path(os.environ['HOME'], 'matugen-scheme').write_text(args[args.index('--type') + 1])
if '--source-color-index' in args:
    Path(os.environ['HOME'], 'matugen-source').write_text(args[args.index('--source-color-index') + 1])
elif '--prefer' in args:
    Path(os.environ['HOME'], 'matugen-source').write_text(args[args.index('--prefer') + 1])
for template in config['templates'].values():
    text=Path(template['input_path']).read_text()
    def render(match):
        token,fmt=match.group(1),match.group(2)
        value=colors[token]
        if fmt=='hex':return value
        if fmt=='hex_stripped':return value.lstrip('#')
        raise AssertionError(fmt)
    text=re.sub(r'{{colors\\.([a-z_]+)\\.default\\.([a-z_]+)}}',render,text)
    Path(template['output_path']).write_text(text)
''')

    def run_theme(self, *args, success=True, env=None):
        r = subprocess.run([sys.executable, str(ROOT / 'scripts/theme.py'), *args], env=env or self.env, capture_output=True, text=True, timeout=45)
        if success:
            log = self.cache / 'victoria.log'
            self.assertEqual(r.returncode, 0, r.stderr + (log.read_text()[-8000:] if r.returncode and log.exists() else ''))
        else:
            self.assertNotEqual(r.returncode, 0)
        return r

    def ini(self):
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.home / '.config/waypaper/config.ini')
        return config['Settings']

    def test_fresh_install_generates_all_colors_and_zsh_loader(self):
        self.run_theme('setup')
        self.run_theme('apply', '--install')
        self.assertEqual(self.ini()['backend'], 'awww')
        self.assertIn('theme-reload.sh', self.ini()['post_command'])
        self.assertEqual(self.ini()['swww_transition_duration'], '0.3')
        self.assertTrue((self.cache / 'sequences').read_bytes().startswith(b'\x1b]4;0;'))
        zsh = (self.cache / 'victoria-zsh.zsh').read_text()
        self.assertIn('POWERLEVEL9K_DIR_FOREGROUND', zsh)
        self.assertIn("VICTORIA_ACCENT='#558090'", zsh)
        self.assertTrue((self.cache / 'victoria-generation').exists())
        self.assertIn('focus_color=0x', (self.mango / 'colors.conf').read_text())
        self.assertNotIn('{{', (self.mango / 'waybar/colors.css').read_text())
        self.assertTrue((self.home / '.config/zsh/victoria.zsh').is_file())
        self.assertTrue((self.home / '.config/zsh/p10k.zsh').is_file())
        self.assertTrue((self.home / '.config/zsh/conf.d/victoria-palette.zsh').is_file())
        self.assertIn('BEGIN VICTORIA ZSH', (self.home / '.zshrc').read_text())
        self.assertIn('style=kvantum', (self.home / '.config/qt5ct/qt5ct.conf').read_text())
        self.assertIn('style=kvantum', (self.home / '.config/qt6ct/qt6ct.conf').read_text())
        self.assertIn('[mgr]', (self.home / '.config/yazi/theme.toml').read_text())
        self.assertIn('theme[main_bg]', (self.home / '.config/btop/themes/victoria.theme').read_text())
        self.assertIn('[styles.cpu]', (self.home / '.config/bottom/bottom.toml').read_text())
        self.assertIn('BEGIN VICTORIA PALETTE', (self.home / '.config/tmux/tmux.conf').read_text())
        nvim = (self.home / '.config/nvim/colors/victoria.lua').read_text()
        self.assertIn('colors_name = "victoria"', nvim)
        self.assertIn('SnacksDashboardKey', nvim)
        self.assertIn('VictoriaArt', nvim)
        self.assertIn('VictoriaFrame', nvim)
        self.assertIn('background=111827f2', (self.mango / 'config/fuzzel.ini').read_text())
        self.assertIn('normal-background: #111827', (self.mango / 'config/rofi/colors.rasi').read_text())
        self.assertIn('@define-color background #111827', (self.home / '.config/wlogout/colors.css').read_text())
        theme = self.home / '.config/spotifast/themes/Victoria Wallust.json'
        self.assertFalse(theme.is_symlink())
        palette = json.loads(theme.read_text())
        self.assertEqual(palette['base'], 'dark')
        self.assertEqual(palette['colors']['window'], '#111827')
        self.assertEqual(palette['colors']['accent'], '#558090')
        for value in palette['colors'].values():
            self.assertRegex(value, r'^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$')

    def test_bottom_keeps_personal_settings_and_replaces_only_managed_styles(self):
        path = self.home / '.config/bottom/bottom.toml'
        path.parent.mkdir(parents=True)
        path.write_text('[flags]\nrate = 500\n\n[styles]\ntheme = "default"\n\n'
                        '[styles.cpu]\nall_entry_colour = "red"\n')
        self.run_theme('setup'); self.run_theme('apply', '--install')
        text = path.read_text()
        self.assertIn('rate = 500', text)
        self.assertIn('theme = "default"', text)
        self.assertNotIn('"red"', text)
        self.assertEqual(text.count('[styles.cpu]'), 1)
        self.assertEqual(text.count('BEGIN VICTORIA PALETTE'), 1)
        self.assertTrue((self.home / '.local/state/victoria/theme-originals/.config/bottom/bottom.toml').is_file())

    def test_existing_multimonitor_settings_and_custom_hook_are_preserved(self):
        dp = self.home / 'dp image.jpg'; dp.touch()
        hdmi = self.home / 'hdmi image.jpg'; hdmi.touch()
        path = self.home / '.config/waypaper/config.ini'; path.parent.mkdir()
        path.write_text(f'[Settings]\nbackend=swaybg\nmonitors=DP-1\n HDMI-A-1\nwallpaper={dp}\n {hdmi}\nfill=stretch\npost_command=echo custom\n')
        zshrc = self.home / '.zshrc'
        zshrc.write_text('# user prompt and PATH\n')
        self.run_theme('setup'); self.run_theme('setup')
        self.assertEqual(self.ini()['fill'], 'stretch')
        self.assertEqual(self.ini()['wallpaper'], f'{dp}\n{hdmi}')
        self.assertEqual(self.ini()['post_command'].count('theme-reload.sh'), 1)
        self.assertTrue(self.ini()['post_command'].startswith('echo custom; '))
        self.assertIn('# user prompt and PATH', zshrc.read_text())
        self.assertEqual(zshrc.read_text().count('BEGIN VICTORIA ZSH'), 1)
        self.run_theme('apply', '--install')
        self.assertEqual((self.home / 'last-image').read_text(), str(hdmi))

    def test_wallpaper_transition_default_is_fastened_but_user_choice_is_kept(self):
        path = self.home / '.config/waypaper/config.ini'; path.parent.mkdir()
        path.write_text('[Settings]\nswww_transition_duration=2\n')
        self.run_theme('setup')
        self.assertEqual(self.ini()['swww_transition_duration'], '0.3')
        path.write_text('[Settings]\nswww_transition_duration=1.5\n')
        self.run_theme('setup')
        self.assertEqual(self.ini()['swww_transition_duration'], '1.5')

    def test_zshrc_symlink_is_preserved_when_adding_the_managed_block(self):
        dotfiles = self.home / 'dotfiles'
        dotfiles.mkdir()
        target = dotfiles / 'zshrc'
        target.write_text('# personal zshrc\n')
        (self.home / '.zshrc').symlink_to(target)
        self.run_theme('setup'); self.run_theme('setup')
        self.assertTrue((self.home / '.zshrc').is_symlink())
        self.assertEqual((self.home / '.zshrc').resolve(), target)
        self.assertIn('# personal zshrc', target.read_text())
        self.assertEqual(target.read_text().count('BEGIN VICTORIA ZSH'), 1)

    def test_kitty_shell_migrates_to_zsh_only_when_zsh_is_available(self):
        path = self.home / '.config/kitty/kitty.conf'
        path.parent.mkdir(parents=True)
        path.write_text('shell fish\nfont_size 12\n')
        without_zsh = dict(self.env, PATH=str(self.bin))
        self.run_theme('setup', env=without_zsh)
        self.assertIn('shell fish', path.read_text())
        self.mock('zsh', '#!/bin/sh\nexit 0\n')
        self.run_theme('setup')
        self.assertEqual(path.read_text(), 'shell zsh\nfont_size 12\n')

    def test_selected_wallpaper_wins_and_persists_for_next_login(self):
        self.run_theme('setup')
        first = self.home / 'one.jpg'; first.touch()
        second = self.home / 'two.jpg'; second.touch()
        self.mock('awww', f'#!/bin/sh\nprintf "%s\\n" "DP-1: currently displaying: image: {first}" "HDMI-A-1: currently displaying: image: {second}"\n')
        self.run_theme('apply', str(first))
        self.assertEqual((self.home / 'last-image').read_text(), str(first))
        self.run_theme('apply', '--install')
        self.assertEqual((self.home / 'last-image').read_text(), str(first))

    def test_single_monitor_and_offline_fallback(self):
        self.run_theme('setup')
        image = self.home / 'laptop image.jpg'; image.touch()
        self.mock('awww', f'#!/bin/sh\nprintf "%s\\n" "eDP-1: currently displaying: image: {image}"\n')
        self.run_theme('apply')
        self.assertEqual((self.home / 'last-image').read_text(), str(image))
        self.mock('awww', '#!/bin/sh\nexit 1\n')
        self.run_theme('apply')
        self.assertEqual((self.home / 'last-image').read_text(), str(image))

    def test_reload_prefers_current_wallpaper_over_last_applied(self):
        self.run_theme('setup')
        first = self.home / 'first.jpg'; first.touch()
        second = self.home / 'second.jpg'; second.touch()
        self.mock('awww', f'#!/bin/sh\nprintf "%s\\n" "eDP-1: currently displaying: image: {first}"\n')
        self.run_theme('apply')
        self.assertEqual((self.home / 'last-image').read_text(), str(first))
        self.mock('awww', f'#!/bin/sh\nprintf "%s\\n" "eDP-1: currently displaying: image: {second}"\n')
        self.run_theme('apply')
        self.assertEqual((self.home / 'last-image').read_text(), str(second))

    def test_failed_or_incomplete_render_keeps_previous_palette(self):
        self.run_theme('setup'); self.run_theme('apply', '--install')
        before = (self.mango / 'waybar/colors.css').read_bytes()
        generation = (self.cache / 'victoria-generation').read_bytes()
        shutil.rmtree(self.cache / 'palettes', ignore_errors=True)
        for code in (0, 1):
            self.mock('wallust', f'#!/bin/sh\nexit {code}\n')
            self.run_theme('apply', '--install', success=False)
            self.assertEqual((self.mango / 'waybar/colors.css').read_bytes(), before)
            self.assertEqual((self.cache / 'victoria-generation').read_bytes(), generation)

    def test_install_does_not_query_active_session(self):
        self.run_theme('setup')
        self.mock('awww', '#!/bin/sh\ntouch "$HOME/unwanted-query"\n')
        self.run_theme('apply', '--install')
        self.assertFalse((self.home / 'unwanted-query').exists())

    def test_wallpaper_folder_is_seeded_and_used_without_previous_choice(self):
        self.run_theme('setup')
        folder = self.home / 'Pictures/Wallpapers'
        self.assertTrue(any(folder.iterdir()))
        self.run_theme('apply', '--install')
        self.assertEqual(Path((self.home / 'last-image').read_text()).parent, folder)

    def test_if_stale_skips_render_when_palette_matches(self):
        self.run_theme('setup'); self.run_theme('apply', '--install')
        image = (self.home / 'last-image').read_text()
        log = self.cache / 'victoria.log'
        before = log.read_bytes()
        self.run_theme('apply', '--if-stale', image)
        self.assertEqual(log.read_bytes(), before)

    def test_waypaper_xdg_state(self):
        image = self.home / 'state.jpg'; image.touch()
        path = self.home / '.config/waypaper/config.ini'; path.parent.mkdir()
        path.write_text('[Settings]\nuse_xdg_state=True\n')
        state = self.home / '.local/state/waypaper/state.ini'; state.parent.mkdir(parents=True)
        state.write_text(f'[State]\nbackend=swaybg\nmonitors=All\nwallpaper={image}\n')
        self.run_theme('setup'); self.run_theme('apply', '--install')
        self.assertEqual((self.home / 'last-image').read_text(), str(image))
        self.assertEqual(self.ini()['use_xdg_state'], 'True')
        state_config = configparser.ConfigParser()
        state_config.read(state)
        self.assertEqual(state_config['State']['backend'], 'awww')

    def test_fixed_accent_survives_wallpaper_changes_without_wallust(self):
        self.run_theme('setup')
        local = self.mango / 'local'; local.mkdir()
        (local / 'settings.json').write_text(json.dumps({'color_mode':'fixed', 'accent':'#AABBCC'}))
        self.mock('wallust', '#!/bin/sh\necho unexpected > "$HOME/unexpected-wallust"; exit 99\n')
        self.run_theme('apply', '--install')
        self.assertIn('#AABBCC', (self.mango / 'waybar/colors.css').read_text())
        image = self.home / 'new wallpaper.jpg'; image.touch()
        self.run_theme('apply', str(image))
        self.assertIn('#AABBCC', (self.mango / 'waybar/colors.css').read_text())
        self.assertFalse((self.home / 'unexpected-wallust').exists())
        palette = json.loads((self.home / '.config/spotifast/themes/Victoria Wallust.json').read_text())
        self.assertEqual(palette['colors']['accent'], '#AABBCC')

    def test_matugen_backend_renders_all_outputs(self):
        self.run_theme('setup')
        local = self.mango / 'local'; local.mkdir(exist_ok=True)
        (local / 'settings.json').write_text(json.dumps({'color_backend': 'matugen'}))
        self.mock_matugen()
        self.run_theme('apply', '--install')
        self.assertTrue((self.home / '.config/matugen/config.toml').is_file())
        self.assertTrue((self.home / '.config/matugen/templates/waybar-colors.css').is_file())
        waybar = (self.mango / 'waybar/colors.css').read_text()
        self.assertIn('@define-color background #101418;', waybar)
        self.assertIn('@define-color color5  #a8c8ff;', waybar)
        self.assertIn('focus_color=0xa8c8ffff', (self.mango / 'colors.conf').read_text())
        self.assertIn('background=101418f2', (self.mango / 'config/fuzzel.ini').read_text())
        self.assertIn('normal-background: #101418;', (self.mango / 'config/rofi/colors.rasi').read_text())
        palette = json.loads((self.cache / 'victoria-palette.json').read_text())
        self.assertEqual(palette['background'], '#101418')
        self.assertEqual(palette['color1'], '#ffb4ab')
        self.assertEqual(palette['color15'], '#e5e7eb')
        theme = json.loads((self.home / '.config/spotifast/themes/Victoria Wallust.json').read_text())
        self.assertEqual(theme['colors']['accent'], '#a8c8ff')
        self.assertIn('Backend: matugen', (self.cache / 'victoria.log').read_text())
        self.assertFalse((self.home / 'matugen-scheme').exists())
        self.assertEqual((self.home / 'matugen-source').read_text(), '0')

    def test_unsupported_image_format_is_converted_for_color_extraction(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow unavailable')
        self.run_theme('setup')
        image = self.mango / 'wallpaper/test.bmp'
        Image.new('RGB', (64, 64), (12, 34, 56)).save(image)
        self.mock_matugen()
        self.env['TEST_MATUGEN_EXPECT_PNG'] = '1'
        self.run_theme('apply', '--install', str(image))
        self.assertTrue((self.home / 'last-image').read_text().endswith('.png'))
        self.assertIn('Converted test.bmp to source.png', (self.cache / 'victoria.log').read_text())

    def test_grayscale_wallpaper_uses_the_monochrome_scheme(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow unavailable')
        self.run_theme('setup')
        self.mock_matugen()
        self.env['VICTORIA_COLOR_BACKEND'] = 'matugen'
        image = self.mango / 'wallpaper/grayscale.png'
        Image.new('RGB', (64, 64), (128, 128, 128)).save(image)
        self.run_theme('apply', '--install', str(image))
        self.assertEqual((self.home / 'matugen-scheme').read_text(), 'scheme-monochrome')
        self.assertIn('Low-saturation wallpaper; using the monochrome palette.',
                      (self.cache / 'victoria.log').read_text())

    def test_per_wallpaper_source_overrides_the_default(self):
        self.run_theme('setup')
        self.mock_matugen()
        self.env['VICTORIA_COLOR_BACKEND'] = 'matugen'
        image = self.mango / 'wallpaper/wallpaper.jpg'
        self.run_theme('apply', '--install', str(image))
        self.assertEqual((self.home / 'matugen-source').read_text(), '0')
        local = self.mango / 'local'; local.mkdir(exist_ok=True)
        (local / 'wallpaper-themes.json').write_text(
            json.dumps({'wallpaper.jpg': {'source': 'fallback'}}))
        self.run_theme('apply', str(image))
        self.assertEqual((self.home / 'matugen-source').read_text(), 'closest-to-fallback')
        self.assertEqual(len((self.home / 'matugen-runs').read_text().splitlines()), 2)
        metas = [json.loads(path.read_text()) for path in (self.cache / 'palettes').glob('*/meta.json')]
        self.assertIn('fallback', [meta.get('source') for meta in metas])

    def test_auto_prefers_matugen_and_environment_can_select_wallust(self):
        self.run_theme('setup')
        self.mock_matugen()
        self.run_theme('apply', '--install')
        self.assertIn('@define-color background #101418;', (self.mango / 'waybar/colors.css').read_text())
        self.env['VICTORIA_COLOR_BACKEND'] = 'wallust'
        self.run_theme('apply', '--install')
        self.assertIn('@define-color background #111827;', (self.mango / 'waybar/colors.css').read_text())

    def test_failure_shows_a_desktop_notification(self):
        self.run_theme('setup')
        self.mock('matugen', '#!/bin/sh\nexit 1\n')
        self.mock('notify-send', '#!/bin/sh\nprintf "%s\\n" "$@" > "$HOME/notify-args"\n')
        self.env['VICTORIA_COLOR_BACKEND'] = 'matugen'
        self.env['WAYLAND_DISPLAY'] = 'wayland-test'
        self.run_theme('apply', '--install', success=False)
        notification = (self.home / 'notify-args').read_text()
        self.assertIn('Theme colors failed', notification)
        self.assertIn('victoria.log', notification)

    def test_success_notification_is_opt_in(self):
        self.run_theme('setup')
        image = self.mango / 'wallpaper/wallpaper.jpg'
        self.run_theme('apply', '--install', str(image))
        self.mock('notify-send', '#!/bin/sh\nprintf "%s\\n" "$@" > "$HOME/notify-args"\n')
        self.env['WAYLAND_DISPLAY'] = 'wayland-test'
        self.run_theme('apply', str(image))
        self.assertFalse((self.home / 'notify-args').exists())
        (self.cache / 'victoria-notify-success').write_text('')
        self.run_theme('apply', str(image))
        notification = (self.home / 'notify-args').read_text()
        self.assertIn('Colors updated', notification)
        self.assertIn('wallpaper.jpg', notification)
        self.assertIn('Background #111827', notification)
        self.assertIn('int:transient:1', notification)
        self.assertIn('x-canonical-private-synchronous', notification)

    def test_second_apply_reuses_the_cached_palette(self):
        self.run_theme('setup')
        self.mock_matugen()
        self.env['VICTORIA_COLOR_BACKEND'] = 'matugen'
        image = self.mango / 'wallpaper/wallpaper.jpg'
        self.run_theme('apply', '--install', str(image))
        runs = (self.home / 'matugen-runs').read_text()
        self.run_theme('apply', str(image))
        self.assertEqual((self.home / 'matugen-runs').read_text(), runs)
        self.assertIn('Cache hit:', (self.cache / 'victoria.log').read_text())
        self.assertIn('@define-color background #101418;', (self.mango / 'waybar/colors.css').read_text())

    def test_changing_the_image_invalidates_its_cached_palette(self):
        self.run_theme('setup')
        self.mock_matugen()
        self.env['VICTORIA_COLOR_BACKEND'] = 'matugen'
        image = self.mango / 'wallpaper/wallpaper.jpg'
        self.run_theme('apply', '--install', str(image))
        image.write_bytes(b'image fixture changed')
        self.run_theme('apply', str(image))
        self.assertEqual(len((self.home / 'matugen-runs').read_text().splitlines()), 2)

    def test_template_change_invalidates_cached_palettes(self):
        self.run_theme('setup')
        self.mock_matugen()
        self.env['VICTORIA_COLOR_BACKEND'] = 'matugen'
        image = self.mango / 'wallpaper/wallpaper.jpg'
        self.run_theme('apply', '--install', str(image))
        template = self.home / '.config/matugen/templates/waybar-colors.css'
        template.write_text(template.read_text() + '\n/* edited */\n')
        self.run_theme('apply', str(image))
        self.assertEqual(len((self.home / 'matugen-runs').read_text().splitlines()), 2)

    def test_precompute_caches_without_touching_the_live_palette(self):
        self.run_theme('setup')
        self.mock_matugen()
        self.env['VICTORIA_COLOR_BACKEND'] = 'matugen'
        image = self.mango / 'wallpaper/wallpaper.jpg'
        result = subprocess.run(
            [sys.executable, str(ROOT / 'scripts/wallpaper-cache.py'), '--once',
             '--folder', str(self.mango / 'wallpaper')],
            env=self.env, capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.mango / 'waybar/colors.css').exists())
        self.assertTrue(list((self.cache / 'palettes').glob('*')))
        self.assertEqual(len((self.home / 'matugen-runs').read_text().splitlines()), 1)
        self.run_theme('apply', '--install', str(image))
        self.assertEqual(len((self.home / 'matugen-runs').read_text().splitlines()), 1)
        self.assertIn('Cache hit:', (self.cache / 'victoria.log').read_text())

    def test_auto_falls_back_to_wallust_when_matugen_fails(self):
        self.run_theme('setup')
        self.mock('matugen', '#!/bin/sh\nexit 1\n')
        self.run_theme('apply', '--install')
        self.assertIn('@define-color background #111827;', (self.mango / 'waybar/colors.css').read_text())
        log = (self.cache / 'victoria.log').read_text()
        self.assertIn('Matugen failed', log)
        self.assertIn('Falling back to Wallust', log)

    def test_auto_falls_back_when_matugen_output_is_invalid(self):
        self.run_theme('setup')
        self.mock('matugen', '#!/bin/sh\nexit 0\n')
        self.run_theme('apply', '--install')
        self.assertIn('@define-color background #111827;', (self.mango / 'waybar/colors.css').read_text())
        log = (self.cache / 'victoria.log').read_text()
        self.assertIn('did not render the waybar template', log)
        self.assertIn('Falling back to Wallust', log)

    def test_missing_selected_backend_keeps_previous_palette(self):
        self.run_theme('setup'); self.run_theme('apply', '--install')
        before = (self.mango / 'waybar/colors.css').read_bytes()
        generation = (self.cache / 'victoria-generation').read_bytes()
        local = self.mango / 'local'; local.mkdir(exist_ok=True)
        (local / 'settings.json').write_text(json.dumps({'color_backend': 'matugen'}))
        # Hide any system Matugen (it may be installed on the test host) while
        # keeping the mocked Wallust and an absolute Python available.
        (self.bin / 'python3').symlink_to(sys.executable)
        result = self.run_theme('apply', '--install', success=False,
                                env=dict(self.env, PATH=str(self.bin)))
        self.assertEqual((self.mango / 'waybar/colors.css').read_bytes(), before)
        self.assertEqual((self.cache / 'victoria-generation').read_bytes(), generation)
        self.assertIn('matugen is missing', result.stderr)

    def test_fixed_accent_uses_no_engine_even_when_matugen_is_selected(self):
        self.run_theme('setup')
        local = self.mango / 'local'; local.mkdir(exist_ok=True)
        (local / 'settings.json').write_text(json.dumps({'color_mode': 'fixed', 'color_backend': 'matugen', 'accent': '#AABBCC'}))
        (self.bin / 'wallust').unlink()
        self.run_theme('apply', '--install')
        self.assertIn('#AABBCC', (self.mango / 'waybar/colors.css').read_text())
        self.assertIn('Backend: fixed', (self.cache / 'victoria.log').read_text())

    def test_actual_zsh_loader_and_prompt_refresh(self):
        zsh = shutil.which('zsh')
        if not zsh:
            self.skipTest('zsh binary unavailable')
        self.run_theme('setup'); self.run_theme('apply', '--install')
        for path in (self.home / '.config/zsh/victoria.zsh',
                     self.home / '.config/zsh/p10k.zsh',
                     self.home / '.config/zsh/conf.d/victoria-palette.zsh',
                     self.cache / 'victoria-zsh.zsh'):
            subprocess.run([zsh, '-n', str(path)], check=True, capture_output=True)
        program = 'source "$1"; print -r -- $VICTORIA_ACCENT'
        result = subprocess.run([zsh, '-f', '-c', program, 'zsh', str(self.cache / 'victoria-zsh.zsh')],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('558090', result.stdout)

    def test_prompt_segment_text_contrasts_with_powerline_background(self):
        spec = importlib.util.spec_from_file_location('victoria_theme', ROOT / 'scripts/theme.py')
        theme = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(theme)
        self.run_theme('setup'); self.run_theme('apply', '--install')
        palette = json.loads((self.cache / 'victoria-palette.json').read_text())
        zsh = (self.cache / 'victoria-zsh.zsh').read_text()
        backgrounds = {
            'DIR_FOREGROUND': 'color4',
            'DIR_SHORTENED_FOREGROUND': 'color4',
            'DIR_ANCHOR_FOREGROUND': 'color4',
            'VCS_CLEAN_FOREGROUND': 'color2',
            'VCS_MODIFIED_FOREGROUND': 'color3',
            'VCS_UNTRACKED_FOREGROUND': 'color2',
            'VCS_LOADING_FOREGROUND': 'color8',
            'STATUS_OK_FOREGROUND': 'color0',
            'STATUS_ERROR_FOREGROUND': 'color0',
            'COMMAND_EXECUTION_TIME_FOREGROUND': 'color1',
            'BACKGROUND_JOBS_FOREGROUND': 'color0',
            'TIME_FOREGROUND': 'color7',
            'PROMPT_CHAR_OK_VIINS_FOREGROUND': 'color0',
            'PROMPT_CHAR_ERROR_VIINS_FOREGROUND': 'color0',
            'PROMPT_CHAR_OK_VICMD_FOREGROUND': 'color0',
            'PROMPT_CHAR_ERROR_VICMD_FOREGROUND': 'color0',
            'PROMPT_CHAR_OK_VIVIS_FOREGROUND': 'color0',
            'PROMPT_CHAR_ERROR_VIVIS_FOREGROUND': 'color0',
            'PROMPT_CHAR_OK_VIOWR_FOREGROUND': 'color0',
            'PROMPT_CHAR_ERROR_VIOWR_FOREGROUND': 'color0',
        }
        for name, slot in backgrounds.items():
            match = re.search(rf"POWERLEVEL9K_{name}='(#[0-9A-Fa-f]{{6}})'", zsh)
            self.assertIsNotNone(match, name)
            foreground, background = match.group(1), palette[slot]
            self.assertGreaterEqual(theme.contrast_ratio(background, foreground), 4.5,
                                    f'{name}: {foreground} on {background}')
        dir_match = re.search(r"POWERLEVEL9K_DIR_FOREGROUND='(#[0-9A-Fa-f]{6})'", zsh)
        self.assertNotEqual(dir_match.group(1).lower(), palette['color4'].lower())

    def test_wallust_v3_adapts_options_without_rewriting_source_config(self):
        self.env['TEST_WALLUST_VERSION'] = '3.5.1'
        self.run_theme('setup')
        config = self.home / '.config/wallust/wallust.toml'
        original = config.read_bytes()
        self.run_theme('apply', '--install')
        self.assertEqual(config.read_bytes(), original)
        self.assertTrue((self.cache / 'victoria-generation').is_file())

    def test_wallust_v3_uses_resized_backend_without_retry(self):
        self.env['TEST_WALLUST_VERSION'] = '3.5.2'
        self.run_theme('setup')
        self.run_theme('apply', '--install')
        self.assertNotIn('retrying with resized', (self.cache / 'victoria.log').read_text())
        self.assertIn('normal-background: #111827', (self.mango / 'config/rofi/colors.rasi').read_text())

    def test_wallust_retries_with_resized_backend_when_kmeans_fails(self):
        self.env['TEST_WALLUST_VERSION'] = '3.5.2'
        self.run_theme('setup')
        config = self.home / '.config/wallust/wallust.toml'
        config.write_text(config.read_text().replace('backend = "resized"', 'backend = "kmeans"'))
        original = (self.bin / 'wallust').read_text()
        real = self.bin / 'wallust-real'
        real.write_text(original)
        real.chmod(0o755)
        self.mock('wallust', f'''#!/usr/bin/env python3
import os, sys, tomllib
from pathlib import Path
args=sys.argv
if '--version' in args:
    print('wallust 3.5.2')
    sys.exit(0)
marker=Path(os.environ['HOME'])/'wallust-attempts'
attempts=int(marker.read_text()) if marker.exists() else 0
marker.write_text(str(attempts+1))
if attempts == 0:
    config=tomllib.loads(Path(args[args.index('--config-file')+1]).read_text())
    assert config['backend']=='kmeans' and config['palette']=='dark16'
    sys.exit(1)
os.execv(sys.executable, [sys.executable, {str(real)!r}, *args[1:]])
''')
        self.run_theme('apply', '--install')
        self.assertEqual((self.home / 'wallust-attempts').read_text(), '2')
        self.assertIn('retrying with resized', (self.cache / 'victoria.log').read_text())
        self.assertIn('normal-background: #111827', (self.mango / 'config/rofi/colors.rasi').read_text())

    def test_actual_matugen_templates(self):
        binary = shutil.which('matugen')
        if not binary:
            self.skipTest('matugen binary unavailable')
        import struct
        import zlib
        def chunk(kind, data):
            return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff)
        raw = b''.join(b'\x00' + bytes(channel for x in range(64) for channel in (x * 4, y * 4, ((x + y) % 64) * 4)) for y in range(64))
        png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', 64, 64, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')
        image = self.mango / 'wallpaper/test.png'; image.write_bytes(png)
        (self.bin / 'matugen').symlink_to(binary)
        self.run_theme('setup'); self.run_theme('apply', '--install', '--backend', 'matugen', str(image))
        self.assertTrue((self.cache / 'victoria-generation').is_file())
        self.assertIn('focus_color=0x', (self.mango / 'colors.conf').read_text())
        self.assertNotIn('{{', (self.mango / 'waybar/colors.css').read_text())

    def test_actual_wallust_templates(self):
        binary = shutil.which('wallust')
        if not binary:
            self.skipTest('wallust binary unavailable')
        import struct
        import zlib
        # A small PNG with varied colors, generated without extra dependencies.
        def chunk(kind, data):
            return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff)
        raw = b''.join(b'\x00' + bytes(channel for x in range(64) for channel in (x * 4, y * 4, ((x + y) % 64) * 4)) for y in range(64))
        png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', 64, 64, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')
        image = self.mango / 'wallpaper/test.png'; image.write_bytes(png)
        (self.bin / 'wallust').unlink(); (self.bin / 'wallust').symlink_to(binary)
        self.run_theme('setup'); self.run_theme('apply', '--install', str(image))
        self.assertTrue((self.cache / 'victoria-generation').is_file())
        self.assertIn('focus_color=0x', (self.mango / 'colors.conf').read_text())

    def test_css_with_native_gtk_parser(self):
        library = ctypes.util.find_library('gtk-3')
        if not library:
            self.skipTest('GTK 3 library unavailable')
        class Error(ctypes.Structure):
            _fields_ = [('domain', ctypes.c_uint), ('code', ctypes.c_int), ('message', ctypes.c_char_p)]
        gtk = ctypes.CDLL(library)
        gtk.gtk_css_provider_new.restype = ctypes.c_void_p
        gtk.gtk_css_provider_load_from_path.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.POINTER(Error))]
        gtk.gtk_css_provider_load_from_path.restype = ctypes.c_int
        self.run_theme('setup'); self.run_theme('apply', '--install')
        for path in (ROOT / 'config/waybar/style.css', self.home / '.config/gtk-3.0/gtk.css'):
            error = ctypes.POINTER(Error)()
            provider = gtk.gtk_css_provider_new()
            valid = gtk.gtk_css_provider_load_from_path(provider, str(path).encode(), ctypes.byref(error))
            self.assertTrue(valid, f'{path}: ' + (error.contents.message.decode() if error else ''))


if __name__ == '__main__':
    unittest.main(verbosity=2)
