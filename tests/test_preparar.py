"""Pruebas de los lectores de ingesta/preparar.py con archivos sintéticos que imitan los anexos del DANE,
la serie del BIS y la tabla de Wikipedia (no se descarga nada)."""
import json
import re

import pandas as pd
import pytest

from ingesta import preparar

MESES = preparar.MESES


@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setattr(preparar, "RAW", tmp_path)
    return tmp_path


def _excel(ruta, filas):
    pd.DataFrame(filas).to_excel(ruta, header=False, index=False)


def test_subclases_lee_codigos_de_ocho_digitos_y_usa_el_ultimo_nombre(raw):
    # Disposición del anexo real: título, año, fila "Código | Subclase | Ponderación | Índice" y fila de meses.
    for anio, nombre, faltante in [(2024, "ARROZ", None), (2025, "Arroz", 3)]:
        fila = ["01110101", nombre, 0.5] + [100 + m for m in range(12)]
        if faltante is not None:
            fila[3 + faltante] = "-"   # mes sin dato: se omite
        _excel(raw / f"subclases_{anio}.xlsx", [
            ["Ponderaciones por subclase e índices total IPC (Base Diciembre 2018=100)"] + [None] * 14,
            [str(anio)] + [None] * 14,
            ["Código", "Subclase", "Ponderación", "Índice"] + [None] * 11,
            [None, None, None] + MESES, fila,
            ["Fuente: DANE"] + [None] * 14])
    s = preparar.subclases()
    assert len(s) == 12 + 11
    assert set(s.subclase) == {"Arroz"}
    assert s.codigo.unique().tolist() == ["01110101"]  # el cero inicial se conserva
    f = s[(s.anio == 2025) & (s.mes == 2)].iloc[0]
    assert f.indice == 101 and f.ponderacion == 0.5
    assert 4 not in s[s.anio == 2025].mes.tolist()


def test_ipc_total_pasa_la_tabla_de_meses_por_anios_a_formato_largo(raw):
    filas = [["Total, Índice de Precios al Consumidor (IPC)", None, None], ["Índices - Serie de empalme\n2003 - 2026", None, None],
             ["Número Índice", None, None], ["Mes", 2024.0, 2025.0]]
    filas += [[m, 140 + i, 150 + i if i < 10 else None] for i, m in enumerate(MESES)]
    _excel(raw / "indices.xlsx", filas)
    t = preparar.ipc_total()
    assert len(t) == 12 + 10
    assert t[(t.anio == 2025) & (t.mes == 10)].indice.iloc[0] == 159
    assert set(t.anio) == {2024, 2025}


def test_ciudades_toma_el_anio_del_titulo_y_salta_encabezados_y_notas(raw):
    filas = [["Colombia, variación mensual del Indice de Precios al Consumidor"] + [None] * 12,
             ["AÑO 2026, MES 1"] + [None] * 12,
             ["Variaciones mensuales 2025"] + [None] * 12, ["Ciudad", "Mes"] + [None] * 11, [None] + MESES,
             ["Bogotá D.C."] + [0.5] * 12, ["Medellín"] + [0.3] * 6 + [None] * 6,
             ["Fuente: DANE, IPC"] + [None] * 12,
             ["Variaciones mensuales 2026"] + [None] * 12, ["Ciudad", "Mes"] + [None] * 11, [None] + MESES,
             ["Bogotá D.C."] + [1.1] + [None] * 11]
    _excel(raw / "ciudades_mensual.xlsx", filas)
    c = preparar.ciudades()
    assert len(c) == 12 + 6 + 1
    assert set(c.ciudad) == {"Bogotá D.C.", "Medellín"}
    assert c[(c.anio == 2026)].var_mensual.tolist() == [1.1]


