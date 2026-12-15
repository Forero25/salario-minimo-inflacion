"""Pruebas de los métodos con datos sintéticos: no necesitan la base DuckDB ni descargas.

Cubren el control sintético, la inferencia por permutación del diseño entre ciudades, la extracción de texto
de los boletines cuando el párrafo del mes no aparece y la limpieza de los JSON de resultados.
"""
import json
import math

import numpy as np
import pandas as pd

from analisis import ciudades
from analisis.datos import limpio
from analisis.sintetico import ajustar, pesos_simplex
from analisis.texto import comparar_ene_abr, extraer, norm


def _meses(desde: int, hasta: int) -> list[int]:
    """Índices aaaamm consecutivos, como los que arma sintetico.matriz()."""
    out, a, m = [], desde // 100, desde % 100
    while a * 100 + m <= hasta:
        out.append(a * 100 + m)
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return out


def test_control_sintetico_recupera_los_pesos_y_la_brecha():
    """El tratado es 0,6·A + 0,4·B antes de 2026 y se separa 2 puntos desde enero de 2026."""
    rng = np.random.default_rng(1)
    t = _meses(202301, 202606)
    w = pd.DataFrame({p: rng.normal(5, 2, len(t)).cumsum() / 10 + 5 for p in ["A", "B", "C", "D"]}, index=t)
    post = np.array([x > 202512 for x in t])
    w["T"] = 0.6 * w.A + 0.4 * w.B + np.where(post, 2.0, 0.0)
    r = ajustar(w, "T")
    assert abs(r["pesos"]["A"] - 0.6) < 0.02 and abs(r["pesos"]["B"] - 0.4) < 0.02
    assert abs(sum(r["pesos"].values()) - 1) < 1e-9 and min(r["pesos"].values()) >= 0
    assert r["rmspe_pre"] < 0.01
    assert abs(r["brecha_media_post"] - 2.0) < 0.05


def test_control_sintetico_sin_efecto_no_inventa_brecha():
    rng = np.random.default_rng(2)
    t = _meses(202301, 202606)
    w = pd.DataFrame({p: rng.normal(5, 2, len(t)).cumsum() / 10 + 5 for p in ["A", "B", "C"]}, index=t)
    w["T"] = 0.5 * w.A + 0.5 * w.C
    r = ajustar(w, "T")
    assert abs(r["brecha_media_post"]) < 0.05


def test_pesos_simplex_cumple_las_condiciones_de_optimalidad():
    """Condiciones de Karush-Kuhn-Tucker: el gradiente es igual en todos los donantes con peso y no menor en los demás;
    así se sabe que es el mínimo exacto y no un punto cercano."""
    rng = np.random.default_rng(3)
    X = rng.normal(5, 1, (36, 8))
    y = 0.7 * X[:, 0] + 0.3 * X[:, 3] + rng.normal(0, 0.3, 36)
    a = pesos_simplex(X, y)
    assert min(a) >= 0 and abs(a.sum() - 1) < 1e-12
    g = -2 * X.T @ (y - X @ a)
    activos = a > 0
    assert 1 < activos.sum() < len(a)
    lam = g[activos].mean()
    assert np.allclose(g[activos], lam, atol=1e-8 * np.abs(g).max())
    assert (g[~activos] >= lam - 1e-8 * np.abs(g).max()).all()


def test_control_sintetico_fuera_del_rango_es_estable():
    """Un placebo muy por encima de todos los donantes (como Turquía) da la misma brecha aunque cambie el orden
    de los donantes o haya ruido de redondeo de 1e-15, y su ajuste no es peor que el de SLSQP."""
    from scipy.optimize import minimize
    rng = np.random.default_rng(7)
    t = _meses(202101, 202610)
    base = pd.DataFrame(rng.normal(0, 1, (len(t), 25)).cumsum(0) / 3 + rng.uniform(1, 12, 25),
                        index=t, columns=[f"d{i}" for i in range(25)])
    base["T"] = 60 + rng.normal(0, 1, len(t)).cumsum() * 3
    ref = ajustar(base, "T")
    for k in range(10):
        w = base.copy()
        w.iloc[:, :25] = w.iloc[:, :25] * (1 + rng.normal(0, 1e-15, (len(t), 25)))
        w = w[list(rng.permutation(w.columns))]
        r = ajustar(w, "T")
        assert abs(r["brecha_media_post"] - ref["brecha_media_post"]) < 1e-9
    pre = base.loc[202301:202512]
    X, y = pre.drop(columns="T").to_numpy(), pre["T"].to_numpy()
    n = X.shape[1]
    s = minimize(lambda a: ((y - X @ a) ** 2).mean(), np.ones(n) / n, bounds=[(0, 1)] * n,
                 constraints={"type": "eq", "fun": lambda a: a.sum() - 1}, method="SLSQP", options={"maxiter": 500, "ftol": 1e-12})
    viejo = np.clip(s.x, 0, None) / np.clip(s.x, 0, None).sum()   # como lo normalizaba la versión anterior
    assert ref["rmspe_pre"] ** 2 <= ((y - X @ viejo) ** 2).mean()


