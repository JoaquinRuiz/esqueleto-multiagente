"""Agente cola: donde el humano decide. Aprobar, descartar, apuntar dónde se publicó y deshacer.

Estados: pendiente → aprobado → publicado, o descartado. Cada cambio queda en movimientos, así que deshacer vuelve al
estado de antes. Aprobar vuelve a pasar el guardián: lo bloqueado no se aprueba. Publicar lo hace siempre una persona.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from esqueleto import portapapeles
from esqueleto.estado import Estado
from esqueleto.guardian import REGLAS, revisar
from esqueleto.modelos import Borrador

ESTADOS = ("pendiente", "aprobado", "publicado", "descartado")
_actual: Estado | None = None
REPO_GITHUB = ""              # usuario/repo donde abrir las PRs del canal github


class NoSePuedeAprobar(Exception):
    pass


class ErrorCola(Exception):
    pass


def usar(estado: Estado) -> None:
    """El estado sobre el que trabaja la cola si no se le pasa otro."""
    global _actual
    _actual = estado


def _estado(estado: Estado | None) -> Estado:
    if estado is None and _actual is None:
        raise ErrorCola("La cola no tiene estado: llama antes a cola.usar(estado)")
    return estado or _actual


def abrir_pr(borrador: Borrador, gh: str = "gh", carpeta: Path | str = "data/prs") -> str:
    """Deja el bloque en data/prs/<id>.md y abre la PR con `gh`, desde la rama en la que estés. La fusiona una persona.

    Es un punto de partida: en un proyecto de verdad, antes se crea una rama con el bloque ya metido en el README.
    Sin REPO_GITHUB no toca GitHub: deja el fichero y devuelve el comando que lo haría.
    """
    ruta = Path(carpeta) / f"{borrador.id}.md"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(borrador.texto, encoding="utf-8")
    cmd = [gh, "pr", "create", "--repo", REPO_GITHUB or "USUARIO/REPO", "--title", f"Bloque del borrador {borrador.id}",
           "--body-file", str(ruta)]
    if not REPO_GITHUB:
        return " ".join(cmd)
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def aprobar(borrador: Borrador, estado: Estado | None = None) -> None:
    estado = _estado(estado)
    borrador = estado.borrador(borrador.id)
    if borrador.estado != "pendiente":
        raise ErrorCola(f"El borrador {borrador.id} está {borrador.estado}: solo se aprueba lo pendiente")
    if revisar(borrador, REGLAS).estado == "bloqueado":
        raise NoSePuedeAprobar(borrador.id)
    if borrador.canal == "github":
        abrir_pr(borrador)                            # la fusiono yo
    else:
        portapapeles.copiar(borrador.texto)           # publicar, lo hago yo
    estado.mover(borrador, "aprobado")


def descartar(borrador: Borrador, estado: Estado | None = None) -> None:
    estado = _estado(estado)
    actual = estado.borrador(borrador.id)
    if actual.estado != "pendiente":
        raise ErrorCola(f"El borrador {borrador.id} está {actual.estado}: solo se descarta lo pendiente")
    estado.mover(actual, "descartado")


def publicado(borrador: Borrador, url: str, estado: Estado | None = None) -> None:
    """Apunta dónde se publicó un aprobado."""
    estado = _estado(estado)
    actual = estado.borrador(borrador.id)
    if actual.estado != "aprobado":
        raise ErrorCola(f"El borrador {borrador.id} está {actual.estado}: solo se publica lo aprobado")
    estado.mover(actual, "publicado", url=url)


def deshacer(borrador: Borrador, estado: Estado | None = None) -> str:
    """Vuelve al estado de antes del último cambio. Devuelve el estado en que queda."""
    estado = _estado(estado)
    mov = estado.ultimo_movimiento(borrador.id)
    if mov is None:
        raise ErrorCola(f"El borrador {borrador.id} no ha cambiado nunca: no hay nada que deshacer")
    actual = estado.borrador(borrador.id)
    with estado.con:
        estado.con.execute("UPDATE borradores SET estado = ?, url = CASE WHEN ? = 'publicado' THEN '' ELSE url END "
                           "WHERE id = ?", (mov["de"], actual.estado, borrador.id))
    estado.borrar_movimiento(mov["id"])
    return mov["de"]
