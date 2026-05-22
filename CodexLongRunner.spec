# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = []
hiddenimports += collect_submodules('longrunner')


a = Analysis(
    ['C:\\Users\\fengj\\Desktop\\冯俊达\\codex longrunner\\gui_entry.py'],
    pathex=['C:\\Users\\fengj\\Desktop\\冯俊达\\codex longrunner'],
    binaries=[],
    datas=[],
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
    version='C:\\Users\\fengj\\Desktop\\冯俊达\\codex longrunner\\build\\version_info.txt',
    icon=['C:\\Users\\fengj\\Desktop\\冯俊达\\codex longrunner\\installer\\assets\\CodexLongRunner.ico'],
)
