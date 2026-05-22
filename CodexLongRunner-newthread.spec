# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:\\Users\\fengj\\Desktop\\冯俊达\\律师软件\\tools\\\\codex-longrunner\\gui_entry.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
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
    name='CodexLongRunner-newthread',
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
    version='C:\\Users\\fengj\\Desktop\\冯俊达\\律师软件\\tools\\codex-longrunner\\build\\version_info.txt',
    icon=['C:\\Users\\fengj\\Desktop\\冯俊达\\律师软件\\tools\\codex-longrunner\\installer\\assets\\CodexLongRunner.ico'],
)
