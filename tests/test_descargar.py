"""Pruebas de ingesta/descargar.py sin red: las respuestas del DANE, el BIS y Wikipedia se simulan."""
import io
import json
import time
import urllib.error

import pytest

from ingesta import descargar, preparar


@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch, tmp_path):
    monkeypatch.setattr(descargar.time, "sleep", lambda s: None)
    monkeypatch.setattr(descargar, "RAW", tmp_path)


class _Respuesta(io.BytesIO):
    def __init__(self, cuerpo: bytes, status: int = 200):
        super().__init__(cuerpo)
        self.status = status


def _urlopen(respuestas, llamadas):
    def abrir(req, timeout=None):
        llamadas.append(req.full_url)
        r = respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    return abrir


def _error_http(codigo):
    return urllib.error.HTTPError("https://x", codigo, "error", {}, None)


def test_bajar_rechaza_la_pagina_html_que_el_dane_entrega_con_estado_200(monkeypatch):
    llamadas = []
    monkeypatch.setattr(descargar.urllib.request, "urlopen", _urlopen([_Respuesta(b"<!DOCTYPE html><html>no existe")], llamadas))
    assert descargar.bajar("https://x/a.xlsx") is None and len(llamadas) == 1


def test_bajar_no_reintenta_un_404_pero_si_un_error_del_servidor(monkeypatch):
    llamadas = []
    monkeypatch.setattr(descargar.urllib.request, "urlopen", _urlopen([_error_http(404)], llamadas))
    assert descargar.bajar("https://x/a.xlsx") is None and len(llamadas) == 1
    llamadas = []
    monkeypatch.setattr(descargar.urllib.request, "urlopen",
                        _urlopen([_error_http(503), _error_http(503), _Respuesta(b"PK\x03\x04xlsx")], llamadas))
    assert descargar.bajar("https://x/a.xlsx") == b"PK\x03\x04xlsx" and len(llamadas) == 3


def test_ultimo_publicado_pasa_de_enero_a_diciembre_del_anio_anterior(monkeypatch):
    monkeypatch.setattr(descargar.time, "gmtime", lambda: time.strptime("2027-01-08", "%Y-%m-%d"))
    pedidas = []

    def pedir(url):
        pedidas.append(url)
        return (b"xlsx", "") if "nov2026" in url else (None, "HTTP 404")   # diciembre todavía no está publicado
    monkeypatch.setattr(descargar, "pedir", pedir)
    assert descargar.ultimo_publicado() == (2026, 11)
    assert pedidas[0].endswith("/dic2026/anex-IPC-Indices-dic2026.xlsx")


def test_ultimo_publicado_se_detiene_si_no_hay_anexos_en_cuatro_meses(monkeypatch):
    monkeypatch.setattr(descargar.time, "gmtime", lambda: time.strptime("2026-03-02", "%Y-%m-%d"))
    pedidas = []
    monkeypatch.setattr(descargar, "pedir", lambda url: pedidas.append(url) or (None, "HTTP 404"))
    with pytest.raises(SystemExit, match=r"no encontré anexos recientes del IPC \(feb2026: HTTP 404; .*nov2025: HTTP 404\)"):
        descargar.ultimo_publicado()
    assert len(pedidas) == 4


@pytest.mark.parametrize("motivo", ["TimeoutError: The read operation timed out", "HTTP 503", "URLError: <urlopen error [Errno -3]>"])
def test_ultimo_publicado_no_prueba_meses_viejos_si_el_dane_no_responde(monkeypatch, motivo):
    # Un 404 es «ese mes no está todavía»; un tiempo de espera o un 5xx es el servidor, y ahí se para con el motivo.
    monkeypatch.setattr(descargar.time, "gmtime", lambda: time.strptime("2026-12-28", "%Y-%m-%d"))
    pedidas = []
    monkeypatch.setattr(descargar, "pedir", lambda url: pedidas.append(url) or (None, motivo))
    with pytest.raises(SystemExit, match="el DANE no respondió") as e:
        descargar.ultimo_publicado()
    assert motivo in str(e.value) and "nov2026" in str(e.value)
    assert len(pedidas) == 1


def test_ultimo_publicado_sigue_buscando_si_el_dane_devuelve_su_pagina_html(monkeypatch):
    monkeypatch.setattr(descargar.time, "gmtime", lambda: time.strptime("2026-12-28", "%Y-%m-%d"))
    respuestas = iter([(None, "página HTML en vez de datos"), (b"xlsx", "")])
    monkeypatch.setattr(descargar, "pedir", lambda url: next(respuestas))
    assert descargar.ultimo_publicado() == (2026, 10)


def test_subclases_prueba_las_rutas_alternativas_y_usa_el_mes_actual_solo_este_anio(monkeypatch, tmp_path):
    pedidas = []

    def bajar(url):
        pedidas.append(url)
        # 2019 solo existe con la ruta vieja de dos dígitos; 2020 no está publicado
        return b"xlsx2019" if url.endswith("/investigaciones/ipc/dic19/subclases-ingresos-total-dic19.xlsx") else None
    monkeypatch.setattr(descargar, "bajar", bajar)
    descargar.subclases(2020, 3)
    assert (tmp_path / "subclases_2019.xlsx").read_bytes() == b"xlsx2019"
    assert not (tmp_path / "subclases_2020.xlsx").exists()
    assert all("dic" in u for u in pedidas if "2019" in u or "dic19" in u)
    assert [u for u in pedidas if "mar2020" in u or "mar20/" in u], "2020 debe pedir el anexo de marzo"
    assert not any("dic2020" in u or "dic20/" in u for u in pedidas)


