# -*- mode: python ; coding: utf-8 -*-

import sys
sys.path.insert(0, SPECPATH)
from parsing.languages import LANGUAGES

block_cipher = None

# Grammars are imported by name at runtime, so PyInstaller cannot see them
GRAMMARS = sorted({spec.module for spec in LANGUAGES.values()})

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
            'jsbeautifier',
            'nbformat',
            'gitdb',
            'git',
            'uvicorn',
            'uvicorn.logging',
            'uvicorn.loops',
            'uvicorn.loops.auto',
            'uvicorn.protocols',
            'uvicorn.protocols.http',
            'uvicorn.protocols.http.auto',
            'uvicorn.protocols.websockets',
            'uvicorn.protocols.websockets.auto',
            'uvicorn.lifespan',
            'uvicorn.lifespan.on',
            'fastapi',
            'fastapi.middleware.cors',
            'pydantic',
            'pydantic.main',
            'requests',
            'multiprocessing',
            'multiprocessing.spawn',
            'tree_sitter',
            *GRAMMARS,
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='loom-backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False, # Set to True if you want to see logs during debugging
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements=None,
)