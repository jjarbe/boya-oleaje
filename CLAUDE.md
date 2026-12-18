# CLAUDE.md: contexto del proyecto

Este archivo lo lee Claude Code al abrir el repositorio. Tiene todo lo decidido
hasta ahora para no repetir el contexto en cada sesión. Si algo cambia, se
actualiza aquí en el mismo commit.

## Quién y para qué

- **Estudiante:** Juan José Giraldo Arbeláez, Ingeniería Física, Universidad Nacional de Colombia, Sede Medellín.
- **PAE** (Práctica Académica Especial, investigación): "Desarrollo de un equipo de monitoreo costero para medición de variables hidrodinámicas y diagnóstico de equipos". Profesor: Juan David Osorio Cano, grupo OCEÁNICOS. 16 semanas, 144 h, 3 créditos.
  - Tres frentes: (1) **boya direccional** (prioridad, este repositorio), (2) diagnóstico del AQUAlogger 520, (3) aportes a la sonda BlueLog.
  - Objetivo: medir **altura, periodo y dirección del oleaje** con una boya digital de bajo costo, validada en el canal de oleaje del laboratorio.
- **Instrumentación Virtual** (profesor Rodrigo Acuña), proyecto final con Jhoan Sebastian Murillo sobre el mismo sistema. Requisito del curso: al menos un sensor, un actuador controlado por el sensor y **monitoreo remoto por internet**. Calificación de la entrega final: funcionamiento en sitio 50, monitoreo remoto 20, sustentación 10.

## Reglas de trabajo (obligatorias)

1. Responder en **español**, técnico y directo, sin relleno.
2. **No inventar** datos técnicos, valores ni referencias. Si falta un dato del hardware (modelo, pin, frecuencia, umbral), **preguntar** antes de asumir.
3. Marcar los valores en código y documentos:
   - `[DATO]` viene de una hoja de datos o de una decisión tomada.
   - `[PROPUESTA]` es diseño razonable y se puede cambiar.
   - `[PROVISIONAL]` falta un dato para fijarlo (ver Preguntas abiertas).
   - `[VERIFICAR]` hay que confirmarlo con el hardware real.
4. Orden de trabajo de la boya: **1) altura y periodo → 2) dirección → 3) sensores adicionales**.
5. **Dirección del oleaje: convención náutica.** Es el ángulo desde donde viene la ola, medido desde el norte geográfico, en sentido horario.
6. En análisis de datos, calibración y procesamiento: mostrar método y ecuaciones, y señalar supuestos e incertidumbres.
7. Informes: introducción, metodología, resultados, discusión y conclusiones. Sin datos ni referencias inventadas.
8. Para minimizar errores: cambios pequeños, probar antes de seguir y no agregar dependencias sin necesidad.

## Arquitectura: opción C, híbrida (decidida el 2026-12-10)

```
Boya (ESP32 38 pines) ── NRF24 ──► Estación (ESP32 38 pines) ── USB ──► PC con Python (NiceGUI)
 mide a fs fija, marca tiempo,      servo (banderín) + buzzer          procesa Hm0, Tp, θ; guarda CSV;
 guarda CSV en microSD,             falla segura "sin datos"           decide el nivel de alerta;
 envía cada muestra                                                     ├─ navegador del celular/PC: http://IP-del-PC:8080
 WiFi propio SOLO de mantenimiento                                      └─ internet: ThingSpeak (monitoreo remoto)
 (estado, descargar CSV, OTA)
```

- **La boya solo adquiere.** No procesa: lee la IMU, guarda en la microSD y envía cada muestra cruda.
- **Todo el procesamiento va en Python**, más fácil de verificar que una FFT en el microcontrolador.
- **La boya conectada por USB habla el mismo protocolo que la estación.** En el banco de pruebas la app se conecta directo a la boya.
- **El WiFi de la boya es de mantenimiento:** red `BOYA-01` (punto de acceso), página en `http://192.168.4.1` para ver el estado y descargar los CSV, y actualización del firmware por OTA sin abrir el casco.
- **Comandos a la boya:** van del PC a la estación por USB y de ahí en el acuse (ACK payload) del NRF24. La boya los valida, los aplica y confirma el id en su paquete de estado.
- **Falla segura:** la estación pasa a nivel 0 si deja de recibir paquetes de la boya o niveles del PC (timeouts en su config.h).
- **Nivel de alerta:** 0 sin datos o sin umbrales, 1 verde, 2 amarillo, 3 rojo. Umbrales H1 y H2 sobre Hm0, por definir con las pruebas del canal.

