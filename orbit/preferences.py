# SPDX-License-Identifier: GPL-3.0-only
"""Remember only explicit input overrides, independently for each device."""
import json
import os
from pathlib import Path
import tempfile

PROFILES = ("auto", "android", "linux")


class Preferences:
    def __init__(self, directory=None):
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
        self.dir = Path(directory) if directory else root/"orbit"
        self.path = self.dir/"profiles.json"

    def _profiles(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {k: v for k, v in data.items() if v in ("android", "linux")}

    def read(self, uid):
        return self._profiles().get(uid, "auto")

    def store(self, uid, profile):
        if not uid or profile not in PROFILES:
            raise ValueError("invalid profile")
        profiles = self._profiles()
        if profile == "auto":
            profiles.pop(uid, None)
        else:
            profiles[uid] = profile
        self.dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.dir, delete=False) as f:
            path = Path(f.name)
            try:
                json.dump(profiles, f, sort_keys=True)
                f.flush()
                os.replace(path, self.path)
            finally:
                path.unlink(missing_ok=True)
