#!/usr/bin/env python3
"""Install discoverable desktop controls and unoccupied default shortcuts."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
import re
from victoria_settings import atomic, MANGO, HOME, read_settings, save_appearance


def _jsonc_object_end(text, start):
    """Return the index after the object starting at text[start]."""
    depth = 0
    index = start
    in_string = False
    escaped = False
    line_comment = False
    block_comment = False
    while index < len(text):
        char = text[index]
        following = text[index + 1] if index + 1 < len(text) else ''
        if line_comment:
            if char == '\n':
                line_comment = False
        elif block_comment:
            if char == '*' and following == '/':
                block_comment = False
                index += 1
        elif in_string:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == '/' and following == '/':
            line_comment = True
            index += 1
        elif char == '/' and following == '*':
            block_comment = True
            index += 1
        elif char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    return -1


def _waybar_network_block(indent):
    # The caller keeps the key's original leading indentation in text[:start].
    return (
        '"custom/network": {\n'
        f'{indent}    "exec": "python3 \\"$HOME/.config/mango/scripts/network-status.py\\"",\n'
        f'{indent}    "interval": 5,\n'
        f'{indent}    "return-type": "json",\n'
        f'{indent}    "format": "{{}}",\n'
        f'{indent}    "tooltip": true\n'
        f'{indent}}}'
    )


def _replace_jsonc_block(text, key, builder):
    match = re.search(r'"' + re.escape(key) + r'"\s*:\s*\{', text)
    if not match:
        return text, False
    start = match.start()
    opening = text.index('{', match.end() - 1)
    end = _jsonc_object_end(text, opening)
    if end == -1:
        return text, False
    line_start = text.rfind('\n', 0, start) + 1
    indent = text[line_start:start]
    if indent.strip():
        indent = ''
    return text[:start] + builder(indent) + text[end:], True


def _rename_network_modules(text):
    def rename(match):
        body = match.group(2)
        if '"network"' not in body:
            return match.group(0)
        return match.group(1) + body.replace('"network"', '"custom/network"') + match.group(3)
    return re.sub(r'("modules-(?:left|center|right)"\s*:\s*\[)(.*?)(\])', rename, text, flags=re.S)


def migrate_waybar_network(path):
    """Replace Waybar's built-in network module with the icon-only status module."""
    if not path.is_file():
        return False
    text = path.read_text()
    if '"network"' not in text:
        return False
    updated = _rename_network_modules(text)
    if not re.search(r'"custom/network"\s*:', updated):
        updated, _ = _replace_jsonc_block(updated, 'network', _waybar_network_block)
    if updated == text:
        return False
    atomic(path, updated)
    return True


