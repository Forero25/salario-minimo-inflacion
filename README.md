# Salario mínimo e inflación en Colombia

El salario mínimo de 2026 subió 23 %, casi 18 puntos por encima de la inflación de 2025: el aumento real más grande de la serie.
¿Cuánto de eso pasó a los precios? Este repositorio responde con datos públicos del DANE, la GEIH 2025, el BIS y tres diseños distintos.

- **Artículo:** [en español](https://nicolasforero.pages.dev/escritos/salario-minimo-inflacion/) y [en inglés](https://nicolasforero.pages.dev/en/writing/minimum-wage-inflation/)
- **App interactiva** (Shiny for Python): `app.py`, publicada en [Posit Connect Cloud](https://01a1f582-eeca-5936-2663-68dc6a93f083.share.connect.posit.cloud/).
- **Método detallado:** [METODO.md](METODO.md)
- **Modelo teórico:** [TEORIA.md](TEORIA.md): de dónde sale la regresión, qué más debería verse en los datos y qué parte no cuadra.

## Lo que encontré

Las cifras salen de `resultados/*.json`, que el pipeline recalcula cada mes cuando el DANE publica el IPC. Una prueba (`tests/test_readme.py`) compara este resumen con esos archivos: si una corrida mueve una cifra, el pipeline se detiene y no publica resultados hasta que el README diga lo mismo.

- **Ciudades:** las ciudades con más asalariados en el mínimo tuvieron más inflación de enero a marzo en los años de aumento real grande. En 2026 eso se traduce en cerca de 0,9 puntos más entre la ciudad más expuesta (Armenia) y la menos expuesta (Florencia). El placebo (julio a septiembre) no muestra nada. Es evidencia moderada: descansa casi toda en 2026 y la inferencia por permutación da p ≈ 0,05.
- **Productos:** el mismo diseño entre las 187 subclases del IPC que quedan sin el arriendo imputado, según la exposición del sector que las produce, no encuentra efecto. Los servicios intensivos en trabajo (servicio doméstico, restaurantes, peluquerías, administración de edificios) sí subieron más en 2026 que en años anteriores.
- **Texto:** en los 95 boletines técnicos del IPC desde 2019, los servicios intensivos en trabajo ganaron espacio entre las subclases que el DANE nombra como mayores aportes desde 2023, no solo en 2026. El DANE nunca menciona el salario mínimo: describe, no atribuye causas. La extracción coincide con los índices en 929 de 930 menciones.
- **País:** la inflación de Colombia quedó en promedio 1,4 puntos por encima de su control sintético de enero a octubre de 2026, pero esa desviación no es rara entre los placebos (puesto 6 de 20). Solo entran los países del BIS que ya publicaron el último mes que tiene Colombia, así que el número de placebos puede cambiar de una corrida a otra (con datos hasta septiembre eran 23 y Colombia quedaba 7.ª).

## Arquitectura

```
DANE (anexos y boletines del IPC), BIS, Wikipedia ──> ingesta/descargar.py, ingesta/boletines.py (GitHub Actions) ──> release "crudos"
GEIH 2025 (microdatos, en el computador del autor) ──> geih/exposicion.py ──> entradas/exposicion_*.csv (solo agregados)
                                   │
          ingesta/preparar.py ──> dbt + DuckDB: staging.* y marts.* (paneles, validación Laspeyres) + 18 pruebas
                                   │
          analisis/ (contexto, ciudades, productos, sintetico, texto, teoria) ──> resultados/*.json, publicado/*.csv ──> app.py
```

Todo corre en Docker (`Dockerfile`, `correr.sh`) en GitHub Actions el 12 de cada mes.

Si el BIS no devuelve ningún país, el análisis usa la última copia de `bis_ipc.csv` del release «crudos», lo avisa en el registro y lo anota en `data/raw/bis_origen.txt`; el flujo «crudos» no usa esa copia, así que sigue en rojo hasta que el BIS vuelva a responder.

La app: `pip install -r requirements.txt && shiny run app.py`. `python tests/humo_app.py` la abre en un navegador sin pantalla, recorre sus pestañas y falla si alguna muestra un error o deja una gráfica sin dibujar; el flujo «App» lo repite cuando cambian la app o los resultados que lee.

## Lo que no hace

- No mide el efecto del mínimo sobre el nivel general de precios: los efectos de año absorben todo lo que le pasa al país entero. Mide si los precios subieron **más** donde el mínimo pesa más.
- La identificación descansa casi toda en 2026; los años anteriores tuvieron aumentos reales pequeños y parecidos.
- La exposición es por ciudad y por sector (GEIH 2025), no por empresa.
- El análisis de texto usa los boletines del DANE, no las minutas del Banco de la República (su sitio bloquea descargas automáticas). Los boletines describen; no explican causas.
- El control sintético compara inflación agregada con 19 países donantes (los del BIS que ya publicaron el último mes que tiene Colombia); con tan pocos, la inferencia es gruesa.

## Datos y licencias

- DANE: IPC (anexos por subclase y por ciudad) y GEIH 2025. Información pública; se cita la fuente.
- [BIS](https://data.bis.org) (WS_LONG_CPI): precios al consumidor de 26 países.
- Salario mínimo por año: [Wikipedia](https://es.wikipedia.org/wiki/Salario_m%C3%ADnimo_en_Colombia) (CC BY-SA 4.0); el aumento se calcula con los niveles.

Código bajo licencia MIT. José Nicolás Forero Urrego · [nicolasforero.pages.dev](https://nicolasforero.pages.dev)
