"""Static checks that the Matugen templates mirror every Wallust destination."""
import importlib.util
import re
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
MATERIAL = {
    'surface', 'on_surface', 'surface_container_lowest', 'surface_container_high',
    'error', 'on_error', 'error_container', 'tertiary', 'on_tertiary_container',
    'tertiary_container', 'secondary', 'on_secondary_container', 'secondary_container',
    'primary', 'on_primary', 'primary_container', 'on_primary_container',
    'on_surface_variant', 'outline', 'inverse_primary',
}


class MatugenConfigTests(unittest.TestCase):
    def setUp(self):
        self.config = tomllib.loads((ROOT / 'config/matugen/config.toml').read_text())
        self.wallust = tomllib.loads((ROOT / 'config/wallust/wallust.toml').read_text())

    def test_default_source_color_is_dominant(self):
        self.assertEqual(self.config['config'].get('source_color_index'), 0)
        self.assertNotIn('prefer', self.config['config'])

    def test_config_mirrors_wallust_destinations(self):
        self.assertFalse(self.config['config']['wallpaper']['set'])
        self.assertIn('command', self.config['config']['wallpaper'])
        self.assertEqual(set(self.config['templates']), set(self.wallust['templates']))
        for name, template in self.config['templates'].items():
            self.assertEqual(template['output_path'], self.wallust['templates'][name]['target'], name)
            source = template['input_path'].replace('~/.config/matugen/templates/', '')
            self.assertTrue((ROOT / 'config/matugen/templates' / source).is_file(), name)

    def test_templates_only_use_material_you_tokens(self):
        for path in (ROOT / 'config/matugen/templates').iterdir():
            if not path.is_file():
                continue
            for token in re.findall(r'{{(.*?)}}', path.read_text()):
                parts = token.strip().split('.')
                self.assertEqual(len(parts), 4, f'{path.name}: {token}')
                self.assertEqual(parts[0], 'colors', f'{path.name}: {token}')
                self.assertIn(parts[1], MATERIAL, f'{path.name}: {token}')
                self.assertEqual(parts[2], 'default', f'{path.name}: {token}')
                self.assertIn(parts[3], ('hex', 'hex_stripped'), f'{path.name}: {token}')

    def test_terminal_contract_is_complete(self):
        text = (ROOT / 'config/matugen/templates/terminal-colors.json').read_text()
        keys = re.findall(r'"(\w+)":', text)
        self.assertEqual(keys, ['background', 'foreground', *[f'color{i}' for i in range(16)]])

    def test_staged_config_round_trips_through_the_writer(self):
        spec = importlib.util.spec_from_file_location('victoria_theme', ROOT / 'scripts/theme.py')
        theme = importlib.util.module_from_spec(spec); spec.loader.exec_module(theme)
        dumped = theme.toml_dump(self.config)
        self.assertEqual(tomllib.loads(dumped), self.config)


if __name__ == '__main__':
    unittest.main(verbosity=2)
