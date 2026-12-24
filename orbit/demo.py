# SPDX-License-Identifier: GPL-3.0-only
"""Local, explicitly selected preview. Never accesses the session bus or chosen files."""
from copy import deepcopy
from .state import blank, device, target


class Demo:
    demo = True

    def __init__(self):
        self.state = blank()
        self.state.update(local="Mi portátil", devices=[
            device("living", "Sala", "desktop", paired=True),
            device("mobile", "Teléfono", "phone", paired=True),
            device("tablet", "Tableta", "tablet"),
        ])
        self._profiles = {}
        self._last = None
        self._notes = []
        self._choose("living")

    def _choose(self, uid):
        self.state = dict(blank(), devices=self.state["devices"],
                          local=self.state["local"], selected=uid)
        self.state["profile"] = self._profiles.get(uid,"auto")
        d = target(self.state)
        if not d or not d["paired"]:
            return
        phone = uid != "living"
        self.state.update(battery=82 if phone else -1, charging=phone,
                          caps=["input", "share", "ping", "clipboard", "media", "volume"]
                          + (["ring"] if phone else []), players=["VLC", "Firefox"],
                          player="VLC", title="Océano pacífico", artist="Costa de Oaxaca",
                          playing=True, volume=45, can_mute=not phone,
                          volume_label="VLC" if phone else "Altavoces")

    def poll(self):
        if self._last != self.state:
            self._last = deepcopy(self.state)
            return deepcopy(self.state)

    def messages(self):
        result, self._notes = self._notes, []
        return result

    def close(self):
        pass

    def send(self, action, value=None):
        d = target(self.state)
        if action == "select":
            self._choose(value)
        elif action in ("pair", "unpair"):
            d["paired"] = action == "pair"
            self._choose(d["id"])
        elif action == "profile":
            self._profiles[d["id"]] = value
            self.state["profile"] = value
        elif action == "volume":
            self.state["volume"] = min(100, max(0, self.state["volume"] + value))
            self.state["muted"] = False
        elif action == "mute":
            self.state["muted"] = not self.state["muted"]
        elif action == "media" and value == "PlayPause":
            self.state["playing"] = not self.state["playing"]
        elif action == "media":
            self.state["title"] = "Sierra Norte" if self.state["title"] != "Sierra Norte" else "Océano pacífico"
        elif action == "player":
            self.state["player"] = value
            if not self.state["can_mute"]:
                self.state["volume_label"] = value
        elif action not in ("move", "scroll"):
            self._notes = ["Demostración local · No se envió nada"]
