# Un modelo mínimo detrás de las estimaciones

¿Qué tendría que pasar en la economía para que la regresión entre ciudades mida lo que dice medir? Este documento arma el modelo más
pequeño que la produce, deriva qué más debería verse en los datos y lo contrasta. Los contrastes se calculan en `analisis/teoria.py` y
quedan en `resultados/teoria.json`; ningún parámetro se ajustó para que coincidieran.

**En corto**

| Predicción | Qué dicen los datos | Lectura |
|---|---|---|
| Importa el aumento real, no la inflación pasada (P2) | La inflación pasada × exposición tiene coeficiente 0,005 (error estándar 0,101) | Compatible, pero impreciso |
| Con ajuste lento, julio a septiembre también debería moverse (P3) | β = −0,048, con error estándar 0,054 | El placebo descarta poco |
| El efecto entre productos debería ser mayor que entre ciudades (P4) | Todas las subclases: no se puede descartar. Núcleo: **no se cumple** | Hay una tensión sin resolver |

## 1. Modelo

La canasta de la ciudad *c* tiene bienes nacionales, con peso 1 − ω y la misma variación de precio en todas las ciudades, y servicios
locales, con peso ω. Al comenzar el año *t* el mínimo sube g(t) y la inflación del año anterior fue π(t−1). El **aumento real** es
r(t) = g(t) − π(t−1). E(c) es la proporción de asalariados en el mínimo, la exposición que mide la GEIH.

| Símbolo | Significado |
|---|---|
| λ | Parte del costo de los servicios locales que es trabajo |
| κ(c) | Salario mínimo dividido por el salario medio de la ciudad |
| ρ | Parte del aumento de costos que las empresas trasladan al precio |
| ψ | Parte de ese traslado que ocurre de enero a marzo |

**Supuestos**

- **S1. Costos.** Las empresas minimizan costos. A primer orden, el costo sube según la participación de cada insumo (lema de Shephard).
- **S2. Precios.** Los precios locales trasladan una fracción ρ > 0 del aumento de costos.
- **S3. Indexación.** Los demás salarios suben π(t−1). Es una simplificación: deja por fuera que el mínimo empuje los salarios cercanos.
- **S4. Choques comunes.** Los demás costos y los bienes nacionales varían igual en todas las ciudades.
- **S5. Parámetros iguales.** ω, λ, ρ y ψ no cambian entre ciudades. κ(c) sí puede cambiar.
- **S6. Exposición fija.** E(c) es la de 2025 en todos los años, como en la regresión.

El modelo no tiene empleo, márgenes ni demanda: ninguna estimación del proyecto los mide.

## 2. Resultados

### Proposición 1. De dónde sale la regresión

Con S1 a S6, la inflación de enero a marzo es

$$\pi_{ct} = \gamma_t + \omega\rho\psi\lambda\,\kappa_c\,E_c\,r_t$$

y si κ(c) = κ en todas las ciudades, la regresión con efectos de ciudad y año recupera **β = ωρψλκ > 0**.

*Demostración.* Los trabajadores en el mínimo reciben una parte κ(c)E(c) de la nómina. El costo laboral sube
κ(c)E(c)·g(t) + (1 − κ(c)E(c))·π(t−1) = π(t−1) + κ(c)E(c)·r(t). Se multiplica por λ, se suman los demás costos, se aplica ρψ y se pondera
por ω. Todo lo que no lleva E(c) es común a las ciudades y queda en γ(t). Con κ constante, el término restante es exactamente
β · r(t) · E(c), el regresor del proyecto. ∎

La proposición explica por qué el regresor correcto es el aumento **real**: la parte que solo repone la inflación pasada sube todos los
salarios por igual, y el efecto de año la absorbe.

### Lema 1. Si κ cambia entre unidades

Sea k(i) el efecto por unidad de exposición de la unidad *i*. En un panel balanceado la regresión recupera

$$\beta = \frac{\mathrm{Cov}(E,\;kE)}{\mathrm{Var}(E)}$$

