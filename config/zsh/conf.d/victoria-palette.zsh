# Reload the wallpaper palette before the next prompt without restarting Zsh.
# Generated values live in ~/.cache/wallust/victoria-zsh.zsh.

function __victoria_palette_refresh() {
    local cache="${XDG_CACHE_HOME:-$HOME/.cache}/wallust"
    [[ -r "$cache/victoria-generation" ]] || return 0
    local generation
    generation="$(<"$cache/victoria-generation")"
    [[ "$generation" == "$__victoria_palette_generation" ]] && return 0
    if [[ -r "$cache/victoria-zsh.zsh" ]]; then
        source "$cache/victoria-zsh.zsh"
    fi
    __victoria_palette_generation="$generation"
    if (( $+functions[p10k] )); then
        p10k reload >/dev/null 2>&1 || true
    fi
    if [[ -t 1 && "$TERM" != dumb && "$TERM" != linux && -r "$cache/sequences" ]]; then
        printf '%s' "$(<"$cache/sequences")"
    fi
}

autoload -Uz add-zsh-hook
add-zsh-hook precmd __victoria_palette_refresh
__victoria_palette_refresh
