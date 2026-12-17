"""Steps of a running recording, without converting all of it again each time."""

from __future__ import annotations


class LiveSteps:
    """``convert(events, now, keep_trailing_neutral=True)`` for a growing list.

    Only the last event still grows, so every earlier one is converted once.
    Neighbouring events must differ (as the recorders store them): then each
    event is exactly one step.
    """

    def __init__(self, convert):
        self._convert = convert
        self._settled = []

    def update(self, events, now):
        fresh = self._convert(events[len(self._settled):], now, keep_trailing_neutral=True)
        self._settled += fresh[:-1]
        return self._settled + fresh[-1:]
