#!/usr/bin/env python3
"""Install and refresh Victoria's wallpaper palette with Matugen or Wallust."""
import argparse
import configparser
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import time
import tomllib

HOME = Path.home()
CONFIG = HOME / '.config'
MANGO = CONFIG / 'mango'
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or HOME / '.cache') / 'wallust'
LAST_WALLPAPER = Path(os.environ.get('XDG_STATE_HOME') or HOME / '.local/state') / 'victoria/last-wallpaper'
# The user's wallpaper folder; hyprquickpaper browses it (hyprquickpaper/config.json).
WALLPAPERS = HOME / 'Pictures/Wallpapers'
PICKER_CONFIG = MANGO / 'hyprquickpaper/config.json'
IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.png', '.webp'}
BACKENDS = ('auto', 'matugen', 'wallust')
DESTINATIONS = {
    'waybar': MANGO / 'waybar/colors.css',
    'mango': MANGO / 'colors.conf',
    'terminal': CACHE / 'victoria-palette.json',
    'rofi': MANGO / 'config/rofi/colors.rasi',
    'fuzzel': MANGO / 'config/fuzzel.ini',
    'wlogout': CONFIG / 'wlogout/colors.css',
    'spotifast': CONFIG / 'spotifast/themes/Victoria Wallust.json',
}
PALETTE_NAMES = ['background', 'foreground', *[f'color{i}' for i in range(16)]]
PALETTE_CACHE = CACHE / 'palettes'
CACHE_VERSION = 3
WALLPAPER_THEMES = MANGO / 'local/wallpaper-themes.json'
SOURCE_FLAGS = {
    'dominant': ('--source-color-index', '0'),
    'saturation': ('--prefer', 'saturation'),
    'less-saturation': ('--prefer', 'less-saturation'),
    'darkness': ('--prefer', 'darkness'),
    'lightness': ('--prefer', 'lightness'),
    'value': ('--prefer', 'value'),
    'closest-to-fallback': ('--prefer', 'closest-to-fallback'),
    'fallback': ('--prefer', 'closest-to-fallback'),
}
DEFAULT_SOURCE = 'dominant'


def selected_backend(settings, requested=None):
    """Resolve the color engine; auto prefers Matugen and falls back to Wallust."""
    value = requested or os.environ.get('VICTORIA_COLOR_BACKEND') or settings.get('color_backend') or 'auto'
    value = str(value).strip().lower()
    if value not in BACKENDS:
        raise ValueError('color_backend must be auto, matugen or wallust.')
    available = lambda name: bool(wallust_binary()) if name == 'wallust' else bool(shutil.which(name))
    if value == 'auto':
        for name in ('matugen', 'wallust'):
            if available(name):
                return name, True
        raise RuntimeError('Neither matugen nor wallust is installed; install one and run scripts/theme-reload.sh again.')
    if not available(value):
        other = 'wallust' if value == 'matugen' else 'matugen'
        hint = f' {other} is available as a fallback.' if available(other) else ''
        raise RuntimeError(f'{value} is missing; install it or select another color engine.{hint}')
    return value, False


