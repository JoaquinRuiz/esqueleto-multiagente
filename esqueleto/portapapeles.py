"""Copiar al portapapeles: pbcopy en macOS, wl-copy o xclip en Linux, clip en Windows."""

from __future__ import annotations

import shutil
import subprocess

ORDEN = [["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["clip"]]


def copiar(texto: str) -> None:
    for cmd in ORDEN:
        if shutil.which(cmd[0]):
            subprocess.run(cmd, input=texto, text=True, check=True)
            return
    raise RuntimeError("No encuentro con qué copiar al portapapeles (pbcopy, wl-copy, xclip o clip)")
