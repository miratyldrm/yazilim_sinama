"""Sandbox'in alt surecte calisan tarafi. Hizli baslamasi icin yalnizca
standart kutuphane ve coverage import edilir (torch, PySide6 yok).
"""
from __future__ import annotations

import ast
import builtins
import copy
import importlib.util
import json
import os
import sys
from pathlib import Path

import coverage
from coverage.parser import PythonParser

MAX_MODULES = 256  # bellekte tutulan yuklu modul sayisi
MAX_REPR = 2000     # bundan uzun donus degerleri teste sabit olarak yazilmaz


class _Module:
    def __init__(self, workdir: Path, index: int, source: str, name: str):
        self.name = name
        self.dir = workdir / f"m{index}"
        self.dir.mkdir()
        self.path = self.dir / f"{name}.py"
        self.path.write_text(source, encoding="utf-8")
        self.cov = coverage.Coverage(data_file=None, branch=True, include=[str(self.path)],
                                     config_file=False)
        spec = importlib.util.spec_from_file_location(name, self.path)
        self.module = importlib.util.module_from_spec(spec)
        sys.modules[name] = self.module     # dataclass gibi kendi modulune bakan kodlar icin
        self.cov.start()
        try:
            spec.loader.exec_module(self.module)
        finally:
            self.cov.stop()

        # Satirlar ve olasi dallar, TestRunner'in okudugu JSON raporuyla ayni tanimla
        out = self.dir / "coverage.json"
        self.cov.json_report(outfile=str(out))
        info = next(iter(json.loads(out.read_text(encoding="utf-8"))["files"].values()))
        self.statements = set(info["executed_lines"] + info["missing_lines"])
        self.branches = {tuple(b) for b in info.get("executed_branches", []) + info.get("missing_branches", [])}
        # JSON raporu her seferinde dosyayi yeniden cozumler (buyuk modulde ~0.2 sn); cagri
        # basina ham veri okunur, cok satirli ifadeler coverage'in ayristiricisiyla ilk
        # satirlarina cevrilir
        self.parser = PythonParser(filename=str(self.path))
        self.parser.parse_source()
        self.base_lines: set = set()
        self.base_arcs: set = set()
        base = self.executed()      # yalnizca import ile calisanlar
        self.base_lines, self.base_arcs = set(base["lines"]), {tuple(a) for a in base["arcs"]}

    def restart(self) -> dict:
        """Kapsami import sonrasi duruma dondurur. Modul yeniden calistirilmaz; onceki
        cagrilarin degistirdigi modul seviyesindeki degiskenler oldugu gibi kalir."""
        self.cov.erase()
        sys.modules[self.name] = self.module
        return {"statements": sorted(self.statements), "branches": sorted(self.branches)} | self.executed()

    def executed(self) -> dict:
        """O ana kadarki tum cagrilarin birikimli kapsami."""
        data = self.cov.get_data()
        file = next(iter(data.measured_files()), None)
        lines, arcs = set(self.base_lines), set(self.base_arcs)
        if file is not None:
            lines |= self.parser.translate_lines(data.lines(file) or []) & self.statements
            arcs |= set(self.parser.translate_arcs(data.arcs(file) or [])) & self.branches
        return {"lines": sorted(lines), "arcs": sorted(arcs)}

    def call(self, function: str, args: tuple) -> dict:
        fn = getattr(self.module, function)
        args = copy.deepcopy(args)      # fonksiyon listeyi yerinde degistirebilir
        reply = {"status": "return", "repr": "", "literal": False, "type": "", "exception": "",
                 "builtin": False}
        self.cov.start()
        try:
            value = fn(*args)
        except BaseException as e:      # SystemExit, KeyboardInterrupt dahil: surec ayakta kalmali
            reply["status"] = "raise"
            reply["exception"] = type(e).__name__
            reply["builtin"] = getattr(builtins, type(e).__name__, None) is type(e)
        else:
            reply["type"] = type(value).__name__
            reply["repr"], reply["literal"] = _literal_repr(value)
        finally:
            self.cov.stop()
        return reply | self.executed()


def _literal_repr(value) -> tuple[str, bool]:
    try:
        text = repr(value)
        if len(text) > MAX_REPR:
            return "", False
        return text, ast.literal_eval(text) == value
    except Exception:
        return "", False


def serve(conn, workdir: str) -> None:
    """Istek dongusu: ("load", kaynak, ad, import yollari) | ("call", fonksiyon, argumanlar) | ("stop",).
    ``workdir`` cagiran tarafindan olusturulur ve silinir."""
    workdir = Path(workdir)
    os.chdir(workdir)   # test edilen kod goreli yola yazarsa proje klasorune dokunmasin
    devnull = open(os.devnull, "r+", encoding="utf-8")
    sys.stdin, sys.stdout, sys.stderr = devnull, devnull, devnull
    module = None
    loaded: dict[tuple[str, str], _Module] = {}     # ayni ornek her bolumde yeniden import edilmesin
    while True:
        try:
            message = conn.recv()
        except EOFError:
            break
        if message[0] == "stop":
            break
        try:
            if message[0] == "load":
                for path in message[3]:
                    if path not in sys.path:
                        sys.path.append(path)
                key, module = (message[2], message[1]), None
                if key not in loaded:
                    if len(loaded) >= MAX_MODULES:
                        loaded.clear()
                    loaded[key] = _Module(workdir, hash(key) & 0xFFFFFFFF, message[1], message[2])
                module = loaded[key]
                reply = module.restart()
            else:
                reply = module.call(message[1], message[2])
        except BaseException as e:
            reply = {"error": f"{type(e).__name__}: {e}"[:500]}
        conn.send(reply)
