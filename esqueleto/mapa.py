"""Agente de mapa: propone hasta dos libros y capítulos que continúan una pieza, con su confianza. Por debajo del
umbral, nada.

Cada capítulo se parte en trozos de unas 200 palabras y la nota de un capítulo es la de su trozo más cercano a la pieza,
así que un capítulo largo no se diluye. De cada libro sale su mejor trozo, y de ahí las dos mejores propuestas.
Los trozos se embeben una vez: la caché va por huella del texto, así que solo se vuelve a embeber lo que cambia.
UMBRAL vale None hasta calibrarlo con piezas cuyo libro ya sabes; sin umbral, el mapa no propone nada.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from esqueleto.modelos import Libro, Nada, Pieza, Propuesta, Propuestas, Trozo

UMBRAL: float | None = None
PALABRAS_TROZO = 200
PROPUESTAS = 2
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


def mapear(pieza: Pieza, trozos: list[Trozo]) -> list[Propuesta]:
    if UMBRAL is None:
        return []                                    # sin calibrar, no propone nada
    v = embeber(pieza.texto)                         # bge-m3 con Ollama, en local
    mejor: dict[str, tuple[float, Trozo]] = {}
    for t in trozos:                                 # trozos de 200 palabras
        nota = coseno(v, vector_de(t))
        if nota >= UMBRAL and nota > mejor.get(t.libro, (0.0, t))[0]:
            mejor[t.libro] = (nota, t)               # el mejor trozo de cada libro
    top = sorted(mejor.values(), key=lambda x: x[0], reverse=True)[:PROPUESTAS]
    return [Propuesta(pieza=pieza.id, libro=t.libro, capitulo=t.capitulo,
                      confianza=nota) for nota, t in top]


def vector_de(trozo: Trozo) -> list[float]:          # solo se embebe lo que cambia
    if (v := cache.get(trozo.huella)) is None:
        v = cache[trozo.huella] = embeber(trozo.texto)
    return v


def trocear(libros: list[Libro], palabras: int = PALABRAS_TROZO) -> list[Trozo]:
    """Cada capítulo, en trozos de `palabras` palabras. El título va delante del primero."""
    salida = []
    for libro in libros:
        for cap in libro.capitulos:
            todas = f"{cap.titulo}\n\n{cap.texto}".split()
            for i in range(0, len(todas), palabras):
                salida.append(Trozo(libro=libro.id, capitulo=cap.id, texto=" ".join(todas[i:i + palabras])))
    return salida


def calibrar(notas: list[tuple[float, bool]]) -> float | None:
    """Con piezas de libro conocido: (nota de la mejor propuesta, si era la buena). Elige el umbral que más aciertos da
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
    """El agente: con los libros troceados, las propuestas de cada pieza o Nada."""

    nombre = "mapa"

    def __init__(self, libros: list[Libro]):
        self.trozos = trocear(libros)

    def ejecutar(self, entrada: Pieza) -> Propuestas | Nada:
        if UMBRAL is None:
            return Nada(motivo="sin umbral calibrado")
        propuestas = mapear(entrada, self.trozos)
        if not propuestas:
            return Nada(motivo=f"nada llega al umbral {UMBRAL:.2f}")
        return Propuestas(pieza=entrada.id, propuestas=propuestas)
