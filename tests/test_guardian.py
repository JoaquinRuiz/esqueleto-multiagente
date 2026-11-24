from esqueleto.guardian import REGLAS, largo_x, revisar
from esqueleto.modelos import Borrador


def b(texto, canal="linkedin"):
    return Borrador(texto=texto, canal=canal)


def test_nombrar_un_libro_sin_su_enlace_bloquea(registro):
    v = revisar(b("Lo explico en Agentes sin humo."), REGLAS)
    assert v.estado == "bloqueado"
    assert v.motivos == ["enlace-exacto: falta el enlace del registro, tal cual, del libro que nombras"]
    assert revisar(b("Lo explico en Agentes sin humo: https://example.com/l?in"), REGLAS).estado == "ok"


def test_el_enlace_tiene_que_ser_el_del_canal(registro):
    v = revisar(b("Por el alias: el libro de los agentes https://example.com/l?x"), REGLAS)  # el de X, en LinkedIn
    assert v.estado == "bloqueado"


def test_x_cuenta_cada_enlace_como_23():
    assert largo_x("hola https://example.com/" + "a" * 300) == 5 + 23
    assert revisar(b("a" * 281, canal="x"), REGLAS).estado == "bloqueado"
    assert revisar(b("a" * 250 + " https://example.com/" + "b" * 100, canal="x"), REGLAS).estado == "ok"


def test_las_rayas_avisan_pero_no_bloquean():
    v = revisar(b("Esto — y aquello"), REGLAS)
    assert v.estado == "avisos" and v.motivos[0].startswith("sin-rayas")


def test_nada_privado():
    assert revisar(b("escríbeme a alguien@example.com"), REGLAS).estado == "bloqueado"
    assert revisar(b("la clave es sk-" + "a" * 30), REGLAS).estado == "bloqueado"


def test_sin_enlace_en_el_canal_no_se_exige(registro):
    assert revisar(b("Lo explico en Agentes sin humo.", canal="whatsapp"), REGLAS).estado == "ok"
