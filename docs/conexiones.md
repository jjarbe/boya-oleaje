# Conexiones y orden de montaje

Placas: **dos ESP32 DevKit de 38 pines con USB-C** marcadas *ESP32D HW-395 V0.0.3*
(boya y estación), confirmadas con la serigrafía de la placa el 2026-12-11. La asignación de pines es la de
`firmware_boya/include/config.h` y `firmware_estacion/include/config.h`; si se
cambia un pin, se cambia allí y aquí en el mismo commit.

Etiquetas: [DATO] hoja de datos o serigrafía; [PROPUESTA] decisión de diseño;
[VERIFICAR] confirmar con el módulo real.

## Serigrafía de la placa (vista desde abajo)

```
 lado izquierdo (de arriba a abajo)     lado derecho (de arriba a abajo)
 GND  P23  P22  TX  RX  P21  GND        3V3  EN  SVP  SVN  P34  P35  P32  P33
 P19  P18  P5   P17 P16 P4   P0         P25  P26  P27  P14  P12  GND  P13
 P2   P15  SD1  SD0 CLK                 SD2  SD3  CMD  5V
```

`P23` = GPIO23, etc. `SVP` = GPIO36, `SVN` = GPIO39.

**Pines que no se usan:**
- SD0, SD1, SD2, SD3, CLK y CMD van a la memoria flash; tocarlos cuelga la placa.
- GPIO0, 2, 12 y 15 deciden el modo de arranque. GPIO12 en alto al encender
  impide arrancar.
- GPIO34, 35, 36 y 39 son solo entradas, sin resistencias internas. Se reservan
  para medir la batería.
- TX y RX (GPIO1 y 3) son el puerto USB con el PC.

## Placa de borneras de la boya (SCREW-ESP32-DEV38, en mano desde el 2026-12-16)

Vista con el USB-C del ESP32 hacia la derecha [DATO, serigrafía, foto del 2026-12-16].
La HW-395 entra en la placa y su serigrafía coincide con la de las borneras.

```
 fila de arriba:  GND 23 22 TX RX 21 GND 19 18 5 17 16 4 0 2 15 D1 D0 CLK
 fila de abajo:   3V3 EN VP VN 34 35 32 33 25 26 27 14 12 GND 13 D2 D3 CMD 5V
```

- Cada pin sale dos veces: en la bornera de tornillo y en la fila de headers
  hembra negra que está junto al ESP32. Así un pin puede llevar dos cables (I²C).
- Bloques de headers 2×3: los dos de la izquierda son **3V3 | GND** y los dos de
  la derecha **5V | GND** (3 pines de cada uno por bloque), con el nombre al
  lado de su columna. Son extensiones de los pines 3V3, 5V y GND del ESP32
  [VERIFICAR con el multímetro en continuidad, sin alimentación].
- 3V3 sale del regulador del propio ESP32: solo para módulos de poco consumo
  (GY-91, GY-273, DS1302). El NRF24 sigue con su AMS1117 desde 5V.

## Reglas eléctricas

1. **Todas las tierras unidas** (GND común entre ESP32, módulos y fuente).
2. **Señales a 3,3 V.** Ningún pin de datos del ESP32 tolera 5 V. [DATO]
3. **NRF24L01+PA+LNA:** se alimenta con su AMS1117 (entrada 5 V, salida 3,3 V).
   Lleva un condensador de 100 µF entre VCC y GND, pegado al módulo. El pin 3V3 del
   ESP32 no basta para los picos de transmisión. [PROPUESTA del documento de hardware]
4. **No alimentar a la vez por USB y por el pin 5V** si no se sabe si la placa
   tiene un diodo entre los dos. [VERIFICAR con la placa] En el banco todo va por USB.
5. Cablear **sin alimentación** y revisar antes de conectar el USB.
6. La placa de 38 pines cubre todo el ancho de una protoboard. Se usan dos
   protoboards unidas o cables hembra-hembra.

## Boya

