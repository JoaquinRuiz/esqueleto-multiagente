"""Agente guardián: reglas en Python puro que revisan cada borrador. Ninguna llama a un modelo.

Una regla bloquea (si falla, el borrador no se puede aprobar) o avisa (se puede aprobar, pero lo ves). Aquí van cuatro
de ejemplo; añadir otra es escribir una función que devuelve None si pasa o el motivo si falla, y meterla en REGLAS.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from esqueleto import enlaces
from esqueleto.modelos import Borrador, Libro, Veredicto

MAXIMO_X = 280
LARGO_URL_X = 23          # X cuenta cada enlace como 23 caracteres, sea cual sea su largo


@dataclass
class Regla:
    id: str
    bloquea: bool                                     # si falla, no se puede aprobar
    comprobar: Callable[[Borrador], str | None]       # None si pasa; si no, el motivo


def revisar(borrador: Borrador, reglas: list[Regla]) -> Veredicto:
    fallos = [(r, m) for r in reglas if (m := r.comprobar(borrador))]
    motivos = [f"{r.id}: {m}" for r, m in fallos]
    if any(r.bloquea for r, _ in fallos):
        return Veredicto("bloqueado", motivos)
    return Veredicto("avisos" if fallos else "ok", motivos)


# ---- ayudas ----

def _normal(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto)
    return " ".join("".join(c for c in sin_tildes if not unicodedata.combining(c)).lower().split())


def libros_nombrados(texto: str) -> list[Libro]:
    """Los libros del registro que el texto nombra por su título, su título corto o un alias."""
    norm = _normal(texto)
    return [l for l in enlaces.LIBROS.values() if any(_normal(n) in norm for n in l.nombres() if n)]


URL = re.compile(r"https?://\S+")


def largo_x(texto: str) -> int:
    return len(URL.sub("x" * LARGO_URL_X, texto))


# ---- las cuatro reglas de ejemplo ----

def enlace_exacto(b: Borrador) -> str | None:          # la regla que faltaba
    for libro in libros_nombrados(b.texto):            # por título corto o alias
        enlace = enlaces.para(libro, b.canal)
        if enlace and enlace not in b.texto:           # sin enlace en el canal, no se exige
            return "falta el enlace del registro, tal cual, del libro que nombras"
    return None


def largo_en_x(b: Borrador) -> str | None:
    if b.canal == "x" and largo_x(b.texto) > MAXIMO_X:
        return f"{largo_x(b.texto)} caracteres; el máximo es {MAXIMO_X} (cada enlace cuenta {LARGO_URL_X})"
    return None


def sin_rayas(b: Borrador) -> str | None:
    if "—" in b.texto or re.search(r"\w --? \w", b.texto):
        return "lleva rayas largas; usa comas, dos puntos o paréntesis"
    return None


CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
CLAVE = re.compile(r"\b(sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16})\b")


def nada_privado(b: Borrador) -> str | None:
    if CLAVE.search(b.texto):
        return "lleva algo con forma de clave"
    if CORREO.search(b.texto):
        return "lleva una dirección de correo"
    return None


REGLAS: list[Regla] = [
    Regla("enlace-exacto", bloquea=True, comprobar=enlace_exacto),
    Regla("largo-en-x", bloquea=True, comprobar=largo_en_x),
    Regla("sin-rayas", bloquea=False, comprobar=sin_rayas),
    Regla("nada-privado", bloquea=True, comprobar=nada_privado),
]
