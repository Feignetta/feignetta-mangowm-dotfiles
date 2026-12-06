#!/usr/bin/env python3
"""Precompute Victoria palettes for wallpapers and watch for new images."""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import time

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import theme

IMAGES = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}
LOG = theme.CACHE / 'victoria-cache.log'
LOCK = theme.CACHE / 'victoria-cache.lock'
_PICKER = None


def picker():
    """Load the picker so both scripts always agree on the wallpaper folder."""
    global _PICKER
    if _PICKER is None:
        spec = importlib.util.spec_from_file_location('victoria_wallpaper_picker',
                                                      SCRIPT_DIR / 'wallpaper-picker.py')
        _PICKER = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_PICKER)
    return _PICKER


def log(message):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > 1_000_000:
            LOG.write_text('')
        with LOG.open('a') as stream:
            stream.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {message}\n')
    except OSError:
        pass


def settings():
    path = theme.MANGO / 'local/settings.json'
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def configured_engine():
    current = settings()
    if current.get('color_mode') == 'fixed':
        return None
    return theme.selected_backend(current)


def active_engine():
    """Re-read settings so backend or fixed-mode changes apply without a restart."""
    try:
        return configured_engine()
    except (RuntimeError, ValueError) as error:
        log(f'palette cache unavailable: {error}')
        return None


def precompute(image, engine, automatic, signature=None):
    """Render one palette into the cache without touching the live desktop."""
    image = Path(image).expanduser().resolve()
    if not image.is_file() or image.suffix.lower() not in IMAGES:
        return False
    source = theme.wallpaper_source(image)
    entry = theme.palette_cache(image, engine, signature, source)
    if theme.load_palette_cache(entry):
        return False
    try:
        with tempfile.TemporaryDirectory(prefix='victoria-precompute-', dir=theme.CACHE) as folder:
            staging = Path(folder)
            with LOG.open('a') as stream:
                stream.write(f'\nPrecompute: {image}\nEngine: {engine}\n'); stream.flush()
                actual, colors = theme.render_palette(image, engine, automatic, staging, stream, source)
            theme.store_palette_cache(entry, staging, actual, image, source)
        log(f'cached {image.name} with {actual} ({colors["background"]})')
        return True
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        log(f'precompute failed for {image.name}: {error}')
        return False


def scan(folder, engine, automatic, signature, wallpapers_fn=None):
    count = 0
    for image in (wallpapers_fn or picker().wallpapers)(folder):
        if precompute(image, engine, automatic, signature):
            count += 1
    return count


def prune(max_age=30 * 86400):
    """Drop old entries so replaced wallpapers cannot grow the cache forever."""
    if not theme.PALETTE_CACHE.is_dir():
        return 0
    cutoff = time.time() - max_age
    removed = 0
    for entry in theme.PALETTE_CACHE.iterdir():
        try:
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
                removed += 1
        except OSError:
            pass
    return removed


def session_alive():
    display = os.environ.get('WAYLAND_DISPLAY')
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if not display or not runtime:
        return True
    return (Path(runtime) / display).exists()


def event_lines(process, alive):
    """Read inotifywait events without losing lines buffered in the pipe."""
    buffer = b''
    while alive():
        try:
            ready, _, _ = select.select([process.stdout], [], [], 30)
        except InterruptedError:
            continue
        if not ready:
            continue
        chunk = os.read(process.stdout.fileno(), 65536)
        if not chunk:
            return
        buffer += chunk
        while b'\n' in buffer:
            line, buffer = buffer.split(b'\n', 1)
            name = line.decode('utf-8', 'replace').strip()
            if name:
                yield name


def watch_poll(folder, engine, automatic, alive=session_alive, interval=30):
    seen = {}
    while alive():
        configured = active_engine()
        if configured is None:
            time.sleep(interval)
            continue
        engine, automatic = configured
        for image in picker().wallpapers(folder):
            try:
                stat = image.stat()
            except OSError:
                continue
            marker = (stat.st_mtime_ns, stat.st_size)
            if seen.get(image) == marker:
                continue
            seen[image] = marker
            precompute(image, engine, automatic)
        time.sleep(interval)


def watch(folder, engine, automatic, alive=session_alive):
    binary = shutil.which('inotifywait')
    if not binary:
        log('inotifywait missing; falling back to a 30-second folder scan')
        return watch_poll(folder, engine, automatic, alive)
    command = [binary, '-m', '-q', '-e', 'close_write', '-e', 'moved_to',
               '--format', '%f', '--', str(folder)]
    process = subprocess.Popen(command, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, bufsize=0)
    try:
        for name in event_lines(process, alive):
            path = folder / name
            if path.suffix.lower() not in IMAGES or not path.is_file():
                continue
            configured = active_engine()
            if configured is None:
                continue
            engine, automatic = configured
            precompute(path, engine, automatic)
    finally:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
    log('palette cache watcher stopped')


def lower_priority():
    """Keep background rendering out of the way of the active desktop."""
    try:
        os.nice(19)
    except OSError:
        pass
    if shutil.which('ionice'):
        try:
            subprocess.run(['ionice', '-c', '3', '-p', str(os.getpid())],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='precompute existing wallpapers and exit')
    parser.add_argument('--folder', type=Path, help='wallpaper folder (defaults to Waypaper settings)')
    args = parser.parse_args()
    theme.CACHE.mkdir(parents=True, exist_ok=True)
    lower_priority()
    folder = (args.folder or picker().wallpaper_folder()).expanduser().resolve()
    if not folder.is_dir():
        log(f'wallpaper folder not found: {folder}')
        return 1
    try:
        configured = configured_engine()
    except (RuntimeError, ValueError) as error:
        log(f'palette cache unavailable: {error}')
        return 1
    if configured is None:
        log('fixed color mode; palette cache idle')
        return 0
    engine, automatic = configured
    removed = prune()
    if removed:
        log(f'pruned {removed} old palette cache entries')
    if args.once:
        cached = scan(folder, engine, automatic, theme.cache_signature())
        print(f'Cached {cached} palette(s) for {folder}')
        return 0
    with LOCK.open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log('another palette cache watcher is running')
            return 0
        lock.write(str(os.getpid())); lock.flush()
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
        cached = scan(folder, engine, automatic, theme.cache_signature())
        log(f'palette cache watcher started ({engine}); precomputed {cached}')
        watch(folder, engine, automatic)
    return 0


if __name__ == '__main__':
    sys.exit(main())
