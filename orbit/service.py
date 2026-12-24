# SPDX-License-Identifier: GPL-3.0-only
"""The per-user Orbit network process and its private UI channel."""
import fcntl
import json
import os
from pathlib import Path
import queue
import socket
import stat
import threading
import time
from collections import deque

from gi.repository import Gio, GLib

from .hub import Hub
from .identity import Identity
from .preferences import PROFILES
from .protocol import Unavailable
from .wire import thread

MAX_EVENT = 2 ** 20


def runtime():
    root = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home()/".cache")/"orbit-link"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Orbit requiere un directorio de sesión privado.")
    return root


def encode(record):
    return (json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n").encode()


def messages(sock):
    with sock.makefile("rb") as incoming:
        while line := incoming.readline(MAX_EVENT):
            if not line.endswith(b"\n"):
                raise ValueError("Invalid local record")
            yield json.loads(line)


class Notifier:
    def __init__(self):
        self.jobs = queue.Queue(10)
        thread(self.deliver)

    def __call__(self, title, text):
        try:
            self.jobs.put_nowait((title, text))
        except queue.Full:
            pass

    def deliver(self):
        while True:
            title, text = self.jobs.get()
            try:
                bus = Gio.bus_get_sync(Gio.BusType.SESSION)
                bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                              "org.freedesktop.Notifications", "Notify",
                              GLib.Variant("(susssasa{sv}i)", ("Orbit", 0,
                                  "io.github.the_cave_dweller.Orbit", title,
                                  GLib.markup_escape_text(text), [], {}, -1)),
                              None, Gio.DBusCallFlags.NONE, 2500, None)
            except GLib.Error:
                pass
            time.sleep(.4)


class View:
    """Keep selection and profile overrides local to each window."""
    def __init__(self, hub, sock):
        self.hub, self.sock = hub, sock
        self.pending = threading.Event()
        self.notes = deque(maxlen=8)
        self.selected = ""
        self.profile = "auto"
        self.done = False

    def note(self, text):
        if text:
            self.notes.append(text)
            self.pending.set()

    def run(self):
        try:
            incoming = messages(self.sock)
            profile = next(incoming, None)
            if profile == {"stop": True}:
                self.hub.stop_requested.set()
                return
            if profile not in PROFILES:
                return
            self.profile = profile
            self.pending.set()
            thread(self.update)
            for uid, action, value, key, timestamp in incoming:
                if action in ("move", "key", "type", "scroll", "click", "volume", "mute", "media"):
                    if time.monotonic() - timestamp > 1:
                        continue
                try:
                    with self.hub.lock:
                        if action == "select":
                            if value in self.hub.peers or value in self.hub.local.trusted:
                                self.selected = value
                                self.pending.set()
                            continue
                        if action != "refresh" and uid != self.selected:
                            raise Unavailable("Cambió el destino. Vuelve a seleccionar el equipo.")
                        self.note(self.hub.dispatch(uid, action, value, key, self.profile))
                        if action == "profile":
                            self.profile = "auto"
                except Unavailable as exc:
                    self.note(str(exc))
                except (ValueError, OSError):
                    self.note("No se completó la acción. Comprueba la conexión.")
        except (OSError, TypeError, ValueError):
            pass
        finally:
            self.done = True
            self.pending.set()
            self.sock.close()

    def update(self):
        try:
            while self.pending.wait() and not self.done:
                self.pending.clear()
                with self.hub.lock:
                    state = self.hub.snapshot(self.selected, self.profile)
                    self.selected = state["selected"]
                notes = []
                while self.notes:
                    notes.append(self.notes.popleft())
                self.sock.sendall(encode([state, notes]))
        except (OSError, ValueError):
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def stop_service():
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        try:
            sock.connect(str(runtime()/"control"))
        except (ConnectionRefusedError, FileNotFoundError):
            return 0
        sock.sendall(encode({"stop": True}))
        sock.recv(1)
    return 0


def serve():
    root = runtime()
    with (root/"lock").open("a") as lock, socket.socket(socket.AF_UNIX) as server:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        path = root/"control"
        path.unlink(missing_ok=True)
        views = set()
        notify = Notifier()

        def changed():
            for view in views.copy():
                view.pending.set()

        def note(text):
            for view in views.copy():
                view.note(text)
            if not views:
                notify("Orbit", text)

        hub = Hub(Identity(), changed, note, notify)
        hub.stop_requested = threading.Event()
        try:
            server.bind(str(path))
            path.chmod(0o600)
            server.listen(8)
            server.settimeout(1)
            next_refresh = time.monotonic() + 10
            while not hub.stop_requested.is_set():
                try:
                    conn, _ = server.accept()
                    view = View(hub, conn)
                    views.add(view)
                    thread(view.run)
                except TimeoutError:
                    pass
                views.difference_update([v for v in views if v.done])
                refresh = time.monotonic() > next_refresh
                hub.tick(refresh)
                if refresh:
                    next_refresh = time.monotonic() + 60
        finally:
            hub.close()
            path.unlink(missing_ok=True)
