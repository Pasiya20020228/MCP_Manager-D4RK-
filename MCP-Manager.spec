# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import copy_metadata

datas = []
hiddenimports = []
datas += copy_metadata('mcp')
datas += [('build/tunnel', 'tunnel'), ('build/whisper-LICENSE.txt', '.'),
          ('build/sherpa-onnx-whisper-tiny/*.int8.onnx','sherpa-onnx-whisper-tiny'),
          ('build/sherpa-onnx-whisper-tiny/tiny-tokens.txt','sherpa-onnx-whisper-tiny')]
datas += copy_metadata('sherpa-onnx')
datas += [('extension','extension')]
from comtypes.client import GetModule
GetModule("UIAutomationCore.dll")
hiddenimports += collect_submodules('comtypes.gen')
hiddenimports += collect_submodules('uvicorn')


a = Analysis(
    ['manager.py'],
    pathex=[],
    binaries=[('dist/MCP-Bridge.exe', '.'), ('.venv/Lib/site-packages/sherpa_onnx/lib/*.dll','sherpa_onnx/lib')],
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
    [],
    exclude_binaries=True,
    name='MCP-Manager',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='MCP-Manager',
)
