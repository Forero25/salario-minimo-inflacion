"""Exposición al mínimo (geih/exposicion.py) con microdatos sintéticos: se sabe de antemano quién está en el mínimo."""
import pathlib
import sys

import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "geih"))
import exposicion as ex  # noqa: E402

SM = ex.SMMLV


def persona(ingreso, fex="1200", area="5", rama="47", p6430="1", cotiza="1", mes="1"):
    """Una fila como las del CSV del DANE: todo es texto y el factor de expansión usa coma decimal."""
    return {"MES": mes, "AREA": area, "CLASE": "1", "FEX_C18": fex, "P6430": p6430, "P6500": str(ingreso),
            "P6800": "48", "P6920": cotiza, "RAMA2D_R4": rama}


def test_marcas_de_cercania_al_minimo_y_filtro_de_asalariados():
    d = pd.DataFrame([persona(round(0.95 * SM)), persona(round(1.05 * SM)), persona(round(1.2 * SM)),
                      persona(round(0.5 * SM)), persona(SM, p6430="4"), persona(0)])
    a = ex.preparar(d)
    assert len(a) == 4  # el cuenta propia (P6430 = 4) y el ingreso cero quedan fuera
    assert a.en_minimo.tolist() == [True, True, False, False]
    assert a.hasta_15.tolist() == [True, True, True, False]
    assert a.bajo_minimo.tolist() == [False, False, False, True]
    assert a.w.tolist() == [100.0] * 4  # FEX_C18 / 12


def test_proporciones_ponderadas_por_ciudad_sector_y_total():
    d = pd.DataFrame([
        persona(SM, fex="3600", area="5", rama="47"),                  # en el mínimo, cotiza, peso 300
        persona(SM, fex="1200", area="5", rama="47", cotiza="2"),      # en el mínimo, no cotiza, peso 100
        persona(3 * SM, fex="2400", area="11", rama="84"),             # lejos del mínimo, peso 200
        persona(SM, fex="2400,0", area="", rama="84"),                 # sin área: cuenta en sector y total, no en ciudad
    ])
    t = ex.tablas(ex.preparar(d))
    tot = t["total"].iloc[0]
    assert tot.asalariados == pytest.approx(800) and tot.n_muestra == 4
    assert tot.en_minimo == pytest.approx(600 / 800) and tot.en_minimo_cotizantes == pytest.approx(500 / 800)
    ciu = t["ciudad"].set_index("AREA")
    assert ciu.index.tolist() == [5, 11] and ciu.loc[5, "en_minimo"] == pytest.approx(1.0)
    assert ciu.loc[5, "en_minimo_cotizantes"] == pytest.approx(0.75) and ciu.loc[11, "en_minimo"] == 0
    sec = t["sector"].set_index("RAMA2D_R4")
    assert sec.loc["84", "en_minimo"] == pytest.approx(200 / 400) and sec.loc["84", "n_muestra"] == 2


def test_leer_exige_los_doce_meses(tmp_path):
    for i, mes in enumerate(["Enero", "Febrero"], start=1):
        (tmp_path / f"{mes} 2025" / "CSV").mkdir(parents=True)
        pd.DataFrame([persona(SM, mes=str(i))]).assign(OTRA="x").to_csv(
            tmp_path / f"{mes} 2025" / "CSV" / "Ocupados.CSV", sep=";", index=False, encoding="latin1")
    with pytest.raises(AssertionError):
        ex.leer(str(tmp_path))
    for i in range(3, 13):
        (tmp_path / f"M{i:02d} 2025" / "CSV").mkdir(parents=True)
        pd.DataFrame([persona(SM, mes=str(i))]).to_csv(tmp_path / f"M{i:02d} 2025" / "CSV" / "Ocupados.CSV", sep=";",
                                                        index=False, encoding="latin1")
    d = ex.leer(str(tmp_path))
    assert len(d) == 12 and "OTRA" not in d.columns
