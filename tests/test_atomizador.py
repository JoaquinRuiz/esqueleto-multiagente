import json

from esqueleto import atomizador as A
from esqueleto.modelos import Propuesta, Propuestas
from esqueleto.proveedores import Falso
from tests.conftest import pieza


def r(texto):
    return json.dumps({"texto": texto})


def test_el_enlace_lo_pone_el_codigo_y_sale_a_la_primera(registro):
    f = Falso([r("Lo cuento en Agentes sin humo: https://example.com/l?x")])
    b = A.atomizar(pieza(), "x", registro, f)
    assert (b.canal, b.pieza, b.libro, b.marca) == ("x", "post:uno", "agentes", "")
    assert "https://example.com/l?x" in f.prompts[0]


def test_lo_bloqueado_vuelve_al_modelo_con_sus_motivos(registro):
    f = Falso([r("Lo cuento en Agentes sin humo."), r("Agentes sin humo: https://example.com/l?x")])
    b = A.atomizar(pieza(), "x", registro, f)
    assert b.texto.endswith("l?x")
    assert "falta el enlace del registro, tal cual, del libro que nombras" in f.prompts[1]


def test_el_json_que_no_valida_tambien_vuelve(registro):
    f = Falso(["esto no es json", r("bien")])
    assert A.atomizar(pieza(), "x", None, f).texto == "bien"
    assert "el JSON no valida" in f.prompts[1]


def test_sin_libro_no_hay_enlace_y_se_le_dice(registro):
    f = Falso([r("sin libro")])
    assert A.atomizar(pieza(), "linkedin", None, f).libro is None
    assert "no menciones ninguno" in f.prompts[0]


def test_tres_bloqueados_dejan_el_ultimo_marcado_necesita_mano(registro):
    f = Falso([r("Agentes sin humo, uno"), r("Agentes sin humo, dos"), r("Agentes sin humo, tres")])
    b = A.atomizar(pieza(), "x", registro, f)
    assert len(f.prompts) == 3
    assert (b.texto, b.marca) == ("Agentes sin humo, tres", "necesita mano")


def test_sin_ningun_json_valido_se_salta_el_canal(registro):
    f = Falso(["no", r("Agentes sin humo"), "tampoco"])     # uno bloqueado cuenta: no se salta
    assert A.atomizar(pieza(), "x", registro, f).marca == "necesita mano"
    assert A.atomizar(pieza(), "x", registro, Falso(["no", "nada", "{}"])) is None


def test_el_agente_usa_el_libro_del_mapa_y_encola(estado, registro):
    estado.upsert(pieza())
    estado.guardar("mapa", "post:uno", Propuestas(pieza="post:uno", propuestas=[
        Propuesta(pieza="post:uno", libro="agentes", capitulo=2, confianza=0.8)]))
    ag = A.Atomizador(estado, Falso([r("x https://example.com/l?x"), r("Agentes sin humo")] + [r("Agentes sin humo")] * 2))
    paquete = ag.ejecutar(estado.pieza("post:uno"))
    assert [b.canal for b in paquete.borradores] == ["x", "linkedin"] and paquete.no_salieron == {}
    pendientes = estado.borradores("pendiente")
    assert [b.libro for b in pendientes] == ["agentes", "agentes"]
    assert [b.marca for b in pendientes] == ["", "necesita mano"]


def test_el_canal_saltado_queda_en_el_paquete(estado):
    estado.upsert(pieza())
    paquete = A.Atomizador(estado, Falso([r("bien")] + ["no"] * 3)).ejecutar(estado.pieza("post:uno"))
    assert list(paquete.no_salieron) == ["linkedin"] and "JSON válido" in paquete.no_salieron["linkedin"][0]
