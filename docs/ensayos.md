# Ensayos

Ensayos del 17 de diciembre de 2026 con la boya cerrada, a 25 Hz, con banda de
0,2 a 2,0 Hz. Los valores se calcularon con los archivos de la microSD, usando acelerómetro y
giróscopo (sin magnetómetro) y restando el sesgo del giróscopo. Los que mostró la app ese día
difieren un poco, porque entonces no se restaba el sesgo y se usaba el magnetómetro: 15,2 cm
en la ráfaga 34 y 22,4 cm en la 35.

## 1. Ruido en reposo

Boya quieta durante 600 s: 15 000 muestras. Toda altura calculada es ruido.

| f1 (Hz) | 0,05 | 0,10 | 0,15 | **0,20** | 0,25 | 0,30 |
|---|---|---|---|---|---|---|
| Hm0 aparente (mm) | 20,8 | 7,2 | 4,1 | **2,5** | 1,4 | 0,9 |

Sesgo del giróscopo: 3,23 °/s en x, 0,27 °/s en y y 0,10 °/s en z.

## 2. Desplazamiento conocido

La boya se movió a mano entre dos marcas separadas 20 cm, con metrónomo, durante 160 s.

| Ciclo | H media | Error en H | T media | Error en T | Olas |
|---|---|---|---|---|---|
| 3 s | 20,3 cm | +1,7 % | 2,96 s | −1,3 % | 47 |
| 2 s | 22,4 cm | +12,2 % | 2,19 s | +9,5 % | 65 |

El movimiento manual no es una referencia exacta: con el ciclo de 2 s se sobrepasaron las
marcas y el ritmo fue más lento que el metrónomo.

<p align="center"><img src="img/validacion.png" alt="Elevación medida con desplazamiento conocido" width="85%"/></p>

## 3. Canal de oleaje

Canal de 25 m de largo, 1 m de ancho y 1 m de profundidad, con la boya flotando libre y la
estación al costado.

| | |
|:---:|:---:|
| <img src="img/canal_oleaje.jpg" alt="Boya con oleaje" height="260"/> | <img src="img/canal_estacion.jpg" alt="Estación al costado del canal" height="260"/> |

| Ráfaga | Condición | Duración | Hm0 | Tp | H media | H1/3 | T media | Olas |
|---|---|---|---|---|---|---|---|---|
| 30 | Agua quieta | 60 s | 1,9 mm | — | — | — | — | — |
| 34 | Oleaje del canal | 60 s | 0,243 m | 2,56 s | 17,4 cm | 22,4 cm | 2,65 s | 19 |
| 35 | Oleaje del canal, 22 cm | 60 s | 0,345 m | 2,05 s | 22,8 cm | 29,5 cm | 1,84 s | 28 |

En la ráfaga 35, H media quedó 3,8 % por encima de los 22 cm de referencia. También se
hicieron ráfagas de ajuste moviendo la boya a mano dentro del canal; no se reportan como
oleaje.

<p align="center"><img src="img/canal_series.png" alt="Elevación en el canal" width="85%"/></p>
<p align="center"><img src="img/canal_espectros.png" alt="Espectros en el canal" width="70%"/></p>

## 4. Enlace de radio

| Ensayo | Ráfagas | En la microSD | Recibidas por radio | Pérdida |
|---|---|---|---|---|
| Boya cerrada, a ~10 m | 24 | 3000 | 3000 | 0 % |
| Laboratorio | 25–29 | 7500 | 7500 | 0 % |
| Canal | 30, 33–35 | 7500 | 7500 | 0 % |

Con la potencia de transmisión en su nivel bajo (`RF24_PA_LOW`).

## 5. Alerta

Con umbrales de prueba H1 = 0,05 m y H2 = 0,20 m:

| Condición | Hm0 | Nivel aplicado por la estación |
|---|---|---|
| Boya quieta | 0,000 m | Verde |
| Movimiento pequeño | 0,099 m | Amarillo |
| Movimiento de 20 cm | 0,213 m | Rojo |

## 6. Dirección con oleaje sintético

Con olas simuladas desde los 16 rumbos y ruido en los tres ejes, el error máximo fue de 0,02°.
Las pruebas automáticas repiten la cadena completa con la boya girada y con declinación
magnética. Esto verifica las ecuaciones, no el magnetómetro: la dirección con la boya real
todavía no está validada (ver [procesamiento.md](procesamiento.md#supuestos-e-incertidumbres)).

<p align="center"><img src="img/direccion_sintetica.png" alt="Dirección estimada y dirección impuesta" width="45%"/></p>

## 7. Otras comprobaciones

- Hermeticidad: boya cerrada y sumergida, sin burbujas.
- Descarga de archivos por WiFi desde un PC y un celular, y carga de firmware por OTA con la
  boya a batería.
- ThingSpeak: las ráfagas 33, 34 y 35 quedaron publicadas con la hora de la medición
  ([vista pública](https://thingspeak.com/channels/3623535)).