| Módulo | Pin del módulo | ESP32 | Nota |
|---|---|---|---|
| **GY-91** (I²C) | VIN | 3V3 | El módulo tiene su propio regulador [VERIFICAR] |
| | GND | GND | |
| | SCL | P22 | |
| | SDA | P21 | |
| | SAO/SDO | GND | Dirección 0x68 del MPU (`IMU_DIR_I2C`) [VERIFICAR] |
| | NCS | 3V3 | En alto = modo I²C del MPU [VERIFICAR] |
| | CSB | 3V3 | En alto = modo I²C del BMP280 [VERIFICAR] |
| **GY-273** (QMC5883P, I²C 0x2C) | VCC | 3V3 | Chip confirmado: CHIPID 0x80 [DATO, 2026-12-15] |
| | GND | GND | |
| | SCL | P22 | Mismo bus que el GY-91 |
| | SDA | P21 | |
| | DRDY | — | Sin conectar |
| **microSD** (VSPI) | VCC | 5V | El módulo trae regulador de 3,3 V y adaptador de niveles; necesita 5 V [VERIFICAR] |
| | GND | GND | |
| | SCK | P18 | |
| | MISO | P19 | |
| | MOSI | P23 | |
| | CS | P5 | |
| **NRF24L01+PA+LNA** (HSPI) | VCC | salida de su AMS1117 | Entrada del AMS1117 desde 5V; 100 µF en VCC-GND |
| | GND | GND | |
| | SCK | P25 | |
| | MISO | P26 | |
| | MOSI | P27 | |
| | CSN | P32 | |
| | CE | P33 | |
| | IRQ | — | Sin conectar |
| **DS1302** (opcional, sin instalar) | VCC | 3V3 | |
| | GND | GND | |
| | CLK/SCLK | P14 | |
| | DAT/IO | P4 | |
| | RST/CE | P13 | |
| **LC76G GNSS** (Waveshare, conector de 8 pines) | VCC | 3V3 | La wiki de Waveshare dice "3.3V~5V" en el conector, pero el chip es de 2,55-3,6 V y no da el nivel lógico del TX: con 3V3 su TX sale a 3,3 V, seguro para el ESP32. ~36 mA [DATO, wiki de Waveshare] |
| | GND | GND | |
| | TX | P16 (RX2) | El TX del GNSS va al RX del ESP32 |
| | RX | P17 (TX2) | |
| | PPS, RST, SDA, SCL | — | Sin conectar (así en todos los ejemplos de Waveshare). Guiarse por la serigrafía, no por el color del cable |
| **Batería** (aplazado) | divisor | P34 | Se decidió no ponerlo por ahora (espacio y tiempo, 2026-12-17); `PIN_VBAT = -1`. Diseño para el futuro: BAT del MH-CD42 → 100 kΩ → P34 → 100 kΩ → GND, 100 nF de P34 a GND |

La microSD y el NRF24 van en **buses SPI distintos**. El MISO de muchos módulos
microSD no se libera cuando su CS está en alto, y dañaría la lectura del NRF24.

### Alimentación de la boya (último paso)

```
18650 ── BAT del MH-CD42 ── VOUT 5 V ── interruptor ──┬── 5V del ESP32
                                                      ├── VIN del AMS1117 ── NRF24
                                                      └── VCC de la microSD
        VIN del MH-CD42 (5 V): solo para cargar la celda
```

- El MH-CD42 puede apagar su salida si el consumo es bajo. Antes de sellar el
  casco hay que medir si se apaga con la boya en reposo. [VERIFICAR]

**Pines del MH-CD42** (serigrafía de la cara de atrás, pines abajo, de izquierda
a derecha) [DATO, foto del 2026-12-14]. Los tres GND son la misma tierra; se usa
cada uno con su vecino:

| Posición | Pin | Conexión |
|---|---|---|
| 1 | OUT-5V | Interruptor → 5V del ESP32 de la boya |
| 2 | GND | GND de la protoboard (tierra de la salida) |
| 3 | BAT | + del portapila (rojo) |
| 4 | GND | − del portapila (negro) |
| 5 | GND | GND del cargador (solo para cargar) |
| 6 | VIN | +5 V del cargador (solo para cargar) |

Botón KEY en el costado: enciende la salida y muestra el nivel en los 4 LEDs.

**Cargar la celda:** cargador de celular de pared de 5 V, con un cable USB cortado
(rojo +5 V a VIN, negro a GND posición 5; verde y blanco aislados; comprobar la
polaridad con el multímetro). Para cargar bastan las posiciones 3-4 (celda) y
5-6 (cargador). No cargar desde el USB del PC ni desde el pin 5V de un ESP32: el
MH-CD42 pide hasta ~2 A [VERIFICAR].

- Con 3,48 V en la celda, el MH-CD42 cortaba la salida al arrancar el ESP32 (un
  LED de nivel). Hay que cargarla antes de la prueba con batería.
