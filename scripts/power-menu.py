#!/usr/bin/env python3
"""Full-screen power menu with Vim-style navigation.

The layout, stylesheet and icons are shared with wlogout, so customised actions
and the Matugen/Wallust palette keep working.  Move with h/j/k/l or the arrow
keys, run the selected action with Enter or Space, and close with Escape.
"""
import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME') or HOME / '.config')
WLOGOUT = CONFIG / 'wlogout'
LAYOUT = WLOGOUT / 'layout'
STYLE = WLOGOUT / 'style.css'
COLORS = WLOGOUT / 'colors.css'
ICONS = WLOGOUT / 'icons'
COLUMNS = 3

FALLBACK_COLORS = {
    'background': '#0B0A0A',
    'foreground': '#B0ACAC',
    'color5': '#960B06',
    'color13': '#960B06',
}

DEFAULT_ENTRIES = [
    {'label': 'lock', 'text': 'LOCK',
     'action': 'python3 ~/.config/mango/scripts/session-controls.py lock'},
    {'label': 'logout', 'text': 'LOGOUT', 'action': 'mmsg dispatch quit'},
    {'label': 'suspend', 'text': 'SUSPEND',
     'action': 'python3 ~/.config/mango/scripts/session-controls.py suspend'},
    {'label': 'hibernate', 'text': 'HIBERNATE',
     'action': 'python3 ~/.config/mango/scripts/session-controls.py hibernate'},
    {'label': 'shutdown', 'text': 'SHUTDOWN',
     'action': 'python3 ~/.config/mango/scripts/session-controls.py poweroff'},
    {'label': 'reboot', 'text': 'REBOOT',
     'action': 'python3 ~/.config/mango/scripts/session-controls.py reboot'},
]

MOVE_KEYS = {'h', 'j', 'k', 'l', 'Left', 'Right', 'Up', 'Down',
             'KP_Left', 'KP_Right', 'KP_Up', 'KP_Down'}
COLOR = re.compile(r'@define-color\s+([A-Za-z0-9_-]+)\s+([^;]+);')


def parse_layout(text):
    """Read wlogout's concatenated JSON objects into menu entries."""
    decoder = json.JSONDecoder()
    entries = []
    index = 0
    while True:
        while index < len(text) and text[index].isspace():
            index += 1
        if index >= len(text):
            break
        try:
            item, index = decoder.raw_decode(text, index)
        except json.JSONDecodeError as exc:
            raise ValueError(f'line {exc.lineno}, column {exc.colno}: {exc.msg}') from exc
        if not isinstance(item, dict):
            raise ValueError('each entry must be a JSON object')
        label = str(item.get('label') or '').strip()
        action = str(item.get('action') or '').strip()
        caption = str(item.get('text') or label).strip()
        if label and action:
            entries.append({'label': label, 'action': action, 'text': caption})
    if not entries:
        raise ValueError('the layout has no usable actions')
    return entries


def load_entries(path=LAYOUT):
    """Keep using the menu even when a custom layout is temporarily broken."""
    try:
        return parse_layout(Path(path).read_text())
    except (OSError, ValueError) as exc:
        if Path(path).exists():
            print(f'power-menu: {path}: {exc}; using built-in actions', file=sys.stderr)
        return [dict(entry) for entry in DEFAULT_ENTRIES]


def move_focus(index, key, count, columns=COLUMNS):
    """Move like Vim, stopping at the edges instead of wrapping around."""
    if count <= 0:
        return 0
    index = max(0, min(index, count - 1))
    row, column = divmod(index, columns)
    rows = (count + columns - 1) // columns
    if key in ('h', 'Left', 'KP_Left'):
        return index - 1 if column > 0 else index
    if key in ('l', 'Right', 'KP_Right'):
        row_end = min((row + 1) * columns, count)
        return index + 1 if index + 1 < row_end else index
    if key in ('k', 'Up', 'KP_Up'):
        return index - columns if row > 0 else index
    if key in ('j', 'Down', 'KP_Down'):
        return min(index + columns, count - 1) if row + 1 < rows else index
    return index


