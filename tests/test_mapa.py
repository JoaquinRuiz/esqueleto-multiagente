from esqueleto import mapa
from esqueleto.mapa import Mapa
from esqueleto.modelos import Capitulo, Libro, Nada, Propuestas
from esqueleto.proveedores import Falso
from tests.conftest import LIBRO, pieza

OTRO = Libro(id="cocina", titulo="Cocina para programadores", corto="Cocina",
             capitulos=[Capitulo(id=1, libro="cocina", titulo="Recetas", texto="recetas guardian reglas cocina")])


def test_sin_umbral_no_propone_nada():
    mapa.usar(Falso(), None)
    assert mapa.mapear(pieza(texto="guardian reglas bloquean"), mapa.trocear([LIBRO])) == []
    assert isinstance(Mapa([LIBRO]).ejecutar(pieza()), Nada)


def test_propone_el_capitulo_mas_cercano_si_llega_al_umbral():
    mapa.usar(Falso(), 0.3)
    [p] = mapa.mapear(pieza(texto="El guardian y sus reglas bloquean enlaces con motivos"), mapa.trocear([LIBRO]))
    assert (p.libro, p.capitulo) == ("agentes", 2)
    assert 0.3 <= p.confianza <= 1


def test_hasta_dos_propuestas_el_mejor_capitulo_de_cada_libro():
    mapa.usar(Falso(), 0.3)
    props = mapa.mapear(pieza(texto="El guardian y sus reglas bloquean enlaces con motivos"),
                        mapa.trocear([LIBRO, OTRO]))
    assert [(p.libro, p.capitulo) for p in props] == [("agentes", 2), ("cocina", 1)]
    assert props[0].confianza >= props[1].confianza
    salida = Mapa([LIBRO, OTRO]).ejecutar(pieza(texto="El guardian y sus reglas bloquean enlaces con motivos"))
    assert isinstance(salida, Propuestas) and len(salida.propuestas) == 2


def test_un_capitulo_largo_se_trocea_y_cuenta_su_mejor_trozo():
    relleno = " ".join(f"palabra{i}" for i in range(450))
    largo = Libro(id="largo", titulo="Largo", corto="Largo",
                  capitulos=[Capitulo(id=7, libro="largo", titulo="T", texto=relleno + " guardian reglas bloquean")])
    trozos = mapa.trocear([largo])
    assert len(trozos) == 3 and {t.capitulo for t in trozos} == {7}
    assert all(len(t.texto.split()) <= mapa.PALABRAS_TROZO for t in trozos)
    mapa.usar(Falso(), 0.3)
    [p] = mapa.mapear(pieza(texto="guardian reglas bloquean"), trozos)
    assert (p.libro, p.capitulo) == ("largo", 7)       # entero, el ruido lo habría diluido


def test_por_debajo_del_umbral_calla():
    mapa.usar(Falso(), 0.99)
    assert mapa.mapear(pieza(texto="recetas de cocina mediterranea"), mapa.trocear([LIBRO])) == []


def test_cada_trozo_se_embebe_una_sola_vez(estado):
    emb = Falso()
    mapa.usar(emb, 0.3, estado)
    trozos = mapa.trocear([LIBRO])
    mapa.mapear(pieza(), trozos)
    mapa.mapear(pieza(), trozos)
    assert len(emb.embebidos) == 2 + 2             # dos trozos, una vez cada uno, y la pieza dos veces
    mapa.usar(emb, 0.3, estado)                    # caché nueva en memoria, pero la tabla vectores ya los tiene
    mapa.mapear(pieza(), trozos)
    assert len(emb.embebidos) == 2 + 3


def test_calibrar_prefiere_callar_a_equivocarse():
    notas = [(0.8, True), (0.7, True), (0.6, False), (0.5, True), (0.4, False)]
    assert mapa.calibrar(notas) == 0.7
    assert mapa.calibrar([]) is None
