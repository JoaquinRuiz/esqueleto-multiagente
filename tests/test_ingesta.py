import os
from datetime import datetime, timezone

from esqueleto.ingesta import FuenteCarpeta, ingerir


def test_dos_pasadas_seguidas_dejan_las_mismas_piezas(estado, tmp_path):
    (tmp_path / "posts").mkdir()
    (tmp_path / "posts" / "hola.md").write_text("# Hola\n\nTexto.", encoding="utf-8")
    fuente = FuenteCarpeta(tmp_path / "posts", base_url="https://example.com/blog")
    assert ingerir([fuente], estado) == 1
    assert ingerir([fuente], estado) == 0
    p = estado.pieza("post:hola")
    assert (p.titulo, p.url) == ("Hola", "https://example.com/blog/hola/")


def test_solo_lee_lo_que_cambio_desde_la_ultima_lectura(estado, tmp_path):
    carpeta = tmp_path / "posts"
    carpeta.mkdir()
    viejo = carpeta / "viejo.md"
    viejo.write_text("# Viejo", encoding="utf-8")
    fuente = FuenteCarpeta(carpeta)
    ingerir([fuente], estado)
    hace_un_rato = datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp()
    os.utime(viejo, (hace_un_rato, hace_un_rato))
    (carpeta / "nuevo.md").write_text("# Nuevo", encoding="utf-8")
    leidos = [c["slug"] for c in fuente.leer(desde=estado.ultima_lectura(fuente))]
    assert leidos == ["nuevo"]
