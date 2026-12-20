#!/usr/bin/env python3
"""Borderless viewer for the win11 VM: a window that holds only the VM's screen.

Move:   drag the thin top edge, or hold Meta (the Windows key) and drag anywhere.
Resize: drag a side, the bottom edge or a corner, or hold Meta and drag with the right mouse button.
        Windows changes its resolution to match the window, so its picture is never scaled
        (scaling every frame in software made KDE stutter). The window always opens at SIZE.
Close:  Alt+F4, or right-click the window in the taskbar and choose Close.
Volume: hold Alt and scroll anywhere over the window (or scroll on the edge) to change the VM's
        volume in 5% steps; Alt+middle-click mutes or unmutes it. Only the VM's own sound stream
        changes, not the desktop's, and KDE's volume popup shows the level.

Connects the same way as `virt-viewer --attach`: libvirt passes an open socket to the
display, which has no network listener. Exits with status 0 when the window is closed and
1 when it can't connect.
"""
import json
import os
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("SpiceClientGLib", "2.0")
gi.require_version("SpiceClientGtk", "3.0")
import libvirt
from gi.repository import Gdk, GLib, GObject, Gtk, SpiceClientGLib, SpiceClientGtk

# SPICE sessions and channels have their own connect() (to the VM), which hides GObject's
# connect() for signals: hook up their signals through this instead.
on = GObject.Object.connect

# The app id KDE sees: ~/.config/kwinrulesrc matches it to take the title bar away
# (KDE adds one even to a window that asks for none).
GLib.set_prgname("win11-viewer")

URI = "qemu:///system"
VM = "win11"
EDGE = 5  # pixels of resize edge around the VM's screen
VOLUME_STEP = 5  # percent per scroll notch
SIZE = (1600, 900)  # the window's size on opening, edge included; resizing it is not remembered

EDGES = {  # (left/right, top/bottom) -> GDK resize edge
    (-1, -1): Gdk.WindowEdge.NORTH_WEST, (0, -1): Gdk.WindowEdge.NORTH, (1, -1): Gdk.WindowEdge.NORTH_EAST,
    (-1, 0): Gdk.WindowEdge.WEST, (1, 0): Gdk.WindowEdge.EAST,
    (-1, 1): Gdk.WindowEdge.SOUTH_WEST, (0, 1): Gdk.WindowEdge.SOUTH, (1, 1): Gdk.WindowEdge.SOUTH_EAST,
}
CURSORS = {
    Gdk.WindowEdge.NORTH_WEST: "nw-resize", Gdk.WindowEdge.NORTH: "move",
    Gdk.WindowEdge.NORTH_EAST: "ne-resize", Gdk.WindowEdge.WEST: "w-resize",
    Gdk.WindowEdge.EAST: "e-resize", Gdk.WindowEdge.SOUTH_WEST: "sw-resize",
    Gdk.WindowEdge.SOUTH: "s-resize", Gdk.WindowEdge.SOUTH_EAST: "se-resize",
}


