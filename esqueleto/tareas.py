"""La diaria: los pasos de cada mañana, con cerrojo, espera de red y reintentos de lo pasajero.

- El cerrojo (fcntl.flock) hace que nunca corran dos a la vez, ni la de launchd o cron con la que lanzas a mano.
- Al despertar, el Mac tarda en tener red: se espera hasta diez minutos antes de que todo falle a la vez.
- Un fallo pasajero (sin red, un tope de tiempo, un 5xx o un 429) se reintenta al minuto y a los dos minutos.
- Los pasos son independientes: uno que falla avisa y el resto sigue.
"""

from __future__ import annotations

import fcntl
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

CERROJOS = Path("data/cerrojos")
LOG = Path("data/logs/errores.log")
REINTENTOS = 2
ESPERA_REINTENTO = 60          # segundos: 60 y luego 120
HOST_RED = ("1.1.1.1", 53)

dormir: Callable[[float], object] = time.sleep


class EnMarcha(Exception):
    pass


class ErrorPasajero(Exception):
    """Un fallo que suele arreglarse solo. Lleva dentro el original."""

    def __init__(self, original: BaseException):
        super().__init__(f"{type(original).__name__}: {original}")
        self.original = original


@contextmanager
def cerrojo(nombre: str, carpeta: Path | None = None) -> Iterator[None]:
    """Nunca dos a la vez: el segundo que llega sale con EnMarcha, sin esperar."""
    ruta = (carpeta or CERROJOS) / f"{nombre}.lock"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            f.seek(0)
            pid = f.read().strip() or "?"
            raise EnMarcha(f"ya hay una tarea {nombre} en marcha (pid {pid})") from e
        f.seek(0)
        f.truncate()
        f.write(str(os.getpid()))
        f.flush()
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def hay_red(host: tuple[str, int] = HOST_RED, timeout: float = 3) -> bool:
    try:
        with socket.create_connection(host, timeout=timeout):
            return True
    except OSError:
        return False


def esperar_red(maximo: timedelta = timedelta(minutes=10), red: Callable[[], bool] | None = None,
                cada: float = 15) -> bool:
    red = red or hay_red
    esperado = 0.0
    while not red():
        if esperado >= maximo.total_seconds():
            return False
        dormir(cada)
        esperado += cada
    return True


def pasajero(e: BaseException) -> bool:
    """Sin red, un tope de tiempo, un 5xx o un 429. Un 401 o un permiso, no: reintentarlo no lo arregla."""
    if isinstance(e, ErrorPasajero | httpx.TransportError | TimeoutError | ConnectionError):
        return True
    if isinstance(e, httpx.HTTPStatusError):
        return e.response.status_code >= 500 or e.response.status_code == 429
    return False


def con_reintentos(paso: Callable[[], object], reintentos: int | None = None) -> object:
    """Ejecuta el paso; si el fallo es pasajero, lo reintenta. Si se acaban los intentos, ErrorPasajero."""
    reintentos = REINTENTOS if reintentos is None else reintentos
    for intento in range(reintentos + 1):
        try:
            return paso()
        except Exception as e:
            if not pasajero(e):
                raise                                        # lo que no es pasajero no se reintenta
            if intento == reintentos:
                raise e if isinstance(e, ErrorPasajero) else ErrorPasajero(e) from e
            dormir(ESPERA_REINTENTO * (intento + 1))
    raise AssertionError("no se llega aquí")


def _nombre(paso) -> str:
    return getattr(paso, "__name__", None) or type(paso).__name__


def avisar(paso, e: BaseException, log: Path | None = None) -> None:
    """Una línea en data/logs/errores.log y, en macOS, una notificación. Si falla una, la otra sigue."""
    texto = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} diaria {_nombre(paso)}: {e}"
    ruta = log or LOG
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open("a", encoding="utf-8") as f:
            f.write(texto + "\n")
    except OSError:
        pass
    if sys.platform == "darwin":
        mensaje = str(e).replace('"', "'")[:200]
        subprocess.run(["osascript", "-e", f'display notification "{mensaje}" with title "Falla {_nombre(paso)}"'],
                       capture_output=True, check=False)


PASOS: list[Callable[[], object]] = []     # los rellena quien monta el sistema (ver cli.py)


def diaria() -> None:
    with cerrojo("diaria"):                          # nunca dos a la vez
        esperar_red(maximo=timedelta(minutes=10))
        for paso in PASOS:                           # independientes
            try:
                con_reintentos(paso)                 # solo lo pasajero
            except ErrorPasajero as e:               # sin red, un tope o un 5xx
                avisar(paso, e)
            except Exception as e:                   # lo que no es pasajero también avisa, y el resto sigue
                avisar(paso, e)
