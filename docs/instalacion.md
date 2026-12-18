# Instalación y uso

De menos a más: la app sola con el simulador (parte 1), los firmwares (parte 2) y el
sistema completo (parte 3). Para conocer el proyecto basta la parte 1.

**Probado en** Linux Mint 22 con Python 3.13.18. Los pasos de Windows son los
equivalentes de cada herramienta, pero no se han probado en un equipo con Windows.

- [1. La app sin hardware](#1-la-app-sin-hardware)
- [2. Cargar los firmwares](#2-cargar-los-firmwares)
- [3. Usar el sistema completo](#3-usar-el-sistema-completo)
- [4. Descargar los datos de la boya por WiFi](#4-descargar-los-datos-de-la-boya-por-wifi)
- [5. Actualizar la boya sin abrirla (OTA)](#5-actualizar-la-boya-sin-abrirla-ota)
- [6. Monitoreo remoto con ThingSpeak](#6-monitoreo-remoto-con-thingspeak)
- [7. Problemas frecuentes](#7-problemas-frecuentes)

## 1. La app sin hardware

### Programas necesarios

| Programa | Linux (Ubuntu, Mint) | Windows |
|---|---|---|
| Git | `sudo apt install git` | [git-scm.com](https://git-scm.com/downloads) |
| Python 3.13 | `sudo apt install python3.13 python3.13-venv` | [python.org](https://www.python.org/downloads/) |

Si `apt` no encuentra Python 3.13, agregar antes el repositorio deadsnakes:
`sudo add-apt-repository ppa:deadsnakes/ppa && sudo apt update`.

### Descargar

```bash
git clone https://github.com/jjarbe/boya-oleaje.git
cd boya-oleaje
```

Sin Git: en la página del repositorio, **Code → Download ZIP**, y descomprimir.
Para traer cambios nuevos más adelante: `git pull`.

### Instalar las bibliotecas

El entorno virtual (`.venv`) guarda las bibliotecas dentro de la carpeta `app`, sin
afectar el resto del computador.

```bash
# Linux
cd app
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

```powershell
# Windows (PowerShell)
cd app
py -3.13 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

### Comprobar y abrir

```bash
.venv/bin/python -m pytest                # deben pasar las 56 pruebas
.venv/bin/python -m boya_app --simulado   # abrir http://localhost:8080
```

En Windows se cambia `.venv/bin/python` por `.venv\Scripts\python`.

En **Ráfagas**, elegir 1 min y pulsar **Iniciar ráfaga**. El simulador genera una ola
conocida, así que al terminar los resultados deben quedar cerca de Hm0 = 0,20 m,
Tp = 2 s y θ = 120°. Para cerrar la app: `Ctrl+C` en la terminal.

## 2. Cargar los firmwares

Antes hay que armar los circuitos según [conexiones.md](conexiones.md).

### Preparar el editor

1. Instalar [Visual Studio Code](https://code.visualstudio.com/) y la extensión
   **PlatformIO IDE**. La primera compilación descarga el compilador y las bibliotecas.
2. Abrir el espacio de trabajo: **Archivo → Abrir espacio de trabajo desde archivo…** y
   elegir `boya-oleaje.code-workspace`. Si se abre solo la carpeta, PlatformIO no
   reconoce los dos firmwares.

### Definir las claves de la boya

Las claves del WiFi y de la OTA no están en el repositorio. Se copian las plantillas y se
escriben claves propias:

```bash
cd firmware_boya
cp include/secretos.ejemplo.h include/secretos.h   # WIFI_AP_CLAVE (mínimo 8 caracteres) y OTA_CLAVE
cp secretos.ejemplo.ini secretos.ini               # la misma OTA_CLAVE
```

Sin estos archivos el firmware compila con las claves de ejemplo y muestra una advertencia.

### Compilar y cargar

Conectar **una sola placa a la vez** por USB, para no cargar el firmware equivocado.

```bash
cd firmware_boya          # o firmware_estacion
pio run                   # compilar
pio run -t upload         # cargar
pio device monitor        # ver los mensajes de arranque (Ctrl+C para salir)
```

`pio` está disponible en la terminal de PlatformIO (icono de la hormiga → *New Terminal*).
También sirven los botones ✓ (compilar) y → (cargar) de la barra inferior.

En Linux hace falta permiso para el puerto serie, una sola vez; después hay que cerrar
sesión y volver a entrar:

```bash
sudo usermod -aG dialout $USER
```

Al arrancar, cada módulo informa su estado. En la boya se espera:

```
I,boya 1 firmware 0.1.0
I,IMU WHO_AM_I=0x70 SIN magnetometro      <- normal: el magnetómetro es el GY-273
I,magnetometro QMC5883P OK (0x2c)
I,microSD OK
I,reloj: DS1302 no detectado              <- normal: es opcional
I,radio OK
```

## 3. Usar el sistema completo

### Configuración

```bash
cd app
cp config.ejemplo.toml config.toml
```

`config.toml` es personal y no se sube al repositorio. Con `puerto = "auto"` la app
encuentra sola la estación. Los umbrales y ThingSpeak se pueden cambiar desde la app.

### Arrancar

1. Conectar la estación al PC por USB.
2. Encender la boya con su interruptor.
3. Abrir la app: `.venv/bin/python -m boya_app`. En Linux también sirve
   `bash iniciar_app.sh`, que además abre el navegador.
4. En **Estación** debe subir el contador de paquetes recibidos.

Para verla desde un celular en la misma red: `http://<IP-del-PC>:8080`. La IP se
consulta con `hostname -I` (Linux) o `ipconfig` (Windows).

### Medir

1. **Sesgo del giróscopo**, al empezar cada sesión: con la boya quieta, hacer una ráfaga
   de 60 a 120 s y pulsar **Boya → Usar la última ráfaga como reposo**. Cambia con la
   temperatura, por eso se repite.
2. **Umbrales:** en **Estación → Umbrales de alerta**, escribir H1 y H2.

   <img src="img/app_estacion.png" alt="Sección Estación de la app" width="80%"/>

3. **Ráfaga:** en **Ráfagas**, elegir la duración e iniciar. Se recomiendan al menos
   180 s: con 60 s el espectro tiene poca resolución y Tp varía a saltos.
4. Al terminar, la app muestra los resultados y los guarda en `app/datos/`:
   un CSV por ráfaga y la tabla `resultados.csv`.

Con olas regulares, como las de un canal, se compara **H media** con la altura de
referencia, no Hm0: para una senoide Hm0 = √2·H.

## 4. Descargar los datos de la boya por WiFi

1. La red **BOYA-01** está activa 10 min después de encender la boya. También se enciende
   desde **Boya → WiFi de mantenimiento**.
2. Conectar el PC o el celular a esa red. Mientras tanto no hay internet.
3. Abrir `http://192.168.4.1` → **Archivos de la microSD** y elegir el archivo.
4. Para procesarlo: copiarlo a `app/datos/` y usar **Ráfagas → Procesar un CSV guardado**.

## 5. Actualizar la boya sin abrirla (OTA)

La red de la boya no tiene internet, así que se compila antes de conectarse.

```bash
cd firmware_boya
pio run -e ota            # 1. con internet
                          # 2. conectarse a la red BOYA-01
~/.platformio/penv/bin/python \
  ~/.platformio/packages/framework-arduinoespressif32/tools/espota.py \
  -i 192.168.4.1 -p 3232 --auth=<OTA_CLAVE> -f .pio/build/ota/firmware.bin   # 3. cargar
```

`<OTA_CLAVE>` es la del firmware que la boya tiene en ese momento.

## 6. Monitoreo remoto con ThingSpeak

1. Crear una cuenta en [thingspeak.com](https://thingspeak.com) y un canal con los ocho
   campos de [protocolo.md](protocolo.md#thingspeak-pc--internet).
2. Copiar la **Write API Key** (pestaña *API Keys*) y el **Channel ID**.
3. Pegarlos en **Estación → Monitoreo remoto**, activar **Publicar** y **Guardar**.
4. **Enviar prueba** comprueba la clave y la conexión.

La Write API Key permite escribir en el canal: no se comparte ni se sube al repositorio.

## 7. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| La app dice «Sin conexión» | Revisar el cable USB (algunos solo cargan). Cerrar el monitor serie: solo un programa puede usar el puerto |
| `Permission denied: /dev/ttyUSB0` | Falta el grupo `dialout` (parte 2) o cerrar sesión |
| La app toma la placa equivocada | `auto` elige el primer puerto. Indicarlo: `--puerto /dev/ttyUSB1` o `--puerto COM4` |
| La estación no recibe paquetes | Boya apagada, antena suelta o módulo NRF24 sin su condensador de 100 µF. Buscar `I,radio OK` en ambas placas |
| La boya se reinicia al transmitir | Batería baja o NRF24 alimentado desde el 3V3 del ESP32; debe ir con su AMS1117 |
| «menos de 60 s de datos, no se procesa» | Hacer una ráfaga de al menos 60 s |
| El banderín queda en «Sin datos» | No hay umbrales, la boya está apagada o la app está cerrada |
| ThingSpeak «rechazado (HTTP 400…)» | Write API Key mal copiada: usar el botón de copiar de ThingSpeak |
| `No module named 'intelhex'` al compilar | `~/.platformio/penv/bin/python -m pip install intelhex` |
| El puerto 8080 está ocupado | Cambiar `[web] puerto` en `config.toml` |
