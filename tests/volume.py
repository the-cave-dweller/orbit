# SPDX-License-Identifier: GPL-3.0-only
"""Check system volume through the real loopback plugins and a private null sink."""
import json
import os
from pathlib import Path
import subprocess
import time

from media import verify_isolation
from orbit.client import Client
from orbit.state import target


def read_sink():
    sock = Path.home() / "runtime/pulse/native"
    server = f"unix:{sock}"
    if os.environ.get("PULSE_SERVER") != server or not sock.is_socket():
        raise RuntimeError("Missing private PulseAudio socket")
    rows = json.loads(subprocess.check_output(
        ["pactl", "--server=" + server, "--format=json", "list", "sinks"], timeout=3))
    if (len(rows) != 1 or rows[0]["name"] != "orbit_silent"
            or rows[0]["properties"]["factory.name"] != "support.null-audio-sink"):
        raise RuntimeError("Expected a single virtual output")
    sink = rows[0]
    levels = {round(v["value"] * 100 / 65536) for v in sink["volume"].values()}
    return levels, sink["mute"]


def check(native=None):
    uid = verify_isolation(native)
    read_sink()
    client = native or Client()
    state = {}

    def wait(label, condition, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state.update(client.poll() or {})
            if state.get("selected") == uid and condition():
                print("OK", label, flush=True)
                return
            time.sleep(.05)
        raise AssertionError((label, state, client.messages(), read_sink()))

    def change(action, delta, expected, mute):
        if verify_isolation(native) != uid or state["volume_label"] != "OrbitSilent":
            raise RuntimeError("Output changed")
        read_sink()
        client.send(action, delta)
        wait(f"{expected}% muted={mute}", lambda: state["volume"] == expected
             and state["muted"] == mute and read_sink() == ({expected}, mute))

    try:
        wait("discovery", lambda: target(state)["online"])
        if not target(state)["paired"]:
            client.send("pair")
        wait("private null sink", lambda: state["can_mute"] and state["volume"] == 100
             and state["volume_label"] == "OrbitSilent" and read_sink() == ({100}, False), 20)
        change("volume", -5, 95, False)
        change("volume", -5, 90, False)
        change("mute", None, 90, True)
        change("mute", None, 90, False)
        change("volume", 5, 95, False)
        change("volume", 5, 100, False)
    finally:
        client.close()


if __name__ == "__main__":
    check()
