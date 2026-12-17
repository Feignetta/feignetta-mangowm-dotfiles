# Victoria's MangoWM Dotfiles

A wallpaper-colored Wayland desktop built around [Mango](https://github.com/mangowm/mango). One [Quickshell](https://quickshell.org) process draws the bar, Control Center, settings app, launcher, clipboard history, notifications, on-screen indicators and lock screen, and every piece follows the palette that [Wallust](https://codeberg.org/explosion-mental/wallust) extracts from your wallpaper.

<p align="center">
  <a href="https://www.youtube.com/watch?v=9XtCS1BspUQ">
    <img src="https://i.ytimg.com/vi/9XtCS1BspUQ/maxresdefault.jpg" alt="Showcase" width="900">
  </a>
  <br>
  <a href="https://www.youtube.com/watch?v=9XtCS1BspUQ"><strong>▶Showcase</strong></a>
</p>


> **Screen sharing:** background blur is disabled to avoid a SceneFX capture crash. Animations and shadows remain available. See [screen-sharing compatibility](#screen-sharing-compatibility).

## Contents

- [Highlights](#highlights)
- [Before you install](#before-you-install)
- [Installation](#installation)
- [First login](#first-login)
- [The desktop](#the-desktop)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Wallpapers and colors](#wallpapers-and-colors)
- [Update an existing installation](#update-an-existing-installation)
- [Personal configuration](#personal-configuration)
- [Scripting the shell](#scripting-the-shell)
- [Troubleshooting](#troubleshooting)
- [Backups and recovery](#backups-and-recovery)
- [Project structure and development](#project-structure-and-development)

## Highlights

- **Everything themed by the wallpaper:** Mango borders, the Quickshell UI, Waybar, Rofi/Fuzzel, wlogout, Fish, Kitty, GTK, Qt (Kvantum) and Spotifast update together when you pick a wallpaper.
- **Control Center:** Wi-Fi and Bluetooth lists, Do Not Disturb, night light (always on or scheduled), keep awake, visual performance, power profile, focus mode, notification history, volume, media and capture tools.
- **Victoria Settings:** profile picture, appearance with a live preview, bar, notifications, keyboard and mouse, lock and idle timers, a setup wizard with 35 keyboard layouts plus a second layout to switch to, a searchable shortcut list and desktop health checks.
- **Launcher and clipboard:** fuzzy app search with a built-in calculator, and clipboard history with image thumbnails.
- **Per-monitor wallpapers:** the picker applies to the monitor it was opened on, with optional automatic rotation.
- **Light on resources:** the whole shell renders in software and idles around 110 MB; audio and notifications come from native services instead of polling.

## Before you install

### Supported systems

| Distribution | Init systems | Support |
| --- | --- | --- |
| Arch, Artix, CachyOS | `systemd`, `dinit`, `openrc`, `runit`, `s6` | Primary targets |
| EndeavourOS and other pacman-based distributions | `systemd` (or auto-detected) | Installer support; results depend on the distribution |
| Fedora | `systemd` | Experimental; package coverage is best-effort |
| NixOS | `systemd` (declarative) | Experimental; generates `~/mango-nixos-snippet.nix` for you to integrate and rebuild |

Full installations have not been validated on every listed distribution. Automated tests cover configuration and installer behavior, not every package build, login manager or hardware combination.

### Requirements

- Git, Bash and **Python 3.11 or newer** available before running the installer.
- A normal user account with access to `sudo` for the full installation.
- An internet connection and an interactive terminal for the full installation.
- Quickshell **0.3.2 or newer**, built against the installed Qt version (the installer pulls it in).

The installer offers an AUR helper on Arch-based systems if neither `yay` nor `paru` is available.

### What installation changes

The full installer installs packages, deploys user configuration, sets up desktop services and offers login-manager and theme choices. On Arch-based systems it performs a full `pacman -Syu` upgrade. Artix may require enabling Arch's `extra` repository; the installer asks before adding it.

Backups are created before configuration deployment. Read the prompts, especially those for Ly, hiding other login sessions, GRUB, switching the default shell to Zsh and optional applications. The managed terminal configuration uses Zsh with Powerlevel10k; existing `~/.zshrc` content is preserved around a marked source block.

**Run the installer as your normal user, not with `sudo ./install.sh`.** It requests elevated privileges when needed.

## Installation

### 1. Download the repository

Keep the checkout **outside `~/.config/mango`**. That directory is the installed desktop configuration, not the source checkout.

```bash
mkdir -p ~/src
cd ~/src
git clone https://github.com/kohagizpk/victoria-mangowm-dotfiles.git
cd victoria-mangowm-dotfiles
```

### 2. Preview the installation

```bash
./install.sh --dry-run
```

This prints the plan without installing packages or changing files.

### 3. Run the installer

```bash
./install.sh
```

Follow the prompts to choose your keyboard layout, optional applications, browser and startup preferences. The installer then:

1. Detects your distribution and init system.
2. Backs up affected configuration and installs the required packages.
3. Deploys the desktop to `~/.config/mango` and the relevant application directories.
4. Creates `~/Pictures/Wallpapers` (seeded with the bundled wallpapers), detects monitors and configures themes and the wallpaper hook.
5. Offers optional login-manager, Zsh + Powerlevel10k and bootloader setup.
6. Generates the initial color palette and reports missing components.

If a step fails, read the error and the backup path before rerunning the installer.

### Installation modes

Run these commands from the repository checkout:

| Command | Purpose |
| --- | --- |
| `./install.sh` | Full interactive installation, including packages and system integration |
| `./install.sh --config-only` | Back up and deploy dotfiles without installing packages or changing system services |
| `./install.sh --diagnose` | Read-only dependency and configuration checks |
| `./install.sh --dry-run` | Preview the full installation plan |
| `./install.sh --config-only --dry-run` | Preview configuration deployment |
| `./install.sh --help` | Show available options |

Use the full installer on a fresh machine. Configuration-only mode expects the desktop dependencies to be installed already.

### Distribution notes

- **Arch-based & Artix:** automatically detects `systemd`, `dinit`, `openrc`, `runit` and `s6`. On non-systemd systems it installs the matching `elogind-<init>`, `ly-<init>` and `power-profiles-daemon-<init>` packages, enables `elogind` (required by Mango via `libseat`) and applies the `ly-dinit` console fix when running `dinit`. On Artix, it also offers `artix-archlinux-support` and Arch's `[extra]` repository.
- **Fedora:** adds the [Terra](https://terra.fyralabs.com) repository (where `mangowm` is packaged), installs packages best-effort via `dnf`, downloads **JetBrainsMono Nerd Font** to `~/.local/share/fonts` (so bar/launcher icons render properly), and offers the `swaylock-effects` COPR. Any package unavailable on your Fedora release is reported at the end without aborting.
- **NixOS:** never runs imperative package installs or edits `/etc/grub.d`. Running `./install.sh` writes `~/mango-nixos-snippet.nix` with the required packages and declarative services (`pipewire`, `networkmanager`, `bluetooth`, `polkit`) plus `mangowm` flake instructions, and then offers to deploy your user dotfiles:
  1. Run `./install.sh` to generate `~/mango-nixos-snippet.nix` (and optionally deploy dotfiles right away).
  2. Merge `~/mango-nixos-snippet.nix` into your `flake.nix` / `configuration.nix` and run `sudo nixos-rebuild switch`.
  3. If you skipped file deployment in step 1, run `./install.sh --config-only` and `./install.sh --diagnose`.

## First login

Log out of your current desktop and select **Mango** in your login manager.

- **Victoria Settings** opens on the first login with the **Setup** page: keyboard, displays and default apps. Display changes have a 20-second confirmation, so an unusable layout reverts by itself. Turn off **Open Settings automatically at login** when you are done.
- Pick a wallpaper with **Super + F** (hyprquickpaper, on the focused monitor) or **Super + Ctrl + F** (thumbnail grid). Colors update everywhere.
- Set a profile picture in **Settings → Profile**.
- Open the **Control Center** with **Super + C** or the sliders icon on the bar.

`Super` usually means the Windows key. Interface text uses English; keyboard layout and timezone are independent.

## The desktop

### Bar

Workspace tags, microphone and volume (live from PipeWire; scroll to change, right-click for the mixer), CPU/memory/temperature, the tray, the network, the keyboard layout (when you have two), weather (opt-in), now playing with an audio visualizer, a recording timer, notifications, the clock (right-click for the calendar) and the Control Center. Right-click the song for the media player. Esc closes any popup.

### Control Center — `Super + C`

| Section | What it does |
| --- | --- |
| **Wi-Fi, Bluetooth** | Toggle with a click; the arrow lists networks or devices. Connect, enter a Wi-Fi password, pair, see device battery |
| **Quick toggles** | Do Not Disturb, night light, keep awake (pauses idle actions), visual performance, power profile, focus mode |
| **Notifications** | History with actions; clear one or all |
| **Sound** | Output and microphone volume, shortcuts to the full mixers |
| **Media** | Compact player; long titles scroll |
| **Capture** | Region, window or screen screenshots, annotate with Swappy, record the screen with desktop audio |
| **Quick actions** | Wallpaper picker, random wallpaper, clipboard, apps, screens off, suspend, restart and shut down (both ask for a second click) |

The Quickshell Control Center is the default. When the Waybar fallback is active, **Super + C** opens the Rofi menu instead: Wi-Fi, Bluetooth (bluetui), audio devices, hardware power profiles, screen off and suspend. Both bars show Ethernet when an Ethernet interface has an address, otherwise a Wi-Fi online or offline glyph; hover it for the interface, address and SSID.

### Victoria Settings — `Super + ,`

| Page | Contents |
| --- | --- |
| **Profile** | Display name and profile picture (from `~/Pictures/Avatars`, your Pictures, your wallpapers or any file). Saved as `~/.face` |
| **Appearance** | Profiles, palette source (wallpaper or a fixed accent), spacing, borders, corners, opacity, text size, animations, wallpaper rotation and night light, with a live preview |
| **Bar & clock** | Position, margin, modules, 24-hour clock, seconds, date format (31/12 with Monday first, or US 12/31 with Sunday first), weather |
| **Notifications** | Corner, duration, width, images |
| **Keyboard & mouse** | Pointer size, focus follows mouse, touchpad, key repeat |
| **Lock & idle** | Lock, screens off and suspend timers |
| **Setup** | 35 keyboard layouts and an optional second layout with its switch shortcut, display arrangement and scale, terminal shortcut |
| **Shortcuts** | Searchable list of the bindings Mango actually loaded |
| **Health** | Dependency and configuration checks with one-click repairs |

Appearance, bar, notification, input and idle changes stay in a draft until you press **Apply**.

### Launcher, clipboard and capture

- **Launcher — `Super + D`:** fuzzy search over installed apps, most-used first. Type a calculation such as `12*4` and press Enter to copy the result.
- **Clipboard — `Super + V`:** cliphist history with image thumbnails; Enter copies, Delete removes an entry.
- **Screenshots:** `Super + Shift + S` captures a region. The Control Center adds window, screen and annotate. Files go to `~/Pictures/Screenshots` and are copied to the clipboard.
- **Recording:** from the Control Center, saved to `~/Videos/Recordings` (needs `wf-recorder`). Click the timer on the bar to stop.

### Notifications, indicators and lock screen

- **Notifications** appear in the corner chosen in Settings, with app icons, images and action buttons. Do Not Disturb holds normal notifications in the history; critical ones still show.
- **On-screen indicators** show volume, microphone mute, brightness and keyboard-layout changes.
- **Lock screen — `Super + L`:** clock, wallpaper, profile picture and media controls; enter your login password. Idle and suspend lock with it too.

### Idle, focus and performance

Automatic idle actions start disabled; configure them in **Settings → Lock & idle**. A managed swayidle instance still locks before system sleep, and screens turned off by idle wake on the first input. **Keep awake** in the Control Center pauses idle actions until you turn it off.

**Visual performance** (Control Center or **Super + Shift + P**) disables desktop effects without changing your saved appearance. **Power profile** changes the hardware's energy policy when power-profiles-daemon supports it. **Focus mode** (**Super + Shift + F**) enables Do Not Disturb and hides secondary bar modules; leaving it restores the previous notification state.

See the [desktop controls guide](docs/desktop-controls.md) for more detail.

### Resource usage

The shell runs with Qt's software scene graph, which uses far less memory than OpenGL for a mostly static UI. Audio comes from Quickshell's PipeWire service and notifications from its own notification server, so nothing polls `pactl` or `swaync-client`; the system sampler spawns at most one short command every 15 seconds. Cava runs only while something is playing. When the bar is Quickshell, SwayNC and SwayOSD are not started.

XWayland persistence is disabled: after the next login, it can exit when the last X11 client closes. Local overrides can restore `xwayland_persistence=1`.

### Waybar fallback

Waybar, Rofi, SwayNC, SwayOSD and Hyprlock remain installed as the fallback desktop. The default bar uses Quickshell 0.3.2+, with native QML media, audio and calendar popups. It reads the same wallpaper palette (`waybar/colors.css`); no second palette generator is needed. Mango tags use `mmsg watch all-tags`; media and tray use Quickshell services. Settings (visibility, clock, position, margin and focus mode) remain in Victoria Settings. Right-click audio/microphone, music or clock for the respective popup; Esc closes it.

```sh
bash ~/.config/mango/scripts/bar-switch.sh waybar
bash ~/.config/mango/scripts/bar-switch.sh quickshell
```

Keybindings keep working on both: `scripts/victoria-open.sh` opens the Quickshell panel, or the GTK/Rofi tool when the bar is Waybar.

## Keyboard shortcuts

These are the defaults. Existing custom bindings are preserved during configuration-only updates; use **Super + F1** to see the bindings actually loaded on your machine.

| Shortcut | Action |
| --- | --- |
| Super + D | App launcher |
| Super + C | Control Center |
| Super + comma | Victoria Settings |
| Super + F1 | Shortcut guide |
| Super + Enter | Terminal |
| Super + E | File manager |
| Super + A | Reload the wallpaper color palette |
| Super + Shift + A / Super + S | Discord / Spotify, if enabled |
| Super + Ctrl + F | Wallpaper thumbnail grid (Quickshell overlay, Rofi fallback) |
| Super + Ctrl + E | Emoji picker (Rofi + rofimoji) |
| Super + Ctrl + Shift + F | Toggle fake fullscreen |
| Super + V | Clipboard history |
| Super + F | Wallpaper picker (on the focused monitor) |
| Super + Shift + S | Region screenshot |
| Super + L | Lock screen |
| Super + Esc | Power menu (Vim navigation: `h`/`j`/`k`/`l` or arrows, Enter selects) |
| Super + Shift + P | Toggle visual performance |
| Super + Shift + F | Toggle focus mode |
| Super + 1–9 | Switch workspace/tag |
| Alt + 1–9 | Move the focused window to a tag |
| Alt + H/J/K/L | Focus window left/down/up/right (Vim-style) |
| Alt + Shift + H/J/K/L | Swap focused window left/down/up/right (Vim-style) |
| Super + W / Super + Q | Close the focused window |
| Alt + F | Toggle fullscreen |
| Alt + A | Toggle floating |
| Alt + Tab | Window overview |
| Super + left/right mouse drag | Move / resize a window |
| Alt + R | Reload Mango configuration |
| Alt + M | Leave the Mango session |

With two keyboard layouts, the switch shortcut chosen in Setup (Alt + Shift by default) changes layout; the bar shows the active one.

## Wallpapers and colors

**Your wallpapers live in `~/Pictures/Wallpapers`.** Drop images there and they appear in the picker.

[hyprquickpaper](https://github.com/ujjalsigdel/hyprquickpaper) (vendored in `config/hyprquickpaper/`, MIT) opens on the focused monitor and applies the wallpaper **only to that monitor**, so each screen can have its own image. **Super + F** opens its selector; **Super + Ctrl + F** opens the thumbnail grid (Quickshell overlay, Rofi fallback) with `h`/`j`/`k`/`l` or arrow-key navigation, Enter to apply and Esc to close. Every pick runs `scripts/theme-reload.sh`, which generates the palette with **Matugen** (Material You) and falls back to **Wallust** when Matugen is unavailable. Choose `auto`, `matugen` or `wallust` under **Victoria Settings → Personalize → Color engine**, or set `color_backend` in `~/.config/mango/local/settings.json` (the `VICTORIA_COLOR_BACKEND` environment variable overrides both). `auto` prefers Matugen when installed and falls back to Wallust. **Settings → Appearance → Change automatically** rotates a random wallpaper on every monitor at the interval you choose.

A background watcher also regenerates colors when the wallpaper changes outside Waypaper or hyprquickpaper (for example with a bare `awww img`); it debounces rapid changes and skips work when the palette already matches. Black-and-white wallpapers automatically use Matugen's monochrome scheme, so they stay neutral instead of inheriting a color tint. Matugen uses each wallpaper's dominant color by default; a different source can be pinned per wallpaper in `~/.config/mango/local/wallpaper-themes.json` (for example `{"wallpaper.jpg": {"source": "fallback"}}`). A second low-priority watcher precomputes palettes for existing and newly added wallpapers, so switching to a known image skips Matugen/Wallust and updates almost immediately. If color generation fails, the previous palette stays active and a desktop notification points to `~/.cache/wallust/victoria.log`.

One hook updates Mango borders, the Quickshell UI, Waybar, Rofi/Fuzzel menus, SwayNC, wlogout (including icons), Zsh/Powerlevel10k, Fish, Kitty, GTK3/GTK4, Neovim, Yazi, Cava, Btop, Bottom, Tmux, Fastfetch, Spotifast and supported Qt themes. The Rofi launcher and emoji picker use the Zenities layout with a fixed black-and-white palette, so they deliberately stay monochrome while the rest of the desktop follows the wallpaper. Existing Vencord/Vesktop installations can receive matching QuickCSS; enable QuickCSS in the client.

Managed terminal application files are backed up once under `~/.local/state/victoria/theme-originals` before their first palette edit. Yazi, Cava and Btop keep their user settings; only the managed palette blocks or theme files are replaced. Neovim gets a `victoria` colorscheme and reloads it in already-running instances. Qt 5 and Qt 6 use `qt5ct`/`qt6ct` with the Kvantum style and no competing custom palette.

For native Linux Spotifast, select **Victoria Wallust** under **Settings → Appearance → Theme** once. The generated regular file is `~/.config/spotifast/themes/Victoria Wallust.json`; later wallpaper changes update it automatically, including while music plays. Run `spotifast reload-themes` if it does not appear immediately. Disable **Colour from album art** to keep pages in the wallpaper palette. This themes the main window; Winamp skins are separate. See the [Spotifast custom themes documentation](https://spotifast.rocks/settings-and-files/#custom-themes).

Matugen templates live in `config/matugen/templates/` and use Material You tokens such as `{{colors.primary.default.hex}}` and `{{colors.surface_container.default.hex}}`. The Wallust fallback uses **Wallust 4.x syntax**; the helper detects **Wallust 3.x** and translates its rendering options without rewriting the source configuration. Both engines render into a staging directory and are validated before replacing the active palette. CI tests the real Wallust 3.5.1 and Matugen 4.2.0 renderers; local validation also covers Wallust 4.1.0-alpha.

GTK uses **Materia-dark-compact**. Qt applications use **Kvantum** with a generated **VictoriaWallustDark** theme based on MateriaDark. Some applications need reopening after a theme change; Flatpak applications and Libadwaita may not follow the host theme exactly.

## Update an existing installation

Update the source checkout, then deploy the configuration:

```bash
cd ~/src/victoria-mangowm-dotfiles
git pull --ff-only
./install.sh --config-only --dry-run
./install.sh --config-only
./install.sh --diagnose
```

If Git reports local changes or diverged history, resolve them before updating; do not discard your work just to force the pull.

Configuration-only updates preserve personal overrides, existing bindings and values you changed directly in `config.conf` (including options not present in the checkout), while applying managed migrations (for example, moving the old Rofi, clipboard and settings bindings to the Quickshell panels and routing the power menu through the Vim-navigable menu). They also update managed styles and theme integration. Bundled `config/nvim/` and `config/tmux/` defaults are seeded into `~/.config/nvim/` and `~/.config/tmux/` on first install; an existing Neovim `init.lua` or Tmux config (including a legacy `~/.tmux.conf`) is preserved. They **do not install newly required packages**; check `./install.sh --diagnose` and use the full installer when something is missing. This version needs `quickshell`, `qt6-5compat`, `imagemagick`, `jq`, `zenity`, `swappy`, `wf-recorder`, `waypaper`, `rofimoji`, `matugen` or `wallust`, and `zsh` for the Zsh prompt.

## Personal configuration

Keep custom changes in `~/.config/mango/local/`:

| File | Purpose |
| --- | --- |
| `input.conf` | Keyboard layouts and repeat settings (Setup writes a marked block here) |
| `monitor.conf` | Monitor positions, resolution, rotation and scale |
| `custom.conf` | Personal compositor options; Settings maintains a marked block here |
| `settings.json` | Saved preferences managed by Victoria Settings |
| `autostart.sh` | Extra personal startup commands |
| `performance.conf` | Generated visual-performance override; do not use for permanent preferences |

Other personal data: wallpapers in `~/Pictures/Wallpapers`, terminal logo images in `~/Pictures/Fastfetch` (a random one shows in every new terminal; with none, the distro logo), avatar candidates in `~/Pictures/Avatars`, the profile picture in `~/.face`, quick settings (night light, weather, rotation) in `~/.local/state/victoria/quick.json`.

Values changed directly in `config.conf` also survive configuration-only updates; new managed defaults are added around them.

Monitor detection uses available driver modes and does not invent refresh rates. It cannot infer your physical monitor arrangement. Detection runs during installation, not continuously; use Setup or personal monitor rules for your layout. Ambiguous connector names across multiple GPUs may need manual configuration.

Avoid editing generated color files. Change templates under `config/matugen/templates/` (or `config/wallust/templates/` for the fallback) in the source checkout instead.

**Weather is opt-in** (Settings → Bar & clock). It queries [wttr.in](https://wttr.in) every 30 minutes; that service sees your IP address and the city you enter.

## Scripting the shell

Everything in the Control Center can be driven from scripts and keybindings:

```bash
quickshell ipc -p ~/.config/mango/quickshell call bar <function> [arguments]
```

| Function | Effect |
| --- | --- |
| `controlCenter`, `launcher`, `clipboard`, `settings <page>` | Open a panel |
| `volume <mic:true/false> <delta>`, `mute <mic>` | Change or mute output/microphone |
| `dnd <on>`, `nightLight <on>`, `caffeine <on>` | Quick toggles |
| `set <key> <json>`, `get <key>` | Quick settings, e.g. `set nightMode '"schedule"'` |
| `lock`, `lockStatus` | Lock the session, check the lock state |
| `quick` | Current state as JSON |

## Troubleshooting

Start with the read-only diagnostic:

```bash
./install.sh --diagnose
```

| Symptom | What to check |
| --- | --- |
| Missing program or control | Read the diagnostic output; configuration-only mode does not install dependencies |
| Colors do not update | Settings → Health → Refresh colors, or run the command below and inspect the Wallust log; check the selected color engine (Matugen or Wallust) in Settings |
| Bar shows nothing or crashes | Rebuild Quickshell after a Qt upgrade; it warns in `quickshell log -p ~/.config/mango/quickshell` |
| Screen recording does nothing | Install `wf-recorder` |
| Shut down or restart does nothing | A notification explains why. Usually another session is open (for example the text console that ran the installer): close it, or approve the password prompt from the polkit agent |
| Volume and microphone show "-" | PipeWire isn't running. On systemd distributions it is started by the user units (`systemctl --user status pipewire wireplumber`) |
| No CPU temperature on the bar | The machine exposes no CPU sensor (common in virtual machines); the module hides itself |
| Power profile has no Performance | The hardware or virtual machine doesn't offer it; power-profiles-daemon only lists supported profiles |
| No Compress/Extract in Nemo's menu | Install `nemo-fileroller` |
| Qt apps remain light | Confirm Kvantum and MateriaDark are installed, reopen the app and check its custom theme settings |
| Settings opens on every login | Disable **Open Settings automatically at login** in Settings → Setup |
| Incorrect monitor arrangement | Review Setup and `local/monitor.conf` |
| Screen sharing freezes | See the compatibility note below; do not re-enable background blur on affected setups |

Refresh the current wallpaper colors:

```bash
bash ~/.config/mango/scripts/theme-reload.sh
```

`wallust-reload.sh` remains as a compatibility wrapper. Palette logs are in `~/.cache/wallust/victoria.log`, or `$XDG_CACHE_HOME/wallust/victoria.log` when configured.

Check Mango configuration syntax before restarting your session:

```bash
mango -c ~/.config/mango/config.conf -p
```

### Stuck on the lock screen

If the shell ever stops while the session is locked, Mango keeps the screen locked on purpose. Switch to a text console (**Ctrl + Alt + F3**), log in and run:

```bash
WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) quickshell ipc -p ~/.config/mango/quickshell call bar unlock
```

If the shell is not running at all, start it with the same two variables (`bash ~/.config/mango/scripts/bar-launch.sh`) and unlock normally. Then return to the graphical session (usually **Ctrl + Alt + F1** or **F2**).

### Screen-sharing compatibility

[SceneFX issue #198](https://github.com/wlrfx/scenefx/issues/198) documents a capture failure with blur enabled. The portal can exit with `Invalid buffer damage coordinates`, interrupting sharing across applications.

For compatibility, Victoria disables compositor background blur in new installations, saved profiles and migrated overrides. The Settings switch explains this restriction. Animations and shadows remain available. This is a **workaround**, not an upstream repair; re-enabling blur requires verifying a fixed SceneFX version with your setup.

## Backups and recovery

User configuration backups are stored under:

```text
~/.local/state/victoria/backups/install-*
```

If `XDG_STATE_HOME` is set, the location is `$XDG_STATE_HOME/victoria/backups`. The installer prints the exact path. Relevant system changes have separate backup locations reported during installation.

To recover a configuration, close the affected application, inspect the backup and restore the specific files you need. Backups do not undo package upgrades, service changes, group membership or a changed login shell. There is no automatic update-and-rollback feature.

## Project structure and development

| Directory | Contents |
| --- | --- |
| `installer/` | Package selection, deployment (`deploy.py` maps source to runtime) and system integration |
| `config/quickshell/` | The desktop shell: bar, Control Center, Settings, launcher, clipboard, notifications, OSD, lock screen |
| `config/hyprquickpaper/` | Vendored wallpaper picker (MIT); Victoria's changes are listed in its `VICTORIA.md` |
| `config/` | Mango and application configuration templates |
| `scripts/` | Settings backend (`victoria_settings.py`, `victoria-cli.py`), themes, session controls, capture and launchers |
| `themes/`, `wallpapers/` | Bundled desktop assets |
| `tests/` | Isolated regression tests |
| `docs/` | Detailed desktop and maintenance guides |

Run checks from the source checkout:

```bash
python3 -m unittest discover -s tests -v
bash -n install.sh
./install.sh --dry-run
git diff --check
```

Tests use temporary directories rather than the real home configuration. Pillow is needed for cursor tests; the Zsh, Wallust and Matugen checks use those binaries when installed. GitHub Actions installs these test dependencies and runs the suite on pushes and pull requests. Full installation and graphical behavior still require testing on real hardware.

Further reading: [Desktop controls](docs/desktop-controls.md) · [Project layout](docs/project-layout.md) · [Maintenance guide, in Portuguese](docs/maintenance.md).

## Credits

Built with [Mango](https://github.com/mangowm/mango) and the work of its contributors, alongside [Quickshell](https://quickshell.org), [hyprquickpaper](https://github.com/ujjalsigdel/hyprquickpaper) by Ujjal Sigdel, Matugen, Wallust, Waypaper, awww, Waybar, Rofi/Fuzzel, SwayNC, Hyprlock, PipeWire and the Wayland desktop ecosystem.

Bundled themes and assets include [UltraGrub](https://github.com/YouStones/ultrakill-grub-theme), [Nerd Fonts](https://www.nerdfonts.com/), [Animated Mew Cursor](https://www.gnome-look.org/c/2326996), [Materia GTK](https://github.com/nana-4/materia-theme) and [Materia KDE](https://github.com/PapirusDevelopmentTeam/materia-kde), used with [Kvantum](https://github.com/tsujan/Kvantum).
