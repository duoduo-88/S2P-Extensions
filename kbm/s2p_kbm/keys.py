"""Key, mouse button and controller button names shared with S2P-XInput-Lite.

Keyboard names are S2P's keyboard mapping names (``desktop_output.VK_KEYS``):
the tool sends them to S2P, which presses them through its own output.
"""

from s2p_ext.messages import UserMessageError

MODIFIER_KEYS = ("CTRL", "SHIFT", "ALT", "WIN")
KEY_ORDER = (
    *MODIFIER_KEYS,
    *(chr(code) for code in range(ord("A"), ord("Z") + 1)),
    *(str(digit) for digit in range(10)),
    *(f"F{number}" for number in range(1, 13)),
    "ENTER", "ESC", "SPACE", "TAB", "BACKSPACE", "DELETE", "INSERT",
    "HOME", "END", "PAGEUP", "PAGEDOWN", "UP", "DOWN", "LEFT", "RIGHT",
    "VOLUME_MUTE", "VOLUME_DOWN", "VOLUME_UP",
    "MEDIA_NEXT", "MEDIA_PREV", "MEDIA_STOP", "MEDIA_PLAY_PAUSE",
)
KEY_NAMES = frozenset(KEY_ORDER)
MOUSE_ORDER = ("LEFT", "RIGHT", "MIDDLE")

# Controller buttons a trigger can use (Switch names, before S2P's mapping).
SWITCH_BUTTON_ORDER = (
    "A", "B", "X", "Y", "L", "R", "ZL", "ZR", "MINUS", "PLUS",
    "L_STK", "R_STK", "HOME", "CAPT", "C", "UP", "DOWN", "LEFT", "RIGHT", "GL", "GR",
)

# Windows virtual-key code -> key name, for recording a real keyboard.
VK_TO_KEY = {
    0x10: "SHIFT", 0xA0: "SHIFT", 0xA1: "SHIFT",
    0x11: "CTRL", 0xA2: "CTRL", 0xA3: "CTRL",
    0x12: "ALT", 0xA4: "ALT", 0xA5: "ALT",
    0x5B: "WIN", 0x5C: "WIN",
    **{code: chr(code) for code in range(ord("A"), ord("Z") + 1)},
    **{0x30 + digit: str(digit) for digit in range(10)},
    **{0x70 + index: f"F{index + 1}" for index in range(12)},
    0x0D: "ENTER", 0x1B: "ESC", 0x20: "SPACE", 0x09: "TAB", 0x08: "BACKSPACE",
    0x2E: "DELETE", 0x2D: "INSERT", 0x24: "HOME", 0x23: "END",
    0x21: "PAGEUP", 0x22: "PAGEDOWN",
    0x26: "UP", 0x28: "DOWN", 0x25: "LEFT", 0x27: "RIGHT",
    0xAD: "VOLUME_MUTE", 0xAE: "VOLUME_DOWN", 0xAF: "VOLUME_UP",
    0xB0: "MEDIA_NEXT", 0xB1: "MEDIA_PREV", 0xB2: "MEDIA_STOP", 0xB3: "MEDIA_PLAY_PAUSE",
}


UNKNOWN_KEY = "未知的按鍵：{names}"
UNKNOWN_MOUSE = "未知的滑鼠按鍵：{names}"
UNKNOWN_TRIGGER = "未知的觸發鍵：{names}"


def canonical(names, order, unknown_text):
    """Validated names in display order; a ValueError names the unknown ones."""
    wanted = {str(name).strip().upper() for name in names if str(name).strip()}
    unknown = wanted.difference(order)
    if unknown:
        raise UserMessageError(unknown_text, names=", ".join(sorted(unknown)))
    return tuple(name for name in order if name in wanted)


def parse_keys(text):
    """``"CTRL+C"`` -> ``("CTRL", "C")``; ValueError for unknown names."""
    return canonical(str(text or "").replace(",", "+").split("+"), KEY_ORDER, UNKNOWN_KEY)


def format_keys(keys):
    return "+".join(keys)
