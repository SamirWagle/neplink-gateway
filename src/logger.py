"""Logging setup. Writes to console and to gateway_events table for important events."""

from __future__ import annotations

import logging
from typing import Optional


_LOGGER_NAME = "neplink"


def get_logger(name: str = _LOGGER_NAME) -> logging.Logger:
    log = logging.getLogger(name)
    if log.handlers:
        return log
    log.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    handler.setFormatter(fmt)
    log.addHandler(handler)
    log.propagate = False
    return log


def log_event(level: str, event_type: str, details: str = "", store=None) -> None:
    """Log to console and (best-effort) persist into the gateway_events table."""
    log = get_logger()
    msg = f"{event_type}: {details}" if details else event_type
    lvl = (level or "INFO").upper()
    if lvl == "ERROR":
        log.error(msg)
    elif lvl == "WARNING":
        log.warning(msg)
    elif lvl == "DEBUG":
        log.debug(msg)
    else:
        log.info(msg)

    if store is not None:
        try:
            store.record_event(level=lvl, event_type=event_type, details=details)
        except Exception as e:  # never let logging crash the gateway
            log.warning("failed to persist gateway event: %s", e)
