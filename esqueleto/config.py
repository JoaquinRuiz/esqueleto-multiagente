"""La configuración: esqueleto.toml (fuera de git) o, si no existe, esqueleto.toml.example. Las claves van en .env."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

from esqueleto.modelos import Capitulo, Libro


def ruta_config() -> Path:
    propia = Path(os.environ.get("ESQUELETO_TOML", "esqueleto.toml"))
    return propia if propia.exists() else Path("esqueleto.toml.example")


def cargar(ruta: Path | None = None) -> dict:
    ruta = ruta or ruta_config()
    if not ruta.exists():
        raise SystemExit(f"No encuentro {ruta}: copia esqueleto.toml.example a esqueleto.toml")
    return tomllib.loads(ruta.read_text(encoding="utf-8"))


def cargar_env(ruta: Path = Path(".env")) -> None:
    """Lee .env (CLAVE=valor por línea) sin pisar lo que ya esté en el entorno. Nunca lo imprime."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            clave, valor = linea.split("=", 1)
            os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


def libros(cfg: dict) -> list[Libro]:
    salida = []
    for l in cfg.get("libros", []):
        caps = [Capitulo(id=c["id"], libro=l["id"], titulo=c["titulo"], texto=c.get("texto", ""))
                for c in l.get("capitulos", [])]
        salida.append(Libro(id=l["id"], titulo=l["titulo"], corto=l.get("corto", l["titulo"]),
                            alias=l.get("alias", []), capitulos=caps))
    return salida
