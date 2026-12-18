import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from backend.core.paths import LOGS_DIR


DEFAULT_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
DEFAULT_LOG_FILE_NAME = "backend.log"
DEFAULT_LOG_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_LOG_BACKUP_COUNT = 5


def _build_log_file_path() -> Path:
    file_name = str(os.getenv("LOG_FILE_NAME", DEFAULT_LOG_FILE_NAME)).strip() or DEFAULT_LOG_FILE_NAME
    return LOGS_DIR / file_name


def _has_file_handler(root_logger: logging.Logger, log_path: Path) -> bool:
    resolved = str(log_path.resolve())
    for handler in root_logger.handlers:
        base_filename = getattr(handler, "baseFilename", None)
        if base_filename and str(Path(base_filename).resolve()) == resolved:
            return True
    return False


def configure_logging() -> None:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    root_logger = logging.getLogger()
    log_path = _build_log_file_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(DEFAULT_LOG_FORMAT)

    if root_logger.handlers:
        root_logger.setLevel(level)
    else:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(level)
        stream_handler.setFormatter(formatter)
        root_logger.setLevel(level)
        root_logger.addHandler(stream_handler)

    if not _has_file_handler(root_logger, log_path):
        max_bytes = int(os.getenv("LOG_FILE_MAX_BYTES", str(DEFAULT_LOG_MAX_BYTES)))
        backup_count = int(os.getenv("LOG_FILE_BACKUP_COUNT", str(DEFAULT_LOG_BACKUP_COUNT)))
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
            delay=True,
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    for handler in root_logger.handlers:
        handler.setLevel(level)
        if handler.formatter is None:
            handler.setFormatter(formatter)

    logging.captureWarnings(True)
    logging.getLogger(__name__).info("[logging] Writing backend logs to %s", log_path)
