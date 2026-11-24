"""El contrato de un agente y el paso que lo mueve.

Un agente tiene un nombre y una función: recibe un modelo y devuelve otro. No sabe de dónde le viene la entrada ni
adónde va su salida: eso es cosa del paso, que le da lo que le toca y deja rastro de lo que hizo en el estado.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel

if TYPE_CHECKING:
    from esqueleto.estado import Estado


class Agente(Protocol):
    nombre: str
    def ejecutar(self, entrada: BaseModel) -> BaseModel: ...


def paso(agente: Agente, estado: Estado) -> None:
    for entrada in estado.pendientes(agente.nombre):       # lo que le toca
        salida = agente.ejecutar(entrada)
        estado.guardar(agente.nombre, entrada.id, salida)   # deja rastro
