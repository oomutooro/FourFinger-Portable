"""Separate, size-limited logs for the two long-running paper loops."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def worker_log(name):
    logger = logging.getLogger(f"fourfinger.{name}")
    if not logger.handlers:
        handler = RotatingFileHandler(
            Path(__file__).with_name(name),
            maxBytes=512_000,
            backupCount=2,
            encoding="utf8",
            delay=True,
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        logger.addHandler(handler)
        logger.propagate = False
    return logger