def test_bis_solo_toma_la_variacion_anual(raw):
    pd.DataFrame({"REF_AREA": ["CO", "CO", "PE"], "UNIT_MEASURE": [771, 628, 771],
                  "TIME_PERIOD": ["2025-01", "2025-01", "2025-02"], "OBS_VALUE": [5.2, 140.0, 2.1]}).to_csv(raw / "bis_ipc.csv", index=False)
    b = preparar.bis()
    assert b.to_dict("records") == [{"pais": "CO", "anio": 2025, "mes": 1, "inflacion_anual": 5.2},
                                    {"pais": "PE", "anio": 2025, "mes": 2, "inflacion_anual": 2.1}]


def test_salario_minimo_lee_la_tabla_y_no_calcula_aumento_sobre_un_hueco(raw):
    # Disposición de la tabla real: año en encabezado de fila, luego tasa de cambio, salario diario y mensual.
    texto = """Introducción.
== Tabla por año ==
{| class="wikitable sortable"
! width=20 | Año
! width=110 | Tasa de cambio
! width=70 | Salario diario ($)
! width=80 | Salario mensual ($)
|-
! 2022
| $3743 || $33333 || $1&nbsp;000&nbsp;000 || 10,07&nbsp;%<ref>{{Cita web|url=https://ejemplo.org|título=Decreto}}</ref> || 13,12&nbsp;%
|-
! 2023
| $4810||  $38667|| $1&nbsp;160&nbsp;000 || 16&nbsp;% || 9,28&nbsp;%
|-
! 2025
| $4121||  $46800|| $1&nbsp;423&nbsp;500 || 9,54&nbsp;%<ref name="d25" /> || 5,1&nbsp;%
|-
! 2026
| $3800||  $58363|| $ {{esd|1|750|905}} || 23&nbsp;% || -
|}
== Véase también =="""
    (raw / "wiki_salario_minimo.json").write_text(json.dumps({"parse": {"wikitext": texto}}, ensure_ascii=False), encoding="utf-8")
    s = preparar.salario_minimo().set_index("anio")
    assert s.smmlv.to_dict() == {2022: 1000000, 2023: 1160000, 2025: 1423500, 2026: 1750905}
    assert s.loc[2023, "aumento"] == pytest.approx(16.0)
    assert pd.isna(s.loc[2025, "aumento"])  # falta 2024: no se compara contra 2023
    assert s.loc[2026, "aumento"] == pytest.approx((1750905 / 1423500 - 1) * 100)


def _pagina(raw, cabeceras, filas):
    texto = "== Tabla por año ==\n{| class=\"wikitable sortable\"\n" + "\n".join(f"! {c}" for c in cabeceras) + "\n"
    texto += "".join(f"|-\n! {anio}\n| {' || '.join(celdas)}\n" for anio, celdas in filas) + "|}\n"
    (raw / "wiki_salario_minimo.json").write_text(json.dumps({"parse": {"wikitext": texto}}, ensure_ascii=False), encoding="utf-8")


def test_salario_minimo_busca_la_columna_por_su_encabezado(raw):
    # Sin la tasa de cambio, la tercera celda ya no es el salario mensual sino la variación (así se leyeron 6, 7 y 3).
    _pagina(raw, ["Año", "Salario diario ($)", "Salario mensual ($)", "Variación % anual", "Inflación anual"],
            [(2005, ["$12&nbsp;716,67", "$381&nbsp;500", "6,56&nbsp;%", "4,85&nbsp;%"]),
             (2006, ["$13&nbsp;600", "$408&nbsp;000", "6,95&nbsp;%", "4,48&nbsp;%"])])
    s = preparar.salario_minimo().set_index("anio")
    assert s.smmlv.to_dict() == {2005: 381500, 2006: 408000}
    assert s.loc[2006, "aumento"] == pytest.approx((408000 / 381500 - 1) * 100)


def test_salario_minimo_se_detiene_si_la_serie_no_es_plausible(raw):
    # Una columna de porcentajes con encabezado engañoso: valores pequeños que además bajan.
    _pagina(raw, ["Año", "Salario mensual (variación)"], [(2005, ["6,56&nbsp;%"]), (2006, ["3,1&nbsp;%"])])
    with pytest.raises(SystemExit, match=r"no es plausible.*menor que 200\.000.*baja de un año a otro"):
        preparar.salario_minimo()
    _pagina(raw, ["Año", "Tasa de cambio", "Variación % anual"], [(2005, ["$2336,99", "6,56&nbsp;%"])])
    with pytest.raises(SystemExit, match="Salario mensual"):
        preparar.salario_minimo()


