"""Agente de analítica: qué ha pasado, leído del estado. No llama a nada fuera.

Cuenta las piezas, los borradores por estado y por canal, y las llamadas a modelos con lo que tardaron, los tokens y
el coste. Con la suscripción de Claude Code, el coste es total_cost_usd: una estimación del cliente, no lo facturado.
Aquí es donde se enchufan las métricas de fuera (clics, vistas, ventas): cada una es otra fuente con su tabla.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from esqueleto.estado import Estado


class Informe(BaseModel):
    piezas: int
    borradores: dict[str, int] = Field(default_factory=dict)
    por_canal: dict[str, int] = Field(default_factory=dict)
    necesitan_mano: int = 0
    llamadas: int = 0
    reintentos: int = 0
    fallidas: int = 0
    segundos: float = 0.0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    coste: float = 0.0
    coste_estimado: bool = False

    def linea(self) -> str:
        coste = f"{self.coste:.4f} USD" + (" estimados (total_cost_usd, estimación del cliente)" if self.coste_estimado else "")
        estados = ", ".join(f"{e} {n}" for e, n in sorted(self.borradores.items())) or "ninguno"
        if self.necesitan_mano:
            estados += f" ({self.necesitan_mano} necesitan mano)"
        return (f"{self.piezas} piezas · borradores: {estados} · {self.llamadas} llamadas ({self.reintentos} reintentos, "
                f"{self.fallidas} fallidas) en {self.segundos:.1f} s · {self.tokens_entrada} tokens de entrada y "
                f"{self.tokens_salida} de salida · {coste}")


def informe(estado: Estado) -> Informe:
    c = estado.con
    ll = c.execute("""SELECT COUNT(*), COALESCE(SUM(intento > 1), 0), COALESCE(SUM(error != ''), 0),
                             COALESCE(SUM(duracion_ms), 0), COALESCE(SUM(tokens_entrada), 0),
                             COALESCE(SUM(tokens_salida), 0), COALESCE(SUM(coste), 0), COALESCE(MAX(estimado), 0)
                      FROM llamadas""").fetchone()
    return Informe(
        piezas=c.execute("SELECT COUNT(*) FROM piezas").fetchone()[0],
        borradores={e: n for e, n in c.execute("SELECT estado, COUNT(*) FROM borradores GROUP BY estado")},
        por_canal={k: n for k, n in c.execute("SELECT canal, COUNT(*) FROM borradores GROUP BY canal")},
        necesitan_mano=c.execute("SELECT COUNT(*) FROM borradores WHERE marca != '' AND estado IN "
                                 "('espera', 'pendiente')").fetchone()[0],
        llamadas=ll[0], reintentos=ll[1], fallidas=ll[2], segundos=ll[3] / 1000, tokens_entrada=ll[4],
        tokens_salida=ll[5], coste=round(ll[6], 4), coste_estimado=bool(ll[7]),
    )


class Analitica:
    nombre = "analitica"

    def __init__(self, estado: Estado):
        self.estado = estado

    def ejecutar(self, entrada: BaseModel | None = None) -> Informe:
        return informe(self.estado)
