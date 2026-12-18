<p align="center">
  <img src="docs/img/banner.jpg" alt="Boya flotando en el canal de oleaje" width="100%"/>
</p>

<h1 align="center">Boya direccional de oleaje</h1>

<p align="center">
  <strong>Sistema de bajo costo que mide la altura, el periodo y la dirección del oleaje, con alerta en tierra y monitoreo por internet</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/MCU-ESP32-E7352C?style=flat-square&logo=espressif&logoColor=white" alt="ESP32"/>
  <img src="https://img.shields.io/badge/Firmware-PlatformIO%20%2B%20Arduino-F5822A?style=flat-square&logo=platformio&logoColor=white" alt="PlatformIO"/>
  <img src="https://img.shields.io/badge/App-Python%203.13-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.13"/>
  <img src="https://img.shields.io/badge/Interfaz-NiceGUI-0b6e99?style=flat-square" alt="NiceGUI"/>
  <img src="https://img.shields.io/badge/Nube-ThingSpeak-1f9d55?style=flat-square" alt="ThingSpeak"/>
</p>

<p align="center">
  <a href="#-empezar-en-5-minutos-sin-hardware">Empezar</a> ·
  <a href="docs/instalacion.md">Instalación completa</a> ·
  <a href="docs/conexiones.md">Conexiones</a> ·
  <a href="docs/procesamiento.md">Procesamiento</a> ·
  <a href="docs/ensayos.md">Ensayos</a>
</p>

---

## 📋 Descripción

Una boya flota sobre el agua y mide su propio movimiento con un acelerómetro, un giróscopo y un magnetómetro. Guarda cada muestra en una microSD y la envía por radio a una estación en tierra conectada a un computador. Allí un programa en Python calcula los parámetros del oleaje, decide un nivel de alerta, mueve un banderín, hace sonar un buzzer y publica el resultado en internet.

| Variable | Símbolo | Qué es |
|:---|:---:|:---|
| 🌊 **Altura** | Hm0, H, H1/3 | Altura significante del espectro y altura de cada ola |
| ⏱️ **Periodo** | Tp, T | Periodo del pico del espectro y periodo medio de las olas |
| 🧭 **Dirección** | θ | De dónde viene la ola, desde el norte y en sentido horario (convención náutica) |

El principio de diseño es que **la boya solo adquiere y el computador procesa**. Así el firmware queda simple, los datos crudos se conservan y cada paso del cálculo se puede verificar con pruebas automáticas o repetir si el método mejora.

---

## 🏗️ Arquitectura del sistema

<p align="center"><img src="docs/img/arquitectura.png" alt="Arquitectura: boya, estación, PC, navegador y ThingSpeak" width="90%"/></p>

1. El usuario pide una **ráfaga** (por ejemplo, 3 minutos) desde la app.
2. La **boya** muestrea a frecuencia fija, guarda en la microSD y transmite cada muestra.
3. La **estación** recibe por radio y reenvía al PC por USB.
4. La **app** calcula Hm0, Tp, θ y las olas una por una, y guarda los CSV.
5. La app envía el **nivel de alerta** a la estación y publica en **ThingSpeak**.

Las razones de cada decisión están en [docs/arquitectura.md](docs/arquitectura.md).

---

## 🖥️ La app

<p align="center"><img src="docs/img/app_rafagas.png" alt="Sección Ráfagas de la app con las mediciones del canal" width="90%"/></p>

Se abre en el navegador del PC o de un celular en la misma red.

| Sección | Para qué sirve |
|:---|:---|
| **En vivo** | Ver la aceleración mientras dura la ráfaga |
| **Ráfagas** | Iniciar y detener mediciones, ver el espectro y la tabla de resultados, reprocesar un CSV |
| **Estación** | Calidad del enlace, umbrales de alerta, calibración del banderín y del buzzer, ThingSpeak |
| **Boya** | Estado de los sensores, frecuencia de muestreo, WiFi de mantenimiento, sesgo del giróscopo |
| **Registro** | Mensajes de la boya, la estación y la app |

**Niveles de alerta** (los umbrales H1 y H2 se fijan en la app, sobre Hm0):

| Nivel | Condición | Banderín | Buzzer |
|:---|:---|:---:|:---:|
| ⚪ Sin datos | No llegan datos de la boya o del PC, o no hay umbrales | 180° | Silencio |
| 🟢 Verde | Hm0 < H1 | 135° | 1000 Hz |
| 🟡 Amarillo | H1 ≤ Hm0 < H2 | 90° | 1500 Hz |
| 🔴 Rojo | Hm0 ≥ H2 | 45° | 2500 Hz |