def install():
    # Migrate preserved overrides too, including installations without settings.json.
    # Options removed from Mango (0.19.9 dropped drag_tile_small) make the whole
    # config fail validation, which also blocks Victoria Settings from saving.
    for conf in (MANGO / 'config.conf', MANGO / 'local/custom.conf'):
        if conf.exists():
            text = conf.read_text()
            fixed = re.sub(r'(?m)^(\s*drag_tile_small\s*=.*)$', r'# \1  # removed in Mango 0.19.9', text)
            if fixed != text:
                atomic(conf, fixed)
    custom = MANGO / 'local/custom.conf'
    if custom.exists():
        atomic(custom, re.sub(r'(?m)^(\s*blur(?:_layer)?\s*=\s*)[^#\n]+', r'\g<1>0', custom.read_text()))
    migrate_waybar_network(MANGO / 'waybar/config.jsonc')
    script = str(MANGO / 'scripts/victoria-open.sh')
    # Desktop Exec quoting is not shell quoting.
    quoted = '"' + script.replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$', '\\$') + '"'
    for suffix, name, arg in [('', 'Victoria Settings', ' settings'), ('-shortcuts', 'Victoria Shortcuts', ' shortcuts')]:
        atomic(HOME / f'.local/share/applications/victoria{suffix}.desktop',
               '[Desktop Entry]\nType=Application\nName=' + name + '\nComment=Personalize your Victoria desktop\n'
               'Exec=' + quoted + arg + '\nIcon=preferences-desktop\nTerminal=false\nCategories=Settings;DesktopSettings;\n')
    p = MANGO / 'bind.conf'
    if p.exists():
        text = p.read_text()
        # Older managed bindings move to the Quickshell panels (victoria-open.sh falls
        # back to the GTK/Rofi tools when the bar is Waybar). Personal bindings stay.
        opener = '~/.config/mango/scripts/victoria-open.sh'
        for old, new in [
            (r'^bind=SUPER,v,spawn_shell,cliphist list[^\n]*$', f'bind=SUPER,v,spawn,{opener} clipboard'),
            (r'^bind=SUPER,v,spawn,python3 ~/\.config/mango/scripts/clipboard-picker\.py\s*$', f'bind=SUPER,v,spawn,{opener} clipboard'),
            (r'^bind=SUPER,d,spawn,rofi -show drun -theme ~/\.config/mango/config/rofi/theme\.rasi\s*$', f'bind=SUPER,d,spawn,{opener} launcher'),
            (r'^bind=SUPER,f,spawn,waypaper\s*$', 'bind=SUPER,f,spawn,~/.config/mango/scripts/wallpaper-picker.sh'),
            # "/" lands on Super+Q (ABNT2) or Super+7 (de, pt); F1 is the same key everywhere.
            (r'^bind=SUPER,slash,spawn,python3 ~/\.config/mango/scripts/victoria-controls\.py --shortcuts\s*$', f'bind=SUPER,F1,spawn,{opener} shortcuts'),
            (r'^bind=SUPER,slash,spawn,~/\.config/mango/scripts/victoria-open\.sh shortcuts\s*$', f'bind=SUPER,F1,spawn,{opener} shortcuts'),
            (r'^bind=SUPER,comma,spawn,python3 ~/\.config/mango/scripts/victoria-controls\.py\s*$', f'bind=SUPER,comma,spawn,{opener} settings'),
            (r'^bind=SUPER,c,spawn,python3 ~/\.config/mango/scripts/control-center\.py\s*$', f'bind=SUPER,c,spawn,{opener} control'),
        ]:
            text = re.sub(old, new, text, flags=re.M)
        # Point remaining Rofi launchers at the fixed black-and-white Zenities theme.
        # Custom themes and non-launcher Rofi menus are left alone.
        def theme_launcher(match):
            line = match.group(0)
            if '-theme' in line:
                return line
            return line.rstrip() + ' -theme ~/.config/mango/config/rofi/theme.rasi'
        text = re.sub(r'(?m)^bind\s*=\s*[^,\n]+,[^,\n]+,spawn,(?:.*\s)?rofi\b[^\n]*$',
                      theme_launcher, text)
        # Keep the user's power-menu key, but use the Vim-navigable menu.
        text = re.sub(
            r'(?m)^(bind\s*=\s*[^,\n]+,[^,\n]+,spawn,)\s*wlogout(?:\s+-p\s+layer-shell)?\s*$',
            r'\1python3 ~/.config/mango/scripts/power-menu.py', text)
        # Move the managed Discord bind off Super+A, then reserve Super+A for colors.
        old_discord = re.search(r'(?m)^bind=SUPER,a,spawn,discord(.*)$', text)
        if old_discord:
            text = re.sub(r'(?m)^bind=SUPER,a,spawn,discord.*\n?', '', text, count=1)
            replacement = 'bind=SUPER+SHIFT,a,spawn,discord' + old_discord.group(1)
            if replacement not in text:
                text = text.rstrip() + '\n' + replacement + '\n'
        if not re.search(r'^bind\s*=\s*SUPER\s*,\s*a\s*,', text, re.M):
            text = text.rstrip() + '\nbind=SUPER,a,spawn,bash ~/.config/mango/scripts/theme-reload.sh\n'
        # Reserve Super+Ctrl+F for the thumbnail picker; relocate the old
        # fake-fullscreen action instead of silently dropping it.
        if re.search(r'(?m)^bind\s*=\s*SUPER\+CTRL\s*,\s*f\s*,\s*togglefakefullscreen\s*,?\s*$', text):
            text = re.sub(r'(?m)^bind\s*=\s*SUPER\+CTRL\s*,\s*f\s*,\s*togglefakefullscreen.*$', '', text)
            if not re.search(r'(?m)^bind\s*=\s*SUPER\+CTRL\+SHIFT\s*,\s*f\s*,', text):
                text = text.rstrip() + '\nbind=SUPER+CTRL+SHIFT,f,togglefakefullscreen\n'
        if not re.search(r'(?m)^bind\s*=\s*SUPER\+CTRL\s*,\s*f\s*,', text):
            text = text.rstrip() + '\nbind=SUPER+CTRL,f,spawn,python3 ~/.config/mango/scripts/wallpaper-picker.py open\n'
        for modifiers, key, command in [
            ('SUPER', 'F1', f'{opener} shortcuts'),
            ('SUPER', 'comma', f'{opener} settings'),
            ('SUPER+SHIFT', 'f', 'python3 ~/.config/mango/scripts/victoria-controls.py --focus'),
            ('SUPER', 'c', f'{opener} control'),
            ('SUPER', 'l', 'python3 ~/.config/mango/scripts/session-controls.py lock'),
            ('SUPER+SHIFT', 'p', 'python3 ~/.config/mango/scripts/session-controls.py performance'),
        ]:
            if not re.search(r'^bind\s*=\s*' + re.escape(modifiers) + r'\s*,\s*' + key + r'\s*,', text, re.M):
                text += f'\nbind={modifiers},{key},spawn,{command}\n'
        atomic(p, text)
    p = MANGO / 'rule.conf'
    if p.exists():
        text = p.read_text()
        # Discord follows the tag or special workspace it is opened from.
        # Remove only the untouched managed pin, preserving custom rules.
        text = re.sub(r'(?m)^window_rule=tags:1,app_id:discord[ \t]*\r?\n?', '', text)
        if 'app_id:waypaper' not in text:
            text += '\nwindow_rule=is_floating:1,app_id:waypaper\n'
        if 'app_id:^io[.]victoria[.]Settings$' not in text:
            text += '\n# Keep desktop settings floating, with room for its controls.\nwindow_rule=is_floating:1,width:0.65,height:0.80,app_id:^io[.]victoria[.]Settings$\n'
        if 'app_id:^bluetui$' not in text:
            text += '\n# bluetui opens from the control center as a floating utility.\nwindow_rule=is_floating:1,width:0.55,height:0.70,app_id:^bluetui$\n'
        if 'app_id:^io[.]victoria[.]Mixer' not in text:
            text += '\nwindow_rule=is_floating:1,app_id:^io[.]victoria[.]Mixer.*$\n'
        for rule in [
            'layer_rule=animation_type_open:slide,animation_type_close:fade,layer_name:victoria-mixer',
            'window_rule=is_floating:1,app_id:^io[.]victoria[.]Wifi$',
            'window_rule=is_floating:1,no_animation:1,app_id:^io[.]victoria[.]Clipboard$',
        ]:
            if rule not in text:
                text += '\n' + rule + '\n'
        atomic(p, text)
    import importlib.util
    spec=importlib.util.spec_from_file_location('session_controls', MANGO/'scripts/session-controls.py')
    session=importlib.util.module_from_spec(spec);spec.loader.exec_module(session)
    session.ensure_overlay()
    p = MANGO / 'autostart.sh'
    if p.exists():
        text = p.read_text().replace(
            'wl-paste --watch cliphist store >/dev/null 2>&1 &',
            'wl-paste --type text --watch cliphist store >/dev/null 2>&1 &\nwl-paste --type image --watch cliphist store >/dev/null 2>&1 &',
        )
        if '--first-run' not in text:
            text += '\n# Show guided setup until the user completes it.\npython3 "$HOME/.config/mango/scripts/victoria-controls.py" --first-run &\n'
        if 'idle-restart' not in text:
            text += '\npython3 "$HOME/.config/mango/scripts/session-controls.py" idle-restart &\n'
        atomic(p, text)

    # Own the notification D-Bus activation so mako/dunst/swaync can't grab the name
    # before the Quickshell bar registers (see scripts/notification-daemon.sh).
    atomic(HOME / '.local/share/dbus-1/services/org.freedesktop.Notifications.service',
           '[D-BUS Service]\nName=org.freedesktop.Notifications\nExec=/usr/bin/env bash '
           + str(MANGO / 'scripts/notification-daemon.sh') + '\n')

    # systemd 262 dropped loginctl's power verbs; elogind still provides them.
    # Suspend and hibernate always go through the lock/capability wrapper.
    lock_action = 'python3 ~/.config/mango/scripts/session-controls.py lock'
    for directory in (MANGO / 'config/wlogout', HOME / '.config/wlogout'):
        layout = directory / 'layout'
        if layout.exists():
            text = layout.read_text().replace('swaylock -f', lock_action)
            text = re.sub(r'("action"\s*:\s*)"hyprlock"', rf'\1"{lock_action}"', text)
            # Every power verb reports a refused action instead of failing silently.
            text = re.sub(r'\b(?:loginctl|systemctl) (suspend|hibernate|poweroff|reboot)\b',
                          r'python3 ~/.config/mango/scripts/session-controls.py \1', text)
            atomic(layout, text)

    if (MANGO / 'local/settings.json').exists():
        save_appearance(read_settings())


if __name__ == '__main__':
    install()
