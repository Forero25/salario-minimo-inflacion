"""Las cifras de «Lo que encontré» en el README salen de resultados/*.json.

El README dice que esas cifras salen de los resultados que el pipeline recalcula cada mes. Esta prueba revisa que
diga lo mismo que los JSON publicados: si una corrida nueva mueve una cifra (la brecha entre ciudades, el puesto de
Colombia entre los placebos, el número de boletines) y el README no se actualiza, la prueba falla.
"""
import json
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
R = {n: json.loads((RAIZ / "resultados" / f"{n}.json").read_text(encoding="utf-8")) for n in ["ciudades", "productos", "texto", "sintetico"]}
README = (RAIZ / "README.md").read_text(encoding="utf-8")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def viñeta(nombre: str) -> str:
    """Texto de la viñeta «- **Nombre:** …» de la sección «Lo que encontré»."""
    seccion = README.split("## Lo que encontré", 1)[1].split("\n## ", 1)[0]
    m = re.search(rf"^- \*\*{nombre}:\*\* (.+)$", seccion, re.M)
    assert m, f"el README no tiene la viñeta «{nombre}» en «Lo que encontré»"
    return m.group(1)


def numero(texto: str) -> float:
    return float(texto.replace(".", "").replace(",", "."))


def test_ciudades():
    t, c = viñeta("Ciudades"), R["ciudades"]
    b = c["brecha_2026"]
    m = re.search(r"cerca de (\d+,\d) puntos más entre la ciudad más expuesta \((\w+)\) y la menos expuesta \((\w+)\)", t)
    assert m, t
    assert numero(m.group(1)) == pytest.approx(b["extra_t1"], abs=0.05)
    assert (m.group(2), m.group(3)) == (b["ciudad_alta"], b["ciudad_baja"])
    p = re.search(r"permutación da p ≈ (\d+,\d+)", t)
    assert p and numero(p.group(1)) == pytest.approx(c["inferencia_aleatoria"]["p_dos_colas"], abs=0.005)
    # «El placebo no muestra nada» y «evidencia moderada» tienen que seguir siendo ciertos.
    assert c["placebo_t3"]["p"] > 0.10 and c["principal"]["p"] < 0.05


def test_productos():
    t, p = viñeta("Productos"), R["productos"]
    m = re.search(r"entre las (\d+) subclases del IPC", t)
    assert m and int(m.group(1)) == p["todas"]["subclases"]
    assert "no encuentra efecto" in t and p["todas"]["p"] > 0.10


def test_texto():
    t, x = viñeta("Texto"), R["texto"]
    m = re.search(r"en los (\d+) boletines técnicos", t)
    assert m and int(m.group(1)) == x["boletines"]
    v = re.search(r"coincide con los índices en (\d+) de (\d+) menciones", t)
    assert v and (int(v.group(1)), int(v.group(2))) == (x["validacion"]["coinciden"], x["validacion"]["con_dato"])
    assert "nunca menciona el salario mínimo" in t and x["menciones_salario_minimo"] == 0


def test_pais():
    t, s = viñeta("País"), R["sintetico"]
    m = re.search(r"en promedio (\d+,\d) puntos por encima de su control sintético de enero a (\w+) de (\d{4})", t)
    assert m, t
    assert numero(m.group(1)) == pytest.approx(s["brecha_media_post"], abs=0.05)
    assert (MESES.index(m.group(2)) + 1, int(m.group(3))) == (s["ultimo"]["mes"], s["ultimo"]["anio"])
    pu = re.search(r"\(puesto (\d+) de (\d+)\)", t)
    assert pu and (int(pu.group(1)), int(pu.group(2))) == (s["puesto"], s["paises"])