Los ángulos y tonos de la tabla son los calibrados en nuestra estación; se cambian desde la app.

---

## 🧠 Características técnicas

- **Datos por dos caminos:** microSD en la boya y radio en vivo. Si se pierde más del 10 % por radio, el resultado se marca como no confiable y se procesa el archivo de la microSD.
- **Falla segura:** si la estación deja de oír a la boya o al PC durante 15 s, el banderín pasa a «Sin datos».
- **Comandos dentro del acuse de recibo:** la boya nunca pasa a modo de recepción; las órdenes viajan en el ACK del NRF24 y la boya confirma cada una.
- **Mantenimiento sin abrir el casco:** red WiFi propia para descargar los CSV y cargar firmware por OTA.
- **Cola de publicación en disco:** sin internet, los resultados esperan y se suben después con su hora original.
- **Protocolo con una sola definición:** los dos firmwares incluyen el mismo [`protocolo.h`](comun/protocolo/protocolo.h) y una prueba comprueba que la app coincide.
- **Simulador incluido:** la app completa funciona sin hardware, con una ola de parámetros conocidos.

---

## 📊 Resultados

Ensayos del 17 de diciembre de 2026, a 25 Hz y con banda de 0,2 a 2,0 Hz:

| Ensayo | Referencia | Medido |
|:---|:---|:---|
| Boya quieta, 600 s | 0 | 2,5 mm de altura aparente (ruido) |
| Movimiento vertical a mano, ciclo de 3 s | 20 cm · 3 s | 20,3 cm · 2,96 s |
| Movimiento vertical a mano, ciclo de 2 s | 20 cm · 2 s | 22,5 cm · 2,19 s |
| Canal de oleaje, ráfaga 34 | — | 17,4 cm · 2,65 s |
| Canal de oleaje, ráfaga 35 | 22 cm | 22,8 cm · 1,84 s |
| Radio, 10 ráfagas en laboratorio y canal | 18 000 muestras | 0 perdidas |

<p align="center"><img src="docs/img/canal_series.png" alt="Elevación medida en el canal de oleaje" width="80%"/></p>