def toml_value(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return '[' + ', '.join(toml_value(item) for item in value) + ']'
    raise TypeError(f'Unsupported TOML value: {type(value).__name__}')


def toml_dump(data):
    lines = []

    def table(values, prefix=''):
        for key, value in values.items():
            if not isinstance(value, dict):
                lines.append(f'{key} = {toml_value(value)}')
        for key, value in values.items():
            if isinstance(value, dict):
                lines.append('')
                lines.append(f'[{prefix}{key}]')
                table(value, prefix + key + '.')
    table(data)
    return '\n'.join(lines).strip() + '\n'


def wallust_binary():
    """wallust from PATH, or a cargo/user install the session PATH may not include
    (Fedora has no package: the installer builds it with cargo)."""
    # The cargo build only exists when the distro's wallust was missing or too old, so it wins.
    for candidate in (HOME / '.local/bin/wallust', HOME / '.cargo/bin/wallust', shutil.which('wallust')):
        if candidate and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def wallust_render_config(config):
    """Adapt the bundled v4 extraction options for stable Wallust v3."""
    version = subprocess.run([wallust_binary() or 'wallust', '--version'], capture_output=True, text=True,
                             check=True, timeout=5).stdout
    match = re.search(r'wallust\s+(\d+)\.', version)
    if not match:
        raise RuntimeError('Could not determine the installed Wallust version.')
    config = dict(config)
    if int(match[1]) == 3 and 'style' in config:
        # v4 splits the extractor (backend) from the palette/style. v3 keeps
        # backend as-is and uses dark16/light16 palette names. Do not turn the
        # v4 kmeans palette into the kmeans backend: that backend is much
        # slower and fails with "Not enough colors!" on many wallpapers.
        style = str(config.pop('style'))
        # The eight-color variants fail with "Not enough colors!" on some
        # wallpapers (Wallust 3.5.x). The 16-color variants always fill the
        # color0-color15 variables used by the templates.
        if not style.endswith('16'):
            style += '16'
        config['palette'] = style
    return config


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, name = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text)
        os.chmod(name, mode)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def notify_error(message):
    """Show a failure without replacing the working palette."""
    if not os.environ.get('WAYLAND_DISPLAY') or not shutil.which('notify-send'):
        return
    try:
        subprocess.run(
            ['notify-send', '-a', 'Victoria', '-u', 'critical', 'Theme colors failed',
             f'{message}\nPrevious colors kept. Details: {CACHE / "victoria.log"}'],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        pass


def cache_signature():
    """Fingerprint the renderer and templates so stale palettes are never reused."""
    digest = hashlib.sha256()
    digest.update(f'v{CACHE_VERSION}\n'.encode())
    paths = [Path(__file__).resolve(), CONFIG / 'matugen/config.toml', CONFIG / 'wallust/wallust.toml']
    for folder in (CONFIG / 'matugen/templates', CONFIG / 'wallust/templates'):
        if folder.is_dir():
            paths.extend(sorted(path for path in folder.iterdir() if path.is_file()))
    for path in paths:
        digest.update(str(path).encode())
        try:
            digest.update(path.read_bytes())
        except OSError:
            digest.update(b'<missing>')
    return digest.hexdigest()[:20]


def wallpaper_source(image):
    """Return the effective Matugen source preference for a wallpaper."""
    try:
        themes = json.loads(WALLPAPER_THEMES.read_text())
    except (OSError, ValueError):
        return DEFAULT_SOURCE
    if not isinstance(themes, dict):
        return DEFAULT_SOURCE
    path = Path(image).expanduser().resolve()
    entry = themes.get(path.name)
    if entry is None:
        entry = themes.get(str(path))
    if isinstance(entry, str):
        source = entry
    elif isinstance(entry, dict):
        source = entry.get('source')
    else:
        return DEFAULT_SOURCE
    return source if source in SOURCE_FLAGS else DEFAULT_SOURCE


def palette_key(image, engine, signature=None, source=None):
    path = Path(image).expanduser().resolve()
    stat = path.stat()
    material = f'{signature or cache_signature()}:{engine}:{source or ""}:{path}:{stat.st_mtime_ns}:{stat.st_size}'
    return hashlib.sha256(material.encode()).hexdigest()[:24]


def palette_cache(image, engine, signature=None, source=None):
    return PALETTE_CACHE / palette_key(image, engine, signature, source)


def load_palette_cache(entry):
    """Return (engine, colors) for a complete cache entry, or None."""
    try:
        meta = json.loads((entry / 'meta.json').read_text())
        if meta.get('version') != CACHE_VERSION or meta.get('engine') not in ('matugen', 'wallust'):
            return None
        colors = json.loads((entry / 'terminal').read_text())
        if any(not re.fullmatch(r'#[0-9A-Fa-f]{6}', colors.get(name, '')) for name in PALETTE_NAMES):
            return None
        for name in DESTINATIONS:
            if not (entry / name).is_file() or not (entry / name).stat().st_size:
                return None
        return meta['engine'], colors
    except (OSError, ValueError, TypeError):
        return None


def store_palette_cache(entry, staging, engine, image, source=None):
    """Publish a validated render atomically so readers never see a partial entry."""
    if entry.exists():
        if entry.is_dir() and load_palette_cache(entry):
            return
        if entry.is_dir():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            entry.unlink(missing_ok=True)
    entry.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix='.palette-', dir=entry.parent))
    try:
        for name in DESTINATIONS:
            shutil.copyfile(staging / name, temporary / name)
        meta = {'version': CACHE_VERSION, 'engine': engine, 'source': source,
                'wallpaper': str(Path(image).expanduser().resolve()), 'created': int(time.time())}
        atomic_write(temporary / 'meta.json', json.dumps(meta, sort_keys=True) + '\n')
        try:
            os.rename(temporary, entry)
        except OSError:
            pass
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def validate_zsh(text):
    """Reject a generated shell fragment before it can break the next prompt."""
    binary = shutil.which('zsh')
    if not binary:
        return
    fd, name = tempfile.mkstemp(suffix='.zsh')
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text)
        subprocess.run([binary, '-n', name], check=True, capture_output=True, timeout=10)
    finally:
        os.unlink(name)


def read_ini(path, section="Settings"):
    config = configparser.ConfigParser(interpolation=None, strict=False)
    if path.exists():
        with path.open() as stream:
            config.read_file(stream)
    if not config.has_section(section):
        config.add_section(section)
    return config


def expand_image(value):
    path = Path(os.path.expanduser(value.strip()))
    return path if path.is_file() else None


def ensure_wallpaper_folder():
    """Create ~/Pictures/Wallpapers and seed it with the bundled wallpapers once."""
    WALLPAPERS.mkdir(parents=True, exist_ok=True)
    if not any(p.suffix.lower() in IMAGE_SUFFIXES for p in WALLPAPERS.iterdir()):
        for image in sorted((MANGO / 'wallpaper').glob('*')):
            if image.suffix.lower() in IMAGE_SUFFIXES:
                shutil.copy2(image, WALLPAPERS / image.name)
    return WALLPAPERS


def ensure_fastfetch_folder():
    """~/Pictures/Fastfetch holds the terminal logo images (scripts/fastfetch.sh)."""
    folder = HOME / 'Pictures/Fastfetch'
    folder.mkdir(parents=True, exist_ok=True)
    example = MANGO / 'config/terminal_configs/img_terminal/example.png'
    if example.is_file() and not any(p.suffix.lower() in IMAGE_SUFFIXES | {'.gif'} for p in folder.iterdir()):
        shutil.copy2(example, folder / 'victoria-example.png')
    return folder


