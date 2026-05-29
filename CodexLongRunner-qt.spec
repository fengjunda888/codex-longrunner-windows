# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

# PyInstaller executes .spec with a custom globals() where `__file__` may not be
# defined. Use the injected `SPECPATH` instead.
_ROOT = Path(globals().get("SPECPATH", ".")).resolve()

hiddenimports = []
# Keep Qt build lean: include only the longrunner modules used by qt_entry.py.
# (Avoid pulling in the legacy Tk UI and its dependency surface.)
hiddenimports += [
    "longrunner.appserver_runner",
    "longrunner.desktop_ui_runner",
    "longrunner.mobile_server",
    "longrunner.paths",
    "longrunner.power",
]
hiddenimports += collect_submodules('qfluentwidgets')

a = Analysis(
    [str(_ROOT / 'qt_entry.py')],
    pathex=[str(_ROOT)],
    binaries=[],
    datas=[
        (str(_ROOT / 'VERSION'), '.'),
        (str(_ROOT / 'installer' / 'assets' / 'CodexLongRunner.ico'), 'installer\\assets'),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='CodexLongRunner',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=str(_ROOT / 'build' / 'version_info.txt'),
    icon=[str(_ROOT / 'installer' / 'assets' / 'CodexLongRunner.ico')],
)
