import pytest

from esqueleto import cola
from esqueleto.modelos import Borrador


def encolado(estado, texto="Un texto limpio.", canal="linkedin", pieza="post:uno", marca=""):
    b = estado.encolar(Borrador(texto=texto, canal=canal, pieza=pieza, marca=marca))
    cola.promover(estado)
    return estado.borrador(b.id)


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


def test_lo_que_necesita_mano_se_edita_y_entonces_se_aprueba(estado, registro, aislado):
    b = encolado(estado, "Agentes sin humo, sin enlace", marca="necesita mano")
    assert cola.editar(b, "Sigue en Agentes sin humo, sin enlace").estado == "bloqueado"
    assert estado.borrador(b.id).marca == "necesita mano"
    assert cola.editar(b, "Agentes sin humo: https://example.com/l?in").estado == "ok"
    assert estado.borrador(b.id).marca == ""
    cola.aprobar(b)
    assert aislado == ["Agentes sin humo: https://example.com/l?in"]


def test_github_abre_una_pr_en_vez_de_copiar(estado, aislado, tmp_path):
    b = encolado(estado, "Bloque para el README", canal="github")
    cola.aprobar(b)
    assert aislado == []
    assert (tmp_path / "data" / "prs" / f"{b.id}.md").read_text(encoding="utf-8") == "Bloque para el README"


def test_publicar_es_apuntar_la_url_y_no_un_estado(estado):
    b = encolado(estado)
    with pytest.raises(cola.ErrorCola):
        cola.publicado(b, "https://x.com/yo/1")           # antes hay que aprobarlo
    cola.aprobar(b)
    cola.publicado(b, "https://x.com/yo/1")
    assert (estado.borrador(b.id).estado, estado.borrador(b.id).url) == ("aprobado", "https://x.com/yo/1")
    assert cola.deshacer(b) == "aprobado, sin URL"
    assert cola.deshacer(b) == "pendiente"
    with pytest.raises(cola.ErrorCola):
        cola.deshacer(b)


def test_descartar_y_deshacer(estado):
    b = encolado(estado)
    cola.descartar(b)
    with pytest.raises(cola.ErrorCola):
        cola.aprobar(b)
    assert cola.deshacer(b) == "pendiente"


def test_un_paquete_espera_entero_hasta_que_hay_sitio(estado, monkeypatch):
    monkeypatch.setattr(cola, "MAXIMO_PAQUETES", 2)
    uno = [estado.encolar(Borrador(texto="a", canal=c, pieza="post:uno")) for c in ("x", "linkedin")]
    dos = estado.encolar(Borrador(texto="b", canal="x", pieza="post:dos"))
    tres = [estado.encolar(Borrador(texto="c", canal=c, pieza="post:tres")) for c in ("x", "linkedin")]
    assert all(b.estado == "espera" for b in [*uno, dos, *tres])
    assert cola.promover(estado) == 2
    assert estado.paquetes("pendiente") == ["post:uno", "post:dos"] and estado.paquetes("espera") == ["post:tres"]
    with pytest.raises(cola.ErrorCola, match="está espera"):
        cola.aprobar(tres[0])
    nuevo = estado.encolar(Borrador(texto="a2", canal="github", pieza="post:uno"))
    cola.promover(estado)
    assert estado.borrador(nuevo.id).estado == "pendiente"   # su paquete ya está en revisión: entra sin esperar
    cola.descartar(dos)                                       # el paquete dos termina y deja sitio
    assert estado.paquetes("pendiente") == ["post:uno", "post:tres"]
    assert {estado.borrador(b.id).estado for b in tres} == {"pendiente"}
