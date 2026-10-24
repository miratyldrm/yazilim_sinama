import json
import logging
import threading
from logging.handlers import RotatingFileHandler

import pytest

from app.core.config import DEFAULTS, PROJECT_ROOT, ConfigManager
from app.core.logger import Logger, get_logger


@pytest.fixture
def config_file(tmp_path):
    """Her test kendi config.json'u ile temiz bir ConfigManager ve Logger kullanır."""
    path = tmp_path / "config.json"
    Logger.reset()
    ConfigManager.reset()
    yield path
    Logger.reset()
    ConfigManager.reset()


def test_config_is_singleton(config_file):
    a = ConfigManager(config_file)
    b = ConfigManager()
    assert a is b


def test_config_singleton_across_threads(config_file):
    seen = []
    threads = [threading.Thread(target=lambda: seen.append(ConfigManager(config_file))) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len({id(c) for c in seen}) == 1


def test_config_defaults_and_override(config_file):
    config_file.write_text(json.dumps({"runner": {"timeout": 5}}), encoding="utf-8")
    cfg = ConfigManager(config_file)
    assert cfg.get("runner.timeout") == 5
    assert cfg.get("runner.branch") is DEFAULTS["runner"]["branch"]
    assert cfg.get("yok.anahtar", None) is None
    with pytest.raises(KeyError):
        cfg.get("yok.anahtar")
    assert cfg.path("paths.runs_dir") == PROJECT_ROOT / "runs"


def test_config_save_writes_only_changes(config_file):
    cfg = ConfigManager(config_file)
    cfg.set("runner.timeout", 12)
    cfg.save()
    assert json.loads(config_file.read_text(encoding="utf-8")) == {"runner": {"timeout": 12}}

    ConfigManager.reset()
    assert ConfigManager(config_file).get("runner.timeout") == 12


def test_logger_is_singleton_and_writes_file(config_file, tmp_path):
    cfg = ConfigManager(config_file)
    cfg.set("paths.logs_dir", str(tmp_path / "logs"))
    assert Logger() is Logger()

    log = get_logger("deneme")
    assert log.name == "app.deneme"
    log.info("merhaba")
    # Mirat'ın modülleri logging.getLogger(__name__) kullanıyor; onlar da aynı dosyaya düşmeli
    logging.getLogger("app.controllers.x").warning("uyarı")

    for h in logging.getLogger("app").handlers:
        h.flush()
    text = Logger().log_file.read_text(encoding="utf-8")
    assert "INFO app.deneme: merhaba" in text
    assert "WARNING app.controllers.x: uyarı" in text


def test_logger_handlers_added_once(config_file, tmp_path):
    ConfigManager(config_file).set("paths.logs_dir", str(tmp_path / "logs"))
    Logger()
    Logger()
    get_logger("a")
    # pytest de kendi yakalama handler'larını ekliyor; yalnızca dosya handler'ını say
    files = [h for h in logging.getLogger("app").handlers if isinstance(h, RotatingFileHandler)]
    assert len(files) == 1
