"""Agente de ingesta: trae piezas de cada fuente al estado, sin duplicar.

Una fuente sabe leer lo suyo desde una fecha y convertir cada cosa cruda en una Pieza. La ingesta no sabe de dónde
vienen: le da igual un RSS, una API o una carpeta.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from esqueleto.estado import Estado
from esqueleto.modelos import Pieza


class Fuente(Protocol):
    def leer(self, desde: datetime) -> Iterable[dict]: ...
    def normalizar(self, crudo: dict) -> Pieza: ...


def ingerir(fuentes: list[Fuente], estado: Estado) -> int:
    nuevas = 0
    for fuente in fuentes:
        empiezo = datetime.now(timezone.utc)
        for crudo in fuente.leer(desde=estado.ultima_lectura(fuente)):
            nuevas += estado.upsert(fuente.normalizar(crudo))   # misma id, misma fila
        estado.marcar_lectura(fuente, empiezo)                  # la próxima vez, solo lo que cambie desde aquí
    return nuevas


class FuenteCarpeta:
    """Una carpeta de ficheros .md o .txt: cada uno es una pieza. La primera línea que empieza por «# » es el título.

    Es la fuente de ejemplo: sirve para probar el sistema sin red. Una de verdad (RSS, YouTube, GitHub) solo tiene que
    cumplir el mismo protocolo.
    """

    def __init__(self, carpeta: Path | str, tipo: str = "post", base_url: str = "https://example.com/"):
        self.carpeta, self.tipo, self.base_url = Path(carpeta), tipo, base_url.rstrip("/") + "/"
        self.nombre = f"carpeta:{self.carpeta}"

    def leer(self, desde: datetime) -> Iterable[dict]:
        for ruta in sorted(self.carpeta.glob("*.md")) + sorted(self.carpeta.glob("*.txt")):
            cambiado = datetime.fromtimestamp(ruta.stat().st_mtime, timezone.utc)
            if cambiado >= desde:
                yield {"slug": ruta.stem, "texto": ruta.read_text(encoding="utf-8")}

    def normalizar(self, crudo: dict) -> Pieza:
        lineas = crudo["texto"].splitlines()
        titulo = next((l[2:].strip() for l in lineas if l.startswith("# ")), crudo["slug"])
        return Pieza(id=f"{self.tipo}:{crudo['slug']}", tipo=self.tipo, titulo=titulo, texto=crudo["texto"],
                     url=f"{self.base_url}{crudo['slug']}/")
