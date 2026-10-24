"""Singleton Logger: tüm uygulama için tek seferlik log yapılandırması.

``app`` adlı logger'a konsol ve dönen dosya (logs/app.log) handler'ı eklenir.
``app.`` ile başlayan her logger (ör. ``logging.getLogger(__name__)`` ile
``app.controllers.analysis_controller``) bu handler'ları miras alır.

Kullanım:
    from app.core.logger import get_logger
    log = get_logger(__name__)
    log.info("başladı")
"""
from __future__ import annotations

import logging
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.config import ConfigManager

ROOT_LOGGER = "app"
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class Logger:
    _instance: Logger | None = None
    _lock = threading.Lock()

    def __new__(cls) -> Logger:
        with cls._lock:
            if cls._instance is None:
                instance = super().__new__(cls)
                instance._configure()
                cls._instance = instance
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Handler'ları kapatır ve örneği unutur. Testler için."""
        with cls._lock:
            if cls._instance is not None:
                cls._instance._close()
            cls._instance = None

    def _configure(self) -> None:
        cfg = ConfigManager()
        self._root = logging.getLogger(ROOT_LOGGER)
        self._root.setLevel(cfg.get("logging.level"))
        self._root.propagate = False
        formatter = logging.Formatter(FORMAT)

        console = logging.StreamHandler()
        console.setFormatter(formatter)

        logs_dir = cfg.path("paths.logs_dir")
        logs_dir.mkdir(parents=True, exist_ok=True)
        self.log_file: Path = logs_dir / cfg.get("logging.file")
        file_handler = RotatingFileHandler(
            self.log_file,
            maxBytes=cfg.get("logging.max_bytes"),
            backupCount=cfg.get("logging.backup_count"),
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)

        self._handlers = [console, file_handler]
        for handler in self._handlers:
            self._root.addHandler(handler)

    def _close(self) -> None:
        for handler in self._handlers:
            self._root.removeHandler(handler)
            handler.close()

    def get(self, name: str = ROOT_LOGGER) -> logging.Logger:
        if name != ROOT_LOGGER and not name.startswith(ROOT_LOGGER + "."):
            name = f"{ROOT_LOGGER}.{name}"
        return logging.getLogger(name)


def get_logger(name: str = ROOT_LOGGER) -> logging.Logger:
    return Logger().get(name)