- Mientras carga, los LEDs marcaban 75-100 % con la celda casi vacía: probable
  caída de voltaje en dupont y protoboard entre la celda y BAT, que engaña al
  módulo y corta la carga antes de tiempo [VERIFICAR midiendo en BAT y en la
  celda]. Cables celda–módulo cortos, gruesos y soldados.
- La batería de 9 V **no se usa**: el sistema trabaja a 5 V y 3,3 V. Bajar de
  9 V con reguladores lineales desperdicia energía, y 250 mAh dan poca autonomía.

## Estación

| Módulo | Pin del módulo | ESP32 | Nota |
|---|---|---|---|
| **NRF24L01+PA+LNA** (VSPI) | VCC | salida de su AMS1117 | Igual que en la boya |
| | GND | GND | |
| | SCK | P18 | |
| | MISO | P19 | |
| | MOSI | P23 | |
| | CSN | P5 | |
| | CE | P4 | |
| **Servo SG92R** | señal (naranja) | P13 | |
| | + (rojo) | 5V | Mejor desde una fuente de 5 V aparte, con GND común [PROPUESTA] |
| | − (café) | GND | |
| **Buzzer pasivo** | + | P27 | Probado el 2026-12-17: suena con los tres tonos, pero suave. Para más volumen: transistor y 5 V [PROPUESTA] |
| | − | GND | |

La estación se alimenta por el USB del PC, que también lleva los datos.

## Orden de montaje

Cada paso se prueba con el monitor serie (`pio device monitor`) antes de seguir.

| Paso | Qué | Prueba: líneas esperadas en el monitor |
|---|---|---|
| 0 | Boya sin nada conectado, por USB | `I,boya 1 firmware 0.1.0`; IMU, microSD y radio en FALLA; `reloj: DS1302 no detectado`; red WiFi `BOYA-01` visible; página `http://192.168.4.1`; la app con `--puerto` recibe líneas `E,…` |
| 1 | GY-91 | `I,IMU WHO_AM_I=0x71 magnetometro OK` y `I,I2C: 0xc 0x68 0x76`. 0x70 = MPU-6500 sin magnetómetro (es lo que trae el de la boya 1: `I2C: 0x68 0x76`; el magnetómetro irá aparte, GY-273) |
| 2 | microSD (FAT32) | `I,microSD OK` y una línea con tipo, tamaño y espacio libre, más el contenido de la raíz (solo lectura, no formatea); una ráfaga corta desde la app crea `R00001.csv`, que se descarga por WiFi |
| 3 | NRF24 en la boya | `I,radio OK` (el chip responde por SPI) |
| 4 | Estación: ESP32 y NRF24 | `I,radio OK`; con la boya encendida, líneas `L,…` con `recibidos` en aumento |
| 5 | Servo y buzzer | Botones de prueba de la pestaña Estación de la app |
| 6 | DS1302 (opcional) | Al arrancar ya no sale `DS1302 no detectado`; `I,reloj: hora valida` después de *Sincronizar con el PC* |
| 7 | Batería: MH-CD42, 18650 e interruptor | La boya funciona sin USB y la salida no se apaga en reposo |
| 8 | LC76G (fase de campo) | Pines reservados; el firmware todavía no lo lee. Requiere cielo abierto |

## Montaje en el casco [PROPUESTA]

<img src="img/flotador_3d.png" alt="Modelo 3D del flotador anular, 190 mm × 55 mm" width="35%"/> <img src="img/boya_interior.jpg" alt="Electrónica dentro del casco" width="40%"/>

- **Abajo:** celda 18650 y MH-CD42 (lo más pesado baja el centro de gravedad). Cables celda–módulo cortos y soldados.
- **Centro:** GY-91 rígido (atornillado o pegado, sin espuma), Z vertical, cerca del eje de la boya. GY-273 fijo al GY-91 con las flechas X/Y paralelas a las del GY-91, lo más lejos posible de la celda, del MH-CD42, del interruptor y de tornillos metálicos (usar nylon). Marcar por fuera la dirección del eje X y fotografiar el montaje antes de cerrar (para los ejes del magnetómetro en la app).
- **Arriba, sobre la línea de flotación:** antena del NRF24 vertical (mejor asomada fuera del casco con pasacable sellado) y el ESP32 (su antena impresa da el WiFi de mantenimiento). Espacio reservado para el GNSS mirando al cielo.
- **Acceso:** interruptor y carga por VIN sin desarmar.
- Cables sujetos (amarres o silicona caliente) y sílica gel.
- **Antes de sellar:** enlace a la distancia del canal, ráfaga, prueba de apagado del MH-CD42 y OTA con la boya cerrada.
