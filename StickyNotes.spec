# -*- mode: python ; coding: utf-8 -*-
# Build with:  pyinstaller --noconfirm --clean StickyNotes.spec
# Result: dist/StickyNotes/StickyNotes.exe (keep the _internal folder next to it).

a = Analysis(
    ["sticky_notes.pyw"],
    datas=[("stickynotes/assets", "stickynotes/assets")],
    excludes=["numpy", "pytest", "unittest.mock"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="StickyNotes",
    console=False,
    upx=False,
    icon=["stickynotes/assets/StickyNotes.ico"],
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="StickyNotes")
