"""Local logging for BlendVoice.

Every agent event (requests, model replies, actions, failures, recovery turns,
confirmations, costs, state changes), model HTTP status and UI voice events is
written to a rotating log file in the data folder:

    ~/.blendvoice/blendvoice.log     (or BLENDVOICE_LOG_FILE / BLENDVOICE_DATA_DIR)

Environment:
    BLENDVOICE_LOG_LEVEL=DEBUG   include every action/result line (default INFO)
    BLENDVOICE_LOG_FILE=<path>   explicit log file
    BLENDVOICE_LOG_STDERR=1      also mirror INFO+ to stderr (headless debugging)

Nothing is uploaded; the log stays on this PC. API keys are never logged.
"""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOGGER_NAME = "blendvoice"


def log_file(config=None) -> Path:
    env = os.environ.get("BLENDVOICE_LOG_FILE")
    if env:
        return Path(env)
    if config is not None:
        try:
            return Path(config.data_dir) / "blendvoice.log"
        except Exception:
            pass
    data = os.environ.get("BLENDVOICE_DATA_DIR")
    base = Path(data) if data else Path.home() / ".blendvoice"
    return base / "blendvoice.log"


def setup_logging(config=None, level: str | None = None, force: bool = False) -> logging.Logger:
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers and not force:
        return logger
    if force:
        for h in list(logger.handlers):
            try:
                h.close()
            except Exception:
                pass
            logger.removeHandler(h)
    lvl_name = (level or os.environ.get("BLENDVOICE_LOG_LEVEL") or "INFO").upper()
    logger.setLevel(getattr(logging, lvl_name, logging.INFO))
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    path = log_file(config)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(fmt)
        logger.addHandler(fh)
        logger._blendvoice_file = str(path)
    except Exception:
        logger._blendvoice_file = None
    if os.environ.get("BLENDVOICE_LOG_STDERR") == "1":
        sh = logging.StreamHandler()
        sh.setLevel(logging.INFO)
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    logger.propagate = False
    return logger


def get_logger() -> logging.Logger:
    logger = logging.getLogger(_LOGGER_NAME)
    if not logger.handlers:
        setup_logging(None)
    return logger


def current_log_path() -> str | None:
    logger = logging.getLogger(_LOGGER_NAME)
    return getattr(logger, "_blendvoice_file", None)