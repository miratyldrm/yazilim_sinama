"""Sandbox: test edilen modulu ayri ve kalici bir surecte yukler, fonksiyon
cagrilarini coverage.py altinda calistirir.

TestRunner her olcumde yeni bir pytest sureci baslatir (~0.8 sn); RL egitiminde
adim basina bu cok pahali. Burada surec bir kez baslar, her cagri milisaniyeler
surer. Cagri zaman asimina ugrarsa (sonsuz dongu) surec oldurulur ve bir sonraki
istekte modul yeniden yuklenir; kapsam birikimini cagiran taraf tuttugu icin
kaybolmaz.

Kapsam tanimi TestRunner ile aynidir (coverage.py JSON raporu): satirlar ve
``(kaynak, hedef)`` dal yaylari.
"""
from __future__ import annotations

import multiprocessing as mp
import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.core.logger import get_logger

log = get_logger(__name__)

LOAD_TIMEOUT = 60.0     # ilk yuklemede sympy gibi buyuk bagimliliklar import edilir


class SandboxError(RuntimeError):
    """Modul yuklenemedi (import hatasi, zaman asimi)."""


@dataclass
class ModuleInfo:
    statements: set[int]
    branches: set[tuple[int, int]]
    executed_lines: set[int]                # yalnizca import ile calisan satirlar
    executed_branches: set[tuple[int, int]]


@dataclass
class CallResult:
    status: str                             # "return", "raise", "timeout" veya "crash"
    value_repr: str = ""                    # donus degerinin repr'i
    literal: bool = False                   # repr geri okunup ayni degeri veriyor mu
    value_type: str = ""
    exception: str = ""                     # istisna sinifinin adi
    builtin_exception: bool = False
    executed_lines: set[int] = field(default_factory=set)
    executed_branches: set[tuple[int, int]] = field(default_factory=set)


class Sandbox:
    def __init__(self, call_timeout: float = 2.0):
        self.call_timeout = call_timeout
        self._ctx = mp.get_context("spawn")
        self._proc = None
        self._conn = None
        self._workdir: str | None = None
        self._loaded: tuple | None = None     # (kaynak, modul adi, import yollari)
        self._stale = False                             # surec yeniden basladi, modul yuklenmeli

    def load(self, source: str, module_name: str = "target", paths: Sequence[str] = ()) -> ModuleInfo:
        """Modulu yukler; onceki modulun yerini alir. ``paths``: modulun kendi importlari
        icin import yoluna eklenen klasorler (ornegin modulun ait oldugu projenin koku)."""
        self._loaded = None
        reply = self._request(("load", source, module_name, tuple(paths)), LOAD_TIMEOUT)
        if reply is None:
            raise SandboxError(f"{module_name}: yukleme zaman asimi")
        if "error" in reply:
            raise SandboxError(f"{module_name}: {reply['error']}")
        self._loaded, self._stale = (source, module_name, tuple(paths)), False
        return ModuleInfo(set(reply["statements"]), _arcs(reply["branches"]),
                          set(reply["lines"]), _arcs(reply["arcs"]))

    def call(self, function: str, args: tuple) -> CallResult:
        """Yuklu moduldeki fonksiyonu cagirir; kapsam o ana kadarki tum cagrilarin birikimidir."""
        if self._loaded is None:
            raise SandboxError("once load() cagrilmali")
        if self._stale:
            self.load(*self._loaded)
        reply = self._request(("call", function, args), self.call_timeout)
        if reply is None:
            self._stale = True
            return CallResult("timeout")
        if "error" in reply:
            return CallResult("crash", exception=reply["error"])
        return CallResult(
            status=reply["status"], value_repr=reply["repr"], literal=reply["literal"],
            value_type=reply["type"], exception=reply["exception"], builtin_exception=reply["builtin"],
            executed_lines=set(reply["lines"]), executed_branches=_arcs(reply["arcs"]),
        )

    def close(self) -> None:
        if self._proc is not None:
            try:
                self._conn.send(("stop",))
                self._proc.join(1)
            except (OSError, ValueError):
                pass
            self._kill()

    def __enter__(self) -> Sandbox:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self) -> None:
        self._kill()

    # ------------------------------------------------------------------ surec

    def _request(self, message: tuple, timeout: float) -> dict | None:
        """Yaniti dondurur; zaman asiminda veya surec olurse sureci kapatip None."""
        if self._proc is None or not self._proc.is_alive():
            self._start()
        try:
            self._conn.send(message)
            if self._conn.poll(timeout):
                return self._conn.recv()
            log.debug("sandbox: zaman asimi (%s sn), surec yeniden baslatilacak", timeout)
        except (EOFError, OSError):
            log.debug("sandbox: surec beklenmedik sekilde kapandi")
        self._kill()
        return None

    def _start(self) -> None:
        from app.models.rl import sandbox_worker

        self._conn, child = self._ctx.Pipe()
        self._workdir = tempfile.mkdtemp(prefix="testgen_sandbox_")
        self._proc = self._ctx.Process(target=sandbox_worker.serve, args=(child, self._workdir),
                                       daemon=True)
        self._proc.start()
        child.close()

    def _kill(self) -> None:
        if self._proc is not None:
            if self._proc.is_alive():
                self._proc.kill()
            self._proc.join(1)
            self._conn.close()
            shutil.rmtree(self._workdir, ignore_errors=True)
            self._proc = self._conn = None


def _arcs(pairs) -> set[tuple[int, int]]:
    return {tuple(p) for p in pairs}
