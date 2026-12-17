"""Singleton ConfigManager: uygulama ayarlarının tek kaynağı.

Varsayılanlar DEFAULTS içindedir. Proje kökünde ``config.json`` varsa üzerine
yazılır; yalnızca değiştirilmek istenen anahtarları içermesi yeterlidir:

    {"runner": {"timeout": 60}}

Kullanım:
    cfg = ConfigManager()
    cfg.get("runner.timeout")          # 60
    cfg.path("paths.runs_dir")         # <proje>/runs
"""
from __future__ import annotations

import copy
import json
import sys
import threading
from pathlib import Path
from typing import Any

# Dondurulmuş (.exe) uygulamada kaynak dosyalar paketin içindedir; data/, runs/, logs/ ve config.json
# kullanıcının görebileceği şekilde .exe'nin yanında aranır.
PROJECT_ROOT = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parents[2])
CONFIG_FILE = PROJECT_ROOT / "config.json"

DEFAULTS: dict[str, Any] = {
    "paths": {
        "data_dir": "data/processed",
        "runs_dir": "runs",
        "logs_dir": "logs",
        "models_dir": "runs/models",    # eğitilmiş RL ajanları
    },
    "runner": {
        "timeout": 30.0,        # bir pytest + coverage çalıştırması için üst sınır (sn)
        "python": None,         # None: uygulamayı çalıştıran yorumlayıcı
        "branch": True,         # dal kapsamı ölçülsün mü
        "keep_workdir": False,  # hata ayıklama için geçici klasör silinmesin
    },
    "mutation": {
        "enabled": False,       # her çalıştırmada mutation score ölçülsün mü (yavaş)
        "max_mutants": 30,      # çalıştırma başına üst sınır; None: hepsi
        "timeout": None,        # mutant başına (sn); None: temel çalıştırmanın 3 katı + 2
        "workers": None,        # paralel pytest süreci; None: işlemci sayısı
        "seed": 0,              # max_mutants aşılınca seçim için
    },
    "rl": {
        "max_steps": 20,                # bölüm başına en fazla test denemesi
        "patience": 8,                  # art arda bu kadar kazançsız adımda bölüm kesilir
        "call_timeout": 2.0,            # sandbox'ta tek fonksiyon çağrısı (sn)
        "seed": 0,
        "reward": "coverage",           # hazır ayar adı (app/models/rl/reward.py) veya alan sözlüğü
        "total_timesteps": 20_000,      # DQN eğitim adımı
        "learning_rate": 5e-4,
        "gamma": 0.95,
        "buffer_size": 50_000,
        "batch_size": 64,
        "learning_starts": 500,
        "target_update_interval": 500,
        "exploration_fraction": 0.4,    # epsilon'un 1.0'dan final değerine indiği eğitim oranı
        "exploration_final_eps": 0.05,
        "net_arch": [64, 64],
        "branch_features": False,       # gözleme kapsanmamış dalların koşul türleri (Hafta 9)
    },
    "logging": {
        "level": "INFO",
        "file": "app.log",      # logs_dir altında
        "max_bytes": 1_000_000,
        "backup_count": 3,
    },
}

_MISSING = object()


def _deep_merge(base: dict, override: dict) -> dict:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


class ConfigManager:
    _instance: ConfigManager | None = None
    _lock = threading.Lock()

    def __new__(cls, config_file: str | Path | None = None) -> ConfigManager:
        # Arayüz (QThread) ve RL tarafı aynı anda ilk erişimi yapabilir
        with cls._lock:
            if cls._instance is None:
                instance = super().__new__(cls)
                instance._file = Path(config_file) if config_file else CONFIG_FILE
                instance._data = {}
                instance.reload()
                cls._instance = instance
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Örneği unutur; bir sonraki ConfigManager() dosyayı yeniden okur. Testler için."""
        with cls._lock:
            cls._instance = None

    @property
    def file(self) -> Path:
        return self._file

    def reload(self) -> None:
        data = copy.deepcopy(DEFAULTS)
        if self._file.exists():
            _deep_merge(data, json.loads(self._file.read_text(encoding="utf-8")))
        self._data = data

    def get(self, key: str, default: Any = _MISSING) -> Any:
        node: Any = self._data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                if default is _MISSING:
                    raise KeyError(key)
                return default
            node = node[part]
        return copy.deepcopy(node)

    def set(self, key: str, value: Any) -> None:
        *parents, last = key.split(".")
        node = self._data
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = value

    def path(self, key: str) -> Path:
        """Ayardaki yolu proje köküne göre mutlak yola çevirir."""
        p = Path(self.get(key))
        return p if p.is_absolute() else PROJECT_ROOT / p

    def as_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    def save(self) -> None:
        """Yalnızca varsayılandan farklı değerleri config.json'a yazar."""
        self._file.write_text(
            json.dumps(_diff(self._data, DEFAULTS), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def _diff(data: dict, defaults: dict) -> dict:
    out = {}
    for key, value in data.items():
        if isinstance(value, dict) and isinstance(defaults.get(key), dict):
            sub = _diff(value, defaults[key])
            if sub:
                out[key] = sub
        elif key not in defaults or defaults[key] != value:
            out[key] = value
    return out
