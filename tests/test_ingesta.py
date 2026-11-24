from esqueleto.ingesta import FuenteCarpeta, ingerir


def test_dos_pasadas_seguidas_dejan_las_mismas_piezas(estado, tmp_path):
    (tmp_path / "posts").mkdir()
    (tmp_path / "posts" / "hola.md").write_text("# Hola\n\nTexto.", encoding="utf-8")
    fuente = FuenteCarpeta(tmp_path / "posts", base_url="https://example.com/blog")
    assert ingerir([fuente], estado) == 1
    assert ingerir([fuente], estado) == 0
    p = estado.pieza("post:hola")
    assert (p.titulo, p.url) == ("Hola", "https://example.com/blog/hola/")


def test_relee_la_fuente_entera_y_actualiza_lo_que_cambio(estado, tmp_path):
    carpeta = tmp_path / "posts"
    carpeta.mkdir()
    (carpeta / "viejo.md").write_text("# Viejo", encoding="utf-8")
    (carpeta / "otro.md").write_text("# Otro", encoding="utf-8")
    fuente = FuenteCarpeta(carpeta)
    assert ingerir([fuente], estado) == 2
    (carpeta / "viejo.md").write_text("# Viejo, corregido", encoding="utf-8")
    assert [c["slug"] for c in fuente.leer()] == ["otro", "viejo"]     # entera, cada vez
    assert ingerir([fuente], estado) == 1                              # solo cuenta lo que cambió
    assert estado.pieza("post:viejo").titulo == "Viejo, corregido"
    assert estado.con.execute("SELECT COUNT(*) FROM piezas").fetchone()[0] == 2
