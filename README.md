# Boya direccional de oleaje

Boya de bajo costo para medir altura (Hm0), periodo (Tp) y dirección (θ, náutica)
del oleaje, con estación en tierra (banderín y buzzer de alerta) y app en el navegador.
PAE de Ingeniería Física (UNAL Medellín) y proyecto de Instrumentación Virtual.

El contexto completo y las reglas de trabajo están en [CLAUDE.md](CLAUDE.md).

## Inicio rápido (Linux)

Abrir en VS Code con `boya-oleaje.code-workspace` para que PlatformIO reconozca los dos firmwares.

```bash
# 1. App sin hardware
cd app
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest                 # deben pasar todas
python -m boya_app --simulado    # abrir http://localhost:8080 (o http://IP-del-PC:8080 en el celular)

# 2. Firmware (VS Code + PlatformIO)
cd firmware_boya && pio run      # compilar; luego pio run -t upload
```

## Estructura

| Carpeta | Contenido |
|---|---|
| `comun/protocolo/` | Paquetes NRF24 compartidos por los dos firmwares |
| `firmware_boya/` | ESP32 de la boya: IMU, microSD, reloj, NRF24, WiFi de mantenimiento |
| `firmware_estacion/` | ESP32 de la estación: NRF24, servo, buzzer, USB al PC |
| `app/` | Python: procesamiento, interfaz web (NiceGUI), simulador, ThingSpeak, pruebas |
| `docs/` | Protocolo y arquitectura |
