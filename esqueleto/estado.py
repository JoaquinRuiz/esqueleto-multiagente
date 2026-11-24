"""El estado compartido: una sola SQLite. Los agentes no se hablan entre sí; leen y escriben aquí.

Tablas:
- piezas: lo que trae la ingesta, con la misma id cada vez (upsert).
- rastro: qué salida dio cada agente para cada entrada. Es lo que hace que un paso no repita trabajo.
- borradores y movimientos: la cola, con cada cambio de estado que hace una persona apuntado para poder deshacerlo.
  Estados: espera (el paquete espera sitio en la cola), pendiente, aprobado y descartado. Publicar no es un estado:
  es la url que se apunta en un aprobado.
- llamadas: cada llamada a un modelo, con su canal, su intento, lo que tardó, los tokens y el coste.
- vectores: la caché de embeddings por huella.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

from esqueleto.modelos import Borrador, Pieza

ESQUEMA = """
CREATE TABLE IF NOT EXISTS piezas (
    id TEXT PRIMARY KEY, tipo TEXT NOT NULL, titulo TEXT NOT NULL, texto TEXT NOT NULL, url TEXT NOT NULL,
    actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rastro (
    agente TEXT NOT NULL, entrada TEXT NOT NULL, tipo TEXT NOT NULL, salida TEXT NOT NULL, momento TEXT NOT NULL,
    PRIMARY KEY (agente, entrada)
);
CREATE TABLE IF NOT EXISTS borradores (
    id INTEGER PRIMARY KEY, pieza TEXT NOT NULL, canal TEXT NOT NULL, texto TEXT NOT NULL, libro TEXT,
    estado TEXT NOT NULL CHECK (estado IN ('espera', 'pendiente', 'aprobado', 'descartado')),
    marca TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '', creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS movimientos (
    id INTEGER PRIMARY KEY, borrador INTEGER NOT NULL REFERENCES borradores(id), de TEXT NOT NULL, a TEXT NOT NULL,
    momento TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llamadas (
    id INTEGER PRIMARY KEY, momento TEXT NOT NULL, proveedor TEXT NOT NULL, canal TEXT NOT NULL DEFAULT '',
    intento INTEGER NOT NULL DEFAULT 1, duracion_ms INTEGER NOT NULL, tokens_entrada INTEGER NOT NULL DEFAULT 0,
    tokens_salida INTEGER NOT NULL DEFAULT 0, coste REAL NOT NULL DEFAULT 0, estimado INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS vectores (huella TEXT PRIMARY KEY, vector TEXT NOT NULL);
"""

def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Estado:
    """El estado sobre SQLite. `cadena` dice de qué agente depende cada uno: {"atomizador": "mapa"} hace que al
    atomizador solo le lleguen las piezas que el mapa ya ha mirado."""

    def __init__(self, ruta: Path | str = ":memory:", cadena: dict[str, str] | None = None):
        if ruta != ":memory:":
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(ruta)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(ESQUEMA)
        self.cadena = cadena or {}

    # ---- ingesta ----

    def upsert(self, pieza: Pieza) -> int:
        """Misma id, misma fila. Devuelve 1 si la pieza es nueva o ha cambiado y 0 si ya estaba igual."""
        f = self.con.execute("SELECT tipo, titulo, texto, url FROM piezas WHERE id = ?", (pieza.id,)).fetchone()
        if f is not None and tuple(f) == (pieza.tipo, pieza.titulo, pieza.texto, pieza.url):
            return 0
        with self.con:
            self.con.execute(
                """INSERT INTO piezas (id, tipo, titulo, texto, url, actualizado) VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO UPDATE SET tipo = excluded.tipo, titulo = excluded.titulo,
                   texto = excluded.texto, url = excluded.url, actualizado = excluded.actualizado""",
                (pieza.id, pieza.tipo, pieza.titulo, pieza.texto, pieza.url, ahora()))
        return 1

    def pieza(self, id_: str) -> Pieza:
        f = self.con.execute("SELECT id, tipo, titulo, texto, url FROM piezas WHERE id = ?", (id_,)).fetchone()
        if f is None:
            raise KeyError(f"No hay ninguna pieza {id_}")
        return Pieza(**dict(f))

    # ---- el paso ----

    def pendientes(self, nombre: str) -> Iterator[Pieza]:
        """Las piezas que este agente aún no ha mirado (y que ya miró el agente del que depende, si lo hay)."""
        previo = self.cadena.get(nombre)
        sql = "SELECT id FROM piezas p WHERE NOT EXISTS (SELECT 1 FROM rastro r WHERE r.agente = ? AND r.entrada = p.id)"
        args: list[str] = [nombre]
        if previo:
            sql += " AND EXISTS (SELECT 1 FROM rastro r WHERE r.agente = ? AND r.entrada = p.id)"
            args.append(previo)
        for (id_,) in self.con.execute(sql + " ORDER BY p.actualizado, p.id", args).fetchall():
            yield self.pieza(id_)

    def guardar(self, nombre: str, id_: str, salida: BaseModel) -> None:
        with self.con:
            self.con.execute(
                """INSERT INTO rastro (agente, entrada, tipo, salida, momento) VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (agente, entrada) DO UPDATE SET tipo = excluded.tipo, salida = excluded.salida,
                   momento = excluded.momento""",
                (nombre, id_, type(salida).__name__, salida.model_dump_json(), ahora()))

    def salida(self, nombre: str, id_: str) -> tuple[str, dict] | None:
        """Lo que dejó un agente para una entrada: el nombre del modelo y sus datos."""
        f = self.con.execute("SELECT tipo, salida FROM rastro WHERE agente = ? AND entrada = ?", (nombre, id_)).fetchone()
        return (f["tipo"], json.loads(f["salida"])) if f else None

    # ---- la cola ----

    def encolar(self, borrador: Borrador) -> Borrador:
        """Entra en espera; cola.promover lo pasa a pendiente, con todo su paquete, cuando hay sitio."""
        with self.con:
            cur = self.con.execute(
                "INSERT INTO borradores (pieza, canal, texto, libro, estado, marca, creado) "
                "VALUES (?, ?, ?, ?, 'espera', ?, ?)",
                (borrador.pieza, borrador.canal, borrador.texto, borrador.libro, borrador.marca, ahora()))
        return self.borrador(cur.lastrowid)

    def borrador(self, id_: int) -> Borrador:
        f = self.con.execute("SELECT * FROM borradores WHERE id = ?", (id_,)).fetchone()
        if f is None:
            raise KeyError(f"No hay ningún borrador {id_}")
        return Borrador(id=f["id"], pieza=f["pieza"], canal=f["canal"], texto=f["texto"], libro=f["libro"],
                        estado=f["estado"], marca=f["marca"], url=f["url"])

    def borradores(self, estado: str | None = None) -> list[Borrador]:
        sql, args = "SELECT id FROM borradores", ()
        if estado:
            sql, args = sql + " WHERE estado = ?", (estado,)
        return [self.borrador(i) for (i,) in self.con.execute(sql + " ORDER BY id", args).fetchall()]

    def mover(self, borrador: Borrador, estado: str) -> Borrador:
        """Cambia el estado de un borrador y lo apunta en movimientos, para poder deshacerlo."""
        actual = self.borrador(borrador.id)
        with self.con:
            self.con.execute("UPDATE borradores SET estado = ? WHERE id = ?", (estado, borrador.id))
            self.con.execute("INSERT INTO movimientos (borrador, de, a, momento) VALUES (?, ?, ?, ?)",
                             (borrador.id, actual.estado, estado, ahora()))
        return self.borrador(borrador.id)

    def cambiar(self, borrador: Borrador, **campos: str) -> Borrador:
        """Cambia texto, marca o url sin tocar el estado."""
        assert set(campos) <= {"texto", "marca", "url"}, campos
        with self.con:
            for campo, valor in campos.items():
                self.con.execute(f"UPDATE borradores SET {campo} = ? WHERE id = ?", (valor, borrador.id))
        return self.borrador(borrador.id)

    def paquetes(self, estado: str) -> list[str]:
        """Las piezas con algún borrador en ese estado, de la más antigua a la más nueva: un paquete por pieza."""
        return [p for (p,) in self.con.execute(
            "SELECT pieza FROM borradores WHERE estado = ? GROUP BY pieza ORDER BY MIN(id)", (estado,))]

    def ultimo_movimiento(self, id_: int) -> sqlite3.Row | None:
        return self.con.execute("SELECT * FROM movimientos WHERE borrador = ? ORDER BY id DESC LIMIT 1", (id_,)).fetchone()

    def borrar_movimiento(self, mov_id: int) -> None:
        with self.con:
            self.con.execute("DELETE FROM movimientos WHERE id = ?", (mov_id,))

    # ---- medición ----

    def apuntar_llamada(self, *, proveedor: str, canal: str, intento: int, duracion_ms: int, tokens_entrada: int = 0,
                        tokens_salida: int = 0, coste: float = 0.0, estimado: bool = False, error: str = "") -> None:
        with self.con:
            self.con.execute(
                """INSERT INTO llamadas (momento, proveedor, canal, intento, duracion_ms, tokens_entrada, tokens_salida,
                                         coste, estimado, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (ahora(), proveedor, canal, intento, duracion_ms, tokens_entrada, tokens_salida, coste, int(estimado),
                 error))

    # ---- caché de vectores ----

    def vector(self, huella: str) -> list[float] | None:
        f = self.con.execute("SELECT vector FROM vectores WHERE huella = ?", (huella,)).fetchone()
        return json.loads(f[0]) if f else None

    def guardar_vector(self, huella: str, vector: list[float]) -> None:
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO vectores (huella, vector) VALUES (?, ?)", (huella, json.dumps(vector)))
