import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def module():
    spec = importlib.util.spec_from_file_location('wallpaper_watch', ROOT / 'scripts/wallpaper-watch.py')
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class WallpaperWatchTests(unittest.TestCase):
    def setUp(self):
        self.watch = module()

    def test_settle_waits_for_rapid_changes_to_finish(self):
        values = iter([Path('/a'), Path('/b'), Path('/b')])
        sleeps = []
        target = self.watch.settle(lambda: next(values), sleeps.append, 0.1)
        self.assertEqual(target, Path('/b'))
        self.assertEqual(sleeps, [0.1, 0.1])

    def test_watch_applies_only_when_the_theme_is_stale(self):
        values = iter([Path('/a'), Path('/b'), Path('/b')])
        applied, sleeps, messages = [], [], []
        self.watch.watch(
            active=lambda: next(values),
            apply=applied.append,
            last=lambda: Path('/a'),
            sleep=sleeps.append,
            interval=1.5,
            debounce=0.4,
            log=messages.append,
            settle_fn=lambda active, sleep, debounce: Path('/b'),
            alive=lambda: True,
            iterations=3)
        self.assertEqual(applied, [Path('/b')])
        self.assertEqual(sleeps, [1.5, 1.5])
        self.assertTrue(any('applying' in message for message in messages))

    def test_watch_skips_a_wallpaper_whose_palette_is_current(self):
        values = iter([Path('/a'), Path('/b'), Path('/b')])
        applied, messages = [], []
        self.watch.watch(
            active=lambda: next(values),
            apply=applied.append,
            last=lambda: Path('/b'),
            sleep=lambda _: None,
            interval=1.5,
            debounce=0.4,
            log=messages.append,
            settle_fn=lambda active, sleep, debounce: Path('/b'),
            alive=lambda: True,
            iterations=3)
        self.assertEqual(applied, [])
        self.assertTrue(any('already matches' in message for message in messages))

    def test_watch_ignores_a_missing_wallpaper(self):
        applied = []
        self.watch.watch(
            active=lambda: None,
            apply=applied.append,
            last=lambda: None,
            sleep=lambda _: None,
            alive=lambda: True,
            iterations=2)
        self.assertEqual(applied, [])

    def test_watch_stops_when_the_wayland_session_ends(self):
        applied, messages = [], []

        def active():
            raise AssertionError('wallpaper should not be queried after logout')

        self.watch.watch(
            active=active,
            apply=applied.append,
            last=lambda: None,
            sleep=lambda _: None,
            log=messages.append,
            alive=lambda: False,
            iterations=2)
        self.assertEqual(applied, [])
        self.assertTrue(any('session ended' in message for message in messages))


if __name__ == '__main__':
    unittest.main()
