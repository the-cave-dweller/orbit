# SPDX-License-Identifier: GPL-3.0-only
"""Translate explicit UI actions into the small set of supported KDE Connect inputs."""
from pathlib import Path
from urllib.parse import urlsplit
import json
import math
import os

SPECIAL = dict(delete=1, tab=2, left=4, up=5, right=6, down=7, home=10, enter=12, back=14)
SHORTCUT = dict(select_all="a", copy="c", paste="v")
CLICKS = dict(left="singleclick", right="rightclick", middle="middleclick", double="doubleclick")
INPUT = {"move", "click", "scroll", "type", "key"}


class Unavailable(ValueError):
    """Recoverable, user-facing failure. Never include input or clipboard data."""


def text_value(value, limit):
    if not isinstance(value, str) or not value or "\x00" in value:
        raise Unavailable("Escribe un texto válido.")
    if len(value.encode()) > limit:
        raise Unavailable("El texto es demasiado largo. Prueba a compartirlo como archivo.")
    return value


def input_packet(action, value, android=False):
    if action == "key":
        if android and value in ("home", "back"):
            return {"middleclick" if value == "home" else "backclick": True}
        if value in SHORTCUT:
            return {"ctrl": True, "key": SHORTCUT[value]}
        if value == "space":
            return {"key": " "}
        if value in SPECIAL:
            return {"specialKey": SPECIAL[value]}
    if action == "type":
        return {"key": text_value(value, 4096)}
    if action == "click" and value in CLICKS:
        return {CLICKS[value]: True}
    if action == "move":
        dx, dy = value
        if all(math.isfinite(n) for n in (dx, dy)):
            return {"dx": float(dx), "dy": float(dy)}
    if action == "scroll" and value:
        # The Android accessibility service accumulates 500 units per discrete step.
        return {"scroll": True, "dx": 0, "dy": (500 if android else -120) * (1 if value > 0 else -1)}
    raise Unavailable("Acción de mando desconocida.")


def share_request(action, value):
    if action == "file":
        path = Path(value).absolute()
        if not path.is_file() or not os.access(path, os.R_OK):
            raise Unavailable("No se puede leer ese archivo local.")
        return "shareUrl", path.as_uri()
    text = text_value(value, 32768)
    try:
        url = urlsplit(text)
        if url.scheme in ("https", "http") and url.hostname and not any(c.isspace() for c in text):
            return "shareUrl", text
    except ValueError:
        pass
    return "shareText", text


def output_sink(raw):
    # Qt exposes a JSON document as a byte array ('ay'). A list can be empty.
    try:
        data = json.loads(bytes(raw))
    except (TypeError, ValueError, OverflowError, RecursionError):
        return None
    if not isinstance(data, list):
        return None
    valid = [d for d in data if isinstance(d, dict) and isinstance(d.get("name"), str)
             and d["name"] and type(d.get("volume")) is int
             and type(d.get("maxVolume")) is int and 0 < d["maxVolume"] <= 2147483647]
    return next((d for d in valid if d.get("enabled")), valid[0] if valid else None)


def percent(volume, maximum=100):
    return max(0, min(100, round(100 * volume / maximum)))