def test_bis_une_los_paises_con_un_solo_encabezado_y_preparar_lo_lee(monkeypatch, tmp_path):
    cab = "FREQ,REF_AREA,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE"
    csv = {"CO": f"{cab}\r\nM,CO,771,2025-01,5.2\r\nM,CO,771,2025-02,5.3\r\n", "PE": f"{cab}\nM,PE,771,2025-01,2.1\n"}
    monkeypatch.setattr(descargar, "PAISES_BIS", ["CO", "CL", "PE"])
    monkeypatch.setattr(descargar, "pedir", lambda url: next(((v.encode(), "") for k, v in csv.items() if f"M.{k}.771" in url), (None, "HTTP 404")))
    descargar.bis()
    lineas = (tmp_path / "bis_ipc.csv").read_text(encoding="utf-8").splitlines()
    assert lineas.count(cab) == 1 and len(lineas) == 4
    monkeypatch.setattr(preparar, "RAW", tmp_path)
    b = preparar.bis()
    assert sorted(b["pais"].unique()) == ["CO", "PE"] and len(b) == 3


def test_bis_y_wikipedia_se_detienen_con_mensaje_si_la_fuente_no_responde(monkeypatch):
    monkeypatch.setattr(descargar, "bajar", lambda url: None)
    monkeypatch.setattr(descargar, "pedir", lambda url: (None, "HTTP 503"))
    with pytest.raises(SystemExit, match="BIS"):
        descargar.bis()
    with pytest.raises(SystemExit, match="Wikipedia"):
        descargar.wikipedia()


def test_wikipedia_guarda_el_texto_de_la_pagina(monkeypatch, tmp_path):
    cuerpo = json.dumps({"parse": {"wikitext": "== Tabla por año =="}}).encode()
    monkeypatch.setattr(descargar, "bajar", lambda url: cuerpo if "Salario+m%C3%ADnimo+en+Colombia" in url else None)
    descargar.wikipedia()
    assert json.loads((tmp_path / "wiki_salario_minimo.json").read_bytes())["parse"]["wikitext"] == "== Tabla por año =="


def test_pedir_dice_por_que_fallo(monkeypatch):
    casos = [([_error_http(404)], "HTTP 404"), ([_error_http(503)] * 3, "HTTP 503"),
             ([TimeoutError("timed out")] * 3, "TimeoutError: timed out"),
             ([_Respuesta(b"<html>mantenimiento</html>")], "página HTML")]
    for respuestas, motivo in casos:
        monkeypatch.setattr(descargar.urllib.request, "urlopen", _urlopen(list(respuestas), []))
        contenido, dicho = descargar.pedir("https://x/a.csv")
        assert contenido is None and motivo in dicho


def test_bis_sin_ningun_pais_resume_los_motivos(monkeypatch, capsys):
    monkeypatch.setattr(descargar, "PAISES_BIS", ["CO", "CL", "PE"])
    motivos = {"CO": "HTTP 404", "CL": "HTTP 404", "PE": "TimeoutError: timed out"}
    monkeypatch.setattr(descargar, "pedir", lambda url: (None, next(m for k, m in motivos.items() if f"M.{k}.771" in url)))
    with pytest.raises(SystemExit, match=r"HTTP 404: 2 países; TimeoutError: timed out: 1 país"):
        descargar.bis()
    assert "falta BIS CO (HTTP 404)" in capsys.readouterr().out


def test_bis_caido_usa_la_copia_del_release_y_lo_dice(monkeypatch, tmp_path, capsys):
    copia = "FREQ,REF_AREA,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE\nM,CO,771,2025-01,5.2\n"
    (tmp_path / "bis_ipc_respaldo.csv").write_text(copia, encoding="utf-8")
    monkeypatch.setattr(descargar, "PAISES_BIS", ["CO", "PE"])
    monkeypatch.setattr(descargar, "pedir", lambda url: (None, "HTTP 503"))
    descargar.bis()
    assert (tmp_path / "bis_ipc.csv").read_text(encoding="utf-8") == copia
    assert "respaldo" in (tmp_path / "bis_origen.txt").read_text(encoding="utf-8")
    assert "HTTP 503: 2 países" in (tmp_path / "bis_origen.txt").read_text(encoding="utf-8")
    assert "AVISO" in capsys.readouterr().out


def test_bis_en_vivo_ignora_la_copia_y_anota_el_origen(monkeypatch, tmp_path):
    (tmp_path / "bis_ipc_respaldo.csv").write_text("vieja\n", encoding="utf-8")
    cab = "FREQ,REF_AREA,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE"
    monkeypatch.setattr(descargar, "PAISES_BIS", ["CO", "PE"])
    monkeypatch.setattr(descargar, "pedir", lambda url: (f"{cab}\nM,CO,771,2025-01,5.2\n".encode(), "") if "M.CO." in url else (None, "HTTP 404"))
    descargar.bis()
    assert "vieja" not in (tmp_path / "bis_ipc.csv").read_text(encoding="utf-8")
    assert (tmp_path / "bis_origen.txt").read_text(encoding="utf-8") == "BIS en vivo (1 de 2 países)\n"
