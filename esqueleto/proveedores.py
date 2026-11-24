"""Los proveedores de modelos: ClaudeCode (`claude -p`), Ollama (en local) y Falso (para los tests).

Los tres cumplen el mismo protocolo: un prompt y un esquema de Pydantic entran, un objeto validado sale. Si lo que
devuelve el modelo no valida, sale SalidaInvalida; si se acabó el cupo de la suscripción, Aplazar.
"""

from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterable
from typing import Protocol

import httpx
from pydantic import BaseModel, ValidationError

from esqueleto.modelos import T

run = subprocess.run          # se cambia en los tests: ninguno llama a claude de verdad

SISTEMA = "Eres un redactor. Responde solo con el JSON que pide el mensaje, sin nada antes ni después."
FUERA = {"ANTHROPIC_API_KEY", "CLAUDECODE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_ENTRYPOINT"}
LIMITE = re.compile(r"usage limit|limit reached|rate.?limit|resets? at|\b429\b", re.IGNORECASE)


class ErrorModelo(Exception):
    """El modelo no respondió."""


class SalidaInvalida(ErrorModelo):
    """El modelo respondió, pero no con el JSON que se le pidió."""


class Aplazar(ErrorModelo):
    """Se acabó el cupo de la suscripción: se reintenta más tarde (lo recogen los reintentos)."""


class Proveedor(Protocol):
    def generar(self, prompt: str, esquema: type[T]) -> T: ...


def validar(esquema: type[T], texto: str) -> T:
    """El JSON de la respuesta, validado. Acepta que venga dentro de un bloque de código."""
    limpio = texto.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", limpio, re.DOTALL)
    if m:
        limpio = m.group(1)
    try:
        return esquema.model_validate_json(limpio)
    except ValidationError as e:
        primero = e.errors()[0]
        donde = ".".join(str(x) for x in primero.get("loc", ())) or "la respuesta"
        raise SalidaInvalida(f"{donde}: {primero.get('msg', 'no valida')}") from e


# ---- ClaudeCode ----

_casa: str | None = None


def _carpeta_vacia() -> str:
    """Una carpeta vacía para todo el proceso: ni CLAUDE.md, ni hooks, ni ajustes del usuario."""
    global _casa
    if _casa is None:
        _casa = tempfile.mkdtemp(prefix="esqueleto-claude-")
        atexit.register(shutil.rmtree, _casa, True)
    return _casa


def entorno_aislado(base: dict[str, str] | None = None) -> dict[str, str]:
    """El entorno del subproceso: el del usuario sin claves de API ni variables de la sesión de Claude Code, con HOME
    en una carpeta vacía. Para autenticarse basta CLAUDE_CODE_OAUTH_TOKEN (sale de `claude setup-token`)."""
    env = {k: v for k, v in (os.environ if base is None else base).items() if k not in FUERA}
    env["HOME"] = _carpeta_vacia()
    env["DISABLE_AUTOUPDATER"] = "1"
    return env


def limite_agotado(r: subprocess.CompletedProcess) -> bool:
    if r.returncode == 0 and not LIMITE.search(r.stderr or ""):
        try:
            datos = json.loads(r.stdout)
        except (json.JSONDecodeError, TypeError):
            return False
        return bool(datos.get("is_error")) and bool(LIMITE.search(str(datos.get("result", ""))))
    return bool(LIMITE.search(f"{r.stdout}\n{r.stderr}"))


