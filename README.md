# dotfiles

KDE Plasma 6 (Wayland) setup on CachyOS.

## What's here

Everything in `home/` mirrors its place under `~` and is symlinked there.

| Thing | Files |
|---|---|
| **Print** → region screenshot, saved to `~/Pictures/Screenshots`, copied to the clipboard, notification with Open / Show in folder | `.local/bin/screenshot-region`, `.local/share/applications/net.local.spectacle.desktop` |
| **Ctrl+PgUp** → save OBS replay buffer to `~/Videos/Clips` | `.local/bin/obs-save-replay`, `.local/share/applications/net.local.obs-save-replay.desktop` |
| OBS starts at login, in the tray, with the replay buffer running | `.config/autostart/com.obsproject.Studio.desktop` |
| Windows 11 VM: "Windows 11 VM" launcher, `winvm` from a terminal, borderless viewer, disk backup/restore | `bin/win11-*.sh`, `bin/win11-viewer.py`, `.local/bin/winvm`, `.local/share/applications/win11.desktop` |
| `winboot`: reboot straight into the dual-boot Windows (fish) | `.config/fish/functions/winboot.fish` |
| Shells | `.bashrc`, `.config/fish/config.fish` (both load CachyOS's defaults) |
| fastfetch | `.config/fastfetch/config.jsonc` |
| git name/email (GitHub no-reply address) | `.config/git/config` |

`install.sh` also applies a few settings through `kwriteconfig6` instead of symlinks, because KDE rewrites those files itself:

- the Spectacle option `useReleaseToCapture=true`
- global shortcuts: Print, Ctrl+PgUp, and Meta+Shift+S for Spectacle's own launcher
- the KWin window rule that removes the frame from the VM viewer
- `~/.local/bin` on fish's PATH

## Install

```sh
git clone https://github.com/chrvs7/dotfiles ~/dotfiles
~/dotfiles/install.sh
```

Any existing file gets moved to `<name>.bak` before it's linked, and running the script again is safe. Log out and back in afterwards.

Packages: `spectacle wl-clipboard libnotify obs-studio obs-cmd jq fastfetch`, plus for the VM: `libvirt qemu-desktop virt-viewer python-gobject spice-gtk libvirt-python`.

The `.desktop` files have `/home/chris/...` hard-coded, because `Exec=` doesn't expand `$HOME`.

## Not in the repo (on purpose)

- `~/.gitconfig`: machine-local. It only holds the `gh` credential helper (`gh auth setup-git`).
- `fish_variables`, KDE `*rc` files, OBS settings: their apps rewrite them all the time.
- The VM itself: the libvirt domain XML and the setup scripts live in `~/vm-setup`, and the disk image is in `/var/lib/libvirt/images`.

Set up by hand:

- **OBS**
  - Tools → WebSocket Server Settings: enable the server. The script reads the port and password from OBS's config, so nothing secret is in this repo.
  - Replay Buffer: on, with the recording path set to `~/Videos/Clips`.
  - Screen Capture (PipeWire) source. Only start OBS from the autostart entry or the app launcher, **never from a terminal**. The screen-share permission is saved under the app ID of whatever launched OBS, so a terminal launch makes the picker come back at every boot.
- **Main monitor** (Samsung G40B on DP-2). If it's dim in SDR, turn off HDR *and* Wide Color Gamut:
  `kscreen-doctor output.DP-2.hdr.disable output.DP-2.wcg.disable`

## Troubleshooting

- A shortcut is mapped but pressing it does nothing (Plasma 6): kglobalaccel marked it inactive. Re-set the key in System Settings → Shortcuts, or log out and back in.
- Clip key fails: check `~/.local/state/obs-save-replay.log`. The usual cause is OBS starting in Safe Mode, which turns WebSockets off. The autostart entry passes `--disable-shutdown-check` to prevent that.
- VM viewer won't open: check `~/vm-setup/win11-viewer.log`. `win11-open.sh` falls back to plain virt-viewer.
