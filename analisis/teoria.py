"""Predicciones del modelo de TEORIA.md frente a los datos.

El modelo es el más pequeño que produce la regresión del proyecto: precios que trasladan costos, salario mínimo que pesa
más donde hay más trabajadores en el mínimo, y los demás salarios indexados a la inflación pasada. Aquí se calcula lo que
implica y se compara con lo estimado; ningún parámetro se ajusta para que coincida.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from . import ciudades, productos

FE = " + C(ciudad) + C(anio)"
FRECUENCIAS = [0.05, 0.10, 0.20, 0.30, 0.50]


def estimando(e, k) -> float:
    """Lema 1: pendiente que recupera la regresión cuando el efecto por unidad de exposición, k, cambia entre unidades."""
    e, k = np.asarray(e, float), np.asarray(k, float)
    d = e - e.mean()
    return float((d * k * e).sum() / (d * d).sum())


def razon_t3_t1(h):
    """Proposición 3: efecto de julio a septiembre como proporción del de enero a marzo si cada mes ajusta una fracción h de los precios."""
    return (1 - h) ** 6


def _ajuste(d: pd.DataFrame, formula: str):
    return smf.ols(formula + FE, d).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d["ciudad"])[0]})


def indexacion(p: pd.DataFrame) -> dict:
    """Proposición 2. Si los demás salarios se indexan, la inflación pasada × exposición no aporta nada y el beta del aumento
    nominal es el del real multiplicado por una razón que depende solo de los regresores."""
    d = p.dropna(subset=["var_t1"]).copy()
    d["x_real"], d["x_pasada"], d["x_nominal"] = (d[c] * d.en_minimo for c in ["real", "inflacion_previa", "aumento_sm"])
    m = _ajuste(d, "var_t1 ~ x_real + x_pasada")
    ic = m.conf_int().loc["x_pasada"]
    razon = _ajuste(d, "x_real ~ x_nominal").params["x_nominal"]
    igual = m.t_test("x_real - x_pasada = 0")
    beta = _ajuste(d, "var_t1 ~ x_real").params["x_real"]
    return {"beta_pasada": m.params["x_pasada"], "ee": m.bse["x_pasada"], "p": m.pvalues["x_pasada"], "ic_bajo": ic[0], "ic_alto": ic[1],
            "p_sin_indexacion": float(np.squeeze(igual.pvalue)), "razon": razon, "nominal_predicho": beta * razon,
            "nominal_estimado": _ajuste(d, "var_t1 ~ x_nominal").params["x_nominal"]}


def persistencia(p: pd.DataFrame, reps: int = 1000, semilla: int = 5) -> dict:
    """Proposición 3. Remuestreo por ciudades de la razón entre el beta de julio a septiembre y el de enero a marzo."""
    def beta(d, y):
        d = d.dropna(subset=[y])
        X = np.column_stack([d.real * d.en_minimo, pd.get_dummies(d.ciudad).to_numpy(float), pd.get_dummies(d.anio).to_numpy(float)[:, 1:]])
        return np.linalg.lstsq(X, d[y].to_numpy(float), rcond=None)[0][0]
    rng = np.random.default_rng(semilla)
    grupos = [g for _, g in p.groupby("ciudad")]
    razones = []
    for _ in range(reps):
        q = pd.concat([grupos[j].assign(ciudad=i) for i, j in enumerate(rng.integers(len(grupos), size=len(grupos)))])
        razones.append(beta(q, "var_t3") / beta(q, "var_t1"))
    alto = float(np.percentile(razones, 97.5))
    b1, t3 = ciudades.estimar(p)["beta"], ciudades.estimar(p, "var_t3")
    return {"razon": t3["beta"] / b1, "razon_alta": alto, "h_minima": 1 - min(max(alto, 0), 1) ** (1 / 6), "ee_t3": t3["ee"],
            "esperado_t3": [{"h": h, "beta": b1 * razon_t3_t1(h)} for h in FRECUENCIAS]}


def entre_disenos(p: pd.DataFrame, s: pd.DataFrame) -> dict:
    """Proposición 4. El beta de ciudades está diluido por el peso de lo local en la canasta; el de productos no."""
    canasta = s.drop_duplicates("codigo")
    local = canasta[(canasta.tipo == "servicio") & (canasta.marca.fillna("") != "regulado")]
    omega = float(local.ponderacion.sum()) / 100
    c = ciudades.estimar(p)
    def cubre(r):
        return {"beta": r["beta"], "ic_bajo": r["ic_bajo"], "ic_alto": r["ic_alto"], "contiene": r["ic_bajo"] <= c["beta"] / omega <= r["ic_alto"]}
    return {"omega": omega, "beta_ciudades": c["beta"], "traspaso_implicito": c["beta"] / omega,
            "traspaso_bajo": c["ic_bajo"] / omega, "traspaso_alto": c["ic_alto"] / omega,
            "todas": cubre(productos.estimar(s)), "nucleo": cubre(productos.estimar(s[s.nucleo]))}


def correr() -> dict:
    p, s = ciudades.panel(), productos.panel()
    return {"indexacion": indexacion(p), "persistencia": persistencia(p), "disenos": entre_disenos(p, s)}
