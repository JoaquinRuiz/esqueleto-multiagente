from esqueleto import mapa
from esqueleto.mapa import Mapa
from esqueleto.modelos import Nada, Propuesta
from esqueleto.proveedores import Falso
from tests.conftest import LIBRO, pieza


def test_sin_umbral_no_propone_nada():
    mapa.usar(Falso(), None)
    caps = mapa.preparar([LIBRO])
    assert mapa.mapear(pieza(texto="guardian reglas bloquean"), caps) is None
    assert isinstance(Mapa([LIBRO]).ejecutar(pieza()), Nada)


def test_propone_el_capitulo_mas_cercano_si_llega_al_umbral():
    mapa.usar(Falso(), 0.3)
    caps = mapa.preparar([LIBRO])
    p = mapa.mapear(pieza(texto="El guardian y sus reglas bloquean enlaces con motivos"), caps)
    assert isinstance(p, Propuesta) and (p.libro, p.capitulo) == ("agentes", 2)
    assert 0.3 <= p.confianza <= 1


def test_por_debajo_del_umbral_calla():
    mapa.usar(Falso(), 0.99)
    assert mapa.mapear(pieza(texto="recetas de cocina mediterranea"), mapa.preparar([LIBRO])) is None


def test_cada_capitulo_se_embebe_una_sola_vez(estado):
    emb = Falso()
    mapa.usar(emb, 0.3, estado)
    mapa.preparar([LIBRO])
    mapa.preparar([LIBRO])
    assert len(emb.embebidos) == 2
    mapa.usar(emb, 0.3, estado)            # caché nueva en memoria, pero la tabla vectores ya los tiene
    mapa.preparar([LIBRO])
    assert len(emb.embebidos) == 2


def test_calibrar_prefiere_callar_a_equivocarse():
    notas = [(0.8, True), (0.7, True), (0.6, False), (0.5, True), (0.4, False)]
    assert mapa.calibrar(notas) == 0.7
    assert mapa.calibrar([]) is None