def cycle_focus(index, step, count):
    if count <= 0:
        return 0
    return (index + step) % count


def parse_colors(text):
    return {name: value.strip() for name, value in COLOR.findall(text)}


def load_colors(path=COLORS):
    colors = dict(FALLBACK_COLORS)
    try:
        colors.update({name: value for name, value in parse_colors(Path(path).read_text()).items() if value})
    except (OSError, ValueError):
        pass
    return colors


def focus_css(colors):
    foreground = colors.get('foreground', FALLBACK_COLORS['foreground'])
    accent = colors.get('color5', FALLBACK_COLORS['color5'])
    return f'''
button.selected {{
    background-color: alpha({accent}, 0.28);
    border-color: {accent};
    color: {foreground};
    background-size: 25%;
    box-shadow: 0 0 0 2px alpha({accent}, 0.30), 0 8px 32px 0 alpha({accent}, 0.30);
}}
#power-hint {{
    color: alpha({foreground}, 0.85);
    font-size: 12pt;
}}
#power-background {{
    background-color: transparent;
}}
'''


def fallback_css(colors, entries):
    background = colors.get('background', FALLBACK_COLORS['background'])
    foreground = colors.get('foreground', FALLBACK_COLORS['foreground'])
    accent = colors.get('color5', FALLBACK_COLORS['color5'])
    rules = [f'''
window {{
    background-color: alpha({background}, 0.9);
}}
button {{
    color: {foreground};
    background-color: mix({background}, {accent}, 0.12);
    border: 2px solid alpha({accent}, 0.28);
    border-radius: 20px;
    margin: 5px;
    background-repeat: no-repeat;
    background-position: center;
    background-size: 15%;
    outline-style: none;
}}
button:hover, button.selected {{
    background-color: alpha({accent}, 0.20);
    color: {foreground};
    border-color: alpha({accent}, 0.85);
    background-size: 25%;
    box-shadow: 0 8px 32px 0 alpha({accent}, 0.25);
}}
''']
    for entry in entries:
        icon = ICONS / f"{entry['label']}.svg"
        if re.fullmatch(r'[A-Za-z0-9_-]+', entry['label']) and icon.is_file():
            rules.append(f"#{entry['label']} {{ background-image: url(\"{icon.as_uri()}\"); }}")
    return '\n'.join(rules)


