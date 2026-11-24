import json

import pytest

from esqueleto import atomizador as A
from esqueleto.proveedores import Falso
from tests.conftest import pieza


def r(texto):
    return json.dumps({"texto": texto})


def test_el_enlace_lo_pone_el_codigo_y_sale_a_la_primera(registro):
    f = Falso([r("Lo cuento en Agentes sin humo: https://example.com/l?x")])
    b = A.atomizar(pieza(), "x", registro, f)
    assert (b.canal, b.pieza, b.libro) == ("x", "post:uno", "agentes")
    assert "https://example.com/l?x" in f.prompts[0]


def test_lo_bloqueado_vuelve_al_modelo_con_sus_motivos(registro):
    f = Falso([r("Lo cuento en Agentes sin humo."), r("Agentes sin humo: https://example.com/l?x")])
    b = A.atomizar(pieza(), "x", registro, f)
    assert b.texto.endswith("l?x")
    assert "nombra «Agentes sin humo» sin su enlace" in f.prompts[1]


def test_el_json_que_no_valida_tambien_vuelve(registro):
    f = Falso(["esto no es json", r("bien")])
    assert A.atomizar(pieza(), "x", None, f).texto == "bien"
    assert "el JSON no valida" in f.prompts[1]


def test_sin_libro_no_hay_enlace_y_se_le_dice(registro):
    f = Falso([r("sin libro")])
    assert A.atomizar(pieza(), "linkedin", None, f).libro is None
    assert "no menciones ninguno" in f.prompts[0]


def test_tres_intentos_y_no_salio(registro):
    f = Falso([r("Agentes sin humo")] * 3)
    with pytest.raises(A.NoSalio) as e:
        A.atomizar(pieza(), "x", registro, f)
    assert len(f.prompts) == 3 and e.value.motivos[0].startswith("enlace-exacto")


def test_el_agente_usa_el_libro_del_mapa_y_encola(estado, registro):
    from esqueleto.modelos import Propuesta

    estado.upsert(pieza())
    estado.guardar("mapa", "post:uno", Propuesta(pieza="post:uno", libro="agentes", capitulo=2, confianza=0.8))
    ag = A.Atomizador(estado, Falso([r("x https://example.com/l?x"), r("Agentes sin humo")] + [r("Agentes sin humo")] * 2))
    paquete = ag.ejecutar(estado.pieza("post:uno"))
    assert [b.canal for b in paquete.borradores] == ["x"] and list(paquete.no_salieron) == ["linkedin"]
    assert estado.borradores("pendiente")[0].libro == "agentes"
