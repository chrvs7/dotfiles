#!/usr/bin/env bash
# Copy the win11 VM disk to ~/vm-backups/win11-clean.qcow2. Refuses unless the VM is shut off.
# Uses sudo because libvirt keeps the disk image root-owned (mode 600).
set -euo pipefail
URI=qemu:///system
VM=win11
SRC=/var/lib/libvirt/images/win11.qcow2
DEST_DIR="$HOME/vm-backups"
DEST="$DEST_DIR/win11-clean.qcow2"

state=$(virsh -c "$URI" domstate "$VM")
if [[ "$state" != "shut off" ]]; then
  echo "Refusing: $VM is '$state'. Shut Windows down first (Start > Power > Shut down)." >&2
  exit 1
fi

mkdir -p "$DEST_DIR"
if [[ -e "$DEST" ]]; then
  read -rp "$DEST already exists. Overwrite it? [y/N] " ans
  [[ "$ans" == [yY] ]] || { echo "Cancelled."; exit 1; }
fi

echo "Copying $SRC -> $DEST (sudo needed to read the image)..."
sudo cp --reflink=never --sparse=always "$SRC" "$DEST.tmp"
sudo chown "$(id -u):$(id -g)" "$DEST.tmp"
mv -f "$DEST.tmp" "$DEST"
qemu-img check -q "$DEST" && echo "Backup OK: $DEST ($(du -h "$DEST" | cut -f1) used on disk)"
