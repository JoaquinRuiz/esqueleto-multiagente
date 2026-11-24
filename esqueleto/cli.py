"""La línea de comandos: monta los siete agentes sobre el estado y los mueve paso a paso.

    uv run esqueleto todo            # ingerir, mapear y atomizar
    uv run esqueleto cola            # lo pendiente
    uv run esqueleto editar 3 "texto nuevo"   # sobre todo para lo que llega «necesita mano»
    uv run esqueleto aprobar 3       # copia el texto (o abre la PR) y lo marca aprobado
    uv run esqueleto publicado 3 https://x.com/yo/status/1   # apunta dónde lo publicaste
    uv run esqueleto deshacer 3
    uv run esqueleto informe
    uv run esqueleto diaria          # lo que lanzarías cada mañana con launchd o cron
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from esqueleto import cola, config, enlaces, mapa, tareas
from esqueleto.agente import paso
from esqueleto.analitica import informe
from esqueleto.atomizador import Atomizador
from esqueleto.estado import Estado
from esqueleto.guardian import REGLAS, revisar
from esqueleto.ingesta import FuenteCarpeta, ingerir
from esqueleto.mapa import Mapa
from esqueleto.proveedores import ClaudeCode, Falso, Medido, Ollama

BASE = Path("data/esqueleto.db")


def proveedor(cfg: dict):
    p = cfg.get("proveedor", {})
    nombre = p.get("nombre", "falso")
    if nombre == "claude-code":
        if not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
            raise SystemExit("Falta CLAUDE_CODE_OAUTH_TOKEN en .env (sale de `claude setup-token`).")
        return ClaudeCode(p.get("modelo", "sonnet"))
    if nombre == "ollama":
        return Ollama(p.get("modelo", "qwen3:8b"), url=os.environ.get("OLLAMA_URL", "http://localhost:11434"))
    if nombre == "falso":
        return Falso()
    raise SystemExit(f"Proveedor desconocido: {nombre!r} (claude-code, ollama o falso)")


def montar(cfg: dict) -> Estado:
    estado = Estado(BASE, cadena={"atomizador": "mapa"})
    enlaces.cargar(config.libros(cfg), cfg.get("enlaces", {}))
    m = cfg.get("mapa", {})
    emb = Ollama(modelo_embeddings=m.get("modelo", "bge-m3"), url=os.environ.get("OLLAMA_URL", "http://localhost:11434")) \
        if m.get("embeddings", "falso") == "ollama" else Falso()
    mapa.usar(emb, m.get("umbral"), estado)
    cola.usar(estado)
    cola.REPO_GITHUB = cfg.get("cola", {}).get("repo_github", "")
    cola.MAXIMO_PAQUETES = cfg.get("cola", {}).get("maximo_paquetes", cola.MAXIMO_PAQUETES)
    return estado


def fuentes(cfg: dict) -> list[FuenteCarpeta]:
    i = cfg.get("ingesta", {})
    return [FuenteCarpeta(c, base_url=i.get("base_url", "https://example.com/")) for c in i.get("carpetas", [])]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="esqueleto", description="Un sistema multiagente sobre una SQLite.")
    sub = ap.add_subparsers(dest="orden", required=True)
    for orden in ("ingerir", "mapear", "atomizar", "todo", "cola", "informe", "diaria"):
        sub.add_parser(orden)
    for orden in ("aprobar", "descartar", "deshacer"):
        sub.add_parser(orden).add_argument("id", type=int)
    for orden, extra in (("publicado", "url"), ("editar", "texto")):
        s = sub.add_parser(orden)
        s.add_argument("id", type=int)
        s.add_argument(extra)
    a = ap.parse_args(argv)

    config.cargar_env()
    cfg = config.cargar()
    estado = montar(cfg)
    libros = list(enlaces.LIBROS.values())
    canales = cfg.get("atomizador", {}).get("canales")

    def hacer_ingerir():
        print(f"Ingesta: {ingerir(fuentes(cfg), estado)} piezas nuevas o cambiadas")

    def hacer_mapear():
        paso(Mapa(libros), estado)
        if mapa.UMBRAL is None:
            print("Mapa: sin umbral calibrado ([mapa] umbral); no propone nada")

    def hacer_atomizar():
        antes = len(estado.borradores())
        paso(Atomizador(estado, Medido(proveedor(cfg), estado), canales), estado)
        print(f"Atomizador: {len(estado.borradores()) - antes} borradores nuevos; en la cola, "
              f"{len(estado.paquetes('pendiente'))} paquetes pendientes y {len(estado.paquetes('espera'))} en espera")

    try:
        if a.orden == "ingerir":
            hacer_ingerir()
        elif a.orden == "mapear":
            hacer_mapear()
        elif a.orden == "atomizar":
            hacer_atomizar()
        elif a.orden == "todo":
            hacer_ingerir()
            hacer_mapear()
            hacer_atomizar()
        elif a.orden == "cola":
            for b in estado.borradores("pendiente"):
                v = revisar(b, REGLAS)
                marca = f" · {b.marca}" if b.marca else ""
                print(f"#{b.id} {b.canal} · {b.pieza} · libro: {b.libro or 'ninguno'} · guardián: {v.estado}{marca}")
                for m in v.motivos:
                    print(f"    {m}")
                print(f"    {b.texto}\n")
            if (n := len(estado.paquetes("espera"))):
                print(f"Y {n} paquetes en espera: entran cuando termines con uno de los pendientes.")
        elif a.orden == "editar":
            v = cola.editar(estado.borrador(a.id), a.texto)
            print(f"#{a.id} editado · guardián: {v.estado}")
            for m in v.motivos:
                print(f"    {m}")
        elif a.orden == "aprobar":
            cola.aprobar(estado.borrador(a.id))
            print(f"#{a.id} aprobado")
        elif a.orden == "descartar":
            cola.descartar(estado.borrador(a.id))
            print(f"#{a.id} descartado")
        elif a.orden == "publicado":
            cola.publicado(estado.borrador(a.id), a.url)
            print(f"#{a.id} aprobado y publicado en {a.url}")
        elif a.orden == "deshacer":
            print(f"#{a.id} vuelve a {cola.deshacer(estado.borrador(a.id))}")
        elif a.orden == "informe":
            print(informe(estado).linea())
        elif a.orden == "diaria":
            tareas.PASOS[:] = [hacer_ingerir, hacer_mapear, hacer_atomizar]
            tareas.diaria()
    except (cola.NoSePuedeAprobar, cola.ErrorCola, tareas.EnMarcha, KeyError) as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        if isinstance(e, tareas.EnMarcha):
            return                                  # otra igual en marcha: no es un error
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
