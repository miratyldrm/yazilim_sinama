# PyInstaller tanımı: .\scripts\build_exe.ps1 ile derlenir (dist\RLTestUretimi\RLTestUretimi.exe)
from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

datas, binaries, hiddenimports = [], [], []
# TestRunner .exe'yi "exe -m coverage/pytest" diye çağırır; bu paketler ve eklenti bilgileri pakette olmalı
for pkg in ("qt_material", "coverage", "pytest", "_pytest", "pluggy", "iniconfig", "pytest_timeout", "stable_baselines3", "gymnasium"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
for dist in ("pytest", "coverage", "pluggy", "stable_baselines3", "gymnasium", "pytest-timeout"):
    datas += copy_metadata(dist)
hiddenimports += collect_submodules("app")

a = Analysis(["app/main.py"], pathex=["."], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             excludes=["tkinter", "IPython", "notebook", "pandas.tests", "torch.utils.tensorboard"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="RLTestUretimi", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="RLTestUretimi")
