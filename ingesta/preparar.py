"""Convierte los anexos del DANE, la serie del BIS y la tabla de Wikipedia en tablas ordenadas (data/interim/*.csv)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
RAW, INT = RAIZ / "data" / "raw", RAIZ / "data" / "interim"
MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]


def subclases() -> pd.DataFrame:
    filas = []
    for f in sorted(RAW.glob("subclases_*.xlsx")):
        anio = int(f.stem.split("_")[1])
        d = pd.read_excel(f, header=None, dtype={0: str})
        cab = d.index[d.iloc[:, 3].astype(str).str.strip() == "Enero"][0]
        meses = [str(x).strip() for x in d.iloc[cab, 3:15]]
        d = d[d[0].astype(str).str.fullmatch(r"\d{8}")]
        for _, r in d.iterrows():
            for j, m in enumerate(meses):
                v = pd.to_numeric(r[3 + j], errors="coerce")
                if m in MESES and pd.notna(v):
                    filas.append({"codigo": r[0], "subclase": str(r[1]).strip(), "ponderacion": float(r[2]),
                                  "anio": anio, "mes": MESES.index(m) + 1, "indice": float(v)})
    s = pd.DataFrame(filas)
    # el nombre de una subclase cambia de mayúsculas entre años: se usa el del último año
    s["subclase"] = s.groupby("codigo")["subclase"].transform("last")
    return s


def ipc_total() -> pd.DataFrame:
    d = pd.read_excel(RAW / "indices.xlsx", header=None)
    cab = d.index[d[0].astype(str).str.strip() == "Mes"][0]
    anios = [int(float(x)) for x in d.iloc[cab, 1:] if pd.notna(x)]
    filas = []
    for i in range(cab + 1, cab + 13):
        mes = MESES.index(str(d.iloc[i, 0]).strip()) + 1
        for j, a in enumerate(anios):
            v = pd.to_numeric(d.iloc[i, 1 + j], errors="coerce")
            if pd.notna(v):
                filas.append({"anio": a, "mes": mes, "indice": float(v)})
    return pd.DataFrame(filas)


def ciudades() -> pd.DataFrame:
    d = pd.read_excel(RAW / "ciudades_mensual.xlsx", header=None)
    filas, anio = [], None
    for i in range(len(d)):
        c0 = str(d.iloc[i, 0])
        m = re.search(r"Variaciones mensuales (\d{4})", c0)
        if m:
            anio = int(m.group(1)); continue
        if anio and pd.notna(d.iloc[i, 0]) and c0.strip() not in ("Ciudad", "nan") and not c0.startswith(("Fuente", "Nota", "AÑO")):
            for j in range(12):
                v = pd.to_numeric(d.iloc[i, 1 + j], errors="coerce")
                if pd.notna(v):
                    filas.append({"ciudad": c0.strip(), "anio": anio, "mes": j + 1, "var_mensual": float(v)})
    return pd.DataFrame(filas)


def bis() -> pd.DataFrame:
    d = pd.read_csv(RAW / "bis_ipc.csv")
    d = d[d.UNIT_MEASURE.astype(str) == "771"]  # variación anual (%)
    d["anio"] = d.TIME_PERIOD.str[:4].astype(int); d["mes"] = d.TIME_PERIOD.str[5:7].astype(int)
    return d.rename(columns={"REF_AREA": "pais", "OBS_VALUE": "inflacion_anual"})[["pais", "anio", "mes", "inflacion_anual"]]


def salario_minimo() -> pd.DataFrame:
    """Tabla 'Salario mínimo en Colombia por año' de Wikipedia: se toma solo el salario mensual en pesos."""
    w = json.loads((RAW / "wiki_salario_minimo.json").read_bytes())["parse"]["wikitext"]
    t = w[w.find("== Tabla por año =="):]
    t = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{esd\|?([^}]*)\}\}", lambda m: m.group(1).replace("|", ""), t)
    t = t.replace("&nbsp;", "").replace(" ", "")
    bloques = re.split(r"\n\|-", t)
    # La columna del salario mensual se busca por su encabezado, no por su posición: el 27-dic-2026 la tabla de
    # Wikipedia había cambiado de columnas y la tercera celda ya no era el salario mensual sino la variación anual
    # (se leyeron 6, 7 o 3 pesos). Desde ese cambio el encabezado ocupa dos filas («Salario» abarca «Diario ($)» y
    # «Mensual ($)»), así que cada columna se nombra con todos los encabezados que la cubren. Las filas empiezan con
    # el año como encabezado («! 2005»), así que la celda k de una fila corresponde a la columna k + 1.
    cab, n_cab = encabezados(bloques)
    mensuales = [i for i, c in enumerate(cab) if "mensual" in c.lower() and "salario" in c.lower()]
    if len(mensuales) != 1 or mensuales[0] == 0:
        raise SystemExit(f"la tabla de Wikipedia no tiene una sola columna «Salario mensual»; encabezados: {cab}")
    columna = mensuales[0] - 1
    filas = []
    for bloque in bloques[n_cab:]:
        m = re.match(r"\s*!\s*(\d{4})\s*\n(.*)", bloque, re.S)
        if not m:
            continue
        celdas = [c.strip() for c in re.split(r"\|\||\n\|", "\n" + m.group(2).rstrip())][1:]
        if len(celdas) <= columna:
            continue
        mensual = re.sub(r"[^\d]", "", celdas[columna].split(",")[0])
        if mensual:
            filas.append({"anio": int(m.group(1)), "smmlv": int(mensual)})
    s = pd.DataFrame(filas).drop_duplicates("anio").sort_values("anio")
    validar_salario(s, cab)
    s["aumento"] = s.smmlv.pct_change() * 100
    s.loc[s.anio.diff() != 1, "aumento"] = None
    return s


ANIO_FILA = re.compile(r"\s*!\s*\d{4}\s*(\n|$)")


def _celdas_encabezado(bloque: str) -> list[tuple[str, int, int]]:
    """Celdas «!» de una fila de encabezado: (texto, colspan, rowspan). Solo cuenta la primera línea de cada celda
    (las siguientes son notas al pie o continuaciones como «($)»)."""
    celdas = []
    for linea in bloque.splitlines():
        if not linea.startswith("!"):
            continue
        for c in linea[1:].split("!!"):
            c = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", c)
            while re.search(r"\{\{[^{}]*\}\}", c):  # plantillas (notas, citas), también anidadas
                c = re.sub(r"\{\{[^{}]*\}\}", "", c)
            c = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", c)  # [[destino|texto]] -> texto
            atributos, texto = (c.rsplit("|", 1) if "|" in c else ("", c))
            texto = re.sub(r"<[^>]+>", "", texto).strip()
            cs = re.search(r'colspan\s*=\s*"?(\d+)', atributos)
            rs = re.search(r'rowspan\s*=\s*"?(\d+)', atributos)
            celdas.append((texto, int(cs.group(1)) if cs else 1, int(rs.group(1)) if rs else 1))
    return celdas


def encabezados(bloques: list[str]) -> tuple[list[str], int]:
    """Nombres de las columnas de la tabla y número de bloques que ocupa el encabezado.

    El encabezado son el primer bloque y los siguientes que solo tienen celdas «!» sin ser una fila de datos (esas
    empiezan con el año). Con colspan y rowspan cada columna hoja queda nombrada por todos los encabezados que la
    cubren, de arriba abajo: «Salario Mensual ($)».
    """
    filas = [_celdas_encabezado(bloques[0])]
    n = 1
    while n < len(bloques):
        b = bloques[n]
        lineas = [x for x in b.strip().splitlines() if x.strip()]
        if not lineas or not lineas[0].startswith("!") or ANIO_FILA.match(b) or any(x.startswith("|") for x in lineas):
            break
        filas.append(_celdas_encabezado(b))
        n += 1
    nombres: dict[int, list[str]] = {}
    ocupado: set[tuple[int, int]] = set()
    for r, celdas in enumerate(filas):
        c = 0
        for texto, cs, rs in celdas:
            while (r, c) in ocupado:
                c += 1
            for dc in range(cs):
                for dr in range(rs):
                    ocupado.add((r + dr, c + dc))
                if texto and texto not in nombres.setdefault(c + dc, []):
                    nombres[c + dc].append(texto)
            c += cs
    ancho = max(nombres) + 1 if nombres else 0
    return [" ".join(nombres.get(i, [])) for i in range(ancho)], n


def validar_salario(s: pd.DataFrame, cab: list[str]) -> None:
    """Detiene el pipeline si la serie leída no puede ser el salario mínimo mensual en pesos.

    El mínimo nunca bajó en pesos corrientes y desde 2000 supera los 200.000 pesos (260.100 en 2000). Una columna
    equivocada (porcentajes, tasas de cambio) rompe al menos una de las dos reglas; antes nada lo revisaba y el
    pipeline llegó a calcular las regresiones con aumentos de −57 %.
    """
    malos = []
    if s.empty:
        malos.append("no se leyó ninguna fila")
    else:
        bajos = s[(s.anio >= 2000) & (s.smmlv < 200_000)]
        if len(bajos):
            malos.append(f"salario menor que 200.000 pesos en {bajos.anio.tolist()}")
        if not s.smmlv.is_monotonic_increasing:
            malos.append("el salario baja de un año a otro")
    if malos:
        muestra = s.tail(5).to_dict("records") if not s.empty else []
        raise SystemExit(f"la serie del salario mínimo no es plausible ({'; '.join(malos)}). Encabezados: {cab}. Últimas filas: {muestra}")


def main() -> None:
    INT.mkdir(parents=True, exist_ok=True)
    for nombre, f in [("subclases", subclases), ("ipc_total", ipc_total), ("ciudades", ciudades), ("bis", bis), ("salario_minimo", salario_minimo)]:
        d = f(); d.to_csv(INT / f"{nombre}.csv", index=False); print(nombre, d.shape)


if __name__ == "__main__":
    main()
