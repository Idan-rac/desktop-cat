"""User settings, stored as JSON in %APPDATA%/DesktopCat/config.json."""
from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULTS = {
    "breed": "orange",
    "user_name": "",
    "sound_enabled": True,
    "sound_volume": 1.0,
    "timer_preset": "short",
    "scale": 2.5,
    "focus_minutes": 25,
    "break_minutes": 5,
    "break_reminder_enabled": True,
    "work_minutes_before_reminder": 50,
    "guard_clicks": 5,
    "guard_pass_minutes": 2,
    "distraction_keywords": [
        "youtube", "reddit", "netflix", "facebook", "instagram", "tiktok",
        "twitter", "twitch", "9gag", "ynet", "mako", "walla",
    ],
}


def _config_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "DesktopCat" / "config.json"


class Config:
    def __init__(self, path: Path | None = None):
        self.path = path or _config_path()
        self.data = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def set(self, key: str, value) -> None:
        self.data[key] = value
        self.save()
