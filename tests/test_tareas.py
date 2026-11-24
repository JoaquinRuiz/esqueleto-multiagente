from datetime import timedelta

import httpx
import pytest

from esqueleto import tareas as T


def test_el_cerrojo_no_deja_dos_a_la_vez(tmp_path):
    with T.cerrojo("diaria"):
        with pytest.raises(T.EnMarcha, match="ya hay una tarea diaria en marcha"):
            with T.cerrojo("diaria"):
                pass
    with T.cerrojo("diaria"):              # al salir, se suelta
        pass


def test_espera_a_que_haya_red_y_no_para_siempre():
    respuestas = iter([False, False, True])
    assert T.esperar_red(red=lambda: next(respuestas)) is True
    assert T.esperar_red(maximo=timedelta(seconds=30), red=lambda: False) is False


def test_lo_pasajero_se_reintenta_y_lo_demas_no():
    llamadas = []

    def falla_dos_veces():
        llamadas.append(1)
        if len(llamadas) < 3:
            raise httpx.ConnectError("sin red")
        return "bien"

    assert T.con_reintentos(falla_dos_veces) == "bien"
    with pytest.raises(PermissionError):
        T.con_reintentos(lambda: (_ for _ in ()).throw(PermissionError("401")))


def test_si_se_acaban_los_reintentos_es_error_pasajero():
    with pytest.raises(T.ErrorPasajero):
        T.con_reintentos(lambda: (_ for _ in ()).throw(TimeoutError("tope")))


def test_la_diaria_avisa_de_cada_fallo_y_sigue(monkeypatch, tmp_path):
    hechos = []

    def sin_red():
        raise httpx.ConnectError("sin red")

    def sin_permiso():
        raise PermissionError("401")

    def bien():
        hechos.append("bien")

    monkeypatch.setattr(T, "PASOS", [sin_red, sin_permiso, bien])
    T.diaria()
    assert hechos == ["bien"]
    log = (tmp_path / "errores.log").read_text(encoding="utf-8")
    assert "diaria sin_red: ConnectError" in log and "diaria sin_permiso: 401" in log
