"""Descarga las fuentes públicas del proyecto. Corre en GitHub Actions (desde el entorno de desarrollo no hay salida a esos sitios).

- DANE: anexos del IPC (índices por subclase con ponderaciones, serie empalmada total, variaciones por ciudad).
- BIS: índices de precios al consumidor mensuales de varios países (para el control sintético).
- Wikipedia (es): historia del salario mínimo en Colombia (para la serie de aumentos; se coteja con los decretos).
Los archivos van a data/raw/ y el flujo los publica en el release "crudos".
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"  # en Docker: /app/data/raw
UA = {"User-Agent": "Mozilla/5.0 (portafolio de datos públicos; github.com/Forero25/salario-minimo-inflacion)"}
DANE = "https://www.dane.gov.co/files"
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
PAISES_BIS = ["CO", "CL", "PE", "MX", "BR", "UY", "PY", "CR", "DO", "GT", "HN", "ZA", "IN", "ID", "PH", "TH", "MY", "TR", "PL", "HU", "CZ", "RO", "KR", "IL", "AU", "NZ", "CA", "NO", "SE", "GB", "US", "JP"]


def pedir(url: str, intentos: int = 3) -> tuple[bytes | None, str]:
    """(contenido, motivo): el contenido si llegó un archivo; si no, None y el motivo del último intento.

    Un 404 no se reintenta (las rutas del DANE se prueban por candidatos); un error del servidor o de red, sí. El
    motivo existe para el registro de Actions: el 24 y el 25-dic-2026 el BIS no devolvió ningún país y el registro
    solo decía «falta BIS», sin saber si era un 404, un 5xx, un tiempo de espera o una página HTML.
    """
    motivo = "sin intentos"
    for i in range(intentos):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                b = r.read()
                if r.status == 200 and not b[:15].lower().startswith((b"<!doctype", b"<html")):
                    return b, ""
                return None, f"HTTP {r.status}" if r.status != 200 else "página HTML en vez de datos"
        except urllib.error.HTTPError as e:
            motivo = f"HTTP {e.code}"
            if e.code == 404:
                return None, motivo
        except Exception as e:  # noqa: BLE001
            motivo = f"{type(e).__name__}: {e}"
        time.sleep(3 * (i + 1))
    return None, motivo


def bajar(url: str, intentos: int = 3) -> bytes | None:
    return pedir(url, intentos)[0]


def subclases(anio_actual: int, mes_actual: int) -> None:
    """Un anexo por año: el de diciembre (o el último mes publicado) trae los índices de los 12 meses de ese año."""
    for anio in range(2019, anio_actual + 1):
        mes = MESES[mes_actual - 1] if anio == anio_actual else "dic"
        yy = str(anio)[2:]
        candidatos = [
            f"{DANE}/operaciones/IPC/{mes}{anio}/anex-IPC-subclases-ingresos-total-{mes}{anio}.xlsx",
            f"{DANE}/operaciones/IPC/{mes}{yy}/subclases-ingresos-total-{mes}{yy}.xlsx",
            f"{DANE}/investigaciones/ipc/{mes}{yy}/subclases-ingresos-total-{mes}{yy}.xlsx",
            f"{DANE}/investigaciones/ipc/{mes}{yy}/anex-IPC-subclases-ingresos-total-{mes}{yy}.xlsx",
            f"{DANE}/investigaciones/ipc/{mes}{anio}/anex-IPC-subclases-ingresos-total-{mes}{anio}.xlsx",
            f"{DANE}/investigaciones/ipc/{mes}{yy}/subclases-total-{mes}{yy}.xlsx",
            f"{DANE}/investigaciones/ipc/{mes}{yy}/IPC_Subclases_{mes}{yy}.xlsx",
        ]
        for u in candidatos:
            b = bajar(u)
            if b:
                (RAW / f"subclases_{anio}.xlsx").write_bytes(b)
                print("ok subclases", anio, u)
                break
        else:
            print("FALTA subclases", anio)


def anexos_actuales(anio: int, mes: int) -> None:
    m = f"{MESES[mes - 1]}{anio}"
    for nombre, archivo in [("indices", f"anex-IPC-Indices-{m}.xlsx"), ("ciudades_mensual", f"anex-IPC-CiudadesMensuales-{m}.xlsx"),
                            ("divisiones", f"anex-IPC-divisiones-ingresos-total-{m}.xlsx")]:
        b = bajar(f"{DANE}/operaciones/IPC/{m}/{archivo}")
        if not b:
            raise SystemExit(f"no se pudo bajar {archivo}")
        (RAW / f"{nombre}.xlsx").write_bytes(b)
        print("ok", nombre)


def ultimo_publicado() -> tuple[int, int]:
    """El mes más reciente con anexos publicados (el DANE publica el IPC de un mes en los primeros días del siguiente).

    Solo un 404 (o la página HTML que el DANE devuelve para una ruta inexistente) significa «ese mes todavía no está» y
    lleva a probar el anterior. Si el servidor no responde (tiempo de espera, error de red o 5xx) no tiene sentido
    seguir con meses más viejos: el 28-dic-2026 el DANE no contestó y la corrida gastó 19 minutos en 4 meses × 3
    intentos de 90 segundos para terminar en «no encontré anexos recientes», sin decir por qué.
    """
    t = time.gmtime()
    a, m = t.tm_year, t.tm_mon
    probados = []
    for _ in range(4):
        m -= 1
        if m == 0:
            a, m = a - 1, 12
        b, motivo = pedir(f"{DANE}/operaciones/IPC/{MESES[m - 1]}{a}/anex-IPC-Indices-{MESES[m - 1]}{a}.xlsx")
        if b:
            return a, m
        probados.append(f"{MESES[m - 1]}{a}: {motivo}")
        if motivo != "HTTP 404" and motivo != "página HTML en vez de datos":
            raise SystemExit(f"el DANE no respondió al buscar los anexos del IPC ({'; '.join(probados)})")
    raise SystemExit(f"no encontré anexos recientes del IPC ({'; '.join(probados)})")


def bis() -> None:
    filas, motivos = [], {}
    for c in PAISES_BIS:
        b, motivo = pedir(f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_LONG_CPI/1.0/M.{c}.771?format=csv")
        if b:
            filas.append(b.decode("utf-8"))
            print("ok BIS", c, flush=True)
        else:
            motivos[c] = motivo
            print("falta BIS", c, f"({motivo})", flush=True)
    if not filas:
        cuenta = {m: sum(v == m for v in motivos.values()) for m in dict.fromkeys(motivos.values())}
        resumen = "; ".join(f"{m}: {n} {'país' if n == 1 else 'países'}" for m, n in cuenta.items())
        respaldo = RAW / "bis_ipc_respaldo.csv"
        if respaldo.exists():
            # El flujo «analisis» deja aquí la última copia buena del release «crudos». Del 24 al 27-dic-2026 el BIS
            # respondió 503 a todos los países y el análisis entero se caía, aunque esa copia tenía la serie completa.
            # Se usa y se dice: queda en el registro y en bis_origen.txt. «crudos» no la trae, así que sigue fallando
            # mientras el BIS no responda y nunca vuelve a publicar una copia vieja como si fuera nueva.
            (RAW / "bis_ipc.csv").write_bytes(respaldo.read_bytes())
            (RAW / "bis_origen.txt").write_text(f"respaldo del release crudos (el BIS no respondió: {resumen})\n", encoding="utf-8")
            print(f"AVISO: el BIS no devolvió ningún país ({resumen}); se usa la copia del release crudos", flush=True)
            return
        raise SystemExit(f"el BIS no devolvió ningún país ({resumen})")
    cab = filas[0].splitlines()[0]
    with open(RAW / "bis_ipc.csv", "w", encoding="utf-8") as f:
        f.write(cab + "\n" + "\n".join("\n".join(x.splitlines()[1:]) for x in filas) + "\n")
    (RAW / "bis_origen.txt").write_text(f"BIS en vivo ({len(filas)} de {len(PAISES_BIS)} países)\n", encoding="utf-8")


def wikipedia() -> None:
    q = urllib.parse.urlencode({"action": "parse", "page": "Salario mínimo en Colombia", "prop": "wikitext", "format": "json", "formatversion": 2, "redirects": 1})
    b = bajar(f"https://es.wikipedia.org/w/api.php?{q}")
    if not b:
        raise SystemExit("no se pudo bajar la tabla del salario mínimo de Wikipedia")
    (RAW / "wiki_salario_minimo.json").write_bytes(b)
    print("ok wikipedia", len(json.loads(b)["parse"]["wikitext"]))


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    a, m = ultimo_publicado()
    print("último mes publicado:", a, m)
    (RAW / "ultimo_mes.txt").write_text(f"{a}-{m:02d}\n", encoding="utf-8")
    anexos_actuales(a, m)
    subclases(a, m)
    bis()
    wikipedia()


if __name__ == "__main__":
    main()
    sys.exit(0)
