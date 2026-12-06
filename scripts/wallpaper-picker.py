#!/usr/bin/env python3
"""Victoria wallpaper picker: Quickshell grid, Rofi fallback and apply helper."""
import argparse
import configparser
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HOME = Path.home()
CONFIG = HOME / '.config'
MANGO = CONFIG / 'mango'
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or HOME / '.cache') / 'wallust'
IMAGES = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def waypaper_settings():
    config = configparser.ConfigParser(interpolation=None, strict=False)
    path = CONFIG / 'waypaper/config.ini'
    if path.is_file():
        config.read(path)
    if not config.has_section('Settings'):
        config.add_section('Settings')
    return config['Settings']


def wallpaper_folder():
    override = os.environ.get('VICTORIA_WALLPAPER_DIR', '').strip()
    if override:
        return Path(os.path.expanduser(override))
    configured = waypaper_settings().get('folder', '').strip()
    candidates = [Path(os.path.expanduser(configured))] if configured else []
    candidates += [MANGO / 'wallpaper', HOME / 'wallpapers']
    for path in candidates:
        if path.is_dir():
            return path.expanduser().resolve()
    return (MANGO / 'wallpaper').resolve()


def wallpapers(folder=None):
    folder = Path(folder or wallpaper_folder()).expanduser().resolve()
    if not folder.is_dir():
        return []
    return sorted((path for path in folder.iterdir()
                   if path.is_file() and path.suffix.lower() in IMAGES),
                  key=lambda path: path.name.casefold())


def thumbnail(path):
    """Return a cached 16:9 preview; fall back to the source when Pillow is unavailable."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return path
    try:
        stat = path.stat()
        key = hashlib.sha1(f'{path.resolve()}:{stat.st_mtime_ns}:{stat.st_size}'.encode()).hexdigest()[:20]
        target = CACHE / 'wallpaper-thumbs' / (key + '.jpg')
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(path) as image:
                image = image.convert('RGB')
                image = ImageOps.fit(image, (480, 270), method=Image.Resampling.LANCZOS)
                fd, temporary = tempfile.mkstemp(prefix='.' + target.name, dir=target.parent)
                os.close(fd)
                try:
                    image.save(temporary, 'JPEG', quality=86, optimize=True)
                    os.replace(temporary, target)
                finally:
                    Path(temporary).unlink(missing_ok=True)
        return target
    except (OSError, ValueError):
        return path


def entries(folder=None):
    folder = Path(folder or wallpaper_folder()).expanduser().resolve()
    paths = wallpapers(folder)
    counts = {}
    for path in paths:
        counts[path.stem] = counts.get(path.stem, 0) + 1
    result = []
    for path in paths:
        name = path.stem if counts[path.stem] == 1 else str(path.relative_to(folder))
        result.append({'path': str(path), 'name': name, 'thumb': str(thumbnail(path))})
    return {'folder': str(folder), 'wallpapers': result}


def theme_reload(image=None):
    script = MANGO / 'scripts/theme-reload.sh'
    if not script.is_file():
        return 0
    command = ['bash', str(script)]
    if image:
        command.append(str(image))
    return subprocess.run(command, check=False).returncode


def apply_wallpaper(image):
    path = Path(image).expanduser().resolve()
    if not path.is_file():
        raise RuntimeError(f'Wallpaper not found: {path}')
    if shutil.which('waypaper'):
        # Start the wallpaper change, then render colors while awww fades.
        # Color extraction only reads the image file, so it does not need to
        # wait for the wallpaper to finish appearing.
        process = subprocess.Popen(['waypaper', '--wallpaper', str(path), '--no-post-command'])
        reload_code = theme_reload(path)
        if process.wait() == 0:
            return reload_code
        # Waypaper failed; still display the image directly. The palette was
        # already generated for it above.
        if shutil.which('awww'):
            subprocess.run(['awww', 'img', str(path)], check=True)
            return reload_code
        raise RuntimeError('Waypaper failed and awww is not installed.')
    if shutil.which('awww'):
        subprocess.run(['awww', 'img', str(path)], check=True)
    else:
        raise RuntimeError('Install waypaper or awww to change the wallpaper.')
    return theme_reload(path)


def rofi_picker():
    items = entries()
    if not items['wallpapers']:
        raise RuntimeError(f'No wallpapers found in {items["folder"]}')
    theme = MANGO / 'config/rofi/wallpaper-picker.rasi'
    if not theme.is_file():
        theme = MANGO / 'config/rofi/theme.rasi'
    command = ['rofi', '-dmenu', '-i', '-no-custom', '-show-icons',
               '-p', 'Wallpaper', '-mesg', 'Choose a wallpaper · Enter applies · Esc closes',
               '-theme', str(theme), '-format', 's']
    lines = ''.join(f'{item["name"]}\0icon\x1f{item["thumb"]}\n' for item in items['wallpapers'])
    result = subprocess.run(command, input=lines, text=True, capture_output=True)
    if result.returncode:
        return 0
    selected = result.stdout.strip()
    if not selected:
        return 0
    match = next((item for item in items['wallpapers'] if item['name'] == selected), None)
    if not match:
        raise RuntimeError('The selected wallpaper is no longer available.')
    return apply_wallpaper(match['path'])


def quickshell_call(*args):
    """Call the picker IPC target on the instance started from Mango's config."""
    binary = shutil.which('quickshell') or shutil.which('qs')
    if not binary:
        return False
    commands = []
    config = MANGO / 'quickshell'
    if config.is_dir():
        commands.append([binary, 'ipc', '-p', str(config), *args])
    commands.append([binary, 'ipc', *args])
    for command in commands:
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=4)
        except subprocess.SubprocessError:
            continue
        output = (result.stdout + result.stderr).strip().lower()
        # Quickshell exits 0 even when an IPC target does not exist.
        if result.returncode == 0 and 'not found' not in output and 'could not find' not in output:
            return True
    return False


def open_picker():
    if quickshell_call('call', 'wallpaper', 'toggle'):
        return 0
    return rofi_picker()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    listing = sub.add_parser('list')
    listing.add_argument('--json', action='store_true')
    listing.add_argument('--folder')
    sub.add_parser('rofi')
    sub.add_parser('open')
    apply_parser = sub.add_parser('apply')
    apply_parser.add_argument('image')
    args = parser.parse_args()
    try:
        if args.command == 'list':
            data = entries(args.folder)
            if args.json:
                print(json.dumps(data))
            else:
                print('\n'.join(item['path'] for item in data['wallpapers']))
        elif args.command == 'rofi':
            return rofi_picker()
        elif args.command == 'open':
            return open_picker()
        else:
            return apply_wallpaper(args.image)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'Victoria wallpaper picker: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