class ClaudeCode:
    """`claude -p` sin herramientas, sin MCP y en un turno: un redactor, no un agente con manos."""

    nombre = "claude-code"

    def __init__(self, modelo: str = "sonnet", ejecutable: str = "claude", timeout: float = 300):
        self.modelo, self.ejecutable, self.timeout = modelo, ejecutable, timeout
        self.ultimo_uso: dict = {}

    def generar(self, prompt: str, esquema: type[T]) -> T:
        r = run([self.ejecutable, "-p", "--model", self.modelo, "--max-turns", "1",
                 "--tools", "", "--output-format", "json",
                 "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
                 "--system-prompt", SISTEMA],
                input=prompt, capture_output=True, text=True, env=entorno_aislado(),
                cwd=_carpeta_vacia(), timeout=self.timeout)
        if limite_agotado(r):
            raise Aplazar()                          # lo recogen los reintentos
        try:
            datos = json.loads(r.stdout)
        except (json.JSONDecodeError, TypeError) as e:
            raise ErrorModelo(f"claude salió con {r.returncode} sin JSON: {(r.stderr or '')[:200]}") from e
        if datos.get("is_error") or r.returncode != 0:
            raise ErrorModelo(f"claude devolvió un error: {str(datos.get('result', ''))[:200]}")
        uso = datos.get("usage") or {}
        self.ultimo_uso = {
            "tokens_entrada": sum(int(uso.get(k) or 0) for k in
                                  ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            "tokens_salida": int(uso.get("output_tokens") or 0),
            "coste": float(datos.get("total_cost_usd") or 0.0),
            "estimado": True,          # con la suscripción, total_cost_usd es una estimación del cliente
        }
        return validar(esquema, json.loads(r.stdout)["result"])   # o SalidaInvalida


# ---- Ollama ----

class Ollama:
    """Un modelo local en Ollama: genera con el JSON Schema del esquema y embebe con /api/embed."""

    nombre = "ollama"

    def __init__(self, modelo: str = "qwen3:8b", modelo_embeddings: str = "bge-m3",
                 url: str = "http://localhost:11434", cliente: httpx.Client | None = None, timeout: float = 300):
        self.modelo, self.modelo_embeddings, self.url = modelo, modelo_embeddings, url.rstrip("/")
        self._cliente = cliente or httpx.Client(timeout=timeout)
        self.ultimo_uso: dict = {}

    def _post(self, ruta: str, cuerpo: dict) -> dict:
        try:
            r = self._cliente.post(f"{self.url}{ruta}", json=cuerpo)
        except httpx.HTTPError as e:
            raise ErrorModelo(f"Ollama no responde en {self.url}: ¿está en marcha (`ollama serve`)?") from e
        if r.status_code == 404:
            raise ErrorModelo(f"Ollama no tiene el modelo {cuerpo.get('model')}: `ollama pull {cuerpo.get('model')}`")
        r.raise_for_status()
        return r.json()

    def generar(self, prompt: str, esquema: type[T]) -> T:
        datos = self._post("/api/generate", {"model": self.modelo, "prompt": prompt, "stream": False,
                                             "format": esquema.model_json_schema()})
        self.ultimo_uso = {"tokens_entrada": int(datos.get("prompt_eval_count") or 0),
                           "tokens_salida": int(datos.get("eval_count") or 0), "coste": 0.0, "estimado": False}
        return validar(esquema, datos.get("response", ""))

    def embeber(self, texto: str) -> list[float]:
        return self._post("/api/embed", {"model": self.modelo_embeddings, "input": [texto]})["embeddings"][0]


# ---- Falso ----

class Falso:
    """Responde lo que se le diga, en orden, y apunta cada prompt. Embebe contando palabras: sin red ni tokens.

    Sin respuestas (`Falso()` a secas) hace de eco: devuelve el título y la URL de la pieza, y el enlace del libro si
    el prompt lo trae. Sirve para ver el sistema entero funcionando sin gastar nada.
    """

    nombre = "falso"

    def __init__(self, respuestas: Iterable[str | BaseModel | Exception] | None = None, dimensiones: int = 64):
        self.eco = respuestas is None
        self.respuestas = list(respuestas or [])
        self.prompts: list[str] = []
        self.embebidos: list[str] = []
        self.dimensiones = dimensiones
        self.ultimo_uso: dict = {}

    def generar(self, prompt: str, esquema: type[T]) -> T:
        self.prompts.append(prompt)
        if self.eco:
            return validar(esquema, json.dumps({"texto": _eco(prompt)}, ensure_ascii=False))
        if not self.respuestas:
            raise ErrorModelo("el proveedor falso no tiene más respuestas")
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        texto = r.model_dump_json() if isinstance(r, BaseModel) else r
        self.ultimo_uso = {"tokens_entrada": len(prompt.split()), "tokens_salida": len(texto.split()),
                           "coste": 0.0, "estimado": False}
        return validar(esquema, texto)

    def embeber(self, texto: str) -> list[float]:
        self.embebidos.append(texto)
        v = [0.0] * self.dimensiones
        for palabra in re.findall(r"\w+", texto.lower()):
            if len(palabra) > 3:
                v[hash_estable(palabra) % self.dimensiones] += 1.0
        return v


def _eco(prompt: str) -> str:
    pieza = re.search(r"La pieza: «(.*?)» \((\S+)\)", prompt)
    libro = re.search(r"menciona el libro «(.*?)» con este enlace, tal cual: (\S+)", prompt)
    texto = f"{pieza.group(1)}: lo cuento aquí {pieza.group(2)}" if pieza else "Texto de prueba."
    if libro:
        texto += f". Y si quieres ir más lejos, «{libro.group(1)}»: {libro.group(2)}"
    return texto


def hash_estable(palabra: str) -> int:
    """hash() cambia entre procesos; este no."""
    h = 0
    for c in palabra:
        h = (h * 31 + ord(c)) & 0xFFFFFFFF
    return h


# ---- medición ----

class Medido:
    """Envuelve un proveedor y apunta cada llamada en el estado: canal, intento, duración, tokens y coste.

    El atomizador le dice en qué canal está con `canal`; el intento lo cuenta solo (vuelve a 1 al cambiar de canal).
    """

    def __init__(self, proveedor: Proveedor, estado, reloj=time.monotonic):
        self.proveedor, self.estado, self.reloj = proveedor, estado, reloj
        self.nombre = getattr(proveedor, "nombre", type(proveedor).__name__)
        self._canal, self._intento = "", 0

    @property
    def canal(self) -> str:
        return self._canal

    @canal.setter
    def canal(self, valor: str) -> None:
        self._canal, self._intento = valor, 0

    def generar(self, prompt: str, esquema: type[T]) -> T:
        self._intento += 1
        inicio, error = self.reloj(), ""
        try:
            return self.proveedor.generar(prompt, esquema)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"[:300]
            raise
        finally:
            uso = getattr(self.proveedor, "ultimo_uso", {}) if not error or isinstance_salida(error) else {}
            self.estado.apuntar_llamada(proveedor=self.nombre, canal=self._canal, intento=self._intento,
                                        duracion_ms=round((self.reloj() - inicio) * 1000), error=error, **uso)


def isinstance_salida(error: str) -> bool:
    """Una SalidaInvalida sí gastó tokens: el modelo respondió, aunque mal."""
    return error.startswith("SalidaInvalida")
