"""Agente de ingesta: trae piezas de cada fuente al estado, sin duplicar.

Una fuente sabe leer lo suyo entero y convertir cada cosa cruda en una Pieza. La ingesta no sabe de dónde vienen: le da
igual un RSS, una API o una carpeta. Cada vez se relee la fuente entera y el estado hace un upsert por id, así que lo
que no ha cambiado no cuenta y lo que sí se actualiza.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from esqueleto.estado import Estado
from esqueleto.modelos import Pieza


class Fuente(Protocol):
    def leer(self) -> Iterable[dict]: ...            # la fuente entera, cada vez
    def normalizar(self, crudo: dict) -> Pieza: ...


def ingerir(fuentes: list[Fuente], estado: Estado) -> int:
    cambios = 0
    for fuente in fuentes:
        for crudo in fuente.leer():
            cambios += estado.upsert(fuente.normalizar(crudo))   # misma id, misma fila
    return cambios


class FuenteCarpeta:
    """Una carpeta de ficheros .md o .txt: cada uno es una pieza. La primera línea que empieza por «# » es el título.

    Es la fuente de ejemplo: sirve para probar el sistema sin red. Una de verdad (RSS, YouTube, GitHub) solo tiene que
    cumplir el mismo protocolo.
    """

    def __init__(self, carpeta: Path | str, tipo: str = "post", base_url: str = "https://example.com/"):
        self.carpeta, self.tipo, self.base_url = Path(carpeta), tipo, base_url.rstrip("/") + "/"
        self.nombre = f"carpeta:{self.carpeta}"

    def leer(self) -> Iterable[dict]:
        for ruta in sorted(self.carpeta.glob("*.md")) + sorted(self.carpeta.glob("*.txt")):
            yield {"slug": ruta.stem, "texto": ruta.read_text(encoding="utf-8")}

    def normalizar(self, crudo: dict) -> Pieza:
        lineas = crudo["texto"].splitlines()
        titulo = next((l[2:].strip() for l in lineas if l.startswith("# ")), crudo["slug"])
        return Pieza(id=f"{self.tipo}:{crudo['slug']}", tipo=self.tipo, titulo=titulo, texto=crudo["texto"],
                     url=f"{self.base_url}{crudo['slug']}/")
