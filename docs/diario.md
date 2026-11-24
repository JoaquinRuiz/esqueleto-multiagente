# Diario

## 2026-11-24 · El esqueleto, al pseudocódigo nuevo

El pseudocódigo del vídeo cambió en seis puntos, y el esqueleto los sigue con los mismos nombres y firmas:

- **Ingesta:** `Fuente.leer()` ya no recibe `desde`. Cada fuente se relee entera, y `ingerir` cuenta las piezas nuevas o cambiadas, porque `upsert` devuelve 0 si la pieza ya estaba igual. Desaparece la tabla `lecturas`.
- **Mapa:**
  - Cada capítulo se parte en `Trozo`s de 200 palabras, con `libro`, `capitulo`, `huella` y `texto`.
  - `mapear(pieza, trozos)` devuelve hasta dos `Propuesta`s, el mejor trozo de cada libro.
  - El agente devuelve `Propuestas` y el atomizador usa la primera, la de más confianza.
- **Atomizador:** si los tres intentos salen bloqueados, el último borrador va a la cola con `marcar("necesita mano")`. Si ninguno devuelve un JSON válido, `atomizar` da `None` y el canal se salta. Ya no existe `NoSalio`.
- **Guardián:** `enlace_exacto` da «falta el enlace del registro, tal cual, del libro que nombras». `enlaces.para` devuelve `None` sin libro o sin enlace en ese canal, y en ese caso no se exige ninguno.
- **Cola:**
  - Los estados son espera, pendiente, aprobado y descartado.
  - Un paquete (los borradores de una pieza) entra en espera, y `cola.promover` lo pasa entero a pendiente cuando hay sitio: como mucho `maximo_paquetes`, 2 por defecto.
  - Publicar es apuntar la URL de un aprobado (`publicado`), no un estado.
  - Hay una orden nueva, `editar`, para arreglar lo que llega «necesita mano».
- **Diaria:** un solo `except Exception`. Cualquier fallo, también un 401, avisa, y los demás pasos siguen.

Las decisiones que no salen en el pseudocódigo:

- `PLANTILLAS[canal].format` recibe también `libro=libro`, para que el prompt lleve el título del libro junto a su enlace. El pseudocódigo solo pasa `pieza` y `enlace`; esto completa la línea sin contradecirla.
- `promover` no deja movimiento, porque no lo decide una persona y no tiene sentido deshacerlo.
- `deshacer` quita primero la URL, si la hay, y después el último aprobado o descartado. `editar` no se deshace.
- `PASOS` del bloque 6 es la lista de Pregón. En el esqueleto, `cli.py` la rellena con ingerir, mapear y atomizar.
- Los cambios dependían unos de otros y los commits intermedios no pasaban los tests, así que van juntos en un commit (`7ce889b`). La diaria y el README van aparte. Los tres commits pasan los tests: 45 en verde.

## 2026-11-24 · Una llamada real con cada proveedor

Antes de publicar el esqueleto, una llamada real con `claude -p` y otra con Ollama. Las dos funcionan.

- **Versiones:** commit `4fc5c7f`, Python 3.12.13, Pydantic 2.14.4, httpx 0.28.1, Claude Code 2.1.326 y Ollama 0.40.16.
- **Cómo:**
  - Dos carpetas fuera del repo, cada una con un `esqueleto.toml` copiado del `.example`.
  - Solo un post de ejemplo (`guardian-en-el-bucle.md`) y solo el canal X, con `uv run esqueleto todo`, `cola` e `informe`.
  - El mapa embebe con `bge-m3` en Ollama en las dos.
  - El token de `claude setup-token` va en `CLAUDE_CODE_OAUTH_TOKEN`, en el entorno y sin escribirlo en ninguna parte.

| Proveedor | Modelo | Llamadas | Duración | Tokens de entrada | Tokens de salida | Coste | Guardián |
| --- | --- | --- | --- | --- | --- | --- | --- |
| claude-code | sonnet | 1 | 10,6 s | 820 | 1216 | 0,0154 USD estimados (total_cost_usd, estimación del cliente) | ok a la primera |
| ollama | qwen3:8b | 1 | 24,5 s | 278 | 1097 | 0 (en local) | ok a la primera |

- **El mapa, con `bge-m3` de verdad:** propuso el libro de ejemplo, capítulo 2 («Reglas que bloquean»), con 0,76 sobre el umbral de ejemplo de 0,30. Solo hay un libro, así que solo sale una propuesta.
- **Lo que salió:**
  - **Con `claude -p`**, un post de X que lleva el enlace de la pieza y no nombra el libro. El prompt se lo permite: «si encaja con el argumento».
  - **Con `qwen3:8b`,** el enlace de la pieza y el del libro, los dos en formato Markdown (`[Enlace](…)`), que en X no se convierte en enlace. Además, «[Libro]» lleva el enlace del libro sin nombrarlo, así que la regla del enlace exacto no tiene nada que comprobar.
  - Ninguna regla de ejemplo mira el formato Markdown en X. Si se usa Ollama para X, es la primera regla que habría que añadir.
- **Lo que no se ha probado de verdad:** los reintentos de la diaria contra un fallo real, `Aplazar` con la suscripción agotada y `abrir_pr` con `gh`. Los cubren los tests con dobles, no una llamada real.
