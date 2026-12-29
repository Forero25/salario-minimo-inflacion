"""Pruebas del modelo de TEORIA.md: las proposiciones se comprueban simulando la economía del modelo, sin usar sus fórmulas
cerradas para generar los datos, y las cifras del documento se comparan con resultados/teoria.json."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from analisis import ciudades, teoria

RAIZ = Path(__file__).resolve().parents[1]
OMEGA, LAMBDA, RHO = 0.4, 0.6, 0.8


def economia(kappa=lambda e: 0.7 + 0 * e, indexa=True, h=None, comun_2026=0.0) -> pd.DataFrame:
    """Simula precios mes a mes desde los costos de cada ciudad. h=None: todo el ajuste ocurre en enero."""
    rng = np.random.default_rng(0)
    e = rng.uniform(0.1, 0.45, 20)
    g, pasada = rng.uniform(4, 23, 10), rng.uniform(2, 13, 10)
    filas = []
    for i in range(20):
        for t in range(10):
            nomina_min = kappa(e[i]) * e[i]
            costo = LAMBDA * (nomina_min * g[t] + (1 - nomina_min) * pasada[t] * indexa) + (1 - LAMBDA) * 3.0
            meta, precio, serie = RHO * costo, 0.0, []
            for _ in range(12):
                paso = meta - precio if h is None else h * (meta - precio)
                precio += paso
                serie.append(paso)
            otros = 2.0 + 0.1 * t + (comun_2026 if t == 9 else 0)
            filas.append({"ciudad": f"c{i}", "anio": 2017 + t, "en_minimo": e[i], "aumento_sm": g[t], "inflacion_previa": pasada[t],
                          "real": g[t] - pasada[t], "var_t1": otros + OMEGA * sum(serie[:3]), "var_t3": otros + OMEGA * sum(serie[6:9])})
    return pd.DataFrame(filas)


def test_p1_la_regresion_recupera_el_producto_de_parametros():
    assert ciudades.estimar(economia())["beta"] == pytest.approx(OMEGA * RHO * LAMBDA * 0.7, abs=1e-8)


def test_lema1_kappa_creciente_y_decreciente():
    p = economia(kappa=lambda e: 0.4 + e)
    e = p.groupby("ciudad").en_minimo.first()
    b = ciudades.estimar(p)["beta"]
    assert b == pytest.approx(OMEGA * RHO * LAMBDA * teoria.estimando(e, 0.4 + e), abs=1e-8)
    assert b >= OMEGA * RHO * LAMBDA * (0.4 + e.min())
    # todos los efectos son positivos y aun así la regresión da negativo
    assert ciudades.estimar(economia(kappa=lambda e: 0.05 / e**2))["beta"] < 0
    assert teoria.estimando([0.2, 0.4], [1, 0.4]) == pytest.approx(-0.2)


def test_p2_indexacion():
    con, sin = teoria.indexacion(economia()), teoria.indexacion(economia(indexa=False))
    beta = OMEGA * RHO * LAMBDA * 0.7
    assert con["beta_pasada"] == pytest.approx(0, abs=1e-8)
    assert con["nominal_predicho"] == pytest.approx(con["nominal_estimado"], abs=1e-8)
    assert sin["beta_pasada"] == pytest.approx(beta, abs=1e-8)


@pytest.mark.parametrize("h", [0.05, 0.2, 0.5])
def test_p3_razon_entre_trimestres(h):
    p = economia(h=h)
    razon = ciudades.estimar(p, "var_t3")["beta"] / ciudades.estimar(p)["beta"]
    assert razon == pytest.approx(teoria.razon_t3_t1(h), abs=1e-8)


def test_p5_un_efecto_comun_no_cambia_beta():
    assert ciudades.estimar(economia(comun_2026=5.0))["beta"] == pytest.approx(ciudades.estimar(economia())["beta"], abs=1e-8)


def test_cifras_del_documento():
    """Si una corrida mueve una cifra, TEORIA.md tiene que decir lo mismo."""
    doc = " ".join((RAIZ / "TEORIA.md").read_text(encoding="utf-8").split())
    r = json.loads((RAIZ / "resultados" / "teoria.json").read_text(encoding="utf-8"))
    i, pe, d = r["indexacion"], r["persistencia"], r["disenos"]
    def n(x, k):
        return f"{x:.{k}f}".replace(".", ",").replace("-", "−")
    esperado = {h["h"]: h["beta"] for h in pe["esperado_t3"]}
    frases = [
        f"es {n(i['beta_pasada'], 3)} (error estándar {n(i['ee'], 3)}, p = {n(i['p'], 2)})", f"La razón es {n(i['razon'], 3)}",
        f"predice {n(i['nominal_predicho'], 3)} para la regresión con aumento nominal, y la estimada es {n(i['nominal_estimado'], 3)}",
        f"(p = {n(i['p_sin_indexacion'], 3)})", f"h = 0,10 el modelo espera {n(esperado[0.1], 3)}", f"h = 0,20, {n(esperado[0.2], 3)}",
        f"placebo ({n(pe['ee_t3'], 3)})", f"h ≈ {n(pe['h_minima'], 2)} al mes",
        f"ω = {n(d['omega'], 3)} y el valor esperado es {n(d['traspaso_implicito'], 2)} ({n(d['traspaso_bajo'], 2)} a {n(d['traspaso_alto'], 2)}",
        *[f"{n(d[k]['beta'], 2)}, con intervalo de {n(d[k]['ic_bajo'], 2)} a {n(d[k]['ic_alto'], 2)}" for k in ["todas", "nucleo"]],
    ]
    assert [f for f in frases if f not in doc] == []
    assert d["todas"]["contiene"] and not d["nucleo"]["contiene"]
