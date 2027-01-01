#!/usr/bin/env bash
# Link everything under ./home into $HOME, then apply the KDE settings that
# can't be symlinked (KDE rewrites those files itself).
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="$repo/home"

# 1. Symlink files. An existing real file is moved to <name>.bak first.
while IFS= read -r -d '' f; do
    rel="${f#"$src"/}"
    dest="$HOME/$rel"
    mkdir -p "$(dirname "$dest")"
    if [[ -L "$dest" && "$(readlink "$dest")" == "$f" ]]; then
        continue
    fi
    if [[ -e "$dest" || -L "$dest" ]]; then
        mv -v "$dest" "$dest.bak"
    fi
    ln -sv "$f" "$dest"
done < <(find "$src" \( -type f -o -type l \) -print0)

# 2. Spectacle: take the screenshot as soon as the region drag is released.
#    Without this, a drag followed by a click or Esc saves nothing.
kwriteconfig6 --file spectaclerc --group General --key useReleaseToCapture true
kwriteconfig6 --file spectaclerc --group General --key clipboardGroup PostScreenshotCopyImage

# 3. Global shortcuts.
#    Print      -> screenshot-region
#    Ctrl+PgUp  -> obs-save-replay
#    Spectacle's own launcher moves to Meta+Shift+S so it doesn't grab Print.
sc=kglobalshortcutsrc
kwriteconfig6 --file $sc --group services --group net.local.spectacle.desktop       --key _launch "Print"
kwriteconfig6 --file $sc --group services --group net.local.obs-save-replay.desktop --key _launch "Ctrl+PgUp"
kwriteconfig6 --file $sc --group services --group org.kde.spectacle.desktop         --key _launch "Meta+Shift+S"

# 4. KWin window rule: no title bar or frame on the win11 VM viewer.
rule=win11-viewer-noborder
kw() { kwriteconfig6 --file kwinrulesrc --group $rule --key "$@"; }
kw Description "Windows 11 VM viewer: no title bar or frame"
kw decorationpolicy none
kw decorationpolicyrule 2
kw wmclass win11-viewer
kw wmclassmatch 1
order=$(kreadconfig6 --file kwinrulesrc --group General --key Order)
if [[ ",$order," != *",$rule,"* ]]; then
    kwriteconfig6 --file kwinrulesrc --group General --key Order "${order:+$order,}$rule"
fi

# 5. fish: put ~/.local/bin on PATH (a universal variable, so it isn't in config.fish).
if command -v fish >/dev/null; then
    fish -c 'fish_add_path -U ~/.local/bin' || true   # exits 1 if already there
fi

# 6. Dolphin: show previews (video thumbnails etc.) in every folder.
#    Dolphin keeps its view settings in an xattr on this directory.
vp="$HOME/.local/share/dolphin/view_properties/global"
attr='user.kde.fm.viewproperties#1'
mkdir -p "$vp"
if props=$(getfattr --only-values -n "$attr" "$vp" 2>/dev/null) && [[ "$props" == *PreviewsShown=false* ]]; then
    setfattr -n "$attr" -v "${props/PreviewsShown=false/PreviewsShown=true}"$'\n' "$vp"
fi

mkdir -p "$HOME/vm-setup"   # win11-open.sh logs the viewer's errors here
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

cat <<'EOF'

Done. Log out and back in so KDE loads the shortcuts.
(KWin keeps shortcuts in memory and can overwrite kglobalshortcutsrc while
you're logged in; if a key does nothing after re-login, set it once in
System Settings > Shortcuts.)
EOF