Documentos de diseño (Claude Docs):
- [App web de control: flujo de trabajo y esquemático](https://claude.ai/artifact/DSDvBzPCdbumqKRds7XusR)
- [Boya direccional: hardware y arquitectura de datos](https://claude.ai/artifact/T8JjAF4b8oSUeRZz6dJ7tX)

## Hardware (lista de compras del 2026-12-04, tienda I+D Electrónicas, Medellín)

| Parte | Componente | Notas |
|---|---|---|
| Boya y estación | ESP32 DevKit 38 pines USB-C ×2, placa marcada **ESP32D HW-395 V0.0.3** | **En mano.** Chip ESP32-D0WD sin PSRAM, así que GPIO16 y 17 están libres [VERIFICAR con el nombre del módulo metálico]. Desde el 2026-12-11 la estación también usa la de 38 pines (antes 30). Pines confirmados con la serigrafía |
| Boya | **GY-91** (MPU-9250 + BMP280), I²C | Sin fusión interna. **Leer WHO_AM_I: 0x71 = MPU-9250; 0x70 = MPU-6500 sin magnetómetro (no sirve para la dirección)**. Remplazó al BNO055, que estaba agotado. **El de la boya 1 dio 0x70 (MPU-6500)** [DATO, 2026-12-12]: sirve para altura y periodo |
| Boya | Magnetómetro **GY-273** (I²C), junto al GY-91 | **En mano** (2026-12-15). Chip **QMC5883P**, dirección 0x2C, CHIPID 0x80 [DATO]. Driver propio `mag_qmc5883p.*`, ±8 G → 3750 cuentas/G (0,0267 µT/cuenta) |
| Boya | Placa de borneras **SCREW-ESP32-DEV38** | **En mano** (2026-12-16); la HW-395 encaja. Lectura de la placa en `docs/conexiones.md` |
| Boya | LC76G GNSS (Waveshare WS-24370), UART 115200 | Solo en campo; bajo techo no recibe |
| Boya | Reloj DS1302 (3 hilos: CE, IO, SCLK) y su pila | **Descartado por ahora** (2026-12-17): no se consiguió. El código y los pines (P14, P4, P13) se conservan para ponerlo en el futuro. Deriva más que el DS3231 |
| Boya | microSD TARUSD-CN-03 (SPI) | Pines sin soldar; confirmar que funciona a 3,3 V. Tarjeta en FAT32 |
| Boya y estación | NRF24L01+PA+LNA ×2 | Cada uno con AMS1117-3,3 V alimentada desde 5 V y un condensador de 100 µF. Canales altos, 250 kbps |
| Boya | Celda 18650 EVE 3500 mAh + MH-CD42 (carga y salida de 5 V) | Puede apagarse con consumo bajo: probar antes de sellar. Alternativa: UPS-LIPO-3 |
| Estación | Servo **SG92R** (llegó en vez del SG90), buzzer pasivo, alimentación por el USB del PC | **Falta el buzzer** (fácil de conseguir) |
| Extra | Interruptores; batería de 9 V 250 mAh | La de 9 V no se usa (el sistema es de 5 V y 3,3 V) |
| Aplazado | Divisor resistivo para medir la batería | Comprado, pero no se pone por ahora (espacio y tiempo, 2026-12-17); `PIN_VBAT = -1`. Diseño en `docs/conexiones.md` |

Canal de oleaje (fase 1): 25 m × 1 m × 1 m, bajo techo, olas de hasta 30 cm, caudal de hasta 90 L/s. Sin GNSS. La estructura metálica distorsiona el norte magnético, así que la dirección se valida relativa al eje del canal. Fase 2: mar (San Andrés, sitio por definir).

En mano (2026-12-11): condensadores de 100 µF para los NRF24, los dos ESP32, GY-91, microSD, LC76G, los dos NRF24L01+PA+LNA con antena, los dos AMS1117, celda 18650 con portapila, MH-CD42, servo e interruptores.

La asignación de pines está en los `config.h` y el cableado y el orden de montaje en **`docs/conexiones.md`**.

## Estructura del repositorio

```
boya-oleaje.code-workspace    abrir con esto en VS Code: cada firmware es una carpeta y PlatformIO los reconoce
comun/protocolo/protocolo.h   paquetes NRF24 (boya ⇄ estación); fuente única de verdad
firmware_boya/                PlatformIO; include/config.h, src/main.cpp, src/imu_mpu9250.*
firmware_estacion/            PlatformIO; include/config.h, src/main.cpp
app/                          Python: boya_app/ (sistema, procesamiento, ui, simulador…), tests/
docs/                         instalacion.md, arquitectura.md, conexiones.md, protocolo.md, procesamiento.md, ensayos.md, img/
```

## Versiones fijadas (no cambiarlas sin probar)

- PlatformIO: `espressif32 @ 6.12.0`, que trae Arduino-ESP32 2.0.17. Se eligió por estabilidad, no la 9.x con Arduino 4.0.
- Bibliotecas C++: `nrf24/RF24 @ 1.6.2` y `makuna/RTC @ 2.5.0`. Nada más. El driver de la IMU es propio (`imu_mpu9250.*`); servo, buzzer y OTA usan lo que trae el núcleo (LEDC, ArduinoOTA).
- Python: `app/requirements.txt` (NiceGUI 4.1.0, NumPy 2.5.5, SciPy 1.18.1, ahrs 0.4.0, pyserial 3.5, requests 2.34.2, pytest 9.2.0). **Python 3.13** (en Linux Mint 22 viene del PPA deadsnakes: `sudo apt install python3.13 python3.13-venv`). Probado con 3.13.18 y 3.12.3 (2026-12-11).

## Comandos (Linux)

```bash
# App
cd app && python3.13 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
cp config.ejemplo.toml config.toml      # ajustar puerto, umbrales, clave de ThingSpeak
python -m boya_app --simulado            # sin hardware; secciones directas: /?seccion=rafagas|estacion|boya|registro
python -m boya_app --puerto /dev/ttyUSB0 # con la estación (o la boya) por USB
python -m pytest                         # 56 pruebas
bash iniciar_app.sh                      # busca /dev/ttyUSB*, arranca la app y abre el navegador (o solo lo abre si ya corre)
# Acceso directo "App Boya de oleaje" (escritorio y menú) -> ~/.local/bin/boya-app: monta "Nuevo vol" y llama a iniciar_app.sh

# Firmware (desde firmware_boya/ o firmware_estacion/)
pio run                      # compilar
pio run -t upload            # cargar por USB
pio device monitor           # ver el puerto serie
# OTA (boya por WiFi). La red BOYA-01 no tiene internet y `pio run -e ota -t upload`
# falla con HTTPClientError: compilar CON internet y cargar con espota.py.
pio run -e ota                                   # 1. con internet
#                                                  2. conectarse a BOYA-01 (WiFi activo 10 min al encender, o desde la app)
~/.platformio/penv/bin/python ~/.platformio/packages/framework-arduinoespressif32/tools/espota.py \
  -i 192.168.4.1 -p 3232 --auth=<OTA_CLAVE> -f .pio/build/ota/firmware.bin
# Claves: firmware_boya/include/secretos.h y secretos.ini (no se suben; plantillas *.ejemplo.*)

# Si pio run falla con "No module named 'intelhex'" (esptool 4.9 de espressif32 6.12.0):
~/.platformio/penv/bin/python -m pip install intelhex

# Si el repositorio está en un disco NTFS: git config core.fileMode false

# Permiso para el puerto serie (una sola vez; cerrar sesión después)
sudo usermod -aG dialout $USER
```

## Protocolo (resumen; detalle en docs/protocolo.md)

- **NRF24, binario** (`protocolo.h`):
  - `PaqueteMuestra`, 26 bytes: tipo, id, seq, t_ms y 9 ejes crudos en int16.
  - `PaqueteEstado`, 15 bytes.
  - `Comando`, 7 bytes, viaja en el ACK.
- **USB, líneas de texto:**
  - Del ESP32 al PC: `M,…` muestra, `E,…` estado, `L,…` enlace, `I,texto` información.
  - Del PC al ESP32: `C,id,codigo,valor` comando y `N,nivel` nivel de alerta.
- Si se cambia el protocolo, se actualizan juntos `protocolo.h`, `app/boya_app/protocolo.py` y `docs/protocolo.md`. `tests/test_protocolo.py` compara los códigos de Python con los del firmware.

## Procesamiento (app/boya_app/procesamiento.py)

1. Cuentas a unidades: ±2 g → 16384 cuentas/g; ±250 °/s → 131 cuentas/(°/s); AK8963 a 0,15 µT/cuenta.
2. Ejes del AK8963 a ejes del acelerómetro: x_acc = y_mag, y_acc = x_mag, z_acc = −z_mag [VERIFICAR con el módulo].
   **Pendiente:** la boya 1 usa el QMC5883P del GY-273; la app aún aplica la escala y los ejes del AK8963, así que θ no es válida. Falta saber cómo se monta el GY-273 respecto al GY-91.
3. Calibración: sesgos, hierro duro y blando, en `app/calibracion.json`. Todavía no existe; los valores son neutros.
4. Orientación: Madgwick MARG de `ahrs`, en el marco Norte-Oeste-Arriba (verificado con un test), y paso a Este-Norte-Arriba más la declinación.
5. Welch: S_ηη(f) = S_az(f)/(2πf)⁴ en [f1, f2]; m0 = ∫S_ηη df; **Hm0 = 4√m0**; **Tp = 1/fp**.
6. Dirección: a1 = −Im(P_ze)/√(C_zz(C_ee+C_nn)) y b1 = −Im(P_zn)/√(…), con `scipy.signal.csd(z, x)` = conj(Z)·X.
   - θ_hacia = atan2(b1, a1); **θ_náutica = (270° − θ_hacia) mod 360°**.
   - El signo menos se determinó con oleaje sintético: sin él, la dirección sale 180° invertida.
7. Olas por cruce por cero ascendente sobre η(t) = IFFT(−â_z/(2πf)²) en [f1, f2] (ventana de Tukey; se descartan las olas del 5 % de cada borde): H media, H1/3, H máx y T media. **Con olas regulares del canal se compara H con la del generador, no Hm0** (senoide: Hm0 = √2·H).
   - Welch con segmentos de ~n/4 muestras (antes n/8): más resolución en Tp.
   - θ se muestra también como rumbo de 16 puntos (N, NNE, NE, …, NNO; sectores de 22,5°): de dónde viene la ola.
8. Sesgo del giróscopo: con la boya quieta, ráfaga de 60–120 s y en la app (Boya → «Usar la última ráfaga como reposo») se guarda en `calibracion.json`. Se rechaza si el giro varía más de 0,5 °/s [PROPUESTA]. Medir en cada sesión (cambia con la temperatura).
9. Si se pierde más del 10 % de las muestras, el resultado se marca **no confiable** y conviene procesar el CSV de la microSD.

Supuestos e incertidumbres:
- Teoría lineal, y la boya sigue la superficie.
- La división por f⁴ amplifica el ruido de baja frecuencia, así que f1 debe quedar por encima del ruido de la IMU. Se mide con la boya quieta.
- Con olas de hasta 30 cm, el ruido del MPU-9250 puede pesar en Hm0.
- El signo y el norte se validan en el canal con su eje conocido.

## Estado actual (v0.4.0; el firmware se sigue reportando como 0.1.0)

- **Probado aquí:** procesamiento con oleaje sintético (8 direcciones, cadena completa desde cuentas crudas con la boya girada, declinación); protocolo; app de punta a punta con el simulador, incluida la interfaz (simulación de usuario de NiceGUI). 17 pruebas pasan.
- **Compilado (2026-12-11, Linux):** los dos firmwares con `pio run`, sin errores ni advertencias de `-Wall` y sin cambiar el código. Boya: RAM 15,4 %, flash 69,8 % de la partición de 1,25 MB (deja espacio para OTA). Estación: RAM 6,6 %, flash 21,9 %.
- **Interfaz (2026-12-11):** menú lateral, tarjetas de Hm0/Tp/θ/nivel, modo claro/oscuro/automático, deslizadores y desplegables, en español. Revisada con capturas en escritorio y celular.
- **Banco, paso 0 (2026-12-11):** ESP32 de la boya sola por USB (CP2102, chip ESP32-D0WD-V3). Carga, arranque, WiFi `BOYA-01` con su página, app conectada por `--puerto` y comandos aplicados: todo bien. El DS1302 ahora se detecta de verdad (escritura y lectura de su RAM).
- **Banco, paso 1 (2026-12-12):** GY-91 en I²C (0x68 y 0x76). WHO_AM_I = 0x70, MPU-6500 sin magnetómetro. Ráfaga de 10 s: 250 muestras a 25,0 Hz, |a| = 0,973 g sin calibrar.
- **Banco, paso 2 (2026-12-14):** microSD SDHC de 8 GB en FAT32 (usada antes en un celular, con sus carpetas). `microSD OK`; la ráfaga 2 escribió `R00002.csv` (9873 B) y sigue tras reiniciar. Falta probar la descarga por WiFi.
- **Banco, pasos 3 y 4 (2026-12-14):** NRF24 en la boya y en la estación, cada uno con su AMS1117 y 100 µF, a 1-2 m, `RF24_PA_LOW`, canal 108, 250 kbps. Cinco ráfagas de 10 s a 25 Hz, pedidas por el USB de la boya y por radio a través de la estación: 1250 de 1250 muestras, idénticas en la boya y en la estación, y los comandos por ACK se confirman. En una prueba anterior se perdieron 19 de 250 sin causa clara; no se repitió. La estación es la placa con MAC …47:88 y la boya …97:a0.
- **Puerto serie:** al abrirlo, Linux da un pulso en DTR/RTS y el ESP32 se reinicia (~1 s). Es normal; la app deja DTR y RTS en reposo.
- **Banco, paso 5 (2026-12-14):** servo SG92R en la estación (P13, 5V del USB), se mueve con los niveles de prueba de la app. La estación cambia de `/dev/ttyUSB*` al reconectar: identificar las placas por la MAC.
- **App (2026-12-14):** procesa ráfagas sin magnetómetro (Madgwick IMU, θ vacía) y toma fs de la boya. Ráfaga a mano de 120 s: Hm0 0,039 m, Tp 4,27 s (sin validar).
- **Banco, paso 7 (2026-12-17):** boya solo con la 18650 y el MH-CD42 (interruptor nuevo), sin USB, vista por radio desde la estación. Ráfaga de 60 s: 1500/1500 muestras, 0 perdidas; quieta da Hm0 = 0,000 m. Con el WiFi en 0 durante 3 min el MH-CD42 **no** cortó la salida (paquetes continuos, peor hueco 1,4 s = el estado de cada segundo). Falta repetirlo más largo y con la boya cerrada.
- **Magnetómetro (2026-12-15, rama `magnetometro`):** GY-273 = QMC5883P en 0x2C, bandera MAG_OK (bit 7). En reposo |B| ≈ 90 µT sin calibrar (alto: metal o corrientes cerca) [VERIFICAR].
- **Radio (2026-12-15):** RF24 1.6.2 tiene un error (`errHandler` revisa el puntero y no su valor) y `write()` se queda en un bucle si la transmisión no termina; con un cable flojo del NRF24 congelaba la boya. Se usa `writeFast` + `txStandBy(0)`, acotado a ~95 ms. Si la radio falla, fs baja (síntoma). Con el NRF24 bien conectado: 250/250 muestras a 25,00 Hz.
- **Placa de borneras (2026-12-17):** boya rearmada en la SCREW-ESP32-DEV38: GY-91, GY-273, microSD y NRF24 bien; ráfaga de 10 s con 250/250 a 25 Hz; \|B\| ≈ 43 µT en reposo. Interruptor instalado entre OUT-5V del MH-CD42 y el 5V: apagado cuando la boya va por USB.
- **Estación completa (2026-12-17, rama `ajustes-estacion`):** enlace 250/250 con 0 perdidos; servo y buzzer pasivo (P27) suenan y se mueven con los tres niveles; el buzzer suena suave. Ángulos, tonos, intervalo y duración se ajustan desde la app (pestaña Estación) y la estación los guarda en su NVS (líneas `K`, `A`, `P`, `B`, `T`, ver docs/protocolo.md). Los botones de prueba de nivel usan la línea `Q`, que manda sobre la falla segura: funcionan aunque la boya esté apagada (2026-12-17); probado que sobreviven a un reinicio.
- **App de la estación (2026-12-17):** calibración del servo y ajustes del buzzer probados por el usuario en la app: bien.
- **OTA y descarga por WiFi (2026-12-17):** con la boya en batería, el PC conectado a `BOYA-01` descargó `R00019.csv` (76 KB) y cargó el firmware por OTA (espota.py); la boya reinició y siguió transmitiendo. Las claves salieron del repositorio (`secretos.h`, `secretos.ini`) y la boya ya tiene claves nuevas: la vieja se rechaza.
- **Descarga desde el celular (2026-12-17):** bien, con la clave nueva de `BOYA-01`. Un apagado de la boya ese día fue porque la batería estaba desconectada, no un corte del MH-CD42.
- **Pruebas previas al canal (2026-12-17, boya cerrada, IMU sola):**
  - Reposo 10 min: 15000/15000 muestras; Hm0 falso 2,0 mm con f1 = 0,2 Hz (15,7 mm con 0,05 Hz); sesgo del giro X ≈ 3,0–3,2 °/s, cambia con la temperatura (medir 2 min quieta en cada sesión).
  - Movimiento a mano entre rayas a 20 cm (160 s): ciclo de 2 s → H 21,9 cm, T 2,20 s; ciclo de 3 s → H 20,0 cm, T 2,99 s (cruce por cero). Para una senoide Hm0 = √2·H, así que con olas regulares hay que comparar H por cruce por cero, no Hm0.
  - Radio a ~10 m con la boya cerrada, `RF24_PA_LOW`: 3000/3000. Falta 25 m (hacerlo al llegar al canal).
  - Flota (prueba de burbujas sin fugas). Autonomía sin medir.
  - Servo por umbrales con la app (H1 = 0,05, H2 = 0,20 m solo de prueba, ráfagas de 60 s): verde 0,000 m, amarillo 0,099 m, rojo 0,213 m; la estación aplicó 1, 2 y 3. Ráfagas de 60 s dan Hm0 inestable (resolución 0,1 Hz): en el canal usar 180–300 s.
- **ThingSpeak (2026-12-17):** publica bien; el canal 3623535 tiene las ráfagas 33, 34, 35 y 36 (la clave ya es válida).
- **Canal de oleaje (2026-12-17):** ráfagas 30 a 35. Solo acelerómetro y giróscopo, con sesgo del giro de R30: R34 H media 17,4 cm, T 2,65 s; R35 22,8 cm, T 1,84 s (referencia 22 cm). R30 agua quieta; R31–R33 ajustes a mano. Detalle en `docs/ensayos.md`.
- **Dirección sin validar:** en el canal la app dio 331° en R34 y 52° en R35, que deberían coincidir en un canal recto. La app aplica los ejes del AK8963 al QMC5883P; al probar otras orientaciones del módulo θ cambia mucho, así que hay que conocer el montaje real del GY-273.
- **Documentación (2026-12-18):** README, `docs/instalacion.md`, `docs/procesamiento.md`, `docs/ensayos.md` y comentarios en todo el código. La instalación se probó desde un clon limpio en Linux; en Windows no se ha probado.

### Pendientes inmediatos (al retomar)
1. Paso 7: hecho en banco. Queda medir la autonomía (horas con la celda llena) y repetir la prueba de apagado con la boya cerrada.
2. Montaje en el casco (criterios en `docs/conexiones.md`) y pruebas con la boya cerrada.
3. Paso 6: DS1302 aplazado (no se consiguió; el código queda). Sin él, la hora de la boya depende de «Sincronizar con el PC».
4. GNSS LC76G: conectar (VCC 3V3, TX→P16, RX→P17) y agregar al firmware una lectura mínima de NMEA (frases recibidas, fix, satélites, bandera GNSS_FIX). Baudios: 115200 según la wiki, pero sus ejemplos usan 9600 [VERIFICAR].
5. App (rama `ajustes-procesamiento`): H y T por cruce por cero, Welch más largo, sesgo del giro y rumbos: hecho, falta probarlo con la boya.
   ThingSpeak desde la app (Estación → Monitoreo remoto): clave, Channel ID y activar se guardan en `config.toml`; cada resultado entra a una cola en disco (`datos/thingspeak_pendientes.json`) con su hora (`created_at`) y se sube cuando hay internet. Canal público (ID 3623535, campos 1–8 con nombre), funcionando.
   Dial imprimible del banderín (`docs/dial_servo/`, sin valores de umbral): ángulos 180/135/90/45° y tonos; se regenera con `generar_dial.py`.
   Umbrales H1 y H2 editables en la app (Estación → Umbrales de alerta): se guardan en `config.toml` y recalculan el nivel con la última ráfaga.
8. App: escala y ejes del QMC5883P (preguntar el montaje), y corregir el mensaje `SIN magnetometro` del firmware cuando hay GY-273. Merge de `magnetometro` a `banco-boya`.
7. Diseño del casco (no está en el repositorio): hermético, flotación, IMU cerca del centro, antena del NRF24 fuera del agua, magnetómetro lejos de la batería y del metal, acceso para cargar (VIN) y para el interruptor.

## Próximos pasos (una etiqueta de git por hito)

1. `v0.2.0` **Banco de pruebas de la boya:** compilar, cargar y verificar por el monitor serie la IMU (WHO_AM_I), la microSD, el reloj y el WiFi de mantenimiento. App conectada directo a la boya por USB.
2. `v0.3.0` **Enlace:** estación más NRF24; medir paquetes perdidos a distintas distancias y frecuencias de muestreo.
3. `v0.4.0` **Altura y periodo:** ruido con la boya quieta (fija f1), calibración de sesgos y primeras ráfagas en el canal.
4. `v0.5.0` **Dirección:** calibración del magnetómetro (hierro duro y blando), validación del eje del canal y del signo.
5. `v0.6.0` **Alerta e internet:** umbrales H1 y H2, servo, buzzer, canal de ThingSpeak.
6. Campo: hora y posición del LC76G; BMP280.

## Preguntas abiertas

- Profundidad y rango de periodos del canal, que definen fs, f1, f2 y la duración de la ráfaga en laboratorio.
- ¿Hay WiFi con internet donde va el PC de la estación? Si no, se usa el celular como punto de acceso.
- Umbrales H1 y H2; ángulos del servo por banderín; tonos del buzzer.
- Si el DS1302 trae pila; si el TARUSD-CN-03 funciona a 3,3 V.
- ¿Conviene hacer la fusión de orientación en la boya? Depende de si fs basta para Madgwick en el PC; se decide con los datos del banco.
- Divisor para medir la batería: no está comprado.
- Fechas de entrega del PAE y de Instrumentación Virtual.

## Git

- Rama `main` estable; una rama por tarea (`banco-boya`, `enlace-nrf24`…) y merge cuando funcione.
- Mensajes de commit en español, en imperativo: "Agrega lectura del DS1302".
- Etiqueta por hito (`git tag -a v0.2.0 -m "…"`) y una entrada en CHANGELOG.md.
- Nunca subir `app/config.toml` (claves). Sí se versiona `app/calibracion.json`.
