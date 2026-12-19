# SPDX-License-Identifier: Apache-2.0
"""Entrada do executável do estúdio (PyInstaller).

Sem argumentos, pede a pasta do filme numa janela; com argumentos, repassa para
`python -m vangogh estudio`. O FFmpeg não vai no executável (licença GPL dos builds com
x264/x265): usa o do PATH, VANGOGH_FFMPEG/VANGOGH_FFPROBE, ou um ffmpeg.exe ao lado do .exe.
"""
import os
import sys
from pathlib import Path

from vangogh.__main__ import main


def _ffmpeg_ao_lado():
    base = Path(sys.executable).resolve().parent
    for nome in ("ffmpeg", "ffprobe"):
        exe = base / f"{nome}.exe"
        if exe.exists() and not os.environ.get(f"VANGOGH_{nome.upper()}"):
            os.environ[f"VANGOGH_{nome.upper()}"] = str(exe)


def _pedir_pasta():
    try:
        import tkinter
        from tkinter import filedialog
        raiz = tkinter.Tk()
        raiz.withdraw()
        pasta = filedialog.askdirectory(title="VanGogh · pasta com os vídeos do filme")
        raiz.destroy()
        return pasta or None
    except Exception:  # noqa: BLE001 - sem Tk, pede no terminal
        return input("Pasta com os vídeos do filme: ").strip().strip('"') or None


if __name__ == "__main__":
    _ffmpeg_ao_lado()
    args = sys.argv[1:]
    if not args:
        pasta = _pedir_pasta()
        if not pasta:
            sys.exit(0)
        args = ["--pasta", pasta]
    sys.exit(main(["estudio", *args]))
