"""Where S2P-Sim-Hardware keeps its small settings file."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def data_directory():
    """Next to the EXE when packaged (portable), else the sim/ folder."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


@dataclass
class AppSettings:
    language: str = "zh"
    notice_accepted: bool = False
    # Route S2P's keyboard/mouse mappings through the ESP32 while running.
    use_hardware: bool = True
    tray_hint_shown: bool = False

    @classmethod
    def load(cls, path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        settings = cls()
        for item in fields(cls):
            value = data.get(item.name, getattr(settings, item.name))
            if isinstance(value, type(getattr(settings, item.name))):
                setattr(settings, item.name, value)
        if settings.language not in ("zh", "en"):
            settings.language = "zh"
        return settings

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=path.parent)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(asdict(self), stream, ensure_ascii=False, indent=1)
            os.replace(temp, path)
        except BaseException:
            try:
                os.unlink(temp)
            except OSError:
                pass
            raise
