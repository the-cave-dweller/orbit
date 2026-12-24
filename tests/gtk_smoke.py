# SPDX-License-Identifier: GPL-3.0-only
"""Run with xvfb-run -a python3 tests/gtk_smoke.py. Uses only Orbit's demo."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.update(GDK_BACKEND="x11", GSK_RENDERER="cairo", GTK_A11Y="none",
                  GSETTINGS_BACKEND="memory", DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent",
                  ORBIT_PAGE="equipo")
os.environ.pop("ORBIT_CAPTURE", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from orbit.demo import Demo
from orbit.gtk import Adw, Gdk, Gio, GLib, Gtk, Trackpad, Window


class Recorder(Demo):
    def __init__(self):
        super().__init__()
        self.events = []

    def send(self, action, value=None):
        self.events.append((action, value))
        super().send(action, value)


def descendants(widget):
    child = widget.get_first_child()
    while child:
        yield child
        yield from descendants(child)
        child = child.get_next_sibling()


def check():
    Adw.init()
    Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
    client = Recorder()
    win = Window(None, client)
    win.present()

    def update():
        win.poll()
        loop = GLib.MainLoop()
        GLib.timeout_add(70, loop.quit)
        loop.run()

    def choose(menu, item):
        assert menu.is_sensitive()
        rows = [w for w in descendants(menu.viewport) if isinstance(w, Gtk.Button)
                and w.has_css_class("lx-control")]
        index = [entry[0] for entry in menu.items[0]].index(item)
        rows[index].emit("clicked")
        update()

    def click(title):
        btn = next(w for w in descendants(win.pages) if isinstance(w, Gtk.Button)
                   and w.get_tooltip_text() == title)
        assert btn.is_sensitive() and btn.get_mapped(), title
        btn.emit("clicked")

    update()
    assert win.pages.get_visible_child_name() == "equipo"
    choose(win.devices, "tablet")
    assert win.pair.get_visible() and not win.physical.is_sensitive()
    win.pair.emit("clicked")
    update()
    assert win.device["paired"] and win.battery.get_visible()
    win.tabs.get_last_child().set_active(True)
    update()
    assert win.pages.get_visible_child_name() == "mando"
    choose(win.profile, "android")
    assert win.profile_name.get_text() == "Android"
    click("OK")
    click("Subir volumen")
    click("Siguiente")
    click("Ctrl+C")
    assert client.events[-4:] == [("key", "enter"), ("volume", 5), ("media", "Next"), ("key", "copy")]

    win.physical.grab_focus()
    assert not win.keypress(None, Gdk.KEY_Up, 0, 0)
    win.physical.set_active(True)
    assert win.keypress(None, Gdk.KEY_Up, 0, 0)
    assert client.events[-1] == ("key", "up")
    win.type_entry.grab_focus()
    win.type_entry.set_text("a b")
    assert not win.keypress(None, Gdk.KEY_space, 0, 0)
    win.type_entry.emit("activate")
    assert client.events[-1] == ("type", "a b")

    pad = next(w for w in descendants(win.pages) if isinstance(w, Trackpad))
    gesture = next(g for g in pad.observe_controllers() if isinstance(g, Gtk.GestureDrag))
    for fraction, dx, dy in ((.5, 0, 0), (.5, 20, 12), (.98, 0, -30)):
        gesture.emit("drag-begin", pad.get_width() * fraction, pad.get_height() / 2)
        gesture.emit("drag-update", dx, dy)
        gesture.emit("drag-end", dx, dy)
    assert client.events[-3:] == [("click", "left"), ("move", (30, 18)), ("scroll", -2)]

    win.tabs.get_first_child().set_active(True)
    update()
    assert not win.physical.get_active()
    win.share_entry.set_text("private draft")
    # A stale file result or confirmation must not act on a replacement device.
    with patch.object(Gtk, "FileDialog") as dialog:
        win.pick_file()
        chooser = dialog.return_value
        done = chooser.open.call_args.args[-1]
        chooser.open_finish.return_value = Gio.File.new_for_path(__file__)
        choose(win.devices, "living")
        done(chooser, None)
    assert win.profile_name.get_text() == "Auto" and not win.share_entry.get_text()
    win.forget.emit("clicked")
    confirm = win.get_visible_dialog()
    choose(win.devices, "tablet")
    confirm.emit("response", "forget")
    assert win.profile_name.get_text() == "Android"
    assert not any(a in ("file", "unpair") for a, _ in client.events)
    win.close()
    client.close()


if __name__ == "__main__":
    check()
    print("GTK 4 / libadwaita OK")