def saved_wallpaper():
    """Last applied wallpaper, then an older Waypaper choice, then ~/Pictures/Wallpapers,
    then the bundled wallpapers."""
    if LAST_WALLPAPER.is_file() and (path := expand_image(LAST_WALLPAPER.read_text())):
        return path
    if path := waypaper_wallpaper():
        return path
    folders = (WALLPAPERS, MANGO / 'wallpaper')
    fallback = MANGO / 'wallpaper/wallpaper.jpg'
    for folder in folders:
        images = [p for p in sorted(folder.glob('*')) if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES] if folder.is_dir() else []
        if folder != WALLPAPERS and fallback in images:
            return fallback
        if images:
            return images[0]
    raise RuntimeError('No readable wallpaper in ~/Pictures/Wallpapers, Waypaper or the bundled wallpaper directory.')


def waypaper_wallpaper():
    """Selection saved by Waypaper (used before hyprquickpaper), preferring the color monitor."""
    ini = read_ini(CONFIG / 'waypaper/config.ini')
    settings = ini['Settings']
    if settings.getboolean('use_xdg_state', fallback=False):
        state = Path(os.environ.get('XDG_STATE_HOME') or HOME / '.local/state')
        settings = read_ini(state / 'waypaper/state.ini', 'State')['State']
    images = settings.get('wallpaper', '').splitlines()
    monitors = settings.get('monitors', '').splitlines()
    preferred = os.environ.get('VICTORIA_COLOR_MONITOR', 'HDMI-A-1')
    for monitor, image in zip(monitors, images):
        if monitor.strip() == preferred and (path := expand_image(image)):
            return path
    for image in images:
        if path := expand_image(image):
            return path
    return None