class Viewer:
    def __init__(self):
        self.status = 0
        self.conn = libvirt.open(URI)
        self.dom = self.conn.lookupByName(VM)
        self.display = None
        self.audio = None

        self.win = Gtk.Window(title="Windows 11")
        self.win.set_icon_name("virt-manager")
        self.win.set_decorated(False)
        self.win.set_default_size(*SIZE)
        self.win.connect("delete-event", self.on_close)

        # A black frame EDGE pixels wide around the VM's screen: dragging it resizes the window.
        self.frame = Gtk.EventBox()
        css = Gtk.CssProvider()
        css.load_from_data(b"eventbox { background-color: black; }")
        self.frame.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.frame.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK)
        self.frame.connect("motion-notify-event", self.on_frame_motion)
        self.frame.connect("button-press-event", self.on_frame_press)
        self.box = Gtk.Box()
        self.box.set_border_width(EDGE)
        self.frame.add(self.box)
        self.win.add(self.frame)

        self.session = SpiceClientGLib.Session()
        on(self.session, "channel-new", self.on_channel_new)
        gtk_session = SpiceClientGtk.GtkSession.get(self.session)
        gtk_session.set_property("auto-clipboard", True)  # share the clipboard both ways
        gtk_session.set_property("auto-usbredir", False)

        # See every mouse event before the VM's screen does, to catch Alt+scroll for volume.
        Gdk.event_handler_set(self.on_any_event)

    # --- connecting ---------------------------------------------------------------
    def open_fd(self):
        return self.dom.openGraphicsFD(0, libvirt.VIR_DOMAIN_OPEN_GRAPHICS_SKIPAUTH)

    def start(self):
        self.session.open_fd(self.open_fd())
        self.win.show_all()

    def on_channel_new(self, session, channel):
        # Every SPICE channel needs its own socket from libvirt.
        on(channel, "open-fd", lambda ch, _with_tls: ch.open_fd(self.open_fd()))
        if isinstance(channel, SpiceClientGLib.MainChannel):
            on(channel, "channel-event", self.on_main_event)
        elif isinstance(channel, SpiceClientGLib.DisplayChannel) and self.display is None:
            self.display = SpiceClientGtk.Display.new(session, channel.get_property("channel-id"))
            # Windows follows the window's size; the picture is scaled only while it catches up.
            self.display.set_property("resize-guest", True)
            self.display.set_property("scaling", True)
            # Leave the keyboard ungrabbed, so Meta+drag, Alt+F4 and Alt+Tab reach the desktop.
            self.display.set_property("grab-keyboard", False)
            self.box.pack_start(self.display, True, True, 0)
            self.display.show()
            self.display.grab_focus()
        elif isinstance(channel, SpiceClientGLib.PlaybackChannel) and self.audio is None:
            self.audio = SpiceClientGLib.Audio.get(session, None)  # VM sound to the desktop

    def on_main_event(self, channel, event):
        if event == SpiceClientGLib.ChannelEvent.CLOSED:
            # The VM shut down (from the Start menu, for example): nothing left to show.
            self.quit(0)
        elif event in (SpiceClientGLib.ChannelEvent.ERROR_CONNECT, SpiceClientGLib.ChannelEvent.ERROR_IO,
                       SpiceClientGLib.ChannelEvent.ERROR_LINK, SpiceClientGLib.ChannelEvent.ERROR_AUTH,
                       SpiceClientGLib.ChannelEvent.ERROR_TLS):
            print(f"win11-viewer: display connection failed ({event.value_nick})", file=sys.stderr)
            self.quit(1)

    # --- resize edge ----------------------------------------------------------------
    def edge_at(self, x, y):
        alloc = self.frame.get_allocation()
        h = -1 if x < EDGE * 3 else (1 if x >= alloc.width - EDGE * 3 else 0)
        v = -1 if y < EDGE * 3 else (1 if y >= alloc.height - EDGE * 3 else 0)
        # Corners are wider than the edge so they are easy to hit; straight edges stay EDGE wide.
        if h and not v and EDGE <= x < alloc.width - EDGE:
            h = 0
        if v and not h and EDGE <= y < alloc.height - EDGE:
            v = 0
        return EDGES.get((h, v))

    def on_frame_motion(self, widget, event):
        edge = self.edge_at(event.x, event.y)
        cursor = Gdk.Cursor.new_from_name(widget.get_display(), CURSORS[edge]) if edge else None
        widget.get_window().set_cursor(cursor)

    def on_frame_press(self, widget, event):
        edge = self.edge_at(event.x, event.y)
        if edge == Gdk.WindowEdge.NORTH and event.button == 1:  # the top edge moves the window
            self.win.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
            return True
        if edge and event.button == 1:
            self.win.begin_resize_drag(edge, event.button, int(event.x_root), int(event.y_root), event.time)
            return True
        return False

    # --- volume ---------------------------------------------------------------------
    def on_any_event(self, event):
        if self.volume_event(event):
            return
        Gtk.main_do_event(event)

    def volume_event(self, event):
        alt = bool(event.get_state()[1] & Gdk.ModifierType.MOD1_MASK)
        on_edge = event.get_window() == self.frame.get_window()
        if event.type == Gdk.EventType.SCROLL and (alt or on_edge):
            ok, direction = event.get_scroll_direction()
            if ok and direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.DOWN):
                self.change_volume(VOLUME_STEP if direction == Gdk.ScrollDirection.UP else -VOLUME_STEP)
            elif not ok:  # touchpads scroll smoothly: one step per notch's worth of movement
                _, _, dy = event.get_scroll_deltas()
                self.scroll_acc = getattr(self, "scroll_acc", 0) - dy
                while abs(self.scroll_acc) >= 1:
                    sign = 1 if self.scroll_acc > 0 else -1
                    self.change_volume(sign * VOLUME_STEP)
                    self.scroll_acc -= sign
            return True
        if event.type == Gdk.EventType.BUTTON_PRESS and alt and event.get_button()[1] == 2:
            self.change_volume(0, mute_toggle=True)
            return True
        if event.type == Gdk.EventType.BUTTON_RELEASE and alt and event.get_button()[1] == 2:
            return True
        return False

    def stream(self):
        """This viewer's sound stream as PipeWire's PulseAudio layer lists it, or None."""
        try:
            out = subprocess.run(["pactl", "-f", "json", "list", "sink-inputs"],
                                 capture_output=True, text=True, timeout=2).stdout
            for s in json.loads(out or "[]"):
                if s.get("properties", {}).get("application.process.id") == str(os.getpid()):
                    return s
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        return None

    def change_volume(self, step, mute_toggle=False):
        s = self.stream()
        if s is None:
            return  # no sound stream yet (Windows hasn't played anything)
        idx = str(s["index"])
        levels = [int(ch["value_percent"].rstrip("%")) for ch in s["volume"].values()]
        level = max(0, min(100, round(sum(levels) / len(levels)) + step))
        muted = s.get("mute", False)
        if mute_toggle:
            muted = not muted
            subprocess.run(["pactl", "set-sink-input-mute", idx, "1" if muted else "0"])
        else:
            if muted and step > 0:  # turning it up unmutes it
                muted = False
                subprocess.run(["pactl", "set-sink-input-mute", idx, "0"])
            subprocess.run(["pactl", "set-sink-input-volume", idx, f"{level}%"])
        # KDE's own volume popup, labelled with the VM's name.
        subprocess.Popen(["gdbus", "call", "--session", "--dest", "org.kde.plasmashell",
                          "--object-path", "/org/kde/osdService",
                          "--method", "org.kde.osdService.mediaPlayerVolumeChanged",
                          str(0 if muted else level), "Windows 11", "virt-manager"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # --- closing --------------------------------------------------------------------
    def on_close(self, *_):
        self.quit(0)
        return True

    def quit(self, status):
        self.status = status
        self.session.disconnect()
        Gtk.main_quit()


def main():
    try:
        viewer = Viewer()
        viewer.start()
    except (libvirt.libvirtError, GLib.Error) as e:
        print(f"win11-viewer: {e}", file=sys.stderr)
        return 1
    Gtk.main()
    return viewer.status


if __name__ == "__main__":
    sys.exit(main())
