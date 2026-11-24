"""Agente de mapa: propone el libro y el capítulo que continúan una pieza, con su confianza. Por debajo del umbral, nada.

Los capítulos se embeben una vez: la caché va por huella del texto, así que solo se vuelve a embeber lo que cambia.
UMBRAL vale None hasta calibrarlo con piezas cuyo libro ya sabes; sin umbral, el mapa no propone nada.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from esqueleto.modelos import Capitulo, Libro, Nada, Pieza, Propuesta, Trozo

UMBRAL: float | None = None
_embeber: Callable[[str], list[float]] | None = None


class Cache:
    """La caché de vectores por huella: en memoria, o en la tabla vectores del estado si se le pasa uno."""

    def __init__(self, estado=None):
        self.estado, self._memoria = estado, {}

    def get(self, huella: str) -> list[float] | None:
        if huella in self._memoria:
            return self._memoria[huella]
        v = self.estado.vector(huella) if self.estado is not None else None
        if v is not None:
            self._memoria[huella] = v
        return v

    def __setitem__(self, huella: str, vector: list[float]) -> None:
        self._memoria[huella] = vector
        if self.estado is not None:
            self.estado.guardar_vector(huella, vector)


cache = Cache()


def usar(embedder, umbral: float | None, estado=None) -> None:
    """Qué embebe (un proveedor con `embeber`, como Ollama o Falso), con qué umbral y dónde guarda la caché."""
    global _embeber, UMBRAL, cache
    _embeber = embedder.embeber if hasattr(embedder, "embeber") else embedder
    UMBRAL = umbral
    cache = Cache(estado)


def embeber(texto: str) -> list[float]:
    if _embeber is None:
        raise RuntimeError("El mapa no tiene con qué embeber: llama antes a mapa.usar(proveedor, umbral)")
    return _embeber(texto)


def coseno(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    if not na or not nb:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def mapear(pieza: Pieza, capitulos: list[Capitulo]) -> Propuesta | None:
    if UMBRAL is None:
        return None                                  # sin calibrar, no propone nada
    if not capitulos:
        return None
    v = embeber(pieza.texto)                         # bge-m3 con Ollama, en local
    cap = max(capitulos, key=lambda c: coseno(v, c.vector))
    nota = coseno(v, cap.vector)
    if nota < UMBRAL:
        return None                                  # mejor callar que proponer mal
    return Propuesta(pieza=pieza.id, libro=cap.libro,
                     capitulo=cap.id, confianza=nota)


def vector_de(trozo: Trozo) -> list[float]:          # solo se embebe lo que cambia
    if (v := cache.get(trozo.huella)) is None:
        v = cache[trozo.huella] = embeber(trozo.texto)
    return v


def preparar(libros: list[Libro]) -> list[Capitulo]:
    """Los capítulos de todos los libros, cada uno con su vector (de la caché si ya estaba)."""
    salida = []
    for libro in libros:
        for cap in libro.capitulos:
            texto = f"{cap.titulo}\n\n{cap.texto}".strip()
            salida.append(cap.model_copy(update={"libro": libro.id, "vector": vector_de(Trozo(texto=texto))}))
    return salida


def calibrar(notas: list[tuple[float, bool]]) -> float | None:
    """Con piezas de libro conocido: (nota del mejor capítulo, si era el bueno). Elige el umbral que más aciertos da
    con menos errores, contando un error como dos aciertos: mejor callar que proponer mal."""
    if not notas:
        return None
    mejor, umbral = None, None
    for candidato in sorted({n for n, _ in notas}):
        aciertos = sum(1 for n, bueno in notas if n >= candidato and bueno)
        errores = sum(1 for n, bueno in notas if n >= candidato and not bueno)
        puntos = aciertos - 2 * errores
        if mejor is None or puntos > mejor:
            mejor, umbral = puntos, candidato
    return umbral


class Mapa:
    """El agente: con los capítulos ya preparados, una propuesta por pieza o Nada."""

    nombre = "mapa"

    def __init__(self, libros: list[Libro]):
        self.libros = libros
        self._capitulos: list[Capitulo] | None = None

    def ejecutar(self, entrada: Pieza) -> Propuesta | Nada:
        if UMBRAL is None:
            return Nada(motivo="sin umbral calibrado")
        if self._capitulos is None:
            self._capitulos = preparar(self.libros)
        return mapear(entrada, self._capitulos) or Nada(motivo=f"nada llega al umbral {UMBRAL:.2f}")
