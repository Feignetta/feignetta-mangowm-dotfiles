# Maintenance and personal preferences

Keep the checkout outside `~/.config/mango`. If you cloned it directly into that folder, move the checkout to `~/src/victoria-mangowm-dotfiles` before installing. Back up your changes first.

## Update only the dotfiles

Run `./install.sh --config-only --dry-run` to see the plan and `./install.sh --config-only` to apply it. Each run creates a backup directory at `~/.local/state/victoria/backups/install-*` (or `$XDG_STATE_HOME/victoria/backups`) before changing the configuration. The path is printed in the terminal. Waypaper state under XDG_STATE_HOME is also backed up.

This mode copies only the files needed for the session, prepares the Waypaper hook, and generates the palette if Matugen or Wallust is installed. It does not use sudo, does not install packages, and does not change services or the login manager. If generation fails, the command returns an error; inspect `~/.cache/wallust/victoria.log` and the displayed backup. To configure Materia/Kvantum and dependencies, use the full installation.

## Where to customize

| Installed file | Purpose |
| --- | --- |
| `~/.config/mango/local/input.conf` | Keyboard and key repeat |
| `~/.config/mango/local/monitor.conf` | Your monitor rules |
| `~/.config/mango/local/custom.conf` | Gaps, appearance and other personal options |

These files are preserved across updates. Keyboard and general customizations load last; personal monitor rules load **before** the generated ones, because Mango uses the first matching rule. Settings mode migrates keyboard and personal monitor rules from the previous installation when overrides do not exist yet. The exact default monitor pair from older versions is replaced by detection; edited rules are kept. Full installation applies the keyboard chosen in the menu; `custom.conf` still has the final say.

In settings mode, existing `apps.conf`, `bind.conf`, and `env.conf` are also preserved, and values you changed directly in `config.conf` remain in effect (including options that do not exist in the checkout); new managed defaults are added around them. The exception is `XCURSOR_THEME`, along with the language variables: the cursor is aligned with the selected, available theme, and `LANG`, `LC_ALL`, `LANGUAGE`, `LC_MESSAGES`, and `LC_TIME` are set to English with UTF-8. The Waybar configuration keeps your modules, sensors, and power actions; only the old Cava script name is migrated. To adopt new default shortcuts, compare your file with `config/mango/bind.conf` in the checkout. Existing Kitty, Fastfetch, and wlogout actions are kept. Managed menu and Waybar styles are updated; save style customizations in the checkout or a backup before updating.

Do not edit generated color files: change the templates in `config/matugen/templates/` (Matugen) or `config/wallust/templates/` (fallback) and reinstall the configuration. The palette is rendered to a temporary area and validated before replacing the outputs. Rofi, Fuzzel, and wlogout use the new colors next time they open; Zsh and Fish apply them at the next prompt. Neovim, Yazi, Cava, Btop, Bottom, Tmux, and Fastfetch receive managed blocks/themes, backed up in `~/.local/state/victoria/theme-originals`. The engine is selected in **Victoria Settings → Personalize → Color engine**, via `color_backend` in `local/settings.json`, or via the `VICTORIA_COLOR_BACKEND` environment variable; `auto` prefers Matugen and falls back to Wallust.

## Monitor detection

In full installation and `--config-only`, `monitor.conf` is generated from `/sys/class/drm` and the modes advertised by the driver via libdrm. It also works from the TTY, without sudo, without starting a graphical session, and without changing hardware during the query. When available, it uses the preferred resolution and the highest refresh rate advertised for that resolution. It does not create custom modes.

Screens are placed side by side at scale 1 with positive coordinates; the laptop's internal display comes first, followed by connectors in alphabetical order. Physical order cannot be detected from the cable. To change position, resolution, refresh rate, rotation, or scale, add a complete per-screen rule in `~/.config/mango/local/monitor.conf`. Personal rules take precedence and are preserved across updates.

To inspect the result without writing anything:

```bash
python3 ~/.config/mango/scripts/monitors.py
```

To detect again after changing monitors:

```bash
python3 ~/.config/mango/scripts/monitors.py --output ~/.config/mango/monitor.conf
```

The command only replaces files marked as generated. Save manual changes in `local/monitor.conf`; the detector does not modify that file. There is no continuous detection service.

Without access to GPU modes, detection uses the names and sizes available in sysfs to position the screens, leaving the mode/refresh rate to Mango. Without readable outputs, it keeps the compositor's default behavior. Connectors with duplicate names on different GPUs require manual rules. The installer does not change GPU permissions to work around these limitations.

## Cursor

The default is `Animated-Mew-Cursor`, bundled and installed in both modes. If the previous cursor is available in `themes/`, `~/.local/share/icons`, `~/.icons`, or `/usr/share/icons`, your selection is preserved. A missing cursor is replaced by the bundled theme, keeping `config.conf`, `env.conf`, and `autostart.sh` consistent. Full installation also adjusts the cursor in GTK settings; settings mode keeps existing GTK preferences.

## Diagnostics and validation

`./install.sh --diagnose` is read-only. It returns 1 if components are missing, with instructions to fix them. It checks files and commands; it does not replace a graphical session test.

`python3 -m unittest discover -s tests -v` runs isolated tests without installing packages. Tests using real Zsh, Wallust, and Matugen require those binaries; CI installs the ones available. To validate Mango on your machine, run `mango -c ~/.config/mango/config.conf -p` before restarting the session.

## Optional future improvements

- A menu to restore a chosen backup, showing the affected files first.
- Light/full profiles for machines with different resources.
- A gallery of real screenshots with different wallpapers to compare palettes.

These ideas are not enabled; they can be evaluated separately after testing this version.
