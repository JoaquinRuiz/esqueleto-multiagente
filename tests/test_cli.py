import shutil
from pathlib import Path

from esqueleto.cli import main

RAIZ = Path(__file__).resolve().parent.parent


def test_de_punta_a_punta_con_el_proveedor_falso(tmp_path, capsys, aislado):
    shutil.copy(RAIZ / "esqueleto.toml.example", tmp_path / "esqueleto.toml.example")
    shutil.copytree(RAIZ / "ejemplos", tmp_path / "ejemplos")
    main(["todo"])
    assert "Ingesta: 2 piezas nuevas" in capsys.readouterr().out
    main(["aprobar", "1"])
    assert aislado and "https://example.com/libro?utm_source=x" in aislado[0]
    main(["deshacer", "1"])
    main(["informe"])
    salida = capsys.readouterr().out
    assert "#1 vuelve a pendiente" in salida and "borradores: pendiente 4" in salida
    main(["diaria"])                       # sin nada nuevo: no rompe ni duplica
    main(["informe"])
    assert "pendiente 4" in capsys.readouterr().out
