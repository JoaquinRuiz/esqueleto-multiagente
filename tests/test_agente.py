from pydantic import BaseModel

from esqueleto.agente import paso
from tests.conftest import pieza


class Eco(BaseModel):
    id: str


class Contador:
    nombre = "contador"

    def __init__(self):
        self.vistas = []

    def ejecutar(self, entrada):
        self.vistas.append(entrada.id)
        return Eco(id=entrada.id)


def test_el_paso_solo_da_lo_que_falta_y_deja_rastro(estado):
    estado.upsert(pieza("post:a"))
    estado.upsert(pieza("post:b"))
    ag = Contador()
    paso(ag, estado)
    paso(ag, estado)                       # la segunda vez no hay nada pendiente
    assert ag.vistas == ["post:a", "post:b"]
    assert estado.salida("contador", "post:a") == ("Eco", {"id": "post:a"})


def test_con_cadena_un_agente_espera_al_anterior(estado):
    estado.upsert(pieza("post:a"))
    assert list(estado.pendientes("atomizador")) == []       # el mapa aún no la ha mirado
    estado.guardar("mapa", "post:a", Eco(id="post:a"))
    assert [p.id for p in estado.pendientes("atomizador")] == ["post:a"]
