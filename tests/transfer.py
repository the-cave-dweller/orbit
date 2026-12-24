# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end tests for the isolated KDE Connect loopback receiver."""
from pathlib import Path
import subprocess
import time

from media import verify_isolation
from orbit.client import Client
from orbit.state import target


def pointer():
    raw = subprocess.check_output(["xdotool", "getmouselocation", "--shell"], text=True)
    pos = dict(line.split("=", 1) for line in raw.splitlines())
    return int(pos["X"]), int(pos["Y"])


def check(native=None):
    uid = None if native else verify_isolation()
    home = Path.home()
    received, shared = home/"received", home/"shared"
    client = native or Client()
    state = {}

    def wait(label, condition, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state.update(client.poll() or {})
            if state.get("selected") and (not uid or state["selected"] == uid) and condition():
                print("OK", label, flush=True)
                return
            time.sleep(.025)
        raise AssertionError((label, state, client.messages()))

    try:
        wait("discovery", lambda: target(state)["online"] and not target(state)["paired"])
        client.send("pair")
        wait("pair and load plugins", lambda: {"input", "share", "ping"} <= set(state["caps"]), 25)
        client.send("profile", "linux")
        wait("input profile", lambda: state["profile"] == "linux")
        client.send("type", "Orbit")
        wait("type into receiver", lambda: received.exists() and received.read_text() == "Orbit")
        client.send("key", "left")
        client.send("type", "1")
        wait("left arrow", lambda: received.read_text() == "Orbi1t")
        client.send("key", "delete")
        wait("backspace", lambda: received.read_text() == "Orbit")
        client.send("key", "select_all")
        client.send("type", "ok")
        wait("select all and replace", lambda: received.read_text() == "ok")
        x, y = pointer()
        client.send("move", (18, -7))
        wait("pointer moved 18, -7", lambda: pointer() == (x + 18, y - 7))
        client.send("share", "Prueba de texto")
        wait("shared text in clipboard", lambda: shared.exists() and shared.read_text() == "Prueba de texto")
        folder = home / "Downloads"
        folder.mkdir(exist_ok=True)
        source = home / "Prueba #ó.bin"
        source.write_bytes(bytes(range(256))*256)
        client.send("file", str(source))
        dest = folder / source.name
        wait("file transfer 65536 bytes, exact match", lambda: dest.exists() and dest.read_bytes()==source.read_bytes())
        client.send("unpair")
        wait("unpair disables remote", lambda: not target(state)["paired"] and not state["caps"])
        client.send("type", "blocked")
        time.sleep(.25)
        assert received.read_text() == "ok"
        print("OK input blocked after unpairing")
    finally:
        client.close()


if __name__ == "__main__":
    check()
