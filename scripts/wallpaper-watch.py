#!/usr/bin/env python3
"""Regenerate the Victoria palette when the wallpaper changes outside Waypaper."""
import fcntl
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
sys.dont_write_bytecode = True
import time

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import theme


def _seconds(name, default):
    try:
        value = float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default
    return min(60.0, max(0.2, value))


POLL = _seconds('VICTORIA_WALLPAPER_POLL', 1.5)
DEBOUNCE = _seconds('VICTORIA_WALLPAPER_DEBOUNCE', 0.4)
LOG = theme.CACHE / 'victoria-watch.log'


def log(message):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > 1_000_000:
            LOG.write_text('')
        with LOG.open('a') as stream:
            stream.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {message}\n')
    except OSError:
        pass


def current_wallpaper():
    return theme.active_wallpaper()


def session_alive():
    """Stop watching once the Wayland session that started us has ended."""
    display = os.environ.get('WAYLAND_DISPLAY')
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if not display or not runtime:
        return True
    return (Path(runtime) / display).exists()


def last_applied():
    try:
        return theme.expand_image(theme.LAST_WALLPAPER.read_text())
    except OSError:
        return None


def settle(active, sleep, debounce, limit=8):
    """Wait for rapid wallpaper changes to stop before rendering."""
    target = active()
    for _ in range(limit):
        sleep(debounce)
        current = active()
        if current is None:
            return target
        if current == target:
            return target
        target = current
    return target


def apply_palette(image):
    try:
        result = subprocess.run(
            [sys.executable, str(SCRIPT_DIR / 'theme.py'), 'apply', '--if-stale', str(image)],
            capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        log(f'theme apply failed for {image}: {error}')
        return False
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        log(f'theme apply failed for {image}: {detail[-1] if detail else "unknown error"}')
        return False
    return True


def watch(active=current_wallpaper, apply=apply_palette, last=last_applied,
          sleep=time.sleep, interval=POLL, debounce=DEBOUNCE, log=log,
          settle_fn=settle, alive=session_alive, iterations=None):
    previous = None
    count = 0
    while iterations is None or count < iterations:
        count += 1
        if not alive():
            log('Wayland session ended; wallpaper watcher exiting')
            return
        current = active()
        if current is not None and current != previous:
            target = settle_fn(active, sleep, debounce)
            previous = target if target is not None else current
            if target is not None and last() != target:
                log(f'applying {target}')
                apply(target)
            elif target is not None:
                log(f'palette already matches {target}')
        if iterations is not None and count >= iterations:
            break
        sleep(interval)


def main():
    if not shutil.which('awww'):
        log('awww unavailable; wallpaper watcher exiting')
        return 1
    theme.CACHE.mkdir(parents=True, exist_ok=True)
    with (theme.CACHE / 'victoria-watch.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log('another wallpaper watcher is already running')
            return 0
        lock.write(str(os.getpid()))
        lock.flush()
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
        log('wallpaper watcher started')
        watch()
    return 0


if __name__ == '__main__':
    sys.exit(main())
