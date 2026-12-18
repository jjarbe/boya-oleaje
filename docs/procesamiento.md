# Procesamiento

De las cuentas crudas de la IMU a Hm0, Tp, θ y las olas una por una. El código está en
[`app/boya_app/procesamiento.py`](../app/boya_app/procesamiento.py) y sus pruebas en
[`app/tests/test_procesamiento.py`](../app/tests/test_procesamiento.py).

```
cuentas ─► unidades ─► orientación ─► aceleración ENU ─┬─► Welch ─► S(f) ─► Hm0, Tp
           − sesgos     (Madgwick)     − gravedad      ├─► espectros cruzados ─► θ
                                                       └─► η(t) ─► cruce por cero ─► H, T
```

Antes de esta cadena, `registro.a_rejilla_uniforme()` ordena las muestras por tiempo e
interpola las que falten. Si falta más del 10 %, el resultado se marca **no confiable**.

## 1. Unidades y calibración

| Sensor | Rango | Escala |
|---|---|---|
| Acelerómetro | ±2 g | 16 384 cuentas/g |
| Giróscopo | ±250 °/s | 131 cuentas/(°/s) |

A cada eje se le resta su sesgo (`calibracion.json`). El del giróscopo se mide con la boya
quieta; si la desviación de algún eje supera 0,5 °/s, la app lo rechaza porque la boya se
movió.

## 2. Orientación

La boya se inclina con cada ola, así que el eje z del sensor no es la vertical. El filtro de
Madgwick (biblioteca `ahrs`) combina el giróscopo con la gravedad y, si lo hay, con el
campo magnético. Entrega un cuaternión por muestra, con el que se rota la aceleración al
marco Este-Norte-Arriba (ENU) y se resta la gravedad.

Sin magnetómetro se obtiene bien la vertical, suficiente para altura y periodo, pero no el
norte: θ queda vacía.

## 3. Altura y periodo del espectro

Para cada componente armónica $a = -(2\pi f)^2\,\eta$. El espectro de aceleración vertical se
estima con el método de Welch (ventana de Hann, segmentos de un cuarto de la ráfaga, 50 % de
traslape) y se convierte en espectro de elevación:

$$S_{\eta\eta}(f) = \frac{S_{aa}(f)}{(2\pi f)^4}, \qquad f_1 \le f \le f_2$$

$$m_0 = \int_{f_1}^{f_2} S_{\eta\eta}\,df, \qquad H_{m0} = 4\sqrt{m_0}, \qquad T_p = \frac{1}{f_p}$$

**Por qué existe f1:** el factor $(2\pi f)^{-4}$ amplifica el ruido de baja frecuencia. Con la
boya quieta durante 600 s, la altura aparente fue de 20,8 mm con f1 = 0,05 Hz y de 2,5 mm con
f1 = 0,2 Hz, que es el valor adoptado. Deja por fuera los periodos mayores de 5 s.

<p align="center"><img src="img/reposo.png" alt="Ruido en reposo según f1" width="85%"/></p>

## 4. Olas una por una

La elevación se reconstruye en la misma banda integrando dos veces en frecuencia:

$$\hat\eta(f) = -\frac{\hat a(f)}{(2\pi f)^2}$$

Cada ola es el tramo entre dos cruces ascendentes por cero: H es cresta menos valle y T el
tiempo entre cruces. Se reportan H media, H1/3 (media del tercio más alto), H máxima y T
media. Las olas del 5 % inicial y final se descartan, porque allí actúa la ventana de Tukey.

**Con olas regulares** se compara H con la referencia, no Hm0. Para una senoide de altura H,
$m_0 = H^2/8$ y por tanto $H_{m0} = \sqrt{2}\,H$.

## 5. Dirección

Con los espectros cruzados entre la aceleración vertical (z) y las horizontales este (e) y
norte (n), en la frecuencia pico:

$$a_1 = \frac{-\mathrm{Im}(P_{ze})}{\sqrt{C_{zz}(C_{ee}+C_{nn})}}, \qquad
b_1 = \frac{-\mathrm{Im}(P_{zn})}{\sqrt{C_{zz}(C_{ee}+C_{nn})}}$$

$$\theta_\text{hacia} = \operatorname{atan2}(b_1, a_1), \qquad
\theta_\text{náutica} = (270° - \theta_\text{hacia}) \bmod 360°$$

θ náutica es el ángulo **desde donde viene** la ola, medido desde el norte geográfico en
sentido horario. La interfaz muestra también el rumbo de 16 puntos (N, NNE, NE, …).

El signo menos depende de la convención de `scipy.signal.csd`. Se comprobó con oleaje
sintético: sin él, la dirección sale invertida 180°.

## Supuestos e incertidumbres

- Teoría lineal, y la boya sigue la superficie (casco pequeño frente a la longitud de onda).
- Con ráfagas de 60 s la resolución en frecuencia es de ~0,1 Hz: Tp varía a saltos y Hm0 es
  menos estable. Se recomiendan 180 s o más.
- El sesgo del giróscopo cambia con la temperatura; se mide en cada sesión.
- **Dirección con la boya real, aún sin validar.** El código aplica la escala y los ejes del
  magnetómetro AK8963, y la boya lleva un QMC5883P. Falta fijar cómo está montado respecto a
  la IMU y calibrarlo con la boya armada (hierro duro y blando). Además, la estructura
  metálica del canal altera el campo magnético, así que allí se valida respecto a su eje.

## Referencias

- Holthuijsen, L. H. (2007). *Waves in Oceanic and Coastal Waters*. Cambridge University Press.
- Kuik, A. J., van Vledder, G. Ph., & Holthuijsen, L. H. (1988). A method for the routine
  analysis of pitch-and-roll buoy wave data. *J. Phys. Oceanogr.*, 18(7), 1020–1034.
- Longuet-Higgins, M. S., Cartwright, D. E., & Smith, N. D. (1963). Observations of the
  directional spectrum of sea waves using the motions of a floating buoy. En *Ocean Wave
  Spectra* (pp. 111–136). Prentice-Hall.
- Madgwick, S. O. H., Harrison, A. J. L., & Vaidyanathan, R. (2011). Estimation of IMU and MARG
  orientation using a gradient descent algorithm. *IEEE ICORR*, 1–7.
- Tucker, M. J., & Pitt, E. G. (2001). *Waves in Ocean Engineering*. Elsevier.
- Welch, P. D. (1967). The use of fast Fourier transform for the estimation of power spectra.
  *IEEE Trans. Audio Electroacoust.*, 15(2), 70–73.
