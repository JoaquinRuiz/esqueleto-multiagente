from esqueleto.analitica import informe
from esqueleto.modelos import Borrador


def test_el_informe_cuenta_lo_que_paso(estado):
    estado.encolar(Borrador(texto="a", canal="x", pieza="post:uno"))
    estado.apuntar_llamada(proveedor="claude-code", canal="x", intento=1, duracion_ms=1500, tokens_entrada=100,
                           tokens_salida=20, coste=0.01, estimado=True)
    estado.apuntar_llamada(proveedor="claude-code", canal="x", intento=2, duracion_ms=500, error="SalidaInvalida")
    i = informe(estado)
    assert (i.borradores, i.llamadas, i.reintentos, i.fallidas, i.segundos) == ({"pendiente": 1}, 2, 1, 1, 2.0)
    assert "estimación del cliente" in i.linea()