Si k(i) > 0 y k no baja cuando sube E, entonces β ≥ mín k > 0. Si k baja lo suficiente cuando sube E, **β puede ser cero o negativo aunque
todos los k(i) sean positivos**.

*Demostración.* Quitar los efectos fijos de k(i)E(i)r(t) deja [k(i)E(i) − media]·[r(t) − media], y de ahí sale la fórmula. El numerador es
proporcional a la suma, sobre los pares con E(i) > E(j), de (E(i) − E(j))(k(i)E(i) − k(j)E(j)). Si k(i) ≥ k(j), el segundo factor es al
menos k(j)(E(i) − E(j)), así que cada término es al menos mín k · (E(i) − E(j))². Para la segunda parte basta un ejemplo: con
E = (0,2; 0,4) y k = (1; 0,4), kE = (0,20; 0,16) y β = −0,2. ∎

En ciudades la condición es razonable, porque donde más gente gana el mínimo el salario medio suele ser menor y κ mayor; no está
verificado con la GEIH. El panel del proyecto no es balanceado (dos ciudades solo tienen 2017 y 2018): con κ constante la proposición 1
sigue siendo exacta, y con κ variable la fórmula es una aproximación.

### Proposición 2. La inflación pasada no debería importar

Si se agrega π(t−1)·E(c) a la regresión, su coeficiente debe ser **cero**. Si los demás salarios no se indexaran, sería igual al del aumento
real. Además, usar el aumento nominal da β multiplicado por una razón que depende solo de los regresores.

*Demostración.* Con S3, π(t−1) solo entra en γ(t). Sin indexación, el costo laboral sube κE·g(t) = κE·[r(t) + π(t−1)], con el mismo
coeficiente en ambos términos. La última parte es la proyección de r(t)E(c) sobre g(t)E(c) después de quitar los efectos fijos. ∎

**Contraste.** El coeficiente de la inflación pasada es 0,005 (error estándar 0,101, p = 0,96). La razón es 0,693, así que el modelo predice
0,115 para la regresión con aumento nominal, y la estimada es 0,116. Son dos formas de ver **el mismo** contraste, no dos confirmaciones. La
versión sin indexación no se rechaza al 5 % (p = 0,080).

### Proposición 3. El placebo de julio a septiembre no es del todo un placebo

Si cada mes, desde enero, una fracción *h* de los precios se ajusta por completo (Calvo, 1983), el efecto de julio a septiembre es
(1 − h)⁶ veces el de enero a marzo.

*Demostración.* Entre los meses *a* y *b* se ajusta una proporción (1 − h)^(a−1) − (1 − h)^b. De enero a marzo es 1 − (1 − h)³; de julio a
septiembre, (1 − h)⁶ − (1 − h)⁹ = (1 − h)⁶·[1 − (1 − h)³]. ∎

**Contraste.** Con h = 0,10 el modelo espera 0,088 en julio a septiembre; con h = 0,20, 0,043, menos que el error estándar del placebo (0,054).
El remuestreo por ciudades solo descarta ajustes más lentos que h ≈ 0,10 al mes. Que el placebo no muestre nada es compatible con el
modelo si los precios se ajustan rápido, pero no serviría para detectar un ajuste intermedio.

### Proposición 4. Productos y ciudades no miden lo mismo

Entre productos no hay dilución por ω. Si el efecto por unidad de exposición fuera igual en todas las subclases, el β de productos sería
**β de ciudades / ω**. Si cambia, vale el lema 1 (ponderado) y el signo no está determinado.

*Demostración.* El precio de la subclase *s* sube k(s)E(s)r(t) más términos comunes, con k(s) = ρψλ(s)κ(s) y sin ω, porque es el precio del
producto y no el de la canasta. Con k(s) = k, β de productos = k = β de ciudades / ω. ∎

**Contraste.** Tomando como locales los servicios sin arriendo imputado ni precios regulados, ω = 0,367 y el valor esperado es 0,45
(0,06 a 0,84 con el intervalo de ciudades y ω fijo).

