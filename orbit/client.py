# SPDX-License-Identifier: GPL-3.0-only
"""The UI never waits on a D-Bus call. One worker owns all transport state."""
from collections import deque
from copy import deepcopy
from threading import Event, Lock, Thread
import time
import traceback

from gi.repository import GLib
from .backend import Bus, Controller, DEVICE, DAEMON
from .protocol import Unavailable
from .state import blank, target


class Client:
    demo = False

    def __init__(self, profile="auto", *, lazy=False):
        self.ready = Event()
        self._stop = Event()
        self._lock = Lock()
        self._notes = deque(maxlen=6)
        self._queue = deque()
        self._latest = blank()
        self._shown = None
        self._ctx = GLib.MainContext.new()
        self._profile = profile
        self._thread = Thread(target=self._worker, name="orbit-dbus", daemon=True)
        if not lazy:
            self._thread.start()

    def poll(self):
        # In GUI mode, initialize the toolkit and its main context before Gio starts.
        if self._thread.ident is None:
            self._thread.start()
        with self._lock:
            if self._shown != self._latest:
                self._shown = self._latest
                return deepcopy(self._latest)

    def messages(self):
        with self._lock:
            notes = list(self._notes)
            self._notes.clear()
        return notes

    def note(self, text):
        if text:
            with self._lock:
                if not self._notes or self._notes[-1] != text:
                    self._notes.append(text)

    def send(self, action, value=None):
        with self._lock:
            # Bind every event to the last device and pairing key the user saw.
            d = target(self._shown or blank()) or {}
            uid, key = d.get("id", ""), d.get("key", "")
            if action == "move" and self._queue and self._queue[-1][:2] == (uid, action):
                previous = self._queue.pop()[2]
                value = (previous[0] + value[0], previous[1] + value[1])
            if action == "refresh" and any(p[1] == action for p in self._queue):
                return
            if len(self._queue) >= 80:
                self._notes.append("El servicio está ocupado. Inténtalo de nuevo.")
                return
            self._queue.append((uid, action, value, key, time.monotonic()))
        self._ctx.wakeup()

    def close(self):
        self._stop.set()
        self._ctx.wakeup()
        if self._thread.ident is not None:
            self._thread.join(timeout=.5)

    def _signal(self, connection, sender, path, iface, name, params):
        if name == "NameOwnerChanged":
            self._control.reset_audio()
        elif iface == DEVICE + ".remotesystemvolume":
            self._control.audio_signal(path, name, params.unpack())
        elif iface == DEVICE and name == "pairingFailed":
            self.note("No se pudo vincular el equipo. Vuelve a intentarlo.")
        elif iface not in (DAEMON, DEVICE, DEVICE + ".battery", DEVICE + ".mprisremote"):
            return
        # A burst of related signals causes only one state read.
        self._due = min(self._due, time.monotonic() + .08)

    def _publish(self, state):
        with self._lock:
            self._latest = state
        self.ready.set()

    def _read(self):
        if self._bus is None or self._bus.conn.is_closed():
            if self._bus:
                self._bus.close()
            self._bus = Bus(self._signal)
            self._control = Controller(self._bus, self._profile)
        state = self._control.snapshot()
        self._publish(state)
        self._due = time.monotonic() + 20

    def _command(self, item):
        uid, action, value, key, timestamp = item
        if time.monotonic() - timestamp > 1.0 and action in ("move", "key", "type", "scroll", "click", "volume", "media", "mute"):
            return
        if self._bus is None or self._bus.conn.is_closed() or self._latest["error"]:
            self._read()
        self.note(self._control.dispatch(uid, action, value, key))
        if action in ("pair", "accept", "reject", "unpair", "refresh", "select", "player", "profile"):
            self._read()
        elif action in ("media", "mute", "volume"):
            self._due = min(self._due, time.monotonic() + .25)

    def _worker(self):
        self._ctx.push_thread_default()
        self._bus = None
        self._due = 0
        try:
            while not self._stop.is_set():
                for _ in range(30):
                    if not self._ctx.pending():
                        break
                    self._ctx.iteration(False)
                with self._lock:
                    item = self._queue.popleft() if self._queue else None
                try:
                    now = time.monotonic()
                    if now >= self._due:
                        self._read()
                    if item:
                        self._command(item)
                        continue
                except Unavailable as exc:
                    self.note(str(exc))
                    self._due = 0
                except GLib.Error as exc:
                    if item:
                        self.note("KDE Connect no pudo procesar la acción.")
                    if item and not self._latest["error"]:
                        self._due = 0
                    else:
                        err = "KDE Connect no responde. Comprueba que esté instalado y vuelve a buscar."
                        if "bus" in str(exc).lower() and self._bus is None:
                            err = "No se pudo abrir el bus de sesión. Inicia Orbit en tu escritorio."
                        self._publish(blank(err))
                        self._due = time.monotonic() + 8
                except Exception:
                    traceback.print_exc()
                    self._publish(blank("No se pudo leer el estado del equipo. Vuelve a buscar."))
                    self._due = time.monotonic() + 8
                # Block without a polling timer when idle. wakeup() also wakes on new UI input.
                delay = int(1000 * (self._due - time.monotonic()))
                if delay > 0:
                    wake = GLib.timeout_source_new(delay)
                    wake.set_callback(lambda *_: GLib.SOURCE_REMOVE)
                    wake.attach(self._ctx)
                    with self._lock:
                        idle = not self._queue
                    if idle and not self._stop.is_set():
                        self._ctx.iteration(True)
                    wake.destroy()
        finally:
            if self._bus:
                self._bus.close()
            self._ctx.pop_thread_default()
