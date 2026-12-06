#!/bin/sh
# Rofi emoji picker backed by rofimoji, mirroring Omarchy's Super+Ctrl+E.
set -eu

if ! command -v rofimoji >/dev/null 2>&1; then
    if command -v notify-send >/dev/null 2>&1; then
        notify-send "Emoji picker" "Install rofimoji: sudo pacman -S rofimoji"
    fi
    printf '%s\n' 'emoji-picker: rofimoji is not installed' >&2
    exit 1
fi

config="${XDG_CONFIG_HOME:-$HOME/.config}"
theme=
for candidate in "$config/mango/config/rofi/emoji.rasi" \
                 "$config/mango/config/rofi/theme.rasi"; do
    if [ -f "$candidate" ]; then
        theme="$candidate"
        break
    fi
done

if [ -n "$theme" ]; then
    exec rofimoji --selector rofi --clipboarder wl-copy --action copy \
        --selector-args="-theme $theme" "$@"
fi
exec rofimoji --selector rofi --clipboarder wl-copy --action copy "$@"
