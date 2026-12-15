"""Exposición al salario mínimo por sector (CIIU rev. 4, 2 dígitos) y por ciudad, con la GEIH 2025 (DANE).

Corre en el computador donde están los microdatos; solo salen agregados (ninguna fila de persona).
Asalariados (P6430 = 1, 2 o 3) con ingreso mensual de su empleo principal (P6500). SMMLV 2025 = 1.423.500.
"en el mínimo": entre 0,95 y 1,05 SMMLV; "hasta 1,5": de 0,95 a 1,5 SMMLV; "bajo el mínimo": menos de 0,95.
Factor de expansión FEX_C18 / 12 (doce meses apilados).

Uso: python geih/exposicion.py CARPETA_CON_LOS_DOCE_MESES   (escribe salida/exposicion_*.csv)
Las funciones se prueban con microdatos sintéticos en tests/test_exposicion.py.
"""
import glob
import os
import sys

import pandas as pd

SMMLV = 1_423_500
COLS = ["MES", "AREA", "CLASE", "FEX_C18", "P6430", "P6500", "P6800", "P6920", "RAMA2D_R4"]


def leer(raiz: str) -> pd.DataFrame:
    """Apila el archivo de ocupados de cada carpeta mensual («Enero 2025/CSV/Ocupados….CSV»). Exige los doce meses."""
    meses = []
    for c in sorted(glob.glob(os.path.join(raiz, "* 2025"))):
        a = [f for f in os.listdir(os.path.join(c, "CSV")) if f.startswith("Ocupados")][0]
        meses.append(pd.read_csv(os.path.join(c, "CSV", a), sep=";", usecols=lambda x: x in COLS, dtype=str, encoding="latin1",
                                 low_memory=False))
    d = pd.concat(meses, ignore_index=True)
    assert d.MES.nunique() == 12, d.MES.unique()
    return d


def preparar(d: pd.DataFrame) -> pd.DataFrame:
    """Asalariados con ingreso positivo, con el peso mensual y las marcas de cercanía al mínimo."""
    d = d.copy()
    for c in ["AREA", "CLASE", "FEX_C18", "P6430", "P6500", "P6800", "P6920"]:
        d[c] = pd.to_numeric(d[c].str.replace(",", "."), errors="coerce")
    d["w"] = d.FEX_C18 / 12
    d["ocupados"] = 1
    a = d[d.P6430.isin([1, 2, 3]) & (d.P6500 > 0)].copy()
    r = a.P6500 / SMMLV
    a["en_minimo"] = r.between(0.95, 1.05)
    a["hasta_15"] = r.between(0.95, 1.5)
    a["bajo_minimo"] = r < 0.95
    a["cotiza"] = a.P6920 == 1
    return a


def agregar(df: pd.DataFrame, por: str) -> pd.DataFrame:
    """Asalariados expandidos, tamaño de muestra y proporciones ponderadas por grupo."""
    g = df.groupby(por)
    out = pd.DataFrame({
        "asalariados": g.w.sum(),
        "n_muestra": g.size(),
        "en_minimo": g.apply(lambda x: (x.w * x.en_minimo).sum() / x.w.sum(), include_groups=False),
        "hasta_15": g.apply(lambda x: (x.w * x.hasta_15).sum() / x.w.sum(), include_groups=False),
        "bajo_minimo": g.apply(lambda x: (x.w * x.bajo_minimo).sum() / x.w.sum(), include_groups=False),
        "en_minimo_cotizantes": g.apply(lambda x: (x.w * (x.en_minimo & x.cotiza)).sum() / x.w.sum(), include_groups=False),
    })
    return out.reset_index()


def tablas(a: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Las tres salidas: por sector, por ciudad (solo filas con área) y el total."""
    ciu = agregar(a[a.AREA.notna()], "AREA")
    ciu["AREA"] = ciu["AREA"].astype(int)
    return {"sector": agregar(a, "RAMA2D_R4"), "ciudad": ciu, "total": agregar(a.assign(t="total"), "t")}


def main(raiz: str, salida: str = "salida") -> None:
    t = tablas(preparar(leer(raiz)))
    os.makedirs(salida, exist_ok=True)
    for nombre, df in t.items():
        df.to_csv(os.path.join(salida, f"exposicion_{nombre}.csv"), index=False)
    print(t["total"].to_string())
    print(t["sector"].sort_values("en_minimo", ascending=False).head(12).to_string())
    print(t["ciudad"].to_string())


if __name__ == "__main__":
    main(sys.argv[1])
