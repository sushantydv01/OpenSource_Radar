"""Consistent UTC logging setup for OpenSource Radar."""

from __future__ import annotations

import logging
import sys
import time


class _UTCFormatter(logging.Formatter):
    """Formatter emitting UTC ISO-like timestamps."""

    converter = staticmethod(time.gmtime)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging with UTC timestamps and clean formatting."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        _UTCFormatter(
            fmt="%(asctime)sZ | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
