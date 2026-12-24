# SPDX-License-Identifier: GPL-3.0-only
"""Local device identity, trust pins and pairing verification for protocol 8."""
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile

from gi.repository import Gio


def _openssl(*cmd, data=None):
    try:
        return subprocess.run(["openssl", *cmd], input=data or b"", check=True, timeout=6,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        raise ValueError("No se pudo validar la identidad de Orbit.") from e


def cert_id(pem):
    line = _openssl("x509", "-noout", "-subject", "-nameopt", "RFC2253", data=pem.encode())
    fields = re.findall(rb"(?:^|,)CN=([a-zA-Z0-9_-]{32,38})(?=,|$)", line.strip().removeprefix(b"subject="))
    if len(fields) != 1:
        raise ValueError("Invalid device certificate")
    return fields[0].decode()


def _public(pem):
    pub = _openssl("x509", "-pubkey", "-noout", data=pem.encode())
    return _openssl("pkey", "-pubin", "-outform", "DER", data=pub)


def verification_key(local_pem, remote_pem, timestamp):
    keys = sorted((_public(local_pem), _public(remote_pem)), reverse=True)
    return hashlib.sha256(b"".join(keys) + str(timestamp).encode()).hexdigest()[:8].upper()


def _write(dest, data):
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
        path = Path(tmp.name)
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        os.replace(path, dest)
    finally:
        path.unlink(missing_ok=True)


def read_kde(base):
    entries = {}
    config = configparser.ConfigParser(interpolation=None)
    config.read(base/"trusted_devices", encoding="utf-8")
    for uid in config.sections():
        entry = config[uid]
        if entry.getint("protocolVersion", 0) != 8:
            continue
        pem = entry["certificate"].strip('"').replace("\\n", "\n")
        if cert_id(pem) != uid:
            raise ValueError("Invalid stored certificate")
        entries[uid] = dict(name=entry.get("name", uid), type=entry.get("type", "desktop"),
                            certificate=pem, protocolVersion=8)
    return entries


class Identity:
    def __init__(self, root=None, import_kde=None):
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
        self.root = Path(root) if root else config/"orbit-link"/"identity"
        desktop = os.getenv("XDG_CURRENT_DESKTOP", "").lower()
        self.kind = "phone" if any(v in desktop for v in ("phosh", "mobile")) else "desktop"
        self.name = socket.gethostname()[:48]
        self.root.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.root.exists():
            with tempfile.TemporaryDirectory(dir=self.root.parent) as tmp:
                folder = Path(tmp)
                cert = folder/"certificate.pem"
                key = folder/"privateKey.pem"
                entries = {}
                if import_kde is None:
                    uid = secrets.token_hex(16)
                    _openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:secp384r1",
                             "-nodes", "-days", "3650", "-keyout", str(key), "-out", str(cert),
                             "-subj", "/O=Orbit/CN=" + uid)
                else:
                    source = Path(import_kde)
                    entries = read_kde(source)
                    _write(key, (source/key.name).read_bytes())
                    _write(cert, (source/cert.name).read_bytes())
                key.chmod(0o600)
                cert.chmod(0o600)
                cert_id(cert.read_text())
                if _openssl("pkey", "-pubout", "-outform", "DER", "-in", str(key)) != _public(cert.read_text()):
                    raise ValueError("Certificate and key do not match")
                _write(folder/"trusted.json", json.dumps(entries).encode())
                folder.rename(self.root)
        elif import_kde is not None:
            raise ValueError("Ya existe una identidad local de Orbit.")
        cert = self.root/"certificate.pem"
        self.pem = cert.read_text()
        self.uid = cert_id(self.pem)
        self.certificate = Gio.TlsCertificate.new_from_files(str(cert), str(self.root/"privateKey.pem"))
        self.trusted = json.loads((self.root/"trusted.json").read_bytes())
        for uid, info in self.trusted.items():
            if cert_id(info["certificate"]) != uid:
                raise ValueError("Invalid trusted device")

    def _save(self, entries):
        _write(self.root/"trusted.json", json.dumps(entries).encode())
        self.trusted = entries

    def pin(self, uid, name, kind, cert_pem):
        if uid == self.uid or uid != cert_id(cert_pem):
            raise ValueError("Invalid peer")
        entry = dict(name=name, type=kind, protocolVersion=8, certificate=cert_pem)
        self._save({**self.trusted, uid: entry})

    def forget(self, uid):
        self._save({k:v for k,v in self.trusted.items() if k != uid})
