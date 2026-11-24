# Esqueleto multiagente

Este repositorio es un sistema multiagente en Python reducido a lo esencial: siete agentes que trabajan sobre una sola base de datos SQLite, un guardián con reglas en Python puro dentro del bucle del agente que redacta y una cola donde una persona decide qué se publica. Es la versión genérica de un sistema que uso a diario para difundir contenido, sin nada de sus datos, sus textos ni sus claves, y está pensado para que lo copies, lo arranques en dos minutos y lo conviertas en el tuyo cambiando las fuentes, los canales y las reglas.

La idea que lo sostiene es que los agentes no se hablan entre sí. Cada uno lee del estado lo que le toca, hace su trabajo y deja rastro de lo que hizo, de forma que si un paso se corta a medias se retoma sin repetir nada y todo lo que ha pasado se puede consultar con una línea de SQL. Solo un agente usa un modelo de lenguaje grande para redactar, otro usa un modelo local para embeber texto, y los otros cinco son Python normal, porque la mayor parte de un sistema así no necesita inteligencia artificial sino buenas tuberías.

## Los siete agentes

La **ingesta** (`esqueleto/ingesta.py`) trae piezas de cada fuente al estado sin duplicar: una fuente sabe leer lo suyo desde una fecha y convertir cada cosa cruda en una `Pieza`, y el estado hace un upsert por id, así que dos pasadas seguidas dejan las mismas filas. La fuente de ejemplo es una carpeta de ficheros Markdown, y una de verdad (un RSS, la API de YouTube o la de GitHub) solo tiene que cumplir el mismo protocolo `Fuente`.

El **mapa** (`esqueleto/mapa.py`) propone el libro y el capítulo que continúan una pieza, con su confianza, comparando embeddings con el coseno. Los capítulos se embeben una sola vez gracias a una caché por huella del texto, y el umbral vale `None` hasta que lo calibras con piezas cuyo libro ya sabes: sin umbral, o por debajo de él, el mapa no propone nada, porque es mejor callar que proponer mal.

Los **enlaces** (`esqueleto/enlaces.py`) son el registro de qué enlace lleva cada libro en cada canal. El modelo nunca escribe un enlace: lo pone el código desde este registro y el guardián comprueba que está tal cual, de modo que un modelo que se inventa una URL o que acorta la buena se queda bloqueado.

El **atomizador** (`esqueleto/atomizador.py`) redacta un borrador por canal con el proveedor que elijas. Cada borrador pasa por el guardián antes de salir: si lo bloquea, los motivos vuelven al modelo en el intento siguiente, y si el JSON que devuelve no valida, el error también vuelve. Como mucho hace tres llamadas por canal, y si ninguna sale, el canal queda en el paquete como no salido, con sus motivos.

El **guardián** (`esqueleto/guardian.py`) es una lista de reglas, cada una una función que recibe el borrador y devuelve `None` si pasa o el motivo si falla. Una regla bloquea o avisa, y ninguna llama a un modelo. Trae cuatro de ejemplo: el enlace exacto del registro para cada libro que se nombra, el largo de X contando cada enlace como 23 caracteres, las rayas largas (que solo avisa) y nada privado, ni correos ni cosas con forma de clave.

La **cola** (`esqueleto/cola.py`) es donde decides tú. Un borrador está pendiente, aprobado, publicado o descartado, y cada cambio queda apuntado para poder deshacerlo. Aprobar vuelve a pasar el guardián, así que lo bloqueado no se aprueba; si el canal es `github` abre una PR que fusionas tú, y en cualquier otro copia el texto al portapapeles, porque publicar lo hace siempre una persona.

La **analítica** (`esqueleto/analitica.py`) cuenta lo que ha pasado leyendo el estado: piezas, borradores por estado y por canal, y cada llamada a un modelo con su canal, su intento, lo que tardó, los tokens y el coste. Con la suscripción de Claude Code, el coste que da `claude -p` en `total_cost_usd` es una estimación del cliente y no lo que se factura, y el informe lo dice cada vez.

## Cómo arrancarlo

