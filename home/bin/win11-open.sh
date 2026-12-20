#!/usr/bin/env bash
# Start the win11 VM, open it in a borderless viewer window, and shut Windows down cleanly
# when that window is closed, so the VM only runs while its window is open.
URI=qemu:///system
VM=win11
note() { notify-send -i virt-manager "Windows 11 VM" "$1"; }

# Only one launcher at a time: a second one would shut the VM down when its own window closed.
# The launcher holds the lock until Windows has fully shut down. The phase file says whether its
# window is open ("viewer") or it is waiting for Windows to shut down ("shutdown").
RUN=${XDG_RUNTIME_DIR:-/tmp}
PHASE=$RUN/win11-open.phase
exec 9>"$RUN/win11-open.lock"
if ! flock -n 9; then
  if [[ $(cat "$PHASE" 2>/dev/null) == shutdown ]]; then
    note "Windows is still shutting down; it will open again when that's done."
    flock -w 150 9 || { note "Windows is taking too long to shut down. Try again in a minute."; exit 1; }
  else
    note "Already open."; exit 0
  fi
fi
echo viewer >"$PHASE"

state=$(virsh -c "$URI" domstate "$VM" 2>&1) || { note "Can't reach libvirt: $state"; exit 1; }
case "$state" in
  "shut off"|crashed) virsh -c "$URI" start "$VM" >/dev/null ;;
  paused)             virsh -c "$URI" resume "$VM" >/dev/null ;;
esac

# win11-viewer.py: a borderless window that holds only the VM's screen, and closes on its own when
# Windows shuts down. If it can't connect, fall back to virt-viewer's ordinary window.
if ! "$HOME/bin/win11-viewer.py" 2>>"$HOME/vm-setup/win11-viewer.log" 9>&-; then
  note "The borderless viewer couldn't connect; opening the normal viewer instead."
  # --attach: the display has no network listener, so connect through libvirt.
  # --reconnect: keep the window across guest reboots (e.g. during Windows setup and updates).
  virt-viewer --connect "$URI" --attach --wait --reconnect "$VM" 9>&-
fi

# Window closed: ask Windows to shut down (the same as pressing the power button).
echo shutdown >"$PHASE"
[[ $(virsh -c "$URI" domstate "$VM") == running ]] || exit 0
virsh -c "$URI" shutdown "$VM" >/dev/null
# Keep the lock until Windows is off: opening the VM again meanwhile waits for this, then starts it fresh.
for _ in $(seq 120); do
  [[ $(virsh -c "$URI" domstate "$VM") == "shut off" ]] && exit 0
  sleep 1
done
# Not forced off, so unsaved work in Windows is never lost.
note "Windows hasn't shut down after 2 minutes. Check on it in virt-manager, or force it off with: virsh -c $URI destroy $VM"
