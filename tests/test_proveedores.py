import json
import subprocess

import httpx
import pytest

from esqueleto import proveedores as P
from esqueleto.modelos import Borrador


def hecho(stdout="", stderr="", codigo=0):
    return subprocess.CompletedProcess([], codigo, stdout, stderr)


def respuesta_claude(result, **extra):
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": result,
                       "total_cost_usd": 0.0123, "usage": {"input_tokens": 10, "cache_read_input_tokens": 90,
                                                           "output_tokens": 20}, **extra})


def test_claude_code_va_aislado_sin_herramientas_y_con_el_prompt_por_stdin(monkeypatch):
    visto = {}

    def run(cmd, **kw):
        visto.update(cmd=cmd, **kw)
        return hecho(respuesta_claude('{"texto": "hola"}'))

    monkeypatch.setattr(P, "run", run)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "no-debe-pasar")
    monkeypatch.setenv("CLAUDECODE", "1")
    cc = P.ClaudeCode("sonnet")
    assert cc.generar("el prompt", Borrador).texto == "hola"
    cmd = visto["cmd"]
    assert cmd[:4] == ["claude", "-p", "--model", "sonnet"]
    assert cmd[cmd.index("--tools") + 1] == "" and "--strict-mcp-config" in cmd and "--max-turns" in cmd
    assert visto["input"] == "el prompt" and "el prompt" not in cmd
    env = visto["env"]
    assert "ANTHROPIC_API_KEY" not in env and "CLAUDECODE" not in env
    assert env["HOME"] == visto["cwd"] != str(__import__("pathlib").Path.home())
    assert cc.ultimo_uso == {"tokens_entrada": 100, "tokens_salida": 20, "coste": 0.0123, "estimado": True}


def test_claude_code_con_el_cupo_agotado_aplaza(monkeypatch):
    monkeypatch.setattr(P, "run", lambda cmd, **kw: hecho(
        json.dumps({"is_error": True, "result": "Claude AI usage limit reached|1764000000"}), codigo=1))
    with pytest.raises(P.Aplazar):
        P.ClaudeCode().generar("x", Borrador)


def test_lo_que_no_valida_es_salida_invalida(monkeypatch):
    monkeypatch.setattr(P, "run", lambda cmd, **kw: hecho(respuesta_claude("no es json")))
    with pytest.raises(P.SalidaInvalida):
        P.ClaudeCode().generar("x", Borrador)
    assert P.validar(Borrador, '```json\n{"texto": "dentro"}\n```').texto == "dentro"


def test_ollama_pide_el_esquema_y_embebe():
    pedidos = []

    def responder(request):
        cuerpo = json.loads(request.content)
        pedidos.append((request.url.path, cuerpo))
        if request.url.path == "/api/embed":
            return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})
        return httpx.Response(200, json={"response": '{"texto": "local"}', "prompt_eval_count": 7, "eval_count": 3})

    o = P.Ollama("qwen3:8b", cliente=httpx.Client(transport=httpx.MockTransport(responder)))
    assert o.generar("p", Borrador).texto == "local"
    assert o.embeber("t") == [0.1, 0.2]
    assert pedidos[0][1]["format"]["properties"]["texto"]["type"] == "string"
    assert pedidos[1][1] == {"model": "bge-m3", "input": ["t"]}


def test_ollama_parado_da_un_error_claro():
    def caido(request):
        raise httpx.ConnectError("no")

    o = P.Ollama(cliente=httpx.Client(transport=httpx.MockTransport(caido)))
    with pytest.raises(P.ErrorModelo, match="ollama serve"):
        o.generar("p", Borrador)


def test_medido_apunta_cada_llamada_con_su_canal_e_intento(estado):
    m = P.Medido(P.Falso(['{"texto": "a"}', "roto", '{"texto": "b"}']), estado)
    m.canal = "x"
    m.generar("p", Borrador)
    with pytest.raises(P.SalidaInvalida):
        m.generar("p", Borrador)
    m.canal = "linkedin"
    m.generar("p", Borrador)
    filas = estado.con.execute("SELECT canal, intento, error != '' FROM llamadas ORDER BY id").fetchall()
    assert [tuple(f) for f in filas] == [("x", 1, 0), ("x", 2, 1), ("linkedin", 1, 0)]