Necesitas Python 3.12 y [uv](https://docs.astral.sh/uv/). Clona el repositorio, entra en la carpeta y ejecuta `uv sync` para crear el entorno con Pydantic, httpx y pytest. Con eso ya puedes lanzar `uv run pytest`, que pasa entera sin red y sin gastar un token, porque todos los tests usan el proveedor falso. Para ver el sistema entero funcionando, `uv run esqueleto todo` ingiere los dos posts de `ejemplos/posts`, los pasa por el mapa y deja sus borradores en la cola; `uv run esqueleto cola` te los enseña con el veredicto del guardián, `uv run esqueleto aprobar 1` aprueba el primero y lo copia al portapapeles, `uv run esqueleto deshacer 1` lo devuelve a pendiente y `uv run esqueleto informe` resume lo que ha pasado. La base de datos queda en `data/esqueleto.db`, que no va a git.

Mientras no exista `esqueleto.toml`, la configuración sale de `esqueleto.toml.example`, que usa el proveedor falso para todo. Cuando quieras hacerlo de verdad, cópiala a `esqueleto.toml` y elige el proveedor. Con `claude-code`, el atomizador llama a `claude -p` sin herramientas, sin servidores MCP, en un solo turno, con el prompt por la entrada estándar y con `HOME` en una carpeta vacía para que no cargue tu configuración ni tus hooks; necesitas el token de `claude setup-token` en un fichero `.env` como `CLAUDE_CODE_OAUTH_TOKEN=...`, que nunca va a git. Con `ollama`, el atomizador usa un modelo local y el mapa puede embeber con `bge-m3` (`ollama pull bge-m3`), que es multilingüe y funciona bien con textos en español.

La diaria (`uv run esqueleto diaria`) es lo que lanzarías cada mañana con launchd o cron. Coge un cerrojo para que nunca corran dos a la vez, espera hasta diez minutos a que haya red (un Mac recién despierto tarda en tenerla), y ejecuta cada paso por separado: un fallo pasajero, como quedarse sin red, un 5xx o un 429, se reintenta al minuto y a los dos minutos, y cualquier fallo avisa con una línea en `data/logs/errores.log` y una notificación de macOS sin parar al resto de pasos. Si la lanzas con launchd en un Mac, ponle `/usr/bin/caffeinate -i` delante para que no se duerma a mitad, sabiendo que con la tapa cerrada se duerme igual.

## Cómo añadir un agente

Un agente es cualquier objeto con un atributo `nombre` y un método `ejecutar` que recibe un modelo de Pydantic y devuelve otro: ese es todo el contrato (`Agente` en `esqueleto/agente.py`). La función `paso(agente, estado)` le da las piezas que aún no ha mirado, llama a `ejecutar` con cada una y guarda la salida en la tabla `rastro`, que es lo que impide que vuelva a hacer el mismo trabajo. Si tu agente depende de otro, lo dices en la `cadena` del estado, como hace `cli.py` con `{"atomizador": "mapa"}`, y solo le llegarán las piezas por las que ya pasó el anterior.

Para añadir, por ejemplo, un agente que resuma cada pieza, defines su salida como un modelo (`class Resumen(BaseModel): texto: str`), escribes la clase con `nombre = "resumen"` y un `ejecutar` que llama a `proveedor.generar(prompt, esquema=Resumen)`, y lo metes en `cli.py` con `paso(Resumidor(proveedor), estado)`. El proveedor ya valida el JSON contra tu esquema y lanza `SalidaInvalida` si no cuadra, y si lo envuelves en `Medido` cada llamada queda apuntada para la analítica. Antes de escribirlo, escribe su test con `Falso`, que responde lo que le digas y apunta cada prompt: así compruebas el bucle sin red ni tokens.

Añadir una regla al guardián es todavía más corto: una función que recibe el `Borrador` y devuelve `None` o el motivo, y una línea en `REGLAS` con su id y si bloquea. Añadir una fuente es una clase con `leer(desde)` y `normalizar(crudo)`, y un canal es una entrada en `PLANTILLAS` y, si lleva enlaces, su fila en `[enlaces]` de la configuración.

## Lo que no se negocia

Hay pocas reglas, pero se cumplen siempre. El enlace a un libro lo pone el código desde el registro y nunca el modelo. Lo que bloquea el guardián no se aprueba, y publicar lo hace una persona. Nada de `data/`, `informes/` ni `.env` entra en git, y las claves no se escriben ni se enseñan nunca: van en `.env`. Los hooks de `.githooks` lo comprueban en cada commit junto con el autor, y rechazan cualquier mensaje con atribución automática; actívalos con `git config core.hooksPath .githooks`.

## Licencia

MIT. Ver [LICENSE](LICENSE).
