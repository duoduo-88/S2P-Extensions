"""Macro data: a list of controller states, each held for a duration."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from s2p_ext.messages import UserMessageError

FORMAT = "s2p-macro"
FORMAT_VERSION = 1
BUTTON_ORDER = (
    "A", "B", "X", "Y", "LB", "RB", "BACK", "START", "GUIDE",
    "L_STK", "R_STK", "UP", "DOWN", "LEFT", "RIGHT",
)
MIN_STEP_MS = 1
MAX_STEP_MS = 600_000
MAX_STEPS = 100_000
MAX_FILE_STEM = 80  # characters of a macro's name used for its file name
NEUTRAL_STICK = (0, 0)
# "press": the trigger plays the macro once (Repeat times) and stops it when
# pressed again.  "hold": the macro repeats while the trigger is held and
# stops when it is let go.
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


def canonical_buttons(buttons):
    wanted = {str(name).strip().upper() for name in buttons}
    unknown = wanted.difference(BUTTON_ORDER)
    if unknown:
        raise MacroFormatError("未知的按鍵：{names}", names=", ".join(sorted(unknown)))
    return tuple(name for name in BUTTON_ORDER if name in wanted)


def _stick(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise MacroFormatError("「{label}」必須有 X 與 Y 兩個數值", label=label)
    return (
        _int(value[0], -32768, 32767, label),
        _int(value[1], -32768, 32767, label),
    )


@dataclass(frozen=True)
class Step:
    """One controller state held for ``duration_ms``."""

    duration_ms: int
    buttons: tuple = ()
    lt: int = 0
    rt: int = 0
    left: tuple = NEUTRAL_STICK
    right: tuple = NEUTRAL_STICK

    def __post_init__(self):
        _int(self.duration_ms, MIN_STEP_MS, MAX_STEP_MS, "持續時間")
        object.__setattr__(self, "buttons", canonical_buttons(self.buttons))
        _int(self.lt, 0, 255, "LT")
        _int(self.rt, 0, 255, "RT")
        object.__setattr__(self, "left", _stick(self.left, "左搖桿"))
        object.__setattr__(self, "right", _stick(self.right, "右搖桿"))

    @property
    def is_neutral(self):
        return self.same_input(Step(1))

    def same_input(self, other):
        return (self.buttons, self.lt, self.rt, self.left, self.right) == (
            other.buttons, other.lt, other.rt, other.left, other.right
        )

    def uses_stick(self, side):
        return (self.left if side == "left" else self.right) != NEUTRAL_STICK

    def to_dict(self):
        data = {"duration_ms": self.duration_ms, "buttons": list(self.buttons)}
        if self.lt:
            data["lt"] = self.lt
        if self.rt:
            data["rt"] = self.rt
        if self.left != NEUTRAL_STICK:
            data["left"] = list(self.left)
        if self.right != NEUTRAL_STICK:
            data["right"] = list(self.right)
        return data

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise MacroFormatError("步驟格式錯誤")
        buttons = data.get("buttons", [])
        if not isinstance(buttons, list):
            raise MacroFormatError("步驟格式錯誤")
        return cls(
            duration_ms=data.get("duration_ms"),
            buttons=tuple(buttons),
            lt=data.get("lt", 0),
            rt=data.get("rt", 0),
            # Passed as-is: _stick() validates the shape, so null or a number
            # becomes a MacroFormatError instead of a TypeError from tuple().
            left=data.get("left", NEUTRAL_STICK),
            right=data.get("right", NEUTRAL_STICK),
        )


@dataclass
class Macro:
    name: str
    steps: list = field(default_factory=list)
    # Controller buttons that, held together, start (or stop) this macro.
    trigger: tuple = ()
    trigger_mode: str = "press"

    @property
    def total_ms(self):
        return sum(step.duration_ms for step in self.steps)

    def sticks_used(self):
        return {
            side for side in ("left", "right")
            if any(step.uses_stick(side) for step in self.steps)
        }

    def to_dict(self):
        data = {
            "format": FORMAT,
            "version": FORMAT_VERSION,
            "name": self.name,
            "steps": [step.to_dict() for step in self.steps],
        }
        if self.trigger:
            data["trigger"] = list(canonical_buttons(self.trigger))
        if self.trigger_mode != "press":
            data["trigger_mode"] = self.trigger_mode
        return data

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise MacroFormatError("不是 S2P-Joystick-Macro 的巨集檔案")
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
        # Older files have no trigger_mode; older tools ignore it.
        trigger_mode = data.get("trigger_mode", "press")
        if trigger_mode not in TRIGGER_MODES:
            raise MacroFormatError("觸發鍵格式錯誤")
        return cls(
            name=name,
            steps=[Step.from_dict(item) for item in steps],
            trigger=canonical_buttons(trigger),
            trigger_mode=trigger_mode,
        )


def events_to_steps(events, end_time, keep_trailing_neutral=False):
    """Turn recorded ``(seconds, Step-with-dummy-duration)`` changes into steps.

    Leading neutral time is not recorded by the recorder; a trailing neutral
    state is dropped because playback always releases everything at the end
    (the live preview keeps it so the current release is visible).
    """
    steps = []
    for index, (stamp, state) in enumerate(events):
        until = events[index + 1][0] if index + 1 < len(events) else end_time
        duration = max(MIN_STEP_MS, min(MAX_STEP_MS, round((until - stamp) * 1000)))
        if steps and steps[-1].same_input(state):
            previous = steps[-1]
            steps[-1] = Step(
                min(MAX_STEP_MS, previous.duration_ms + duration),
                previous.buttons, previous.lt, previous.rt, previous.left, previous.right,
            )
            continue
        steps.append(Step(duration, state.buttons, state.lt, state.rt, state.left, state.right))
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
            # Safety net: any other malformed value is a format error, so
            # Import... shows a message and the macro list skips the file.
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
        """``{macro name: (trigger buttons, trigger mode)}`` for every macro that has one."""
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

    def triggers(self):
        """``{macro name: trigger buttons}`` for every macro that has one."""
        return {name: buttons for name, (buttons, _mode) in self.trigger_settings().items()}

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
        return macro