def test_salario_minimo_lee_el_encabezado_de_dos_filas(raw):
    # Disposición de la tabla desde dic-2026: «Salario» abarca «Diario ($)» y «Mensual ($)» en una segunda fila de
    # encabezado, con rowspan, colspan, notas al pie y enlaces. Las filas de datos mezclan «||» y una celda por línea.
    texto = """== Tabla por año ==
{| class="wikitable sortable"
|+Salario mínimo en Colombia por año<ref>{{cita web|título=Cuadro resumen}}</ref>
! rowspan="2" width="20" | Año
! colspan="2" width="70" | Salario
! colspan="3" width="50" | Variación %
! colspan="3" |Equivalencia
! rowspan="2" width="100" | Auxilio de transporte
($)
! rowspan="2" width="110" | Salario + auxilio
($)
! rowspan="2" |Decreto
|-
!Diario ($)
!Mensual ($)
!Nominal
{{refn|group=N|△% (Actual vs. Anterior)}}
![[Índice de precios al consumidor|IPC]]
<ref>{{Cita web|url=https://ejemplo.org|título=Inflación}}</ref>
!Real
{{refn|group=N|<math>\\left( \\frac{1 + \\text{Var. Nominal}}{1 + \\text{Inflación}} - 1 \\right) \\times 100</math>}}
!Cambio<small><ref>{{Cita web|url=https://ejemplo.org|título=Cambio}}</ref></small>
[[Peso (moneda de Colombia)|COP]]/[[Dólar estadounidense|USD]]
!Salario en US$
!COP de 11/2026
|-
! 2024
| $43333 || $1&nbsp;300&nbsp;000 || 12,07&nbsp;% || 9,28 %
|{{increase}}2,58 %
|$3875|| US$335 || 1 528 332 || $162.000 || $ {{esd|1|462|000}}
|2292/23
|-
! 2025
|  $46800|| $1&nbsp;423&nbsp;500 || 9,54&nbsp;%<ref>{{Cita publicación|url=https://ejemplo.org|título=Decreto}}</ref> || 5,10 %
|{{increase}}4,09 %
|$4121|| US$345,42 || 1 590 802 || $200.000 || $ {{esd|1|623|500}}
|1572/24
|-
!2026
|
|$1&nbsp;750&nbsp;905
|23%
|
|{{increase}}17,03 %
|
|US$465
|1 861 737
|$249.095
|$ 2 000 000
|[https://ejemplo.org/decreto 0159/26]
|}"""
    (raw / "wiki_salario_minimo.json").write_text(json.dumps({"parse": {"wikitext": texto}}, ensure_ascii=False), encoding="utf-8")
    bloques = re.split(r"\n\|-", texto)
    cab, n = preparar.encabezados(bloques)
    assert n == 2
    assert cab == ["Año", "Salario Diario ($)", "Salario Mensual ($)", "Variación % Nominal", "Variación % IPC",
                   "Variación % Real", "Equivalencia Cambio", "Equivalencia Salario en US$", "Equivalencia COP de 11/2026",
                   "Auxilio de transporte", "Salario + auxilio", "Decreto"]
    s = preparar.salario_minimo().set_index("anio")
    assert s.smmlv.to_dict() == {2024: 1300000, 2025: 1423500, 2026: 1750905}
    assert s.loc[2026, "aumento"] == pytest.approx((1750905 / 1423500 - 1) * 100)


def test_encabezados_de_una_fila_no_toman_las_filas_de_datos():
    bloques = ["{| class=\"wikitable\"\n! Año !! Salario mensual ($)", "\n! 2005\n| $381 500", "\n! 2006\n| $408 000"]
    assert preparar.encabezados(bloques) == (["Año", "Salario mensual ($)"], 1)
