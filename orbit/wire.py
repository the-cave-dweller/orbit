# SPDX-License-Identifier: GPL-3.0-only
"""KDE Connect v8 LAN framing and mutually authenticated TLS streams."""
import ipaddress
import json
import os
import queue
import re
import socket
import ssl
import threading
import time

from gi.repository import Gio, GLib

from .identity import cert_id

IDENTITY = "kdeconnect.identity"
PAIR = "kdeconnect.pair"
PORT = 1716
MAX_PORT = 1764
MAX_LINE = 512 * 1024
ID = re.compile(r"[a-zA-Z0-9_-]{32,38}")
IO_ERRORS = (ValueError, OSError, GLib.Error, RecursionError, OverflowError)


def packet(kind, body, **extra):
    message = dict(id=time.time_ns() // 1000000, type=kind, body=body, **extra)
    return (json.dumps(message, separators=(",", ":"), allow_nan=False) + "\n").encode()


def parse(data):
    def invalid(_):
        raise ValueError("Invalid JSON number")
    result = json.loads(data.decode("utf-8"), parse_constant=invalid)
    if (not isinstance(result, dict) or not isinstance(result.get("body"), dict)
            or not isinstance(result.get("type"), str)):
        raise ValueError("Invalid packet")
    return result


def identity(data, expected=None):
    msg = parse(data)
    b = msg["body"]
    uid = b.get("deviceId")
    if (msg["type"] != IDENTITY or not isinstance(uid, str) or not ID.fullmatch(uid)
            or b.get("protocolVersion") != 8 or expected and uid != expected):
        raise ValueError("Invalid v8 identity")
    return b


def first_line(sock):
    # Do not consume any TLS records following the plaintext connection request.
    raw = bytearray()
    until = time.monotonic() + 5
    while len(raw) < 8192:
        left = until - time.monotonic()
        if left <= 0:
            break
        sock.settimeout(left)
        data = sock.recv(8192 - len(raw), socket.MSG_PEEK)
        if not data:
            break
        end = data.find(b"\n")
        raw.extend(sock.recv(end + 1 if end >= 0 else len(data)))
        if raw.endswith(b"\n"):
            return raw
    raise ValueError("Incomplete connection request")


def same_cert(a, b):
    return ssl.PEM_cert_to_DER_cert(a.strip()) == ssl.PEM_cert_to_DER_cert(b.strip())


class SecureStream:
    """GIO handles TLS. Only the leaf pinned to this peer can use a trusted link."""

    def __init__(self, sock, server, local, uid, pin=None, timeout=8):
        self.sock = sock
        self.closed = False
        self.raw = Gio.Socket.new_from_fd(os.dup(sock.fileno()))
        self.raw.set_timeout(timeout)
        self.base = self.raw.connection_factory_create_connection()
        if server:
            self.tls = Gio.TlsServerConnection.new(self.base, local.certificate)
            self.tls.set_property("authentication-mode", Gio.TlsAuthenticationMode.REQUIRED)
        else:
            self.tls = Gio.TlsClientConnection.new(self.base, Gio.NetworkAddress.new(uid, PORT))
            self.tls.set_certificate(local.certificate)

        def accept(conn, cert, errors):
            # Self-signed identities use the certificate CN, checked separately
            # below even when the TLS backend reports a valid system chain.
            allowed = Gio.TlsCertificateFlags.UNKNOWN_CA | Gio.TlsCertificateFlags.BAD_IDENTITY
            if int(errors) & ~int(allowed):
                return False
            return not pin or same_cert(pin, cert.props.certificate_pem)

        self.tls.connect("accept-certificate", accept)
        try:
            self.tls.handshake(None)
            remote = self.tls.get_peer_certificate()
            if remote is None:
                raise ValueError("Missing certificate")
            self.pem = remote.props.certificate_pem
            if pin and not same_cert(pin, self.pem):
                raise ValueError("Unexpected peer certificate")
            if cert_id(self.pem) != uid:
                raise ValueError("Certificate does not identify this device")
            self.reader = self.tls.get_input_stream()
            self.writer = self.tls.get_output_stream()
        except Exception:
            self.abort()
            raise

    def read(self, size):
        return self.reader.read_bytes(size, None).get_data() or b""

    def write(self, data):
        ok, n = self.writer.write_all(data, None)
        if not ok or n != len(data):
            raise OSError("Incomplete write")

    def close(self):
        if not self.closed:
            try:
                self.tls.close(None)
            except GLib.Error:
                pass
            self.abort()

    def abort(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()

    def lines(self):
        buf = bytearray()
        while True:
            data = self.read(16384)
            if not data:
                return
            buf.extend(data)
            while True:
                end = buf.find(b"\n")
                if end < 0:
                    break
                if end > MAX_LINE:
                    raise ValueError("Oversized packet")
                yield buf[:end]
                del buf[:end+1]
            if len(buf) > MAX_LINE:
                raise ValueError("Oversized packet")


class Link:
    def __init__(self, sock, local, incoming, outgoing, pin_for, target=None):
        self.ip = sock.getpeername()[0]
        self.local = local
        self.initiated = bool(target)
        self.outbox = queue.Queue(192)
        self.closed = threading.Event()
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for key, n in ((socket.TCP_KEEPIDLE, 30), (socket.TCP_KEEPINTVL, 10), (socket.TCP_KEEPCNT, 3)):
            sock.setsockopt(socket.IPPROTO_TCP, key, n)
        hello = dict(deviceId=local.uid, deviceName=local.name, protocolVersion=8)
        if target:
            sock.sendall(packet(IDENTITY, dict(hello, targetDeviceId=target, targetProtocolVersion=8)))
            self.uid = target
        else:
            req = identity(first_line(sock))
            if req.get("targetDeviceId") != local.uid or req.get("targetProtocolVersion", 8) != 8:
                raise ValueError("Unexpected target")
            self.uid = req["deviceId"]
        if self.uid == local.uid:
            raise ValueError("Own identity")

        # In KDE Connect the initiator of TCP is the TLS server.
        self.stream = SecureStream(sock, self.initiated, local, self.uid, pin_for(self.uid))
        self.pem = self.stream.pem
        self.stream.write(packet(IDENTITY, dict(hello, deviceType=local.kind,
                                 incomingCapabilities=list(incoming), outgoingCapabilities=list(outgoing))))
        self.lines = self.stream.lines()
        greeting = next(self.lines, b"")
        if len(greeting) > 8192:
            raise ValueError("Oversized identity")
        b = identity(greeting, self.uid)
        name = b.get("deviceName")
        if not isinstance(name, str) or not name.isprintable() or not name.strip():
            raise ValueError("Invalid device name")
        self.name = name.strip()[:64]
        self.kind = b.get("deviceType")
        if self.kind not in ("desktop", "laptop", "phone", "smartphone", "tablet", "tv"):
            self.kind = "unknown"
        def capabilities(field):
            items = b.get(field, [])
            if not isinstance(items, list) or not all(isinstance(c, str) for c in items):
                raise ValueError("Invalid capabilities")
            return frozenset(items)
        self.incoming = capabilities("incomingCapabilities")
        self.outgoing = capabilities("outgoingCapabilities")
        self.stream.raw.set_timeout(0)

    def payload(self, sock, server):
        if self.closed.is_set():
            sock.close()
            raise OSError("Disconnected")
        return SecureStream(sock, server, self.local, self.uid, self.pem, timeout=25)

    def send(self, kind, body, **extra):
        if self.closed.is_set():
            raise OSError("Disconnected")
        try:
            self.outbox.put_nowait(packet(kind, body, **extra))
        except queue.Full:
            self.close()
            raise OSError("Peer stalled") from None

    def write_loop(self):
        try:
            while not self.closed.is_set():
                data = self.outbox.get()
                if data is None:
                    return
                self.stream.write(data)
        except IO_ERRORS:
            self.close()

    def close(self):
        if not self.closed.is_set():
            self.closed.set()
            self.stream.abort()
            try:
                self.outbox.put_nowait(None)
            except queue.Full:
                pass


def local_ip(ip):
    address = ipaddress.ip_address(ip)
    return address.is_private and not (address.is_multicast or address.is_unspecified
                                      or address.is_reserved)


def thread(fn, *args):
    t = threading.Thread(target=fn, args=args, daemon=True)
    t.start()
    return t


class Network:
    """Receive UDP invitations and TCP links. No port or subnet scanning."""

    def __init__(self, hub, bind="", discover=True):
        self.hub = hub
        self.bind = bind
        self.stopped = threading.Event()
        self.slots = threading.BoundedSemaphore(20)
        self.attempts = {}
        self.lock = threading.Lock()
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        for port in range(PORT, MAX_PORT+1):
            try:
                self.listener.bind((bind, port))
                break
            except OSError:
                if port == MAX_PORT:
                    self.listener.close()
                    raise
        self.port = port
        self.listener.listen(12)
        self.listener.settimeout(1)
        self.udp = None
        if discover:
            self.udp = socket.socket(type=socket.SOCK_DGRAM)
            self.udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self.udp.bind((bind, PORT))
            self.udp.settimeout(1)
            thread(self.receive)
        thread(self.accept)

    def announce(self, destination="255.255.255.255"):
        if self.udp:
            local = self.hub.local
            body = dict(deviceId=local.uid, deviceName=local.name, protocolVersion=8, tcpPort=self.port)
            try:
                self.udp.sendto(packet(IDENTITY, body), (destination, PORT))
            except OSError:
                pass  # Retry on refresh or network change.

    def permit(self, addr, outbound=False):
        if not local_ip(addr):
            return False
        now = time.monotonic()
        addr = (addr, outbound)
        with self.lock:
            if len(self.attempts) > 512:
                self.attempts = {k: v for k, v in self.attempts.items() if now - v < 2}
            if len(self.attempts) > 512 or now - self.attempts.get(addr, -10) < .5:
                return False
            self.attempts[addr] = now
            return self.slots.acquire(False)

    def receive(self):
        while not self.stopped.is_set():
            try:
                raw, (host, _) = self.udp.recvfrom(8193)
                if len(raw) > 8192:
                    continue
                b = identity(raw)
                uid, port = b["deviceId"], b.get("tcpPort")
                if (uid != self.hub.local.uid and not self.hub.online(uid)
                        and type(port) is int and PORT <= port <= MAX_PORT and self.permit(host, True)):
                    thread(self.session, host, port, uid, None)
            except IO_ERRORS:
                continue

    def accept(self):
        while not self.stopped.is_set():
            try:
                sock, (host, port) = self.listener.accept()
                if self.permit(host):
                    thread(self.session, host, port, None, sock)
                else:
                    sock.close()
            except OSError:
                continue

    def session(self, host, port, target, sock):
        link = None
        try:
            if sock is None:
                sock = socket.create_connection((host, port), timeout=5)
            link = Link(sock, self.hub.local, self.hub.incoming, self.hub.outgoing, self.hub.pin_for, target)
            if self.stopped.is_set() or not self.hub.attach(link):
                return
            thread(link.write_loop)
            for line in link.lines:
                self.hub.receive(link, parse(line))
        except IO_ERRORS:
            pass
        finally:
            if link:
                self.hub.detach(link)
                link.close()
            if sock:
                sock.close()
            self.slots.release()

    def close(self):
        self.stopped.set()
        self.listener.close()
        if self.udp:
            self.udp.close()
