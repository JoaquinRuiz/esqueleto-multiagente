import pytest

from esqueleto import cola
from esqueleto.modelos import Borrador


def encolado(estado, texto="Un texto limpio.", canal="linkedin"):
    return estado.encolar(Borrador(texto=texto, canal=canal, pieza="post:uno"))


def test_aprobar_copia_el_texto_y_lo_marca(estado, aislado):
    b = encolado(estado)
    cola.aprobar(b)
    assert aislado == ["Un texto limpio."]
    assert estado.borrador(b.id).estado == "aprobado"


def test_lo_bloqueado_no_se_aprueba(estado, registro, aislado):
    b = encolado(estado, "Agentes sin humo, sin enlace")
    with pytest.raises(cola.NoSePuedeAprobar):
        cola.aprobar(b)
    assert aislado == [] and estado.borrador(b.id).estado == "pendiente"


def test_github_abre_una_pr_en_vez_de_copiar(estado, aislado, tmp_path):
    b = encolado(estado, "Bloque para el README", canal="github")
    cola.aprobar(b)
    assert aislado == []
    assert (tmp_path / "data" / "prs" / f"{b.id}.md").read_text(encoding="utf-8") == "Bloque para el README"


def test_publicado_y_deshacer_paso_a_paso(estado):
    b = encolado(estado)
    cola.aprobar(b)
    cola.publicado(b, "https://x.com/yo/1")
    assert estado.borrador(b.id).estado == "publicado"
    assert cola.deshacer(b) == "aprobado"
    assert cola.deshacer(b) == "pendiente"
    with pytest.raises(cola.ErrorCola):
        cola.deshacer(b)


def test_descartar_y_deshacer(estado):
    b = encolado(estado)
    cola.descartar(b)
    with pytest.raises(cola.ErrorCola):
        cola.aprobar(b)
    assert cola.deshacer(b) == "pendiente"
