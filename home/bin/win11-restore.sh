#!/usr/bin/env bash
# Overwrite the win11 VM disk with ~/vm-backups/win11-clean.qcow2. Refuses unless the VM is shut off,
# and asks for confirmation first. Uses sudo because the live image is root-owned.
set -euo pipefail
URI=qemu:///system
VM=win11
DEST=/var/lib/libvirt/images/win11.qcow2
SRC="$HOME/vm-backups/win11-clean.qcow2"

[[ -f "$SRC" ]] || { echo "No backup found at $SRC" >&2; exit 1; }
qemu-img check -q "$SRC" || { echo "Backup $SRC failed qemu-img check; not restoring." >&2; exit 1; }

state=$(virsh -c "$URI" domstate "$VM")
if [[ "$state" != "shut off" ]]; then
  echo "Refusing: $VM is '$state'. Shut it down first." >&2
  exit 1
fi

echo "This will REPLACE the current Windows VM disk:"
echo "  $DEST"
echo "with the backup from $(date -r "$SRC" '+%Y-%m-%d %H:%M'):"
echo "  $SRC"
echo "Everything done in the VM since that backup will be lost."
read -rp "Type 'restore' to continue: " ans
[[ "$ans" == "restore" ]] || { echo "Cancelled."; exit 1; }

sudo cp --reflink=never --sparse=always "$SRC" "$DEST.tmp"
sudo chown root:root "$DEST.tmp"
sudo chmod 600 "$DEST.tmp"
sudo mv -f "$DEST.tmp" "$DEST"
echo "Restored. Start the VM from the 'Windows 11 VM' launcher."
