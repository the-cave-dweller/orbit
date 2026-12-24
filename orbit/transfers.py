# SPDX-License-Identifier: GPL-3.0-only
"""LAN file payloads for a single paired device. Never auto-open a received file."""
from collections import deque
from contextlib import contextmanager, suppress, closing
from ipaddress import ip_address
import os
from pathlib import Path
import secrets
import socket
import stat
import threading
import time

from gi.repository import GLib

from .protocol import Unavailable

SHARE = "kdeconnect.share.request"
PORTS = range(1739, 1765)
BLOCK = 64 * 1024
MAX_SIZE = 8 * 1024**3
RESERVE = 128 * 1024**2


def _filename(name):
    # Preserve the selected basename, including accents. Never interpret a path.
    if (not isinstance(name, str) or not name.strip() or not name.isprintable()
            or name.startswith(".") or "/" in name or "\\" in name
            or len(name.encode("utf-8")) > 240):
        raise ValueError("invalid filename")
    return name


def _downloads():
    base = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
    return (Path(base) if base else Path.home() / "Downloads") / "Orbit"


@contextmanager
def _inbox(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise Unavailable("La carpeta de recepción de Orbit debe ser privada.")
        yield directory
    finally:
        os.close(directory)


def _publish(directory, temporary, name):
    # Only expose complete files. A hard link cannot overwrite a pre-existing
    # entry, even if that entry is a symlink or appears during the transfer.
    path = Path(name)
    for i in range(1000):
        candidate = name if not i else f"{path.stem} ({i}){path.suffix}"
        try:
            os.link(temporary, candidate, src_dir_fd=directory, dst_dir_fd=directory,
                    follow_symlinks=False)
            return candidate
        except FileExistsError:
            continue
    raise Unavailable("Demasiados archivos con el mismo nombre en Orbit.")


class Transfers:
    """Serialise payloads in each direction. The control connection stays free.

    secure(socket, server) must authenticate against the control channel's
    pinned certificate and apply handshake and idle timeouts to the stream.
    """

    def __init__(self, peer_ip, secure, send_packet, note, directory=None):
        self.peer = ip_address(peer_ip)
        self.family = socket.AF_INET if self.peer.version == 4 else socket.AF_INET6
        self.secure = secure
        self.send_packet = send_packet
        self.note = note
        self.directory = _downloads() if directory is None else Path(directory)
        self._lock = threading.Lock()
        self._closed = False
        self._sockets = set()
        self._uploads, self._downloads = deque(), deque()

    def close(self):
        with self._lock:
            self._closed = True
            self._uploads.clear()
            self._downloads.clear()
            for sock in self._sockets:
                with suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)

    def upload(self, path):
        source = Path(path)
        try:
            if not source.is_absolute():
                raise ValueError
            _filename(source.name)
        except ValueError:
            raise Unavailable("Selecciona un archivo local con un nombre válido.") from None
        if not self._enqueue(self._uploads, self._send, source):
            raise Unavailable("No se pudo agregar el envío. Revisa la conexión e inténtalo de nuevo.")
        return "Envío en cola."

    def download(self, packet):
        try:
            if packet.get("type") != SHARE:
                return False
            name = _filename(packet["body"]["filename"])
            size = packet.get("payloadSize", 0)
            port = packet.get("payloadTransferInfo", {}).get("port")
            if type(size) is not int or not 0 <= size <= MAX_SIZE:
                raise ValueError
            if size and (type(port) is not int or port not in PORTS):
                raise ValueError
            if not size and port is not None:
                raise ValueError
        except (KeyError, AttributeError, TypeError, ValueError):
            self.note("Archivo rechazado. Revisa su nombre, tamaño y datos de transferencia.")
            return False
        if not self._enqueue(self._downloads, self._receive, name, size, port):
            self.note("No hay espacio en la cola de recepción.")
            return False
        return True

    def _enqueue(self, queue, handler, *args):
        with self._lock:
            if self._closed or len(queue) >= 16:
                return False
            queue.append(args)
            if len(queue) == 1:
                threading.Thread(target=self._run, args=(queue, handler), daemon=True).start()
            return True

    def _run(self, queue, handler):
        while True:
            with self._lock:
                if self._closed:
                    return
                args = queue[0]
            try:
                handler(*args)
            except Unavailable as exc:
                if not self._closed:
                    self.note(str(exc))
            except (OSError, GLib.Error, ValueError, EOFError, RuntimeError):
                if not self._closed:
                    self.note("No se completó la transferencia. Comprueba la conexión y los permisos.")
            finally:
                with self._lock:
                    if queue:
                        queue.popleft()
                    more = bool(queue)
            if not more:
                return

    @contextmanager
    def _track(self, sock):
        # Keep a descriptor for shutdown even if the TLS library takes ownership.
        with sock, sock.dup() as cancel:
            with self._lock:
                if self._closed:
                    raise ConnectionAbortedError
                self._sockets.add(cancel)
            try:
                yield sock
            finally:
                with self._lock:
                    self._sockets.discard(cancel)

    def _copy(self, read, write, size, verb):
        remaining = size
        next_update = time.monotonic() + 3
        while remaining:
            if self._closed:
                raise ConnectionAbortedError
            data = read(min(BLOCK, remaining))
            if not data or len(data) > remaining:
                raise EOFError
            write(data)
            remaining -= len(data)
            if remaining and time.monotonic() >= next_update:
                self.note(f"{verb} archivo · {(size - remaining) * 100 // size} %")
                next_update = time.monotonic() + 5

    def _send(self, source):
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as local:
            info = os.fstat(local.fileno())
            size = info.st_size
            if not stat.S_ISREG(info.st_mode) or size > MAX_SIZE:
                raise Unavailable("Selecciona un archivo normal de hasta 8 GiB.")
            body = dict(filename=source.name, open=False, numberOfFiles=1,
                        totalPayloadSize=size, lastModified=info.st_mtime_ns // 1_000_000)
            if self._closed:
                return
            if size == 0:
                self.send_packet(SHARE, body)
            else:
                with self._track(socket.socket(self.family)) as listener:
                    # Reuse the payload port after a previous transfer in TIME_WAIT.
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    host = str(self.peer) if self.peer.is_loopback else ""
                    for port in PORTS:
                        try:
                            listener.bind((host, port))
                            break
                        except OSError:
                            continue
                    else:
                        raise Unavailable("No hay puertos disponibles para enviar archivos.")
                    listener.listen(1)
                    self.send_packet(SHARE, body, payloadSize=size, payloadTransferInfo={"port": port})
                    expires = time.monotonic() + 20
                    while not self._closed and time.monotonic() < expires:
                        listener.settimeout(max(.01, expires - time.monotonic()))
                        sock, address = listener.accept()
                        with self._track(sock):
                            if ip_address(address[0]) != self.peer:
                                continue
                            with closing(self.secure(sock, True)) as stream:
                                self._copy(local.read, stream.write, size, "Enviando")
                            break
                    else:
                        raise TimeoutError
        self.note("Archivo enviado.")

    def _receive(self, name, size, port):
        with _inbox(self.directory) as directory:
            space = os.fstatvfs(directory)
            if size + RESERVE > space.f_bavail * space.f_frsize:
                raise Unavailable("No queda suficiente espacio para recibir el archivo.")
            temporary = ".orbit-" + secrets.token_hex(16)
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory)
            try:
                with os.fdopen(fd, "wb") as local:
                    if size:
                        with self._track(socket.socket(self.family)) as sock:
                            sock.settimeout(10)
                            sock.connect((str(self.peer), port))
                            sock.settimeout(None)
                            with closing(self.secure(sock, False)) as stream:
                                self._copy(stream.read, local.write, size, "Recibiendo")
                    local.flush()
                    os.fsync(local.fileno())
                with self._lock:
                    if self._closed:
                        return
                    result = _publish(directory, temporary, name)
            finally:
                os.unlink(temporary, dir_fd=directory)
        self.note(f"Recibido en {self.directory.name} · {result}")
