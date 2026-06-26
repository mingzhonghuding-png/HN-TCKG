# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('templates/index.html', 'templates'), ('data.json', '.')]
binaries = [('D:\\tool\\ANACONDA\\envs\\HN-TCKG\\Library\\bin\\libssl-3-x64.dll', '.'), ('D:\\tool\\ANACONDA\\envs\\HN-TCKG\\Library\\bin\\libcrypto-3-x64.dll', '.')]
hiddenimports = ['flask']
tmp_ret = collect_all('ssl')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['D:\\project\\HN-TCKG\\app.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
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
    name='HNTCKG',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
