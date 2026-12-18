"""Cat sounds. Files live in deskcat/assets/sounds/:

  purr.*    played when you pet the cat (click)
  meow*.*   played when a timer starts or ends (one is picked at random if there are several)

Any of .wav / .mp3 / .ogg works. Missing files are simply silent.
"""
from __future__ import annotations

import random
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl

SOUND_DIR = Path(__file__).parent / "assets" / "sounds"
EXTENSIONS = (".wav", ".mp3", ".ogg")

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    _HAVE_MULTIMEDIA = True
except ImportError:  # very old / stripped PySide6 builds
    _HAVE_MULTIMEDIA = False


class Sounds(QObject):
    def __init__(self, config):
        super().__init__()
        self.config = config
        self._players: dict[str, tuple] = {}
        self._cutoffs: dict[str, QTimer] = {}

    def _files(self, prefix: str) -> list[Path]:
        if not SOUND_DIR.exists():
            return []
        return sorted(p for p in SOUND_DIR.iterdir() if p.stem.startswith(prefix) and p.suffix.lower() in EXTENSIONS)

    def _player(self, name: str):
        if name not in self._players:
            out = QAudioOutput(self)
            player = QMediaPlayer(self)
            player.setAudioOutput(out)
            self._players[name] = (player, out)
        return self._players[name]

    def play(self, prefix: str, volume: float = 0.7, restart: bool = True,
             max_seconds: float | None = None, fade_seconds: float = 0.8) -> bool:
        """Play one file whose name starts with `prefix`. Returns False if nothing was played."""
        if not _HAVE_MULTIMEDIA or not self.config.data.get("sound_enabled", True):
            return False
        files = self._files(prefix)
        if not files:
            return False
        player, out = self._player(prefix)
        if not restart and player.playbackState() == QMediaPlayer.PlayingState:
            return True  # e.g. keep purring, don't restart on every click
        level = volume * float(self.config.data.get("sound_volume", 1.0))
        out.setVolume(level)
        player.setSource(QUrl.fromLocalFile(str(random.choice(files))))
        player.play()
        if max_seconds:
            self._cut_after(prefix, player, out, level, max_seconds, fade_seconds)
        return True

    def _cut_after(self, prefix, player, out, level, max_seconds, fade_seconds) -> None:
        """Play only the first `max_seconds`, fading out over the last `fade_seconds`."""
        old = self._cutoffs.pop(prefix, None)
        if old is not None:
            old.stop()
        steps = max(1, int(fade_seconds * 20))  # 20 volume steps per second
        state = {"t": 0.0}
        timer = QTimer(self)
        timer.setInterval(50)

        def tick():
            state["t"] += 0.05
            fade_start = max_seconds - fade_seconds
            if state["t"] >= max_seconds:
                timer.stop()
                player.stop()
                out.setVolume(level)
            elif state["t"] >= fade_start:
                out.setVolume(level * (1 - (state["t"] - fade_start) / fade_seconds))

        timer.timeout.connect(tick)
        timer.start()
        self._cutoffs[prefix] = timer

    def purr(self) -> bool:
        return self.play("purr", volume=0.8, restart=False, max_seconds=5.0, fade_seconds=0.8)

    def meow(self) -> bool:
        return self.play("meow", volume=0.7)

    def stop_all(self) -> None:
        for player, _ in self._players.values():
            player.stop()
