"""Pruebas del diseño por exposición entre productos (analisis/productos.py) con datos sintéticos, sin DuckDB."""
import numpy as np
import pandas as pd
import pytest

from analisis.productos import estimar, preparar

ANIOS = range(2019, 2027)


def _panel(beta, semilla=0, subclases=120, ruido=1.0):
    """var_t1 = efecto de la subclase + efecto del año + beta · aumento real · exposición + ruido.

    La exposición (en_minimo) es fija por subclase, como en los datos: sale del sector que la produce.
    """
    rng = np.random.default_rng(semilla)
    aumento = {a: rng.uniform(4, 13) for a in ANIOS}
    infl = {a - 1: rng.uniform(2, 11) for a in ANIOS}
    efecto_anio = {a: rng.normal(0, 1) for a in ANIOS}
    filas = []
    for i in range(subclases):
        cod = f"{rng.integers(3, 13):02d}{i:06d}"
        expo, pond, fe = rng.uniform(0.05, 0.6), rng.uniform(0.01, 2), rng.normal(0, 2)
        for a in ANIOS:
            real = aumento[a] - infl[a - 1]
            filas.append({"codigo": cod, "anio": a, "ponderacion": pond, "en_minimo": expo, "hasta_15": min(1, expo * 1.4),
                          "aumento_sm": aumento[a], "marca": None,
                          "var_t1": fe + efecto_anio[a] + beta * real * expo + rng.normal(0, ruido)})
    return pd.DataFrame(filas), infl


def test_preparar_resta_la_inflacion_del_diciembre_anterior():
    p = pd.DataFrame({"codigo": ["03110100", "03110100"], "anio": [2025, 2026], "aumento_sm": [9.54, 9.53], "marca": [None, None]})
    out = preparar(p, {2024: 5.20, 2025: 5.10})
    assert out.real.tolist() == pytest.approx([9.54 - 5.20, 9.53 - 5.10])
    assert "real" not in p.columns  # no modifica la tabla que recibe


def test_preparar_marca_el_nucleo():
    p = pd.DataFrame({
        "codigo": ["01110100", "02110100", "04440100", "05620100", "07371000"],
        "anio": [2026] * 5, "aumento_sm": [9.5] * 5,
        "marca": [None, None, "regulado", None, "indexado"],
    })
    out = preparar(p, {2025: 5.0})
    # alimentos (01) y bebidas alcohólicas y tabaco (02) quedan fuera; también lo que tiene marca
    assert out.nucleo.tolist() == [False, False, False, True, False]


def test_preparar_sin_inflacion_previa_deja_vacio():
    out = preparar(pd.DataFrame({"codigo": ["03110100"], "anio": [2030], "aumento_sm": [8.0], "marca": [None]}), {2025: 5.0})
    assert out.real.isna().all()


@pytest.mark.parametrize("pesos", [True, False])
def test_estimar_recupera_beta(pesos):
    p, infl = _panel(beta=0.4)
    r = estimar(preparar(p, infl), pesos=pesos)
    assert abs(r["beta"] - 0.4) < 3 * r["ee"]
    assert r["ic_bajo"] < 0.4 < r["ic_alto"]
    assert r["p"] < 0.01
    assert r["subclases"] == 120 and r["n"] == 120 * len(ANIOS)


def test_estimar_sin_efecto_no_lo_inventa():
    rechazos = 0
    for s in range(20):
        p, infl = _panel(beta=0.0, semilla=s)
        rechazos += estimar(preparar(p, infl))["p"] < 0.05
    assert rechazos <= 3  # con 20 paneles nulos se espera cerca de 1 falso positivo


def test_estimar_ignora_los_efectos_fijos_y_descarta_los_vacios():
    """Un nivel distinto por subclase o por año no debe colarse en beta, y las filas sin y se descartan."""
    p, infl = _panel(beta=0.0, ruido=0.01)
    p["var_t1"] += np.where(p.en_minimo > 0.3, 50, 0) + (p.anio - 2019) * 3  # niveles, no interacción
    p.loc[p.index[:5], "var_t1"] = np.nan
    r = estimar(preparar(p, infl))
    assert abs(r["beta"]) < 0.01
    assert r["n"] == 120 * len(ANIOS) - 5


def test_estimar_con_otra_exposicion_y_otra_variable():
    p, infl = _panel(beta=0.4)
    p["var_t3"] = p["var_t1"]
    d = preparar(p, infl)
    r_t3 = estimar(d, "var_t3")
    assert r_t3["beta"] == pytest.approx(estimar(d)["beta"])
    # hasta_15 = 1,4 · en_minimo (sin tope en estos datos): el beta se escala por 1/1,4
    assert (d.hasta_15 < 1).all()
    assert estimar(d, e="hasta_15")["beta"] == pytest.approx(estimar(d)["beta"] / 1.4, rel=1e-6)
