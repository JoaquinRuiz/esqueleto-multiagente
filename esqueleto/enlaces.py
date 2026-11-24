"""Agente de enlaces: el registro de qué enlace lleva cada libro en cada canal.

El enlace nunca lo escribe el modelo: lo pone el código desde aquí, y el guardián comprueba que está tal cual. Así un
modelo que se inventa una URL, o que acorta la buena, se queda bloqueado.
"""

from __future__ import annotations

from esqueleto.modelos import Libro

LIBROS: dict[str, Libro] = {}
REGISTRO: dict[tuple[str, str], str] = {}     # (libro, canal) -> url


def cargar(libros: list[Libro], registro: dict[str, dict[str, str]]) -> None:
    """Sustituye lo cargado. `registro` es {libro: {canal: url}}, como en la sección [enlaces] de esqueleto.toml."""
    LIBROS.clear()
    LIBROS.update({l.id: l for l in libros})
    REGISTRO.clear()
    for libro, canales in registro.items():
        if libro not in LIBROS:
            raise ValueError(f"[enlaces] nombra el libro {libro!r}, que no está en [[libros]]")
        for canal, url in canales.items():
            REGISTRO[(libro, canal)] = url


def para(libro: Libro | str | None, canal: str) -> str | None:
    """El enlace del registro, o None sin libro o si ese libro no lleva enlace en ese canal."""
    if libro is None:
        return None
    clave = libro.id if isinstance(libro, Libro) else libro
    return REGISTRO.get((clave, canal))


def huecos(canales: list[str]) -> list[tuple[str, str]]:
    """Los (libro, canal) que faltan en el registro para los canales que se usan."""
    return [(l, c) for l in sorted(LIBROS) for c in canales if (l, c) not in REGISTRO]
