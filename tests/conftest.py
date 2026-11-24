import pytest

from esqueleto import cola, enlaces, mapa, tareas
from esqueleto.estado import Estado
from esqueleto.modelos import Capitulo, Libro, Pieza


@pytest.fixture
def estado():
    e = Estado(":memory:", cadena={"atomizador": "mapa"})
    cola.usar(e)
    yield e
    e.con.close()


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    """Ningún test escribe fuera de tmp_path, duerme de verdad ni copia al portapapeles."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tareas, "dormir", lambda s: None)
    monkeypatch.setattr(tareas, "hay_red", lambda *a, **k: True)          # ningún test sale a la red
    monkeypatch.setattr(tareas.sys, "platform", "test")                    # ni notifica en macOS
    monkeypatch.setattr(tareas, "CERROJOS", tmp_path / "cerrojos")
    monkeypatch.setattr(tareas, "LOG", tmp_path / "errores.log")
    copiado: list[str] = []
    monkeypatch.setattr("esqueleto.portapapeles.copiar", copiado.append)
    monkeypatch.setattr(mapa, "UMBRAL", None)
    monkeypatch.setattr(mapa, "_embeber", None)
    monkeypatch.setattr(mapa, "cache", mapa.Cache())
    monkeypatch.setattr(cola, "REPO_GITHUB", "")
    return copiado


LIBRO = Libro(id="agentes", titulo="Agentes sin humo: guía de ejemplo", corto="Agentes sin humo",
              alias=["el libro de los agentes"],
              capitulos=[Capitulo(id=1, libro="agentes", titulo="El contrato", texto="contrato entrada salida agente rastro"),
                         Capitulo(id=2, libro="agentes", titulo="Reglas", texto="guardian reglas bloquean enlaces motivos")])


@pytest.fixture
def registro():
    enlaces.cargar([LIBRO], {"agentes": {"x": "https://example.com/l?x", "linkedin": "https://example.com/l?in"}})
    yield LIBRO
    enlaces.cargar([], {})


def pieza(id_="post:uno", texto="Un texto cualquiera.", titulo="Uno") -> Pieza:
    return Pieza(id=id_, tipo="post", titulo=titulo, texto=texto, url=f"https://example.com/{id_.split(':')[1]}/")
