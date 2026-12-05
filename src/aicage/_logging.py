import logging
import os

from aicage.paths import GLOBAL_LOG_PATH

_LOGGER_NAME = "aicage"
_LOG_LEVEL_ENV = "AICAGE_LOG_LEVEL"
_DEFAULT_LEVEL = "INFO"


def get_logger() -> logging.Logger:
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers:
        return logger

    log_path = GLOBAL_LOG_PATH
    log_path.parent.mkdir(parents=True, exist_ok=True)

    level = _resolve_level(os.getenv(_LOG_LEVEL_ENV, _DEFAULT_LEVEL))
    logger.setLevel(level)
    logger.propagate = False

    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setLevel(level)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    logger.addHandler(handler)
    return logger


def _resolve_level(raw_level: str) -> int:
    normalized = raw_level.strip().upper()
    return logging.getLevelNamesMapping().get(normalized, logging.INFO)
