"""Keyboard/mouse macro data: a list of held keys and buttons, each with a duration."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from s2p_ext.messages import UserMessageError

from .keys import (
    KEY_ORDER,
    MOUSE_ORDER,
    SWITCH_BUTTON_ORDER,
    UNKNOWN_KEY,
    UNKNOWN_MOUSE,
    UNKNOWN_TRIGGER,
    canonical,
)

FORMAT = "s2p-kbm-macro"
FORMAT_VERSION = 1
MIN_STEP_MS = 1
MAX_STEP_MS = 600_000
MAX_STEPS = 100_000
MAX_FILE_STEM = 80  # characters of a macro's name used for its file name
MAX_KEYS = 16  # S2P's limit per tool
# "press": the trigger plays the macro once and stops it when pressed again.
# "hold": the macro repeats while the trigger is held and stops on release.
TRIGGER_MODES = ("press", "hold")


TOO_MANY_STEPS = "巨集最多 {limit} 步"
INT_RANGE = "「{label}」必須是 {low} 到 {high} 的整數"


class MacroFormatError(UserMessageError):
    pass


def parse_int(text, low, high, label):
    """A whole number typed by the user."""
    try:
        return _int(int(text), low, high, label)
    except ValueError:
        raise MacroFormatError(INT_RANGE, label=label, low=low, high=high) from None


def _int(value, low, high, label):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise MacroFormatError(INT_RANGE, label=label, low=low, high=high)
    return value


def _canonical(names, order, unknown_text):
    try:
        return canonical(names, order, unknown_text)
    except UserMessageError as exc:
        raise MacroFormatError(exc.text, **exc.values) from None


@dataclass(frozen=True)
class Step:
    """Keyboard keys and mouse buttons held together for ``duration_ms``."""

    duration_ms: int
    keys: tuple = ()
    mouse: tuple = ()

    def __post_init__(self):
        _int(self.duration_ms, MIN_STEP_MS, MAX_STEP_MS, "持續時間")
        keys = _canonical(self.keys, KEY_ORDER, UNKNOWN_KEY)
        if len(keys) > MAX_KEYS:
            raise MacroFormatError("每個步驟最多 {limit} 個按鍵", limit=MAX_KEYS)
        object.__setattr__(self, "keys", keys)
        object.__setattr__(self, "mouse", _canonical(self.mouse, MOUSE_ORDER, UNKNOWN_MOUSE))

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
            raise MacroFormatError("步驟格式錯誤")
        keys, mouse = data.get("keys", []), data.get("mouse", [])
        if not isinstance(keys, list) or not isinstance(mouse, list):
            raise MacroFormatError("步驟格式錯誤")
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
            data["trigger"] = list(_canonical(self.trigger, SWITCH_BUTTON_ORDER, UNKNOWN_TRIGGER))
        if self.trigger_mode != "press":
            data["trigger_mode"] = self.trigger_mode
        return data

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise MacroFormatError("不是 S2P-KBM-Macro 的巨集檔案")
        version = data.get("version")
        if version is None:
            raise MacroFormatError("缺少巨集版本")
        if version != FORMAT_VERSION:
            raise MacroFormatError("不支援的巨集版本：{version}", version=version)
        name = str(data.get("name") or "").strip()
        steps = data.get("steps")
        if not name:
            raise MacroFormatError("缺少巨集名稱")
        if not isinstance(steps, list):
            raise MacroFormatError("步驟格式錯誤")
        if len(steps) > MAX_STEPS:
            raise MacroFormatError(TOO_MANY_STEPS, limit=MAX_STEPS)
        trigger = data.get("trigger", [])
        if not isinstance(trigger, list):
            raise MacroFormatError("觸發鍵格式錯誤")
        trigger_mode = data.get("trigger_mode", "press")
        if trigger_mode not in TRIGGER_MODES:
            raise MacroFormatError("觸發鍵格式錯誤")
        return cls(
            name=name,
            steps=[Step.from_dict(item) for item in steps],
            trigger=_canonical(trigger, SWITCH_BUTTON_ORDER, UNKNOWN_TRIGGER),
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
    return stem[:MAX_FILE_STEM] or "macro"


class MacroLibrary:
    """Macros stored as one JSON file each in ``folder``."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def path_for(self, name):
        stem = safe_file_stem(name)
        if stem != name and not _UNSAFE.search(name):
            # A file named by hand in a way this tool would not name it.
            exact = self.folder / f"{name}.json"
            if os.path.isfile(exact):
                return exact
        return self.folder / f"{stem}.json"

    def _files(self):
        """Macro files, without what an interrupted save left (see write_file)."""
        return [path for path in self.folder.glob("*.json") if not path.name.startswith(".tmp-")]

    def names(self):
        if not self.folder.is_dir():
            return []
        found = []
        for path in sorted(self._files(), key=lambda item: item.stem.lower()):
            try:
                found.append(self._read(path).name)
            except (OSError, ValueError):
                continue
        return found

    @staticmethod
    def load_file(path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            raise MacroFormatError("不是有效的 JSON 檔案") from exc
        try:
            return Macro.from_dict(data)
        except (TypeError, AttributeError, KeyError) as exc:
            raise MacroFormatError("巨集檔案格式錯誤") from exc

    def load(self, name):
        return self._read(self.path_for(name))

    def _read(self, path):
        """A macro of this folder.  A file copied or renamed by hand goes by
        its file name, so every name is unique and opens its own file."""
        macro = self.load_file(path)
        if self.path_for(macro.name) != path:
            macro.name = path.stem
        return macro

    def exists(self, name):
        return self.path_for(name).exists()

    def same_file(self, first, second):
        """True for names that differ only in ways a file name cannot show,
        such as upper and lower case."""
        return self.path_for(first) == self.path_for(second)

    def save(self, macro):
        self.folder.mkdir(parents=True, exist_ok=True)
        self.write_file(macro, self.path_for(macro.name))

    @staticmethod
    def write_file(macro, path):
        """Atomic write: a crash never leaves a half-written macro."""
        if len(macro.steps) > MAX_STEPS:
            raise MacroFormatError(TOO_MANY_STEPS, limit=MAX_STEPS)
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
        for path in self._files():
            try:
                macro = self._read(path)
            except (OSError, ValueError):
                continue
            if macro.trigger:
                found[macro.name] = (macro.trigger, macro.trigger_mode)
        return found

    def rename(self, old, new):
        macro = self.load(old)
        macro.name = new
        source = self.path_for(old)
        self.save(macro)
        if source != self.path_for(new):
            try:
                source.unlink(missing_ok=True)
            except OSError:
                self.delete(new)  # keep one copy, under the old name
                raise