def _panel(beta: float, semilla: int) -> pd.DataFrame:
    rng = np.random.default_rng(semilla)
    ciu = [f"c{i}" for i in range(24)]
    expo = dict(zip(ciu, rng.uniform(0.1, 0.45, 24)))
    filas = []
    for a, real in zip(range(2017, 2027), [1, 0.5, 2.8, 2.2, 1.9, 4.4, 2.9, 2.8, 4.3, 17.9]):
        choque = rng.normal(0, 1)
        for c in ciu:
            filas.append({"ciudad": c, "anio": a, "real": real, "en_minimo": expo[c],
                          "var_t1": 1 + choque + 0.3 * expo[c] + beta * real * expo[c] + rng.normal(0, 0.25)})
    return pd.DataFrame(filas)


def test_permutacion_coincide_con_la_regresion_y_separa_efecto_de_ruido():
    con = ciudades.inferencia_aleatoria(_panel(0.2, 0), reps=300)
    sin = ciudades.inferencia_aleatoria(_panel(0.0, 0), reps=300)
    assert con["p_dos_colas"] < 0.05
    assert sin["p_dos_colas"] > 0.05
    assert con["reps"] == 300


def test_sin_cada_ciudad_acota_el_estimado_principal():
    p = _panel(0.2, 4)
    r = ciudades.sin_cada_ciudad(p)
    b = ciudades.estimar(p)["beta"]
    assert r["min"] <= b <= r["max"]


def test_extraer_no_toma_el_parrafo_del_ano_corrido():
    """Si el boletín solo trae el párrafo frente a diciembre del año anterior (año corrido), en marzo no se extrae nada."""
    t = ("En lo corrido del año, en comparación con diciembre de 2025, la variación de las subclases que más aportaron "
         "al índice total fueron: arriendo (9,99%). Fin.")
    assert extraer(t, 2026, 3) == []


def test_extraer_en_enero_compara_con_diciembre_del_ano_anterior():
    t = ("En enero de 2026 en comparación con diciembre de 2025, la variación de las subclases que más aportaron al "
         "índice total fueron: arriendo (0,70%) y electricidad (-1,20%). Fin.")
    assert extraer(t, 2026, 1) == [("arriendo", 0.70), ("electricidad", -1.20)]


def test_norm_quita_tildes_signos_y_espacios():
    assert norm("  Educación   preescolar (básica) ") == "educacion preescolar basica"


def test_limpio_deja_json_valido():
    o = limpio({"a": np.int64(3), "b": np.float64(1.234567), "c": float("nan"), "d": np.bool_(True),
                "e": [np.float32(math.inf)], 7: pd.Timestamp("2026-01-31")})
    assert o == {"a": 3, "b": 1.2346, "c": None, "d": True, "e": [None], "7": "2026-01-31T00:00:00"}
    json.dumps(o, allow_nan=False)


def test_ene_abr_no_mezcla_el_anio_siguiente_con_los_previos():
    """Con el boletín de enero de 2027 en el corpus, el grupo 2019-2025 sigue siendo solo 2019-2025."""
    filas = [(a, m, 0.1) for a in range(2019, 2026) for m in range(1, 13)]
    filas += [(2026, m, 0.3) for m in range(1, 13)] + [(2027, 1, 0.9)]
    por_mes = pd.DataFrame(filas, columns=["anio", "mes", "pct_trabajo"])
    c = comparar_ene_abr(por_mes)
    assert set(c) == {"2026", "2019_2025"} and math.isclose(c["2026"], 0.3) and math.isclose(c["2019_2025"], 0.1)