- **Todas las subclases:** −0,08, con intervalo de −0,68 a 0,51. Contiene 0,45: no encontrar efecto aquí no contradice el resultado de ciudades.
- **Núcleo (sin alimentos ni precios regulados o indexados):** −0,36, con intervalo de −0,85 a 0,14. **No contiene 0,45**, y tampoco el 0,17 de ciudades.

Hay tres explicaciones posibles, y con estos datos no se distinguen: que la parte del costo que es trabajo cambie entre sectores en contra de la
exposición (lema 1), que el efecto entre ciudades venga de otro canal (mayor demanda local, empuje a los salarios cercanos) o que el
resultado de ciudades sea en parte azar.

### Proposición 5. El efecto nacional no se identifica

Para cualquier número *M* hay una economía con los mismos datos relativos entre ciudades y un efecto común *M* del mínimo sobre los precios.

*Demostración.* Se suma *M* a la inflación de todas las ciudades en 2026. El efecto de año lo absorbe y β no cambia. ∎

Por eso β no se puede multiplicar por la exposición media y presentarse como el aporte del mínimo a la inflación del país.

## 3. ¿Es creíble el tamaño?

β = 0,165 implica ρψλκ ≈ 0,45: un servicio local cuyos trabajadores estuvieran todos en el mínimo subiría 4,5 % en el trimestre por cada 10
puntos de aumento real. Es posible, pero pide a la vez costos muy intensivos en trabajo, traslado casi completo y ajuste rápido.

- Para las comidas fuera del hogar en Colombia (1999-2008), Arango, Ardila y Gómez (2010) encuentran que 10 % más de mínimo sube los precios
  1,33 % en el mismo momento y 3,07 % con anticipos y rezagos.
- En Hungría, Harasztosi y Lindner (2019) estiman que los consumidores pagaron cerca del 75 % del aumento.
- En supermercados de EE. UU., Renkin, Montialoux y Siegenthaler (2022) encuentran un traslado compatible con el total, sobre todo en los tres
  meses **después de aprobarse** la ley y no al entrar en vigor.

El último resultado importa aquí: si las empresas colombianas suben precios en diciembre, cuando se anuncia el mínimo, medir desde enero
deja por fuera parte del efecto.

## 4. Qué haría falta para decidir

1. **Precios por ciudad y por producto a la vez.** Con efectos de ciudad × año y producto × año, el canal de costos predice que suben más los
   productos intensivos en trabajo *dentro* de las ciudades expuestas; un canal de demanda local no distingue por exposición del sector.
2. **κ y λ medidos.** κ por ciudad y sector sale de la GEIH (salario medio); λ por sector, de las cuentas nacionales. Con eso el lema 1 da una
   predicción numérica para el diseño por productos.
3. **Incluir diciembre** en la ventana, para captar anticipos.
4. **Otro año con un aumento real grande.** Casi toda la identificación viene de 2026.

## Referencias

- Arango, L. E., Ardila, L. K. y Gómez, M. I. (2010). [Efecto del cambio del salario mínimo en el precio de las comidas fuera del hogar en Colombia](https://ideas.repec.org/p/col/000094/006621.html). *Borradores de Economía*, 584, Banco de la República.
- Calvo, G. A. (1983). [Staggered prices in a utility-maximizing framework](https://doi.org/10.1016/0304-3932(83)90060-0). *Journal of Monetary Economics*, 12(3), 383-398.
- Harasztosi, P. y Lindner, A. (2019). [Who Pays for the Minimum Wage?](https://doi.org/10.1257/aer.20171445) *American Economic Review*, 109(8), 2693-2727.
- Renkin, T., Montialoux, C. y Siegenthaler, M. (2022). [The Pass-Through of Minimum Wages into U.S. Retail Prices: Evidence from Supermarket Scanner Data](https://doi.org/10.1162/rest_a_00981). *Review of Economics and Statistics*, 104(5), 890-908.
