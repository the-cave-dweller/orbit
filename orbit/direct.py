# SPDX-License-Identifier: GPL-3.0-only
"""Desktop and mobile client for the Orbit network process."""
import socket
import subprocess
import sys
import time
from pathlib import Path
from threading import Event

from .client import Client
from .service import encode, messages, runtime
from .state import blank
from .wire import thread


class DirectClient(Client):
    direct = True

    def __init__(self, profile="auto", *, lazy=False):
        self.wake = Event()
        self.sock = None
        super().__init__(profile, lazy=lazy)

    def send(self, action, value=None):
        super().send(action, value)
        self.wake.set()

    def close(self):
        self._stop.set()
        self.wake.set()
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        super().close()

    def _connect(self, sock):
        path = str(runtime()/"control")
        for i in range(60):
            try:
                sock.connect(path)
                return
            except (ConnectionRefusedError, FileNotFoundError):
                if not i:
                    subprocess.Popen([sys.executable, "-B", "-m", "orbit", "--service"],
                                     cwd=Path(__file__).resolve().parent.parent,
                                     start_new_session=True, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if self._stop.wait(.075):
                    break
        raise OSError("Orbit could not start")

    def _write(self, sock, ended):
        while not ended.is_set() and not self._stop.is_set():
            self.wake.wait()
            self.wake.clear()
            while not ended.is_set() and not self._stop.is_set():
                with self._lock:
                    if not self._queue:
                        break
                    item = self._queue.popleft()
                try:
                    sock.sendall(encode(item))
                except (ValueError, OSError):
                    return

    def _worker(self):
        while not self._stop.is_set():
            ended = Event()
            try:
                with socket.socket(socket.AF_UNIX) as sock:
                    self.sock = sock
                    self._connect(sock)
                    sock.sendall(encode(self._profile))
                    writer = thread(self._write, sock, ended)
                    try:
                        for state, notes in messages(sock):
                            self._publish(state)
                            for msg in notes:
                                self.note(msg)
                    finally:
                        ended.set()
                        self.wake.set()
                        writer.join(.2)
            except (OSError, ValueError):
                pass
            if not self._stop.is_set():
                with self._lock:
                    self._queue.clear()
                self._publish(blank("No se pudo iniciar Orbit. Comprueba OpenSSL y el soporte TLS de Gio."))
                self._stop.wait(3)
