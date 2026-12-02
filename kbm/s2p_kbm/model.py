"""Keyboard/mouse macro data: a list of held keys and buttons, each with a duration."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .keys import KEY_ORDER, MOUSE_ORDER, SWITCH_BUTTON_ORDER, canonical

FORMAT = "s2p-kbm-macro"
FORMAT_VERSION = 1
MIN_STEP_MS = 1
MAX_STEP_MS = 600_000
MAX_STEPS = 100_000
MAX_KEYS = 16  # S2P's limit per tool
# "press": the trigger plays the macro once and stops it when pressed again.
# "hold": the macro repeats while the trigger is held and stops on release.
TRIGGER_MODES = ("press", "hold")


class MacroFormatError(ValueError):
    pass


def _canonical(names, order, label):
    try:
        return canonical(names, order, label)
    except ValueError as exc:
        raise MacroFormatError(str(exc)) from None


def _duration(value):
    if isinstance(value, bool) or not isinstance(value, int) or not MIN_STEP_MS <= value <= MAX_STEP_MS:
        raise MacroFormatError(f"duration_ms must be an integer from {MIN_STEP_MS} to {MAX_STEP_MS}")
    return value


@dataclass(frozen=True)
class Step:
    """Keyboard keys and mouse buttons held together for ``duration_ms``."""

    duration_ms: int
    keys: tuple = ()
    mouse: tuple = ()

    def __post_init__(self):
        _duration(self.duration_ms)
        keys = _canonical(self.keys, KEY_ORDER, "key")
        if len(keys) > MAX_KEYS:
            raise MacroFormatError(f"at most {MAX_KEYS} keys per step")
        object.__setattr__(self, "keys", keys)
        object.__setattr__(self, "mouse", _canonical(self.mouse, MOUSE_ORDER, "mouse button"))

    @property
    def is_neutral(self):
        return not self.keys and not self.mouse

    def same_input(self, other):
        return (self.keys, self.mouse) == (other.keys, other.mouse)

    def to_dict(self):
        data = {"duration_ms": self.duration_ms, "keys": list(self.keys)}
        if self.mouse:
            data["mouse"] = list(self.mouse)
        return data

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise MacroFormatError("each step must be an object")
        keys, mouse = data.get("keys", []), data.get("mouse", [])
        if not isinstance(keys, list) or not isinstance(mouse, list):
            raise MacroFormatError("keys and mouse must be lists")
        return cls(duration_ms=data.get("duration_ms"), keys=tuple(keys), mouse=tuple(mouse))


@dataclass
class Macro:
    name: str
    steps: list = field(default_factory=list)
    # Controller buttons (Switch names, before S2P's mapping) that start it.
    trigger: tuple = ()
    trigger_mode: str = "press"

    @property
    def total_ms(self):
        return sum(step.duration_ms for step in self.steps)

    def to_dict(self):
        data = {
            "format": FORMAT,
            "version": FORMAT_VERSION,
            "name": self.name,
            "steps": [step.to_dict() for step in self.steps],
        }
        if self.trigger:
            data["trigger"] = list(_canonical(self.trigger, SWITCH_BUTTON_ORDER, "trigger button"))
        if self.trigger_mode != "press":
            data["trigger_mode"] = self.trigger_mode
        return data

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise MacroFormatError("not an S2P-KBM-Macro file")
        if data.get("version") != FORMAT_VERSION:
            raise MacroFormatError(f"unsupported macro version {data.get('version')!r}")
        name = str(data.get("name") or "").strip()
        steps = data.get("steps")
        if not name:
            raise MacroFormatError("macro name is missing")
        if not isinstance(steps, list) or len(steps) > MAX_STEPS:
            raise MacroFormatError("steps must be a list")
        trigger = data.get("trigger", [])
        if not isinstance(trigger, list):
            raise MacroFormatError("trigger must be a list of buttons")
        trigger_mode = data.get("trigger_mode", "press")
        if trigger_mode not in TRIGGER_MODES:
            raise MacroFormatError(f"trigger_mode must be one of {', '.join(TRIGGER_MODES)}")
        return cls(
            name=name,
            steps=[Step.from_dict(item) for item in steps],
            trigger=_canonical(trigger, SWITCH_BUTTON_ORDER, "trigger button"),
            trigger_mode=trigger_mode,
        )


def events_to_steps(events, end_time, keep_trailing_neutral=False):
    """Recorded ``(seconds, keys, mouse)`` changes -> steps.

    Recording starts at the first change, so there is no leading idle time.
    A trailing neutral state is dropped (playback releases everything at the
    end) unless the live preview wants to show the current release.
    """
    steps = []
    for index, (stamp, keys, mouse) in enumerate(events):
        until = events[index + 1][0] if index + 1 < len(events) else end_time
        duration = max(MIN_STEP_MS, min(MAX_STEP_MS, round((until - stamp) * 1000)))
        state = Step(duration, tuple(keys), tuple(mouse))
        if steps and steps[-1].same_input(state):
            previous = steps[-1]
            steps[-1] = Step(min(MAX_STEP_MS, previous.duration_ms + duration),
                             previous.keys, previous.mouse)
            continue
        steps.append(state)
    while steps and steps[-1].is_neutral and not keep_trailing_neutral:
        steps.pop()
    return steps


_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_file_stem(name):
    stem = _UNSAFE.sub("_", str(name)).strip(" .")
    return stem[:80] or "macro"


class MacroLibrary:
    """Macros stored as one JSON file each in ``folder``."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def path_for(self, name):
        return self.folder / f"{safe_file_stem(name)}.json"

    def names(self):
        if not self.folder.is_dir():
            return []
        found = []
        for path in sorted(self.folder.glob("*.json"), key=lambda item: item.stem.lower()):
            try:
                found.append(self.load_file(path).name)
            except (OSError, ValueError):
                continue
        return found

    @staticmethod
    def load_file(path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except ValueError as exc:
            raise MacroFormatError("macro file is not valid JSON") from exc
        try:
            return Macro.from_dict(data)
        except (TypeError, AttributeError, KeyError) as exc:
            raise MacroFormatError(f"invalid macro file: {exc}") from exc

    def load(self, name):
        return self.load_file(self.path_for(name))

    def exists(self, name):
        return self.path_for(name).exists()

    def save(self, macro):
        self.folder.mkdir(parents=True, exist_ok=True)
        self.write_file(macro, self.path_for(macro.name))

    @staticmethod
    def write_file(macro, path):
        """Atomic write: a crash never leaves a half-written macro."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(macro.to_dict(), ensure_ascii=False, indent=1)
        handle, temp = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=path.parent)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(text)
            os.replace(temp, path)
        except BaseException:
            try:
                os.unlink(temp)
            except OSError:
                pass
            raise

    def delete(self, name):
        self.path_for(name).unlink(missing_ok=True)

    def trigger_settings(self):
        """``{macro name: (trigger buttons, trigger mode)}`` for macros that have one."""
        found = {}
        if not self.folder.is_dir():
            return found
        for path in self.folder.glob("*.json"):
            try:
                macro = self.load_file(path)
            except (OSError, ValueError):
                continue
            if macro.trigger:
                found[macro.name] = (macro.trigger, macro.trigger_mode)
        return found

    def rename(self, old, new):
        macro = self.load(old)
        macro.name = new
        self.save(macro)
        if self.path_for(old) != self.path_for(new):
            self.delete(old)
