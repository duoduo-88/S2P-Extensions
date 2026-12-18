"""Errors whose text is shown to the user in the selected language."""

from __future__ import annotations


class UserMessageError(ValueError):
    """``text`` is a source string of the tool's ``i18n.py``; ``values`` fill it."""

    def __init__(self, text, **values):
        super().__init__(text.format(**values))
        self.text = text
        self.values = values


def error_text(exc, tr):
    """``exc`` for the user: translated when it is ours, else as Windows says it."""
    if not isinstance(exc, UserMessageError):
        return str(exc)
    values = {key: tr(value) if isinstance(value, str) else value
              for key, value in exc.values.items()}
    return tr(exc.text).format(**values)
