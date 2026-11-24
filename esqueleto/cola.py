"""Agente cola: donde el humano decide. Aprobar, descartar, editar, apuntar dónde se publicó y deshacer.

Estados: espera → pendiente → aprobado, o descartado. Un paquete (los borradores de una pieza) espera entero hasta que
hay sitio: como mucho MAXIMO_PAQUETES pendientes a la vez. Cada aprobado o descartado queda en movimientos, así que
deshacer vuelve al estado de antes. Publicar no es un estado: es apuntar la URL de un aprobado, y también se deshace.
Aprobar vuelve a pasar el guardián: lo bloqueado no se aprueba, y lo que llega marcado «necesita mano» se edita antes.
Publicar lo hace siempre una persona.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from esqueleto import portapapeles
from esqueleto.estado import Estado
from esqueleto.guardian import REGLAS, revisar
from esqueleto.modelos import Borrador, Veredicto

ESTADOS = ("espera", "pendiente", "aprobado", "descartado")
MAXIMO_PAQUETES = 2           # paquetes pendientes a la vez; el resto espera entero su turno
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


def promover(estado: Estado | None = None, maximo: int | None = None) -> int:
    """Pasa a pendiente los paquetes en espera mientras haya sitio, del más antiguo al más nuevo. Los borradores
    nuevos de un paquete que ya está en revisión entran sin esperar. Devuelve cuántos paquetes han entrado."""
    estado = _estado(estado)
    maximo = MAXIMO_PAQUETES if maximo is None else maximo
    en_revision = set(estado.paquetes("pendiente"))
    entran = [p for p in estado.paquetes("espera") if p in en_revision]
    huecos = maximo - len(en_revision)
    entran += [p for p in estado.paquetes("espera") if p not in en_revision][:max(huecos, 0)]
    with estado.con:
        for p in entran:
            estado.con.execute("UPDATE borradores SET estado = 'pendiente' WHERE estado = 'espera' AND pieza = ?", (p,))
    return len([p for p in entran if p not in en_revision])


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
    promover(estado)


def descartar(borrador: Borrador, estado: Estado | None = None) -> None:
    estado = _estado(estado)
    actual = estado.borrador(borrador.id)
    if actual.estado != "pendiente":
        raise ErrorCola(f"El borrador {borrador.id} está {actual.estado}: solo se descarta lo pendiente")
    estado.mover(actual, "descartado")
    promover(estado)


def editar(borrador: Borrador, texto: str, estado: Estado | None = None) -> Veredicto:
    """Cambia el texto de un pendiente y lo vuelve a pasar por el guardián. Si ya no bloquea, pierde la marca."""
    estado = _estado(estado)
    actual = estado.borrador(borrador.id)
    if actual.estado != "pendiente":
        raise ErrorCola(f"El borrador {borrador.id} está {actual.estado}: solo se edita lo pendiente")
    nuevo = estado.cambiar(actual, texto=texto)
    veredicto = revisar(nuevo, REGLAS)
    if veredicto.estado != "bloqueado":
        estado.cambiar(nuevo, marca="")
    return veredicto


def publicado(borrador: Borrador, url: str, estado: Estado | None = None) -> None:
    """Apunta dónde se publicó un aprobado. No cambia su estado: sigue aprobado, ahora con su URL."""
    estado = _estado(estado)
    actual = estado.borrador(borrador.id)
    if actual.estado != "aprobado":
        raise ErrorCola(f"El borrador {borrador.id} está {actual.estado}: solo se apunta la URL de lo aprobado")
    estado.cambiar(actual, url=url)


def deshacer(borrador: Borrador, estado: Estado | None = None) -> str:
    """Deshace lo último: la URL apuntada si la hay y, si no, el último cambio de estado. Devuelve cómo queda."""
    estado = _estado(estado)
    actual = estado.borrador(borrador.id)
    if actual.url:
        estado.cambiar(actual, url="")
        return f"{actual.estado}, sin URL"
    mov = estado.ultimo_movimiento(borrador.id)
    if mov is None:
        raise ErrorCola(f"El borrador {borrador.id} no ha cambiado nunca: no hay nada que deshacer")
    with estado.con:
        estado.con.execute("UPDATE borradores SET estado = ? WHERE id = ?", (mov["de"], borrador.id))
    estado.borrar_movimiento(mov["id"])
    return mov["de"]
