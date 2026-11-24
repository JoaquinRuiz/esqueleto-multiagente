"""Agente atomizador: un borrador por canal, con el guardián dentro del bucle.

El enlace lo pone el código (enlaces.para); el modelo solo redacta. Cada borrador pasa por el guardián antes de salir:
si lo bloquea, los motivos vuelven al modelo en el intento siguiente, y si el JSON no valida, también. Como mucho tres
llamadas por canal. Si las tres salen bloqueadas, el último borrador va a la cola marcado «necesita mano», para que lo
arregle una persona; si ninguna devuelve un JSON válido, el canal se salta.
"""

from __future__ import annotations

from dataclasses import dataclass

from esqueleto import cola, enlaces
from esqueleto.guardian import REGLAS, revisar
from esqueleto.modelos import Borrador, Libro, Paquete, Pieza
from esqueleto.proveedores import Proveedor, SalidaInvalida

INTENTOS = 3
CANALES = ["x", "linkedin"]
NECESITA_MANO = "necesita mano"


@dataclass
class Plantilla:
    """El prompt de un canal. Con libro, le da al modelo su título y el enlace exacto; sin libro, le dice que no
    nombre ninguno."""
    instrucciones: str

    def format(self, pieza: Pieza, enlace: str | None, libro: Libro | None = None) -> str:
        if libro and enlace:
            sobre_libro = (f"Si encaja con el argumento, menciona el libro «{libro.titulo}» con este enlace, tal cual: "
                           f"{enlace}")
        else:
            sobre_libro = "Esta pieza no lleva libro: no menciones ninguno."
        return (f"{self.instrucciones}\n\n{sobre_libro}\n\n"
                f"Responde solo con un JSON así: {{\"texto\": \"...\"}}\n\n"
                f"La pieza: «{pieza.titulo}» ({pieza.url})\n\n{pieza.texto[:6000]}")


PLANTILLAS: dict[str, Plantilla] = {
    "x": Plantilla("Escribe un post para X de menos de 280 caracteres que lleve el enlace de la pieza dentro, con "
                   "contexto de lo que se va a encontrar quien pinche. En español, sin hashtags y sin rayas largas."),
    "linkedin": Plantilla("Escribe un post para LinkedIn contado desde el proceso: qué hiciste, qué salió y qué "
                          "aprendiste, en dos párrafos largos y con el enlace de la pieza. En español, sin rayas largas."),
    "github": Plantilla("Escribe un bloque «Para ir más lejos» para el README del repo, en Markdown y en dos o tres "
                        "frases, con el enlace de la pieza."),
}


def corregir(motivos: list[str]) -> str:
    """Lo que se añade al prompt cuando el intento anterior no valió."""
    if not motivos:
        return ""
    lista = "\n".join(f"- {m}" for m in motivos)
    return f"\n\nTu respuesta anterior no se puede usar. Corrige esto y vuelve a escribirla entera:\n{lista}"


def atomizar(pieza: Pieza, canal: str, libro: Libro | None,
             proveedor: Proveedor) -> Borrador | None:
    prompt = PLANTILLAS[canal].format(pieza=pieza, enlace=enlaces.para(libro, canal), libro=libro)
    motivos, ultimo = [], None                       # el enlace lo pone el código
    for _ in range(INTENTOS):                        # de 1 a 3 llamadas por canal
        try:
            borrador = proveedor.generar(prompt + corregir(motivos), esquema=Borrador)
        except SalidaInvalida as e:
            motivos.append(f"el JSON no valida: {e}") # va con lo que hubiera
            continue
        borrador = borrador.model_copy(update={"canal": canal, "pieza": pieza.id,
                                               "libro": libro.id if libro else None})
        veredicto = revisar(borrador, REGLAS)         # el guardián, dentro del bucle
        if veredicto.estado != "bloqueado":
            return borrador
        motivos, ultimo = veredicto.motivos, borrador # se los devuelvo al modelo
    if ultimo is None:
        return None                                   # ningún JSON válido: se salta el canal
    return ultimo.marcar(NECESITA_MANO)               # a la cola, para que lo arregle yo


class Atomizador:
    """El agente: el paquete de una pieza. Sus borradores entran en la cola en espera y pasan a pendiente cuando hay
    sitio (cola.promover); los canales que se saltan quedan en el paquete con el motivo."""

    nombre = "atomizador"

    def __init__(self, estado, proveedor: Proveedor, canales: list[str] | None = None):
        self.estado, self.proveedor, self.canales = estado, proveedor, canales or CANALES

    def libro_de(self, pieza: Pieza) -> Libro | None:
        """El libro que propuso el mapa para esta pieza, si propuso alguno."""
        hecho = self.estado.salida("mapa", pieza.id)
        if hecho and hecho[0] == "Propuestas" and hecho[1]["propuestas"]:
            return enlaces.LIBROS.get(hecho[1]["propuestas"][0]["libro"])   # la de más confianza
        return None

    def ejecutar(self, entrada: Pieza) -> Paquete:
        libro = self.libro_de(entrada)
        paquete = Paquete(pieza=entrada.id)
        for canal in self.canales:
            if hasattr(self.proveedor, "canal"):
                self.proveedor.canal = canal               # para la medición por llamada
            borrador = atomizar(entrada, canal, libro, self.proveedor)
            if borrador is None:
                paquete.no_salieron[canal] = [f"ningún intento de {INTENTOS} devolvió un JSON válido"]
            else:
                paquete.borradores.append(self.estado.encolar(borrador))
        cola.promover(self.estado)
        return paquete