def spawn_action(action):
    if not action:
        return
    try:
        subprocess.Popen(['/bin/sh', '-c', action], stdin=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError as exc:
        print(f'power-menu: cannot run {action!r}: {exc}', file=sys.stderr)


def acquire_lock():
    """Return the held lock, False when another menu is already open, or None."""
    runtime = Path(os.environ.get('XDG_RUNTIME_DIR') or HOME / '.cache')
    try:
        runtime.mkdir(parents=True, exist_ok=True)
        handle = (runtime / 'victoria-power.lock').open('w')
    except OSError:
        return None
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return False
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def run_gui(entries, style_path=STYLE, colors_path=COLORS):
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GLib
    try:
        gi.require_version('GtkLayerShell', '0.1')
        from gi.repository import GtkLayerShell as Layer
    except (ImportError, ValueError):
        Layer = None

    colors = load_colors(colors_path)
    state = {'index': 0, 'action': None, 'done': False}
    window = Gtk.Window()
    window.set_title('Power')
    window.set_decorated(False)
    window.set_skip_taskbar_hint(True)
    window.set_skip_pager_hint(True)
    # Let GTK paint the CSS window background.  App-paintable would skip it and
    # leave the desktop visible around the buttons instead of a wlogout backdrop.

    if Layer and Layer.is_supported():
        Layer.init_for_window(window)
        Layer.set_namespace(window, 'logout_dialog')
        Layer.set_layer(window, Layer.Layer.OVERLAY)
        Layer.set_exclusive_zone(window, -1)
        for edge in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
            Layer.set_anchor(window, edge, True)
        if hasattr(Layer, 'set_keyboard_mode'):
            Layer.set_keyboard_mode(window, Layer.KeyboardMode.EXCLUSIVE)
        else:
            Layer.set_keyboard_interactivity(window, True)
    else:
        window.fullscreen()

    overlay = Gtk.Overlay()
    background = Gtk.EventBox()
    background.set_name('power-background')
    background.set_can_focus(True)
    overlay.add(background)
    window.add(overlay)

    grid = Gtk.Grid()
    grid.set_row_spacing(0)
    grid.set_column_spacing(0)
    for side, margin in (('top', 230), ('bottom', 230), ('start', 230), ('end', 230)):
        getattr(grid, f'set_margin_{side}')(margin)
    background.add(grid)

    buttons = []
    for number, entry in enumerate(entries):
        button = Gtk.Button(label=entry['text'])
        button.set_name(entry['label'])
        button.set_can_focus(False)
        button.set_hexpand(True)
        button.set_vexpand(True)
        child = button.get_child()
        child.set_yalign(0.9)
        child.set_xalign(0.5)
        button.connect('clicked', lambda _button, index=number: activate(index))
        button.connect('enter-notify-event', lambda _button, _event, index=number: select(index))
        grid.attach(button, number % COLUMNS, number // COLUMNS, 1, 1)
        buttons.append(button)

    hint = Gtk.Label(label='hjkl / arrows   move     Enter   select     Esc   close')
    hint.set_name('power-hint')
    hint.set_halign(Gtk.Align.CENTER)
    hint.set_valign(Gtk.Align.END)
    hint.set_margin_bottom(24)
    overlay.add_overlay(hint)

    def select(index):
        index = max(0, min(index, len(buttons) - 1))
        if index == state['index'] and buttons[index].get_style_context().has_class('selected'):
            return
        for old in buttons:
            old.get_style_context().remove_class('selected')
        state['index'] = index
        buttons[index].get_style_context().add_class('selected')

    def finish(action=None):
        if state['done']:
            return
        state['done'] = True
        state['action'] = action
        window.destroy()
        Gtk.main_quit()

    def activate(index=None):
        finish(entries[state['index'] if index is None else index]['action'])

    def on_key(_widget, event):
        key = Gdk.keyval_name(event.keyval) or ''
        if event.keyval == Gdk.KEY_Escape:
            finish()
        elif event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            activate()
        elif event.keyval == Gdk.KEY_Tab:
            select(cycle_focus(state['index'], -1 if event.state & Gdk.ModifierType.SHIFT_MASK else 1,
                               len(buttons)))
        elif event.keyval == Gdk.KEY_ISO_Left_Tab:
            select(cycle_focus(state['index'], -1, len(buttons)))
        elif key in MOVE_KEYS:
            select(move_focus(state['index'], key, len(buttons)))
        else:
            return False
        return True

    def background_clicked(*_):
        finish()
        return True

    background.connect('key-press-event', on_key)
    window.connect('key-press-event', on_key)
    background.connect('button-press-event', background_clicked)
    window.connect('destroy', lambda *_: Gtk.main_quit())

    provider = Gtk.CssProvider()
    loaded = False
    if Path(style_path).is_file() and Path(colors_path).is_file():
        try:
            provider.load_from_path(str(style_path))
            loaded = True
        except Exception as exc:
            print(f'power-menu: {style_path}: {exc}', file=sys.stderr)
    if not loaded:
        provider.load_from_data(fallback_css(colors, entries).encode())
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    provider = Gtk.CssProvider()
    provider.load_from_data(focus_css(colors).encode())
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

    select(0)
    window.show_all()
    GLib.idle_add(lambda: (background.grab_focus(), False)[1])
    Gtk.main()
    return state['action']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--layout', type=Path, default=LAYOUT)
    parser.add_argument('--style', type=Path, default=STYLE)
    parser.add_argument('--colors', type=Path, default=COLORS)
    parser.add_argument('--check', action='store_true', help='validate the layout and exit')
    args = parser.parse_args(argv)
    entries = load_entries(args.layout)
    if args.check:
        print(f'{len(entries)} actions: ' + ', '.join(entry['label'] for entry in entries))
        return 0
    lock = acquire_lock()
    if lock is False:
        return 0
    action = run_gui(entries, args.style, args.colors)
    spawn_action(action)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