def active_wallpaper():
    if not shutil.which('awww'):
        return None
    try:
        result = subprocess.run(['awww', 'query'], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    preferred = os.environ.get('VICTORIA_COLOR_MONITOR', 'HDMI-A-1')
    found = []
    for line in result.stdout.splitlines():
        if 'currently displaying: image: ' not in line:
            continue
        image = line.split('currently displaying: image: ', 1)[1]
        path = expand_image(image)
        if path:
            if line.lstrip(': ').split(':', 1)[0] == preferred:
                return path
            found.append(path)
    return found[0] if found else None


ZSH_BEGIN = '# BEGIN VICTORIA ZSH'
ZSH_END = '# END VICTORIA ZSH'


def seed_app_config(name):
    """Seed bundled terminal app defaults without replacing personal configs."""
    source = MANGO / 'config' / name
    destination = CONFIG / name
    if not source.is_dir() or destination.is_symlink() or (destination.exists() and not destination.is_dir()):
        return
    if name == 'nvim':
        if (destination / 'init.lua').is_file():
            return
    elif name == 'tmux':
        # Keep a legacy ~/.tmux.conf authoritative, as the palette hook does.
        if (destination / 'tmux.conf').is_file() or (HOME / '.tmux.conf').is_file():
            return
    else:
        return
    for path in sorted(source.rglob('*')):
        relative = path.relative_to(source)
        if any(part in ('.git', '__pycache__') for part in relative.parts):
            continue
        target = destination / relative
        if path.is_dir() and not path.is_symlink():
            target.mkdir(parents=True, exist_ok=True)
            continue
        if target.exists() or target.is_symlink():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            target.symlink_to(os.readlink(path))
        else:
            shutil.copy2(path, target)


def manage_zsh():
    """Deploy the managed Zsh/P10k files and preserve an existing ~/.zshrc."""
    source = MANGO / 'config/zsh'
    for relative, destination in (
        ('zshrc', CONFIG / 'zsh/victoria.zsh'),
        ('p10k.zsh', CONFIG / 'zsh/p10k.zsh'),
        ('conf.d/victoria-palette.zsh', CONFIG / 'zsh/conf.d/victoria-palette.zsh'),
    ):
        path = source / relative
        if path.is_file():
            text = path.read_text()
            validate_zsh(text)
            atomic_write(destination, text)
    managed = CONFIG / 'zsh/victoria.zsh'
    if not managed.is_file():
        return
    rc = HOME / '.zshrc'
    # Edit the real file when ~/.zshrc is a dotfiles symlink, rather than
    # replacing the link with a regular file.
    if rc.is_symlink():
        rc = rc.resolve()
    block = (f'{ZSH_BEGIN}\n# Managed by victoria-mangowm-dotfiles.\n'
             'source "$HOME/.config/zsh/victoria.zsh"\n' + ZSH_END + '\n')
    text = rc.read_text() if rc.is_file() else ''
    pattern = re.compile(re.escape(ZSH_BEGIN) + r'.*?' + re.escape(ZSH_END) + r'\n?', re.S)
    if pattern.search(text):
        text = pattern.sub(block, text)
    else:
        text = text.rstrip() + ('\n\n' if text.strip() else '') + block
    atomic_write(rc, text)


def configure_qtct(name):
    """Point qt5ct/qt6ct at Kvantum without a competing custom palette."""
    path = CONFIG / name / (name + '.conf')
    ini = read_ini(path, 'Appearance')
    ini['Appearance']['style'] = 'kvantum'
    ini['Appearance']['custom_palette'] = 'false'
    stream = io.StringIO()
    ini.write(stream, space_around_delimiters=False)
    atomic_write(path, stream.getvalue())


def setup():
    """Called after install.sh has backed up user configuration."""
    source = MANGO / 'config/wallust'
    target = CONFIG / 'wallust'
    (target / 'templates').mkdir(parents=True, exist_ok=True)
    for template in (source / 'templates').iterdir():
        if template.is_file():
            shutil.copy2(template, target / 'templates' / template.name)
    notifications = MANGO / 'config/swaync'
    if notifications.is_dir():
        for name in ('config.json', 'style.css', 'performance-label.svg', 'performance-on.svg', 'performance-off.svg'):
            atomic_write(CONFIG / 'swaync' / name, (notifications / name).read_text())
        subprocess.run([sys.executable, str(MANGO / 'scripts/notification-calendar.py'), 'prepare'], check=True)
    # TOML targets point at the actual cache location, including custom XDG paths.
    config = (source / 'wallust.toml').read_text()
    config = config.replace("'~/.cache/wallust/victoria-palette.json'", json.dumps(str(CACHE / 'victoria-palette.json')))
    atomic_write(target / 'wallust.toml', config)
    source = MANGO / 'config/matugen'
    target = CONFIG / 'matugen'
    (target / 'templates').mkdir(parents=True, exist_ok=True)
    for template in (source / 'templates').iterdir():
        if template.is_file():
            shutil.copy2(template, target / 'templates' / template.name)
    config = (source / 'config.toml').read_text()
    config = config.replace('"~/.cache/wallust/victoria-palette.json"', json.dumps(str(CACHE / 'victoria-palette.json')))
    atomic_write(target / 'config.toml', config)
    ensure_wallpaper_folder()
    ensure_fastfetch_folder()
    # Every managed fish snippet: palette sequences and the fastfetch wrapper.
    for snippet in sorted((MANGO / 'config/fish/conf.d').glob('victoria-*.fish')):
        atomic_write(CONFIG / 'fish/conf.d' / snippet.name, snippet.read_text())
    manage_zsh()
    for name in ('nvim', 'tmux'):
        seed_app_config(name)
    # Config-only installs preserve an existing kitty.conf. Move its explicit
    # Fish shell to Zsh once Zsh is available, rather than leaving kitty on the
    # removed shell after the login shell changes.
    kitty_config = CONFIG / 'kitty/kitty.conf'
    if shutil.which('zsh') and kitty_config.is_file():
        text = kitty_config.read_text()
        migrated = re.sub(r'(?m)^shell\s+fish\s*$', 'shell zsh', text)
        if migrated != text:
            atomic_write(kitty_config, migrated)
    for name in ('qt5ct', 'qt6ct'):
        configure_qtct(name)
    yazi = MANGO / 'config/yazi/yazi.toml'
    if yazi.is_file() and not (CONFIG / 'yazi/yazi.toml').exists():
        atomic_write(CONFIG / 'yazi/yazi.toml', yazi.read_text())
    # Select before rewriting Waypaper, so multi-monitor choices are preserved.
    image = saved_wallpaper()
    path = CONFIG / 'waypaper/config.ini'
    ini = read_ini(path)
    settings = ini['Settings']
    hook = 'bash ' + shlex.quote(str(MANGO / 'scripts/theme-reload.sh')) + ' $wallpaper'
    previous = settings.get('post_command', '').strip().replace('wallust-reload.sh', 'theme-reload.sh')
    # Preserve an unrelated user's hook, but do not duplicate our own on reruns.
    if previous and 'theme-reload.sh' not in previous:
        hook = previous + '; ' + hook
    elif previous:
        hook = previous
    settings['backend'] = 'awww'
    settings['post_command'] = hook
    settings.setdefault('folder', str(MANGO / 'wallpaper'))
    settings.setdefault('fill', 'fill')
    # Waypaper's default two-second crossfade makes every change feel slow.
    # Keep an explicit user choice, but replace the untouched default.
    if settings.get('swww_transition_duration', '').strip() in ('', '2', '2.0'):
        settings['swww_transition_duration'] = '0.3'
    # Existing multi-monitor and state-file selections stay intact.
    if not settings.get('wallpaper', '').strip() and not settings.getboolean('use_xdg_state', fallback=False):
        settings['wallpaper'] = str(image)
        settings['monitors'] = 'All'
    stream = io.StringIO()
    ini.write(stream)
    atomic_write(path, stream.getvalue())
    if settings.getboolean('use_xdg_state', fallback=False):
        state_path = Path(os.environ.get('XDG_STATE_HOME') or HOME / '.local/state') / 'waypaper/state.ini'
        state = read_ini(state_path, 'State')
        state['State']['backend'] = 'awww'
        if not state['State'].get('wallpaper', '').strip():
            state['State']['wallpaper'] = str(image)
            state['State']['monitors'] = 'All'
        stream = io.StringIO()
        state.write(stream)
        atomic_write(state_path, stream.getvalue())
    controls = MANGO / 'scripts/install-controls.py'
    if controls.is_file():
        subprocess.run([sys.executable, str(controls)], check=True)
    return image


def relative_luminance(color):
    """Return the WCAG relative luminance of a #rrggbb color."""
    def linear(channel):
        channel /= 255
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
    return (0.2126 * linear(int(color[1:3], 16)) +
            0.7152 * linear(int(color[3:5], 16)) +
            0.0722 * linear(int(color[5:7], 16)))


def contrast_ratio(background, foreground):
    """Return the WCAG contrast ratio between two #rrggbb colors."""
    high, low = sorted((relative_luminance(background), relative_luminance(foreground)),
                       reverse=True)
    return (high + 0.05) / (low + 0.05)


def contrast_foreground(background, dark, light):
    """Pick the text color with the higher WCAG contrast against background."""
    return dark if contrast_ratio(background, dark) >= contrast_ratio(background, light) else light


def readable_text(background, colors, *preferred):
    """Pick a readable text color, preferring the given palette slots in order."""
    for key in preferred:
        if contrast_ratio(background, colors[key]) >= 4.5:
            return colors[key]
    neutral = contrast_foreground(background, colors['background'], colors['foreground'])
    if contrast_ratio(background, neutral) >= 4.5:
        return neutral
    return '#000000' if contrast_ratio(background, '#000000') >= contrast_ratio(
        background, '#ffffff') else '#ffffff'


def terminal_colors():
    colors = json.loads((CACHE / 'victoria-palette.json').read_text())
    for name in PALETTE_NAMES:
        if not re.fullmatch(r'#[0-9A-Fa-f]{6}', colors.get(name, '')):
            raise RuntimeError(f'Invalid palette color: {name}')
    sequence = ''.join(f'\033]4;{i};{colors[f"color{i}"]}\033\\' for i in range(16))
    sequence += ''.join(f'\033]{code};{colors[name]}\033\\' for code, name in ((10, 'foreground'), (11, 'background'), (12, 'color5')))
    atomic_write(CACHE / 'sequences', sequence)
    accent, muted = colors['color5'], colors['color8']
    # Powerlevel10k paints fixed ANSI slots behind each segment: dir uses 4,
    # VCS states use 2/3/8, execution time uses 1 and the clock uses 7. Text
    # drawn in the same slot as the background disappears, so every segment
    # gets a WCAG-readable foreground instead of a raw palette slot.
    prompt_colors = dict(colors)
    prompt_colors['dir'] = readable_text(colors['color4'], colors)
    prompt_colors['dir_short'] = readable_text(colors['color4'], colors, 'color8', 'color7')
    prompt_colors['dir_anchor'] = readable_text(colors['color4'], colors, 'color5', 'color7')
    prompt_colors['vcs_clean'] = readable_text(colors['color2'], colors)
    prompt_colors['vcs_modified'] = readable_text(colors['color3'], colors)
    prompt_colors['vcs_loading'] = readable_text(colors['color8'], colors)
    prompt_colors['status_ok'] = readable_text(colors['color0'], colors, 'color2', 'color7')
    prompt_colors['status_error'] = readable_text(colors['color0'], colors, 'color1', 'color7')
    prompt_colors['execution_time'] = readable_text(colors['color1'], colors, 'color3', 'color7')
    prompt_colors['background_jobs'] = readable_text(colors['color0'], colors, 'color6', 'color7')
    prompt_colors['time'] = readable_text(colors['color7'], colors)
    prompt_colors['prompt_ok'] = readable_text(colors['color0'], colors, 'color2', 'color7')
    prompt_colors['prompt_error'] = readable_text(colors['color0'], colors, 'color1', 'color7')
    prompt_colors['prompt_vicmd'] = readable_text(colors['color0'], colors, 'color4', 'color7')
    prompt_colors['prompt_vis'] = readable_text(colors['color0'], colors, 'color6', 'color7')
    prompt_colors['prompt_owr'] = readable_text(colors['color0'], colors, 'color3', 'color7')
    zsh = '# Generated by the Victoria theme engine; do not edit.\n'
    for name, key in (('BACKGROUND', 'background'), ('FOREGROUND', 'foreground'), ('ACCENT', 'color5')):
        zsh += f"export VICTORIA_{name}='{colors[key]}'\n"
    zsh += 'if (( $+ZSH_HIGHLIGHT_STYLES )); then\n'
    for key, value in (
        ('command', accent), ('builtin', accent), ('alias', accent), ('function', accent),
        ('path', colors['color4']), ('string', colors['color2']), ('comment', muted),
        ('unknown-token', colors['color1']), ('reserved-word', colors['color5']),
        ('assign', colors['color6']), ('redirection', colors['color6']),
        ('arg', colors['foreground']), ('default', colors['foreground']),
    ):
        zsh += f"  ZSH_HIGHLIGHT_STYLES[{key}]='fg={value}'\n"
    zsh += 'fi\n'
    for name, key in (
        ('DIR_FOREGROUND', 'dir'), ('DIR_SHORTENED_FOREGROUND', 'dir_short'),
        ('DIR_ANCHOR_FOREGROUND', 'dir_anchor'), ('VCS_CLEAN_FOREGROUND', 'vcs_clean'),
        ('VCS_MODIFIED_FOREGROUND', 'vcs_modified'), ('VCS_UNTRACKED_FOREGROUND', 'vcs_clean'),
        ('VCS_LOADING_FOREGROUND', 'vcs_loading'), ('STATUS_OK_FOREGROUND', 'status_ok'),
        ('STATUS_ERROR_FOREGROUND', 'status_error'),
        ('COMMAND_EXECUTION_TIME_FOREGROUND', 'execution_time'),
        ('BACKGROUND_JOBS_FOREGROUND', 'background_jobs'), ('TIME_FOREGROUND', 'time'),
        ('PROMPT_CHAR_OK_VIINS_FOREGROUND', 'prompt_ok'),
        ('PROMPT_CHAR_ERROR_VIINS_FOREGROUND', 'prompt_error'),
        ('PROMPT_CHAR_OK_VICMD_FOREGROUND', 'prompt_vicmd'),
        ('PROMPT_CHAR_ERROR_VICMD_FOREGROUND', 'prompt_error'),
        ('PROMPT_CHAR_OK_VIVIS_FOREGROUND', 'prompt_vis'),
        ('PROMPT_CHAR_ERROR_VIVIS_FOREGROUND', 'prompt_error'),
        ('PROMPT_CHAR_OK_VIOWR_FOREGROUND', 'prompt_owr'),
        ('PROMPT_CHAR_ERROR_VIOWR_FOREGROUND', 'prompt_error'),
    ):
        zsh += f"POWERLEVEL9K_{name}='{prompt_colors[key]}'\n"
    validate_zsh(zsh)
    atomic_write(CACHE / 'victoria-zsh.zsh', zsh)
    # Fish keeps its own loader and prompt; only the palette variables are replaced.
    mapping = {
        'fish_color_normal': 'foreground', 'fish_color_command': 'color5',
        'fish_color_keyword': 'color5', 'fish_color_quote': 'color2',
        'fish_color_redirection': 'color6', 'fish_color_end': 'color6',
        'fish_color_error': 'color1', 'fish_color_param': 'foreground',
        'fish_color_comment': 'color8', 'fish_color_autosuggestion': 'color8',
        'fish_color_operator': 'color4', 'fish_color_escape': 'color6',
        'fish_color_cwd': 'color5', 'fish_color_user': 'color4',
        'fish_color_host': 'color6', 'fish_color_status': 'color1',
        'fish_pager_color_prefix': 'color5', 'fish_pager_color_completion': 'foreground',
        'fish_pager_color_description': 'color7', 'fish_pager_color_progress': 'color6',
    }
    fish = '# Generated by Victoria Wallust; do not edit.\n'
    fish += ''.join(f'set -g {name} {colors[color][1:]}\n' for name, color in mapping.items())
    fish += f'set -g fish_color_search_match --background={colors["color8"][1:]} {colors["foreground"][1:]}\n'
    atomic_write(CACHE / 'victoria-colors.fish', fish)
    # Publish last: open Fish/Zsh sessions load the complete generation at next prompt.
    atomic_write(CACHE / 'victoria-generation', str(time.time_ns()) + '\n')


def fixed_palette(settings):
    accent = settings.get('accent', '#B9413E')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', accent):
        raise ValueError('Invalid fixed accent color.')
    colors = dict(background='#141218', foreground='#EEEAF2')
    base = ['#201D25', '#E58181', '#A6C98D', '#E5C890', '#9EB6E8', accent, '#92C7C5', '#D6D1DD',
            '#726B7D', '#F29A9A', '#B7DB9C', '#F0D5A1', '#B3C7F2', accent, '#A8DBD8', '#EEEAF2']
    colors.update({f'color{i}': value for i, value in enumerate(base)})
    return colors


def render_fixed(template, colors):
    def render(match):
        name, _, transform = match[1].strip().partition('|')
        value = colors[name.strip()]
        return value.lstrip('#') if transform.strip() == 'strip' else value
    return re.sub(r'{{(.*?)}}', render, template)


def color_source(selected, staging):
    """Return a format the color engines can decode, converting via Pillow if needed."""
    try:
        from PIL import Image
    except ImportError:
        return selected
    try:
        with Image.open(selected) as image:
            if image.format in ('JPEG', 'PNG', 'WEBP'):
                return selected
            target = staging / 'source.png'
            image.convert('RGB').save(target, 'PNG')
            return target
    except (OSError, ValueError):
        return selected


def is_grayscale(image):
    """True when an image has essentially no color to seed a palette from."""
    try:
        from PIL import Image
    except ImportError:
        return False
    try:
        with Image.open(image) as source:
            source = source.convert('RGB')
            source.thumbnail((160, 160))
            histogram = source.convert('HSV').getchannel('S').histogram()
    except (OSError, ValueError):
        return False
    total = sum(histogram)
    if not total:
        return False
    mean = sum(value * count for value, count in enumerate(histogram)) / total
    target = total * 0.95
    seen = 0
    for value, count in enumerate(histogram):
        seen += count
        if seen >= target:
            p95 = value
            break
    else:
        p95 = 255
    # A small colored subject on a mostly gray image keeps its color; a true
    # black-and-white wallpaper (including mild JPEG chroma noise) goes neutral.
    return mean < 10 and p95 < 35


def render_wallust(selected, staging, log):
    """Render the Wallust fallback into staging with explicit output paths."""
    config = tomllib.loads((CONFIG / 'wallust/wallust.toml').read_text())
    config = wallust_render_config(config)
    # Wallust 3's kmeans backend can still fail on low-variety images. Retry
    # with the resized backend before giving up, so a valid wallpaper never
    # leaves the desktop on an older palette.
    candidates = [config]
    if config.get('backend') == 'kmeans':
        candidates.append(dict(config, backend='resized'))
    for index, candidate in enumerate(candidates):
        staged_config = ''.join(f'{key} = {json.dumps(value)}\n' for key, value in candidate.items() if not isinstance(value, dict))
        staged_config += '\n[templates]\n'
        for name in DESTINATIONS:
            template = candidate['templates'][name]['template']
            staged_config += f'{name} = {{ template = {json.dumps(template)}, target = {json.dumps(str(staging / name))} }}\n'
        (staging / 'wallust.toml').write_text(staged_config)
        # Skip Wallust's global PTY writes: Zsh applies cached OSC sequences itself.
        # Explicit paths avoid an unrelated XDG_CONFIG_HOME selecting another config.
        command = [wallust_binary() or 'wallust', '--skip-sequences', '--no-hooks', '--config-file', str(staging / 'wallust.toml'),
                   '--templates-dir', str(CONFIG / 'wallust/templates'), 'run', str(selected)]
        result = subprocess.run(command, stdout=log, stderr=log, check=False)
        if result.returncode == 0:
            return
        if index + 1 < len(candidates):
            log.write(f'Wallust failed with the {candidate["backend"]} backend; retrying with resized.\n')
            log.flush()
            for path in staging.iterdir():
                if path.name != 'wallust.toml':
                    path.unlink()
    raise RuntimeError(f'Wallust could not generate a palette from {selected.name}.')


def render_matugen(selected, staging, log, scheme=None, source=None):
    """Render Matugen templates into staging so failures never touch the session."""
    path = CONFIG / 'matugen/config.toml'
    if not path.is_file():
        raise RuntimeError('Matugen configuration is missing; run install.sh --config-only again.')
    config = tomllib.loads(path.read_text())
    templates = config.get('templates', {})
    staged = {'config': dict(config.get('config', {}))}
    # A config-level source index overrides CLI preferences, so drop it when
    # theme.py supplies an explicit per-wallpaper source.
    if source:
        staged['config'].pop('source_color_index', None)
    staged['config']['wallpaper'] = dict(staged['config'].get('wallpaper', {}), set=False)
    staged_templates = {}
    for name in DESTINATIONS:
        if name not in templates:
            raise RuntimeError(f'Matugen configuration has no {name} template.')
        entry = dict(templates[name])
        if 'input_path' not in entry:
            raise RuntimeError(f'Matugen template {name} has no input_path.')
        input_path = Path(os.path.expanduser(str(entry['input_path'])))
        if not input_path.is_absolute():
            input_path = (path.parent / input_path).resolve()
        if not input_path.is_file():
            raise RuntimeError(f'Matugen template is missing: {input_path}')
        entry['input_path'] = str(input_path)
        entry['output_path'] = str(staging / name)
        staged_templates[name] = entry
    staged['templates'] = staged_templates
    (staging / 'config.toml').write_text(toml_dump(staged))
    command = ['matugen', 'image', str(selected), '--config', str(staging / 'config.toml'), '--mode', 'dark']
    if scheme:
        command += ['--type', scheme]
    command += SOURCE_FLAGS.get(source, ())
    subprocess.run(command, stdout=log, stderr=log, check=True)


def validate_render(staging, engine):
    for name in DESTINATIONS:
        path = staging / name
        if not path.is_file() or not path.stat().st_size:
            raise RuntimeError(f'{engine} did not render the {name} template')
        text = path.read_text()
        if '{{' in text or '}}' in text:
            raise RuntimeError(f'{engine} left template tokens in {name}')
    colors = json.loads((staging / 'terminal').read_text())
    for name in PALETTE_NAMES:
        if not re.fullmatch(r'#[0-9A-Fa-f]{6}', colors.get(name, '')):
            raise RuntimeError(f'Invalid rendered color: {name}')
    return colors


def render_palette(selected, engine, automatic, staging, log, source=None):
    """Render into staging, falling back to Wallust when auto selected Matugen."""
    if source is None:
        source = wallpaper_source(selected)
    image = color_source(selected, staging)
    if image != selected:
        log.write(f'Converted {selected.name} to {image.name} for color extraction.\n'); log.flush()
    scheme = None
    if engine == 'matugen' and is_grayscale(image):
        scheme = 'scheme-monochrome'
        log.write('Low-saturation wallpaper; using the monochrome palette.\n'); log.flush()
    try:
        if engine == 'matugen':
            render_matugen(image, staging, log, scheme, source)
        else:
            render_wallust(image, staging, log)
        colors = validate_render(staging, engine)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        if not automatic or engine != 'matugen' or not shutil.which('wallust'):
            raise
        log.write(f'Matugen failed: {error}\nFalling back to Wallust.\n'); log.flush()
        for path in staging.iterdir():
            if path == image:
                continue
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        engine = 'wallust'
        render_wallust(image, staging, log)
        colors = validate_render(staging, 'Wallust')
    return engine, colors


def picker_accent(colors):
    """Tint hyprquickpaper's selection border with the same accent the bar uses."""
    if not PICKER_CONFIG.is_file():
        return
    # The bar and picker share the same primary accent (palette.color5).
    accent = colors['color5']
    try:
        config = json.loads(PICKER_CONFIG.read_text())
    except ValueError:
        return
    if config.get('border_color') != accent:
        config['border_color'] = accent
        atomic_write(PICKER_CONFIG, json.dumps(config, indent=2) + '\n')


def apply(image=None, install=False, backend=None, if_stale=False):
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / 'victoria.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        last = expand_image(LAST_WALLPAPER.read_text()) if LAST_WALLPAPER.is_file() else None
        if image:
            selected = expand_image(image)
        elif install:
            selected = last or saved_wallpaper()
        else:
            # Super+A and the Waypaper hook should follow what is actually
            # displayed, not a stale earlier wallpaper.
            selected = active_wallpaper() or last or saved_wallpaper()
        if selected is None:
            raise RuntimeError('The selected wallpaper does not exist.')
        # The wallpaper watcher may race Waypaper's hook. Check again under the
        # lock so only one of them renders the new palette.
        if if_stale and last is not None and last.resolve() == selected.resolve():
            print(f'Palette already matches {selected.name}')
            return
        settings_path = MANGO / 'local/settings.json'
        settings = json.loads(settings_path.read_text()) if settings_path.exists() else {}
        fixed = settings.get('color_mode') == 'fixed'
        engine, automatic = (None, False) if fixed else selected_backend(settings, backend)
        source = wallpaper_source(selected)
        cache_entry, cached = None, None
        if not fixed:
            cache_entry = palette_cache(selected, engine, source=source)
            cached = load_palette_cache(cache_entry)
        # Render into staging: an invalid/missing template must not replace the
        # working desktop palette or publish a new Zsh generation.
        with tempfile.TemporaryDirectory(prefix='victoria-render-', dir=CACHE) as folder:
            staging = Path(folder)
            with (CACHE / 'victoria.log').open('a') as log:
                log.write(f'\nBackend: {engine or "fixed"}\nWallpaper: {selected}\n'); log.flush()
                if cached:
                    engine, colors = cached
                    log.write(f'Cache hit: {cache_entry}\n'); log.flush()
                    for name in DESTINATIONS:
                        shutil.copyfile(cache_entry / name, staging / name)
                elif fixed:
                    config = tomllib.loads((CONFIG / 'wallust/wallust.toml').read_text())
                    colors = fixed_palette(settings)
                    for name in DESTINATIONS:
                        template = CONFIG / 'wallust/templates' / config['templates'][name]['template']
                        (staging / name).write_text(render_fixed(template.read_text(), colors))
                    colors = validate_render(staging, 'Fixed')
                else:
                    engine, colors = render_palette(selected, engine, automatic, staging, log, source)
                    try:
                        store_palette_cache(cache_entry, staging, engine, selected, source)
                    except OSError as error:
                        # A read-only cache must never block a live palette update.
                        log.write(f'Palette cache write failed: {error}\n'); log.flush()
            for name, destination in DESTINATIONS.items():
                atomic_write(destination, (staging / name).read_text())
        terminal_colors()
        from theme_extras import apply as apply_extras
        apply_extras(colors, reload=not install)
        atomic_write(LAST_WALLPAPER, str(selected.resolve()) + '\n')
        picker_accent(colors)
        if not install and os.environ.get('WAYLAND_DISPLAY'):
            # Mango watches colors.conf; only refresh an already-running Waybar.
            if shutil.which('pkill'):
                subprocess.run(['pkill', '-USR2', '-u', str(os.getuid()), '-x', 'waybar'], check=False)
            # The Quickshell bar may miss the atomic file replacement; tell it directly.
            if shutil.which('quickshell'):
                try:
                    subprocess.run(['quickshell', 'ipc', '-p', str(MANGO / 'quickshell'), 'call', 'bar', 'reloadPalette'],
                                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    pass
        # SwayNC imports Waybar's palette; refresh it after each successful render.
        if shutil.which('swaync-client') and os.environ.get('WAYLAND_DISPLAY'):
            try:
                subprocess.run(['swaync-client', '-sw', '-rs'], check=False,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                pass
        label = engine.title() if engine else 'Fixed palette'
        print(f'{label}: Waybar, Mango, Fish, Zsh, Rofi, Fuzzel, wlogout, terminal and application colors generated from {selected.name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('setup')
    sub.add_parser('wallpaper')
    sub.add_parser('active-wallpaper')
    refresh = sub.add_parser('apply')
    refresh.add_argument('--install', action='store_true')
    refresh.add_argument('--backend', choices=BACKENDS)
    refresh.add_argument('--if-stale', action='store_true',
                         help='skip rendering when the palette already matches the image')
    refresh.add_argument('image', nargs='?')
    args = parser.parse_args()
    try:
        if args.command == 'setup':
            print(setup())
        elif args.command == 'active-wallpaper':
            selected = active_wallpaper()
            if selected is None:
                return 1
            print(selected)
        elif args.command == 'wallpaper':
            print(saved_wallpaper())
        else:
            apply(args.image, args.install, args.backend, args.if_stale)
    except (OSError, ValueError, RuntimeError, configparser.Error, KeyError, subprocess.SubprocessError) as error:
        notify_error(str(error))
        print(f'Victoria theme: {error}. Details: {CACHE / "victoria.log"}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
