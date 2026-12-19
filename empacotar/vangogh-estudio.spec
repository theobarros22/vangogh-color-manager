# SPDX-License-Identifier: Apache-2.0
# PyInstaller: pyinstaller empacotar/vangogh-estudio.spec  (na raiz do repositório)
# Gera dist/VanGogh-Estudio/VanGogh-Estudio.exe (pasta, sem descompactar a cada abertura).
import os
RAIZ = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis([os.path.join(RAIZ, "empacotar", "vangogh_estudio.py")], pathex=[RAIZ],
             datas=[(os.path.join(RAIZ, "dashboard"), "dashboard")],
             excludes=["numpy", "PyOpenColorIO", "colour"], noarchive=False)
a.datas = [d for d in a.datas if not d[0].endswith(".test.js")]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="VanGogh-Estudio", console=True)
coll = COLLECT(exe, a.binaries, a.datas, name="VanGogh-Estudio")