El método, las condiciones y las limitaciones de cada ensayo están en [docs/ensayos.md](docs/ensayos.md). Las ráfagas del canal se publicaron en el [canal público de ThingSpeak](https://thingspeak.com/channels/3623535).

---

## 🚀 Empezar en 5 minutos, sin hardware

Con esto se ve el sistema completo funcionando con una ola simulada (Hm0 = 0,20 m, Tp = 2 s, θ = 120°). Se necesita [Git](https://git-scm.com/downloads) y [Python 3.13](https://www.python.org/downloads/).

**1. Descargar el proyecto**

```bash
git clone https://github.com/jjarbe/boya-oleaje.git
cd boya-oleaje/app
```

Sin Git: botón verde **Code → Download ZIP**, descomprimir y abrir una terminal en la carpeta `app`.

**2. Instalar**

| Linux | Windows (PowerShell) |
|:---|:---|
| `python3.13 -m venv .venv` | `py -3.13 -m venv .venv` |
| `.venv/bin/pip install -r requirements.txt` | `.venv\Scripts\pip install -r requirements.txt` |

**3. Abrir la app**

| Linux | Windows (PowerShell) |
|:---|:---|
| `.venv/bin/python -m boya_app --simulado` | `.venv\Scripts\python -m boya_app --simulado` |

Entrar a **http://localhost:8080**, ir a **Ráfagas**, elegir 1 min y pulsar **Iniciar ráfaga**. Al terminar aparecen el espectro y los resultados.

Para armar la boya, cargar los firmwares, conectar la estación o resolver un error: **[guía de instalación completa](docs/instalacion.md)**.

---

## 🔧 Hardware

| Parte | Componente | Función |
|:---|:---|:---|
| Boya y estación | ESP32 DevKit de 38 pines (×2) | Control, adquisición y WiFi |
| Boya y estación | NRF24L01+PA+LNA con regulador AMS1117 y 100 µF (×2) | Radio a 2,508 GHz, 250 kbps |
| Boya | GY-91 (MPU-6500) | Acelerómetro ±2 g y giróscopo ±250 °/s |
| Boya | GY-273 (QMC5883P) | Magnetómetro ±8 G |
| Boya | Módulo microSD | Registro de las ráfagas |
| Boya | Celda 18650 y módulo MH-CD42 | Batería recargable con salida de 5 V |
| Boya | Placa de borneras SCREW-ESP32-DEV38 | Conexiones firmes |
| Estación | Servo SG92R y buzzer pasivo | Banderín y alarma |

| Boya por dentro | Estación |
|:---:|:---:|
| <img src="docs/img/boya_interior.jpg" alt="Electrónica dentro del casco" height="300"/> | <img src="docs/img/estacion.jpg" alt="Estación en protoboard" height="300"/> |

### Mapa de pines

| Módulo | Bus | Pines del ESP32 |
|:---|:---|:---|
| **Boya:** GY-91 (0x68) y GY-273 (0x2C) | I²C | SDA 21 · SCL 22 |
| **Boya:** microSD | VSPI | SCK 18 · MISO 19 · MOSI 23 · CS 5 |
| **Boya:** NRF24 | HSPI | SCK 25 · MISO 26 · MOSI 27 · CSN 32 · CE 33 |
| **Estación:** NRF24 | VSPI | SCK 18 · MISO 19 · MOSI 23 · CSN 5 · CE 4 |
| **Estación:** servo | PWM | 13 |
| **Estación:** buzzer | PWM | 27 |

Alimentación, cableado y orden de montaje: [docs/conexiones.md](docs/conexiones.md). El casco se imprimió en 3D en PETG, ABS y PLA, con un flotador anular de 190 mm de diámetro y 55 mm de alto.

---

## 📁 Estructura del proyecto

```
boya-oleaje/
├── comun/protocolo/protocolo.h     # Paquetes de radio, compartidos por los dos firmwares
├── firmware_boya/                  # ESP32 de la boya (PlatformIO)
│   ├── include/config.h            #   pines y parámetros
│   ├── include/secretos.ejemplo.h  #   plantilla de las claves WiFi y OTA
│   └── src/
│       ├── main.cpp                #   ★ adquisición, microSD, radio y WiFi
│       ├── imu_mpu9250.*           #   driver de la IMU
│       └── mag_qmc5883p.*          #   driver del magnetómetro
├── firmware_estacion/              # ESP32 de la estación (PlatformIO)
│   ├── include/config.h
│   └── src/main.cpp                #   ★ radio, USB, servo, buzzer y falla segura
├── app/                            # Programa del PC (Python)
│   ├── boya_app/
│   │   ├── __main__.py             #   punto de entrada
│   │   ├── sistema.py              #   ★ núcleo: conexión, ráfagas y alerta
│   │   ├── procesamiento.py        #   ★ de cuentas crudas a Hm0, Tp y θ
│   │   ├── protocolo.py            #   líneas del puerto USB
│   │   ├── registro.py             #   archivos CSV y calibración
│   │   ├── nube.py                 #   ThingSpeak
│   │   ├── simulador.py            #   hardware simulado
│   │   ├── config.py               #   lectura de config.toml
│   │   └── ui.py                   #   interfaz web
│   ├── tests/                      #   56 pruebas automáticas
│   ├── config.ejemplo.toml         #   plantilla de configuración
│   └── iniciar_app.sh              #   arranque con un clic (Linux)
└── docs/                           # Documentación
```

---

## 📚 Documentación

| Documento | Contenido |
|:---|:---|
| [instalacion.md](docs/instalacion.md) | Descargar, instalar, cargar los firmwares, usar el sistema y resolver problemas |
| [arquitectura.md](docs/arquitectura.md) | Flujo de una medición y razones de diseño |
| [conexiones.md](docs/conexiones.md) | Cableado, alimentación y orden de montaje |
| [protocolo.md](docs/protocolo.md) | Paquetes de radio, líneas USB, campos de ThingSpeak y formato CSV |
| [procesamiento.md](docs/procesamiento.md) | Ecuaciones, supuestos e incertidumbres |
| [ensayos.md](docs/ensayos.md) | Pruebas de laboratorio y de canal |
| [CHANGELOG.md](CHANGELOG.md) | Historial de versiones |

---

## 🧭 Estado del proyecto

| Función | Estado |
|:---|:---|
| Adquisición, microSD, radio y estación | ✅ Probado en laboratorio y canal |
| Altura y periodo | ✅ Comparados con referencias conocidas |
| Banderín, buzzer y umbrales | ✅ Probado |
| WiFi de mantenimiento y carga OTA | ✅ Probado |
| Monitoreo remoto en ThingSpeak | ✅ Publicando |
| Dirección | 🔄 Calculada y verificada con oleaje sintético; sigue alinear y calibrar el GY-273 y validarla en el canal |
| Posición GNSS y medición de batería | 📌 Pines reservados para una versión futura |

---

<p align="center">
  <strong>Juan José Giraldo Arbeláez</strong> · Ingeniería Física<br>
  <em>Grupo OCEÁNICOS · Universidad Nacional de Colombia, Sede Medellín · 2026</em>
</p>
