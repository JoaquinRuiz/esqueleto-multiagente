"""Los contratos entre agentes. Todo lo que pasa de un agente a otro es uno de estos modelos de Pydantic."""

from __future__ import annotations

import hashlib
from typing import Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)


class Pieza(BaseModel):             # lo que sale de la ingesta
    id: str                         # "video:abc123", "post:mi-slug", "repo:mi-repo"
    tipo: Literal["video", "post", "repo"]
    titulo: str
    texto: str                      # transcripción, post o README
    url: str


class Trozo(BaseModel):
    """Un pedazo de texto que se embebe. La huella dice si ya está embebido: mismo texto, misma huella."""
    texto: str

    @property
    def huella(self) -> str:
        return hashlib.sha256(self.texto.encode("utf-8")).hexdigest()


class Capitulo(BaseModel):
    id: int
    libro: str
    titulo: str
    texto: str = ""
    vector: list[float] = Field(default_factory=list, repr=False)


class Libro(BaseModel):
    id: str
    titulo: str
    corto: str                      # cómo se le nombra en un texto
    alias: list[str] = Field(default_factory=list)
    capitulos: list[Capitulo] = Field(default_factory=list)

    def nombres(self) -> list[str]:
        return [self.titulo, self.corto, *self.alias]


class Propuesta(BaseModel):
    pieza: str
    libro: str
    capitulo: int
    confianza: float


class Borrador(BaseModel):
    """Lo que redacta el modelo para un canal. El modelo solo escribe `texto`; el resto lo pone el código."""
    texto: str
    canal: str = ""
    pieza: str = ""
    libro: str | None = None
    id: int | None = None
    estado: str = "pendiente"


class Veredicto(BaseModel):
    estado: Literal["ok", "avisos", "bloqueado"]
    motivos: list[str] = Field(default_factory=list)

    def __init__(self, estado: str, motivos: list[str] | None = None, **datos):
        super().__init__(estado=estado, motivos=motivos or [], **datos)


class Paquete(BaseModel):
    """Lo que deja el atomizador de una pieza: un borrador por canal y los canales que no salieron."""
    pieza: str
    borradores: list[Borrador] = Field(default_factory=list)
    no_salieron: dict[str, list[str]] = Field(default_factory=dict)


class Nada(BaseModel):
    """La salida de un agente que ha mirado y no tiene nada que decir (el mapa por debajo del umbral)."""
    motivo: str = ""
